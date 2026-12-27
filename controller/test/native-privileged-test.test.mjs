import assert from 'node:assert/strict';
import { execFileSync, spawn } from 'node:child_process';
import { createHash } from 'node:crypto';
import { chmod, mkdtemp, rm } from 'node:fs/promises';
import { createServer } from 'node:http';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';

const cli = fileURLToPath(new URL('../../scripts/native-privileged-test.mjs', import.meta.url));
const rootId = '01a21300-1234-7000-8000-123456789abc';
const holdingTurn = '01a21300-1234-7000-8000-123456789abd';
const dispatchTurn = '01a21300-1234-7000-8000-123456789abe';
const developerId = '01a21300-1234-7000-8000-123456789abf';
const developerTurn = '01a21300-1234-7000-8000-123456789ac0';
const windowsTurn = '01a21300-1234-7000-8000-123456789ac1';
const task = 'https://github.com/jresearchsoftware/codex-relay/issues/123';
const hold = `Task Coordinator for ${task}, Native Privileged TEST. Verify workspace and wait.`;
const dispatch = `Task Coordinator for ${task}, Native Privileged TEST. Check current capability and delegate.`;
const developerWork = 'Create one local fixture commit in the managed worktree.';
const acknowledgement = `Ready for ${task} — ${developerWork}`;
const page = (data = []) => ({ data, nextCursor: null });
const full = { sandbox: { type: 'dangerFullAccess' }, approvalPolicy: 'never' };
const workspace = { sandbox: { type: 'workspaceWrite' }, approvalPolicy: 'on-request' };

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
  const temp = await mkdtemp(join(tmpdir(), 'relay-native-test-'));
  t.after(() => rm(temp, { recursive: true, force: true }));
  const projectRoot = join(temp, 'project');
  const worktree = join(temp, 'worktree');
  const git = (...args) => execFileSync('git', args, { stdio: 'ignore' });
  git('init', '-q', projectRoot);
  git('-C', projectRoot, 'remote', 'add', 'origin', 'https://github.com/jresearchsoftware/codex-relay.git');
  git('-C', projectRoot, '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
    'commit', '-qm', 'Fixture', '--allow-empty');
  git('-C', projectRoot, 'worktree', 'add', '-q', '--detach', worktree);
  // The socket needs a short Linux sockaddr_un path even when TMPDIR is deep.
  const socketDir = await mkdtemp('/tmp/relay-native-rpc-');
  t.after(() => rm(socketDir, { recursive: true, force: true }));
  const socketPath = join(socketDir, 'app.sock');
  const codexHome = join(temp, 'codex-home');
  const request = {
    action: 'prepare', route: 'native', target: 'privileged-test', ownerAuthorized: true, task,
    coordinatorThreadId: rootId, turnId: holdingTurn, input: hold, socketPath, codexHome,
    projectRoot, projectId: null, worktree, environmentId: 'local'
  };
  const state = { policy: workspace, developerPolicy: full, developerRootTurnId: dispatchTurn };
  const calls = [];
  const server = createServer();
  const thread = (id, child) => ({
    id, parentThreadId: child ? rootId : null, agentRole: child ? 'developer' : null,
    projectId: state.projectId ?? null, cwd: worktree,
    environments: [{ environmentId: state.environmentId ?? 'local', cwd: worktree }],
    status: !child && state.pendingApproval ? { type: 'active', activeFlags: ['waitingOnApproval'] } :
      { type: !child && state.dispatch ? 'active' : 'idle', activeFlags: [] },
    ...(child ? state.developerThread : {})
  });
  const result = ({ method, params }) => {
    const child = params?.threadId === developerId;
    switch (method) {
      case 'initialize': return { platformOs: 'linux', codexHome: state.otherHome ?? codexHome };
      case 'thread/read': return { thread: thread(params.threadId, child) };
      case 'thread/resume': {
        assert.deepEqual(params, { threadId: child ? developerId : rootId, excludeTurns: true });
        return { thread: { ...thread(params.threadId, child), ...(child ? state.developerPolicyThread : {}) },
          ...(child ? state.developerPolicy : state.policy) };
      }
      case 'thread/turns/list':
        return child ? page([{ id: developerTurn, rootTurnId: state.developerRootTurnId,
          status: state.developerTurnStatus ?? 'completed' }]) :
          page([{ id: state.dispatch ? dispatchTurn : holdingTurn, rootTurnId: state.coordinatorRootTurnId,
            status: state.dispatch ? 'inProgress' : 'completed' }]);
      case 'thread/items/list': {
        const input = params.turnId === holdingTurn ? hold : dispatch;
        const item = child ? { type: 'agentMessage', phase: state.acknowledgementPhase ?? null,
          text: state.acknowledgement ?? acknowledgement } :
          { type: 'functionCallOutput', kind: 'delegation', output: input };
        const items = child && state.missingAcknowledgement ? [] : [item];
        if (!child && state.developer && params.turnId === dispatchTurn) {
          const spawnedId = state.spawnedId ?? developerId;
          if (!state.legacySpawnOnly) items.push({ type: 'subAgentActivity', kind: 'started', agentThreadId: spawnedId });
          if (state.legacySpawnOnly || state.legacySpawnAlso) items.push({ type: 'collabAgentToolCall', tool: 'spawnAgent',
            status: 'completed', senderThreadId: rootId, receiverThreadIds: [spawnedId] });
          if (state.extraSpawn) items.push({ type: 'subAgentActivity', kind: 'started', agentThreadId: rootId });
        }
        return page(items.map(item => ({ item, turnId: params.turnId })));
      }
      case 'thread/list': return state.developer || (state.archivedChild && params.archived) ? page([{ id: developerId }]) : page();
      case 'thread/queue/list': return state.pending ? page([{ id: 'existing request' }]) : page();
      case 'thread/settings/update':
        assert.deepEqual(params, { threadId: rootId, permissions: ':danger-full-access', approvalPolicy: 'never' });
        if (!state.ineffective) state.policy = full;
        return {};
      default: assert.fail(`unexpected method ${method}`);
    }
  };
  serveRpc(server, rpc => {
    calls.push([rpc.method, rpc.params]);
    if (rpc.method === 'thread/settings/update' && state.refusal) {
      return { error: { code: state.refusal, message: 'private server detail' } };
    }
    const value = result(rpc);
    return rpc.method === 'thread/settings/update' && state.lostAck ? null : { result: value };
  });
  await new Promise(resolve => server.listen(socketPath, resolve));
  t.after(() => new Promise(resolve => server.close(resolve)));
  await chmod(socketPath, 0o600);
  async function run(override = {}) {
    const child = spawn(process.execPath, [cli], { stdio: ['pipe', 'pipe', 'pipe'] });
    child.stdin.end(JSON.stringify({ ...request, ...override }));
    let stdout = '';
    let stderr = '';
    child.stdout.on('data', data => { stdout += data; });
    child.stderr.on('data', data => { stderr += data; });
    const code = await new Promise(resolve => child.on('close', resolve));
    return { code, value: stdout && JSON.parse(stdout), stderr };
  }
  return { run, calls, state, updates: () => calls.filter(([method]) => method === 'thread/settings/update').length };
}

