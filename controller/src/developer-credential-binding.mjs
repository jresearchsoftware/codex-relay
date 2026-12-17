import { randomUUID } from 'node:crypto';
import { constants } from 'node:fs';
import { chmod, lstat, mkdir, open, readFile, realpath, unlink, writeFile } from 'node:fs/promises';
import { createServer } from 'node:net';
import { dirname, join } from 'node:path';

const SOCKET = 'github-access.sock';
const RENEW_BEFORE_MS = 5 * 60 * 1000;
const failure = code => Object.assign(new Error(code), { code });

export async function installDeveloperCredentialClient(scratch) {
  const helper = join(scratch, 'github-access.mjs');
  await writeFile(helper, await readFile(new URL('./developer-credential-client.mjs', import.meta.url)), { flag: 'wx', mode: 0o640 });
  await chmod(helper, 0o640);
  const bin = join(scratch, 'bin');
  await mkdir(bin, { mode: 0o750 });
  await chmod(bin, 0o2750);
  await writeFile(join(bin, 'gh'), '#!/bin/sh\nexec /usr/bin/node "${RELAY_DEVELOPER_GITHUB_HELPER:?}" cli "$@"\n', {
    flag: 'wx', mode: 0o750
  });
  await chmod(join(bin, 'gh'), 0o750);
}

export function developerCredentialEnvironment(scratch, repository, environment) {
  return {
    ...environment,
    PATH: `${join(scratch, 'bin')}:${environment.PATH}`,
    RELAY_DEVELOPER_GITHUB_HELPER: join(scratch, 'github-access.mjs'),
    RELAY_DEVELOPER_GITHUB_REPOSITORY: repository,
    GIT_CONFIG_COUNT: '4',
    GIT_CONFIG_KEY_1: 'credential.helper', GIT_CONFIG_VALUE_1: '',
    GIT_CONFIG_KEY_2: 'credential.helper',
    GIT_CONFIG_VALUE_2: '!/usr/bin/node "$RELAY_DEVELOPER_GITHUB_HELPER" git',
    GIT_CONFIG_KEY_3: 'credential.useHttpPath', GIT_CONFIG_VALUE_3: 'true'
  };
}

export async function verifyDeveloperCredentialAccess(connection, { cwd, env, permissionProfile }) {
  const response = await connection.request('command/exec', {
    cwd, env: { ...env, GH_TOKEN: null, GITHUB_TOKEN: null }, permissionProfile, timeoutMs: 17_000,
    outputBytesCap: 512, command: ['/usr/bin/node', env.RELAY_DEVELOPER_GITHUB_HELPER, 'probe']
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
    credential = await call('open');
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
