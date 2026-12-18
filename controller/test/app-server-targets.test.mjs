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
  const standard = { socketPath: '/run/standard-relay/control.sock', workspaceRoot: '/srv/standard-relay/work',
    projectRoot: '/srv/standard-relay/project', codexHome: '/srv/standard-relay/home', teamWorkflow };
  const privileged = { socketPath: '/run/owner-relay/control.sock', workspaceRoot: '/srv/owner-relay/work',
    projectRoot: '/srv/owner-relay/project', codexHome: '/srv/owner-relay/home', teamWorkflow };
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
  }
});
