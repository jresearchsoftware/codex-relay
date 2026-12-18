import { createHash, randomUUID } from 'node:crypto';
import { constants, readFileSync } from 'node:fs';
import { chmod, lstat, mkdir, mkdtemp, open, readFile, realpath, rename, rm, unlink, writeFile } from 'node:fs/promises';
import { createServer } from 'node:net';
import { dirname, join } from 'node:path';
import { appServerCommandPermissions } from './app-server-connection.mjs';

const SOCKET = 'github-access.sock';
const RENEW_BEFORE_MS = 5 * 60 * 1000;
const failure = code => Object.assign(new Error(code), { code });

const CLIENT = readFileSync(new URL('./developer-credential-client.mjs', import.meta.url));
const GH = Buffer.from('#!/bin/sh\nexec /usr/bin/node "${RELAY_DEVELOPER_GITHUB_HELPER:?}" cli "$@"\n');
const CLIENT_REVISION = createHash('sha256').update(CLIENT).update(GH).digest('hex');
const CLIENT_BASE = '/usr/local/lib/codex-relay-github';
const CLIENT_ROOT = join(CLIENT_BASE, CLIENT_REVISION);
const CLIENT_FILES = [['credential.mjs', CLIENT, 0o644], ['gh', GH, 0o755]];

async function verifyClientDirectory(path) {
  const info = await lstat(path);
  if (!info.isDirectory() || info.uid !== 0 || (info.mode & 0o777) !== 0o755)
    throw failure('DEVELOPER_GITHUB_CLIENT_UNAVAILABLE');
}

export async function installDeveloperCredentialClient() {
  if (process.getuid() !== 0) throw failure('DEVELOPER_GITHUB_CLIENT_UNAVAILABLE');
  const created = await mkdir(CLIENT_BASE, { mode: 0o755 }).then(() => true, error => {
    if (error.code !== 'EEXIST') throw error;
    return false;
  });
  if (created) await chmod(CLIENT_BASE, 0o755);
  await verifyClientDirectory(CLIENT_BASE);
  if (!await lstat(CLIENT_ROOT).catch(error => {
    if (error.code !== 'ENOENT') throw error;
  })) {
    const staging = await mkdtemp(join(CLIENT_BASE, '.staging-'));
    try {
      for (const [file, contents, mode] of CLIENT_FILES) {
        const path = join(staging, file);
        await writeFile(path, contents, { flag: 'wx', mode });
        await chmod(path, mode);
      }
      await chmod(staging, 0o755);
      await rename(staging, CLIENT_ROOT).catch(error => {
        if (error.code !== 'ENOTEMPTY' && error.code !== 'EEXIST') throw error;
      });
    } finally { await rm(staging, { recursive: true, force: true }); }
  }
  await verifyClientDirectory(CLIENT_ROOT);
  for (const [file, contents, mode] of CLIENT_FILES) {
    const path = join(CLIENT_ROOT, file);
    const info = await lstat(path);
    if (!info.isFile() || info.uid !== 0 || (info.mode & 0o777) !== mode || !(await readFile(path)).equals(contents))
      throw failure('DEVELOPER_GITHUB_CLIENT_UNAVAILABLE');
  }
}

export function developerCredentialEnvironment(scratch, repository, environment, clientRoot = CLIENT_ROOT) {
  return {
    ...environment,
    PATH: `${clientRoot}:${environment.PATH}`,
    RELAY_DEVELOPER_GITHUB_HELPER: join(clientRoot, 'credential.mjs'),
    RELAY_DEVELOPER_GITHUB_RUNTIME: scratch,
    RELAY_DEVELOPER_GITHUB_REPOSITORY: repository,
    GIT_CONFIG_COUNT: '4',
    GIT_CONFIG_KEY_1: 'credential.helper', GIT_CONFIG_VALUE_1: '',
    GIT_CONFIG_KEY_2: 'credential.helper',
    GIT_CONFIG_VALUE_2: '!/usr/bin/node "$RELAY_DEVELOPER_GITHUB_HELPER" git',
    GIT_CONFIG_KEY_3: 'credential.useHttpPath', GIT_CONFIG_VALUE_3: 'true'
  };
}

