import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtemp, mkdir, rm, readFile, writeFile, symlink, chmod } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import { promisify } from 'node:util';
import { execFile, spawn } from 'node:child_process';
import { once } from 'node:events';
import { setTimeout } from 'node:timers/promises';
import { CONSUMER, CONSUMER_DIGEST } from '../../consumer/consumer.mjs';
import { createAdmissionControl, verifiedPendingLocation } from '../src/admission-control.mjs';
import { createAttemptStore } from '../src/attempt-store.mjs';
import { withStoreLock } from '../src/store-lock.mjs';
import { parseAdmissionArguments, drainAdmission, readDrainSnapshot, readAdmissionSnapshot } from '../src/admission-cli.mjs';
import { runAttempt } from '../src/attempt.mjs';
import { reportRoutingResult } from '../src/entrypoint.mjs';
import { VERSION } from '../src/execution-contract.mjs';
import { fixture, memoryStore } from './fixture.mjs';

const operationId = '12345678-1234-1234-1234-123456789abc';
const otherOperation = '12345678-1234-1234-1234-123456789abd';
const target = 'a'.repeat(40);
const exec = promisify(execFile);
const serviceIntent = () => ({
  reviewer: { active: true, enabled: 'disabled', load: 'loaded' },
  production: { active: true, enabled: 'enabled', load: 'loaded' },
  general: { active: true, enabled: 'enabled-runtime', load: 'loaded' },
  ...Object.fromEntries((CONSUMER.executionSlots ?? []).filter(slot => slot.id !== 'primary')
    .map(slot => [`slot-${slot.id}`, { active: true, enabled: 'enabled', load: 'loaded' }]))
});
async function control(t, { store = memoryStore(), journal = memoryStore() } = {}) {
  const root = await mkdtemp(join(tmpdir(), 'relay-admission-')); t.after(() => rm(root, { recursive: true, force: true }));
  const admission = createAdmissionControl({ root, consumerDigest: CONSUMER_DIGEST, store, journal, protectedRoot: false });
  await admission.initialize();
  return { root, admission, store, journal };
}
async function fixtureWithGate(t, options = {}) {
  const f = await fixture(t, { ...options, createAdmission: async ({ root, store, journal }) => {
    const gateRoot = join(root, 'claims'); await mkdir(gateRoot, { mode: 0o700 });
    const admission = createAdmissionControl({ root: gateRoot, consumerDigest: CONSUMER_DIGEST, store, journal, protectedRoot: false });
    await admission.initialize(); return admission;
  } });
  return f;
}

test('App Server settlement shares the deployed Writer mutex without rewriting its mode', {
  skip: process.getuid?.() !== 0 ? 'requires native root for the protected root-owned Writer mutex fixture' : false
}, async t => {
  const { root } = await control(t);
  const lock = join(root, 'publication-v2.lock');
  await writeFile(lock, '', { mode: 0o644 });
  await chmod(lock, 0o644);
  await assert.rejects(withStoreLock(lock, () => assert.fail('Ordinary locks must stay private')), { code: 'STORE_LOCK_UNSAFE' });
  await withStoreLock(lock, async () => {
    await assert.rejects(withStoreLock(lock, () => assert.fail('Settlement raced the Writer'), { protectedWriter: true }),
      { code: 'STORE_LOCK_BUSY' });
  }, { protectedWriter: true });
  await chmod(lock, 0o664);
  await assert.rejects(withStoreLock(lock, () => assert.fail('Group-writable Writer mutex'), { protectedWriter: true }),
    { code: 'STORE_LOCK_UNSAFE' });
});

test('a non-regular gate fails closed without waiting for a FIFO writer', async t => {
  const { admission, root } = await control(t);
  const path = join(root, 'admission-v1.json');
  await rm(path);
  await exec('mkfifo', ['-m', '600', path]);
  await t.test('rejects the FIFO within the read deadline', { timeout: 2000 }, async () => {
    await assert.rejects(admission.read(), { code: 'ADMISSION_STATE_UNSAFE' });
  });
});

test('gate is durable, binds the owner operation and requires verified installed revision before reopening', async t => {
  const { admission, root } = await control(t);
  await admission.assertOpen();
  const state = await admission.quiesce({ operationId, target });
  assert.equal(state.phase, 'quiesced');
  assert.equal((await admission.initialize()).phase, 'quiesced');
  await assert.rejects(admission.assertOpen(), { code: 'ADMISSION_QUIESCED' });
  await assert.rejects(admission.quiesce({ operationId: otherOperation, target }), { code: 'ADMISSION_OPERATION_MISMATCH' });
  await assert.rejects(admission.quiesce({ operationId, target: 'b'.repeat(40) }), { code: 'ADMISSION_TARGET_MISMATCH' });
  assert.deepEqual(await admission.quiesce({ operationId, target }), state);
  await assert.rejects(admission.resume({ operationId }), { code: 'ADMISSION_VERIFICATION_REQUIRED' });
  assert.equal((await admission.drained({ operationId })).drained, true);
  await admission.phase({ operationId, phase: 'applying' });
  await admission.phase({ operationId, phase: 'recovery-required' });
  await assert.rejects(admission.resume({ operationId }), { code: 'ADMISSION_VERIFICATION_REQUIRED' });
  await admission.phase({ operationId, phase: 'applying' });
  await assert.rejects(admission.phase({ operationId, phase: 'verified' }), { code: 'ADMISSION_VERIFIED_REVISION_REQUIRED' });
  await assert.rejects(admission.phase({ operationId, phase: 'verified', revision: 'b'.repeat(40) }), { code: 'ADMISSION_TARGET_MISMATCH' });
  await admission.phase({ operationId, phase: 'verified', revision: target });
  assert.equal((await admission.read()).verifiedRevision, target);
  await admission.resume({ operationId });
  assert.equal(JSON.parse(await readFile(join(root, 'admission-v1.json'), 'utf8')).phase, 'open');
});

for (const manualOutcome of [null, { active: true, enabled: 'enabled', load: 'loaded' },
  { active: false, enabled: 'disabled', load: 'not-found' }]) test(`bound service activity snapshot preserves manual socket ${manualOutcome?.load ?? 'legacy absent'} across failed activation`, async t => {
  const { admission, root, store, journal } = await control(t);
  const services = serviceIntent();
  if (manualOutcome) services.manualOutcome = manualOutcome;
  await admission.quiesce({ operationId, target });
  await assert.rejects(admission.snapshot({ operationId, services }), { code: 'ADMISSION_PHASE_INVALID' });
  await admission.drained({ operationId });
  await admission.phase({ operationId, phase: 'applying' });
  const saved = await admission.snapshot({ operationId, services });
  assert.deepEqual(saved.previousActive, services);
  assert.deepEqual(JSON.parse(await readFile(join(root, 'admission-v1.json'), 'utf8')).previousActive, services);
  await admission.phase({ operationId, phase: 'recovery-required' });
  const reopened = createAdmissionControl({ root, consumerDigest: CONSUMER_DIGEST, store, journal, protectedRoot: false });
  assert.deepEqual((await reopened.initialize()).previousActive, services);
  const failedActivity = serviceIntent();
  failedActivity.reviewer.active = false; failedActivity.production.active = false;
  assert.deepEqual((await reopened.snapshot({ operationId, services: failedActivity })).previousActive, services);
  await reopened.phase({ operationId, phase: 'applying' });
  assert.deepEqual((await reopened.snapshot({ operationId, services: failedActivity })).previousActive, services);
  await assert.rejects(reopened.snapshot({ operationId: otherOperation, services }), { code: 'ADMISSION_OPERATION_MISMATCH' });
  await reopened.phase({ operationId, phase: 'verified', revision: target });
  await reopened.resume({ operationId });
  assert.equal((await reopened.read()).previousActive, null);
  await reopened.quiesce({ operationId: otherOperation, target });
  assert.equal((await reopened.read()).previousActive, null);
});

