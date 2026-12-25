import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { mkdtemp, mkdir, readFile, rm, stat } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import test from 'node:test';
import { OUTCOME_REPORTING_GUIDANCE, PREVIOUS_OUTCOME_REPORTING_GUIDANCE } from '../../runtime/src/execution-policy.mjs';
import { executeAppServer, inspectAppServerSettlement } from '../src/app-server.mjs';
import { executionEnded } from '../src/execution-completion.mjs';
import { automaticExecutionOutcomeSummary } from '../src/outcome.mjs';
import { APP_SERVER_USAGE_SCOPE, APP_SERVER_USAGE_SOURCE, normalizeCodexUsage } from '../src/codex-usage.mjs';

const THREAD = '01a21300-1234-7000-8000-123456789abc';
const TURN = '01a21300-1234-7000-8000-123456789abd';
const OTHER_TURN = '01a21300-1234-7000-8000-123456789abe';
const CHILD = '01a21300-1234-7000-8000-123456789abf';
const RECONCILIATION_TURN = '01a21301-1234-7000-8000-123456789abc';
const PASSIVE_WAKES = ['01a21301-1234-7000-8000-123456789abd', '01a21301-1234-7000-8000-123456789abe'];
const CHILD_TURN = '01a21300-1234-7000-8000-123456789ac0';
const SEMANTIC = { status: 'success', summary: 'Completed fixture', validation: ['fixture-only'], blockedReason: '' };
const page = (data = []) => ({ data, nextCursor: null });
const usageUpdate = (turnId, factor) => ({
  threadId: THREAD, turnId,
  tokenUsage: {
    last: { inputTokens: 7, cachedInputTokens: 0, outputTokens: 1, reasoningOutputTokens: 0, totalTokens: 8 },
    total: { inputTokens: 100 * factor, cachedInputTokens: 45 * factor, cacheWriteInputTokens: 0,
      outputTokens: 17 * factor, reasoningOutputTokens: 4 * factor, totalTokens: 117 * factor },
    modelContextWindow: 196000
  }
});

function emitUsage(notify, turnId, factor) {
  notify('thread/tokenUsage/updated', usageUpdate(turnId, factor));
}

async function fixture(t, options = {}) {
  const root = await mkdtemp(join(tmpdir(), 'relay-app-server-'));
  t.after(() => rm(root, { recursive: true, force: true }));
  const serverHome = join(root, 'server');
  const cwd = join(root, 'work', 'run-901');
  await mkdir(join(cwd, '.git'), { recursive: true, mode: 0o700 });

  let reconciliationInput;
  let state, name = null, turn, input, pendingTerminals = options.pendingTerminals ?? false;
  const history = [];
  let goalReads = 0, goalStatus = options.goalStatus ?? null, stoppedGoal = false, continued = false, disconnected = false, paused = false;
  let childGoalStatus = options.childGoalStatus ?? (options.activeDescendantGoal ? 'active' : null);
  const childTurn = { id: CHILD_TURN, rootTurnId: options.foreignChildRoot ? OTHER_TURN : TURN, status: 'inProgress' };
  const team = options.team;
  const nativeGoal = (threadId, status) => status ? { threadId, objective: 'Admitted fixture goal', status,
    tokenBudget: null, tokensUsed: 20, timeUsedSeconds: 1, createdAt: 1, updatedAt: 2 } : null;
  let connections = 0;
  const checkpoints = [];
  const requests = [];
  const args = {
    attemptId: 'run-901', target: { socketPath: join(root, 'app.sock'), workspaceRoot: join(root, 'work') },
    cwd, taskTitle: 'Task 901 — Step 3 — Isolated fixture',
    profile: { cliModelId: 'gpt-6.2-sol', effort: 'medium' }, subagentsAllowed: options.subagentsAllowed ?? false,
    inputText: 'Admitted assignment', toolchainRoot: options.toolchainRoot
  };
  if (options.projectRoot) {
    args.target.projectRoot = join(root, 'saved-project');
    await mkdir(args.target.projectRoot);
  }
  if (options.nativeReport) args.target.handoffContract = 'native-report-v1';
  if (team) args.target.teamWorkflow = 'coordinator-developer-v1';
  const startupCwd = args.target.projectRoot ? join(cwd, '.git', 'relay-runtime') : cwd;
  const projectCwd = args.target.projectRoot ?? cwd;
  const threadView = (threadCwd = startupCwd) => ({
    id: THREAD, sessionId: THREAD, parentThreadId: null, cwd: threadCwd, ephemeral: false, historyMode: 'paginated', name,
    preview: options.preview ?? '',
    status: { type: turn?.status === 'inProgress' ? 'active' : 'idle' },
    environments: [{ environmentId: 'local', cwd, runtimeWorkspaceRoots: [cwd] }]
  });
  const connect = async (path, { onNotification = () => {} } = {}) => {
    assert.equal(path, args.target.socketPath);
    connections++;
    return {
      codexHome: serverHome,
      close() {},
      async request(method, params) {
        requests.push([method, params]);
        options.onRequest?.(method, params, onNotification, history);
        switch (method) {
          case 'command/exec':
            return options.credentialProbe ?? { exitCode: 0, stdout: '', stderr: '' };
          case 'configRequirements/read':
            assert.deepEqual(params, {});
            return { requirements: Object.hasOwn(options, 'requirements') ? options.requirements : {
              defaultPermissions: ':danger-full-access', allowedPermissionProfiles: { ':danger-full-access': true }
            } };
          case 'thread/start':
            assert.equal(state.phase, 'thread-starting');
            if (options.missingPermissionProfile) throw Object.assign(new Error('named profile unavailable'), { code: 'APP_SERVER_REQUEST_REJECTED' });
            if (options.disconnectThread) throw Object.assign(new Error('connection lost'), { reconnectable: true });
            return {
              cwd: startupCwd, model: params.model, modelProvider: 'fixture', reasoningEffort: params.config.model_reasoning_effort,
              ...(Object.hasOwn(options, 'returnedServiceTier') || params.serviceTier !== undefined
                ? { serviceTier: Object.hasOwn(options, 'returnedServiceTier') ? options.returnedServiceTier : params.serviceTier } : {}),
              approvalPolicy: params.approvalPolicy, activePermissionProfile: { id: options.returnedPermissionProfile ?? params.permissions, extends: null },
              sandbox: options.sandbox ?? { type: 'dangerFullAccess' },
              runtimeWorkspaceRoots: [cwd], thread: threadView()
            };
          case 'thread/read': {
            if (options.readbackUnavailable && requests.filter(([method]) => method === 'thread/read').length === (options.disconnectReadback ? 3 : 2)) {
              throw Object.assign(new Error('readback unavailable'), { code: 'APP_SERVER_REQUEST_REJECTED' });
            }
            if (options.disconnectReadback && requests.filter(([method]) => method === 'thread/read').length === 2) {
              throw Object.assign(new Error('connection lost'), { reconnectable: true });
            }
            const thread = threadView(turn ? projectCwd : startupCwd);
            if (turn && Object.hasOwn(options, 'presentationCwd')) {
              if (options.presentationCwd === 'absent') delete thread.cwd;
              else thread.cwd = options.presentationCwd === 'startup' ? startupCwd : join(root, 'other-project');
            }
            return { thread: { ...thread,
              ...(options.unloadedAfterDispatch && turn ? { status: { type: 'notLoaded' }, environments: null } : {}),
              ...(options.wrongLocalEnvironment === (turn ? 'after dispatch' : 'before dispatch') ? { environments: [] } : {}),
              ...(options.foreignThreadAfterRename &&
              requests.some(([method]) => method === 'thread/name/set') ? { id: OTHER_TURN } : {}),
              ...(options.foreignSessionAfterDispatch && turn ? { sessionId: OTHER_TURN } : {}) } };
          }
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
            if (params.threadId === CHILD) {
              if (team?.completed && childTurn.status === 'inProgress') {
                childTurn.status = team.childStatus ?? 'completed';
                childTurn.completedAt = team.childCompletedAt;
              }
              return page([childTurn, ...(team?.childFollowup ? [{ id: OTHER_TURN, rootTurnId: TURN, status: 'completed' }] : [])]);
            }
            if (team?.additionalDescendant && params.threadId === OTHER_TURN) return page();
            assert.equal(params.threadId, THREAD);
            if (options.unmaterialized && !turn) {
              throw Object.assign(new Error('no first message'), { code: 'APP_SERVER_THREAD_UNMATERIALIZED' });
            }
            if (options.priorTurnAfterName && requests.some(([method]) => method === 'thread/name/set')) {
              return page([{ id: OTHER_TURN, status: 'completed' }]);
            }
            if (options.disconnectContinuation && continued && !disconnected) {
              disconnected = true;
              throw Object.assign(new Error('connection lost'), { reconnectable: true });
            }
            if (team?.wake && turn && !continued) {
              continued = true;
              turn = { id: OTHER_TURN, rootTurnId: TURN, status: 'completed' };
              history.push(turn);
            }
            if (options.turnPages && history.length) {
              const offset = Number(params.cursor ?? 0);
              const data = history.slice(offset, offset + 10);
              return { data, nextCursor: offset + 10 < history.length ? String(offset + 10) : null };
            }
            return page([...history, ...(turn && options.extraTurn ? [{ id: OTHER_TURN, status: 'completed' }] : [])]);
          case 'turn/start':
            if (params.rootTurnId) {
              assert.equal(params.threadId, THREAD);
              assert.equal(params.rootTurnId, TURN);
              assert.equal(params.parentTurnId, OTHER_TURN);
              assert.equal(state.reportReconciliation.messageId, params.clientUserMessageId);
              assert.equal(state.reportReconciliation.inputSha256,
                createHash('sha256').update(params.input[0].text).digest('hex'));
              if (team.rejectReconciliation) throw Object.assign(new Error('unsupported'), { code: 'APP_SERVER_REQUEST_REJECTED' });
              reconciliationInput = { turnId: RECONCILIATION_TURN, completedAtMs: team.reconciliationInputAt ?? 11000, item: { type: 'userMessage',
                content: params.input, clientId: params.clientUserMessageId } };
              turn = { id: RECONCILIATION_TURN, rootTurnId: TURN, status: 'completed' };
              history.push(turn);
              for (const id of team.postReconciliationWakes ?? []) {
                turn = { id, rootTurnId: TURN, status: 'completed' };
                history.push(turn);
              }
              if (team.disconnectReconciliation) throw Object.assign(new Error('connection lost'), { reconnectable: true });
              return { turn };
            }
            assert.equal(state.phase, 'turn-starting');
            assert.equal(params.threadId, THREAD);
            assert.equal(params.clientUserMessageId, state.messageId);
            input = params.input;
            turn = { id: TURN, rootTurnId: TURN, status: options.active ? 'inProgress' : 'completed' };
            history.push(turn);
            options.onTurnStart?.(onNotification);
            if (options.disconnectTurn) throw Object.assign(new Error('connection lost'), { reconnectable: true });
            return { turn };
          case 'thread/items/list': {
            if (team && params.threadId === CHILD) {
              if (team.activityUnavailable) {
                throw Object.assign(new Error('child item bodies unavailable'), { code: 'APP_SERVER_REQUEST_REJECTED' });
              }
              return page(team.activity ? [{ turnId: params.turnId, item: { type: 'commandExecution' } }] : []);
            }
            assert.equal(params.threadId, THREAD);
            assert.ok(history.some(item => item.id === params.turnId));
            if (PASSIVE_WAKES.includes(params.turnId)) {
              const rows = [{ turnId: params.turnId, startedAtMs: 13000,
                item: { type: 'agentMessage', phase: 'final_answer', text: '' } }];
              if (team.postReconciliationDelivery && params.turnId === PASSIVE_WAKES.at(-1)) {
                rows.push({ turnId: params.turnId, item: { type: 'agentMessage',
                  delivery: 'async', text: team.postReconciliationDelivery } });
              }
              return page(rows);
            }
            if (params.turnId === RECONCILIATION_TURN) {
              const rows = [reconciliationInput, { turnId: params.turnId, startedAtMs: 12000,
                item: { type: 'agentMessage', phase: 'final_answer', text: team.reconciledReport } }];
              return page(params.sortDirection === 'desc' ? rows.reverse() : rows);
            }
            const first = params.turnId === TURN;
            const user = { turnId: params.turnId, item: { type: 'userMessage', clientId: options.foreignInput ? OTHER_TURN : state.messageId, content: input } };
            const semantic = first
              ? options.rootResult ?? (team && args.subagentsAllowed && !team.sameTurn ? 'Developer dispatched.' : SEMANTIC)
              : options.continuationResult ?? { ...SEMANTIC, summary: 'Completed native continuation' };
            const final = { turnId: params.turnId, item: { type: 'agentMessage', phase: first ? options.rootPhase ?? 'final_answer' : 'final_answer', text: typeof semantic === 'string' ? semantic : JSON.stringify(semantic) } };
            if (team && args.subagentsAllowed) {
              if (!first) return page([
                { ...final, startedAtMs: team.finalStartedAt ?? team.finalCompletedAt ?? 40, completedAtMs: team.finalCompletedAt ?? 40 },
                ...(team.trailingDelivery ? [{ turnId: OTHER_TURN,
                  item: { type: 'agentMessage', delivery: 'async', text: team.trailingDelivery } }] : [])]);
              const completion = { turnId: TURN, completedAtMs: team.returnAt ?? 30, item: { type: 'subAgentActivity', kind: 'completed',
                id: `subagent-completed-${CHILD_TURN}`, agentThreadId: CHILD } };
              const rows = [user,
                ...(team.noSpawn || team.omitStartItem ? [] : [{ turnId: TURN, completedAtMs: 10, item: { type: 'subAgentActivity', kind: 'started',
                  id: 'spawn', agentThreadId: CHILD, model: team.childModel ?? args.profile.cliModelId,
                  reasoningEffort: args.profile.effort } }]),
                { ...final, startedAtMs: team.rootReportStartedAt ?? (team.sameTurn ? 40 : 20),
                  completedAtMs: team.rootReportCompletedAt ?? (team.sameTurn ? 41 : 21) },
                ...(team.completed && !team.omitCompletionItem ? [completion] : [])];
              return page(params.sortDirection === 'desc' ? rows.reverse() : rows);
            }
            if (options.items) return options.items(params, { user, final, turn });
            if (!options.historyPages || !first) return page([...(first || options.foreignContinuationInput ? [user] : []), final]);
            const index = Number(params.cursor ?? 0);
            if (index === 0) return { data: [user], nextCursor: '1' };
            if (index >= options.historyPages - 1) return page([final]);
            return { data: [{ turnId: TURN, item: { type: 'commandExecution' } }], nextCursor: String(index + 1) };
          }
          case 'thread/goal/get': {
            if (options.goalsDisabled) throw Object.assign(new Error('goals disabled'), { code: 'APP_SERVER_GOALS_DISABLED' });
            if (options.goalReadRejected) throw Object.assign(new Error('goal unavailable'), { code: 'APP_SERVER_REQUEST_REJECTED' });
            if (params.threadId !== THREAD) return { goal: nativeGoal(params.threadId, params.threadId === CHILD ? childGoalStatus : null) };
            const status = stoppedGoal ? goalStatus : options.continuation ?
              ((goalReads++ === 0 && !options.continuationEager) || options.continuationActive ? 'active' : options.finalGoalStatus ?? 'complete') : goalStatus;
            if (options.continuation && !continued) {
              continued = true;
              for (let index = 0; index < (options.continuationCount ?? 1); index++) {
                const id = options.continuationCount ?
                  '01a21300-1234-7000-8000-' + (0x123456789ac0n + BigInt(index)).toString(16).padStart(12, '0') : OTHER_TURN;
                turn = { id, rootTurnId: options.unprovenContinuation ? OTHER_TURN : TURN,
                  status: options.continuationActive ? 'inProgress' : 'completed' };
                history.push(turn);
              }
              options.onContinuation?.(onNotification, history);
            }
            return { goal: nativeGoal(THREAD, status) };
          }
          case 'model/list':
            assert.equal(params.modelProvider, 'fixture');
            return page(options.nativeModels ?? [{ model: 'gpt-6.2-sol', serviceTiers: [{ id: 'priority' }] }]);
          case 'experimentalFeature/list':
            assert.equal(params.threadId, THREAD);
            if (team && args.subagentsAllowed) return page([
              { name: 'multi_agent_v2', enabled: true }, { name: 'wake_on_agent_messages', enabled: !team.disableWake }
            ]);
            return page(options.missingGoalFeature ? [] : [{ name: 'goals', enabled: options.threadGoalsEnabled ?? false }]);
          case 'thread/goal/set':
            assert.equal(state.cancellationRequested, true);
            if (params.threadId === CHILD) {
              if (options.rejectChildGoalStop) throw Object.assign(new Error('native child ownership policy'), { code: 'APP_SERVER_REQUEST_REJECTED' });
              childGoalStatus = 'paused';
              return {};
            }
            assert.deepEqual(params, { threadId: THREAD, status: 'paused', origin: 'automatic' });
            goalStatus = 'paused';
            stoppedGoal = true;
            if (options.disconnectGoalStop && !disconnected) {
              disconnected = true;
              throw Object.assign(new Error('connection lost'), { reconnectable: true });
            }
            return {};
          case 'thread/list':
            assert.equal(params.ancestorThreadId, THREAD);
            if (team && args.subagentsAllowed && !team.noSpawn) return team.hidden ? page() : page([
              { id: CHILD, parentThreadId: THREAD, agentRole: team.role ?? 'developer', ephemeral: childGoalStatus === null,
                status: { type: !team.laggingStatus && !team.completed && childTurn.status === 'inProgress' ? 'active' : 'idle' } },
              ...(team.additionalDescendant ? [{ id: OTHER_TURN, parentThreadId: THREAD, ephemeral: true,
                status: { type: 'idle' } }] : [])
            ]);
            if (options.activeDescendant) return page([{ id: CHILD, parentThreadId: THREAD,
              status: { type: childTurn.status === 'inProgress' ? 'active' : 'idle' } }]);
            if (options.descendantPages) {
              return params.cursor
                ? page([{ id: OTHER_TURN, status: { type: 'idle' } }])
                : { data: [], nextCursor: 'more-descendants' };
            }
            return page();
          case 'thread/queue/list':
            return page(options.pendingQueue ? [{ id: 'later-work' }] : []);
          case 'thread/backgroundTerminals/list':
            if (options.unloadedTerminalError) {
              throw Object.assign(new Error('No loaded terminal inventory'), { code: options.unloadedTerminalError });
            }
            if (params.threadId === CHILD) return page(team?.pendingChildTerminal ? [{ processId: 'child-fixture' }] : []);
            if ((options.descendantPages || team?.additionalDescendant) && params.threadId === OTHER_TURN) return page();
            assert.equal(params.threadId, THREAD);
            return page(pendingTerminals ? [{ processId: 'fixture' }] : []);
          case 'thread/backgroundTerminals/clean':
            if (params.threadId === CHILD) {
              assert.equal(team?.pendingChildTerminal, true);
              team.pendingChildTerminal = false;
              return {};
            }
            assert.equal(params.threadId, THREAD);
            pendingTerminals = false;
            return {};
          case 'turn/interrupt':
            if (params.threadId === CHILD) {
              assert.equal(params.turnId, CHILD_TURN);
              childTurn.status = 'interrupted';
              return {};
            }
            assert.deepEqual(params, { threadId: THREAD, turnId: turn.id });
            turn.status = 'interrupted';
            return {};
          default:
            assert.fail(method);
        }
      }
    };
  };
  const count = method => requests.filter(([actual]) => actual === method).length;
  return {
    args, checkpoints, requests, count, connect,
    get connections() { return connections; },
    run: (more = {}) => executeAppServer(args, {
      connect, pollMs: 0,
      saveCheckpoint: async checkpoint => {
        state = structuredClone(checkpoint);
        checkpoints.push(state);
        if (options.pauseAfterDispatch && !paused && checkpoint.phase === 'turn-started') {
          paused = true;
          throw Object.assign(new Error('fixture stopped after durable dispatch'), { code: 'FIXTURE_CHECKPOINT_STOP' });
        }
      },
      ...more
    })
  };
}

