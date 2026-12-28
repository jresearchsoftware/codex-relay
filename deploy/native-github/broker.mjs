import { randomUUID } from 'node:crypto';
import { lstat, open, readFile, readdir, rename, unlink } from 'node:fs/promises';
import { createServer } from 'node:net';
import { isAbsolute, join } from 'node:path';
import { pathToFileURL } from 'node:url';
import { DEVELOPER_TOKEN_PERMISSIONS, repositoryCredential, revokeDeveloperCredential,
  signAppJwt } from '../../controller/src/github-app-auth.mjs';
import { failure, identities, readMessage, repositoryPattern, sendMessage, tokenPattern } from './protocol.mjs';

export const reviewerPermissions = Object.freeze({
  metadata: 'read', pull_requests: 'write', issues: 'read', actions: 'read', checks: 'read'
});
const permissions = { writer: DEVELOPER_TOKEN_PERMISSIONS, reviewer: reviewerPermissions };
const pendingCode = 'NATIVE_GITHUB_REVOCATION_PENDING';

async function protectedFile(path, modes) {
  const stat = await lstat(path);
  if (!stat.isFile() || stat.uid !== 0 || !modes.includes(stat.mode & 0o777))
    throw failure('NATIVE_GITHUB_CONFIGURATION_INVALID');
  return readFile(path, 'utf8');
}

export async function loadConfiguration(path) {
  const config = JSON.parse(await protectedFile(path, [0o600]));
  for (const identity of identities) {
    const entry = config?.[identity];
    if (typeof entry?.appId !== 'string' || !/^[1-9]\d{0,19}$/.test(entry.appId)
        || typeof entry.installationId !== 'string' || !/^[1-9]\d{0,19}$/.test(entry.installationId)
        || typeof entry.privateKeyFile !== 'string' || !isAbsolute(entry.privateKeyFile)
        || !Array.isArray(entry.repositories) || !entry.repositories.length
        || !entry.repositories.every(repo => typeof repo === 'string' && repositoryPattern.test(repo)))
      throw failure('NATIVE_GITHUB_CONFIGURATION_INVALID');
  }
  if (config.writer.appId === config.reviewer.appId || config.writer.installationId === config.reviewer.installationId)
    throw failure('NATIVE_GITHUB_CONFIGURATION_INVALID');
  return config;
}

async function githubRequest(path, { method = 'GET', token, jwt, body }) {
  const response = await fetch('https://api.github.com' + path, {
    method, redirect: 'error', signal: AbortSignal.timeout(15_000),
    headers: {
      authorization: 'Bearer ' + (jwt ?? token), accept: 'application/vnd.github+json',
      'content-type': 'application/json', 'user-agent': 'codex-relay-native-github',
      'x-github-api-version': '2022-11-28'
    },
    body: body === undefined ? undefined : JSON.stringify(body)
  });
  if (!response.ok) {
    await response.body?.cancel();
    throw Object.assign(failure('NATIVE_GITHUB_REQUEST_FAILED'), {
      details: { githubFailure: { status: response.status } }
    });
  }
  return response.status === 204 ? {} : response.json();
}

function issue({ identity, repository, entry, retain }) {
  // Read the existing protected key at issuance so owner rotation takes effect.
  return repositoryCredential(repository, permissions[identity], {
    installationId: entry.installationId, request: githubRequest,
    jwt: async () => signAppJwt(entry.appId, await protectedFile(entry.privateKeyFile,
      identity === 'writer' ? [0o600] : [0o600, 0o640])),
    retain
  });
}