test('service snapshot rejects incomplete, unknown or inconsistent states and bounded CLI input rejects duplicate fields', async t => {
  const { admission } = await control(t);
  await admission.quiesce({ operationId, target }); await admission.drained({ operationId });
  await admission.phase({ operationId, phase: 'applying' });
  const incomplete = serviceIntent(); delete incomplete.general;
  const unknown = serviceIntent(); unknown.reviewer.enabled = 'unknown';
  const inconsistent = serviceIntent(); inconsistent.production.load = 'not-found';
  const extra = serviceIntent(); extra.general.secret = 'forbidden';
  const foreignSlot = serviceIntent(); foreignSlot['slot-other'] = { active: true, enabled: 'enabled', load: 'loaded' };
  for (const services of [incomplete, unknown, inconsistent, extra, foreignSlot]) {
    await assert.rejects(admission.snapshot({ operationId, services }), { code: 'ADMISSION_SNAPSHOT_INVALID' });
    assert.equal((await admission.read()).previousActive, null);
  }
  const source = JSON.stringify(serviceIntent());
  assert.deepEqual(await readAdmissionSnapshot([Buffer.from(source)]), serviceIntent());
  await assert.rejects(readAdmissionSnapshot([Buffer.from(source.replace('"active":true', '"active":true,"active":false'))]),
    { code: 'ADMISSION_SNAPSHOT_INVALID' });
  await assert.rejects(readAdmissionSnapshot([Buffer.alloc(4097)]), { code: 'ADMISSION_SNAPSHOT_TOO_LARGE' });
});

for (const active of [true, false]) test(`optional managed App Server preserves original ${active ? 'active' : 'inactive'} intent across recovery`, async t => {
  const { admission, root, store, journal } = await control(t);
  const services = { ...serviceIntent(),
    appServer: { active, enabled: 'disabled', load: 'loaded' },
    appServerSocket: { active, enabled: 'enabled-runtime', load: 'loaded' } };
  await admission.quiesce({ operationId, target }); await admission.drained({ operationId });
  await admission.phase({ operationId, phase: 'applying' });
  await admission.snapshot({ operationId, services });
  await admission.phase({ operationId, phase: 'recovery-required' });
  const reopened = createAdmissionControl({ root, consumerDigest: CONSUMER_DIGEST, store, journal, protectedRoot: false });
  const failed = structuredClone(services);
  failed.appServer.active = false; failed.appServerSocket.active = false;
  assert.deepEqual((await reopened.snapshot({ operationId, services: failed })).previousActive, services);
  assert.deepEqual((await reopened.initialize()).previousActive, services);
});

test('App Server snapshot requires the complete optional pair and retains socket-only intent', async t => {
  const { admission } = await control(t);
  await admission.quiesce({ operationId, target }); await admission.drained({ operationId });
  await admission.phase({ operationId, phase: 'applying' });
  const active = { active: true, enabled: 'enabled', load: 'loaded' };
  const inactive = { active: false, enabled: 'disabled', load: 'loaded' };
  for (const extra of [{ appServer: active }, { appServerSocket: inactive }]) {
    await assert.rejects(admission.snapshot({ operationId, services: { ...serviceIntent(), ...extra } }),
      { code: 'ADMISSION_SNAPSHOT_INVALID' });
  }
  assert.equal((await admission.read()).previousActive, null);
  const services = { ...serviceIntent(), appServer: inactive, appServerSocket: active };
  assert.deepEqual((await admission.snapshot({ operationId, services })).previousActive, services);
});

test('explicit recovery target requires the bound recovery phase and drained records while retaining original service intent', async t => {
  const { admission, store, root } = await control(t);
  const rollback = 'b'.repeat(40);
  await admission.quiesce({ operationId, target });
  await assert.rejects(admission.recoveryTarget({ operationId, target: rollback }), { code: 'ADMISSION_PHASE_INVALID' });
  await admission.drained({ operationId }); await admission.phase({ operationId, phase: 'applying' });
  await admission.snapshot({ operationId, services: serviceIntent() });
  await assert.rejects(admission.recoveryTarget({ operationId, target: rollback }), { code: 'ADMISSION_PHASE_INVALID' });
  await admission.phase({ operationId, phase: 'recovery-required' });
  const pathname = join(root, 'admission-v1.json'); const saved = await readFile(pathname, 'utf8');
  await assert.rejects(admission.recoveryTarget({ operationId: otherOperation, target: rollback }), { code: 'ADMISSION_OPERATION_MISMATCH' });
  await assert.rejects(admission.recoveryTarget({ operationId, target: 'invalid' }), { code: 'ADMISSION_OPERATION_INVALID' });
  const record = { envelope: { version: VERSION, runId: 99, attemptId: 'run-99', route: 'auto', consumerDigest: CONSUMER_DIGEST },
    controllerLifecycle: { version: 1, status: 'active' } };
  await store.put(99, record);
  await assert.rejects(admission.recoveryTarget({ operationId, target: rollback }), { code: 'ADMISSION_NOT_DRAINED' });
  delete record.controllerLifecycle; await store.put(99, record);
  await assert.rejects(admission.recoveryTarget({ operationId, target: rollback }), { code: 'ADMISSION_NOT_DRAINED' });
  assert.equal(await readFile(pathname, 'utf8'), saved);
  record.controllerLifecycle = { version: 1, status: 'complete', child: 'not_started', containment: 'not_required' };
  record.outcome = { status: 'BLOCKED', head: null, prNumber: null, outcomeId: 12 };
  await store.put(99, record);
  const selected = await admission.recoveryTarget({ operationId, target: rollback });
  assert.equal(selected.target, rollback);
  assert.deepEqual(selected.previousActive, serviceIntent());
  await assert.rejects(admission.quiesce({ operationId, target }), { code: 'ADMISSION_TARGET_MISMATCH' });
  await admission.phase({ operationId, phase: 'applying' });
  await admission.phase({ operationId, phase: 'verified', revision: rollback });
  assert.equal((await admission.resume({ operationId })).phase, 'open');
});

test('settled App Server execution has the same maintenance decision across historical result shapes', async t => {
  for (const [step, runId, status] of [[2, 47710465462, 'interrupted'], [4, 48581402818, 'failed']]) {
    for (const changed of [false, true]) await t.test(`Step ${step}, digest ${changed ? 'changed' : 'unchanged'}`, async t => {
      const { admission, store, journal, root, record, saved } = await retainedAppServerAttempt(t, status, runId, step);
      record.controllerLifecycle = { version: 1, status: 'complete', child: saved.execution.child,
        containment: saved.execution.containment, appServer: saved.execution.appServer, recoveredFrom: 'native-inspection' };
      // A settled missing-Outcome attempt can retain the original in-progress
      // runner checkpoint. The later Writer receipt contains the terminal proof.
      saved.execution = { reserved: true, returned: false, appServer: {
        ...saved.execution.appServer, phase: 'turn-starting' } };
      await journal.put(runId, saved);
      const desiredDigest = changed ? 'f'.repeat(64) : CONSUMER_DIGEST;
      const variants = [
        {}, // retained Step 2 and Step 4 shape
        { prNumber: 34, observedPrState: 'merged' }, // no Outcome
        { prNumber: 34, observedPrState: 'open' },
        { outcome: { status: 'invalid', head: 'unverified' } },
        { outcome: { status: 'BLOCKED', head: null, prNumber: null, outcomeId: 12 } },
        { publicationIntent: { head: target }, prIntent: true, commentIntent: { key: 'outcome' }, handoffComplete: false }
      ];
      const baseline = { operationId, target, previousDigest: CONSUMER_DIGEST };
      for (const fields of variants) {
        const historical = { ...record, ...fields };
        await store.put(runId, historical);
        assert.equal((await admission.preflightConsumerTransition({ desiredDigest })).eligible, true);
        await admission.quiesce({ operationId, target });
        assert.equal((await admission.drained({ operationId })).drained, true);
        await admission.checkConsumerTransition(baseline);
        // Both normal and final locked observations use the same operational
        // rule. Neither may repair or reinterpret the attempt's Task result.
        assert.equal((await admission.preflightConsumerTransition({ desiredDigest })).eligible, true);
        assert.deepEqual(await store.get(runId), historical);
        assert.deepEqual(await journal.get(runId), saved);
      }
      await store.put(runId, record);
      await assert.rejects(admission.assertTaskComplete(331), { code: 'PRIOR_EXECUTION_UNRESOLVED' });
      const candidate = createAdmissionControl({ root, store, journal, protectedRoot: false, consumerDigest: desiredDigest });
      assert.equal((await candidate.transitionConsumer(baseline)).consumerDigest, desiredDigest);
      await candidate.phase({ operationId, phase: 'verified', revision: target });
      await candidate.resume({ operationId });
      assert.deepEqual(await store.get(runId), record);
      assert.deepEqual(await journal.get(runId), saved);
    });
  }
});

