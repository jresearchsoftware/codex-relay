import { execFileSync, spawn } from 'node:child_process';
import assert from 'node:assert/strict';
import { once } from 'node:events';
import { access, copyFile, mkdir, mkdtemp, readdir, readFile, rm, stat, writeFile } from 'node:fs/promises';
import { createConnection } from 'node:net';
import { tmpdir } from 'node:os';
import { join, relative, resolve } from 'node:path';
import test from 'node:test';
import { pathToFileURL } from 'node:url';
import { createBroker, reviewerPermissions } from '../../deploy/native-github/broker.mjs';
import { readMessage, sendMessage } from '../../deploy/native-github/protocol.mjs';
import * as retainedAuth from '../src/github-app-auth.mjs';
import * as infrastructureAuth from '../../deploy/native-github/github-app-auth.mjs';
const { repositoryCredential } = infrastructureAuth;

const repository = 'example-org/test-repo';
const other = 'example-org/other-repo';
const config = { writer: { repositories: [repository] }, reviewer: { repositories: [repository, other] } };
const credential = identity => ({ token: 'fixture-' + identity, expiresAt: Date.now() + 60_000 });

async function fixture(t, options = {}) {
  const root = await mkdtemp(join(tmpdir(), 'relay-native-'));
  const absoluteSocket = join(root, 'a.sock');
  const relativeSocket = relative(process.cwd(), absoluteSocket);
  // Use the shorter spelling so a fixture inside a deep checkout stays
  // inside the Linux Unix-socket address limit.
  const socketPath = Buffer.byteLength(relativeSocket) < Buffer.byteLength(absoluteSocket)
    ? relativeSocket : absoluteSocket;
  const state = join(root, 'state');
  await mkdir(state, { mode: 0o700 });
  const { factory = createBroker, ...overrides } = options;
  const broker = await factory({ state, config, report: () => {},
    issueCredential: async ({ identity, retain }) => retain(credential(identity)),
    revoke: async () => {}, ...overrides });
  t.after(async () => {
    broker.stop();
    await Promise.all(broker.clients);
    await rm(root, { force: true, recursive: true });
  });
  broker.server.listen(socketPath);
  await once(broker.server, 'listening');
  return { ...broker, root: state, socketPath };
}

test('installed broker closure runs both identities without Controller executable files', async t => {
  assert.deepEqual(Object.keys(retainedAuth), Object.keys(infrastructureAuth));
  for (const name of Object.keys(infrastructureAuth)) assert.equal(retainedAuth[name], infrastructureAuth[name]);
  const root = await mkdtemp(join(tmpdir(), 'relay-native-closure-'));
  t.after(() => rm(root, { force: true, recursive: true }));
  const files = JSON.parse(execFileSync('python3', ['-c',
    'import sys,json;sys.path.insert(0,"deploy");from native_github_lifecycle import FILES;print(json.dumps(FILES))'],
  { encoding: 'utf8' }));
  for (const file of files) {
    const target = join(root, file);
    await mkdir(join(target, '..'), { recursive: true });
    await copyFile(file, target);
  }
  await assert.rejects(access(join(root, 'controller')), { code: 'ENOENT' });
  const isolated = await import(pathToFileURL(join(root, 'deploy/native-github/broker.mjs')));
  const revoked = [];
  const { socketPath } = await fixture(t, { factory: isolated.createBroker,
    revoke: async value => revoked.push(value.token) });
  for (const identity of ['writer', 'reviewer']) {
    const { socket, receipt } = request(socketPath, identity, repository);
    assert.equal((await receipt).token, 'fixture-' + identity);
    assert.deepEqual(await finish(socket), { retired: true });
  }
  const denied = request(socketPath, 'writer', other);
  assert.deepEqual(await denied.receipt, { code: 'NATIVE_GITHUB_REPOSITORY_DENIED' });
  denied.socket.destroy();
  assert.deepEqual(revoked, ['fixture-writer', 'fixture-reviewer']);
});

function request(socketPath, identity, repository) {
  const socket = createConnection({ path: socketPath, allowHalfOpen: true });
  socket.setEncoding('utf8');
  const receipt = readMessage(socket);
  sendMessage(socket, { identity, repository });
  return { socket, receipt };
}

async function finish(socket) {
  const result = readMessage(socket);
  socket.end();
  const response = await result;
  socket.destroy();
  return response;
}

test('one caller selects either App and concurrent per-repository commands retire separately', async t => {
  const revoked = [];
  const { root, socketPath } = await fixture(t, { revoke: async value => revoked.push(value.token) });
  const a = request(socketPath, 'writer', repository);
  const b = request(socketPath, 'reviewer', other);
  assert.deepEqual((await Promise.all([a.receipt, b.receipt])).map(r => r.token),
    ['fixture-writer', 'fixture-reviewer']);
  for (const file of (await readdir(root)).filter(file => file.endsWith('.lease'))) {
    assert.equal((await stat(join(root, file))).mode & 0o777, 0o600);
  }
  assert.deepEqual(await finish(a.socket), { retired: true });
  assert.deepEqual(revoked, ['fixture-writer']);
  assert.deepEqual(await finish(b.socket), { retired: true });
  assert.deepEqual(revoked, ['fixture-writer', 'fixture-reviewer']);
  assert.deepEqual(await readdir(root), []);
});