test('Developer credential probe gates native turn dispatch and revokes on failure', async t => {
  const f = await fixture(t, { credentialProbe: { exitCode: 1, stdout: '', stderr: 'DEVELOPER_GITHUB_CLI_UNAVAILABLE\n' } });
  f.args.target.developerPublication = 'github-native-v1';
  f.args.repository = 'example-org/example';
  const operations = [];
  f.args.credentialOperation = async operation => {
    operations.push(operation);
    return { token: 'fixture_not_a_live_credential', expiresAt: Date.now() + 3_600_000 };
  };
  await assert.rejects(f.run(), { code: 'DEVELOPER_GITHUB_CLI_UNAVAILABLE' });
  assert.equal(f.count('thread/start'), 0);
  assert.equal(f.count('turn/start'), 0);
  assert.deepEqual(operations, ['developer-credential-open', 'developer-credential-release']);
  const [, probe] = f.requests.find(([method]) => method === 'command/exec');
  assert.equal(probe.permissionProfile, ':danger-full-access');
  assert.equal(probe.cwd, f.args.cwd);
  assert.equal(probe.env.GH_TOKEN, null);
});

test('a direct run rebinds the verified helper on original-turn reconciliation and revokes on settlement', async t => {
  const f = await fixture(t, { pauseAfterDispatch: true });
  f.args.target.developerPublication = 'github-native-v1';
  f.args.repository = 'example-org/example';
  const operations = [];
  f.args.credentialOperation = async operation => {
    operations.push(operation);
    return { token: 'fixture_not_a_live_credential', expiresAt: Date.now() + 3_600_000 };
  };
  await assert.rejects(f.run(), { code: 'FIXTURE_CHECKPOINT_STOP' });
  await f.run({ checkpoint: f.checkpoints.at(-1), mode: 'reconcile' });
  const [, start] = f.requests.find(([method]) => method === 'thread/start');
  const env = start.config.shell_environment_policy.set;
  assert.equal(env.RELAY_DEVELOPER_GITHUB_REPOSITORY, f.args.repository);
  assert.equal(env.GH_TOKEN, undefined);
  assert.equal(env.GIT_CONFIG_KEY_3, 'credential.useHttpPath');
  assert.equal(f.checkpoints.at(-1).developerCredentialBinding, 1);
  assert.equal(f.count('turn/start'), 1);
  assert.deepEqual(operations, ['developer-credential-open', 'developer-credential-release',
    'developer-credential-open', 'developer-credential-release']);
});

test('native cancellation interrupts the original turn and releases the Developer lease', async t => {
  const cancel = new AbortController();
  const operations = [];
  const f = await fixture(t, { active: true, onTurnStart: () => cancel.abort() });
  f.args.target.developerPublication = 'github-native-v1';
  f.args.repository = 'example-org/example';
  f.args.credentialOperation = async operation => {
    operations.push(operation);
    return { token: 'fixture_not_a_live_credential', expiresAt: Date.now() + 3_600_000 };
  };
  await assert.rejects(f.run({ signal: cancel.signal }), { code: 'APP_SERVER_TURN_INTERRUPTED' });
  assert.equal(f.count('turn/interrupt'), 1);
  assert.deepEqual(operations, ['developer-credential-open', 'developer-credential-release']);
});

