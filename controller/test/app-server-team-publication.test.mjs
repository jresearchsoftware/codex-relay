import assert from 'node:assert/strict';
import { mkdtemp, readFile, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import test from 'node:test';
import { TEAM_WORKFLOW } from '../src/execution-completion.mjs';
import { canonicalAuthorityJson, sha256Body } from '../../contracts/src/github-authority.mjs';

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
  const f = await fixture(t, { route: 'app-server', labelLaunch: true, writerCollect: true,
    issueBody: 'Authority model: github-native-v1\nIssue closure policy: keep-open\nImplement the synthetic result.',
    createAdmission: async ({ store, journal }) => {
      const admission = createAdmissionControl({ root, store, journal, consumerDigest: CONSUMER_DIGEST, protectedRoot: false });
      await admission.initialize();
      return admission;
    } });
  const { envelope: e, admissionControl, broker } = f;
  assert.equal(e.step, 1);
  assert.equal(e.readyLabel, 'codex-ready-app-server');
  assert.equal(e.subagentsAllowed, true);
  assert.equal(e.request.app_server_target_sha256, sha256Body(canonicalAuthorityJson(target)));
  const attempt = { runId: e.runId, attemptId: e.attemptId };
  const collection = { operation: 'collect-progress', ...attempt };
  const checkpoint = { attemptId: e.attemptId, phase: 'turn-started', teamWorkflow: TEAM_WORKFLOW,
    socketPath: target.socketPath, projectRoot: target.projectRoot, cwd: join(target.workspaceRoot, e.attemptId),
    threadId: '12345678-1234-1234-1234-123456789abc', turnId: '12345678-1234-1234-1234-123456789abd' };
  const request = { ...f, collect: () => broker.invoke(collection) };
  const pending = Object.assign(new Error('Fixture Developer continuing'), { code: 'APP_SERVER_TURN_ACTIVE' });
  let head;
  await assert.rejects(runAttempt({ ...request,
    // The test owns a local Git fixture. Protected checkout preparation is
    // exercised by App Server admission tests on a qualified workspace.
    prepare: async () => {
      await f.command(f.root, ['clone', '-q', '-b', config.baseBranch, f.remote, f.cwd]);
      await f.command(f.cwd, ['switch', '-c', e.branch]);
    },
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
  assert.equal((await admissionControl.drained({ operationId })).drained, false);

  const replay = await broker.invoke(f.admissionRequest);
  assert.equal(replay.resumed, true);
  assert.deepEqual(replay.envelope, e);
  const outcome = await runAttempt({ ...request, admissionResumed: true,
    prepare: () => assert.fail('Unexpected checkout during reconciliation'),
    execute: async (_envelope, { mode, saveCheckpoint, checkpoint: retained }) => {
      assert.equal(mode, 'reconcile');
      assert.deepEqual(retained, checkpoint);
      await saveCheckpoint({ ...checkpoint, phase: 'terminal', status: 'completed', containment: 'turn_completed',
        latestTurnId: '12345678-1234-1234-1234-123456789aff',
        codexProfile: { selectedModel: 'gpt-6-luna', selectedEffort: 'high', subagentsUsed: true },
        developerSelection: { model: e.profile.cliModelId, effort: e.profile.effort } });
      return { version: e.version, attemptId: e.attemptId, child: 'started', containment: 'turn_completed',
        result: { status: 'success', summary: 'Fixture Developer result dispositioned.', validation: [] } };
    }
  });
  assert.equal(outcome.status, 'IMPLEMENTED_PENDING_FRESH_REVIEW');
  assert.equal(outcome.head, head);
  assert.equal(f.pushes(), 1);
  assert.equal(f.comments.length, 1);
  assert.match(f.comments[0].body, /Coordinator server-selected model: gpt-6-luna/);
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
});