test('the staged reader upgrades the 851b8f1 gate without applying the installed or 1cda492 result veto', async t => {
  const revisions = ['851b8f1d4fdeef880584aef33870371664235562', '1cda49250af5241f9a74b827aef19723cfc8c577'];
  const readers = [];
  for (const revision of revisions) {
    // The full-history exact-head CI and a normal checkout supply these Git
    // objects. A shallow checkout can still run the synthetic matrix above.
    try { await exec('git', ['cat-file', '-e', `${revision}^{commit}`]); }
    catch { t.skip('Exact installed or affected source object is unavailable'); return; }
    const source = await mkdtemp(join(tmpdir(), 'relay-task-353-source-'));
    t.after(() => rm(source, { recursive: true, force: true }));
    const archive = join(source, 'source.tar');
    await exec('git', ['archive', '--output=' + archive, revision, 'consumer', 'contracts/src', 'controller/src',
      'runtime/src', 'reviewer/src/executable-cr-v2.json', 'deploy/installation-contract.json']);
    await exec('tar', ['-xf', archive, '-C', source]);
    const { capabilities } = JSON.parse(await readFile(join(source, 'deploy/installation-contract.json')));
    assert.ok(capabilities.includes('git-desired-v1'));
    assert.ok(capabilities.includes('predispatch-retention-v1'));
    readers.push((await import(pathToFileURL(join(source, 'controller/src/admission-control.mjs')))).createAdmissionControl);
  }
  const { root, admission, store, journal, record, saved, binding } = await retainedAppServerAttempt(t);
  const desiredDigest = 'f'.repeat(64);
  const inputs = { root, store, journal, protectedRoot: false, consumerDigest: CONSUMER_DIGEST };
  const [installed, affected] = readers.map(create => create(inputs));
  record.controllerLifecycle = { version: 1, status: 'complete', child: saved.execution.child,
    containment: saved.execution.containment, appServer: saved.execution.appServer, recoveredFrom: 'native-inspection' };
  await store.put(binding.runId, record);
  await journal.put(binding.runId, saved);
  // The installed helper still owns quiesce on its original gate. No old
  // status/precheck verdict authorizes cutover or rebinding that gate.
  for (const older of [installed, affected]) {
    assert.equal((await older.preflightConsumerTransition({ desiredDigest })).eligible, false);
    assert.equal((await older.preflightConsumerTransition({ desiredDigest: CONSUMER_DIGEST })).eligible, true);
  }
  assert.equal((await admission.preflightConsumerTransition({ desiredDigest })).eligible, true);
  await installed.quiesce({ operationId, target });
  assert.equal((await admission.drained({ operationId })).drained, true);
  await assert.rejects(affected.checkConsumerTransition({ operationId, target }), { code: 'ADMISSION_NOT_DRAINED' });
  await admission.checkConsumerTransition({ operationId, target });
  const candidate = createAdmissionControl({ ...inputs, consumerDigest: desiredDigest });
  assert.equal((await candidate.transitionConsumer({ operationId, previousDigest: CONSUMER_DIGEST, target })).consumerDigest, desiredDigest);
  await candidate.phase({ operationId, phase: 'applying' });
  await candidate.phase({ operationId, phase: 'verified', revision: target });
  await candidate.resume({ operationId });
  assert.deepEqual(await store.get(binding.runId), record);
  assert.deepEqual(await journal.get(binding.runId), saved);
  await assert.rejects(candidate.complete(binding), { code: 'CONSUMER_CONFIG_CHANGED' });
});

async function retainedAppServerAttempt(t, status = 'failed', runId = 118, step = 2) {
  const gate = await control(t);
  const envelope = { version: VERSION, runId, attemptId: `run-${runId}`, step, route: 'auto',
    backend: 'app-server', consumerDigest: CONSUMER_DIGEST, repository: CONSUMER.repository, issueNumber: 331,
    appServerTarget: { socketPath: '/run/relay-test/control.sock', workspaceRoot: '/srv/relay-test/checkouts' } };
  const record = { envelope, controllerLifecycle: await gate.admission.reserve() };
  const binding = { runId: envelope.runId, attemptId: envelope.attemptId };
  const containment = `turn_${status}`;
  const execution = { reserved: true, returned: true, child: 'started', containment, appServer: {
    phase: 'terminal', attemptId: envelope.attemptId, socketPath: envelope.appServerTarget.socketPath,
    cwd: join(envelope.appServerTarget.workspaceRoot, envelope.attemptId),
    threadId: '12345678-1234-1234-1234-123456789abc', turnId: '12345678-1234-1234-1234-123456789abd',
    status, containment
  } };
  const saved = { version: VERSION, envelope, execution };
  await gate.store.put(binding.runId, record);
  return { ...gate, binding, record, saved };
}

for (const status of ['completed', 'failed', 'interrupted']) {
  test(`App Server ${status} execution can settle before any Outcome`, async t => {
    const { admission, binding, saved, store, journal } = await retainedAppServerAttempt(t, status);
    await admission.quiesce({ operationId, target });
    assert.deepEqual((await admission.status()).active, [binding.runId]);
    assert.equal((await admission.drained({ operationId })).drained, false);

    await journal.put(binding.runId, saved);
    assert.deepEqual(await admission.complete(binding), { complete: true });
    const record = await store.get(binding.runId);
    assert.deepEqual(record.controllerLifecycle, { version: 1, status: 'complete', child: 'started',
      containment: saved.execution.containment, appServer: saved.execution.appServer });
    assert.equal(record.outcome, undefined);
    assert.equal(record.prNumber, undefined);
    assert.deepEqual(await journal.get(binding.runId), saved);
    assert.deepEqual(await admission.complete(binding), { complete: true });
    assert.deepEqual(await store.get(binding.runId), record);
    await admission.assertSlotComplete('primary');
    await assert.rejects(admission.assertTaskComplete(saved.envelope.issueNumber), { code: 'PRIOR_EXECUTION_UNRESOLVED' });

    const drained = await drainAdmission({ operationId, timeout: 1800 }, {
      snapshot: id => admission.drained({ operationId: id }),
      wait: () => assert.fail('A settled App Server attempt must not delay maintenance')
    });
    assert.equal(drained.drained, true);
    assert.deepEqual(drained.active, []);
    assert.deepEqual(drained.unknown, []);
  });
}

test('App Server settlement releases its slot and maintenance while preserving comment recovery evidence', async t => {
  const { admission, binding, record, saved, store, journal } = await retainedAppServerAttempt(t);
  record.commentIntent = { kind: 'outcome' };
  await store.put(binding.runId, record);
  await journal.put(binding.runId, saved);
  assert.deepEqual(await admission.complete(binding), { complete: true });
  await admission.assertSlotComplete('primary');
  const settled = await store.get(binding.runId);
  assert.deepEqual(settled.commentIntent, record.commentIntent);
  assert.equal(settled.outcome, undefined);
  await admission.quiesce({ operationId, target });
  const inventory = await admission.status();
  assert.deepEqual(inventory.active, []);
  assert.deepEqual(inventory.unknown, []);
  assert.equal((await admission.drained({ operationId })).drained, true);
  await assert.rejects(admission.assertAppServerAttemptsSettled(saved.envelope.issueNumber), { code: 'PRIOR_EXECUTION_UNRESOLVED' });
});

test('an App Server return with contradictory native binding is unknown and does not become an active drain wait', async t => {
  const { admission, binding, record, saved, store, journal } = await retainedAppServerAttempt(t);
  saved.execution.appServer.cwd = join(saved.envelope.appServerTarget.workspaceRoot, 'run-foreign');
  await journal.put(binding.runId, saved);
  await assert.rejects(admission.complete(binding), { code: 'ADMISSION_COMPLETION_UNKNOWN' });
  assert.deepEqual(await store.get(binding.runId), record);
  await assert.rejects(admission.assertSlotComplete('primary'), { code: 'EXECUTION_SLOT_UNAVAILABLE' });
  await admission.quiesce({ operationId, target });
  const inventory = await admission.status();
  assert.deepEqual(inventory.active, []);
  assert.deepEqual(inventory.unknown, [binding.runId]);
  await assert.rejects(drainAdmission({ operationId, timeout: 1800 }, {
    snapshot: id => admission.drained({ operationId: id }),
    wait: () => assert.fail('Contradictory execution evidence must stop drain immediately')
  }), { code: 'ADMISSION_DRAIN_UNKNOWN' });
});