test('restart after persisted cancellation settles the original turn without reopening the lease', async t => {
  const f = await fixture(t, { active: true, pauseAfterDispatch: true });
  f.args.target.developerPublication = 'github-native-v1';
  f.args.repository = 'example-org/example';
  const operations = [];
  let unsettled = true;
  f.args.credentialOperation = async operation => {
    operations.push(operation);
    if (operation === 'developer-credential-settle' && unsettled) {
      unsettled = false;
      throw new Error('fixture lost revocation receipt');
    }
  };
  await assert.rejects(f.run(), { code: 'FIXTURE_CHECKPOINT_STOP' });
  operations.length = 0;
  await assert.rejects(f.run({ checkpoint: { ...f.checkpoints.at(-1), cancellationRequested: true }, mode: 'reconcile' }),
    { code: 'APP_SERVER_TURN_INTERRUPTED' });
  await assert.rejects(f.run({ checkpoint: f.checkpoints.at(-1), mode: 'reconcile' }),
    { code: 'APP_SERVER_TURN_INTERRUPTED' });
  assert.equal(f.count('turn/start'), 1);
  assert.equal(f.count('turn/interrupt'), 1);
  assert.deepEqual(operations, ['developer-credential-settle', 'developer-credential-settle', 'developer-credential-settle']);
});

test('team launch waits through Developer work and idle wake, then returns one original-attempt result', async t => {
  const team = {};
  const seen = [];
  let descendantReads = 0;
  const f = await fixture(t, { team, projectRoot: true, subagentsAllowed: true,
    disconnectTurn: true, disconnectContinuation: true,
    onRequest(method) {
      if (method === 'thread/backgroundTerminals/list') assert.equal(team.wake, true);
      if (method !== 'thread/list') return;
      descendantReads++;
      if (descendantReads === 2) team.activity = true;
      if (descendantReads === 3) team.completed = true;
      if (descendantReads === 5) team.wake = true;
    }
  });
  const result = await f.run({ onDeveloperActivity: value => seen.push(value) });
  const [, start] = f.requests.find(([method]) => method === 'thread/start');
  const [, dispatch] = f.requests.find(([method]) => method === 'turn/start');
  assert.equal(start.model, 'gpt-6-luna');
  assert.equal(start.config.model_reasoning_effort, 'high');
  assert.equal(start.config['agents.default_subagent_model'], 'gpt-6.2-sol');
  assert.equal(start.config['agents.default_subagent_reasoning_effort'], 'medium');
  assert.match(start.developerInstructions, /agent_type developer.*gpt-6.2-sol/);
  assert.equal(dispatch.model, 'gpt-6-luna');
  assert.equal(dispatch.cwd, f.args.target.projectRoot);
  assert.equal(dispatch.environments[0].cwd, f.args.cwd);
  assert.equal(dispatch.input[0].text, f.args.inputText);
  assert.equal(dispatch.outputSchema, undefined);
  assert.equal(f.count('thread/start'), 1);
  assert.equal(f.count('turn/start'), 1);
  assert.equal(f.connections, 3);
  assert.deepEqual(seen, [{ threadId: THREAD, turnId: TURN, developerThreadId: CHILD, developerTurnId: CHILD_TURN }]);
  assert.equal(result.appServer.latestTurnId, OTHER_TURN);
  assert.equal(result.result.summary, 'Completed native continuation');
  assert.deepEqual(result.appServer.developerSelection, { threadId: CHILD, turnId: CHILD_TURN, model: 'gpt-6.2-sol', effort: 'medium' });
  assert.match(automaticExecutionOutcomeSummary({ backend: 'app-server', ...f.args }, result),
    /Coordinator server-selected model: gpt-6-luna; effort: high[\s\S]*Developer native spawn selected model: gpt-6.2-sol; effort: medium/);
  assert.deepEqual(await f.run({ checkpoint: result.appServer, mode: 'reconcile' }), result);
  assert.equal(f.count('turn/start'), 1);
});

test('native report waits for the Developer return and original wake, including across disconnect', async t => {
  const team = {};
  let reads = 0;
  const report = 'Completed the bounded comparison. Measurements remain inconclusive. The separate hosted validation is still due.';
  const f = await fixture(t, { team, nativeReport: true, subagentsAllowed: true,
    disconnectTurn: true, disconnectContinuation: true, continuationResult: report,
    onRequest(method) {
      if (method === 'thread/backgroundTerminals/list') assert.equal(team.wake, true);
      if (method !== 'thread/list') return;
      if (++reads === 3) team.completed = true;
      if (reads === 5) team.wake = true;
    }
  });
  const result = await f.run();
  assert.equal(result.nativeReport, report);
  assert.equal(result.result, undefined);
  assert.equal(result.appServer.handoffContract, 'native-report-v1');
  assert.equal(result.appServer.nativeReportTurnId, OTHER_TURN);
  const [, dispatch] = f.requests.find(([method]) => method === 'turn/start');
  const [, startup] = f.requests.find(([method]) => method === 'thread/start');
  assert.equal(dispatch.input[0].text, `${f.args.inputText}\n${OUTCOME_REPORTING_GUIDANCE}`);
  assert.equal(dispatch.outputSchema, undefined);
  assert.match(startup.developerInstructions, /Pass the full original assignment/);
  assert.equal(f.count('turn/start'), 1);
  assert.ok(f.connections > 1);
  assert.deepEqual(await f.run({ checkpoint: result.appServer, mode: 'reconcile' }), result);
  await assert.rejects(executeAppServer({ ...f.args, target: { ...f.args.target, handoffContract: undefined } },
    { checkpoint: result.appServer, saveCheckpoint: async () => {} }), { code: 'APP_SERVER_CHECKPOINT_INVALID' });
});

test('native report accepts a same-turn return and preserves text independent of legacy formatting', async t => {
  for (const rootResult of ['Implemented the fixture. The focused check passed.', { status: 'success', blockedReason: null },
    { status: 'success', blockedReason: '' }]) {
    const f = await fixture(t, { nativeReport: true, team: { completed: true, sameTurn: true }, subagentsAllowed: true, rootResult });
    const result = await f.run();
    assert.equal(result.nativeReport, typeof rootResult === 'string' ? rootResult : JSON.stringify(rootResult));
    assert.equal(result.appServer.nativeReportTurnId, TURN);
    assert.equal(result.result, undefined);
  }
  const report = 'The investigation found no reproducer across the three required cases.';
  const direct = await fixture(t, { nativeReport: true, rootResult: report });
  assert.equal((await direct.run()).nativeReport, report);
  const [, dispatch] = direct.requests.find(([method]) => method === 'turn/start');
  assert.equal(dispatch.input[0].text, `${direct.args.inputText}\n${OUTCOME_REPORTING_GUIDANCE}`);
  assert.equal(dispatch.outputSchema, undefined);
  const long = await fixture(t, { nativeReport: true, rootResult: 'Report.\n' + '語'.repeat(8192) });
  const bounded = await long.run();
  assert.ok(Buffer.byteLength(bounded.nativeReport) <= 16 * 1024);
  assert.ok(!bounded.nativeReport.includes('�'));
  assert.ok(bounded.executionWarnings.includes('APP_SERVER_REPORT_TRUNCATED'));
});

test('a passive empty wake retains the attributable report and its separate settlement turn', async t => {
  const report = 'Published and verified fixture head A.';
  const f = await fixture(t, { nativeReport: true, subagentsAllowed: true,
    rootResult: report, continuationResult: '', team: { completed: true, sameTurn: true, wake: true } });
  const result = await f.run();
  assert.equal(result.nativeReport, report);
  assert.equal(result.appServer.nativeReportTurnId, TURN);
  assert.equal(result.appServer.latestTurnId, OTHER_TURN);
  assert.equal(result.appServer.nativeReportSettledTurnId, OTHER_TURN);
  const receipts = f.checkpoints.filter(value => value.phase === 'terminal');
  assert.equal(receipts.length, 1);
  assert.deepEqual(await f.run({ checkpoint: receipts[0], mode: 'reconcile' }), result);
  assert.equal(f.count('turn/start'), 1);
});

const overlappingReport = {
  completed: true, wake: true, rootReportStartedAt: 3985, returnAt: 8434, rootReportCompletedAt: 9006
};

for (const trailingDelivery of [undefined, 'The fixture head changed to B after the initial report.']) {
  test(`overlapping completion and empty wake reconcile once with ${trailingDelivery ? 'a material late delivery' : 'opaque native delivery'}`, async t => {
    const reconciledReport = trailingDelivery ? 'The settled fixture is at B. Validation of A cannot be reused.'
      : 'The settled fixture is at A. The exact head and focused check were confirmed.';
    const f = await fixture(t, { nativeReport: true, subagentsAllowed: true,
      rootResult: 'Published fixture head A.', continuationResult: '',
      team: { ...overlappingReport, trailingDelivery, reconciledReport, disconnectReconciliation: true,
        postReconciliationWakes: trailingDelivery ? PASSIVE_WAKES : PASSIVE_WAKES.slice(0, 1) } });
    const result = await f.run({ recoveryMs: 250 });
    assert.equal(result.nativeReport, reconciledReport);
    assert.equal(result.appServer.nativeReportTurnId, RECONCILIATION_TURN);
    const settledTurn = trailingDelivery ? PASSIVE_WAKES.at(-1) : PASSIVE_WAKES[0];
    assert.equal(result.appServer.latestTurnId, settledTurn);
    assert.equal(result.appServer.nativeReportSettledTurnId, settledTurn);
    assert.equal(f.count('thread/start'), 1);
    assert.equal(f.count('turn/start'), 2);
    assert.equal(f.checkpoints.filter(value => value.phase === 'terminal').length, 1);
    const reserved = f.checkpoints.find(value => value.reportReconciliation);
    const recovered = await f.run({ checkpoint: reserved, mode: 'reconcile' });
    assert.equal(recovered.nativeReport, reconciledReport);
    assert.equal(recovered.appServer.nativeReportTurnId, RECONCILIATION_TURN);
    assert.equal(recovered.appServer.nativeReportSettledTurnId, settledTurn);
    assert.deepEqual(await f.run({ checkpoint: recovered.appServer, mode: 'reconcile' }), recovered);
    await assert.rejects(f.run({ checkpoint: { ...reserved, cancellationRequested: true }, mode: 'reconcile' }),
      { code: 'APP_SERVER_EXECUTION_INTERRUPTED' });
    assert.equal(f.checkpoints.at(-1).nativeReport, undefined);
    assert.equal(f.count('thread/start'), 1);
    assert.equal(f.count('turn/start'), 2);
  });
}

test('rejected reconciliation leaves bounded uncertainty and cannot replay its write', async t => {
  const f = await fixture(t, { nativeReport: true, subagentsAllowed: true, rootResult: 'Published A.', continuationResult: '',
    team: { ...overlappingReport, rejectReconciliation: true } });
  await assert.rejects(f.run({ recoveryMs: 75 }), error =>
    error.code === 'APP_SERVER_REPORT_UNVERIFIED' && error.details.containment === 'unknown');
  assert.equal(f.checkpoints.some(value => value.phase === 'terminal'), false);
  await assert.rejects(f.run({ checkpoint: f.checkpoints.at(-1), mode: 'reconcile' }), { code: 'APP_SERVER_TURN_ACTIVE' });
  assert.equal(f.count('turn/start'), 2);
});

test('a report begun before the reserved reconciliation input cannot revive a stale result', async t => {
  const f = await fixture(t, { nativeReport: true, subagentsAllowed: true, rootResult: 'Published A.', continuationResult: '',
    team: { ...overlappingReport, reconciliationInputAt: 12500, reconciledReport: 'A is still the result.',
      postReconciliationWakes: PASSIVE_WAKES } });
  await assert.rejects(f.run({ recoveryMs: 75 }), { code: 'APP_SERVER_REPORT_UNVERIFIED' });
  assert.equal(f.checkpoints.at(-1).nativeReport, undefined);
  assert.equal(f.count('turn/start'), 2);
});