test('missing or unknown App and repositories outside its allowlist never reach issuance', async t => {
  const { socketPath } = await fixture(t, { issueCredential: async () => assert.fail('unexpected issuance') });
  for (const [identity, repo, code] of [
    [undefined, repository, 'NATIVE_GITHUB_IDENTITY_REQUIRED'],
    ['owner', repository, 'NATIVE_GITHUB_IDENTITY_REQUIRED'],
    ['writer', other, 'NATIVE_GITHUB_REPOSITORY_DENIED'],
    ['reviewer', 'abc/..', 'NATIVE_GITHUB_REPOSITORY_DENIED']
  ]) {
    const { socket, receipt } = request(socketPath, identity, repo);
    assert.deepEqual(await receipt, { code });
    socket.destroy();
  }
});

test('a half-closed incomplete request releases the broker without waiting for the frame timeout', async t => {
  const { clients, socketPath } = await fixture(t, { issueCredential: async () => assert.fail('unexpected issuance') });
  const socket = createConnection({ path: socketPath, allowHalfOpen: true });
  t.after(() => socket.destroy());
  socket.setEncoding('utf8');
  const ended = once(socket, 'end', { signal: AbortSignal.timeout(2000) });
  const reply = readMessage(socket);
  socket.end('{"identity":');
  const [, response] = await Promise.all([ended, reply]);
  assert.deepEqual(response, { code: 'NATIVE_GITHUB_DISCONNECTED' });
  await Promise.all(clients);
  assert.equal(clients.size, 0);
});

test('disconnect during issuance revokes the received credential and does not deliver it', async t => {
  let complete;
  let entered;
  const issuing = new Promise(resolve => { entered = resolve; });
  const revoked = [];
  const { clients, root, socketPath } = await fixture(t, {
    issueCredential: async ({ retain }) => {
      await new Promise(resolve => { complete = resolve; entered(); });
      await retain(credential('writer'));
    },
    revoke: async value => revoked.push(value.token)
  });
  const { socket, receipt } = request(socketPath, 'writer', repository);
  const rejected = assert.rejects(receipt, /DISCONNECTED/);
  await issuing;
  socket.destroy();
  await rejected;
  complete();
  await Promise.all(clients);
  assert.deepEqual(revoked, ['fixture-writer']);
  assert.deepEqual(await readdir(root), []);
});

test('failed revocation leaves a private record for restart recovery', async t => {
  const { root, socketPath } = await fixture(t, { revoke: async () => { throw new Error('offline'); } });
  const { socket, receipt } = request(socketPath, 'reviewer', repository);
  await receipt;
  assert.deepEqual(await finish(socket), { code: 'NATIVE_GITHUB_REVOCATION_PENDING' });
  const path = join(root, (await readdir(root)).find(file => file.endsWith('.lease')));
  assert.equal(JSON.parse(await readFile(path, 'utf8')).token, 'fixture-reviewer');
  const revoked = [];
  const restarted = await createBroker({ state: root, config, report: () => {}, revoke: async value => revoked.push(value.token) });
  await restarted.recover();
  assert.deepEqual(revoked, ['fixture-reviewer']);
  assert.deepEqual(await readdir(root), []);
});

test('maintenance drains an existing credentialed command before broker exit', async t => {
  const { root, socketPath, stop, clients } = await fixture(t);
  const { socket, receipt } = request(socketPath, 'writer', repository);
  await receipt;
  stop({ drain: true });
  assert.equal(socket.destroyed, false);
  assert.equal((await readdir(root)).length, 1);
  assert.deepEqual(await finish(socket), { retired: true });
  await Promise.all(clients);
  assert.deepEqual(await readdir(root), []);
});

test('named client refuses a socket environment override before connecting', async () => {
  const child = spawn(process.execPath, ['deploy/native-github/client.mjs', '--broker-socket', '/missing/selected.sock',
    '--client-state', '/missing/state', 'writer', repository, 'git', 'version'], {
    env: { ...process.env, RELAY_NATIVE_GITHUB_SOCKET: '/different/instance.sock' }
  });
  let stderr = '';
  child.stderr.on('data', data => { stderr += data; });
  assert.deepEqual(await once(child, 'close'), [1, null]);
  assert.equal(stderr, 'NATIVE_GITHUB_SOCKET_OVERRIDE_CONFLICT\n');
});