test('a terminal App Server checkpoint with a lost controller receipt requires reconciliation without a drain wait', async t => {
  const { admission, binding, journal, saved } = await retainedAppServerAttempt(t);
  await journal.put(binding.runId, { ...saved, execution: { ...saved.execution, returned: false } });
  await admission.quiesce({ operationId, target });
  await assert.rejects(admission.drained({ operationId }), error => {
    assert.equal(error.code, 'ADMISSION_DRAIN_UNKNOWN');
    assert.deepEqual(error.details.inventory.unknown, [binding.runId]);
    return true;
  });
  await assert.rejects(admission.complete(binding), { code: 'ADMISSION_COMPLETION_UNKNOWN' });
});

test('a live App Server controller holds drain while a returned turn is still being finalized', async t => {
  const { admission, binding, journal } = await retainedAppServerAttempt(t);
  journal.withExistingControllerLock = () => {
    throw Object.assign(new Error('held by original controller'), { code: 'ATTEMPT_CONTROLLER_BUSY' });
  };
  await admission.quiesce({ operationId, target });
  const held = await admission.drained({ operationId });
  assert.equal(held.drained, false);
  assert.deepEqual(held.active, [binding.runId]);
  assert.deepEqual(held.unknown, []);
});

test('a live publication between Writer calls blocks final replacement even after terminal containment', async t => {
  const { admission, binding, record, saved, store, journal, root } = await retainedAppServerAttempt(t);
  const lock = join(root, 'original-controller.lock');
  journal.withExistingControllerLock = async (e, action) => {
    assert.deepEqual(e, saved.envelope);
    return withStoreLock(lock, action, { busyCode: 'ATTEMPT_CONTROLLER_BUSY' });
  };
  await journal.put(binding.runId, saved);
  await admission.complete(binding);
  const contained = await store.get(binding.runId);
  contained.publicationIntent = { head: target };
  await store.put(binding.runId, contained);
  await admission.quiesce({ operationId, target });
  assert.equal((await admission.drained({ operationId })).drained, true);
  const next = createAdmissionControl({ root, store, journal, protectedRoot: false, consumerDigest: 'f'.repeat(64) });
  await withStoreLock(lock, async () => {
    for (const desiredDigest of [CONSUMER_DIGEST, 'f'.repeat(64)]) {
      assert.deepEqual((await admission.preflightConsumerTransition({ desiredDigest })).active, [binding.runId]);
    }
    assert.equal((await admission.drained({ operationId })).drained, false);
    await assert.rejects(admission.checkConsumerTransition({ operationId, target }), { code: 'ADMISSION_NOT_DRAINED' });
    await assert.rejects(next.transitionConsumer({ operationId, previousDigest: CONSUMER_DIGEST, target }),
      { code: 'ADMISSION_NOT_DRAINED' });
  });
  const conflicting = structuredClone(contained);
  conflicting.controllerLifecycle.appServer.cwd += '-different';
  await store.put(binding.runId, conflicting);
  for (const desiredDigest of [CONSUMER_DIGEST, 'f'.repeat(64)]) {
    assert.deepEqual((await admission.preflightConsumerTransition({ desiredDigest })).unknown, [binding.runId]);
  }
  await assert.rejects(admission.checkConsumerTransition({ operationId, target }), { code: 'ADMISSION_NOT_DRAINED' });
  await store.put(binding.runId, contained);
  await admission.checkConsumerTransition({ operationId, target });
  assert.deepEqual(await store.get(binding.runId), contained);
  assert.deepEqual(await journal.get(binding.runId), saved);
});

test('the original controller lock distinguishes live dispatch from an abandoned nonterminal checkpoint', async t => {
  const { admission, binding, record, saved, store, journal, root } = await retainedAppServerAttempt(t);
  const lock = join(root, 'original-controller.lock');
  journal.withExistingControllerLock = async (e, action) => {
    assert.deepEqual(e, saved.envelope);
    return withStoreLock(lock, action, { busyCode: 'ATTEMPT_CONTROLLER_BUSY' });
  };
  await admission.quiesce({ operationId, target });
  const inventory = () => admission.status();
  const assertActive = async () => {
    const { active, unknown } = await inventory();
    assert.deepEqual(active, [binding.runId]);
    assert.deepEqual(unknown, []);
  };
  await assertActive(); // Writer reserved admission before the runner journal exists.

  const checkpoint = {
    phase: 'turn-starting', attemptId: binding.attemptId, socketPath: saved.execution.appServer.socketPath,
    cwd: saved.execution.appServer.cwd, threadId: saved.execution.appServer.threadId
  };
  const interrupted = { ...saved, execution: { reserved: true, returned: false, appServer: checkpoint }, diagnostic: null };
  await withStoreLock(lock, async () => {
    await journal.put(binding.runId, { ...saved, execution: null, diagnostic: null });
    await assertActive();
    await journal.put(binding.runId, interrupted);
    await assertActive();
  });

  await assert.rejects(drainAdmission({ operationId, timeout: 1800 }, {
    snapshot: id => admission.drained({ operationId: id }),
    wait: () => assert.fail('An abandoned checkpoint must stop drain immediately')
  }), error => {
    assert.equal(error.code, 'ADMISSION_DRAIN_UNKNOWN');
    assert.deepEqual(error.details.inventory.active, []);
    assert.deepEqual(error.details.inventory.unknown, [binding.runId]);
    return true;
  });
  await assert.rejects(admission.assertSlotComplete('primary'), error => {
    assert.equal(error.code, 'EXECUTION_SLOT_UNAVAILABLE');
    assert.equal(error.details.slotConflict.state, 'unknown');
    return true;
  });
  await assert.rejects(admission.assertTaskComplete(saved.envelope.issueNumber), { code: 'PRIOR_EXECUTION_UNRESOLVED' });
  assert.deepEqual(await store.get(binding.runId), record);
  assert.deepEqual(await journal.get(binding.runId), interrupted);
});

test('historical App Server inspection and settlement retain the original journal and effects', async t => {
  const { admission, binding, record, saved, store, journal } = await retainedAppServerAttempt(t);
  const evidence = { child: saved.execution.child, containment: saved.execution.containment, appServer: saved.execution.appServer };
  const checkpoint = { ...evidence.appServer, phase: 'turn-starting' };
  delete checkpoint.turnId; delete checkpoint.status; delete checkpoint.containment;
  saved.execution = { reserved: true, returned: false, appServer: checkpoint };
  record.commentIntent = { kind: 'outcome' };
  await store.put(binding.runId, record);
  await journal.put(binding.runId, saved);
  const calls = [];
  journal.withExistingControllerLock = async (e, run) => {
    assert.deepEqual(e, saved.envelope);
    calls.push('lock');
    try { return await run(); }
    finally { calls.push('unlock'); }
  };
  const request = { runId: binding.runId, task: saved.envelope.issueNumber, step: saved.envelope.step,
    checkRun: async e => { assert.deepEqual(e, saved.envelope); calls.push('terminal-run'); },
    beforeSettle: async e => { assert.deepEqual(e, saved.envelope); calls.push('retire-credentials'); },
    inspect: async (e, native) => {
      assert.deepEqual(e, saved.envelope);
      assert.deepEqual(native, checkpoint);
      calls.push('inspect');
      return evidence;
    }
  };
  const expected = { runId: request.runId, task: request.task, step: request.step, attemptId: binding.attemptId,
    child: 'started', containment: 'turn_failed', threadId: evidence.appServer.threadId,
    turnId: evidence.appServer.turnId, latestTurnId: evidence.appServer.turnId,
    publicationPending: true, outcomePresent: false };
  await assert.rejects(admission.reconcileAppServer({ ...request, step: request.step + 1, settle: true }),
    { code: 'APP_SERVER_SETTLEMENT_BINDING_CHANGED' });
  assert.deepEqual(calls, []);
  assert.deepEqual(await admission.reconcileAppServer({ ...request, settle: false }), { ...expected, settled: false });
  assert.deepEqual(await store.get(binding.runId), record);
  assert.deepEqual(await admission.reconcileAppServer({ ...request, settle: true }), { ...expected, settled: true });
  assert.deepEqual(await store.get(binding.runId), { ...record,
    controllerLifecycle: { version: 1, status: 'complete', ...evidence, recoveredFrom: 'native-inspection' } });
  assert.deepEqual(await journal.get(binding.runId), saved);
  await admission.assertSlotComplete('primary');
  await admission.quiesce({ operationId, target });
  assert.equal((await admission.drained({ operationId })).drained, true);
  assert.deepEqual(await admission.reconcileAppServer({ ...request, settle: true }), { ...expected, settled: true });
  const pass = ['lock', 'terminal-run', 'inspect', 'terminal-run'];
  assert.deepEqual(calls, [...pass, 'unlock', ...pass, 'retire-credentials', 'unlock', 'lock', 'unlock']);
});