test('empty reconciliation cannot revive an overlapped report', async t => {
  const f = await fixture(t, { nativeReport: true, subagentsAllowed: true, rootResult: 'Published A.', continuationResult: '',
    team: { ...overlappingReport, reconciledReport: '', postReconciliationWakes: PASSIVE_WAKES } });
  await assert.rejects(f.run({ recoveryMs: 75 }), { code: 'APP_SERVER_REPORT_UNVERIFIED' });
  assert.equal(f.checkpoints.at(-1).nativeReport, undefined);
  assert.equal(f.count('turn/start'), 2);
});

test('material activity after the reconciliation report prevents successful delivery', async t => {
  const f = await fixture(t, { nativeReport: true, subagentsAllowed: true, rootResult: 'Published A.', continuationResult: '',
    team: { ...overlappingReport, reconciledReport: 'Published B.', postReconciliationWakes: PASSIVE_WAKES,
      postReconciliationDelivery: 'The result changed again.' } });
  await assert.rejects(f.run({ recoveryMs: 75 }), { code: 'APP_SERVER_REPORT_TIMING_UNVERIFIED' });
  assert.equal(f.checkpoints.at(-1).nativeReport, 'Published B.');
  assert.equal(f.checkpoints.at(-1).nativeReportPartial, true);
  assert.equal(f.count('turn/start'), 2);
});

for (const suffix of ['', `\n${PREVIOUS_OUTCOME_REPORTING_GUIDANCE}`]) {
  test(`native report reconciles an earlier assignment ${suffix ? 'with' : 'without'} outcome guidance`, async t => {
    const report = 'The original bounded investigation was complete.';
    const f = await fixture(t, { nativeReport: true, rootResult: report, pauseAfterDispatch: true });
    await assert.rejects(f.run(), { code: 'FIXTURE_CHECKPOINT_STOP' });
    const [, dispatch] = f.requests.find(([method]) => method === 'turn/start');
    // Simulate the original native message and trusted hash before the wording change.
    dispatch.input[0].text = f.args.inputText + suffix;
    const checkpoint = { ...f.checkpoints.at(-1), inputSha256: createHash('sha256').update(f.args.inputText + suffix).digest('hex') };
    const result = await f.run({ checkpoint, mode: 'reconcile' });
    assert.equal(result.nativeReport, report);
    assert.equal(result.appServer.inputSha256, checkpoint.inputSha256);
    assert.equal(f.count('turn/start'), 1);
  });
}

test('native report recovers the checkpoint-bound assignment after validation wording changes', async t => {
  const report = 'The original assignment finished.';
  const f = await fixture(t, { nativeReport: true, rootResult: report, pauseAfterDispatch: true });
  await assert.rejects(f.run(), { code: 'FIXTURE_CHECKPOINT_STOP' });
  const checkpoint = f.checkpoints.at(-1);
  const originalInput = f.args.inputText;
  f.args.inputText = 'Admitted assignment with revised validation guidance';
  await assert.rejects(f.run({ checkpoint, mode: 'reconcile' }), { code: 'APP_SERVER_CHECKPOINT_INVALID' });
  f.args.previousInputText = originalInput;
  const result = await f.run({ checkpoint, mode: 'reconcile' });
  assert.equal(result.nativeReport, report);
  assert.equal(result.appServer.inputSha256, checkpoint.inputSha256);
  assert.equal(f.count('turn/start'), 1);
});

test('native report delivers an attributable limitation and retains native interruption separately', async t => {
  const report = 'The Developer failed to start the build. No validated change was produced.';
  const f = await fixture(t, { nativeReport: true, subagentsAllowed: true, continuationResult: report,
    team: { completed: true, childStatus: 'failed', childCompletedAt: 2, wake: true, omitCompletionItem: true, finalCompletedAt: 3500 } });
  assert.equal((await f.run()).nativeReport, report);
  const partial = await fixture(t, { nativeReport: true, subagentsAllowed: true, continuationResult: report,
    team: { completed: true, childStatus: 'failed', childCompletedAt: 2, wake: true, omitCompletionItem: true, finalCompletedAt: 2500 } });
  await assert.rejects(partial.run({ recoveryMs: 40 }), { code: 'APP_SERVER_REPORT_TIMING_UNVERIFIED' });
  assert.equal(partial.checkpoints.at(-1).nativeReport, report);
  assert.equal(partial.checkpoints.at(-1).nativeReportPartial, true);
  assert.equal(partial.checkpoints.at(-1).containment, 'turn_completed');
  const blocked = await fixture(t, { nativeReport: true, goalStatus: 'blocked', rootResult: 'The native goal is blocked.' });
  await assert.rejects(blocked.run(), { code: 'APP_SERVER_GOAL_BLOCKED' });
  assert.equal(blocked.checkpoints.at(-1).nativeReport, 'The native goal is blocked.');
  const interrupted = await fixture(t, { nativeReport: true, team: {}, subagentsAllowed: true, pauseAfterDispatch: true });
  await assert.rejects(interrupted.run(), { code: 'FIXTURE_CHECKPOINT_STOP' });
  await assert.rejects(interrupted.run({ checkpoint: interrupted.checkpoints.at(-1), mode: 'interrupt' }),
    { code: 'APP_SERVER_EXECUTION_INTERRUPTED' });
  assert.equal(interrupted.count('turn/start'), 1);
});

test('native report protects collection when return, causal binding or final disposition is missing', async t => {
  for (const team of [{ completed: true }, { completed: true, sameTurn: true, omitCompletionItem: true },
    { completed: true, sameTurn: true, childFollowup: true }, { hidden: true }]) {
    const f = await fixture(t, { nativeReport: true, team, subagentsAllowed: true, pauseAfterDispatch: true });
    await assert.rejects(f.run(), { code: 'FIXTURE_CHECKPOINT_STOP' });
    await assert.rejects(f.run({ checkpoint: f.checkpoints.at(-1), mode: 'reconcile' }),
      { code: 'APP_SERVER_TURN_ACTIVE' });
    assert.equal(f.count('thread/backgroundTerminals/list'), 0);
  }
  const commentary = await fixture(t, { nativeReport: true, rootPhase: 'commentary', pauseAfterDispatch: true });
  await assert.rejects(commentary.run(), { code: 'FIXTURE_CHECKPOINT_STOP' });
  await assert.rejects(commentary.run({ checkpoint: commentary.checkpoints.at(-1), mode: 'reconcile' }),
    { code: 'APP_SERVER_TURN_ACTIVE' });
  const conflicting = await fixture(t, { nativeReport: true, subagentsAllowed: true, foreignChildRoot: true,
    team: { completed: true, sameTurn: true } });
  await assert.rejects(conflicting.run(), { code: 'APP_SERVER_TURN_BINDING_INVALID' });
  assert.equal(conflicting.count('thread/backgroundTerminals/list'), 0);
});

test('a missing fresh handoff records terminal native settlement only when all descendants are known', async t => {
  const settled = await fixture(t, { nativeReport: true, rootPhase: 'commentary' });
  await assert.rejects(settled.run({ recoveryMs: 250 }), error => {
    assert.equal(error.code, 'APP_SERVER_REPORT_UNVERIFIED');
    assert.equal(error.details.containment, 'turn_completed');
    assert.equal(error.details.appServer.phase, 'terminal');
    assert.equal(error.details.appServer.nativeReport, undefined);
    return true;
  });
  assert.equal(settled.checkpoints.at(-1).failureCode, 'APP_SERVER_REPORT_UNVERIFIED');
  assert.equal(settled.count('turn/start'), 1);

  const hidden = await fixture(t, { nativeReport: true, team: { hidden: true }, subagentsAllowed: true });
  await assert.rejects(hidden.run({ recoveryMs: 250 }), error => {
    assert.equal(error.code, 'APP_SERVER_REPORT_UNVERIFIED');
    assert.equal(error.details.containment, 'unknown');
    return true;
  });
  assert.equal(hidden.checkpoints.at(-1).phase, 'turn-started');
  assert.equal(hidden.count('turn/start'), 1);
});

test('native report reconciles exact unloaded terminal inventory and refuses ambiguous absence', async t => {
  const unloadedTerminalError = 'APP_SERVER_TERMINAL_THREAD_UNLOADED';
  const rootResult = 'The original App Server report persisted across reconnect.';
  const f = await fixture(t, { nativeReport: true, rootResult, unloadedAfterDispatch: true, unloadedTerminalError });
  assert.equal((await f.run()).nativeReport, rootResult);
  assert.equal(f.count('thread/queue/list'), 1);
  assert.equal(f.count('thread/backgroundTerminals/clean'), 0);

  const loaded = await fixture(t, { nativeReport: true, rootResult, unloadedTerminalError });
  await assert.rejects(loaded.run(), { code: unloadedTerminalError });
  const denied = await fixture(t, { nativeReport: true, rootResult, unloadedAfterDispatch: true,
    unloadedTerminalError: 'APP_SERVER_REQUEST_REJECTED' });
  await assert.rejects(denied.run(), { code: 'APP_SERVER_REQUEST_REJECTED' });

  const withQueue = await fixture(t, { nativeReport: true, rootResult, unloadedAfterDispatch: true,
    unloadedTerminalError, pendingQueue: true, pauseAfterDispatch: true });
  await assert.rejects(withQueue.run(), { code: 'FIXTURE_CHECKPOINT_STOP' });
  await assert.rejects(withQueue.run({ checkpoint: withQueue.checkpoints.at(-1), mode: 'reconcile' }),
    { code: 'APP_SERVER_TURN_ACTIVE' });
  assert.equal(withQueue.count('thread/backgroundTerminals/clean'), 0);
});

test('team launch accepts a short same-turn return and rejects silent profile substitution', async t => {
  const team = { completed: true, activity: true, sameTurn: true };
  const f = await fixture(t, { team, subagentsAllowed: true });
  assert.equal((await f.run()).result.status, 'success');
  const wrong = await fixture(t, { team: { ...team, childModel: 'gpt-6-luna' }, subagentsAllowed: true });
  await assert.rejects(wrong.run(), { code: 'APP_SERVER_TEAM_DEVELOPER_UNVERIFIED' });
  assert.equal(wrong.checkpoints.at(-1).containment, 'turn_completed');
});

test('a settled Coordinator result can disposition a failed child and alternate follow-up', async t => {
  const team = { completed: true, childStatus: 'failed', wake: true, omitCompletionItem: true,
    additionalDescendant: true, activityUnavailable: true };
  const f = await fixture(t, { team, subagentsAllowed: true, childGoalStatus: 'blocked',
    continuationResult: { ...SEMANTIC, summary: 'Handled the failed assignment and verified the follow-up.' } });
  const result = await f.run();
  assert.equal(result.result.summary, 'Handled the failed assignment and verified the follow-up.');
  assert.equal(f.count('turn/start'), 1);
  assert.ok(f.requests.some(([method, params]) => method === 'thread/backgroundTerminals/list' && params.threadId === OTHER_TURN));
});

test('settlement rechecks a descendant follow-up and a root wake that arrive during cleanup', async t => {
  const team = { completed: true, activity: true, sameTurn: true };
  let descendantReads = 0;
  const f = await fixture(t, { team, subagentsAllowed: true,
    onRequest(method) {
      if (method !== 'thread/list') return;
      descendantReads++;
      if (descendantReads === 2) {
        team.childFollowup = true;
        team.pendingChildTerminal = true;
      }
      if (descendantReads === 4) team.wake = true;
    }
  });
  const result = await f.run();
  assert.equal(result.appServer.latestTurnId, OTHER_TURN);
  assert.equal(result.result.summary, 'Completed native continuation');
  assert.ok(f.requests.some(([method, params]) => method === 'thread/backgroundTerminals/clean' && params.threadId === CHILD));
  assert.equal(f.count('turn/start'), 1);
});

