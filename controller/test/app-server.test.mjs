import assert from 'node:assert/strict';
import { mkdtemp, mkdir, readFile, realpath, rm, stat, symlink, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import test from 'node:test';
import { executeAppServer } from '../src/app-server.mjs';

const THREAD = '01a21300-1234-7000-8000-123456789abc';
const TURN = '01a21300-1234-7000-8000-123456789abd';
const OTHER_TURN = '01a21300-1234-7000-8000-123456789abe';
const SEMANTIC = { status: 'success', summary: 'Completed fixture', validation: ['fixture-only'], blockedReason: '' };
const page = (data = []) => ({ data, nextCursor: null });

async function fixture(t, options = {}) {
  const root = await mkdtemp(join(tmpdir(), 'relay-app-server-'));
  t.after(() => rm(root, { recursive: true, force: true }));
  const serverHome = join(root, 'server');
  const cwd = join(root, 'work', 'run-901');
  const helperRoot = join(serverHome, 'tmp', 'arg0-linux', 'codex-arg0Test');
  await mkdir(helperRoot, { recursive: true, mode: 0o700 });
  await mkdir(join(cwd, '.git'), { recursive: true, mode: 0o700 });
  const binary = join(root, 'codex');
  await writeFile(binary, '', { mode: 0o755 });
  await symlink(binary, join(helperRoot, 'codex-linux-sandbox'));

  for (let index = 1; index < (options.helperCount ?? 1); index++) {
    const helper = join(serverHome, 'tmp', 'arg0-linux', `codex-arg0Fixture${index}`);
    await mkdir(helper, { mode: 0o700 });
    await symlink(binary, join(helper, 'codex-linux-sandbox'));
  }

  let state, name = null, turn, input, pendingTerminals = options.pendingTerminals ?? false;
  let connections = 0;
  const checkpoints = [];
  const requests = [];
  const args = {
    attemptId: 'run-901', target: { socketPath: join(root, 'app.sock'), workspaceRoot: join(root, 'work') },
    cwd, taskTitle: 'Task 901 — Step 3 — Isolated fixture',
    profile: { cliModelId: 'gpt-6.2-sol', effort: 'medium' }, subagentsAllowed: options.subagentsAllowed ?? false,
    inputText: 'Admitted assignment', toolchainRoot: options.toolchainRoot
  };
  const startThread = () => ({
    id: THREAD, sessionId: THREAD, parentThreadId: null, cwd, ephemeral: false, historyMode: 'paginated', name,
    preview: options.preview ?? '',
    status: { type: turn?.status === 'inProgress' ? 'active' : 'idle' },
    environments: [{ environmentId: 'local', cwd, runtimeWorkspaceRoots: [cwd] }]
  });
  const connect = async path => {
    assert.equal(path, args.target.socketPath);
    connections++;
    return {
      codexHome: serverHome,
      close() {},
      async request(method, params) {
        requests.push([method, params]);
        switch (method) {
          case 'config/read':
            return { config: options.effectiveConfig ?? { mcp_servers: { fixture_mcp: {} } } };
          case 'thread/start':
            assert.equal(state.phase, 'thread-starting');
            if (options.disconnectThread) throw Object.assign(new Error('connection lost'), { reconnectable: true });
            return {
              cwd, model: params.model, reasoningEffort: params.config.model_reasoning_effort,
              approvalPolicy: params.approvalPolicy, activePermissionProfile: { id: params.permissions, extends: null },
              sandbox: { type: 'workspaceWrite', writableRoots: [join(cwd, '.git')], networkAccess: options.networkAllowed ?? true,
                excludeSlashTmp: options.excludeSlashTmp ?? true, excludeTmpdirEnvVar: true },
              runtimeWorkspaceRoots: [cwd], thread: startThread()
            };
          case 'mcpServerStatus/list':
            if (options.mcpPages && !params.cursor) {
              return { data: Array.from({ length: 100 }, () => ({ runtimeStatus: 'disabled' })), nextCursor: 'more-servers' };
            }
            return page([{ runtimeStatus: options.mcpActive ? 'connected' : 'disabled' }]);
          case 'thread/read':
            if (options.readbackUnavailable && requests.filter(([method]) => method === 'thread/read').length === (options.disconnectReadback ? 3 : 2)) {
              throw Object.assign(new Error('readback unavailable'), { code: 'APP_SERVER_REQUEST_REJECTED' });
            }
            if (options.disconnectReadback && requests.filter(([method]) => method === 'thread/read').length === 2) {
              throw Object.assign(new Error('connection lost'), { reconnectable: true });
            }
            return { thread: { ...startThread(), ...(options.foreignThreadAfterRename &&
              requests.some(([method]) => method === 'thread/name/set') ? { id: OTHER_TURN } : {}) } };
          case 'thread/name/set':
            assert.equal(state.threadId, THREAD);
            options.onName?.();
            if (options.nameFailure) throw Object.assign(new Error('rename failed'), {
              code: 'APP_SERVER_REQUEST_REJECTED', reconnectable: options.disconnectName === true
            });
            name = options.normalizedName ?? params.name;
            if (options.disconnectName) throw Object.assign(new Error('connection lost'), { reconnectable: true });
            return {};
          case 'thread/turns/list':
            assert.equal(params.threadId, THREAD);
            if (options.priorTurnAfterName && requests.some(([method]) => method === 'thread/name/set')) {
              return page([{ id: OTHER_TURN, status: 'completed' }]);
            }
            return page(turn ? [turn, ...(options.extraTurn ? [{ id: OTHER_TURN, status: 'completed' }] : [])] : []);
          case 'turn/start':
            assert.equal(state.phase, 'turn-starting');
            assert.equal(params.threadId, THREAD);
            assert.equal(params.clientUserMessageId, state.messageId);
            input = params.input;
            turn = { id: TURN, status: options.active ? 'inProgress' : 'completed' };
            if (options.disconnectTurn) throw Object.assign(new Error('connection lost'), { reconnectable: true });
            return { turn };
          case 'thread/items/list': {
            assert.equal(params.threadId, THREAD);
            assert.equal(params.turnId, TURN);
            const user = { turnId: TURN, item: { type: 'userMessage', clientId: options.foreignInput ? OTHER_TURN : state.messageId, content: input } };
            const final = { turnId: TURN, item: { type: 'agentMessage', phase: 'final_answer', text: JSON.stringify(SEMANTIC) } };
            if (!options.historyPages) return page([user, final]);
            const index = Number(params.cursor ?? 0);
            if (index === 0) return { data: [user], nextCursor: '1' };
            if (index >= options.historyPages - 1) return page([final]);
            return { data: [{ turnId: TURN, item: { type: 'commandExecution' } }], nextCursor: String(index + 1) };
          }
          case 'thread/list':
            assert.equal(params.ancestorThreadId, THREAD);
            if (options.descendantPages) {
              return params.cursor
                ? page([{ id: OTHER_TURN, status: { type: 'idle' } }])
                : { data: [], nextCursor: 'more-descendants' };
            }
            return page();
          case 'thread/backgroundTerminals/list':
            if (options.descendantPages && params.threadId === OTHER_TURN) return page();
            assert.equal(params.threadId, THREAD);
            return page(pendingTerminals ? [{ processId: 'fixture' }] : []);
          case 'thread/backgroundTerminals/clean':
            assert.equal(params.threadId, THREAD);
            pendingTerminals = false;
            return {};
          case 'turn/interrupt':
            assert.deepEqual(params, { threadId: THREAD, turnId: TURN });
            turn = { id: TURN, status: 'interrupted' };
            return {};
          default:
            assert.fail(method);
        }
      }
    };
  };
  const count = method => requests.filter(([actual]) => actual === method).length;
  return {
    args, checkpoints, requests, count,
    get connections() { return connections; },
    run: (more = {}) => executeAppServer(args, {
      connect, pollMs: 0,
      saveCheckpoint: async checkpoint => {
        state = structuredClone(checkpoint);
        checkpoints.push(state);
      },
      ...more
    })
  };
}

test('App Server sends the admitted profile and scoped tools in one named Developer turn', async t => {
  const f = await fixture(t, { pendingTerminals: true });
  const receipt = await f.run();
  const [, start] = f.requests.find(([method]) => method === 'thread/start');
  const [, turn] = f.requests.find(([method]) => method === 'turn/start');
  assert.equal(f.count('turn/start'), 1);
  assert.equal(f.count('thread/backgroundTerminals/clean'), 1);
  assert.equal(f.count('turn/interrupt'), 0);
  assert.equal(start.config['agents.enabled'], false);
  assert.equal(start.config['features.multi_agent_v2'], false);
  assert.equal(start.config.mcp_servers.fixture_mcp.enabled, false);
  assert.equal(start.config['features.apps'], false);
  assert.equal(start.config['features.plugins'], false);
  assert.equal(start.config.shell_environment_policy.inherit, 'none');
  const scratch = start.config.shell_environment_policy.set.TMPDIR;
  assert.equal(scratch, join(f.args.cwd, '.git', 'relay-runtime'));
  assert.equal((await stat(scratch)).mode & 0o7777, 0o2770);
  assert.equal(start.config.permissions[start.permissions].filesystem[f.args.target.socketPath], 'none');
  assert.equal(start.config.permissions[start.permissions].network.enabled, true);
  assert.match(await readFile(start.config.shell_environment_policy.set.OPENSSL_CONF, 'utf8'), /req_distinguished_name/);
  assert.equal(turn.model, f.args.profile.cliModelId);
  assert.equal(turn.effort, f.args.profile.effort);
  assert.equal(turn.cwd, f.args.cwd);
  assert.equal(turn.outputSchema.properties.status.type, 'string');
  assert.deepEqual(receipt.result, { ...SEMANTIC, threadId: THREAD, sessionId: THREAD });
  assert.equal(receipt.appServer.subagentsUsed, false);
  assert.deepEqual(receipt.executionWarnings, []);
  assert.equal(f.checkpoints.filter(checkpoint => checkpoint.phase === 'thread-created' && checkpoint.threadNameAttempted).length, 1);
  assert.equal(receipt.containment, 'turn_completed');
  const reads = f.requests.length;
  assert.deepEqual(await f.run({ mode: 'reconcile', checkpoint: receipt.appServer }), receipt);
  assert.equal(f.requests.length, reads);
});

test('App Server preserves ordinary capabilities and filters inherited shell settings', async t => {
  const toolchainRoot = '/opt/relay/rust';
  const f = await fixture(t, {
    toolchainRoot, helperCount: 18, networkAllowed: false, preview: 'provider display metadata', subagentsAllowed: true,
    effectiveConfig: { shell_environment_policy: { set: {
      PATH: '/private/bin', path: '/private/alternate-bin', SAMPLE_SECRET: 'fixture-only'
    } } }
  });
  await f.run();
  const [, { config }] = f.requests.find(([method]) => method === 'thread/start');
  const policy = config.shell_environment_policy;
  const scratch = policy.set.HOME;
  assert.equal(policy.inherit, 'none');
  assert.equal(policy.experimental_use_profile, false);
  assert.equal(policy.set.PATH, `${toolchainRoot}/bin:${scratch}/bin:/usr/local/bin:/usr/bin:/bin`);
  for (const name of ['cc', 'c++', 'awk']) {
    const target = await realpath(join('/usr/bin', name)).catch(() => undefined);
    if (target?.startsWith('/usr/')) assert.equal(await realpath(join(scratch, 'bin', name)), target);
  }
  assert.equal(policy.set.path, '');
  assert.equal(policy.set.SAMPLE_SECRET, '');
  assert.ok(!policy.include_only.includes('SAMPLE_SECRET'));
  for (const name of ['CARGO_HOME', 'XDG_CONFIG_HOME', 'XDG_CACHE_HOME', 'XDG_DATA_HOME', 'XDG_STATE_HOME']) {
    assert.ok(policy.set[name].startsWith(`${scratch}/`));
    assert.ok(policy.include_only.includes(name));
  }
  assert.equal(policy.set.TMP, scratch);
  assert.equal(policy.set.TEMP, scratch);
  assert.equal(policy.set.TMPDIR, scratch);
  assert.equal(config.web_search, undefined);
  assert.equal(config.code_mode, undefined);
  assert.equal(config.features, undefined);
  assert.equal(config['features.code_mode'], undefined);
  assert.equal(config['features.code_mode_only'], undefined);
  assert.equal(config['features.subagent_thread_environments'], undefined);
  assert.equal(config['agents.enabled'], true);
  assert.equal(config['features.multi_agent_v2'], true);
  assert.equal(config['features.hooks'], false);
  assert.deepEqual(config.notify, []);
  assert.equal(f.count('turn/start'), 1);
});

test('App Server disables inherited MCP names literally and verifies subsequent pages', async t => {
  const names = [...Array.from({ length: 100 }, (_, index) => `fixture_${index}`), 'fixture.dotted', 'a'.repeat(110)];
  const effectiveConfig = { mcp_servers: Object.fromEntries(names.map(name => [
    name, name === 'fixture.dotted'
      ? { url: 'https://host.invalid/private', bearer_token_env_var: 'FIXTURE_SECRET' }
      : { command: '/private/host-tool', env: { FIXTURE_SECRET: 'fixture-only' } }
  ])) };
  const f = await fixture(t, { effectiveConfig, mcpPages: true });
  await f.run();
  const [, { config }] = f.requests.find(([method]) => method === 'thread/start');
  assert.deepEqual(config.mcp_servers, Object.fromEntries(names.map(name => [
    name, name === 'fixture.dotted'
      ? { enabled: false, url: 'https://disabled.invalid' }
      : { enabled: false, command: '/usr/bin/false' }
  ])));
  assert.equal(f.count('mcpServerStatus/list'), 2);
  assert.equal(f.count('turn/start'), 1);

  const active = await fixture(t, { effectiveConfig, mcpPages: true, mcpActive: true });
  await assert.rejects(active.run(), { code: 'APP_SERVER_MCP_UNVERIFIED' });
  assert.equal(active.count('mcpServerStatus/list'), 2);
  assert.equal(active.count('turn/start'), 0);
});

test('App Server reconciles long histories and paginated descendants on the original thread', async t => {
  const f = await fixture(t, { historyPages: 130, descendantPages: true, subagentsAllowed: true });
  const receipt = await f.run();
  assert.equal(receipt.result.threadId, THREAD);
  assert.equal(receipt.appServer.subagentsUsed, true);
  assert.equal(f.count('thread/items/list'), 130);
  assert.equal(f.count('thread/list'), 2);
  assert.deepEqual(f.requests.filter(([method]) => method === 'thread/backgroundTerminals/list')
    .map(([, { threadId }]) => threadId), [OTHER_TURN, THREAD]);
});

test('lost turn-start response reconciles original user input and never resubmits a turn', async t => {
  const f = await fixture(t, { disconnectTurn: true });
  const receipt = await f.run();
  assert.equal(f.connections, 2);
  assert.equal(f.count('thread/start'), 1);
  assert.equal(f.count('turn/start'), 1);
  assert.equal(receipt.appServer.turnId, TURN);
  assert.equal(receipt.appServer.status, 'completed');
});

test('reconciliation refuses a foreign turn even when it has a successful result', async t => {
  const f = await fixture(t, { disconnectTurn: true, foreignInput: true });
  await assert.rejects(f.run(), error => {
    assert.equal(error.code, 'APP_SERVER_TURN_BINDING_INVALID');
    assert.equal(error.details.containment, 'unknown');
    assert.equal(error.details.appServer.phase, 'turn-starting');
    return true;
  });
  assert.equal(f.count('turn/start'), 1);
  assert.equal(f.count('turn/interrupt'), 0);
  assert.equal(f.count('thread/backgroundTerminals/clean'), 0);
});

test('reconciliation rejects another turn and does not issue a broad stop', async t => {
  const f = await fixture(t, { extraTurn: true });
  await assert.rejects(f.run(), { code: 'APP_SERVER_TURN_BINDING_INVALID' });
  assert.equal(f.count('turn/interrupt'), 0);
});

test('a persisted active turn can be interrupted through its original binding', async t => {
  const f = await fixture(t, { active: true });
  const signal = new AbortController();
  const run = f.run({ signal: signal.signal });
  const wait = async () => {
    while (!f.checkpoints.some(checkpoint => checkpoint.phase === 'turn-started')) {
      await new Promise(resolve => setImmediate(resolve));
    }
  };
  await wait();
  signal.abort();
  await assert.rejects(run, error => {
    assert.equal(error.code, 'APP_SERVER_TURN_INTERRUPTED');
    assert.equal(error.details.containment, 'turn_interrupted');
    assert.equal(error.details.appServer.status, 'interrupted');
    return true;
  });
  assert.equal(f.count('turn/start'), 1);
  assert.equal(f.count('turn/interrupt'), 1);
});

test('a lost thread start keeps its no-turn checkpoint and never starts a second thread', async t => {
  const f = await fixture(t, { disconnectThread: true });
  await assert.rejects(f.run(), error => error.details.containment === 'not_required');
  await assert.rejects(f.run({ mode: 'reconcile', checkpoint: f.checkpoints.at(-1) }), { code: 'APP_SERVER_THREAD_START_UNCERTAIN' });
  assert.equal(f.count('thread/start'), 1);
  assert.equal(f.count('turn/start'), 0);
});

test('App Server refuses inference on an unexpected permission or active inherited MCP server', async t => {
  for (const [options, code] of [
    [{ excludeSlashTmp: false }, 'APP_SERVER_THREAD_POLICY_UNVERIFIED'],
    [{ mcpActive: true }, 'APP_SERVER_MCP_UNVERIFIED']
  ]) {
    const f = await fixture(t, options);
    await assert.rejects(f.run(), error => error.code === code && error.details.containment === 'not_required');
    assert.equal(f.count('turn/start'), 0);
  }
});

for (const [options, warning] of [
  [{ nameFailure: true }, 'APP_SERVER_THREAD_NAME_FAILED'],
  [{ nameFailure: true, disconnectName: true }, 'APP_SERVER_THREAD_NAME_FAILED'],
  [{ disconnectName: true }, 'APP_SERVER_THREAD_NAME_FAILED'],
  [{ normalizedName: 'Task 901 - normalized' }, 'APP_SERVER_THREAD_NAME_MISMATCH'],
  [{ readbackUnavailable: true }, 'APP_SERVER_THREAD_NAME_UNVERIFIED'],
  [{ disconnectReadback: true, readbackUnavailable: true }, 'APP_SERVER_THREAD_NAME_UNVERIFIED']
]) test(`harmless name presentation issue ${JSON.stringify(options)} preserves the original execution`, async t => {
  const f = await fixture(t, options);
  const receipt = await f.run();
  assert.equal(f.count('thread/start'), 1);
  assert.equal(f.count('thread/name/set'), 1);
  assert.equal(f.count('turn/start'), 1);
  assert.equal(receipt.result.threadId, THREAD);
  assert.equal(receipt.appServer.threadNameWarning, warning);
  assert.deepEqual(receipt.executionWarnings, [warning]);
  assert.equal(f.checkpoints.filter(checkpoint => checkpoint.phase === 'thread-created' && checkpoint.threadNameWarning === warning).length, 1);
  const reads = f.requests.length;
  assert.deepEqual(await f.run({ mode: 'reconcile', checkpoint: receipt.appServer }), receipt);
  assert.equal(f.requests.length, reads);
});

test('a name readback returning a foreign native thread remains a binding conflict', async t => {
  const f = await fixture(t, { foreignThreadAfterRename: true });
  await assert.rejects(f.run(), { code: 'APP_SERVER_THREAD_BINDING_INVALID' });
  assert.equal(f.count('thread/start'), 1);
  assert.equal(f.count('thread/name/set'), 1);
  assert.equal(f.count('turn/start'), 0);
});

test('a recovered name readback verifies the original thread without another rename', async t => {
  const f = await fixture(t, { disconnectReadback: true });
  const receipt = await f.run();
  assert.equal(f.connections, 2);
  assert.equal(f.count('thread/start'), 1);
  assert.equal(f.count('thread/name/set'), 1);
  assert.equal(f.count('turn/start'), 1);
  assert.deepEqual(receipt.executionWarnings, []);
});

test('a harmless rename failure cannot authorize another turn on an already used thread', async t => {
  const f = await fixture(t, { nameFailure: true, priorTurnAfterName: true });
  await assert.rejects(f.run(), error => {
    assert.equal(error.code, 'APP_SERVER_THREAD_NOT_FRESH');
    assert.deepEqual(error.details.executionWarnings, ['APP_SERVER_THREAD_NAME_FAILED']);
    return true;
  });
  assert.equal(f.count('thread/start'), 1);
  assert.equal(f.count('thread/name/set'), 1);
  assert.equal(f.count('turn/start'), 0);
});

test('recovery before turn dispatch does not repeat a normalized Task/Step rename', async t => {
  const abort = new AbortController();
  const f = await fixture(t, { normalizedName: 'Normalized title', onName: () => abort.abort() });
  await assert.rejects(f.run({ signal: abort.signal }), { code: 'APP_SERVER_TURN_NOT_DISPATCHED' });
  const checkpoint = f.checkpoints.at(-1);
  assert.equal(checkpoint.phase, 'thread-created');
  const receipt = await f.run({ checkpoint });
  assert.equal(f.count('thread/start'), 1);
  assert.equal(f.count('thread/name/set'), 1);
  assert.equal(f.count('turn/start'), 1);
  assert.deepEqual(receipt.executionWarnings, ['APP_SERVER_THREAD_NAME_MISMATCH']);
  assert.equal(f.checkpoints.filter(checkpoint => checkpoint.phase === 'thread-created' && checkpoint.threadNameWarning).length, 1);
});

test('a terminal checkpoint from another assignment cannot authorize collection', async t => {
  const f = await fixture(t);
  const receipt = await f.run();
  const reads = f.requests.length;
  f.args.inputText = 'Different assignment';
  await assert.rejects(f.run({ mode: 'reconcile', checkpoint: receipt.appServer }), error => {
    assert.equal(error.code, 'APP_SERVER_CHECKPOINT_INVALID');
    assert.equal(error.details.containment, 'unknown');
    return true;
  });
  assert.equal(f.requests.length, reads);
});