test('historical App Server reconciliation leaves the reservation intact without terminal native proof', async t => {
  const { admission, binding, record, saved, store, journal } = await retainedAppServerAttempt(t);
  await journal.put(binding.runId, saved);
  journal.withExistingControllerLock = async (_envelope, run) => run();
  const request = { runId: binding.runId, task: saved.envelope.issueNumber, step: saved.envelope.step, settle: true };
  const stop = code => { throw Object.assign(new Error(code), { code }); };
  await assert.rejects(admission.reconcileAppServer({ ...request,
    checkRun: () => stop('APP_SERVER_SETTLEMENT_RUN_ACTIVE'), inspect: () => assert.fail('Do not inspect a live run')
  }), { code: 'APP_SERVER_SETTLEMENT_RUN_ACTIVE' });
  await assert.rejects(admission.reconcileAppServer({ ...request,
    checkRun: () => {}, inspect: () => stop('APP_SERVER_SETTLEMENT_UNPROVEN')
  }), { code: 'APP_SERVER_SETTLEMENT_UNPROVEN' });
  await assert.rejects(admission.reconcileAppServer({ ...request, checkRun: () => {},
    inspect: () => ({ ...saved.execution, containment: 'turn_interrupted',
      appServer: { ...saved.execution.appServer, containment: 'turn_interrupted', status: 'interrupted' } })
  }), { code: 'APP_SERVER_SETTLEMENT_EVIDENCE_CHANGED' });
  assert.deepEqual(await store.get(binding.runId), record);
  assert.deepEqual(await journal.get(binding.runId), saved);
});

test('quiesce denies new automatic admission before label consumption, journal reservation or GitHub mutation', async t => {
  let recordStore; let readyIssue;
  await assert.rejects(fixtureWithGate(t, { labelLaunch: true, beforeAdmission: async ({ admissionControl, store, issue }) => {
    recordStore = store; readyIssue = issue;
    await admissionControl.quiesce({ operationId, target });
  } }), { code: 'ADMISSION_QUIESCED' });
  assert.deepEqual(await recordStore.all(), []);
  assert.ok(readyIssue.labels.some(label => label.name === 'codex-ready-auto'));
});

test('quiesce allows the existing admitted automatic controller to finish through Writer publication and containment', async t => {
  const f = await fixtureWithGate(t); const gate = f.admissionControl;
  assert.deepEqual((await f.store.get(f.envelope.runId)).controllerLifecycle, { version: 1, status: 'active' });
  await gate.quiesce({ operationId, target });
  assert.deepEqual((await gate.status()).active, [f.envelope.runId]);
  assert.equal((await gate.drained({ operationId })).drained, false);
  const returned = await runAttempt({ ...f, execute: async () => {
    await f.commit(); return { version: VERSION, attemptId: f.envelope.attemptId,
      child: 'started', containment: 'reaped', result: { status: 'success', summary: 'completed', validation: [] } };
  } });
  assert.equal(returned.status, 'IMPLEMENTED_PENDING_FRESH_REVIEW');
  // Ready is returned only after the durable journal and controller completion.
  assert.equal(returned.draft, false);
  assert.deepEqual((await gate.status()).active, []);
  await gate.complete({ runId: f.envelope.runId, attemptId: f.envelope.attemptId });
  assert.deepEqual((await gate.status()).active, []);
  assert.equal((await gate.drained({ operationId })).drained, true);
  assert.equal(f.pushes(), 1);
  await gate.complete({ runId: f.envelope.runId, attemptId: f.envelope.attemptId });
  assert.equal(f.pushes(), 1);
});

test('consumed ready reservation stays held through preflight and clears only with terminal controller evidence', async t => {
  const f = await fixtureWithGate(t, { labelLaunch: true }); const gate = f.admissionControl;
  const admitted = await f.store.get(f.envelope.runId);
  assert.equal(admitted.readyConsumed, true);
  assert.ok(admitted.predispatchPending);
  await gate.quiesce({ operationId, target });
  const pending = await gate.status();
  assert.deepEqual(pending.active, [f.envelope.runId]);
  assert.deepEqual(pending.unknown, []);
  assert.deepEqual((await gate.drained({ operationId })).drained, false);
  const returned = await runAttempt({ ...f, execute: async () => {
    await f.commit(); return { version: VERSION, attemptId: f.envelope.attemptId,
      child: 'started', containment: 'reaped', result: { status: 'success', summary: 'completed', validation: [] } };
  } });
  assert.equal(returned.status, 'IMPLEMENTED_PENDING_FRESH_REVIEW');
  const completed = await f.store.get(f.envelope.runId);
  assert.equal(completed.predispatchPending, undefined);
  assert.deepEqual(completed.controllerLifecycle, { version: 1, status: 'complete', child: 'started', containment: 'reaped' });
  assert.deepEqual((await gate.status()).unknown, []);
  assert.deepEqual((await gate.status()).active, []);

  completed.predispatchPending = { version: 1, projectionFrom: [] };
  await f.store.put(f.envelope.runId, completed);
  await gate.complete({ runId: f.envelope.runId, attemptId: f.envelope.attemptId });
  assert.equal((await f.store.get(f.envelope.runId)).predispatchPending, undefined);
});

test('failed Ready handoff preserves exact recovery while the contained controller can drain', async t => {
  const f = await fixtureWithGate(t); const gate = f.admissionControl; const ready = f.api.ready;
  f.api.ready = async () => { throw Object.assign(new Error('Ready failed'), { code: 'READY_MUTATION_FAILED' }); };
  const args = { ...f, execute: async () => {
    await f.commit(); return { version: VERSION, attemptId: f.envelope.attemptId,
      child: 'started', containment: 'reaped', result: { status: 'success' } };
  } };
  await assert.rejects(runAttempt(args), { code: 'READY_MUTATION_FAILED' });
  assert.deepEqual((await gate.status()).unknown, []);
  await gate.quiesce({ operationId, target });
  assert.equal((await gate.drained({ operationId })).drained, true);
  f.api.ready = ready;
  assert.equal((await runAttempt(args)).draft, false);
  assert.equal((await gate.drained({ operationId })).drained, true);
  assert.equal(f.pushes(), 1); assert.equal(f.comments.length, 1);
});

test('manual handoff remains available while automatic admission is quiesced', async t => {
  const f = await fixtureWithGate(t, { route: 'manual', beforeAdmission: ({ admissionControl }) => admissionControl.quiesce({ operationId, target }) });
  assert.equal((await runAttempt({ ...f })).status, 'handed-off');
  assert.deepEqual((await f.admissionControl.status()).active, []);
  assert.equal(f.comments.length, 1);
});

test('unknown execution blocks drain and resume until legacy containment can be established', async t => {
  const f = await fixtureWithGate(t); const gate = f.admissionControl;
  await gate.quiesce({ operationId, target });
  const record = await f.store.get(f.envelope.runId);
  record.outcome = { status: 'BLOCKED', head: null, prNumber: null, outcomeId: 12 };
  await f.store.put(f.envelope.runId, record);
  await f.journal.put(f.envelope.runId, { version: VERSION, envelope: f.envelope,
    execution: { reserved: true, returned: false, child: 'unknown', containment: 'unknown' }, outcome: record.outcome });
  await assert.rejects(gate.complete({ runId: f.envelope.runId, attemptId: f.envelope.attemptId }), { code: 'ADMISSION_COMPLETION_UNKNOWN' });
  await assert.rejects(gate.drained({ operationId }), { code: 'ADMISSION_DRAIN_UNKNOWN' });
  delete record.controllerLifecycle;
  await f.store.put(f.envelope.runId, record);
  await assert.rejects(gate.drained({ operationId }), { code: 'ADMISSION_DRAIN_UNKNOWN' });
  const saved = await f.journal.get(f.envelope.runId);
  saved.execution = { reserved: true, returned: true, child: 'started', containment: 'reaped' };
  await f.journal.put(f.envelope.runId, saved);
  assert.equal((await gate.drained({ operationId })).drained, true);
  await gate.complete({ runId: f.envelope.runId, attemptId: f.envelope.attemptId });
  assert.equal((await f.store.get(f.envelope.runId)).controllerLifecycle.status, 'complete');
  record.publicationIntent = { previous: null, head: target };
  await f.store.put(f.envelope.runId, record);
  await assert.rejects(gate.resume({ operationId }), { code: 'ADMISSION_VERIFICATION_REQUIRED' });
  await gate.phase({ operationId, phase: 'verified', revision: target });
  assert.equal((await gate.resume({ operationId })).phase, 'open');
  assert.deepEqual(await f.store.get(f.envelope.runId), record);
});

