import { chmod, lstat, mkdir, mkdtemp, realpath, rm } from 'node:fs/promises';
import { join } from 'node:path';
import { isDeepStrictEqual } from 'node:util';
import { assertRootConsumer, resolveAppServerTarget } from '../../consumer/consumer-config.mjs';
import { CONSUMER } from '../../consumer/consumer.mjs';
import { appServerCommandPermissions, connectAppServer, MANAGED_PERMISSION_PROFILE,
  PREDECESSOR_PERMISSION_PROFILE, verifyManagedRequirements, verifyTargetIdentity } from './app-server-connection.mjs';
import { bindDeveloperCredential, developerCredentialEnvironment, installDeveloperCredentialClient,
  verifyDeveloperCredentialAccess } from './developer-credential-binding.mjs';
import { developerCredential, revokeDeveloperCredential } from './writer-auth.mjs';

const fail = (code, details) => { throw Object.assign(new Error(code), { code }, details); };

async function permissionProfile(connection, preparing) {
  const requirements = (await connection.request('configRequirements/read', {})
    .catch(() => fail('DEVELOPER_GITHUB_SERVICE_CONNECTIVITY_UNVERIFIED')))?.requirements;
  const allowed = requirements?.allowedPermissionProfiles;
  // Only the managed predecessor's unambiguous requirements are accepted
  // as migration input. No attempt is launched with this profile.
  if (preparing && requirements?.defaultPermissions === PREDECESSOR_PERMISSION_PROFILE &&
      isDeepStrictEqual(allowed, { [PREDECESSOR_PERMISSION_PROFILE]: true })) return PREDECESSOR_PERMISSION_PROFILE;
  try { return verifyManagedRequirements(requirements).defaultPermissions; }
  catch ({ observedProfile, predecessorEnabled }) {
    fail('DEVELOPER_GITHUB_PROFILE_MISMATCH', { observedProfile, predecessorEnabled });
  }
}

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
  const [, , serializedTarget, action, environment = 'standard', serviceUser, serviceHome] = process.argv;
  const preparing = action === 'prepare' || action === 'prepare-recovery';
  if (process.getuid() !== 0 || !serializedTarget || !['install', 'verify', 'prepare', 'prepare-recovery'].includes(action) ||
      !['standard', 'privileged'].includes(environment) ||
      (preparing && (environment !== 'standard' || !serviceUser || serviceUser === 'root' || !serviceHome)))
    fail('DEVELOPER_GITHUB_QUALIFICATION_UNAVAILABLE');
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
  try { await lstat('/usr/bin/gh'); }
  catch { fail('DEVELOPER_GITHUB_CLI_UNAVAILABLE'); }
  if (action === 'prepare-recovery') {
    // The protected retained activity check allows explicitly authorized
    // recovery from a stopped service. Activation must still prove the target.
    await installDeveloperCredentialClient();
    process.stdout.write('DEVELOPER_GITHUB_CLIENT_PREPARED\n');
    return;
  }
  let connection, cwd, unrelated, binding;
  const credentials = [];
  let expiryShift = 0;
  try {
    connection = await connectAppServer(socketPath, { onNotification() {}, ownsRequest: () => false })
      .catch(error => fail(error.code === 'APP_SERVER_PLATFORM_UNSUPPORTED'
        ? 'DEVELOPER_GITHUB_SERVICE_IDENTITY_UNVERIFIED' : 'DEVELOPER_GITHUB_SERVICE_CONNECTIVITY_UNVERIFIED'));
    try {
      verifyTargetIdentity(connection, target);
      if (preparing) verifyTargetIdentity(connection, { codexHome: serviceHome });
    } catch { fail('DEVELOPER_GITHUB_SERVICE_IDENTITY_UNVERIFIED'); }
    const profile = environment === 'privileged' ? undefined : await permissionProfile(connection, preparing);
    if (preparing) {
      const identity = await connection.request('command/exec', {
        cwd: workspaceRoot, ...appServerCommandPermissions(profile), timeoutMs: 5_000,
        outputBytesCap: 128, command: ['/usr/bin/id', '-un']
      }).catch(() => fail('DEVELOPER_GITHUB_SERVICE_IDENTITY_UNVERIFIED'));
      if (identity?.exitCode !== 0 || identity.stdout !== serviceUser + '\n' || identity.stderr !== '')
        fail('DEVELOPER_GITHUB_SERVICE_IDENTITY_UNVERIFIED');
      await installDeveloperCredentialClient();
      process.stdout.write('DEVELOPER_GITHUB_CLIENT_PREPARED\n');
      return;
    }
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
    await verifyDeveloperCredentialAccess(connection, { cwd, env, permissionProfile: profile, checkPush: true });
    if (credentials.length !== 1) fail('DEVELOPER_GITHUB_ACCESS_UNVERIFIED');
    expiryShift = credentials[0].expiresAt - Date.now() + 1;
    await verifyDeveloperCredentialAccess(connection, { cwd, env, permissionProfile: profile })
      .catch(() => fail('DEVELOPER_GITHUB_RENEWAL_UNVERIFIED'));
    if (credentials.length !== 2 || credentials[0].token === credentials[1].token)
      fail('DEVELOPER_GITHUB_RENEWAL_UNVERIFIED');
    const permissions = appServerCommandPermissions(profile);
    // A separate attempt has no lease of its own. Both targets must lose
    // access to the original endpoint when the binding is retired.
    await verifyNoCredentialSocket(connection, {
      cwd: unrelated, scratch: join(unrelated, '.git', 'relay-runtime'),
      permissions, code: 'DEVELOPER_GITHUB_TARGET_ISOLATION_UNVERIFIED'
    });
    await binding.close();
    await verifyNoCredentialSocket(connection, {
      cwd, scratch, permissions, code: 'DEVELOPER_GITHUB_REVOCATION_UNVERIFIED'
    });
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
  const code = /^DEVELOPER_GITHUB_[A-Z_]{1,60}$/.test(error?.code ?? '') ? error.code
    : 'DEVELOPER_GITHUB_QUALIFICATION_UNAVAILABLE';
  process.stderr.write(code + '\n');
  if (code === 'DEVELOPER_GITHUB_PROFILE_MISMATCH') {
    const expected = process.argv[3] === 'prepare'
      ? MANAGED_PERMISSION_PROFILE + ',' + PREDECESSOR_PERMISSION_PROFILE : MANAGED_PERMISSION_PROFILE;
    const observed = [MANAGED_PERMISSION_PROFILE, PREDECESSOR_PERMISSION_PROFILE].includes(error.observedProfile)
      ? error.observedProfile : 'unknown';
    const conflict = error.predecessorEnabled && observed !== PREDECESSOR_PERMISSION_PROFILE
      ? ';alsoEnabled=' + PREDECESSOR_PERMISSION_PROFILE : '';
    process.stderr.write(`expected=${expected};observed=${observed}${conflict}\n`);
  }
  process.exitCode = 1;
}
