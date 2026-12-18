import assert from 'node:assert/strict';
import { execFile, spawn } from 'node:child_process';
import { copyFile, mkdtemp, mkdir, readFile, rm, writeFile } from 'node:fs/promises';
import { once } from 'node:events';
import { createServer } from 'node:http';
import { createServer as createTlsServer } from 'node:https';
import { createConnection } from 'node:net';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import test from 'node:test';
import { promisify } from 'node:util';
import { bindDeveloperCredential, developerCredentialEnvironment } from '../src/developer-credential-binding.mjs';

const REPO = 'example-org/example';
const OTHER = 'example-org/another';

function gitFill(cwd, env, repository, extra = '') {
  return new Promise((resolve, reject) => {
    const child = execFile('git', ['credential', 'fill'], { cwd, env }, (error, stdout, stderr) => {
      if (error) reject(Object.assign(new Error('credential fill failed'), { stderr }));
      else resolve(stdout);
    });
    child.stdin.end(`protocol=https\nhost=github.com\npath=${repository}.git\n${extra}\n`);
  });
}

test('ordinary Git observes a fresh restricted lease after expiry and loses it after close', async t => {
  const cwd = await mkdtemp(join(tmpdir(), 'relay-developer-binding-'));
  t.after(() => rm(cwd, { force: true, recursive: true }));
  const scratch = join(cwd, '.git', 'relay-runtime');
  await mkdir(scratch, { recursive: true });
  const clientRoot = join(cwd, 'client');
  await mkdir(clientRoot);
  await copyFile(new URL('../src/developer-credential-client.mjs', import.meta.url), join(clientRoot, 'credential.mjs'));
  const env = developerCredentialEnvironment(scratch, REPO, {
    PATH: process.env.PATH, HOME: scratch, GIT_TERMINAL_PROMPT: '0',
    GIT_CONFIG_NOSYSTEM: '1', GIT_CONFIG_GLOBAL: '/dev/null',
    GIT_CONFIG_KEY_0: 'safe.directory', GIT_CONFIG_VALUE_0: cwd
  }, clientRoot);
  // CI selects Node through setup-node. The managed /usr/bin/node is an
  // installation prerequisite and is exercised by the installed-service probe.
  env.GIT_CONFIG_VALUE_2 = env.GIT_CONFIG_VALUE_2.replace('/usr/bin/node', '"$RELAY_TEST_NODE"');
  env.RELAY_TEST_NODE = process.execPath;
  let time = Date.now();
  const calls = [];
  let mints = 0;
  const invoke = async (operation, { leaseId }) => {
    calls.push({ operation, leaseId });
    if (operation === 'developer-credential-renew')
      return { token: `synthetic_${leaseId.replaceAll('-', '')}_${++mints}.${'a'.repeat(540)}`,
        expiresAt: time + 3_600_000 };
  };
  const first = await bindDeveloperCredential({ scratch, invoke, now: () => time });
  try {
    assert.equal(mints, 0);
    const initial = await gitFill(cwd, env, REPO);
    assert.match(initial, /username=x-access-token/);
    assert.match(initial, /password=synthetic_[a-f0-9]+_1/);
    await assert.rejects(gitFill(cwd, env, OTHER), /credential fill failed/);
    const challenge = 'capability[]=authtype\ncapability[]=state\nwwwauth[]=Basic realm="fixture"\nwwwauth[]=Bearer\n';
    const invokeHelper = input => new Promise((resolve, reject) => {
      const child = execFile(process.execPath, [env.RELAY_DEVELOPER_GITHUB_HELPER, 'git', 'get'], { env },
        (error, stdout) => error ? reject(new Error('synthetic credential helper failed')) : resolve(stdout));
      child.stdin.end(input + '\n');
    });
    const destination = `protocol=https\nhost=github.com\npath=${REPO}.git\n`;
    assert.match(await invokeHelper(destination + challenge), /username=x-access-token/);
    for (const duplicate of ['host=github.com', 'protocol=https', `path=${OTHER}`])
      assert.equal(await invokeHelper(destination + duplicate + '\n' + challenge), '');
    time += 3_600_001;
    const renewed = await Promise.all([gitFill(cwd, env, REPO), gitFill(cwd, env, REPO)]);
    assert.match(renewed[0], /password=synthetic_[a-f0-9]+_2/);
    assert.equal(renewed[0], renewed[1]);
    assert.equal(mints, 2);
  } finally { await first.close(); }
  await assert.rejects(gitFill(cwd, env, REPO), error => error.stderr.includes('DEVELOPER_GITHUB_BINDING_UNREACHABLE'));
  const restarted = await bindDeveloperCredential({ scratch, invoke, now: () => time });
  try {
    assert.match(await gitFill(cwd, env, REPO), /password=synthetic_[a-f0-9]+_3/);
    assert.notEqual(calls[0].leaseId, calls[4].leaseId);
  } finally { await restarted.close(); }
  assert.deepEqual(calls.map(value => value.operation), [
    'developer-credential-open', 'developer-credential-renew', 'developer-credential-renew', 'developer-credential-release',
    'developer-credential-open', 'developer-credential-renew', 'developer-credential-release'
  ]);
});

