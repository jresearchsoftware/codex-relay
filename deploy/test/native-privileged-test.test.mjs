import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { createHash } from 'node:crypto';
import { chmod, mkdtemp, rm } from 'node:fs/promises';
import { createServer } from 'node:http';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';

const cli = fileURLToPath(new URL('../../scripts/native-privileged-test.mjs', import.meta.url));
const threadId = '01a21300-1234-7000-8000-123456789abc';
const otherId = '01a21300-1234-7000-8000-123456789abd';
const windowsTurn = '01a21300-1234-7000-8000-123456789ac1';
const full = { sandbox: { type: 'dangerFullAccess' }, approvalPolicy: 'never' };
const workspace = { sandbox: { type: 'workspaceWrite' }, approvalPolicy: 'on-request' };
const page = (data = []) => ({ data, nextCursor: null });

function serveRpc(server, handler) {
  server.on('upgrade', (request, socket) => {
    const accept = createHash('sha1')
      .update(request.headers['sec-websocket-key'] + '258EAFA5-E914-47DA-95CA-C5AB0DC85B11').digest('base64');
    socket.write('HTTP/1.1 101 Switching Protocols\r\nConnection: Upgrade\r\nUpgrade: websocket\r\n' +
      `Sec-WebSocket-Accept: ${accept}\r\n\r\n`);
    let buffer = Buffer.alloc(0);
    socket.on('error', () => socket.destroy());
    socket.on('end', () => socket.destroy());
    socket.on('data', chunk => {
      buffer = Buffer.concat([buffer, chunk]);
      while (buffer.length >= 6) {
        const length = buffer[1] & 0x7f;
        const extended = length === 126;
        const offset = extended ? 4 : 2;
        const size = extended ? buffer.readUInt16BE(2) : length;
        if (buffer.length < offset + 4 + size) return;
        const mask = buffer.subarray(offset, offset + 4);
        const body = buffer.subarray(offset + 4, offset + 4 + size).map((byte, index) => byte ^ mask[index % 4]);
        buffer = buffer.subarray(offset + 4 + size);
        const rpc = JSON.parse(body);
        if (!Object.hasOwn(rpc, 'id')) continue;
        const response = handler(rpc);
        if (response === null) {
          socket.destroy();
          return;
        }
        const payload = Buffer.from(JSON.stringify({ id: rpc.id, ...response }));
        const header = Buffer.alloc(4);
        header[0] = 0x81;
        header[1] = 126;
        header.writeUInt16BE(payload.length, 2);
        // RFC 6455 uses the shortest possible encoding.
        const frameHeader = payload.length < 126 ? Buffer.from([0x81, payload.length]) : header;
        socket.write(Buffer.concat([frameHeader, payload]));
      }
    });
  });
}

async function fixture(t) {
  const temp = await mkdtemp(join(tmpdir(), 'relay-native-prepare-'));
  t.after(() => rm(temp, { recursive: true, force: true }));
  // Deliberately absent, non-Git paths: Git/worktree validation belongs to the
  // execution workflow, while the helper binds native workspace observations.
  const projectRoot = join(temp, 'project');
  const worktree = join(temp, 'worktree');
  const socketDir = await mkdtemp('/tmp/relay-native-rpc-');
  t.after(() => rm(socketDir, { recursive: true, force: true }));
  const socketPath = join(socketDir, 'app.sock');
  const codexHome = join(temp, 'codex-home');
  const request = {
    action: 'prepare', route: 'native', target: 'privileged-test', ownerAuthorized: true,
    threadId, socketPath, codexHome, projectRoot, projectId: null, worktree, environmentId: 'local'
  };
  const state = { policy: workspace };
  const calls = [];
  let reads = 0;
  const thread = (overrides = {}) => ({
    id: threadId, projectId: null, cwd: worktree,
    environments: [{ environmentId: 'local', cwd: worktree }],
    status: { type: 'idle', activeFlags: [] }, ...state.thread,
    ...(state.applied ? state.afterUpdateThread : {}), ...overrides
  });
  const server = createServer();
  serveRpc(server, rpc => {
    calls.push([rpc.method, rpc.params]);
    const { method, params } = rpc;
    switch (method) {
      case 'initialize': return { result: { platformOs: state.platformOs ?? 'linux', codexHome } };
      case 'thread/read':
        reads++;
        return { result: { thread: thread(reads > 1 ? state.beforeWriteThread : {}) } };
      case 'thread/resume':
        assert.deepEqual(params, { threadId, excludeTurns: true });
        return { result: { thread: thread(state.resumeThread),
          ...(state.missingPolicy ? {} : state.policy) } };
      case 'thread/queue/list':
        assert.deepEqual(params, { threadId, limit: 1 });
        return { result: Object.hasOwn(state, 'queueResponse') ? state.queueResponse :
          state.pending || state.applied && state.pendingAfterUpdate ? page([{ id: 'queued-input' }]) : page() };
      case 'thread/settings/update':
        assert.deepEqual(params, { threadId, permissions: ':danger-full-access', approvalPolicy: 'never' });
        if (state.refusal) return { error: { code: state.refusal, message: 'private server detail' } };
        state.applied = true;
        if (!state.ineffective) state.policy = full;
        return state.lostAck ? null : { result: {} };
      default:
        assert.fail(`preparation must not read history, children or execute work: ${method}`);
    }
  });
  await new Promise(resolve => server.listen(socketPath, resolve));
  t.after(() => new Promise(resolve => server.close(resolve)));
  await chmod(socketPath, 0o600);
  async function run(override = {}) {
    reads = 0;
    const process = spawn(globalThis.process.execPath, [cli], { stdio: ['pipe', 'pipe', 'pipe'] });
    process.stdin.end(JSON.stringify({ ...request, ...override }));
    let stdout = '';
    let stderr = '';
    process.stdout.on('data', data => { stdout += data; });
    process.stderr.on('data', data => { stderr += data; });
    const code = await new Promise(resolve => process.on('close', resolve));
    return { code, value: stdout && JSON.parse(stdout), stderr };
  }
  return { run, calls, state, request,
    updates: () => calls.filter(([method]) => method === 'thread/settings/update').length };
}

