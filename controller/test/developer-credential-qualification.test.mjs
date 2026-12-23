import assert from 'node:assert/strict';
import { execFile } from 'node:child_process';
import { chmod, mkdir, mkdtemp, readdir, readFile, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';
import { promisify } from 'node:util';

const exec = promisify(execFile);
const entrypoint = new URL('../src/developer-credential-qualification.mjs', import.meta.url);

const preload = `
import assert from 'node:assert/strict';
import { registerHooks } from 'node:module';

const entrypoint = process.env.QUALIFICATION_ENTRYPOINT;
const getuid = process.getuid;
process.getuid = () => {
  process.getuid = getuid;
  return 0;
};

registerHooks({
  resolve(specifier, context, next) {
    if (context.parentURL !== entrypoint) return next(specifier, context);
    const original = next(specifier, context).url;
    let source;
    switch (specifier) {
      case 'node:fs/promises':
        source = "export { chmod, mkdir, mkdtemp, realpath, rm } from 'node:fs/promises';" +
          "import { lstat as original } from 'node:fs/promises';" +
          "export const lstat = path => path === '/usr/bin/gh' ? {} : original(path);";
        break;
      case '../../consumer/consumer-config.mjs':
        source = 'export { resolveAppServerTarget } from ' + JSON.stringify(original) +
          '; export function assertRootConsumer() {}';
        break;
      case './app-server-connection.mjs':
        source = 'export { appServerCommandPermissions, selectAppServerPermissionProfile, verifyTargetIdentity } from ' + JSON.stringify(original) + ';' + \`
          import assert from 'node:assert/strict';
          import { appendFileSync, closeSync, existsSync, openSync } from 'node:fs';
          import { createConnection } from 'node:net';
          import { join } from 'node:path';
          const trace = value => appendFileSync(process.env.QUALIFICATION_TRACE, value + '\\\\n');
          export async function connectAppServer(path) {
            const target = JSON.parse(process.argv[2]);
            assert.equal(path, target.socketPath);
            trace('connect');
            return {
              codexHome: target.codexHome,
              close() { trace('disconnect'); },
              async request(method, params) {
                if (method === 'configRequirements/read') {
                  trace('managed');
                  return { requirements: {
                    defaultPermissions: 'relay-developer', allowedPermissionProfiles: { 'relay-developer': true }
                  } };
                }
                assert.equal(method, 'command/exec');
                const privileged = process.argv[4] === 'privileged';
                assert.equal(params.permissionProfile, privileged ? undefined : 'relay-developer');
                assert.deepEqual(params.sandboxPolicy, privileged ? { type: 'dangerFullAccess' } : undefined);
                if (params.command[2] !== 'probe') {
                  const probe = params.command[3];
                  if (privileged) {
                    assert.equal(probe, join(params.cwd, '.git', 'relay-runtime'));
                    assert.equal(existsSync(join(probe, 'github-access.sock')), false);
                  }
                  trace(params.cwd.includes('.relay-developer-isolation-') ? 'isolation' : 'retired');
                } else {
                  trace(params.command[3] === '--push-dry-run' ? 'push' : 'read');
                  const directory = openSync(params.env.RELAY_DEVELOPER_GITHUB_RUNTIME, 'r');
                  try {
                    await new Promise((resolve, reject) => {
                      let result = '';
                      const socket = createConnection('/proc/self/fd/' + directory + '/github-access.sock');
                      socket.setEncoding('utf8');
                      socket.on('error', reject);
                      socket.on('data', chunk => { result += chunk; });
                      socket.on('end', () => {
                        if (/^synthetic-/.test(JSON.parse(result).token)) resolve();
                        else reject(new Error('missing synthetic credential'));
                      });
                    });
                  } finally {
                    closeSync(directory);
                  }
                }
                return { exitCode: 0, stdout: '', stderr: '' };
              }
            };
          }
        \`;
        break;
      case './developer-credential-binding.mjs':
        source = 'export { bindDeveloperCredential, developerCredentialEnvironment, verifyDeveloperCredentialAccess } from ' +
          JSON.stringify(original) + ';' +
          "import { appendFileSync } from 'node:fs';" +
          "export const installDeveloperCredentialClient = () => appendFileSync(process.env.QUALIFICATION_TRACE, 'install\\\\n');";
        break;
      case './writer-auth.mjs':
        source = "import { appendFileSync } from 'node:fs';" +
          "const trace = value => appendFileSync(process.env.QUALIFICATION_TRACE, value + '\\\\n');" +
          "let count = 0; export function developerCredential() {" +
          "trace('mint'); return { token: 'synthetic-' + ++count, expiresAt: Date.now() + 3600000 }; }" +
          "export function revokeDeveloperCredential(value) { assertSynthetic(value); trace('revoke'); }" +
          "function assertSynthetic(value) { if (!value.token.startsWith('synthetic-')) throw new Error('unexpected credential'); }";
        break;
      default:
        return next(specifier, context);
    }
    assert.ok(source);
    return { url: 'data:text/javascript,' + encodeURIComponent(source), shortCircuit: true };
  }
});
`;

test('Developer GitHub qualification entrypoint installs and verifies each selected target', { skip: process.platform !== 'linux' }, async t => {
  const root = await mkdtemp(join(tmpdir(), 'relay-dg-'));
  t.after(() => rm(root, { recursive: true, force: true }));
  const config = JSON.parse(await readFile(new URL('../../consumer/fixtures/example.json', import.meta.url)));
  const targets = {};
  for (const environment of ['standard', 'privileged']) {
    const workspaceRoot = join(root, environment);
    await mkdir(workspaceRoot);
    await chmod(workspaceRoot, 0o2750);
    targets[environment] = {
      workspaceRoot, socketPath: '/run/relay-test-' + process.pid + '/' + environment + '.sock',
      codexHome: join(root, environment + '-home'),
      projectRoot: join(root, environment + '-project'),
      teamWorkflow: 'coordinator-developer-v1', developerPublication: 'github-native-v1'
    };
  }
  config.repositoryAppServerTargets = { [config.repository]: { ...targets.standard, privileged: targets.privileged } };
  const consumer = join(root, 'consumer.json');
  const loader = join(root, 'preload.mjs');
  await writeFile(consumer, JSON.stringify(config), { mode: 0o600 });
  await writeFile(loader, preload);
  for (const environment of ['standard', 'privileged']) {
    for (const action of ['install', 'verify']) {
      const trace = join(root, environment + '-' + action);
      const target = targets[environment];
      const { stdout, stderr } = await exec(process.execPath, [
        '--import', loader, fileURLToPath(entrypoint), JSON.stringify(target), action, environment
      ], { timeout: 10_000, env: { ...process.env, RELAY_CONSUMER_CONFIG: consumer, RELAY_REPOSITORY: config.repository,
        QUALIFICATION_ENTRYPOINT: entrypoint.href, QUALIFICATION_TRACE: trace } });
      assert.equal(stderr, '');
      assert.equal(stdout, 'DEVELOPER_GITHUB_SERVICE_QUALIFIED\n');
      assert.deepEqual((await readFile(trace, 'utf8')).trimEnd().split('\n'), [
        'connect', ...(environment === 'standard' ? ['managed'] : []), ...(action === 'install' ? ['install'] : []),
        'push', 'mint', 'read', 'mint', 'isolation', 'revoke', 'revoke', ...(environment === 'privileged' ? ['retired'] : []), 'disconnect'
      ]);
      assert.deepEqual(await readdir(target.workspaceRoot), []);
    }
  }
});
