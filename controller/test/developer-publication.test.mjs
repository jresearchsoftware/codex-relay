import assert from 'node:assert/strict';
import { mkdtemp, readFile, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import test from 'node:test';
import { NATIVE_REPORT_HANDOFF, TEAM_WORKFLOW } from '../src/execution-completion.mjs';

test('a contained native report observes a Developer push and PR without importing or republishing', async t => {
  const root = await mkdtemp(join(tmpdir(), 'relay-developer-publication-'));
  t.after(() => rm(root, { force: true, recursive: true }));
  const config = JSON.parse(await readFile(new URL('../../consumer/fixtures/example.json', import.meta.url), 'utf8'));
  const target = { socketPath: '/run/fixture/control.sock', workspaceRoot: '/srv/fixture/work',
    teamWorkflow: TEAM_WORKFLOW, developerPublication: 'github-native-v1' };
  const path = join(root, 'consumer.json');
  config.repositoryAppServerTargets = { [config.repository]: target };
  await writeFile(path, JSON.stringify(config), { mode: 0o600 });
  process.env.RELAY_CONSUMER_CONFIG = path;
  const { fixture } = await import('./fixture.mjs');
  const { runAttempt } = await import('../src/attempt.mjs');
  const f = await fixture(t, { route: 'app-server', labelLaunch: true, writerCollect: true });
  const e = f.envelope;
  const remoteRef = `refs/heads/${e.branch}`;
  const nativeReport = 'The Developer published the fixture and verified its exact PR head.';
  const turnId = '12345678-1234-1234-1234-123456789abd';
  const checkpoint = { attemptId: e.attemptId, phase: 'terminal', status: 'completed', containment: 'turn_completed',
    teamWorkflow: TEAM_WORKFLOW, handoffContract: NATIVE_REPORT_HANDOFF, socketPath: target.socketPath,
    cwd: join(target.workspaceRoot, e.attemptId), threadId: '12345678-1234-1234-1234-123456789abc',
    turnId, nativeReportTurnId: turnId, nativeReport };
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
  const options = { ...f, broker, collect: async () => {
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