test('contained pre-child terminal decisions release only after a matching terminal journal exists', async t => {
  const f = await fixtureWithGate(t); const gate = f.admissionControl;
  const broker = { invoke: request => request.operation === 'preflight'
    ? Promise.reject(Object.assign(new Error('STARTING_STATE_MISMATCH'), { code: 'STARTING_STATE_MISMATCH' }))
    : f.broker.invoke(request) };
  const outcome = await runAttempt({ ...f, broker, execute: () => assert.fail('preflight failure must not launch') });
  assert.equal(outcome.status, 'BLOCKED');
  await gate.complete({ runId: f.envelope.runId, attemptId: f.envelope.attemptId });
  assert.deepEqual((await f.store.get(f.envelope.runId)).controllerLifecycle,
    { version: 1, status: 'complete', child: 'not_started', containment: 'not_required' });
});

function legacyPublication() {
  const record = {
    envelope: { version: VERSION, runId: 99, attemptId: 'run-99', route: 'auto', consumerDigest: CONSUMER_DIGEST,
      target: 'issue', number: 27, issueNumber: 27 },
    prIntent: true, publicationIntent: null, commentIntent: null, publishedHead: target, finalHead: null,
    outcome: { status: 'BLOCKED', head: target, prNumber: 38, outcomeId: 12 }
  };
  const saved = { version: VERSION, envelope: structuredClone(record.envelope),
    execution: { reserved: true, returned: true, child: 'started', containment: 'reaped' },
    outcome: structuredClone(record.outcome) };
  return { record, saved };
}

test('legacy PR creation is resolved by matching terminal journal and exact published head without rewriting receipts', async t => {
  for (const status of ['BLOCKED', 'IMPLEMENTED_PENDING_FRESH_REVIEW']) {
    const { admission, store, journal } = await control(t);
    const { record, saved } = legacyPublication();
    record.outcome.status = saved.outcome.status = status;
    if (status === 'IMPLEMENTED_PENDING_FRESH_REVIEW') record.finalHead = target;
    await store.put(99, record); await journal.put(99, saved);
    assert.deepEqual((await admission.status()).unknown, []);
    assert.deepEqual(await store.get(99), record);
    assert.deepEqual(await journal.get(99), saved);
    await admission.quiesce({ operationId, target });
    assert.equal((await admission.drained({ operationId })).drained, true);
    await admission.complete({ runId: 99, attemptId: 'run-99' });
    assert.deepEqual((await admission.status()).unknown, []);
    assert.equal((await admission.drained({ operationId })).drained, true);
    assert.deepEqual(await store.get(99), record);
    assert.deepEqual(await journal.get(99), saved);
  }
});

test('legacy publication retains strict receipt validation while maintenance uses containment', async t => {
  const cases = [
    ['missing terminal journal', (_, state) => { state.saved = null; }],
    ['different journal envelope', (_, state) => { state.saved.envelope.attemptId = 'run-100'; }],
    ['different terminal PR', (_, state) => { state.saved.outcome.prNumber = 39; }],
    ['different terminal head', (_, state) => { state.saved.outcome.head = 'b'.repeat(40); }],
    ['different terminal Outcome', (_, state) => { state.saved.outcome.outcomeId = 13; }],
    ['missing PR receipt', record => { record.outcome.prNumber = null; }],
    ['invalid Outcome receipt', record => { record.outcome.outcomeId = 0; }],
    ['missing published head', record => { record.publishedHead = null; }],
    ['different published head', record => { record.publishedHead = 'b'.repeat(40); }],
    ['invalid published head', record => { record.publishedHead = record.outcome.head = 'invalid'; }],
    ['conflicting resolved PR', record => { record.prNumber = 39; }],
    ['invalid resolved PR', record => { record.prNumber = 0; }],
    ['explicit unresolved PR', record => { record.prNumber = null; }],
    ['invalid PR intent', record => { record.prIntent = 'true'; }],
    ['new controller reservation', record => { record.controllerLifecycle = { version: 1, status: 'active' }; }],
    ['pending push', record => { record.publicationIntent = { previous: null, head: target }; }],
    ['pending comment', record => { record.commentIntent = { key: 'outcome', number: 38 }; }],
    ['inconsistent final head', record => { record.finalHead = target; }],
    ['missing successful final head', record => { record.outcome.status = 'IMPLEMENTED_PENDING_FRESH_REVIEW'; }],
    ['unknown child', (_, state) => { state.saved.execution.child = 'unknown'; }],
    ['unknown containment', (_, state) => { state.saved.execution.containment = 'unknown'; }],
    ['unreturned execution', (_, state) => { state.saved.execution.returned = false; }]
  ];
  for (const [name, mutate] of cases) {
    await t.test(name, async t => {
      const { admission, store, journal } = await control(t);
      const state = legacyPublication();
      mutate(state.record, state);
      // Changes to the Writer receipt alone remain mirrored unless the case
      // specifically exercises conflicting journal identity.
      if (state.saved && !name.startsWith('different terminal')) state.saved.outcome = structuredClone(state.record.outcome);
      await store.put(99, state.record);
      if (state.saved) await journal.put(99, state.saved);
      const unknown = ['missing terminal journal', 'different journal envelope',
        'unknown child', 'unknown containment', 'unreturned execution'].includes(name);
      assert.deepEqual((await admission.status()).unknown, unknown ? [99] : []);
      await admission.quiesce({ operationId, target });
      if (unknown) await assert.rejects(admission.drained({ operationId }), { code: 'ADMISSION_DRAIN_UNKNOWN' });
      else assert.equal((await admission.drained({ operationId })).drained, true);
      await assert.rejects(admission.complete({ runId: 99, attemptId: 'run-99' }), { code: 'ADMISSION_COMPLETION_UNKNOWN' });
      assert.deepEqual(await store.get(99), state.record);
    });
  }
});

test('unsafe, malformed, missing or differently bound gate state never implies admission is open', async t => {
  const { admission, root } = await control(t);
  const pathname = join(root, 'admission-v1.json'); const source = await readFile(pathname, 'utf8');
  await writeFile(pathname, source.replace('"phase":"open"', '"phase":"open","phase":"open"'));
  await assert.rejects(admission.assertOpen(), { code: 'ADMISSION_STATE_INVALID' });
  await writeFile(pathname, source.replace(CONSUMER_DIGEST, 'b'.repeat(64)));
  await assert.rejects(admission.assertOpen(), { code: 'CONSUMER_CONFIG_CHANGED' });
  await writeFile(pathname, JSON.stringify({ ...JSON.parse(source), phase: 'verified', operationId, target, verifiedRevision: 'b'.repeat(40) }));
  await assert.rejects(admission.read(), { code: 'ADMISSION_STATE_INVALID' });
  await writeFile(pathname, source); await chmod(pathname, 0o666);
  await assert.rejects(admission.assertOpen(), { code: 'ADMISSION_STATE_UNSAFE' });
  await rm(pathname); await symlink('/dev/null', pathname);
  await assert.rejects(admission.assertOpen(), { code: 'ADMISSION_STATE_UNREADABLE' });
  await rm(pathname);
  await assert.rejects(admission.assertOpen(), { code: 'ADMISSION_STATE_MISSING' });
});

test('bounded drain releases its snapshot lock while waiting and cannot imply success on timeout', async () => {
  let clock = 0; let calls = 0;
  const snapshot = async () => ({ drained: ++calls === 3 });
  assert.equal((await drainAdmission({ operationId, timeout: 3 }, { snapshot, now: () => clock, wait: async ms => { clock += ms; } })).drained, true);
  clock = 0;
  await assert.rejects(drainAdmission({ operationId, timeout: 2 }, { snapshot: async () => ({ drained: false }),
    now: () => clock, wait: async ms => { clock += ms; } }), { code: 'ADMISSION_DRAIN_TIMEOUT' });
  assert.equal(clock, 2000);
});