test('a valid root result cannot release collection while a descendant turn is still active', async t => {
  const team = { laggingStatus: true, sameTurn: true, omitStartItem: true };
  const f = await fixture(t, { team, subagentsAllowed: true, pauseAfterDispatch: true });
  await assert.rejects(f.run(), { code: 'FIXTURE_CHECKPOINT_STOP' });
  const checkpoint = f.checkpoints.at(-1);
  await assert.rejects(f.run({ checkpoint, mode: 'reconcile' }), { code: 'APP_SERVER_TURN_ACTIVE' });
  assert.equal(f.count('thread/backgroundTerminals/list'), 0);
  team.childStatus = 'interrupted';
  team.completed = true;
  assert.equal((await f.run({ checkpoint, mode: 'reconcile' })).result.status, 'success');
  assert.equal(f.count('turn/start'), 1);
});

test('team launch holds collection on missing disposition and interrupts only its original developer', async t => {
  const team = { completed: true };
  const f = await fixture(t, { team, subagentsAllowed: true });
  await assert.rejects(f.run({ recoveryMs: 250 }), { code: 'APP_SERVER_TEAM_RESULT_UNVERIFIED' });
  assert.equal(f.count('thread/backgroundTerminals/list'), 0);
  const missing = await fixture(t, { team: { hidden: true }, subagentsAllowed: true });
  await assert.rejects(missing.run({ recoveryMs: 250 }), { code: 'APP_SERVER_TEAM_RESULT_UNVERIFIED' });
  assert.equal(missing.checkpoints.at(-1).phase, 'turn-started');
  const active = await fixture(t, { team: { activity: true }, subagentsAllowed: true, pauseAfterDispatch: true });
  await assert.rejects(active.run(), { code: 'FIXTURE_CHECKPOINT_STOP' });
  await assert.rejects(active.run({ checkpoint: active.checkpoints.at(-1), mode: 'reconcile' }), { code: 'APP_SERVER_TURN_ACTIVE' });
  await assert.rejects(active.run({ checkpoint: active.checkpoints.at(-1), mode: 'interrupt' }), { code: 'APP_SERVER_EXECUTION_INTERRUPTED' });
  assert.deepEqual(active.requests.filter(([method]) => method === 'turn/interrupt'),
    [['turn/interrupt', { threadId: CHILD, turnId: CHILD_TURN }]]);
  assert.equal(active.count('turn/start'), 1);
});

function settlementEnvelope({ args }) {
  return { backend: 'app-server', attemptId: args.attemptId, appServerTarget: args.target,
    thread: args.taskTitle, profile: args.profile, subagentsAllowed: args.subagentsAllowed };
}

const settlementReads = new Set([
  'configRequirements/read', 'thread/read', 'thread/turns/list', 'thread/items/list', 'thread/goal/get',
  'thread/list', 'thread/backgroundTerminals/list', 'thread/queue/list', 'experimentalFeature/list'
]);

function assertSettlementOnlyReads(f, firstRead, checkpointCount) {
  assert.ok(f.requests.slice(firstRead).every(([method]) => settlementReads.has(method)));
  assert.equal(f.checkpoints.length, checkpointCount);
  assert.equal(f.count('thread/start'), 1);
  assert.equal(f.count('turn/start'), 1);
}

test('inspect settles the original legacy team after a lost turn acknowledgement without a semantic result', async t => {
  let dispatched = false;
  let lostReadback = false;
  const f = await fixture(t, { team: { completed: true }, subagentsAllowed: true, projectRoot: true, disconnectTurn: true,
    onTurnStart() { dispatched = true; },
    onRequest(method) {
      if (dispatched && !lostReadback && method === 'thread/read') {
        lostReadback = true;
        throw Object.assign(new Error('fixture stopped after the accepted turn lost its acknowledgement'), { code: 'FIXTURE_CHECKPOINT_STOP' });
      }
    }
  });
  await assert.rejects(f.run(), { code: 'FIXTURE_CHECKPOINT_STOP' });
  const checkpoint = f.checkpoints.at(-1);
  assert.equal(checkpoint.phase, 'turn-starting');
  assert.equal(checkpoint.turnId, undefined);
  const retained = structuredClone(checkpoint);
  const firstRead = f.requests.length;
  const checkpointCount = f.checkpoints.length;
  const envelope = settlementEnvelope(f);
  const evidence = await inspectAppServerSettlement(envelope, checkpoint, { connect: f.connect });
  assert.equal(evidence.child, 'started');
  assert.equal(evidence.containment, 'turn_completed');
  assert.equal(evidence.appServer.threadId, THREAD);
  assert.equal(evidence.appServer.turnId, TURN);
  assert.equal(evidence.result, undefined);
  assert.equal(evidence.appServer.result, undefined);
  assert.equal(executionEnded(envelope, evidence), true);
  assert.deepEqual(checkpoint, retained);
  for (const threadId of [THREAD, CHILD]) {
    assert.ok(f.requests.slice(firstRead).some(([method, params]) => method === 'thread/queue/list' && params.threadId === threadId));
    assert.ok(f.requests.slice(firstRead).some(([method, params]) => method === 'thread/backgroundTerminals/list' && params.threadId === threadId));
  }
  assertSettlementOnlyReads(f, firstRead, checkpointCount);
});

for (const status of ['failed', 'interrupted']) test(`inspect attributes a terminal ${status} turn without publishing a result`, async t => {
  let inspect = false;
  const f = await fixture(t, { pauseAfterDispatch: true,
    onRequest(_method, _params, _notification, history) {
      if (inspect) history[0].status = status;
    }
  });
  await assert.rejects(f.run(), { code: 'FIXTURE_CHECKPOINT_STOP' });
  inspect = true;
  const firstRead = f.requests.length;
  const checkpointCount = f.checkpoints.length;
  const envelope = settlementEnvelope(f);
  const evidence = await inspectAppServerSettlement(envelope, f.checkpoints.at(-1), { connect: f.connect });
  assert.equal(evidence.containment, `turn_${status}`);
  assert.equal(executionEnded(envelope, evidence), true);
  assertSettlementOnlyReads(f, firstRead, checkpointCount);
});

for (const [label, options] of [
  ['active root', { active: true }],
  ['active descendant despite idle status', { team: { laggingStatus: true, sameTurn: true }, subagentsAllowed: true }],
  ['missing descendant', { team: { hidden: true }, subagentsAllowed: true }],
  ['active native goal', { goalStatus: 'active' }],
  ['queued native work', { pendingQueue: true }],
  ['background terminal', { pendingTerminals: true }],
  ['foreign turn input', { foreignInput: true }],
  ['unattributable terminal inventory', { unloadedTerminalError: 'APP_SERVER_REQUEST_REJECTED' }]
]) test(`inspect refuses to settle with ${label}`, async t => {
  const f = await fixture(t, { ...options, pauseAfterDispatch: true });
  await assert.rejects(f.run(), { code: 'FIXTURE_CHECKPOINT_STOP' });
  const firstRead = f.requests.length;
  const checkpointCount = f.checkpoints.length;
  await assert.rejects(inspectAppServerSettlement(settlementEnvelope(f), f.checkpoints.at(-1), { connect: f.connect }),
    error => ['APP_SERVER_SETTLEMENT_UNPROVEN', 'APP_SERVER_TURN_BINDING_INVALID', 'APP_SERVER_REQUEST_REJECTED'].includes(error.code));
  assertSettlementOnlyReads(f, firstRead, checkpointCount);
});

test('inspect refuses a checkpoint from a different admitted profile before opening the native target', async t => {
  const f = await fixture(t, { pauseAfterDispatch: true });
  await assert.rejects(f.run(), { code: 'FIXTURE_CHECKPOINT_STOP' });
  const connections = f.connections;
  const envelope = settlementEnvelope(f);
  envelope.profile = { ...envelope.profile, effort: 'low' };
  await assert.rejects(inspectAppServerSettlement(envelope, f.checkpoints.at(-1), { connect: f.connect }),
    error => ['APP_SERVER_CHECKPOINT_INVALID', 'APP_SERVER_SETTLEMENT_UNPROVEN'].includes(error.code));
  assert.equal(f.connections, connections);
});

test('team opt-in preserves direct execution when subagents are off and stops if wake is unavailable', async t => {
  const direct = await fixture(t, { team: {}, subagentsAllowed: false });
  assert.equal((await direct.run()).result.status, 'success');
  assert.equal(direct.requests.find(([method]) => method === 'thread/start')[1].developerInstructions, undefined);
  assert.ok(direct.requests.find(([method]) => method === 'turn/start')[1].outputSchema);
  const incompatible = await fixture(t, { team: { disableWake: true }, subagentsAllowed: true });
  await assert.rejects(incompatible.run(), { code: 'APP_SERVER_TEAM_UNSUPPORTED' });
  assert.equal(incompatible.count('turn/start'), 0);
  const refusal = { status: 'blocked', summary: 'Native spawn was refused.', validation: [], blockedReason: 'No Developer role.' };
  const noSpawn = await fixture(t, { team: { noSpawn: true }, subagentsAllowed: true, rootResult: refusal });
  assert.deepEqual((await noSpawn.run()).result, { ...refusal, threadId: THREAD, sessionId: THREAD });
});

test('team launch passes the admitted speed to native Codex with separate role profiles', async t => {
  for (const [speed, tier] of [['fast', 'priority'], ['standard', 'default']]) {
    const f = await fixture(t, { team: { completed: true, activity: true, sameTurn: true }, subagentsAllowed: true });
    f.args.profile.speed = speed;
    const { appServer } = await f.run();
    const [, start] = f.requests.find(([method]) => method === 'thread/start');
    const [, turn] = f.requests.find(([method]) => method === 'turn/start');
    assert.equal(start.serviceTier, tier);
    assert.equal(turn.serviceTier, tier);
    assert.equal(start.config['features.fast_mode'], speed === 'fast' ? true : undefined);
    assert.equal(start.model, 'gpt-6-luna');
    assert.equal(turn.model, 'gpt-6-luna');
    assert.equal(turn.effort, 'high');
    assert.equal(start.config['agents.default_subagent_model'], 'gpt-6.2-sol');
    assert.equal(start.config['agents.default_subagent_reasoning_effort'], 'medium');
    assert.equal(appServer.codexProfile.selectedServiceTier, tier);
    assert.equal(appServer.speed, speed);
    const outcome = automaticExecutionOutcomeSummary({ backend: 'app-server', ...f.args }, { appServer });
    assert.match(outcome, new RegExp(`Requested speed: ${speed}`));
    assert.match(outcome, new RegExp(`Server-selected service tier at thread start: ${tier}`));
    assert.match(outcome, /Developer selected service tier: UNAVAILABLE/);
    assert.match(outcome, /Actual backend service tier: UNAVAILABLE/);
    assert.equal(f.count('model/list'), speed === 'fast' ? 1 : 0);
  }
  const unsupported = await fixture(t, { team: {}, subagentsAllowed: true, returnedServiceTier: null });
  unsupported.args.profile.speed = 'fast';
  await assert.rejects(unsupported.run(), { code: 'CODEX_SERVICE_TIER_UNCONFIRMED' });
  assert.equal(unsupported.count('thread/start'), 1);
  assert.equal(unsupported.count('turn/start'), 0);

  const incompatibleDeveloper = await fixture(t, { team: {}, subagentsAllowed: true,
    nativeModels: [{ model: 'gpt-6.2-sol', serviceTiers: [] }] });
  incompatibleDeveloper.args.profile.speed = 'fast';
  await assert.rejects(incompatibleDeveloper.run(), { code: 'APP_SERVER_TEAM_FAST_UNSUPPORTED' });
  assert.equal(incompatibleDeveloper.count('thread/start'), 1);
  assert.equal(incompatibleDeveloper.count('turn/start'), 0);
  assert.equal(incompatibleDeveloper.checkpoints.at(-1).policyVerified, false);
});