test('Git smart HTTPS fetch and non-force push authenticate after a real 401 challenge', async t => {
  const exec = promisify(execFile);
  const root = await mkdtemp(join(tmpdir(), 'relay-git-https-'));
  t.after(() => rm(root, { force: true, recursive: true }));
  const cwd = join(root, 'work');
  const remote = join(root, REPO + '.git');
  const scratch = join(cwd, '.git', 'relay-runtime');
  const clientRoot = join(root, 'client');
  for (const dir of [cwd, clientRoot, join(root, 'example-org')]) await mkdir(dir);
  await copyFile(new URL('../src/developer-credential-client.mjs', import.meta.url), join(clientRoot, 'credential.mjs'));
  const env = developerCredentialEnvironment(scratch, REPO, {
    PATH: process.env.PATH, HOME: root, GIT_TERMINAL_PROMPT: '0',
    GIT_CONFIG_NOSYSTEM: '1', GIT_CONFIG_GLOBAL: '/dev/null',
    GIT_CONFIG_KEY_0: 'safe.directory', GIT_CONFIG_VALUE_0: cwd
  }, clientRoot);
  if (process.env.GIT_EXEC_PATH) env.GIT_EXEC_PATH = process.env.GIT_EXEC_PATH;
  const calls = join(root, 'challenge-fields');
  const observer = join(clientRoot, 'observe.mjs');
  await writeFile(observer, `
    import { appendFileSync } from 'node:fs';
    import { spawnSync } from 'node:child_process';
    let body = '';
    for await (const part of process.stdin) body += part;
    if (process.argv[2] === 'get') {
      const fields = body.split('\\n').filter(row => row.startsWith('capability[]='));
      appendFileSync(process.env.RELAY_TEST_CHALLENGE_FIELDS, JSON.stringify(fields) + '\\n');
    }
    const result = spawnSync(process.execPath, [process.env.RELAY_DEVELOPER_GITHUB_HELPER, 'git', process.argv[2]],
      { input: body, stdio: ['pipe', 'inherit', 'inherit'] });
    process.exitCode = result.status ?? 1;
  `);
  env.RELAY_TEST_NODE = process.execPath;
  env.RELAY_TEST_OBSERVER = observer;
  env.RELAY_TEST_CHALLENGE_FIELDS = calls;
  env.GIT_CONFIG_VALUE_2 = '!"$RELAY_TEST_NODE" "$RELAY_TEST_OBSERVER"';
  const git = (...args) => exec('git', args, { cwd, env, timeout: 15_000 }).catch(error => {
    throw new Error(`Fixture Git ${args[0]} failed with status ${error.code ?? 'unknown'}`);
  });
  await git('init', '-q', '--bare', remote);
  await git('--git-dir=' + remote, 'config', 'http.receivepack', 'true');
  await git('init', '-q');
  await git('-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
    'commit', '-qm', 'Fixture', '--allow-empty');
  await git('push', '-q', remote, 'HEAD:refs/heads/main');
  await mkdir(scratch);

  const cert = join(root, 'cert.pem');
  const key = join(root, 'key.pem');
  await exec('openssl', ['req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '1',
    '-subj', '/CN=github.com', '-addext', 'subjectAltName=DNS:github.com', '-keyout', key, '-out', cert]);
  const token = 'synthetic_https_fixture';
  const authorization = 'Basic ' + Buffer.from('x-access-token:' + token).toString('base64');
  const served = [];
  let challenged = 0, rejectedWithCredential = 0;
  const gitServer = createTlsServer({ cert: await readFile(cert), key: await readFile(key) }, (req, res) => {
    const url = new URL(req.url, 'https://github.com');
    if (!url.pathname.startsWith('/' + REPO + '.git/') || req.headers.authorization !== authorization) {
      challenged++;
      if (req.headers.authorization) rejectedWithCredential++;
      res.writeHead(401, { 'WWW-Authenticate': 'Basic realm="Git fixture"' }).end();
      return;
    }
    const operation = url.searchParams.get('service') ?? url.pathname.split('/').at(-1);
    served.push(operation);
    const backend = spawn('git', ['http-backend'], { env: { ...env, GIT_PROJECT_ROOT: root,
      GIT_HTTP_EXPORT_ALL: '1', REQUEST_METHOD: req.method, PATH_INFO: url.pathname,
      CONTENT_TYPE: req.headers['content-type'] ?? '', QUERY_STRING: url.search.slice(1) },
      stdio: ['pipe', 'pipe', 'ignore'] });
    backend.on('error', () => res.destroy());
    backend.stdin.on('error', () => res.destroy());
    req.pipe(backend.stdin);
    let response = Buffer.alloc(0);
    backend.stdout.on('data', chunk => { response = Buffer.concat([response, chunk]); });
    backend.on('close', status => {
      const separator = response.indexOf('\r\n\r\n');
      if (status !== 0 || separator === -1) return res.writeHead(500).end();
      for (const header of response.subarray(0, separator).toString().split('\r\n')) {
        const colon = header.indexOf(': ');
        if (colon !== -1) res.setHeader(header.slice(0, colon), header.slice(colon + 2));
      }
      res.end(response.subarray(separator + 4));
    });
  });
  gitServer.listen(0, '127.0.0.1');
  await once(gitServer, 'listening');
  t.after(() => gitServer.close());
  const proxy = createServer();
  proxy.on('connect', (req, downstream, initial) => {
    if (req.url !== 'github.com:443') return downstream.destroy();
    const upstream = createConnection(gitServer.address().port, '127.0.0.1');
    upstream.on('error', () => downstream.destroy());
    downstream.on('error', () => upstream.destroy());
    upstream.once('connect', () => {
      downstream.write('HTTP/1.1 200 Connection established\r\n\r\n');
      upstream.write(initial);
      upstream.pipe(downstream).pipe(upstream);
    });
  });
  proxy.listen(0, '127.0.0.1');
  await once(proxy, 'listening');
  t.after(() => proxy.close());
  env.https_proxy = 'http://127.0.0.1:' + proxy.address().port;
  env.GIT_SSL_CAINFO = cert;

  const binding = await bindDeveloperCredential({ scratch, invoke: async operation => {
    if (operation === 'developer-credential-renew') return { token, expiresAt: Date.now() + 3_600_000 };
  } });
  try {
    const fetch = await git('fetch', 'https://github.com/' + REPO + '.git', 'main');
    const push = await git('push', 'https://github.com/' + REPO + '.git', 'HEAD:refs/heads/test-auth');
    assert.ok(![fetch.stdout, fetch.stderr, push.stdout, push.stderr].some(output => output.includes(token)));
    await assert.rejects(git('fetch', 'https://github.com/' + OTHER + '.git', 'main'), /Fixture Git fetch failed/);
    const remoteHead = await git('--git-dir=' + remote, 'rev-parse', 'refs/heads/test-auth');
    assert.equal(remoteHead.stdout, (await git('rev-parse', 'HEAD')).stdout);
    assert.ok(served.includes('git-upload-pack') && served.includes('git-receive-pack'));
    assert.ok(challenged >= 3);
    assert.equal(rejectedWithCredential, 0);
    const version = (await git('--version')).stdout.match(/git version (\d+)\.(\d+)/);
    if (+version[1] > 2 || +version[1] === 2 && +version[2] >= 56) {
      const requests = (await readFile(calls, 'utf8')).trim().split('\n').map(line => JSON.parse(line));
      assert.ok(requests.some(fields => fields.includes('capability[]=authtype') && fields.includes('capability[]=state')));
    }
  } finally { await binding.close(); }
});