test('drain permits a retained-history snapshot longer than five seconds within its deadline', async () => {
  const result = await drainAdmission({ operationId, timeout: 15 }, {
    snapshot: (operation, remaining) => readDrainSnapshot(operation, remaining, {
      execute: (file, args, options) => {
        assert.equal(file, '/usr/bin/flock');
        assert.deepEqual(args.slice(0, 2), ['-w', '1']);
        assert.deepEqual(args.slice(-3), ['drain-check', '--operation', operationId]);
        assert.equal(options.env.RELAY_REPOSITORY, CONSUMER.repository);
        assert.equal(options.maxBuffer, 1024 * 1024);
        // Exercise execFile's real timeout behavior rather than just inspecting
        // the configured number. The old five-second cap kills this reader.
        return exec(process.execPath, ['-e',
          'setTimeout(() => console.log(JSON.stringify({drained:true,active:[],unknown:[]})), 5200)'], options);
      }
    })
  });
  assert.deepEqual(result, { drained: true, active: [], unknown: [] });
});

test('drain snapshot retains deadline, contention and fail-closed error handling', async () => {
  await assert.rejects(readDrainSnapshot(operationId, 50, {
    execute: (_file, _args, options) => exec(process.execPath, ['-e', 'setTimeout(() => {}, 1000)'], options)
  }), { code: 'ADMISSION_DRAIN_STATUS_UNAVAILABLE' });
  const reject = error => ({ execute: async () => { throw error; } });
  assert.deepEqual(await readDrainSnapshot(operationId, 1000, reject({ code: 1, stdout: '', stderr: '' })),
    { drained: false });
  await assert.rejects(readDrainSnapshot(operationId, 1000,
    reject({ code: 1, stderr: '{"code":"ADMISSION_DRAIN_UNKNOWN"}' })), { code: 'ADMISSION_DRAIN_UNKNOWN' });
  for (const error of [{ code: 2 }, { code: 1, stderr: 'unreadable' }, { code: 1, stdout: 'partial' }]) {
    await assert.rejects(readDrainSnapshot(operationId, 1000, reject(error)),
      { code: 'ADMISSION_DRAIN_STATUS_UNAVAILABLE' });
  }
  await assert.rejects(readDrainSnapshot(operationId, 1000, { execute: async () => ({ stdout: '{' }) }),
    { code: 'ADMISSION_DRAIN_STATUS_UNAVAILABLE' });
});

test('long drain emits bounded counts every thirty seconds without exposing attempt identities or changing its result', async () => {
  let clock = 0; const progress = [];
  const value = await drainAdmission({ operationId, timeout: 70 }, {
    snapshot: async () => ({ drained: clock >= 65000, active: ['private-attempt-a', 'private-attempt-b'], unknown: [] }),
    now: () => clock, wait: async ms => { clock += ms; }, reportProgress: value => progress.push(value)
  });
  assert.equal(value.drained, true);
  assert.deepEqual(progress, [
    { phase: 'drain', active: 2, unknown: 0, pending: 'none', reason: 'waiting-for-controllers', elapsedSeconds: 0 },
    { phase: 'drain', active: 2, unknown: 0, pending: 'none', reason: 'waiting-for-controllers', elapsedSeconds: 30 },
    { phase: 'drain', active: 2, unknown: 0, pending: 'none', reason: 'waiting-for-controllers', elapsedSeconds: 60 },
    { phase: 'drain', active: 2, unknown: 0, pending: 'none', reason: 'drained', elapsedSeconds: 65 }
  ]);
  assert.doesNotMatch(JSON.stringify(progress), /private-attempt|12345678/);
});

test('drain reports two independently finishing controllers and the verified final gate transition promptly', async () => {
  let clock = 0; const progress = [];
  const identities = [{ task: 244, step: 1, runId: 111 }, { task: 245, step: 3, runId: 222 }];
  await drainAdmission({ operationId, timeout: 5 }, { now: () => clock,
    wait: async ms => { clock += ms; }, reportProgress: value => progress.push(value),
    snapshot: async () => {
      const pending = clock < 1000 ? identities : clock < 2000 ? identities.slice(1) : [];
      return { active: pending.map(item => item.runId), unknown: [], pending, drained: pending.length === 0 };
    } });
  assert.deepEqual(progress.map(value => [value.active, value.elapsedSeconds, value.pending, value.reason]), [
    [2, 0, 'Task-244/Step-1/run-111,Task-245/Step-3/run-222', 'waiting-for-controllers'],
    [1, 1, 'Task-245/Step-3/run-222', 'waiting-for-controllers'], [0, 2, 'none', 'drained']
  ]);
  assert.doesNotMatch(JSON.stringify(progress), /task.*success|completed/i);
});

test('unknown drain inventory reports the actual blocker before preserving the original stop', async () => {
  const progress = [];
  await assert.rejects(drainAdmission({ operationId, timeout: 5 }, {
    reportProgress: value => progress.push(value), snapshot: async () => {
      throw Object.assign(new Error('uncontained original attempt'), { code: 'ADMISSION_DRAIN_UNKNOWN',
        details: { inventory: { active: [11], unknown: [22], pending: [{ task: 244, step: 1, runId: 11 }] } } });
    } }), { code: 'ADMISSION_DRAIN_UNKNOWN' });
  assert.equal(progress[0].active, 1); assert.equal(progress[0].unknown, 1);
  assert.equal(progress[0].reason, 'inventory-unknown');
  assert.equal(progress[0].pending, 'Task-244/Step-1/run-11');
});

test('root lifecycle CLI accepts only bounded fixed command arguments', () => {
  assert.deepEqual(parseAdmissionArguments(['quiesce', '--operation', operationId, '--target', target]),
    { command: 'quiesce', options: { operationId, target } });
  assert.equal(parseAdmissionArguments(['drain', '--operation', operationId, '--timeout', '1800']).options.timeout, 1800);
  assert.deepEqual(parseAdmissionArguments(['snapshot', '--operation', operationId]), { command: 'snapshot', options: { operationId } });
  assert.deepEqual(parseAdmissionArguments(['recovery-target', '--operation', operationId, '--target', target]),
    { command: 'recovery-target', options: { operationId, target } });
  assert.throws(() => parseAdmissionArguments(['drain', '--operation', operationId, '--timeout', '0']), { code: 'ADMISSION_TIMEOUT_INVALID' });
  assert.throws(() => parseAdmissionArguments(['status', '--root', '/tmp/untrusted']), { code: 'ADMISSION_ARGUMENTS_INVALID' });
  assert.throws(() => parseAdmissionArguments(['resume', '--operation', operationId, '--operation', otherOperation]), { code: 'ADMISSION_ARGUMENTS_INVALID' });
});

test('quiesced routing warning reports known absence of a worker without inventing a terminal Outcome', async () => {
  const output = []; const warnings = [];
  assert.equal(await reportRoutingResult(async () => ({ status: 'BLOCKED', code: 'ADMISSION_QUIESCED' }),
    { write: value => output.push(value), writeError: value => warnings.push(value) }), 1);
  assert.match(warnings[0], /admission gate is closed/);
  assert.match(warnings[0], /Codex child did not start/);
  assert.doesNotMatch(warnings[0], /terminal Outcome/);
  assert.equal(JSON.parse(output[0]).code, 'ADMISSION_QUIESCED');
});

