import assert from 'node:assert/strict';
import { mkdtemp, readFile, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import test, { after, before } from 'node:test';
import { NATIVE_REPORT_HANDOFF, TEAM_WORKFLOW } from '../src/execution-completion.mjs';

const target = { socketPath: '/run/fixture/control.sock', workspaceRoot: '/srv/fixture/work',
  teamWorkflow: TEAM_WORKFLOW, developerPublication: 'github-native-v1' };
let fixture, memoryStore, runAttempt, developerCredentialOperation;
before(async () => {
  const root = await mkdtemp(join(tmpdir(), 'relay-developer-publication-'));
  after(() => rm(root, { force: true, recursive: true }));
  const config = JSON.parse(await readFile(new URL('../../consumer/fixtures/example.json', import.meta.url), 'utf8'));
  const path = join(root, 'consumer.json');
  config.repositoryAppServerTargets = { [config.repository]: target };
  await writeFile(path, JSON.stringify(config), { mode: 0o600 });
  process.env.RELAY_CONSUMER_CONFIG = path;
  ({ fixture, memoryStore } = await import('./fixture.mjs'));
  ({ runAttempt } = await import('../src/attempt.mjs'));
  ({ developerCredentialOperation } = await import('../src/developer-credential-operations.mjs'));
});

function settledCheckpoint(e, nativeReport) {
  const turnId = '12345678-1234-1234-1234-123456789abd';
  return { attemptId: e.attemptId, phase: 'terminal', status: 'completed', containment: 'turn_completed',
    teamWorkflow: TEAM_WORKFLOW, handoffContract: NATIVE_REPORT_HANDOFF, socketPath: target.socketPath,
    cwd: join(target.workspaceRoot, e.attemptId), threadId: '12345678-1234-1234-1234-123456789abc',
    turnId, nativeReportTurnId: turnId, nativeReport };
}

test('protected credential operations bind renewal and revocation to one original attempt', async t => {
  const f = await fixture(t, { route: 'app-server', labelLaunch: true });
  const e = f.envelope;
  const leases = memoryStore();
  await f.journal.put(e.runId, { envelope: e, execution: { reserved: true, returned: false } });
  const revoked = [];
  let loseRevocation = true;
  let time = Date.now(), mints = 0;
  const invoke = (suffix, leaseId, attemptId = e.attemptId) => developerCredentialOperation({
    operation: `developer-credential-${suffix}`, runId: e.runId, attemptId, leaseId
  }, { store: f.store, journal: f.journal, leases, now: () => time,
    issue: async () => ({ token: `synthetic_value_${++mints}`, expiresAt: time + 3_600_000 }),
    revoke: async value => {
      if (value.token === 'synthetic_value_3' && loseRevocation) {
        loseRevocation = false;
        throw Object.assign(new Error('Fixture DELETE response lost'), { code: 'DEVELOPER_GITHUB_REVOCATION_FAILED' });
      }
      revoked.push(value.token);
    } });
  const first = '12345678-1234-1234-1234-123456789abc';
  const second = '12345678-1234-1234-1234-123456789abd';
  await assert.rejects(invoke('open', first, 'run-other'), { code: 'DEVELOPER_GITHUB_LEASE_NOT_ADMITTED' });
  await invoke('open', first);
  assert.equal(mints, 0);
  assert.equal((await invoke('renew', first)).token, 'synthetic_value_1');
  time += 3_400_000;
  assert.equal((await invoke('renew', first)).token, 'synthetic_value_2');
  assert.deepEqual(revoked, [], 'an in-flight credential remains valid until natural expiry or settlement');
  await invoke('open', second);
  assert.equal((await invoke('renew', second)).token, 'synthetic_value_3');
  assert.deepEqual(revoked, ['synthetic_value_1', 'synthetic_value_2']);
  await assert.rejects(invoke('renew', first), { code: 'DEVELOPER_GITHUB_LEASE_NOT_ADMITTED' });
  await invoke('release', first);
  assert.deepEqual(revoked, ['synthetic_value_1', 'synthetic_value_2']);
  await f.journal.put(e.runId, { envelope: e, execution: { reserved: true, returned: false,
    appServer: { phase: 'turn-started', cancellationRequested: true } } });
  await assert.rejects(invoke('open', first), { code: 'DEVELOPER_GITHUB_LEASE_NOT_ADMITTED' });
  await assert.rejects(invoke('renew', second), { code: 'DEVELOPER_GITHUB_LEASE_NOT_ADMITTED' });
  await assert.rejects(invoke('settle'), { code: 'DEVELOPER_GITHUB_REVOCATION_FAILED' });
  assert.equal((await leases.get(e.runId)).credentials.length, 1);
  await invoke('settle');
  await invoke('settle');
  assert.equal(mints, 3);
  assert.deepEqual(revoked, ['synthetic_value_1', 'synthetic_value_2', 'synthetic_value_3']);
  assert.deepEqual((await leases.get(e.runId)).credentials, []);
});

async function preparePublicationFixture(f) {
  // Publication tests exercise real local Git. Managed workspace qualification
  // is covered separately by the App Server admission tests.
  await f.command(f.root, ['clone', '-q', f.remote, f.cwd]);
  await f.command(f.cwd, ['switch', '-c', f.envelope.branch, f.envelope.startHead]);
}

test('a contained native report observes a Developer push and PR without importing or republishing', async t => {
  const f = await fixture(t, { route: 'app-server', labelLaunch: true, writerCollect: true });
  const e = f.envelope;
  const remoteRef = `refs/heads/${e.branch}`;
  const nativeReport = 'The Developer published the fixture and verified its exact PR head.';
  const checkpoint = settledCheckpoint(e, nativeReport);
  const nativePost = f.api.post;
  const nativeGet = f.api.get;
  let head;
  let executions = 0;
  let refAdvanced = false;
  let staleRef = false;
  const broker = { invoke: async request => {
    const receipt = await f.broker.invoke(request);
    if (staleRef && request.operation === 'observe-developer-publication') refAdvanced = true;
    return receipt;
  } };
  const options = { ...f, broker, prepare: () => preparePublicationFixture(f), collect: async () => {
    const progress = await f.broker.invoke({ operation: 'collect-progress', runId: e.runId, attemptId: e.attemptId });
    assert.equal(progress.bundle, null);
    return progress;
  }, execute: async (_, { saveCheckpoint }) => {
    executions++;
    head = await f.commit();
    await assert.rejects(f.collect(e), { code: 'DEVELOPER_REMOTE_HEAD_MISMATCH' });
    await f.command(f.cwd, ['push', f.remote, `HEAD:${remoteRef}`]);
    await saveCheckpoint(checkpoint);
    return { version: e.version, attemptId: e.attemptId, child: 'started', containment: 'turn_completed', nativeReport };
  } };

  await assert.rejects(runAttempt(options), { code: 'DEVELOPER_PR_NOT_OBSERVED' });
  assert.equal(f.comments.length, 0, 'a visible branch with an unresolved PR must not fall back to an Issue Outcome');
  const pr = await nativePost('/pulls', { title: 'Developer draft', head: e.branch, draft: true,
    body: `Related to #${e.issueNumber}\n\nAttempt: ${e.attemptId}` });
  f.api.post = (path, body) => {
    assert.notEqual(path, '/pulls', 'Writer must never duplicate the Developer PR');
    return nativePost(path, body);
  };
  staleRef = true;
  f.api.get = (path, ...args) => refAdvanced && path === `/git/matching-refs/heads/${e.branch}`
    ? [{ ref: remoteRef, object: { sha: 'a'.repeat(40) } }]
    : nativeGet(path, ...args);
  await assert.rejects(runAttempt(options), { code: 'DEVELOPER_REMOTE_HEAD_MISMATCH' });
  assert.equal(f.comments.length, 0);
  assert.equal((await nativeGet(`/pulls/${pr.number}`)).title, 'Developer draft');

  staleRef = false;
  refAdvanced = false;
  const receipt = await runAttempt(options);
  assert.equal(executions, 1, 'reconciling publication must never start another Developer execution');
  assert.equal(receipt.head, head);
  assert.equal(receipt.status, 'DELIVERED_PENDING_FRESH_REVIEW');
  assert.equal(receipt.prNumber, 43);
  assert.equal(f.pushes(), 0);
  assert.equal(f.comments.length, 1);
  assert.match(f.comments[0].body, /Developer published the candidate directly/);
  assert.equal(await f.remoteHead(), head);

  const observation = { operation: 'observe-readiness', runId: e.runId, attemptId: e.attemptId, head };
  const commentPath = `/issues/comments/${receipt.outcomeId}`;
  const originalBody = f.comments[0].body;
  const editedBody = originalBody.replace('The Developer published the fixture', 'The Developer certified approval');
  assert.notEqual(editedBody, originalBody);
  const nativePatch = f.api.patch;
  await nativePatch(commentPath, { body: editedBody });
  f.api.patch = () => assert.fail('readiness must never reseal an edited Outcome');
  await assert.rejects(f.broker.invoke(observation), { code: 'COMMENT_CONTENT_CHANGED' });
  const protectedRecord = await f.store.get(e.runId);
  assert.equal(protectedRecord.outcome.bodySha256, receipt.bodySha256);
  assert.equal(protectedRecord.commentBodies.outcome.sha256, receipt.bodySha256);
  assert.equal(f.comments[0].body, editedBody);

  await nativePatch(commentPath, { body: originalBody });
  staleRef = true;
  refAdvanced = true;
  await assert.rejects(f.broker.invoke(observation), { code: 'DEVELOPER_REMOTE_HEAD_MISMATCH' });
});

for (const [scenario, expected] of [
  ['verified unchanged branch', null],
  ['missing exact ref', 'DEVELOPER_PR_NOT_OBSERVED'],
  ['advanced exact ref', 'DEVELOPER_PR_NOT_OBSERVED'],
  ['ambiguous open PR', 'PR_AMBIGUOUS']
]) {
  test(`Developer branch-only continuation: ${scenario}`, async t => {
    const f = await fixture(t, { route: 'app-server', labelLaunch: true, writerCollect: true,
      continuation: true, continuationPr: false });
    const e = f.envelope;
    assert.equal(e.continuation.pullRequest, null);
    const nativeReport = 'The Developer verified the admitted branch and left its source unchanged.';
    const options = { ...f, prepare: () => preparePublicationFixture(f), execute: async (_, { saveCheckpoint }) => {
      await saveCheckpoint(settledCheckpoint(e, nativeReport));
      const get = f.api.get.bind(f.api);
      const list = f.api.list.bind(f.api);
      const ref = `refs/heads/${e.branch}`;
      if (scenario === 'missing exact ref') {
        f.api.get = (path, ...args) => path === `/git/matching-refs/heads/${e.branch}`
          ? [{ ref: `${ref}-other`, object: { sha: e.startHead } }] : get(path, ...args);
      } else if (scenario === 'advanced exact ref') {
        f.api.get = (path, ...args) => path === `/git/matching-refs/heads/${e.branch}`
          ? [{ ref, object: { sha: 'a'.repeat(40) } }] : get(path, ...args);
      } else if (scenario === 'ambiguous open PR') {
        f.api.list = (path, ...args) => path.startsWith('/pulls?')
          ? [{ number: 44 }, { number: 45 }] : list(path, ...args);
      }
      return { version: e.version, attemptId: e.attemptId, child: 'started', containment: 'turn_completed', nativeReport };
    } };
    if (expected) {
      await assert.rejects(runAttempt(options), { code: expected });
      assert.equal(f.comments.length, 0);
    } else {
      const result = await runAttempt(options);
      assert.equal(result.noChange, true);
      assert.equal(result.prNumber, null);
      assert.equal(result.head, e.startHead);
      assert.equal(f.comments.length, 1);
      assert.match(f.comments[0].body, /Artifact: No PR; unchanged source/);
      const repeated = await runAttempt({ ...options, admissionResumed: true,
        execute: () => assert.fail('repeat delivery must not execute Developer again') });
      assert.equal(repeated.outcomeId, result.outcomeId);
      assert.equal(f.comments.length, 1);
    }
    assert.equal(await f.remoteHead(), e.startHead);
    assert.equal(f.pushes(), 0);
  });
}
