import test from 'node:test';
import assert from 'node:assert/strict';
import { chmod, lstat, mkdir, mkdtemp, readFile, realpath, rm, symlink, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { canonicalAuthorityJson, extractAuthorityRecord, renderAuthorityRecord, sha256Body, validateAdmissionSnapshot } from '../../contracts/src/github-authority.mjs';

test('Writer binds App Server execution to the selected repository and original attempt', async t => {
  const root = await mkdtemp(join(tmpdir(), 'relay-app-server-admission-'));
  t.after(() => rm(root, { recursive: true, force: true }));
  const config = JSON.parse(await readFile(new URL('../../consumer/fixtures/example.json', import.meta.url), 'utf8'));
  config.defaultProfile.speed = 'fast';
  const first = config.repository;
  const selected = 'second-org/second-project';
  const target = { socketPath: '/run/test-relay/selected.sock', workspaceRoot: '/srv/test-relay/selected', projectRoot: '/srv/test-relay/project' };
  config.repositories = [first, selected];
  config.repositoryAppServerTargets = {
    [first]: { socketPath: '/run/test-relay/first.sock', workspaceRoot: '/srv/test-relay/first' },
    [selected]: target
  };
  delete config.repository;
  const configPath = join(root, 'consumer.json');
  await writeFile(configPath, JSON.stringify(config), { mode: 0o600 });
  process.env.RELAY_CONSUMER_CONFIG = configPath;
  process.env.RELAY_REPOSITORY = selected;
  const { fixture } = await import('./fixture.mjs');
  const { CONSUMER } = await import('../../consumer/consumer.mjs');
  const { validateEnvelope } = await import('../src/execution-contract.mjs');
  const { prepareCheckout } = await import('../src/attempt-runtime.mjs');
  const { establishCanonicalCheckout } = await import('../src/canonical-checkout.mjs');

  // Publication/reconciliation fixtures use a local-only Git remote and the
  // attempt's injected prepare boundary, as they do for native turn execution.
  const prepareLocal = f => async e => {
    await mkdir(f.cwd, { mode: 0o700 });
    await f.command(f.cwd, ['init']);
    await establishCanonicalCheckout(f.cwd, { branch: e.branch, startHead: e.startHead,
      freshIssue: true, allowBaseAdvance: true }, { remote: f.remote, token: null });
  };

  await t.test('managed toolchain metadata comes only from a protected fixed wrapper', async t => {
    const { readLauncherToolchainRoot } = await import('../src/attempt-runtime.mjs');
    const launcher = join(root, 'relay-codex');
    const expected = '/var/lib/example-relay/toolchains/managed-rust';
    const metadata = '# relay-managed-toolchain-root: ';
    const write = value => writeFile(launcher, `#!/bin/sh\n${value}\nexec /usr/bin/false\n`);
    assert.equal(await readLauncherToolchainRoot(launcher), undefined);
    await write(`${metadata}${expected}`);
    await chmod(launcher, 0o755);
    assert.equal(await readLauncherToolchainRoot(launcher), process.getuid() === 0 ? expected : undefined);
    const alias = join(root, 'launcher-link');
    await symlink(launcher, alias);
    assert.equal(await readLauncherToolchainRoot(alias), undefined);
    await chmod(launcher, 0o775);
    assert.equal(await readLauncherToolchainRoot(launcher), undefined);
    await chmod(launcher, 0o755);
    for (const value of ['', `${metadata}${expected}:/tmp`, `${metadata}${expected}/../private`,
      `${metadata}${expected}\n${metadata}/ambiguous`]) {
      await write(value);
      assert.equal(await readLauncherToolchainRoot(launcher), undefined);
    }
  });

  const admissionCalls = [];
  const f = await fixture(t, { route: 'app-server', remediation: true, labelLaunch: true, streamlinedAdmission: true,
    beforeAdmission: ({ issue, review }) => {
      issue.labels.push({ name: 'step-1' });
      review.body = renderAuthorityRecord({ ...extractAuthorityRecord(review.body),
        overrides: { model: 'gpt-5.6-luna', effort: 'high', subagents: false, validation: ['diff-check'] } });
    },
    createAdmission: () => ({
      assertOpen: async () => admissionCalls.push('open'),
      assertSlotComplete: async slot => admissionCalls.push(slot),
      assertAppServerAttemptsSettled: async task => admissionCalls.push(task),
      reserve: async () => ({ version: 1, status: 'active' })
    }) });
  const e = f.envelope;
  assert.deepEqual(admissionCalls, ['open', 'primary', 42]);
  assert.equal(e.repository, selected);
  assert.equal(e.backend, 'app-server');
  assert.deepEqual(e.appServerTarget, { ...target, handoffContract: 'native-report-v1' });
  assert.equal(e.route, 'auto');
  assert.equal(e.readyLabel, 'codex-ready-app-server');
  assert.deepEqual(e.profile, { cliModelId: 'gpt-5.6-luna', effort: 'high', speed: 'fast' });
  assert.equal(e.subagentsAllowed, false);
  assert.match(e.thread, /^Task 42 — Step 2 — CR-42-001/);
  assert.equal(e.request.backend, 'app-server');
  assert.equal(e.request.speed, 'fast');
  assert.equal(e.request.app_server_target_sha256, sha256Body(canonicalAuthorityJson(e.appServerTarget)));
  assert.ok(!JSON.stringify(e.request).includes(target.socketPath));
  assert.ok(!JSON.stringify(e.request).includes(target.workspaceRoot));
  assert.equal(validateEnvelope(e), e);
  assert.throws(() => validateEnvelope({ ...e, appServerTarget: target }), { code: 'APP_SERVER_TARGET_BINDING_CHANGED' });
  assert.throws(() => validateEnvelope({ ...e, appServerTarget: { ...target, handoffContract: 'unknown' } }),
    { code: 'APP_SERVER_TARGET_BINDING_CHANGED' });
  const retainedRequest = { ...e.request, app_server_target_sha256: sha256Body(canonicalAuthorityJson(target)) };
  const retainedEnvelope = { ...e, request: retainedRequest, appServerTarget: target };
  assert.equal(validateEnvelope(retainedEnvelope), retainedEnvelope);
  assert.throws(() => validateEnvelope({ ...e, profile: { ...e.profile, speed: 'standard' } }),
    { code: 'EXECUTION_ENVELOPE_INVALID' });
  assert.throws(() => validateAdmissionSnapshot({ ...e.request, speed: 'ultrafast' }), { code: 'AUTHORITY_ADMISSION_INVALID' });
  assert.throws(() => validateAdmissionSnapshot({ ...e.request, route: 'manual' }), { code: 'AUTHORITY_ADMISSION_INVALID' });
  assert.throws(() => validateEnvelope({ ...e, appServerTarget: config.repositoryAppServerTargets[first] }),
    { code: 'APP_SERVER_TARGET_BINDING_CHANGED' });
  assert.throws(() => validateEnvelope({ ...e, readyLabel: 'codex-ready-auto' }), { code: 'APP_SERVER_TARGET_BINDING_CHANGED' });
  assert.equal((await f.store.get(e.runId)).readyConsumed, true);
  assert.deepEqual(f.pr.labels, [{ name: 'step-2' }]);

  await assert.rejects(f.broker.invoke({ ...f.admissionRequest, route: 'auto' }), { code: 'RUN_BINDING_CHANGED' });
  await assert.rejects(f.broker.invoke(f.admissionRequest), { code: 'PREDISPATCH_ATTEMPT_FINALIZED' });
  const journal = { version: e.version, envelope: e, execution: { reserved: true, returned: false } };
  await f.journal.put(e.runId, { ...journal, envelope: { ...e, backend: undefined } });
  await assert.rejects(f.broker.invoke(f.admissionRequest), { code: 'PREDISPATCH_ATTEMPT_FINALIZED' });
  await f.journal.put(e.runId, journal);
  const replay = await f.broker.invoke(f.admissionRequest);
  assert.equal(replay.resumed, true);
  assert.equal(replay.admissionUnstarted, undefined);
  assert.equal(replay.envelope.step, e.step);
  assert.equal(replay.envelope.profile.speed, 'fast');
  assert.deepEqual(admissionCalls, ['open', 'primary', 42]);

  await t.test('automatic CLI passes pinned speed through the admitted argument builder', async t => {
    const { executeCodex } = await import('../src/attempt-runtime.mjs');
    const { resolveCodexProfile } = await import('../../runtime/src/codex-profile.mjs');
    for (const remediation of [false, true]) {
      for (const [speed, tier] of [[undefined, undefined], ['standard', 'default'], ['fast', 'priority'], ['standard', 'default']]) {
        const f = await fixture(t, { route: 'auto', remediation });
        assert.equal(f.envelope.request.speed, 'fast');
        const request = { ...f.envelope.request };
        const profile = { ...f.envelope.profile };
        if (speed === undefined) {
          delete request.speed;
          delete profile.speed;
        } else {
          request.speed = speed;
          profile.speed = speed;
        }
        await executeCodex({ ...f.envelope, request, profile }, { runTask: async options => {
          const args = options.buildArgs({ inputPath: '/fixture/task.md', cwd: options.cwd,
            profile: resolveCodexProfile(options.profile) });
          assert.equal(args[args.indexOf('--model') + 1], profile.cliModelId);
          assert.equal(args[args.indexOf('--effort') + 1], profile.effort);
          assert.equal(args.includes('--service-tier'), tier !== undefined);
          if (tier !== undefined) assert.deepEqual(args.slice(-2), ['--service-tier', tier]);
          return { status: 'success' };
        } });
      }
    }
  });

  const { createAdmissionControl } = await import('../src/admission-control.mjs');
  const { runAttempt } = await import('../src/attempt.mjs');
  const { CONSUMER_DIGEST } = await import('../../consumer/consumer.mjs');
  const createAdmission = async ({ root, store, journal }) => {
    const gateRoot = join(root, 'claims');
    await mkdir(gateRoot, { mode: 0o700 });
    const admission = createAdmissionControl({ root: gateRoot, consumerDigest: CONSUMER_DIGEST, store, journal, protectedRoot: false });
    await admission.initialize();
    return admission;
  };

  await t.test('protected App Server checkout rejects a writable or aliased workspace before Git', async t => {
    const f = await fixture(t, { route: 'app-server', labelLaunch: true });
    const work = dirname(f.cwd);
    await chmod(work, 0o770);
    await assert.rejects(f.prepare(f.envelope), { code: 'APP_SERVER_WORKSPACE_UNQUALIFIED' });
    await assert.rejects(lstat(f.cwd), { code: 'ENOENT' });
    await chmod(work, 0o700);
    const alias = join(f.root, 'work-alias');
    await symlink(work, alias);
    await assert.rejects(prepareCheckout(f.envelope, { root: alias, remote: f.remote, token: null }),
      { code: 'APP_SERVER_WORKSPACE_UNQUALIFIED' });
    await assert.rejects(lstat(f.cwd), { code: 'ENOENT' });
  });

  await t.test('protected App Server checkout prepares exactly the admitted branch and head', async t => {
    const f = await fixture(t, { route: 'app-server', labelLaunch: true });
    const { cwd, envelope } = f;
    const work = dirname(cwd);
    await chmod(work, 0o700);
    // Applicability is an environmental fact, established before calling the
    // production guard. A product rejection under qualified conditions fails.
    const uid = process.getuid();
    let qualified = await realpath(work) === work;
    for (let path = work; qualified; path = dirname(path)) {
      const { uid: owner, mode } = await lstat(path);
      qualified = (owner === 0 || owner === uid)
        && (!(mode & 0o022) || (path !== work && owner === 0 && Boolean(mode & 0o1000)));
      if (dirname(path) === path) break;
    }
    if (!qualified) return t.skip('requires a qualified workspace ancestry; use a private TMPDIR under a trusted path');
    const base = CONSUMER.baseBranch;
    await f.command(f.source, ['commit', '--allow-empty', '-m', 'Advance base after admission']);
    const currentBase = await f.command(f.source, ['rev-parse', 'HEAD']);
    await f.command(f.source, ['push', f.remote, base]);
    const readCredential = 'synthetic-fetch-credential';
    assert.equal(await prepareCheckout(envelope, { root: work, remote: f.remote, token: readCredential }), cwd);
    assert.equal(await f.command(cwd, ['branch', '--show-current']), envelope.branch);
    assert.equal(await f.command(cwd, ['rev-parse', 'HEAD']), envelope.startHead);
    assert.equal(await f.command(cwd, ['remote', 'get-url', 'origin']), f.remote);
    const config = await f.command(cwd, ['config', '--local', '--list']);
    assert.ok(!config.includes(readCredential));
    assert.ok(!config.includes(Buffer.from(`x-access-token:${readCredential}`).toString('base64')));
    assert.equal(await f.command(cwd, ['rev-parse', `origin/${base}`]), currentBase);

    const first = await f.commit('docs/work.md', 'First durable edit\n');
    await f.command(cwd, ['push', '-u', 'origin', 'HEAD']);
    assert.equal(await f.remoteHead(), first);
    assert.equal(await f.command(cwd, ['rev-parse', '--abbrev-ref', '@{upstream}']), `origin/${envelope.branch}`);

    await f.command(f.source, ['fetch', f.remote, envelope.branch]);
    await f.command(f.source, ['switch', '-c', envelope.branch, first]);
    await writeFile(join(f.source, 'docs', 'parallel.md'), 'Parallel update\n');
    await f.command(f.source, ['add', 'docs/parallel.md']);
    await f.command(f.source, ['commit', '-m', 'Parallel update']);
    await f.command(f.source, ['push', f.remote, envelope.branch]);
    const advanced = await f.remoteHead();
    await f.commit('docs/work.md', 'Second durable edit\n');
    await assert.rejects(f.command(cwd, ['push', 'origin', 'HEAD']), /rejected/);
    assert.equal(await f.remoteHead(), advanced);
    await f.command(cwd, ['fetch', 'origin']);
    await f.command(cwd, ['merge', '@{upstream}', '--no-edit']);
    const integrated = await f.command(cwd, ['rev-parse', 'HEAD']);
    await f.command(cwd, ['push', 'origin', 'HEAD']);
    assert.equal(await f.remoteHead(), integrated);
    assert.equal(await f.command(cwd, ['ls-remote', '--heads', 'origin', `refs/heads/${base}`]),
      `${currentBase}\trefs/heads/${base}`);
  });

  await t.test('App Server remediation tracks its existing branch and current base', async t => {
    const f = await fixture(t, { route: 'app-server', remediation: true, labelLaunch: true });
    const { cwd, envelope } = f;
    const work = dirname(cwd);
    await chmod(work, 0o700);
    for (let path = work; ; path = dirname(path)) {
      const { uid, mode } = await lstat(path);
      const stickyRootAncestor = path !== work && uid === 0 && Boolean(mode & 0o1000);
      if (uid !== 0 && uid !== process.getuid() || (mode & 0o022) && !stickyRootAncestor)
        return t.skip('requires a qualified workspace ancestry; use a private TMPDIR under a trusted path');
      if (dirname(path) === path) break;
    }
    await f.command(f.source, ['commit', '--allow-empty', '-m', 'Advance base after PR admission']);
    const currentBase = await f.command(f.source, ['rev-parse', 'HEAD']);
    await f.command(f.source, ['push', f.remote, CONSUMER.baseBranch]);

    await f.prepare(envelope);
    assert.equal(await f.command(cwd, ['rev-parse', 'HEAD']), envelope.startHead);
    assert.equal(await f.command(cwd, ['rev-parse', '@{upstream}']), envelope.startHead);
    assert.equal(await f.command(cwd, ['rev-parse', '--abbrev-ref', '@{upstream}']), `origin/${envelope.branch}`);
    assert.equal(await f.command(cwd, ['rev-parse', `origin/${CONSUMER.baseBranch}`]), currentBase);
    const updated = await f.commit();
    await f.command(cwd, ['push', 'origin']);
    assert.equal(await f.remoteHead(), updated);
  });

  await t.test('fresh owner launch after exact App Server settlement needs no prior Outcome', async t => {
    const { labelRunName } = await import('../src/launch-metadata.mjs');
    const f = await fixture(t, { route: 'app-server', labelLaunch: true, createAdmission });
    const { envelope, admissionControl, journal, broker, store, api, issue, events } = f;
    const { runId, issueNumber: task, step, attemptId, appServerTarget: target } = envelope;
    await f.command(f.root, ['clone', '--quiet', f.remote, f.cwd]);
    await f.command(f.cwd, ['switch', '-c', envelope.branch, envelope.startHead]);
    const preservedHead = await f.commit();
    const checkpoint = { attemptId, socketPath: target.socketPath, projectRoot: target.projectRoot,
      handoffContract: target.handoffContract, cwd: join(target.workspaceRoot, attemptId),
      threadId: '12345678-1234-1234-1234-123456789abc', turnId: '12345678-1234-1234-1234-123456789abd',
      phase: 'turn-started' };
    const saved = { version: envelope.version, envelope,
      execution: { reserved: true, returned: false, appServer: checkpoint } };
    await journal.put(runId, saved);
    journal.withExistingControllerLock = async (e, observe) => {
      assert.deepEqual(e, envelope);
      return observe();
    };
    const request = { ...f.admissionRequest, runId: runId + 1, step: null };
    issue.labels.push({ name: 'codex-ready-app-server' });
    events.push({ id: 73, event: 'labeled', actor: { login: config.owner, type: 'User' },
      label: { name: 'codex-ready-app-server' }, created_at: '2026-09-04T12:04:00Z' });
    api.getRun = async id => id === request.runId ? { ...f.run, id, created_at: '2026-09-04T12:04:01Z',
      display_title: labelRunName(request, issue) } : { ...f.run, status: 'completed', conclusion: 'failure' };
    const original = await store.get(runId);
    await assert.rejects(broker.invoke(request), { code: 'EXECUTION_SLOT_UNAVAILABLE' });
    assert.deepEqual(await store.get(runId), original);

    const { assertOriginalWorkflowCompleted, installedAdmissionControl } = await import('../src/admission-cli.mjs');
    assert.equal(typeof installedAdmissionControl().assertAppServerAttemptsSettled, 'function');
    await assert.rejects(admissionControl.assertAppServerAttemptsSettled(task), error =>
      error.code === 'PRIOR_EXECUTION_UNRESOLVED' && error.details.unknown.includes(runId));
    const settlement = await admissionControl.reconcileAppServer({ runId, task, step, settle: true,
      checkRun: e => assertOriginalWorkflowCompleted(e, { get: () => api.getRun(runId) }),
      inspect: async (e, observed) => {
        assert.deepEqual(e, envelope);
        assert.deepEqual(observed, checkpoint);
        return { child: 'started', containment: 'turn_failed', appServer: { ...checkpoint,
          phase: 'terminal', status: 'failed', containment: 'turn_failed',
          latestTurnId: checkpoint.turnId, goalStatus: 'paused' } };
      }
    });
    assert.equal(settlement.settled, true);
    assert.equal(settlement.outcomePresent, false);
    assert.equal(settlement.publicationPending, false);
    const settled = await store.get(runId);
    assert.deepEqual(settled.envelope, original.envelope);
    assert.equal(settled.outcome, null);
    await assert.rejects(broker.invoke(f.admissionRequest), { code: 'APP_SERVER_EXECUTION_ALREADY_SETTLED' });
    for (const effect of [{ publicationIntent: { head: preservedHead } },
      { prIntent: true }, { commentIntent: { key: 'outcome' } },
      { commentBodies: { outcome: { sha256: 'a'.repeat(64) } } },
      { readyConsumption: { status: 'uncertain' } }, { handoffComplete: false }]) {
      await store.put(runId, { ...settled, ...effect });
      await assert.rejects(broker.invoke(request), { code: 'PRIOR_EXECUTION_UNRESOLVED' });
      assert.equal(await store.get(request.runId), null);
    }
    await store.put(runId, settled);
    const admitted = await broker.invoke(request);
    assert.equal(admitted.envelope.step, step + 1);
    assert.equal(admitted.envelope.request.lineage.attempt, attemptId);
    assert.equal(admitted.envelope.startHead, envelope.startHead);
    assert.deepEqual(issue.labels, [{ name: `step-${step + 1}` }]);
    await assert.rejects(broker.invoke(request), { code: 'PREDISPATCH_ATTEMPT_FINALIZED' });
    assert.equal((await store.all()).length, 2);
    assert.deepEqual(await store.get(runId), settled);
    assert.deepEqual(await journal.get(runId), saved);
    assert.equal(await f.command(f.cwd, ['rev-parse', 'HEAD']), preservedHead);
    assert.equal(await f.remoteHead(), null);
    assert.equal(f.comments.length, 0);
    assert.equal(f.pushes(), 0);
  });

  await t.test('normal App Server publication completes after the workflow read token expires', async t => {
    const { createGithubApi } = await import('../src/github-api.mjs');
    const token = 'synthetic-installation-token';
    const runToken = 'synthetic-workflow-read-token';
    let expired = false;
    let workflowReads = 0;
    const completionWrites = [];
    const f = await fixture(t, { route: 'app-server', labelLaunch: true, writerCollect: true, createAdmission,
      beforeAdmission: ({ api }) => {
        const fixtureApi = { ...api };
        const { getRun, validations, get, post, ready } = createGithubApi({ token, runToken,
          fetchImpl: async (url, { method, headers, body }) => {
            const path = url.slice('https://api.github.com'.length).replace(`/repos/${selected}`, '');
            if (headers.authorization === `Bearer ${runToken}`) {
              workflowReads++;
              if (expired) return Response.json({ message: 'Bad credentials' }, { status: 401 });
              assert.equal(path, '/actions/runs/99');
              return Response.json(await fixtureApi.getRun());
            }
            assert.equal(headers.authorization, `Bearer ${token}`);
            if (method === 'GET') return Response.json(await fixtureApi.get(path));
            if (expired) completionWrites.push(path);
            if (path === '/graphql') {
              await fixtureApi.ready();
              return Response.json({ data: { markPullRequestReadyForReview: { pullRequest: { id: 'PR_node' } } } });
            }
            return Response.json(await fixtureApi.post(path, JSON.parse(body)));
          } });
        Object.assign(api, { getRun, validations, get, post, ready });
      }
    });
    const { envelope: e, admissionControl, broker } = f;
    const attempt = { runId: e.runId, attemptId: e.attemptId };
    const readsAtAdmission = workflowReads;
    assert.ok(readsAtAdmission > 0);
    let candidate;
    const result = await runAttempt({ ...f, prepare: prepareLocal(f),
      collect: () => broker.invoke({ operation: 'collect-progress', ...attempt }),
      execute: async (_envelope, { saveCheckpoint }) => {
        const checkpoint = { attemptId: e.attemptId, socketPath: e.appServerTarget.socketPath, handoffContract: e.appServerTarget.handoffContract,
          cwd: join(e.appServerTarget.workspaceRoot, e.attemptId), projectRoot: e.appServerTarget.projectRoot,
          threadId: '12345678-1234-1234-1234-123456789abc', turnId: '12345678-1234-1234-1234-123456789abd', phase: 'turn-started' };
        await saveCheckpoint(checkpoint);
        candidate = await f.commit();
        expired = true;
        await assert.rejects(f.api.getRun(e.runId), { status: 401 });
        const nativeReport = 'Native goal completed.';
        await saveCheckpoint({ ...checkpoint, phase: 'terminal', status: 'completed', containment: 'turn_completed',
          latestTurnId: checkpoint.turnId, goalStatus: 'complete', nativeReport, nativeReportTurnId: checkpoint.turnId });
        return { version: e.version, attemptId: e.attemptId, child: 'started', containment: 'turn_completed', nativeReport };
      }
    });
    assert.equal(result.status, 'DELIVERED_PENDING_FRESH_REVIEW');
    assert.equal(result.head, candidate);
    assert.equal(await f.remoteHead(), candidate);
    assert.equal(f.pushes(), 1);
    assert.equal(f.comments.length, 1);
    assert.equal(extractAuthorityRecord(f.comments[0].body).result.revision, candidate);
    assert.equal((await f.api.get('/pulls/43')).draft, false);
    assert.deepEqual(await admissionControl.complete(attempt), { complete: true });
    assert.equal(workflowReads, readsAtAdmission + 1);
    for (const path of ['/pulls', '/issues/43/comments', '/graphql']) assert.ok(completionWrites.includes(path), path);
  });

  await t.test('a disconnect and native goal continuation preserve one checkout, reservation and Writer Outcome', async t => {
    const f = await fixture(t, { route: 'app-server', labelLaunch: true, writerCollect: true, createAdmission });
    const { envelope, admissionControl, journal, broker } = f;
    const { attemptId, runId, issueNumber } = envelope;
    const attempt = { runId, attemptId };
    const checkpoint = { attemptId, socketPath: envelope.appServerTarget.socketPath, handoffContract: envelope.appServerTarget.handoffContract,
      cwd: join(envelope.appServerTarget.workspaceRoot, attemptId), projectRoot: envelope.appServerTarget.projectRoot,
      threadId: '12345678-1234-1234-1234-123456789abc', turnId: '12345678-1234-1234-1234-123456789abd',
      phase: 'turn-started' };
    const latestTurnId = '12345678-1234-1234-1234-123456789abe';
    const terminal = { ...checkpoint, latestTurnId, nativeReport: 'App Server source complete. Fixture check passed.',
      nativeReportTurnId: latestTurnId, goalStatus: 'complete', phase: 'terminal', status: 'completed', containment: 'turn_completed' };
    const { executionEnded, terminalObservation } = await import('../src/execution-completion.mjs');
    const { projectRoot, handoffContract, nativeReport, nativeReportTurnId, ...legacyTerminal } = terminal;
    const { socketPath, workspaceRoot } = envelope.appServerTarget;
    const legacyEnvelope = { ...envelope, appServerTarget: { socketPath, workspaceRoot } };
    const observed = { child: 'started', containment: 'turn_completed', appServer: terminal };
    assert.equal(executionEnded(envelope, observed), true);
    assert.equal(terminalObservation(envelope, observed).appServer.projectRoot, projectRoot);
    assert.equal(executionEnded(envelope, { ...observed, appServer: legacyTerminal }), false);
    assert.equal(executionEnded(legacyEnvelope, observed), false);
    assert.equal(executionEnded(legacyEnvelope, { ...observed, appServer: legacyTerminal }), true);
    for (const patch of [{ goalStatus: 'active' }, { goalStatus: 'unknown' }, { latestTurnId: '' }]) {
      assert.equal(executionEnded(envelope, { child: 'started', containment: 'turn_completed',
        appServer: { ...terminal, ...patch } }), false);
    }
    const collectRequest = { operation: 'collect-progress', ...attempt };
    const request = { ...f, collect: () => broker.invoke(collectRequest) };
    let prepared = 0;
    let starts = 0;
    let reconciliations = 0;
    let sourceHead;
    const interrupted = Object.assign(new Error('Synthetic transport loss'), { code: 'APP_SERVER_CONNECTION_LOST' });
    await assert.rejects(runAttempt({ ...request,
      prepare: async e => { prepared++; await prepareLocal(f)(e); },
      execute: async (e, options) => {
        assert.equal(options.mode, undefined);
        starts++;
        await options.saveCheckpoint(checkpoint);
        sourceHead = await f.commit('docs/work.md', 'Useful source from the App Server turn.\n');
        throw interrupted;
      }
    }), { code: 'APP_SERVER_CONNECTION_LOST' });
    assert.equal((await journal.get(runId)).execution.returned, false);
    assert.deepEqual((await journal.get(runId)).execution.appServer, checkpoint);
    assert.equal((await f.store.get(runId)).outcome, null);
    assert.equal(f.comments.length, 0);
    assert.equal(f.pushes(), 0);
    await assert.rejects(broker.invoke(collectRequest), { code: 'COLLECTION_NOT_ADMITTED' });
    await assert.rejects(admissionControl.assertAppServerAttemptsSettled(issueNumber), { code: 'PRIOR_EXECUTION_UNRESOLVED' });

    const operationId = '12345678-1234-1234-1234-123456789abc';
    await admissionControl.quiesce({ operationId, target: 'a'.repeat(40) });
    await assert.rejects(admissionControl.drained({ operationId }), error => {
      assert.equal(error.code, 'ADMISSION_DRAIN_UNKNOWN');
      assert.deepEqual(error.details.inventory.unknown, [runId]);
      return true;
    });
    await assert.rejects(admissionControl.complete(attempt), { code: 'ADMISSION_COMPLETION_UNKNOWN' });

    const pending = await journal.get(runId);
    await journal.put(runId, { ...pending, execution: { ...pending.execution, returned: true, child: 'started', containment: 'reaped' } });
    await assert.rejects(broker.invoke(collectRequest), { code: 'COLLECTION_NOT_ADMITTED' });
    await assert.rejects(admissionControl.complete(attempt), { code: 'ADMISSION_COMPLETION_UNKNOWN' });
    await journal.put(runId, pending);

    const replay = await broker.invoke(f.admissionRequest);
    assert.equal(replay.resumed, true);
    const result = await runAttempt({ ...request, envelope: replay.envelope, admissionResumed: true,
      prepare: async () => { assert.fail('A reconciled turn must reuse its original checkout.'); },
      execute: async (e, options) => {
        assert.equal(options.mode, 'reconcile');
        assert.deepEqual(options.checkpoint, checkpoint);
        reconciliations++;
        await options.saveCheckpoint(terminal);
        return { version: e.version, attemptId, child: 'started', containment: 'turn_completed', nativeReport: terminal.nativeReport };
      }
    });
    assert.equal(prepared, 1);
    assert.equal(starts, 1);
    assert.equal(reconciliations, 1);
    assert.equal(result.status, 'DELIVERED_PENDING_FRESH_REVIEW');
    assert.equal(result.head, sourceHead);
    assert.equal(result.prNumber, 43);
    assert.equal((await f.api.get('/pulls/43')).draft, false);
    const [outcome] = f.comments.filter(comment => comment.body.startsWith('## Codex Outcome'));
    assert.match(outcome.body, /App Server thread ID: 12345678-1234-1234-1234-123456789abc/);
    assert.match(outcome.body, /Native token usage: source=UNAVAILABLE; scope=UNAVAILABLE/);
    assert.match(outcome.body, /Subagents: permission=On; observed use=UNAVAILABLE/);
    assert.equal(f.pushes(), 1);
    const finalReplay = await runAttempt({ ...request, admissionResumed: true,
      execute: async () => { assert.fail('A published turn must not execute again.'); } });
    assert.equal(finalReplay.outcomeId, result.outcomeId);
    assert.equal(f.pushes(), 1);
    assert.equal(f.comments.filter(comment => comment.body.startsWith('## Codex Outcome')).length, 1);
    assert.deepEqual(await admissionControl.complete(attempt), { complete: true });
    const lifecycle = (await f.store.get(runId)).controllerLifecycle;
    assert.equal(lifecycle.containment, 'turn_completed');
    for (const [key, value] of Object.entries(terminalObservation(envelope, observed).appServer)) {
      assert.equal(lifecycle.appServer[key], value);
    }
    assert.equal(lifecycle.appServer.nativeReport, undefined);
    assert.equal((await admissionControl.drained({ operationId })).drained, true);

    const cli = await fixture(t, { writerCollect: true });
    const cliRun = cli.envelope.runId;
    await cli.journal.put(cliRun, { version: cli.envelope.version, envelope: cli.envelope,
      execution: { reserved: true, returned: true, child: 'started', containment: 'turn_completed', appServer: terminal } });
    await assert.rejects(cli.broker.invoke({ operation: 'collect-progress', runId: cliRun, attemptId: cli.envelope.attemptId }),
      { code: 'COLLECTION_NOT_ADMITTED' });
  });

  for (const [warning, behavior] of [
    ['APP_SERVER_THREAD_NAME_FAILED', 'source'],
    ['APP_SERVER_THREAD_NAME_MISMATCH', 'no-change'],
    ['APP_SERVER_THREAD_NAME_UNVERIFIED', 'failed']
  ]) await t.test(`Writer preserves ${warning} through ${behavior} completion and replay`, async t => {
    const { runAttempt } = await import('../src/attempt.mjs');
    const f = await fixture(t, { route: 'app-server', labelLaunch: true, writerCollect: true });
    const { envelope: e, broker } = f;
    const status = behavior === 'failed' ? 'failed' : 'completed';
    const usage = {
      source: 'codex-app-server-token-usage-updated', scope: 'native-thread-total',
      input_tokens: 211, cached_input_tokens: 74, output_tokens: 13,
      reasoning_output_tokens: 9, total_tokens: 224, model_context_window: 4096,
      observed_turn_id: '12345678-1234-1234-1234-123456789abd'
    };
    const reportedUsage = { ...usage, input_tokens: 9999 };
    const terminal = {
      attemptId: e.attemptId, socketPath: e.appServerTarget.socketPath, handoffContract: e.appServerTarget.handoffContract,
      cwd: join(e.appServerTarget.workspaceRoot, e.attemptId), projectRoot: e.appServerTarget.projectRoot,
      threadId: '12345678-1234-1234-1234-123456789abc', turnId: '12345678-1234-1234-1234-123456789abd',
      latestTurnId: '12345678-1234-1234-1234-123456789abe',
      phase: 'terminal', status, containment: `turn_${status}`, threadNameWarning: warning,
      ...(behavior === 'failed' ? {} : { nativeReport: 'Fixture completed. Fixture check passed.',
        nativeReportTurnId: '12345678-1234-1234-1234-123456789abe' }),
      codexUsage: usage,
      codexProfile: { selectedModel: 'selected-fixture-model', selectedEffort: 'high',
        reroutedModels: ['rerouted-fixture-model'], subagentsUsed: false }
    };
    const request = { ...f, prepare: prepareLocal(f),
      collect: () => broker.invoke({ operation: 'collect-progress', runId: e.runId, attemptId: e.attemptId }),
      execute: async (_envelope, options) => {
        await options.saveCheckpoint(terminal);
        if (behavior === 'source') await f.commit('docs/work.md', 'Useful App Server source despite the display warning.\n');
        if (behavior === 'failed') throw Object.assign(new Error('Fixture native failure'), {
          code: 'APP_SERVER_TURN_FAILED', details: { childState: 'started', containment: terminal.containment,
            executionWarnings: [warning], codexUsage: reportedUsage }
        });
        return { version: e.version, attemptId: e.attemptId, child: 'started', containment: terminal.containment,
          executionWarnings: [warning], codexUsage: reportedUsage, nativeReport: terminal.nativeReport };
      }
    };
    if (behavior === 'failed') await assert.rejects(runAttempt(request), { code: 'APP_SERVER_TURN_FAILED' });
    else assert.equal((await runAttempt(request)).status, 'DELIVERED_PENDING_FRESH_REVIEW');
    const outcomes = f.comments.filter(comment => comment.body.startsWith('## Codex Outcome'));
    assert.equal(outcomes.length, 1);
    const originalBody = outcomes[0].body;
    assert.match(originalBody, new RegExp(warning));
    assert.ok(originalBody.includes(`App Server thread ID: ${terminal.threadId}`));
    assert.match(originalBody, /Server-selected model: selected-fixture-model; effort: high/);
    assert.match(originalBody, /Observed native model reroutes: rerouted-fixture-model/);
    assert.match(originalBody, /Actual backend model\/effort: UNAVAILABLE/);
    assert.ok(originalBody.includes(`Subagents: permission=${e.subagentsAllowed ? 'On' : 'Off'}; observed use=no`));
    assert.match(originalBody, /Native token usage: source=codex-app-server-token-usage-updated; scope=native-thread-total/);
    assert.match(originalBody, /Tokens: input=211; cached input=74; cache write input=UNAVAILABLE; output=13; reasoning output=9; total=224/);
    assert.ok(originalBody.includes(`Latest reported usage snapshot: turn=${usage.observed_turn_id}; model context window=4096`));
    assert.match(originalBody, /Final turn usage snapshot: UNAVAILABLE/);
    for (const privateOrFalse of [terminal.socketPath, terminal.cwd, terminal.projectRoot, 'input=9999', '12345678-1234-1234-1234-123456789a99']) {
      assert.ok(!originalBody.includes(privateOrFalse));
    }
    const outcome = extractAuthorityRecord(originalBody);
    assert.ok(outcome.warnings.some(entry => entry.source.includes(warning)));
    assert.match(outcome.warnings.find(entry => entry.source.includes(warning)).impact, /original native thread/);
    assert.deepEqual((await f.journal.get(e.runId)).execution.executionWarnings, [warning]);
    const replay = { ...request, execute: async () => assert.fail('Warnings must not cause another execution.') };
    if (behavior === 'failed') await assert.rejects(runAttempt(replay), { code: 'APP_SERVER_TURN_FAILED' });
    else assert.equal((await runAttempt(replay)).status, 'DELIVERED_PENDING_FRESH_REVIEW');
    assert.deepEqual(f.comments.filter(comment => comment.body.startsWith('## Codex Outcome')).map(comment => comment.body), [originalBody]);
  });

  for (const operation of ['finish', 'finish-no-change', 'terminal-outcome']) {
    await t.test(`CLI Writer rejects App Server presentation warnings at ${operation}`, async t => {
      const f = await fixture(t, { route: 'auto', streamlinedAdmission: true });
      const e = f.envelope;
      assert.equal(e.backend, undefined);
      let head = e.startHead;
      if (operation === 'finish') {
        await f.prepare(e);
        head = await f.commit();
        const progress = await f.collect(e);
        await f.broker.invoke({ operation: 'publish-progress', runId: e.runId, attemptId: e.attemptId, bundle: progress.bundle });
      }
      for (const warning of [
        'APP_SERVER_THREAD_NAME_FAILED', 'APP_SERVER_THREAD_NAME_MISMATCH', 'APP_SERVER_THREAD_NAME_UNVERIFIED'
      ]) await assert.rejects(f.broker.invoke({ operation, runId: e.runId, attemptId: e.attemptId,
        head, status: 'blocked', executionWarnings: [warning] }), { code: 'EXECUTION_WARNING_INVALID' });
      assert.equal(f.comments.filter(comment => comment.body.startsWith('## Codex Outcome')).length, 0);
    });
  }
});
