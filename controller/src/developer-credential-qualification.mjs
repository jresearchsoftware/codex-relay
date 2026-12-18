import { chmod, lstat, mkdir, mkdtemp, realpath, rm } from 'node:fs/promises';
import { join } from 'node:path';
import { isDeepStrictEqual } from 'node:util';
import { assertRootConsumer, resolveAppServerTarget } from '../../consumer/consumer-config.mjs';
import { CONSUMER } from '../../consumer/consumer.mjs';
import { appServerCommandPermissions, connectAppServer, selectAppServerPermissionProfile, verifyTargetIdentity } from './app-server-connection.mjs';
import { bindDeveloperCredential, developerCredentialEnvironment, installDeveloperCredentialClient,
  verifyDeveloperCredentialAccess } from './developer-credential-binding.mjs';
import { developerCredential, revokeDeveloperCredential } from './writer-auth.mjs';

const fail = code => { throw Object.assign(new Error(code), { code }); };

async function verifyNoCredentialSocket(connection, { cwd, scratch, permissions, code }) {
  const response = await connection.request('command/exec', {
    cwd, ...permissions, timeoutMs: 5_000, outputBytesCap: 128,
    command: ['/usr/bin/node', '-e',
      'const denied = err => ["EACCES", "ENOENT", "EPERM"].includes(err.code) ? 0 : 2; try { process.chdir(process.argv[1]); const s = require("node:net").createConnection("github-access.sock"); s.on("connect", () => { s.destroy(); process.exitCode = 1; }); s.on("error", err => { process.exitCode = denied(err); }); } catch (err) { process.exitCode = denied(err); }',
      scratch]
  }).catch(() => fail(code));
  if (response?.exitCode !== 0 || response.stdout || response.stderr) fail(code);
}

async function prove() {
  const [, , serializedTarget, action, environment = 'standard'] = process.argv;
  if (process.getuid() !== 0 || !serializedTarget || !['install', 'verify'].includes(action) ||
      !['standard', 'privileged'].includes(environment)) fail('DEVELOPER_GITHUB_QUALIFICATION_UNAVAILABLE');
  assertRootConsumer(process.env.RELAY_CONSUMER_CONFIG);
  const target = resolveAppServerTarget(CONSUMER, CONSUMER.repository, environment);
  const desired = JSON.parse(serializedTarget);
  if (target?.developerPublication !== 'github-native-v1' ||
      !isDeepStrictEqual(target, environment === 'privileged' ? { ...desired, environment } : desired))
    fail('DEVELOPER_GITHUB_DESIRED_TARGET_UNAVAILABLE');
  const { workspaceRoot, socketPath } = target;
  const workspace = await lstat(workspaceRoot).catch(() => null);
  if (!workspace?.isDirectory() || workspace.mode & 0o022 || !(workspace.mode & 0o2000) ||
      await realpath(workspaceRoot) !== workspaceRoot) fail('DEVELOPER_GITHUB_WORKSPACE_UNAVAILABLE');
  let connection, cwd, unrelated, binding;
  const credentials = [];
  let expiryShift = 0;
  try {
    connection = await connectAppServer(socketPath, { onNotification() {}, ownsRequest: () => false })
      .catch(() => fail('DEVELOPER_GITHUB_SERVICE_CONTEXT_UNVERIFIED'));
    verifyTargetIdentity(connection, target);
    const permissionProfile = await selectAppServerPermissionProfile(connection, target)
      .catch(() => fail('DEVELOPER_GITHUB_SERVICE_CONTEXT_UNVERIFIED'));
    try { await lstat('/usr/bin/gh'); }
    catch { fail('DEVELOPER_GITHUB_CLI_UNAVAILABLE'); }
    cwd = await mkdtemp(join(workspaceRoot, '.relay-developer-proof-'));
    unrelated = await mkdtemp(join(workspaceRoot, '.relay-developer-isolation-'));
    const metadata = join(cwd, '.git');
    const scratch = join(metadata, 'relay-runtime');
    for (const root of [cwd, unrelated]) {
      const gitDir = join(root, '.git');
      const runtime = join(gitDir, 'relay-runtime');
      await chmod(root, 0o2770);
      for (const dir of [gitDir, runtime]) {
        await mkdir(dir, { mode: 0o700 });
        await chmod(dir, 0o2770);
      }
    }
    if (action === 'install') await installDeveloperCredentialClient();
    binding = await bindDeveloperCredential({ scratch, now: () => Date.now() + expiryShift, invoke: async operation => {
      if (operation === 'developer-credential-release') {
        for (const value of credentials) await revokeDeveloperCredential(value);
        return;
      }
      if (operation === 'developer-credential-open') return;
      const credential = await developerCredential();
      credentials.push(credential);
      if (credentials.length === 2) expiryShift = 0;
      return credential;
    } });
    const env = developerCredentialEnvironment(scratch, CONSUMER.repository, {
      PATH: '/usr/bin:/bin', HOME: scratch, XDG_CONFIG_HOME: join(scratch, 'config'),
      XDG_CACHE_HOME: join(scratch, 'cache'), GIT_TERMINAL_PROMPT: '0',
      GIT_CONFIG_NOSYSTEM: '1', GIT_CONFIG_GLOBAL: '/dev/null',
      GIT_CONFIG_KEY_0: 'safe.directory', GIT_CONFIG_VALUE_0: cwd
    });
    await verifyDeveloperCredentialAccess(connection, { cwd, env, permissionProfile, checkPush: true });
    expiryShift = credentials[0].expiresAt - Date.now() + 1;
    await verifyDeveloperCredentialAccess(connection, { cwd, env, permissionProfile });
    if (credentials.length !== 2 || credentials[0].token === credentials[1].token)
      fail('DEVELOPER_GITHUB_RENEWAL_UNVERIFIED');
    const permissions = appServerCommandPermissions(permissionProfile);
    // Privileged runs can traverse the host. Check that the unrelated attempt
    // has no binding of its own, then prove the original endpoint is retired.
    await verifyNoCredentialSocket(connection, {
      cwd: unrelated,
      scratch: environment === 'privileged' ? join(unrelated, '.git', 'relay-runtime') : scratch,
      permissions, code: 'DEVELOPER_GITHUB_TARGET_ISOLATION_UNVERIFIED'
    });
    await binding.close();
    if (environment === 'privileged') {
      await verifyNoCredentialSocket(connection, {
        cwd, scratch, permissions, code: 'DEVELOPER_GITHUB_REVOCATION_UNVERIFIED'
      });
    }
    process.stdout.write('DEVELOPER_GITHUB_SERVICE_QUALIFIED\n');
  } finally {
    connection?.close();
    try { await binding?.close(); }
    finally {
      if (cwd) await rm(cwd, { force: true, recursive: true });
      if (unrelated) await rm(unrelated, { force: true, recursive: true });
    }
  }
}

try { await prove(); }
catch (error) {
  process.stderr.write((/^DEVELOPER_GITHUB_[A-Z_]{1,60}$/.test(error?.code ?? '') ? error.code
    : 'DEVELOPER_GITHUB_QUALIFICATION_UNAVAILABLE') + '\n');
  process.exitCode = 1;
}