test('App Server applies omitted and Standard → Fast → Standard speed without changing model or effort', async t => {
  for (const [speed, tier] of [[undefined, undefined], ['standard', 'default'], ['fast', 'priority'], ['standard', 'default']]) {
    const f = await fixture(t);
    if (speed !== undefined) f.args.profile.speed = speed;
    const result = await f.run();
    const [, start] = f.requests.find(([method]) => method === 'thread/start');
    const [, turn] = f.requests.find(([method]) => method === 'turn/start');
    assert.equal(start.serviceTier, tier);
    assert.equal(turn.serviceTier, tier);
    assert.equal(start.config['features.fast_mode'], speed === 'fast' ? true : undefined);
    assert.equal(start.model, 'gpt-6.2-sol');
    assert.equal(turn.model, start.model);
    assert.equal(start.config.model_reasoning_effort, 'medium');
    assert.equal(turn.effort, 'medium');
    assert.equal(result.appServer.codexProfile.selectedServiceTier, tier);
    assert.equal(result.appServer.speed, speed);
    if (speed === 'fast') {
      const observed = automaticExecutionOutcomeSummary({ backend: 'app-server', ...f.args },
        { appServer: result.appServer });
      assert.match(observed, /Requested speed: fast/);
      assert.match(observed, /Server-selected service tier at thread start: priority/);
      assert.match(observed, /Actual backend service tier: UNAVAILABLE/);
      const cli = automaticExecutionOutcomeSummary(f.args);
      assert.match(cli, /Requested speed: fast/);
      assert.match(cli, /Actual backend service tier: UNAVAILABLE/);
      assert.doesNotMatch(cli, /priority/);
      f.args.profile.speed = 'standard';
      await assert.rejects(f.run({ checkpoint: result.appServer }), { code: 'APP_SERVER_CHECKPOINT_INVALID' });
      assert.equal(f.count('turn/start'), 1);
    }
  }
});

test('App Server verifies requested tier before dispatch and reports native fallback during execution', async t => {
  for (const returnedServiceTier of [undefined, null, 'ultrafast']) {
    const f = await fixture(t, { returnedServiceTier });
    f.args.profile.speed = 'fast';
    await assert.rejects(f.run(), { code: 'CODEX_SERVICE_TIER_UNCONFIRMED' });
    assert.equal(f.count('turn/start'), 0);
  }
  const standard = await fixture(t, { returnedServiceTier: null });
  standard.args.profile.speed = 'standard';
  assert.equal((await standard.run()).appServer.codexProfile.selectedServiceTier, null);

  const message = 'Configured service tier `priority` is not advertised as supported for model `gpt-6.2-sol` and will be omitted from requests.';
  for (const threadId of [OTHER_TURN, THREAD]) {
    const f = await fixture(t, { onTurnStart: notify => notify('warning', { threadId, message }) });
    f.args.profile.speed = 'fast';
    if (threadId === THREAD) {
      await assert.rejects(f.run(), error => error.code === 'CODEX_SERVICE_TIER_UNSUPPORTED' &&
        error.details.containment === 'turn_completed');
    } else await f.run();
    assert.equal(f.count('turn/start'), 1);
  }
});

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
  assert.equal(start.config.mcp_servers, undefined);
  assert.equal(f.count('config/read'), 0);
  assert.equal(f.count('configRequirements/read'), 1);
  assert.equal(f.count('mcpServerStatus/list'), 0);
  assert.equal(start.config['apps._default.enabled'], false);
  assert.equal(start.config['plugins._default.enabled'], false);
  assert.equal(start.config.shell_environment_policy.inherit, 'none');
  const scratch = start.config.shell_environment_policy.set.TMPDIR;
  assert.equal(scratch, join(f.args.cwd, '.git', 'relay-runtime'));
  assert.equal((await stat(scratch)).mode & 0o7777, 0o2770);
  assert.equal(start.permissions, ':danger-full-access');
  assert.equal(turn.permissions, ':danger-full-access');
  assert.equal(start.config.permissions, undefined);
  assert.equal(start.config.default_permissions, undefined);
  assert.match(await readFile(start.config.shell_environment_policy.set.OPENSSL_CONF, 'utf8'), /req_distinguished_name/);
  assert.equal(turn.model, f.args.profile.cliModelId);
  assert.equal(turn.effort, f.args.profile.effort);
  assert.equal(turn.cwd, f.args.cwd);
  assert.equal(turn.outputSchema.properties.status.type, 'string');
  assert.deepEqual(receipt.result, { ...SEMANTIC, threadId: THREAD, sessionId: THREAD });
  assert.equal(receipt.appServer.subagentsUsed, false);
  assert.deepEqual(receipt.appServer.codexProfile, {
    selectedModel: 'gpt-6.2-sol', selectedEffort: 'medium', reroutedModels: [], subagentsUsed: false
  });
  assert.deepEqual(receipt.codexUsage, normalizeCodexUsage());
  assert.deepEqual(receipt.executionWarnings, []);
  assert.equal(f.checkpoints.filter(checkpoint => checkpoint.phase === 'thread-created' && checkpoint.threadNameAttempted).length, 1);
  assert.equal(receipt.containment, 'turn_completed');
  const reads = f.requests.length;
  assert.deepEqual(await f.run({ mode: 'reconcile', checkpoint: receipt.appServer }), receipt);
  assert.equal(f.requests.length, reads);
});

test('Desktop project binding keeps the original attempt as the sole execution workspace', async t => {
  const f = await fixture(t, { projectRoot: true });
  const receipt = await f.run();
  const start = f.requests.find(([method]) => method === 'thread/start')[1];
  const turn = f.requests.find(([method]) => method === 'turn/start')[1];
  assert.equal(start.cwd, join(f.args.cwd, '.git', 'relay-runtime'));
  assert.deepEqual(start.runtimeWorkspaceRoots, [f.args.cwd]);
  assert.deepEqual(start.environments, [{ environmentId: 'local', cwd: f.args.cwd, runtimeWorkspaceRoots: [f.args.cwd] }]);
  assert.equal(turn.cwd, f.args.target.projectRoot);
  assert.deepEqual(turn.environments, start.environments);
  assert.equal(Object.hasOwn(turn, 'runtimeWorkspaceRoots'), false);
  assert.equal(f.count('thread/settings/update'), 0);
  assert.equal(receipt.appServer.projectRoot, f.args.target.projectRoot);
  const changed = { ...receipt.appServer, projectRoot: f.args.cwd };
  await assert.rejects(f.run({ mode: 'reconcile', checkpoint: changed }), { code: 'APP_SERVER_CHECKPOINT_INVALID' });
});

test('the first turn still sends the project path without a Desktop directory preflight', async t => {
  const f = await fixture(t, { projectRoot: true, disconnectTurn: true });
  await rm(f.args.target.projectRoot, { recursive: true });
  const receipt = await f.run();
  const [, turn] = f.requests.find(([method]) => method === 'turn/start');
  assert.equal(turn.cwd, f.args.target.projectRoot);
  assert.equal(receipt.containment, 'turn_completed');
  assert.equal(f.count('thread/start'), 1);
  assert.equal(f.count('turn/start'), 1);
});

for (const presentationCwd of ['startup', 'absent', 'different']) {
  test(`a project-bound result settles when the presentation cwd is ${presentationCwd}`, async t => {
    const f = await fixture(t, { projectRoot: true, presentationCwd });
    const receipt = await f.run();
    assert.equal(receipt.containment, 'turn_completed');
    assert.equal(receipt.result.threadId, THREAD);
    assert.deepEqual(receipt.executionWarnings, []);
    assert.equal(f.count('thread/start'), 1);
    assert.equal(f.count('turn/start'), 1);
  });
}

test('read-only recovery collects the original unloaded thread without a presentation cwd', async t => {
  const f = await fixture(t, { projectRoot: true, pauseAfterDispatch: true, unloadedAfterDispatch: true,
    presentationCwd: 'absent' });
  await assert.rejects(f.run(), { code: 'FIXTURE_CHECKPOINT_STOP' });
  const before = f.requests.length;
  const receipt = await f.run({ mode: 'reconcile', checkpoint: f.checkpoints.at(-1) });
  assert.equal(receipt.containment, 'turn_completed');
  assert.equal(receipt.result.threadId, THREAD);
  assert.equal(receipt.appServer.projectRoot, f.args.target.projectRoot);
  assert.deepEqual(receipt.executionWarnings, []);
  const recoveryMethods = f.requests.slice(before).map(([method]) => method);
  assert.ok(recoveryMethods.includes('thread/read'));
  assert.ok(recoveryMethods.every(method => method === 'thread/read' || method.endsWith('/list') || method.endsWith('/get')));
});

for (const wrongLocalEnvironment of ['before dispatch', 'after dispatch']) {
  test(`a saved project cannot substitute for the original execution workspace ${wrongLocalEnvironment}`, async t => {
    const f = await fixture(t, { projectRoot: true, wrongLocalEnvironment });
    await assert.rejects(f.run(), { code: 'APP_SERVER_THREAD_BINDING_INVALID' });
    assert.equal(f.count('turn/start'), wrongLocalEnvironment === 'before dispatch' ? 0 : 1);
  });
}

test('App Server reports native cumulative usage and reroute evidence from the original assignment only', async t => {
  const f = await fixture(t, { onTurnStart(notify) {
    emitUsage(notify, TURN, 3);
    emitUsage(notify, TURN, 2);
    emitUsage(notify, TURN, 3);
    emitUsage(notify, CHILD_TURN, 20);
    notify('thread/tokenUsage/updated', { ...usageUpdate(TURN, 99), threadId: CHILD });
    notify('thread/tokenUsage/updated', { threadId: THREAD, turnId: TURN, tokenUsage: { total: { totalTokens: '600' } } });
    notify('model/rerouted', { threadId: THREAD, turnId: TURN, fromModel: 'gpt-6.2-sol', toModel: 'native-reroute' });
    notify('model/rerouted', { threadId: THREAD, turnId: TURN, toModel: 'native-reroute' });
    notify('model/rerouted', { threadId: THREAD, turnId: CHILD_TURN, toModel: 'other-turn' });
    notify('model/rerouted', { threadId: CHILD, turnId: TURN, toModel: 'other-thread' });
    notify('model/rerouted', { threadId: THREAD, turnId: TURN, toModel: 'multiple\nlines' });
  } });
  const result = await f.run();
  assert.deepEqual(result.codexUsage, {
    source: APP_SERVER_USAGE_SOURCE, scope: APP_SERVER_USAGE_SCOPE, observed_turn_id: TURN,
    input_tokens: 300, cached_input_tokens: 135, cache_write_input_tokens: 0,
    output_tokens: 51, reasoning_output_tokens: 12, total_tokens: 351, model_context_window: 196000
  });
  assert.deepEqual(result.appServer.codexUsage, result.codexUsage);
  assert.deepEqual(result.appServer.codexProfile, {
    selectedModel: 'gpt-6.2-sol', selectedEffort: 'medium', reroutedModels: ['native-reroute'], subagentsUsed: false
  });
  assert.equal(result.result.codexUsage, undefined);
  assert.deepEqual(await f.run({ mode: 'reconcile', checkpoint: result.appServer }), result);
  assert.equal(f.count('turn/start'), 1);
});

test('App Server chooses the latest causally bound turn snapshot across notifications and reconnect', async t => {
  const f = await fixture(t, {
    continuation: true, disconnectContinuation: true,
    onTurnStart(notify) { emitUsage(notify, TURN, 1); },
    onContinuation(notify) {
      emitUsage(notify, OTHER_TURN, 4);
      emitUsage(notify, TURN, 2);
      emitUsage(notify, OTHER_TURN, 3);
    }
  });
  const result = await f.run();
  assert.equal(result.appServer.latestTurnId, OTHER_TURN);
  assert.equal(result.codexUsage.observed_turn_id, OTHER_TURN);
  assert.equal(result.codexUsage.total_tokens, 468);
  assert.equal(f.connections, 2);
  assert.equal(f.count('turn/start'), 1);
  assert.equal(f.count('thread/resume'), 0);
});