const check = { action: 'check-coordinator', turnId: dispatchTurn, input: dispatch };
const verify = { ...check, action: 'verify-developer', developerThreadId: developerId, developerWork };

test('Native Privileged TEST updates only the intended Coordinator, then verifies the acting turn and fresh Developer', async t => {
  const f = await fixture(t);
  const prepare = await f.run();
  assert.equal(prepare.code, 0, prepare.stderr);
  assert.equal(prepare.value.updated, true);
  assert.equal(prepare.value.status, 'coordinator-policy-verified');
  assert.equal((await f.run()).value.updated, false);
  f.state.dispatch = true;
  assert.equal((await f.run(check)).value.status, 'coordinator-continuation-verified');
  f.state.developer = true;
  f.state.legacySpawnAlso = true;
  assert.equal((await f.run(verify)).value.developerTurnId, developerTurn);
  assert.equal(f.updates(), 1);
  assert.ok(f.calls.every(([method]) => !['thread/start', 'turn/start', 'turn/steer', 'thread/queue/add', 'command/exec'].includes(method)));
});

test('Native Privileged TEST recovers a lost update acknowledgement using readback only', async t => {
  const f = await fixture(t);
  f.state.lostAck = true;
  assert.match((await f.run()).stderr, /uncertain delivery/);
  assert.equal((await f.run()).value.updated, false);
  assert.equal(f.updates(), 1);
});

test('Standard, Controller and missing owner authority never connect to the target', async t => {
  const f = await fixture(t);
  for (const override of [{ target: 'standard' }, { route: 'controller' }, { ownerAuthorized: false }]) {
    const result = await f.run(override);
    assert.equal(result.code, 1);
    assert.match(result.stderr, /Explicit owner authorization/);
  }
  assert.deepEqual(f.calls, []);
});

test('Wrong server, project, thread, environment, assignment or worktree cannot reach settings selection', async t => {
  const f = await fixture(t);
  const wrongId = '01a21300-1234-7000-8000-123456789acf';
  for (const [override, reason] of [
    [{ codexHome: '/unexpected-home' }, /configured Codex home/],
    [{ projectId: wrongId }, /project or environment mismatch/],
    [{ coordinatorThreadId: developerId }, /thread, project or environment mismatch/],
    [{ environmentId: 'other' }, /project or environment mismatch/],
    [{ input: hold + ' Different scope.' }, /input does not match/],
    [{ worktree: '/unavailable-worktree' }, /Git could not read/]
  ]) {
    const result = await f.run(override);
    assert.equal(result.code, 1);
    assert.match(result.stderr, reason);
  }
  assert.equal(f.updates(), 0);
});