test('real shared flock serializes quiesce against automatic reservation before record mutation', async t => {
  const { root, admission } = await control(t);
  const module = new URL('../src/admission-control.mjs', import.meta.url).href;
  const attemptStore = new URL('../src/attempt-store.mjs', import.meta.url).href;
  const script = join(root, 'race.mjs'); const lock = join(root, 'publication-v2.lock');
  await writeFile(script, `import { createAdmissionControl, verifiedPendingLocation } from ${JSON.stringify(module)};
import { createAttemptStore } from ${JSON.stringify(attemptStore)};
import { writeFile, access } from 'node:fs/promises';
import { setTimeout } from 'node:timers/promises';
const root = ${JSON.stringify(root)};
const store = createAttemptStore(root + '/publication-v2');
const gate = createAdmissionControl({ root, consumerDigest: ${JSON.stringify(CONSUMER_DIGEST)}, store, journal: createAttemptStore(root + '/journal'), protectedRoot: false });
if (process.argv[2] === 'reserve') {
  const controllerLifecycle = await gate.reserve();
  await writeFile(root + '/reserved-lock-held', 'yes');
  while (!await access(root + '/release-reservation').then(() => true, () => false)) await setTimeout(10);
  await store.put(99, { envelope: { version: 2, repository: ${JSON.stringify(CONSUMER.repository)}, runId: 99, attemptId: 'run-99', consumerDigest: ${JSON.stringify(CONSUMER_DIGEST)}, route: 'auto' }, controllerLifecycle });
} else if (process.argv[2] === 'quiesce') {
  await gate.quiesce({ operationId: ${JSON.stringify(operationId)}, target: ${JSON.stringify(target)} });
} else {
  try { await gate.reserve(); process.exitCode = 20; } catch (error) { if (error.code !== 'ADMISSION_QUIESCED') throw error; }
}
`);
  const childEnv = { ...process.env };
  const first = spawn('/usr/bin/flock', [lock, process.execPath, script, 'reserve'], { env: childEnv, stdio: ['ignore', 'pipe', 'pipe'] });
  t.after(() => { if (first.exitCode === null) first.kill('SIGKILL'); });
  let ready = false;
  for (let i = 0; i < 200; i++) {
    ready = await readFile(join(root, 'reserved-lock-held'), 'utf8').then(() => true, () => false);
    if (ready) break;
    await setTimeout(10);
  }
  assert.equal(ready, true);
  const quiesce = exec('/usr/bin/flock', [lock, process.execPath, script, 'quiesce'], { env: childEnv });
  await setTimeout(40);
  assert.equal((await admission.read()).phase, 'open');
  const closed = once(first, 'close');
  await writeFile(join(root, 'release-reservation'), 'yes');
  assert.equal((await closed)[0], 0);
  await quiesce;
  const gate = createAdmissionControl({ root, consumerDigest: CONSUMER_DIGEST,
    store: createAttemptStore(join(root, 'publication-v2')), journal: memoryStore(), protectedRoot: false });
  assert.deepEqual((await gate.status()).active, [99]);
  await exec('/usr/bin/flock', [lock, process.execPath, script, 'denied'], { env: childEnv });
  assert.equal((await createAttemptStore(join(root, 'publication-v2')).all()).length, 1);
});


test('lifecycle pending identities include configured peer repositories and explicit slots only', async t => {
  const installation = { repositories: ['example-org/sample-project', 'example-org/peer-project'],
    executionSlots: [{ id: 'primary' }, { id: 'slot-2' }] };
  const store = memoryStore(), journal = memoryStore();
  const root = await mkdtemp(join(tmpdir(), 'relay-drain-location-'));
  t.after(() => rm(root, { recursive: true, force: true }));
  const gate = createAdmissionControl({ root, consumerDigest: CONSUMER_DIGEST, store, journal,
    protectedRoot: false, installation, supplementalInventory: async () => ({ active: [99], unknown: [100] }) });
  await gate.initialize();
  const add = async (runId, repository, executionSlot) => store.put(runId, {
    envelope: { version: VERSION, route: 'auto', consumerDigest: CONSUMER_DIGEST, runId,
      attemptId: `run-${runId}`, issueNumber: 244, step: 2, repository,
      ...(executionSlot === undefined ? {} : { executionSlot }) },
    controllerLifecycle: { version: 1, status: 'active' }
  });
  await add(11, installation.repositories[0], 'primary');
  await add(12, installation.repositories[1], 'slot-2');
  await add(13, installation.repositories[0]);
  await add(14, installation.repositories[0], 'unconfigured-slot');
  await add(15, 'foreign-org/private-repository', 'slot-2');
  const state = await gate.status();
  assert.deepEqual(state.active, [11, 12, 13, 14, 15, 99]);
  assert.deepEqual(state.unknown, [100]);
  assert.deepEqual(state.pending, [
    { task: 244, step: 2, runId: 11, repository: installation.repositories[0], executionSlot: 'primary',
      inventoryState: 'active', controllerLifecycle: 'active', outcome: 'absent' },
    { task: 244, step: 2, runId: 12, repository: installation.repositories[1], executionSlot: 'slot-2',
      inventoryState: 'active', controllerLifecycle: 'active', outcome: 'absent' },
    { task: 244, step: 2, runId: 13, repository: installation.repositories[0],
      inventoryState: 'active', controllerLifecycle: 'active', outcome: 'absent' },
    { task: 244, step: 2, runId: 14, repository: installation.repositories[0],
      inventoryState: 'active', controllerLifecycle: 'active', outcome: 'absent' }
  ]);
});

test('drain output preserves verified repository and slot without projecting arbitrary location text', async () => {
  const installation = { repositories: ['example-org/sample-project', 'example-org/peer-project'],
    executionSlots: [{ id: 'primary' }, { id: 'slot-2' }] };
  const pending = [
    { task: 244, step: 2, runId: 11, repository: installation.repositories[0], executionSlot: 'primary' },
    { task: 244, step: 3, runId: 12, repository: installation.repositories[1], executionSlot: 'slot-2' },
    { task: 244, step: 4, runId: 13, repository: installation.repositories[0], executionSlot: 'private-slot-value' },
    { task: 244, step: 5, runId: 14, repository: 'foreign/private-repository', executionSlot: 'primary' },
    { task: 244, step: 6, runId: 15 }
  ];
  const progress = [];
  await drainAdmission({ operationId, timeout: 5 }, { installation,
    snapshot: async () => ({ active: [], unknown: [], pending, drained: true }),
    reportProgress: value => progress.push(value) });
  assert.equal(progress[0].pending,
    'Task-244/Step-2/run-11[repository=example-org/sample-project;slot=primary],'
    + 'Task-244/Step-3/run-12[repository=example-org/peer-project;slot=slot-2],'
    + 'Task-244/Step-4/run-13[repository=example-org/sample-project],'
    + 'Task-244/Step-5/run-14,Task-244/Step-6/run-15');
  assert.doesNotMatch(JSON.stringify(progress), /private-slot-value|foreign|private-repository/);
  for (const value of ['../../private', 'owner/private] injected=value', 'owner/peer\nprivate'])
    assert.deepEqual(verifiedPendingLocation({ repository: value, executionSlot: 'primary' }, installation), {});
});

test('configured long drain identities respect the live transport byte limit', async () => {
  const repository = 'o'.repeat(100) + '/' + 'r'.repeat(100);
  const installation = { repository, executionSlots: [{ id: 's'.repeat(32) }] };
  const pending = Array.from({ length: 20 }, (_, n) => ({ task: n + 1, step: n + 1, runId: n + 1,
    repository, executionSlot: installation.executionSlots[0].id }));
  const progress = [];
  await drainAdmission({ operationId, timeout: 5 }, { installation,
    snapshot: async () => ({ active: pending, unknown: [], pending, drained: true }),
    reportProgress: value => progress.push(value) });
  assert.equal(progress[0].active, 20);
  assert.ok(progress[0].pending.length < 3500);
  assert.ok(progress[0].pending.split(',').length < 20);
});


test('drain preserves the final native stop and cause when recorder fallback precedes its envelope', async () => {
  const inventory = { active: [11], unknown: [22] };
  const error = Object.assign(new Error('native drain refusal'), { code: 1,
    stderr: 'RELAY_DIAGNOSTIC_UNAVAILABLE={"originalEvidence":"observed_not_retained"}\n'
      + JSON.stringify({ code: 'ADMISSION_DRAIN_UNKNOWN', details: { inventory },
        diagnosticStore: { status: 'unavailable', code: 'DIAGNOSTICS_STORE_FAILED' } }) + '\n' });
  await assert.rejects(readDrainSnapshot(operationId, 1000, { execute: async () => { throw error; } }), value => {
    assert.equal(value.code, 'ADMISSION_DRAIN_UNKNOWN');
    assert.equal(value.cause, error); assert.deepEqual(value.details.inventory, inventory); return true;
  });
  for (const stderr of ['noise\n{"code":{"private":"untrusted"}}', 'noise\n{"code":"private value"}',
    '{"code":"ADMISSION_DRAIN_UNKNOWN"}\nmalformed final envelope']) {
    await assert.rejects(readDrainSnapshot(operationId, 1000, { execute: async () => {
      throw Object.assign(new Error('bad helper envelope'), { code: 1, stderr });
    } }), { code: 'ADMISSION_DRAIN_STATUS_UNAVAILABLE' });
  }
});