test('Native preparation selects only the bound thread and reads effective policy without executing work', async t => {
  const f = await fixture(t);
  const result = await f.run();
  assert.equal(result.code, 0, result.stderr);
  assert.deepEqual(result.value, { threadId, approvalPolicy: 'never', sandbox: 'dangerFullAccess',
    status: 'thread-policy-verified', updated: true });
  const before = f.calls.length;
  const again = await f.run();
  assert.equal(again.code, 0, again.stderr);
  assert.equal(again.value.updated, false);
  assert.equal(f.updates(), 1);
  assert.equal(f.calls.slice(before).filter(([method]) => method === 'thread/resume').length, 1);
});

test('Preparation does not depend on Task prose, role, parent, turn ancestry or child readiness and composition', async t => {
  const f = await fixture(t);
  for (const metadata of [
    { parentThreadId: null, agentRole: null },
    { parentThreadId: otherId, agentRole: 'developer', rootTurnId: windowsTurn },
    { parentThreadId: otherId, agentRole: 'coordinator', rootTurnId: otherId },
    { parentThreadId: otherId, agentRole: 'custom-role', rootTurnId: undefined }
  ]) {
    f.state.thread = metadata;
    f.state.policy = workspace;
    const result = await f.run({ task: 'Not a canonical Task URL', input: 'Unprescribed work description',
      turnId: undefined, developerThreadId: undefined, developerWork: undefined });
    assert.equal(result.code, 0, result.stderr);
    assert.equal(result.value.updated, true);
  }
  assert.equal(f.updates(), 4);
  assert.ok(f.calls.every(([method]) =>
    ['initialize', 'thread/read', 'thread/resume', 'thread/queue/list', 'thread/settings/update'].includes(method)));
});

test('Standard, Controller, missing owner authority and retired actions never connect', async t => {
  const f = await fixture(t);
  for (const override of [{ target: 'standard' }, { route: 'controller' }, { ownerAuthorized: false }]) {
    const result = await f.run(override);
    assert.equal(result.code, 1);
    assert.match(result.stderr, /Explicit owner authorization/);
  }
  for (const action of ['check-coordinator', 'verify-developer']) {
    const result = await f.run({ action });
    assert.equal(result.code, 1);
    assert.match(result.stderr, /Unknown Native Privileged TEST action/);
  }
  assert.deepEqual(f.calls, []);
});

test('Malformed technical target bindings never connect', async t => {
  const f = await fixture(t);
  for (const override of [{ threadId: 'not-an-id' }, { socketPath: 'relative.sock' },
    { worktree: f.request.projectRoot }, { environmentId: '' }, { projectId: undefined }]) {
    const result = await f.run(override);
    assert.equal(result.code, 1);
  }
  assert.deepEqual(f.calls, []);
});

test('Wrong server, project, thread or workspace cannot select settings', async t => {
  const f = await fixture(t);
  for (const override of [{ codexHome: '/unexpected-home' }, { threadId: otherId },
    { projectId: otherId }, { environmentId: 'other' }, { worktree: '/different-workspace' }]) {
    const result = await f.run(override);
    assert.equal(result.code, 1);
    assert.match(result.stderr, /configured Codex home|Thread, project or workspace mismatch/);
  }
  assert.equal(f.updates(), 0);
});