export async function createBroker({ state, config, issueCredential = issue,
  revoke = credential => revokeDeveloperCredential(credential, { request: githubRequest }), report = code => process.stderr.write(code + '\n') }) {
  // The service manager gives this process a private state directory and
  // serializes it as one service instance.
  const leased = new Set();
  const retiring = new Set();
  const clients = new Set();
  const sockets = new Set();

  async function retire(path, known) {
    if (retiring.has(path)) return;
    retiring.add(path);
    try {
      const credential = known ?? JSON.parse(await readFile(path, 'utf8'));
      if (!tokenPattern.test(credential.token) || !Number.isSafeInteger(credential.expiresAt))
        throw failure('NATIVE_GITHUB_RECOVERY_INVALID');
      await revoke(credential);
      await unlink(path).catch(error => { if (error.code !== 'ENOENT') throw error; });
    } catch (error) {
      if (error.code === 'ENOENT') return;
      report(pendingCode);
      throw failure(pendingCode);
    } finally { retiring.delete(path); }
  }

  async function recover() {
    for (const name of await readdir(state)) {
      if (!/^[\da-f-]{36}\.lease(?:\.tmp)?$/.test(name)) continue;
      const path = join(state, name);
      if (leased.has(path.replace(/\.tmp$/, ''))) continue;
      if (name.endsWith('.tmp')) {
        // A crash before rename can still leave a complete recoverable token.
        // Partial records were never delivered. Keep them out of lease scans.
        let record;
        try { record = JSON.parse(await readFile(path, 'utf8')); }
        catch (error) {
          if (error instanceof SyntaxError) {
            await unlink(path);
            report('NATIVE_GITHUB_ISSUANCE_UNCERTAIN');
            continue;
          }
          if (error.code === 'ENOENT') continue;
          throw error;
        }
        await retire(path, record).catch(() => {});
      } else await retire(path).catch(() => {});
    }
  }

  const server = createServer({ allowHalfOpen: true }, socket => {
    socket.on('error', () => socket.destroy());
    if (clients.size >= 32) {
      socket.end(JSON.stringify({ code: 'NATIVE_GITHUB_BUSY' }) + '\n');
      return;
    }
    sockets.add(socket);
    const task = handle(socket).finally(() => {
      sockets.delete(socket);
      clients.delete(task);
    });
    clients.add(task);
  });

  async function handle(socket) {
    const path = join(state, randomUUID() + '.lease');
    let credential;
    let expiry;
    let ended = false;
    let denial;
    socket.on('end', () => { ended = true; });
    try {
      socket.setEncoding('utf8');
      const request = await readMessage(socket);
      if (!identities.includes(request?.identity)) throw failure('NATIVE_GITHUB_IDENTITY_REQUIRED');
      const entry = config[request.identity];
      if (typeof request.repository !== 'string' || !repositoryPattern.test(request.repository)
          || !entry.repositories.some(repo => repo.toLowerCase() === request.repository.toLowerCase()))
        throw failure('NATIVE_GITHUB_REPOSITORY_DENIED');
      if (ended || socket.destroyed) return;
      leased.add(path);
      await issueCredential({ ...request, entry, retain: async value => {
        credential = { token: value.token, expiresAt: value.expiresAt };
        if (!tokenPattern.test(credential.token)) throw failure('NATIVE_GITHUB_ISSUANCE_FAILED');
        const file = await open(path + '.tmp', 'wx', 0o600);
        try {
          await file.writeFile(JSON.stringify(credential));
          await file.sync();
        } finally { await file.close(); }
        await rename(path + '.tmp', path);
        const dir = await open(state, 'r');
        try { await dir.sync(); } finally { await dir.close(); }
      } });
      if (ended || socket.destroyed) return;
      if (credential.expiresAt <= Date.now() + 5000) throw failure('NATIVE_GITHUB_ISSUANCE_FAILED');
      await new Promise(resolve => {
        socket.once('end', resolve);
        socket.once('close', resolve);
        expiry = setTimeout(resolve, credential.expiresAt - Date.now());
        sendMessage(socket, credential);
      });
    } catch (error) {
      denial = /^NATIVE_GITHUB_[A-Z_]+$/.test(error.code ?? '') ? error.code :
        ['DEVELOPER_GITHUB_PERMISSIONS_UNVERIFIED', 'DEVELOPER_GITHUB_REPOSITORY_UNVERIFIED'].includes(error.code)
          ? error.code.replace('DEVELOPER_', 'NATIVE_') : 'NATIVE_GITHUB_ISSUANCE_FAILED';
    } finally {
      clearTimeout(expiry);
      let code;
      if (credential) {
        try {
          await retire(path, credential);
          await unlink(path + '.tmp').catch(error => { if (error.code !== 'ENOENT') throw error; });
        } catch { code = pendingCode; }
      }
      leased.delete(path);
      if (!socket.destroyed) socket.end(JSON.stringify(denial || code ? { code: denial ?? code } : { retired: true }) + '\n');
    }
  }

  return { server, recover, clients, stop({ drain = false } = {}) {
    server.close();
    if (!drain) for (const socket of sockets) socket.destroy();
  } };
}

async function main() {
  const state = process.env.STATE_DIRECTORY;
  const recoveryOnly = process.argv[2] === '--recover-only';
  const configPath = process.argv[2];
  if (process.getuid() !== 0 || !state || !recoveryOnly && (process.env.LISTEN_PID !== String(process.pid)
      || process.env.LISTEN_FDS !== '1' || !configPath)) throw failure('NATIVE_GITHUB_CONFIGURATION_INVALID');
  const info = await lstat(state);
  if (!info.isDirectory() || info.uid !== 0 || (info.mode & 0o777) !== 0o700)
    throw failure('NATIVE_GITHUB_CONFIGURATION_INVALID');
  // Recover before reading new identity configuration. A broken or removed
  // configuration must not prevent retirement of earlier credentials.
  const config = {};
  const broker = await createBroker({ state, config });
  await broker.recover();
  if (recoveryOnly) {
    if ((await readdir(state)).some(name => /^[\da-f-]{36}\.lease(?:\.tmp)?$/.test(name)))
      throw failure(pendingCode);
    return;
  }
  const timer = setInterval(() => broker.recover().catch(() => process.stderr.write(pendingCode + '\n')), 60_000);
  timer.unref();
  try { Object.assign(config, await loadConfiguration(configPath)); }
  catch { throw failure('NATIVE_GITHUB_CONFIGURATION_INVALID'); }
  broker.server.listen({ fd: 3 });
  for (const signal of ['SIGINT', 'SIGTERM']) {
    process.once(signal, () => {
      clearInterval(timer);
      broker.stop({ drain: true });
      // Maintenance closes admission to new connections and lets existing
      // commands finish. Protected records survive a failed/uncertain stop.
    });
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href)
  main().catch(error => {
    process.stderr.write((['NATIVE_GITHUB_CONFIGURATION_INVALID', pendingCode].includes(error.code)
      ? error.code : 'NATIVE_GITHUB_BROKER_UNAVAILABLE') + '\n');
    process.exitCode = 1;
  });