test('Resumed work with a waiting approval, queued input, prior child or newer turn needs reconciliation', async t => {
  const f = await fixture(t);
  for (const [key, reason] of [
    ['pendingApproval', /waiting for approval/], ['pending', /Pending Coordinator input/],
    ['developer', /Existing child/], ['archivedChild', /Existing child/], ['dispatch', /Coordinator status changed/]
  ]) {
    f.state[key] = true;
    const result = await f.run();
    assert.equal(result.code, 1);
    assert.match(result.stderr, reason);
    f.state[key] = false;
  }
  assert.equal(f.updates(), 0);
});

test('Denied or unavailable update and failed effective readback block delegation', async t => {
  const f = await fixture(t);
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
  f.state.dispatch = true;
  assert.match((await f.run(check)).stderr, /did not retain Full Access/);
  assert.equal(f.updates(), 3);
});

test('Developer readiness accepts a shared Windows root, the direct case, and different or absent roots', async t => {
  const f = await fixture(t);
  Object.assign(f.state, { dispatch: true, developer: true, coordinatorRootTurnId: windowsTurn });
  for (const rootTurnId of [windowsTurn, dispatchTurn, holdingTurn, undefined]) {
    f.state.developerRootTurnId = rootTurnId;
    const result = await f.run(verify);
    assert.equal(result.code, 0, result.stderr);
    assert.equal(result.value.status, 'developer-policy-and-assignment-verified');
    assert.equal(result.value.developerTurnId, developerTurn);
  }
  assert.equal(f.updates(), 0);
});

test('Developer verification preserves current, legacy and combined direct spawn evidence', async t => {
  const f = await fixture(t);
  Object.assign(f.state, { dispatch: true, developer: true });
  for (const legacy of [{}, { legacySpawnOnly: true }, { legacySpawnAlso: true }]) {
    Object.assign(f.state, { legacySpawnOnly: false, legacySpawnAlso: false }, legacy);
    const result = await f.run(verify);
    assert.equal(result.code, 0, result.stderr);
  }
  assert.equal(f.updates(), 0);
});

test('Developer readback refuses incomplete, misassigned and underprivileged children without changing them', async t => {
  const f = await fixture(t);
  Object.assign(f.state, { dispatch: true, developer: true });
  for (const status of ['inProgress', 'failed', 'interrupted']) {
    f.state.developerTurnStatus = status;
    const result = await f.run(verify);
    assert.equal(result.code, 1);
    assert.match(result.stderr, /Developer readiness turn is incomplete/);
  }
  delete f.state.developerTurnStatus;
  f.state.acknowledgement = `${acknowledgement} Changed boundary.`;
  assert.match((await f.run(verify)).stderr, /acknowledgement of the assigned work was not observed/);
  delete f.state.acknowledgement;
  for (const policy of [workspace, { ...full, approvalPolicy: 'on-request' }, { ...full, sandbox: workspace.sandbox }]) {
    f.state.developerPolicy = policy;
    const result = await f.run(verify);
    assert.equal(result.code, 1);
    assert.match(result.stderr, /Developer readback did not confirm/);
  }
  assert.equal(f.updates(), 0);
});

test('Developer verification requires the bound continuation, intended spawn and final acknowledgement', async t => {
  const f = await fixture(t);
  Object.assign(f.state, { dispatch: true, developer: true });
  for (const [state, override, reason] of [
    [{}, { input: dispatch + ' Different scope.' }, /continuation input was not observed/],
    [{ developer: false }, {}, /did not establish one fresh Developer spawn/],
    [{ spawnedId: rootId }, {}, /did not establish one fresh Developer spawn/],
    [{ extraSpawn: true }, {}, /did not establish one fresh Developer spawn/],
    [{ missingAcknowledgement: true }, {}, /acknowledgement of the assigned work was not observed/],
    [{ acknowledgementPhase: 'commentary' }, {}, /acknowledgement of the assigned work was not observed/],
    [{}, { developerWork: 'Different work.' }, /acknowledgement of the assigned work was not observed/]
  ]) {
    Object.assign(f.state, { developer: true, spawnedId: developerId, extraSpawn: false,
      missingAcknowledgement: false, acknowledgementPhase: null }, state);
    const result = await f.run({ ...verify, ...override });
    assert.equal(result.code, 1);
    assert.match(result.stderr, reason);
  }
  assert.equal(f.updates(), 0);
});

test('Developer verification rejects a wrong role, parent or workspace on identity and policy readback', async t => {
  const f = await fixture(t);
  Object.assign(f.state, { dispatch: true, developer: true });
  for (const developerThread of [
    { agentRole: 'reviewer' }, { parentThreadId: developerId }, { cwd: '/different-work' },
    { environments: [{ environmentId: 'other', cwd: '/different-work' }] }
  ]) {
    f.state.developerThread = developerThread;
    const result = await f.run(verify);
    assert.equal(result.code, 1);
    assert.match(result.stderr, /Developer thread, role, parent or environment mismatch/);
  }
  delete f.state.developerThread;
  f.state.developerPolicyThread = { agentRole: 'reviewer' };
  const result = await f.run(verify);
  assert.equal(result.code, 1);
  assert.match(result.stderr, /Developer thread, role, parent or environment mismatch/);
  assert.equal(f.updates(), 0);
});