export async function verifyDeveloperCredentialAccess(connection, { cwd, env, permissionProfile, checkPush = false }) {
  const response = await connection.request('command/exec', {
    cwd, env: { ...env, GH_TOKEN: null, GITHUB_TOKEN: null }, ...appServerCommandPermissions(permissionProfile), timeoutMs: 17_000,
    outputBytesCap: 512, command: ['/usr/bin/node', env.RELAY_DEVELOPER_GITHUB_HELPER, 'probe',
      ...(checkPush ? ['--push-dry-run'] : [])]
  }).catch(() => { throw failure('DEVELOPER_GITHUB_SERVICE_CONTEXT_UNVERIFIED'); });
  if (response?.exitCode !== 0 || response.stdout || response.stderr) {
    const code = response?.stderr?.trim();
    throw failure(/^DEVELOPER_GITHUB_[A-Z_]{1,60}$/.test(code ?? '') ? code
      : 'DEVELOPER_GITHUB_SERVICE_CONTEXT_UNVERIFIED');
  }
}

export async function bindDeveloperCredential({ scratch, invoke, now = Date.now }) {
  const leaseId = randomUUID();
  const sockets = new Set();
  let directory, server, socketPath, credential, pending;
  let stopping = false, closed;
  let opened = false;
  const call = suffix => invoke(`developer-credential-${suffix}`, { leaseId });
  const current = async () => {
    if (stopping) throw failure('DEVELOPER_GITHUB_LEASE_NOT_ADMITTED');
    if (credential?.expiresAt > now() + RENEW_BEFORE_MS) return credential;
    pending ??= call('renew').then(value => credential = value).finally(() => { pending = undefined; });
    return pending;
  };
  const close = () => closed ??= (async () => {
    stopping = true;
    for (const socket of sockets) socket.destroy();
    try {
      if (server?.listening) await new Promise((resolve, reject) => server.close(error => error ? reject(error) : resolve()));
    } finally {
      await directory?.close();
      await pending?.catch(() => {});
      if (opened) await call('release');
    }
  })();
  try {
    if (await realpath(scratch) !== scratch) throw failure('DEVELOPER_GITHUB_BINDING_INVALID');
    const flags = constants.O_RDONLY | constants.O_DIRECTORY | constants.O_NOFOLLOW;
    const checkout = await open(dirname(dirname(scratch)), flags);
    try {
      const metadata = await open(join('/proc/self/fd', String(checkout.fd), '.git'), flags);
      try { directory = await open(join('/proc/self/fd', String(metadata.fd), 'relay-runtime'), flags); }
      finally { await metadata.close(); }
    } finally { await checkout.close(); }
    if ((await directory.stat()).uid !== process.getuid()) throw failure('DEVELOPER_GITHUB_BINDING_INVALID');
    // Pin the attempt directory and use a short pathname even for long
    // installation and repository paths. The helper connects relative to it.
    socketPath = join('/proc/self/fd', String(directory.fd), SOCKET);
    const previous = await lstat(socketPath).catch(error => {
      if (error.code !== 'ENOENT') throw error;
    });
    if (previous) {
      if (!previous.isSocket() || previous.uid !== process.getuid()) throw failure('DEVELOPER_GITHUB_BINDING_INVALID');
      await unlink(socketPath);
    }
    opened = true;
    await call('open');
    server = createServer(socket => {
      sockets.add(socket);
      socket.on('error', () => {});
      socket.on('close', () => sockets.delete(socket));
      socket.setTimeout(60_000, () => socket.destroy());
      current().then(value => {
        if (!stopping) socket.end(JSON.stringify({ token: value.token, expiresAt: value.expiresAt }));
      }, error => {
        const code = error?.code;
        if (!stopping) socket.end(JSON.stringify({ code: /^DEVELOPER_GITHUB_[A-Z_]{1,60}$/.test(code ?? '')
          ? code : 'DEVELOPER_GITHUB_RENEWAL_UNAVAILABLE' }));
      });
    });
    server.maxConnections = 32;
    await new Promise((resolve, reject) => {
      server.once('error', reject);
      // Node binds a Unix pathname synchronously. Apply its mode at creation,
      // without chmod on a path the Developer could replace after bind.
      const previousMask = process.umask(0o117);
      try { server.listen(socketPath, () => { server.off('error', reject); resolve(); }); }
      finally { process.umask(previousMask); }
    });
    return { close };
  } catch (error) {
    await close();
    throw /^DEVELOPER_GITHUB_[A-Z_]{1,60}$/.test(error?.code ?? '') ? error : failure('DEVELOPER_GITHUB_BINDING_INVALID');
  }
}