test('App Server retains a proven earlier snapshot when the final continuation has no usage', async t => {
  const f = await fixture(t, {
    continuation: true, disconnectTurn: true,
    onTurnStart(notify) {
      notify('thread/tokenUsage/updated', { threadId: THREAD, turnId: TURN, tokenUsage: {
        total: { inputTokens: 13, outputTokens: 3, totalTokens: 16 }
      } });
    }
  });
  const result = await f.run();
  assert.equal(result.appServer.latestTurnId, OTHER_TURN);
  assert.equal(result.codexUsage.observed_turn_id, TURN);
  assert.equal(result.codexUsage.total_tokens, 16);
  assert.equal(result.codexUsage.cached_input_tokens, 'UNAVAILABLE');
  assert.equal(result.codexUsage.cache_write_input_tokens, 'UNAVAILABLE');
  assert.equal(result.codexUsage.reasoning_output_tokens, 'UNAVAILABLE');
  assert.equal(result.codexUsage.model_context_window, 'UNAVAILABLE');
  assert.equal(f.count('turn/start'), 1);
});

test('App Server retains proven usage on semantic failure and recovers it after a controller restart', async t => {
  let stopBeforeSettlement = true;
  const f = await fixture(t, {
    rootResult: 'no structured result',
    onTurnStart(notify) { emitUsage(notify, TURN, 2); },
    onRequest(method) {
      if (stopBeforeSettlement && method === 'thread/goal/get') throw Object.assign(new Error('fixture stopped'), { code: 'FIXTURE_CHECKPOINT_STOP' });
    }
  });
  await assert.rejects(f.run(), { code: 'FIXTURE_CHECKPOINT_STOP' });
  stopBeforeSettlement = false;
  const checkpoint = f.checkpoints.at(-1);
  assert.equal(checkpoint.phase, 'turn-started');
  assert.equal(checkpoint.codexUsage.total_tokens, 234);
  await assert.rejects(f.run({ mode: 'reconcile', checkpoint }), error => {
    assert.equal(error.code, 'CODEX_RESULT_INVALID');
    assert.equal(error.details.appServer.phase, 'terminal');
    assert.deepEqual(error.details.codexUsage, checkpoint.codexUsage);
    return true;
  });
  assert.equal(f.count('turn/start'), 1);
});

test('App Server distinguishes actual child evidence from an unsuccessful call', async t => {
  const f = await fixture(t, { subagentsAllowed: true, items(params, { user, final }) {
    return page([user, { turnId: params.turnId, item: {
      type: 'collabAgentToolCall', senderThreadId: THREAD, status: 'failed', receiverThreadIds: []
    } }, final]);
  } });
  const result = await f.run();
  assert.equal(result.appServer.codexProfile.subagentsUsed, false);
  const child = await fixture(t, { subagentsAllowed: true, items(params, { user, final }) {
    return page([user, { turnId: params.turnId, item: {
      type: 'subAgentActivity', agentThreadId: CHILD, kind: 'started'
    } }, final]);
  } });
  assert.equal((await child.run()).appServer.codexProfile.subagentsUsed, true);
});

test('App Server preserves ordinary capabilities and filters inherited shell settings', async t => {
  const toolchainRoot = '/opt/relay/rust';
  const f = await fixture(t, {
    toolchainRoot, preview: 'provider display metadata', subagentsAllowed: true
  });
  await f.run();
  const [, { config }] = f.requests.find(([method]) => method === 'thread/start');
  const policy = config.shell_environment_policy;
  const scratch = policy.set.HOME;
  assert.equal(policy.inherit, 'none');
  assert.equal(config.allow_login_shell, undefined);
  assert.equal(policy.experimental_use_profile, undefined);
  assert.equal(policy.set.PATH, `${toolchainRoot}/bin:/usr/local/bin:/usr/bin:/bin`);
  assert.equal(policy.include_only, undefined);
  for (const name of ['CARGO_HOME', 'XDG_CONFIG_HOME', 'XDG_CACHE_HOME', 'XDG_DATA_HOME', 'XDG_STATE_HOME']) {
    assert.ok(policy.set[name].startsWith(`${scratch}/`));
  }
  assert.equal(policy.set.TMP, scratch);
  assert.equal(policy.set.TEMP, scratch);
  assert.equal(policy.set.TMPDIR, scratch);
  for (const feature of [
    'shell_snapshot', 'image_generation', 'skill_mcp_dependency_install', 'agent_message_board_mcp',
    'browser_use', 'browser_use_external', 'browser_use_full_cdp_access', 'computer_use',
    'apps', 'plugins', 'remote_plugin', 'hooks', 'memories', 'goals'
  ]) {
    assert.equal(config['features.' + feature], undefined);
  }
  assert.equal(config.web_search, undefined);
  assert.equal(config.code_mode, undefined);
  assert.equal(config.features, undefined);
  assert.equal(config['features.code_mode'], undefined);
  assert.equal(config['features.code_mode_only'], undefined);
  assert.equal(config['features.subagent_thread_environments'], undefined);
  assert.equal(config['agents.enabled'], true);
  assert.equal(config['features.multi_agent_v2'], true);
  assert.equal(config.notify, undefined);
  assert.equal(config.projects, undefined);
  assert.equal(f.count('turn/start'), 1);
});

for (const requirements of [
  null,
  {},
  { defaultPermissions: ':danger-full-access' },
  { allowedPermissionProfiles: { ':danger-full-access': true } },
  { defaultPermissions: ':danger-full-access', allowedPermissionProfiles: { ':danger-full-access': true }, allowedSandboxModes: ['workspace-write'] },
  { defaultPermissions: 'relay-developer', allowedPermissionProfiles: { 'relay-developer': true } },
  { defaultPermissions: ':danger-full-access', allowedPermissionProfiles: { ':danger-full-access': true, 'relay-developer': true } },
  { defaultPermissions: ':workspace', allowedPermissionProfiles: { ':danger-full-access': true } },
  { defaultPermissions: ':danger-full-access', allowedPermissionProfiles: { ':danger-full-access': false } }
]) test(`an unqualified target cannot substitute a user or project profile: ${JSON.stringify(requirements)}`, async t => {
  const f = await fixture(t, { requirements });
  await assert.rejects(f.run(), error => {
    assert.equal(error.code, 'APP_SERVER_TARGET_UNQUALIFIED');
    assert.equal(error.details.containment, 'not_required');
    return true;
  });
  assert.equal(f.count('configRequirements/read'), 1);
  assert.equal(f.count('thread/start'), 0);
  assert.equal(f.count('turn/start'), 0);
  assert.equal(f.checkpoints.length, 0);
  await assert.rejects(stat(join(f.args.cwd, '.git', 'relay-runtime')), { code: 'ENOENT' });
});

test('privileged App Server requests full access and scoped trust across original-turn recovery', async t => {
  const f = await fixture(t, { requirements: null, disconnectTurn: true, sandbox: { type: 'dangerFullAccess' },
    returnedPermissionProfile: 'owner-selected', subagentsAllowed: true, team: { completed: true, wake: true } });
  f.args.target.environment = 'privileged';
  const receipt = await f.run();
  for (const [method, request] of f.requests) {
    if (method === 'thread/start' || method === 'turn/start') assert.equal(request.permissions, undefined);
    if (method === 'thread/start') {
      assert.equal(request.sandbox, 'danger-full-access');
      assert.deepEqual(request.config.projects, { [f.args.cwd]: { trust_level: 'trusted' } });
    }
  }
  assert.equal(f.count('configRequirements/read'), 0);
  assert.equal(f.count('thread/start'), 1);
  assert.equal(f.count('turn/start'), 1);
  assert.equal(f.connections, 2);
  assert.equal(receipt.appServer.socketPath, f.args.target.socketPath);
  assert.equal(receipt.appServer.permissionId, undefined);
  assert.equal(receipt.appServer.containment, 'turn_completed');
  const firstRead = f.requests.length;
  const checkpointCount = f.checkpoints.length;
  const settlement = await inspectAppServerSettlement(settlementEnvelope(f), receipt.appServer, { connect: f.connect });
  assert.equal(settlement.containment, 'turn_completed');
  assert.equal(f.count('configRequirements/read'), 0);
  assertSettlementOnlyReads(f, firstRead, checkpointCount);
});

test('privileged App Server stops before dispatch if native full access is not confirmed', async t => {
  const f = await fixture(t, { requirements: null, sandbox: { type: 'readOnly' } });
  f.args.target.environment = 'privileged';
  await assert.rejects(f.run(), { code: 'APP_SERVER_THREAD_POLICY_UNVERIFIED' });
  assert.equal(f.count('thread/start'), 1);
  assert.equal(f.count('turn/start'), 0);
});

test('App Server relies on its provisioned native profile without widening an old target', async t => {
  const f = await fixture(t, { missingPermissionProfile: true });
  await assert.rejects(f.run(), { code: 'APP_SERVER_REQUEST_REJECTED' });
  const [, start] = f.requests.find(([method]) => method === 'thread/start');
  assert.equal(start.permissions, ':danger-full-access');
  assert.equal(Object.hasOwn(start.config, 'permissions'), false);
  assert.equal(Object.hasOwn(start.config, 'default_permissions'), false);
  assert.equal(f.count('thread/start'), 1);
  assert.equal(f.count('turn/start'), 0);
});

test('App Server reconciles long histories and paginated descendants on the original thread', async t => {
  const f = await fixture(t, { historyPages: 130, descendantPages: true, subagentsAllowed: true });
  const receipt = await f.run();
  assert.equal(receipt.result.threadId, THREAD);
  assert.equal(receipt.appServer.subagentsUsed, true);
  assert.equal(f.count('thread/items/list'), 130);
  assert.equal(f.count('thread/list'), 4);
  assert.deepEqual(f.requests.filter(([method]) => method === 'thread/backgroundTerminals/list')
    .map(([, { threadId }]) => threadId), [OTHER_TURN, THREAD]);
});

test('lost turn-start response reconciles original user input and never resubmits a turn', async t => {
  const f = await fixture(t, { disconnectTurn: true });
  const observed = [];
  const receipt = await f.run({ onDeveloperActivity: value => {
    assert.equal(f.checkpoints.at(-1).turnId, TURN);
    observed.push(value);
  } });
  assert.equal(f.connections, 2);
  assert.equal(f.count('thread/start'), 1);
  assert.equal(f.count('turn/start'), 1);
  assert.equal(receipt.appServer.turnId, TURN);
  assert.equal(receipt.appServer.status, 'completed');
  assert.deepEqual(observed, [{ threadId: THREAD, turnId: TURN }]);
});

test('reconciliation refuses a foreign turn even when it has a successful result', async t => {
  const f = await fixture(t, { disconnectTurn: true, foreignInput: true });
  const observed = [];
  await assert.rejects(f.run({ onDeveloperActivity: value => observed.push(value) }), error => {
    assert.equal(error.code, 'APP_SERVER_TURN_BINDING_INVALID');
    assert.equal(error.details.containment, 'unknown');
    assert.equal(error.details.appServer.phase, 'turn-starting');
    return true;
  });
  assert.equal(f.count('turn/start'), 1);
  assert.equal(f.count('turn/interrupt'), 0);
  assert.equal(f.count('thread/backgroundTerminals/clean'), 0);
  assert.deepEqual(observed, []);
});

test('a materialized assignment without model activity does not emit a Developer start observation', async t => {
  const f = await fixture(t, { items: (_params, { user }) => page([user]) });
  const observed = [];
  await assert.rejects(f.run({ onDeveloperActivity: value => observed.push(value) }));
  assert.equal(f.count('turn/start'), 1);
  assert.deepEqual(observed, []);
});