test('protected issuer selects the explicit installation and narrowed Reviewer permission set', async () => {
  const issued = credential('reviewer');
  const events = [];
  const result = await repositoryCredential(repository, reviewerPermissions, {
    installationId: '3001', jwt: async () => 'fixture-jwt',
    retain: async value => events.push(['retain', value.token]),
    request: async (path, request) => {
      events.push([path, request.body]);
      if (request.method === 'POST') return {
        token: issued.token, expires_at: new Date(issued.expiresAt).toISOString(), permissions: reviewerPermissions
      };
      return { total_count: 1, repositories: [{ full_name: repository }] };
    }
  });
  assert.deepEqual(result, issued);
  assert.deepEqual(events, [
    ['/app/installations/3001/access_tokens', { repositories: ['test-repo'], permissions: reviewerPermissions }],
    ['retain', issued.token], ['/installation/repositories?per_page=2', undefined]
  ]);
});

test('near-expiry credentials fail closed and the next command issues a new credential', async t => {
  let count = 0;
  const revoked = [];
  const { socketPath } = await fixture(t, {
    issueCredential: async ({ retain }) => {
      const issued = credential('reviewer-' + ++count);
      if (count === 1) issued.expiresAt = Date.now() + 1000;
      await retain(issued);
    },
    revoke: async value => revoked.push(value.token)
  });
  const a = request(socketPath, 'reviewer', repository);
  assert.deepEqual(await a.receipt, { code: 'NATIVE_GITHUB_ISSUANCE_FAILED' });
  a.socket.destroy();
  const b = request(socketPath, 'reviewer', repository);
  assert.equal((await b.receipt).token, 'fixture-reviewer-2');
  await finish(b.socket);
  assert.deepEqual(revoked, ['fixture-reviewer-1', 'fixture-reviewer-2']);
});

test('real command wrapper preserves child status and confirms credential retirement', async t => {
  const revoked = [];
  const { socketPath } = await fixture(t, { revoke: async value => revoked.push(value.token) });
  const child = spawn(process.execPath, ['deploy/native-github/client.mjs', 'writer', repository, 'git', 'version'], {
    env: { ...process.env, RELAY_NATIVE_GITHUB_SOCKET: socketPath }
  });
  let stdout = '';
  let stderr = '';
  child.stdout.on('data', data => { stdout += data; });
  child.stderr.on('data', data => { stderr += data; });
  assert.equal(await new Promise(resolve => child.on('close', resolve)), 0, stderr);
  assert.match(stdout, /^git version /);
  assert.deepEqual(revoked, ['fixture-writer']);
  assert.doesNotMatch(stdout + stderr, /fixture-writer/);
});

test('real Git command does not inherit HTTP tracing', async t => {
  const { socketPath } = await fixture(t);
  const child = spawn(process.execPath, [
    'deploy/native-github/client.mjs', 'writer', repository,
    'git', 'ls-remote', 'https://127.0.0.1:1/unreachable'
  ], {
    env: { ...process.env, NO_PROXY: '127.0.0.1', GIT_CURL_VERBOSE: '1',
      GIT_TRACE_CURL: '1', RELAY_NATIVE_GITHUB_SOCKET: socketPath }
  });
  let stderr = '';
  child.stderr.on('data', data => { stderr += data; });
  assert.deepEqual(await once(child, 'close'), [128, null]);
  assert.match(stderr, /^fatal: unable to access/m);
  assert.doesNotMatch(stderr, /== Info:|http\.c:/);
});

test('cancelling an active Git command retires its credential', async t => {
  const revoked = [];
  const { root, socketPath } = await fixture(t, { revoke: async value => revoked.push(value.token) });
  // The client isolates Git configuration, including safe.directory.
  const checkout = join(root, '..', 'checkout');
  execFileSync('/usr/bin/git', ['init', '--quiet', checkout]);
  const child = spawn(process.execPath, [resolve('deploy/native-github/client.mjs'), 'writer', repository, 'git', 'cat-file', '--batch'], {
    cwd: checkout,
    env: { ...process.env, RELAY_NATIVE_GITHUB_SOCKET: relative(checkout, resolve(socketPath)) }
  });
  t.after(() => child.kill('SIGTERM'));
  const closed = once(child, 'close');
  const ready = once(child.stdout, 'data', { signal: AbortSignal.timeout(10_000) });
  child.stdin.write('missing-native-test-object\n');
  const [output] = await ready;
  assert.match(output.toString(), /missing-native-test-object missing/);
  child.kill('SIGTERM');
  assert.deepEqual(await closed, [1, null]);
  assert.deepEqual(revoked, ['fixture-writer']);
  assert.deepEqual(await readdir(root), []);
});

test('incomplete crash record was never delivered and is removed during recovery', async t => {
  const { root, recover } = await fixture(t);
  await writeFile(join(root, '9b7a7121-29d5-4faf-ad42-f25cf126090a.lease.tmp'), '{"token":', { mode: 0o600 });
  await recover();
  assert.deepEqual(await readdir(root), []);
});