test('An unexpected platform, cwd or ambiguous native environment is rejected', async t => {
  const f = await fixture(t);
  f.state.platformOs = 'windows';
  assert.match((await f.run()).stderr, /APP_SERVER_PLATFORM_UNSUPPORTED/);
  f.state.platformOs = 'linux';
  for (const thread of [{ cwd: '/other-project' }, { environments: [] },
    { environments: [{ environmentId: 'local', cwd: f.request.worktree },
      { environmentId: 'other', cwd: f.request.worktree }] }]) {
    f.state.thread = thread;
    const result = await f.run();
    assert.equal(result.code, 1);
    assert.match(result.stderr, /Thread, project or workspace mismatch/);
  }
  assert.equal(f.updates(), 0);
});

test('Unloaded, active and approval/input-waiting threads are not rejoined or changed', async t => {
  const f = await fixture(t);
  for (const status of [{ type: 'notLoaded' }, { type: 'active', activeFlags: [] },
    { type: 'idle', activeFlags: ['waitingOnApproval'] }, { type: 'idle', activeFlags: ['waitingOnUserInput'] }]) {
    f.state.thread = { status };
    const result = await f.run();
    assert.equal(result.code, 1);
    assert.match(result.stderr, /not loaded and idle/);
  }
  assert.equal(f.updates(), 0);
  assert.ok(f.calls.every(([method]) => ['initialize', 'thread/read'].includes(method)));
});

test('Pending input and unavailable queue readback prevent settings selection', async t => {
  const f = await fixture(t);
  for (const queueResponse of [page([{ id: 'queued' }]), { data: [], nextCursor: 'more' },
    { data: { length: 0 }, nextCursor: null }, {}]) {
    for (const policy of [workspace, full]) {
      f.state.policy = policy;
      f.state.queueResponse = queueResponse;
      const result = await f.run();
      assert.equal(result.code, 1);
      assert.match(result.stderr, /Pending thread input or unavailable queue readback/);
    }
  }
  assert.equal(f.updates(), 0);
});

test('Policy readback remains bound to the intended idle thread before and after a settings write', async t => {
  const f = await fixture(t);
  f.state.resumeThread = { id: otherId };
  assert.match((await f.run()).stderr, /Thread, project or workspace mismatch/);
  delete f.state.resumeThread;
  f.state.beforeWriteThread = { status: { type: 'active', activeFlags: [] } };
  assert.match((await f.run()).stderr, /not loaded and idle/);
  assert.equal(f.updates(), 0);
  delete f.state.beforeWriteThread;
  f.state.afterUpdateThread = { projectId: otherId };
  const result = await f.run();
  assert.equal(result.code, 1);
  assert.match(result.stderr, /readback failed after settings selection.*Thread, project or workspace mismatch/);
  assert.equal(f.updates(), 1);
});

test('Work arriving during selection prevents a successful preparation receipt', async t => {
  for (const state of [{ afterUpdateThread: { status: { type: 'active', activeFlags: [] } } },
    { pendingAfterUpdate: true }]) {
    const f = await fixture(t);
    Object.assign(f.state, state);
    const result = await f.run();
    assert.equal(result.code, 1);
    assert.equal(result.value, '');
    assert.match(result.stderr, /readback failed after settings selection/);
    assert.equal(f.updates(), 1);
  }
});

test('Unavailable policy, denied updates and ineffective selection fail without a false receipt', async t => {
  const f = await fixture(t);
  f.state.missingPolicy = true;
  assert.match((await f.run()).stderr, /policy readback is unavailable/);
  assert.equal(f.updates(), 0);
  delete f.state.missingPolicy;
  for (const refusal of [-32600, -32601]) {
    f.state.refusal = refusal;
    const result = await f.run();
    assert.equal(result.code, 1);
    assert.match(result.stderr, new RegExp(`refused thread/settings/update.*${refusal}`));
    assert.doesNotMatch(result.stderr, /private server detail/);
  }
  delete f.state.refusal;
  f.state.ineffective = true;
  const result = await f.run();
  assert.equal(result.code, 1);
  assert.match(result.stderr, /readback failed.*did not read back/);
});

test('Full Access with the wrong approval policy still requires effective never selection', async t => {
  const f = await fixture(t);
  f.state.policy = { ...full, approvalPolicy: 'on-request' };
  const result = await f.run();
  assert.equal(result.code, 0, result.stderr);
  assert.equal(result.value.updated, true);
  assert.equal(f.updates(), 1);
});

test('A lost update acknowledgement is reconciled on the same thread without another mutation', async t => {
  const f = await fixture(t);
  f.state.lostAck = true;
  const uncertain = await f.run();
  assert.equal(uncertain.code, 1);
  assert.match(uncertain.stderr, /uncertain delivery.*original thread/);
  const recovered = await f.run();
  assert.equal(recovered.code, 0, recovered.stderr);
  assert.equal(recovered.value.updated, false);
  assert.equal(f.updates(), 1);
});