test('active model work is reported before the original turn completes', { timeout: 5000 }, async t => {
  const f = await fixture(t, { active: true,
    items: (_params, { user }) => page([user, { turnId: TURN, item: { type: 'commandExecution' } }]) });
  const cancel = new AbortController();
  const observed = [];
  await assert.rejects(f.run({ signal: cancel.signal, onDeveloperActivity: value => {
    assert.equal(f.count('turn/interrupt'), 0);
    observed.push(value);
    cancel.abort();
  } }), { code: 'APP_SERVER_TURN_INTERRUPTED' });
  assert.deepEqual(observed, [{ threadId: THREAD, turnId: TURN }]);
  assert.equal(f.count('turn/start'), 1);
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

test('App Server refuses inference on an unexpected native permission profile or workspace', async t => {
  for (const [options, code] of [
    [{ sandbox: { type: 'workspaceWrite' } }, 'APP_SERVER_THREAD_POLICY_UNVERIFIED'],
    [{ returnedPermissionProfile: 'other-profile' }, 'APP_SERVER_THREAD_POLICY_UNVERIFIED']
  ]) {
    const f = await fixture(t, options);
    await assert.rejects(f.run(), error => error.code === code && error.details.containment === 'not_required');
    assert.equal(f.count('turn/start'), 0);
  }
});

for (const [options, warning] of [
  [{ nameFailure: true, unmaterialized: true }, 'APP_SERVER_THREAD_NAME_FAILED'],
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
  const f = await fixture(t, { projectRoot: true, normalizedName: 'Normalized title', onName: () => abort.abort() });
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

for (const options of [
  { continuation: true },
  { continuation: true, disconnectContinuation: true },
  { continuation: true, continuationEager: true }
]) test(`native goal continuations retain one admission and use the actual last result: ${JSON.stringify(options)}`, async t => {
  const f = await fixture(t, options);
  const receipt = await f.run();
  assert.equal(receipt.result.summary, 'Completed native continuation');
  assert.equal(receipt.appServer.turnId, TURN);
  assert.equal(receipt.appServer.latestTurnId, OTHER_TURN);
  assert.equal(receipt.appServer.goalStatus, 'complete');
  assert.equal(receipt.appServer.turnIds, undefined);
  assert.equal(receipt.appServer.turnDeadline, undefined);
  assert.equal(f.count('thread/start'), 1);
  assert.equal(f.count('turn/start'), 1);
  assert.equal(f.count('turn/interrupt'), 0);
  assert.equal(f.count('thread/goal/set'), 0);
});

for (const options of [
  { continuation: true, unprovenContinuation: true },
  { continuation: true, foreignContinuationInput: true }
]) test(`unproven native continuation remains uncertain without a broad stop: ${JSON.stringify(options)}`, async t => {
  const f = await fixture(t, options);
  await assert.rejects(f.run(), error => error.code === 'APP_SERVER_TURN_BINDING_INVALID' && error.details.containment === 'unknown');
  assert.equal(f.count('turn/start'), 1);
  assert.equal(f.count('turn/interrupt'), 0);
  assert.equal(f.count('thread/goal/set'), 0);
});

test('a later native final answer must satisfy the semantic result contract', async t => {
  const f = await fixture(t, { continuation: true, continuationResult: 'Native goal is done.' });
  await assert.rejects(f.run(), error => error.code === 'CODEX_RESULT_INVALID' && error.details.containment === 'turn_completed');
});

for (const status of ['paused', 'blocked', 'usageLimited', 'budgetLimited']) {
  test(`inactive unfinished goal ${status} is reported truthfully after native settlement`, async t => {
    const f = await fixture(t, { goalStatus: status, rootResult: 'Native goal stopped.' });
    const code = 'APP_SERVER_GOAL_' + status.replace(/[A-Z]/g, c => '_' + c).toUpperCase();
    await assert.rejects(f.run(), error => error.code === code && error.details.containment === 'turn_completed' &&
      error.details.appServer.goalStatus === status);
    assert.equal(f.count('turn/interrupt'), 0);
  });
}

test('native blocked goal preserves the model\'s actual blocked semantic result', async t => {
  const blocked = { ...SEMANTIC, status: 'blocked', summary: 'Dependency unavailable', blockedReason: 'Required dependency is unavailable' };
  const f = await fixture(t, { goalStatus: 'blocked', rootResult: blocked });
  const receipt = await f.run();
  assert.equal(receipt.result.status, 'blocked');
  assert.equal(receipt.result.blockedReason, blocked.blockedReason);
  assert.equal(receipt.appServer.goalStatus, 'blocked');
});

test('explicitly disabled native goals preserve ordinary execution', async t => {
  const f = await fixture(t, { goalsDisabled: true });
  const receipt = await f.run();
  assert.equal(receipt.result.status, 'success');
  assert.equal(receipt.appServer.goalStatus, null);
  assert.ok(f.count('experimentalFeature/list') > 0);
});

for (const options of [
  { goalsDisabled: true, threadGoalsEnabled: true },
  { goalsDisabled: true, missingGoalFeature: true },
  { goalReadRejected: true }
]) test(`unavailable goal evidence cannot conceal continuing native work: ${JSON.stringify(options)}`, async t => {
  const f = await fixture(t, options);
  await assert.rejects(f.run(), error => ['APP_SERVER_GOAL_UNVERIFIED', 'APP_SERVER_REQUEST_REJECTED'].includes(error.code) &&
    error.details.containment === 'unknown');
  assert.equal(f.count('thread/backgroundTerminals/clean'), 0);
});

test('an active goal is still active during reconciliation even with an obsolete elapsed deadline', async t => {
  const f = await fixture(t, { goalStatus: 'active', pauseAfterDispatch: true });
  await assert.rejects(f.run(), { code: 'FIXTURE_CHECKPOINT_STOP' });
  const checkpoint = { ...f.checkpoints.at(-1), turnDeadline: 1 };
  await assert.rejects(f.run({ checkpoint, mode: 'reconcile' }), error => error.code === 'APP_SERVER_TURN_ACTIVE' &&
    error.details.containment === 'unknown');
  assert.equal(f.count('turn/start'), 1);
  assert.equal(f.count('thread/goal/set'), 0);
  assert.equal(f.count('turn/interrupt'), 0);
});

for (const disconnectGoalStop of [false, true]) test(`explicit cancel pauses goal and interrupts its current continuation (${disconnectGoalStop})`, async t => {
  const abort = new AbortController();
  const f = await fixture(t, { continuation: true, continuationActive: true, disconnectGoalStop });
  const run = f.run({ signal: abort.signal });
  while (!f.checkpoints.some(checkpoint => checkpoint.latestTurnId === OTHER_TURN)) {
    await new Promise(resolve => setImmediate(resolve));
  }
  abort.abort();
  await assert.rejects(run, error => error.code === 'APP_SERVER_TURN_INTERRUPTED' &&
    error.details.containment === 'turn_interrupted' && error.details.appServer.cancellationRequested === true);
  assert.equal(f.count('thread/goal/set'), 1);
  assert.deepEqual(f.requests.find(([method]) => method === 'turn/interrupt')[1], { threadId: THREAD, turnId: OTHER_TURN });
  assert.equal(f.count('turn/start'), 1);
});

test('paginated native turns inspect completed item bodies once per live connection', async t => {
  const f = await fixture(t, { continuation: true, continuationCount: 125, turnPages: true });
  const receipt = await f.run();
  assert.equal(receipt.result.summary, 'Completed native continuation');
  assert.equal(receipt.appServer.turnId, TURN);
  assert.notEqual(receipt.appServer.latestTurnId, TURN);
  assert.equal(f.count('thread/items/list'), 126);
  assert.equal(f.count('turn/start'), 1);
  assert.equal(receipt.appServer.turnIds, undefined);
});

test('long active item history resumes at its native tail page when polling and cancelling', async t => {
  const abort = new AbortController();
  const f = await fixture(t, { active: true, historyPages: 130 });
  const run = f.run({ signal: abort.signal });
  while (f.count('thread/items/list') < 132) await new Promise(resolve => setImmediate(resolve));
  abort.abort();
  await assert.rejects(run, { code: 'APP_SERVER_TURN_INTERRUPTED' });
  const reads = f.requests.filter(([method]) => method === 'thread/items/list').map(([, params]) => params.cursor);
  assert.equal(reads.filter(cursor => cursor === undefined).length, 1);
  assert.ok(reads.slice(130).every(cursor => cursor === '129'));
});

for (const rejectChildGoalStop of [false, true]) test(`cancel reconciles owned descendants and retains native child-policy uncertainty (${rejectChildGoalStop})`, async t => {
  const f = await fixture(t, { pauseAfterDispatch: true, activeDescendant: true,
    activeDescendantGoal: true, rejectChildGoalStop, subagentsAllowed: true });
  await assert.rejects(f.run(), { code: 'FIXTURE_CHECKPOINT_STOP' });
  await assert.rejects(f.run({ checkpoint: f.checkpoints.at(-1), mode: 'interrupt' }), error => {
    assert.equal(error.code, rejectChildGoalStop ? 'APP_SERVER_GOAL_STOP_UNCERTAIN' : 'APP_SERVER_EXECUTION_INTERRUPTED');
    assert.equal(error.details.containment, rejectChildGoalStop ? 'unknown' : 'turn_completed');
    assert.equal(error.details.appServer.cancellationRequested, true);
    return true;
  });
  assert.deepEqual(f.requests.find(([method]) => method === 'turn/interrupt')[1], { threadId: CHILD, turnId: CHILD_TURN });
  assert.equal(f.count('turn/start'), 1);
});

test('cancel refuses to pause or interrupt descendant work with a foreign causal root', async t => {
  const f = await fixture(t, { pauseAfterDispatch: true, activeDescendant: true,
    activeDescendantGoal: true, foreignChildRoot: true, subagentsAllowed: true });
  await assert.rejects(f.run(), { code: 'FIXTURE_CHECKPOINT_STOP' });
  await assert.rejects(f.run({ checkpoint: f.checkpoints.at(-1), mode: 'interrupt' }), error =>
    error.code === 'APP_SERVER_TURN_BINDING_INVALID' && error.details.containment === 'unknown');
  assert.equal(f.count('thread/goal/set'), 0);
  assert.equal(f.count('turn/interrupt'), 0);
});

test('readback cannot change the root thread session identity after dispatch', async t => {
  const f = await fixture(t, { foreignSessionAfterDispatch: true });
  await assert.rejects(f.run(), error => error.code === 'APP_SERVER_THREAD_BINDING_INVALID' && error.details.containment === 'unknown');
  assert.equal(f.count('turn/start'), 1);
  assert.equal(f.count('turn/interrupt'), 0);
});

test('active tail re-reading verifies an assignment marker after native hook pages once', async t => {
  let tailReads = 0;
  const f = await fixture(t, { active: true, items(params, { user, final, turn }) {
    if (!params.cursor) return { data: Array.from({ length: 25 }, () => ({ turnId: TURN,
      item: { type: 'commandExecution' } })), nextCursor: 'tail' };
    assert.equal(params.cursor, 'tail');
    if (++tailReads === 2) turn.status = 'completed';
    return page([user, final]);
  } });
  const receipt = await f.run();
  assert.equal(receipt.result.status, 'success');
  assert.equal(tailReads, 2);
  assert.equal(f.requests.filter(([method, params]) => method === 'thread/items/list' && !params.cursor).length, 1);
});

test('an updated active tail cannot retain an earlier final payload', async t => {
  let tailReads = 0;
  const f = await fixture(t, { active: true, items(params, { user, final, turn }) {
    if (!params.cursor) return { data: [user], nextCursor: 'tail' };
    if (++tailReads === 1) return page([final]);
    turn.status = 'completed';
    return page([{ ...final, item: { ...final.item, phase: 'commentary', text: 'Updated native payload is commentary' } }]);
  } });
  await assert.rejects(f.run(), error => error.code === 'CODEX_RESULT_INVALID' && error.details.containment === 'turn_completed');
  assert.equal(tailReads, 2);
});

test('a terminal first turn without its assignment marker is re-read before verification', async t => {
  let reads = 0;
  const f = await fixture(t, { items(_params, { user, final }) {
    return page(++reads === 1 ? [final] : [user, final]);
  } });
  const receipt = await f.run();
  assert.equal(receipt.result.status, 'success');
  assert.equal(reads, 2);
  assert.equal(f.count('turn/start'), 1);
});
