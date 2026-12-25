import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtemp, readFile, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { validateConsumer, resolveAppServerTarget } from '../../consumer/consumer-config.mjs';
import { canonicalAuthorityJson, sha256Body } from '../../contracts/src/github-authority.mjs';

test('owner ready event selects one configured target and seals it to the common adapter', async t => {
  const root = await mkdtemp(join(tmpdir(), 'relay-app-server-targets-'));
  t.after(() => rm(root, { recursive: true, force: true }));
  const config = JSON.parse(await readFile(new URL('../../consumer/fixtures/example.json', import.meta.url), 'utf8'));
  const teamWorkflow = 'coordinator-developer-v1';
  const developerPublication = 'github-native-v1';
  const standard = { socketPath: '/run/standard-relay/control.sock', workspaceRoot: '/srv/standard-relay/work',
    projectRoot: '/srv/standard-relay/project', codexHome: '/srv/standard-relay/home', teamWorkflow, developerPublication };
  const privileged = { socketPath: '/run/owner-relay/control.sock', workspaceRoot: '/srv/owner-relay/work',
    projectRoot: '/srv/owner-relay/project', codexHome: '/srv/owner-relay/home', teamWorkflow, developerPublication };
  config.repositoryAppServerTargets = { [config.repository]: { ...standard, privileged } };
  assert.deepEqual(resolveAppServerTarget(validateConsumer(config)), standard);
  assert.throws(() => validateConsumer({ ...config, repositoryAppServerTargets: {
    [config.repository]: { ...standard, privileged: { ...privileged, projectRoot: standard.projectRoot } }
  } }), { code: 'CONSUMER_CONFIG_INVALID' });
  assert.throws(() => validateConsumer({ ...config, repositoryAppServerTargets: {
    [config.repository]: { ...standard, privileged: { ...privileged, codexHome: `${privileged.workspaceRoot}/home` } }
  } }), { code: 'CONSUMER_CONFIG_INVALID' });
  const { verifyTargetIdentity } = await import('../src/app-server-connection.mjs');
  assert.doesNotThrow(() => verifyTargetIdentity({ codexHome: privileged.codexHome }, privileged));
  assert.throws(() => verifyTargetIdentity({ codexHome: standard.codexHome }, privileged),
    { code: 'APP_SERVER_INSTANCE_MISMATCH' });
  const configPath = join(root, 'consumer.json');
  await writeFile(configPath, JSON.stringify(config), { mode: 0o600 });
  process.env.RELAY_CONSUMER_CONFIG = configPath;
  const { fixture } = await import('./fixture.mjs');
  const { validateEnvelope } = await import('../src/execution-contract.mjs');
  const { appServerAssignment } = await import('../src/attempt-runtime.mjs');
  for (const [command, binding] of [['app-server', standard], ['app-server-privileged', { ...privileged, environment: 'privileged' }]]) {
    const f = await fixture(t, { route: command, labelLaunch: true });
    const e = f.envelope;
    assert.equal(e.backend, 'app-server');
    assert.equal(e.route, 'auto');
    assert.deepEqual(e.appServerTarget, { ...binding, handoffContract: 'native-report-v1' });
    assert.equal(e.request.app_server_target_sha256, sha256Body(canonicalAuthorityJson(e.appServerTarget)));
    const other = command === 'app-server' ? 'app-server-privileged' : 'app-server';
    assert.throws(() => validateEnvelope({ ...e, readyLabel: `codex-ready-${other}` }),
      { code: 'APP_SERVER_TARGET_BINDING_CHANGED' });
    await assert.rejects(f.broker.invoke({ ...f.admissionRequest, route: other }), { code: 'RUN_BINDING_CHANGED' });
    // #374 Step 4 treated the CI instruction as reserving a separately
    // authorized disposable TEST installation for CI, despite reported access.
    const functionalTask = 'Install and configure the Native broker in owned disposable TEST, exercise its service, and roll back.';
    for (const direct of [false, true]) {
      // A retained Writer admission can share a target now configured for direct publication.
      const appServerTarget = { ...e.appServerTarget };
      if (!direct) delete appServerTarget.developerPublication;
      const request = { ...e.request, app_server_target_sha256: sha256Body(canonicalAuthorityJson(appServerTarget)) };
      const input = command === 'app-server-privileged' ? functionalTask : 'Run local candidate checks.';
      const { inputText } = appServerAssignment({ ...e, appServerTarget, request, input });
      assert.ok(inputText.startsWith(input));
      assert.ok(inputText.includes(`Leave routine root/sudo-only installed-runtime proof to native Exact-head CI after ${direct ? '' : 'Writer '}publication.`));
      assert.match(inputText, /run applicable unprivileged local checks and report checks you cannot execute/);
      assert.match(inputText, /Pending native proof alone does not block an otherwise completed local implementation/);
      assert.match(inputText, /Claim CI success only from observed native checks on the exact candidate/);
      assert.match(inputText, /when the admitted Task explicitly authorizes functional work in disposable TEST, perform the required installation, configuration, service operations and rollback/);
      assert.match(inputText, /using only administrative access already available to this execution/);
      assert.match(inputText, /Confirm the TEST target and ownership, and hold the required claim when using shared TEST/);
      assert.match(inputText, /preserve PROD, other non-TEST users, credentials and other active work/);
      assert.match(inputText, /grants no privileges. Do not attempt privilege escalation or bypass access controls/);
      assert.match(inputText, /If required access is missing, report the specific blocked operation, missing capability and redacted evidence/);
      assert.match(inputText, direct ? /normal non-force push/ : /hand the local candidate to Writer without using GitHub credentials/);
    }
  }
});
