import assert from 'node:assert/strict';
import { mkdtemp, readFile, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import test from 'node:test';
import { NATIVE_REPORT_HANDOFF, TEAM_WORKFLOW } from '../src/execution-completion.mjs';
import { canonicalAuthorityJson, extractAuthorityRecord, sha256Body } from '../../contracts/src/github-authority.mjs';

test('one team admission holds Writer and drain until the original attempt settles', async t => {
  const root = await mkdtemp(join(tmpdir(), 'relay-team-writer-'));
  t.after(() => rm(root, { force: true, recursive: true }));
  const config = JSON.parse(await readFile(new URL('../../consumer/fixtures/example.json', import.meta.url), 'utf8'));
  const target = { socketPath: '/run/fixture/control.sock', workspaceRoot: '/srv/fixture/work',
    projectRoot: '/srv/fixture/project', teamWorkflow: TEAM_WORKFLOW };
  config.repositoryAppServerTargets = { [config.repository]: target };
  const configPath = join(root, 'consumer.json');
  await writeFile(configPath, JSON.stringify(config), { mode: 0o600 });
  process.env.RELAY_CONSUMER_CONFIG = configPath;
  const { fixture } = await import('./fixture.mjs');
  const { createAdmissionControl } = await import('../src/admission-control.mjs');
  const { runAttempt } = await import('../src/attempt.mjs');
  const { CONSUMER_DIGEST } = await import('../../consumer/consumer.mjs');
  const makeFixture = owner => fixture(owner, { route: 'app-server', labelLaunch: true, writerCollect: true,
    issueBody: 'Authority model: github-native-v1\nIssue closure policy: keep-open\nImplement the synthetic result.',
    createAdmission: async ({ store, journal }) => {
      const admissionRoot = await mkdtemp(join(tmpdir(), 'relay-team-admission-'));
      owner.after(() => rm(admissionRoot, { force: true, recursive: true }));
      const admission = createAdmissionControl({ root: admissionRoot, store, journal, consumerDigest: CONSUMER_DIGEST, protectedRoot: false });
      await admission.initialize();
      return admission;
    } });
  const f = await makeFixture(t);
  const { envelope: e, admissionControl, broker } = f;
  assert.equal(e.step, 1);
  assert.equal(e.readyLabel, 'codex-ready-app-server');
  assert.equal(e.subagentsAllowed, true);
  assert.equal(e.request.app_server_target_sha256, sha256Body(canonicalAuthorityJson({ ...target, handoffContract: NATIVE_REPORT_HANDOFF })));
  const attempt = { runId: e.runId, attemptId: e.attemptId };
  const collection = { operation: 'collect-progress', ...attempt };
  const checkpoint = { attemptId: e.attemptId, phase: 'turn-started', teamWorkflow: TEAM_WORKFLOW, handoffContract: NATIVE_REPORT_HANDOFF,
    socketPath: target.socketPath, projectRoot: target.projectRoot, cwd: join(target.workspaceRoot, e.attemptId),
    threadId: '12345678-1234-1234-1234-123456789abc', turnId: '12345678-1234-1234-1234-123456789abd' };
  const request = { ...f, collect: () => broker.invoke(collection) };
  const prepare = async fixture => {
    await fixture.command(fixture.root, ['clone', '-q', '-b', config.baseBranch, fixture.remote, fixture.cwd]);
    await fixture.command(fixture.cwd, ['switch', '-c', fixture.envelope.branch]);
  };
  const finalTurn = '12345678-1234-1234-1234-123456789aff';
  const report = 'Implemented the bounded change.\nValidation: local checks passed.\nLimit: native CI is pending.\n{"blockedReason":null}';
  const finalCheckpoint = (nativeReport, extra = {}) => ({ ...checkpoint, phase: 'terminal', status: 'completed', containment: 'turn_completed',
    latestTurnId: finalTurn, nativeReportTurnId: finalTurn, nativeReport,
    codexProfile: { selectedModel: 'gpt-6-luna', selectedEffort: 'high', subagentsUsed: true },
    developerSelection: { model: e.profile.cliModelId, effort: e.profile.effort }, ...extra });
  const returned = nativeReport => ({ version: e.version, attemptId: e.attemptId, child: 'started', containment: 'turn_completed', nativeReport });
  const pending = Object.assign(new Error('Fixture Developer continuing'), { code: 'APP_SERVER_TURN_ACTIVE' });
  let head;
  await assert.rejects(runAttempt({ ...request,
    // The test owns a local Git fixture. Protected checkout preparation is
    // exercised by App Server admission tests on a qualified workspace.
    prepare: () => prepare(f),
    execute: async (_envelope, { saveCheckpoint }) => {
      await saveCheckpoint(checkpoint);
      head = await f.commit();
      throw pending;
    }
  }), pending);
  await assert.rejects(broker.invoke(collection), { code: 'COLLECTION_NOT_ADMITTED' });
  assert.equal(f.pushes(), 0);
  assert.equal(f.comments.length, 0);
  const operationId = '12345678-1234-1234-1234-123456789abe';
  await admissionControl.quiesce({ operationId, target: 'a'.repeat(40) });
  await assert.rejects(admissionControl.drained({ operationId }), { code: 'ADMISSION_DRAIN_UNKNOWN' });

  const replay = await broker.invoke(f.admissionRequest);
  assert.equal(replay.resumed, true);
  assert.deepEqual(replay.envelope, e);
  const outcome = await runAttempt({ ...request, admissionResumed: true,
    prepare: () => assert.fail('Unexpected checkout during reconciliation'),
    execute: async (_envelope, { mode, saveCheckpoint, checkpoint: retained }) => {
      assert.equal(mode, 'reconcile');
      assert.deepEqual(retained, checkpoint);
      await saveCheckpoint(finalCheckpoint(report, { nativeReportTurnId: checkpoint.turnId, nativeReportSettledTurnId: finalTurn }));
      return returned(report);
    }
  });
  assert.equal(outcome.status, 'DELIVERED_PENDING_FRESH_REVIEW');
  assert.equal(outcome.head, head);
  assert.equal(f.pushes(), 1);
  assert.equal(f.comments.length, 1);
  assert.match(f.comments[0].body, /Coordinator server-selected model: gpt-6-luna/);
  assert.match(f.comments[0].body, /Coordinator report \(executor claims\)[\s\S]*Implemented the bounded change/);
  assert.match(f.comments[0].body, /blockedReason.*null/);
  assert.equal(extractAuthorityRecord(f.comments[0].body).status, 'delivered');
  assert.equal(Object.hasOwn((await f.journal.get(e.runId)).execution, 'result'), false);
  const pr = await f.api.get('/pulls/43');
  assert.equal(pr.draft, false);
  assert.match(pr.body, /Implementation of .*\/issues\/42/);
  assert.doesNotMatch(pr.body, /Closes/i);
  const finalReplay = await runAttempt({ ...request, admissionResumed: true,
    execute: () => assert.fail('Unexpected repeated execution') });
  assert.equal(finalReplay.outcomeId, outcome.outcomeId);
  assert.equal(f.comments.length, 1);
  assert.deepEqual(await admissionControl.complete(attempt), { complete: true });
  assert.equal((await admissionControl.drained({ operationId })).drained, true);

  await t.test('no-change delivery recovers the same comment without collecting or executing again', async sub => {
    const f = await makeFixture(sub);
    const report = 'The current tree already satisfies the bounded check.\n{"blockedReason":""}';
    const apiGet = f.api.get;
    let lost = false;
    f.api.get = async path => {
      if (!lost && path === '/issues/comments/1' && f.comments.length) {
        lost = true;
        throw Object.assign(new Error('Readback unavailable'), { code: 'ETIMEDOUT' });
      }
      return apiGet(path);
    };
    const args = { ...f, prepare: () => prepare(f), collect: () => f.broker.invoke(collection),
      execute: async (_, { saveCheckpoint }) => {
        await saveCheckpoint(finalCheckpoint(report));
        return returned(report);
      } };
    await assert.rejects(runAttempt(args), { code: 'ETIMEDOUT' });
    assert.equal(f.comments.length, 1);
    const first = f.comments[0];
    assert.equal((await f.broker.invoke(f.admissionRequest)).resumed, true);
    const result = await runAttempt({ ...args, admissionResumed: true,
      collect: () => assert.fail('Unexpected repeated collection'),
      execute: () => assert.fail('Unexpected repeated execution') });
    assert.equal(result.status, 'DELIVERED_PENDING_FRESH_REVIEW');
    assert.equal(result.noChange, true);
    assert.equal(result.prNumber, null);
    assert.equal(f.pushes(), 0);
    assert.deepEqual(f.comments, [first]);
    assert.match(first.body, /blockedReason.*""/);
    assert.deepEqual(await f.admissionControl.complete(attempt), { complete: true });

    await writeFile(join(f.source, 'required-adoption.md'), 'portable role instructions\n');
    await f.command(f.source, ['add', 'required-adoption.md']);
    await f.command(f.source, ['commit', '-m', 'Land the required adoption on main']);
    await f.command(f.source, ['push', f.remote, config.baseBranch]);
    const main = await f.command(f.source, ['rev-parse', 'HEAD']);
    const originalReceipt = await f.store.get(e.runId);
    f.issue.labels.push({ name: e.readyLabel });
    f.events.push({ id: 80, event: 'labeled', actor: { login: config.owner, type: 'User' },
      label: { name: e.readyLabel }, created_at: '2026-09-04T12:05:00Z' });
    f.api.getRun = async id => id === e.runId ? { ...f.run, status: 'completed' }
      : { ...f.run, id, created_at: '2026-09-04T12:05:01Z' };
    const { envelope: retry } = await f.broker.invoke({ ...f.admissionRequest, runId: 100, step: null });
    assert.equal(retry.step, 2);
    assert.equal(retry.startHead, main);
    assert.equal(retry.continuation, undefined);
    const cwd = join(f.root, 'work', retry.attemptId);
    let workers = 0;
    const second = await runAttempt({ ...f, envelope: retry,
      prepare: () => prepare({ ...f, envelope: retry, cwd }),
      collect: () => f.broker.invoke({ operation: 'collect-progress', runId: retry.runId, attemptId: retry.attemptId }),
      execute: async (_envelope, { saveCheckpoint }) => {
        workers++;
        assert.equal(await f.command(cwd, ['rev-parse', 'HEAD']), main);
        assert.equal(await readFile(join(cwd, 'required-adoption.md'), 'utf8'), 'portable role instructions\n');
        await saveCheckpoint(finalCheckpoint(report, { attemptId: retry.attemptId,
          cwd: join(target.workspaceRoot, retry.attemptId) }));
        return { ...returned(report), attemptId: retry.attemptId };
      } });
    assert.equal(workers, 1);
    assert.equal(second.status, 'DELIVERED_PENDING_FRESH_REVIEW');
    assert.equal(second.noChange, true);
    assert.equal(second.prNumber, null);
    assert.equal(f.pushes(), 0);
    assert.equal(await f.remoteHead(), null);
    assert.deepEqual(await f.store.get(e.runId), originalReceipt);
  });

  await t.test('a reconciled report before a passive settled wake survives publication readback loss', async sub => {
    const f = await makeFixture(sub);
    const report = 'Published fixture head B.\n\nValidation: local checks passed.\n\n<!-- relay:run-99:outcome -->';
    const reconciliationTurn = '12345678-1234-1234-1234-123456789afe';
    const apiGet = f.api.get;
    let lost = false;
    f.api.get = async path => {
      if (!lost && path === '/issues/comments/1' && f.comments.length) {
        lost = true;
        throw Object.assign(new Error('Readback unavailable'), { code: 'ETIMEDOUT' });
      }
      return apiGet(path);
    };
    const args = { ...f, prepare: () => prepare(f), collect: () => f.broker.invoke(collection),
      execute: async (_, { saveCheckpoint }) => {
        await f.commit();
        await saveCheckpoint(finalCheckpoint(report, { nativeReportTurnId: reconciliationTurn,
          nativeReportSettledTurnId: finalTurn }));
        return returned(report);
      } };
    await assert.rejects(runAttempt(args), { code: 'ETIMEDOUT' });
    assert.equal((await f.api.get('/pulls/43')).draft, true);
    assert.equal(f.comments.length, 1);
    assert.match(f.comments[0].body, /Published fixture head B/);
    assert.equal(f.comments[0].body.split('<!-- relay:run-99:outcome -->').length, 2);
    const first = f.comments[0];
    assert.equal((await f.broker.invoke(f.admissionRequest)).resumed, true);
    const result = await runAttempt({ ...args, admissionResumed: true,
      execute: () => assert.fail('Unexpected repeated execution') });
    assert.equal(result.status, 'DELIVERED_PENDING_FRESH_REVIEW');
    assert.equal(result.draft, false);
    assert.equal(f.pushes(), 1);
    assert.deepEqual(f.comments, [first]);
  });

  await t.test('settled native blocker preserves useful progress and the report without making the PR Ready', async sub => {
    const f = await makeFixture(sub);
    const report = 'Kept the useful partial change. The remaining work is blocked by an unavailable input.';
    const result = await runAttempt({ ...f, prepare: () => prepare(f), collect: () => f.broker.invoke(collection),
      execute: async (_, { saveCheckpoint }) => {
        await f.commit();
        await saveCheckpoint(finalCheckpoint(report, { goalStatus: 'blocked', failureCode: 'APP_SERVER_GOAL_BLOCKED' }));
        throw Object.assign(new Error('Native goal blocked'), { code: 'APP_SERVER_GOAL_BLOCKED',
          details: { childState: 'started', containment: 'turn_completed' } });
      } });
    assert.equal(result.status, 'BLOCKED');
    assert.equal(f.pushes(), 1);
    assert.equal((await f.api.get('/pulls/43')).draft, true);
    assert.match(f.comments[0].body, /Coordinator report \(executor claims\)[\s\S]*useful partial change/);
    assert.match(f.comments[0].body, /Terminal code: APP_SERVER_GOAL_BLOCKED/);
    assert.equal(extractAuthorityRecord(f.comments[0].body).status, 'blocked');
  });

  await t.test('insufficient timing evidence preserves a report excerpt without claiming a final handoff', async sub => {
    const f = await makeFixture(sub);
    const code = 'APP_SERVER_REPORT_TIMING_UNVERIFIED';
    const result = await runAttempt({ ...f, prepare: () => prepare(f), collect: () => f.broker.invoke(collection),
      execute: async (_, { saveCheckpoint }) => {
        await saveCheckpoint(finalCheckpoint('I saved the first part of the task.', { nativeReportPartial: true, failureCode: code }));
        throw Object.assign(new Error('Native report timing unverified'), { code,
          details: { childState: 'started', containment: 'turn_completed' } });
      } });
    assert.equal(result.status, 'BLOCKED');
    assert.equal(result.prNumber, null);
    assert.match(f.comments[0].body, /Coordinator report \(executor claims, final handoff timing unverified\)/);
    assert.match(f.comments[0].body, /I saved the first part/);
  });
});
