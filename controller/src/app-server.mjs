import { createHash, randomUUID } from 'node:crypto';
import { chmod, mkdir, realpath, writeFile } from 'node:fs/promises';
import { join, resolve } from 'node:path';
import { setTimeout as delay } from 'node:timers/promises';
import { CODEX_RESULT_SCHEMA, normalizeCodexSemanticResult } from '../../runtime/src/codex-result-schema.mjs';
import { OUTCOME_REPORTING_GUIDANCE, PREVIOUS_OUTCOME_REPORTING_GUIDANCE } from '../../runtime/src/execution-policy.mjs';
import { nativeServiceTier } from '../../runtime/src/codex-profile.mjs';
import { connectAppServer, selectAppServerPermissionProfile, verifyTargetIdentity } from './app-server-connection.mjs';
import { appServerTelemetry } from './app-server-telemetry.mjs';
import { COORDINATOR_PROFILE, coordinatorInstructions } from './app-server-team.mjs';
import { APP_SERVER_NATIVE_ID as NATIVE_ID, APP_SERVER_USAGE_SOURCE, normalizeAppServerCodexProfile, normalizeCodexUsage } from './codex-usage.mjs';
import { inspectNativeReport, NATIVE_REPORT_BYTES, NATIVE_REPORT_TRUNCATED, reportMatchesSettlement } from './app-server-report.mjs';
import { appServerTeamEnabled, NATIVE_REPORT_HANDOFF } from './execution-completion.mjs';
import { bindDeveloperCredential, developerCredentialEnvironment,
  verifyDeveloperCredentialAccess } from './developer-credential-binding.mjs';

const TERMINAL = new Set(['completed', 'interrupted', 'failed']);
const POLL_MS = 2000;
const RECOVERY_MS = 60_000;
const GOAL_STATUSES = new Set(['active', 'paused', 'blocked', 'usageLimited', 'budgetLimited', 'complete']);
const THREAD_NAME_WARNINGS = new Set([
  'APP_SERVER_THREAD_NAME_FAILED', 'APP_SERVER_THREAD_NAME_MISMATCH', 'APP_SERVER_THREAD_NAME_UNVERIFIED'
]);
const hash = value => createHash('sha256').update(value).digest('hex');
const failure = (code, message = code) => Object.assign(new Error(message), { code });
const runtimeDirectory = cwd => join(cwd, '.git', 'relay-runtime');

async function threadConfiguration(cwd, profile, subagentsAllowed, toolchainRoot) {
  const scratch = runtimeDirectory(cwd);
  // The controller may run with umask 077. The admitted model identity needs
  // the inherited checkout group to create its own sandbox runtime files.
  await mkdir(scratch, { mode: 0o700 });
  // Match the CLI's task-local OpenSSL defaults before opening the directory
  // to the checkout group. Native tools can start without host OpenSSL config.
  const opensslConfig = join(scratch, 'openssl.cnf');
  await writeFile(opensslConfig, '[req]\ndistinguished_name = req_distinguished_name\n[req_distinguished_name]\n',
    { mode: 0o640, flag: 'wx' });
  await chmod(opensslConfig, 0o640);
  await chmod(scratch, 0o2770);
  const environment = {
    PATH: [...(toolchainRoot ? [join(toolchainRoot, 'bin')] : []), '/usr/local/bin', '/usr/bin', '/bin'].join(':'),
    HOME: scratch, USERPROFILE: scratch, CODEX_HOME: scratch,
    XDG_CONFIG_HOME: join(scratch, 'config'), XDG_CACHE_HOME: join(scratch, 'cache'),
    XDG_DATA_HOME: join(scratch, 'data'), XDG_STATE_HOME: join(scratch, 'state'),
    CARGO_HOME: join(scratch, 'cache', 'cargo'), TMP: scratch, TEMP: scratch, TMPDIR: scratch,
    LANG: 'C.UTF-8', TZ: 'UTC', OPENSSL_CONF: opensslConfig,
    GIT_CONFIG_NOSYSTEM: '1', GIT_CONFIG_SYSTEM: '/dev/null', GIT_CONFIG_GLOBAL: '/dev/null',
    GIT_CONFIG_COUNT: '1', GIT_CONFIG_KEY_0: 'safe.directory', GIT_CONFIG_VALUE_0: cwd,
    GIT_TERMINAL_PROMPT: '0', GCM_INTERACTIVE: 'Never', GIT_OPTIONAL_LOCKS: '0', GIT_SSH_COMMAND: 'false'
  };
  return {
    model_reasoning_effort: profile.effort,
    // Select individually enabled integrations on the dedicated service account.
    // Native administrator policy and hook trust still apply.
    'apps._default.enabled': false,
    'plugins._default.enabled': false,
    'features.multi_agent': subagentsAllowed,
    'features.multi_agent_v2': subagentsAllowed,
    'features.use_legacy_landlock': false,
    'agents.enabled': subagentsAllowed,
    shell_environment_policy: {
      inherit: 'none',
      set: environment
    }
  };
}

function hasAttemptEnvironment(environments, cwd) {
  const local = environments?.[0];
  return Array.isArray(environments) && environments.length === 1 && local?.environmentId === 'local' &&
    local.cwd === cwd && local.runtimeWorkspaceRoots?.length === 1 && local.runtimeWorkspaceRoots[0] === cwd;
}

function verifyStart(started, cwd, threadCwd, profile, permissionId, privileged) {
  const t = started?.thread;
  const s = started?.sandbox;
  const metadataRoots = ['.git', '.agents', '.codex', '.aws'].map(name => join(cwd, name));
  const standardPolicyMismatch = permissionId !== undefined && (
    started?.activePermissionProfile?.id !== permissionId || started.activePermissionProfile.extends !== null ||
    s?.type !== 'workspaceWrite' || s.excludeSlashTmp !== true ||
    s.excludeTmpdirEnvVar !== true || !Array.isArray(s.writableRoots) ||
    metadataRoots.some(path => !s.writableRoots.includes(path)) ||
    s.writableRoots.some(path => path !== cwd && !metadataRoots.includes(path)));
  if (!NATIVE_ID.test(t?.id ?? '') || t.ephemeral !== false || t.historyMode !== 'paginated' ||
      t.parentThreadId !== null || t.sessionId !== t.id || t.status?.type !== 'idle' || t.cwd !== threadCwd ||
      started.cwd !== threadCwd || started.runtimeWorkspaceRoots?.join('\0') !== cwd ||
      !hasAttemptEnvironment(t.environments, cwd) ||
      started.model !== profile.cliModelId || started.reasoningEffort !== profile.effort ||
      started.approvalPolicy !== 'never' || standardPolicyMismatch ||
      (privileged && s?.type !== 'dangerFullAccess')) {
    throw failure('APP_SERVER_THREAD_POLICY_UNVERIFIED', 'App Server did not confirm the admitted local workspace, profile and permissions');
  }
}

function checkedPage(response, code) {
  if (!Array.isArray(response?.data) ||
      !(response.nextCursor === null || (typeof response.nextCursor === 'string' && response.nextCursor.length))) throw failure(code);
  return response;
}

async function* pages(connection, method, parameters, code) {
  let cursor = parameters.cursor;
  const seen = new Set();
  do {
    const page = checkedPage(await connection.request(method, { ...parameters, cursor }), code);
    if (seen.has(page.nextCursor)) throw failure(code, 'App Server repeated a pagination cursor');
    cursor = page.nextCursor;
    if (cursor) seen.add(cursor);
    yield page.data;
  } while (cursor);
}

async function readThread(connection, state) {
  const t = (await connection.request('thread/read', { threadId: state.threadId, includeTurns: false }))?.thread;
  // Unloaded native history has no current environments. Once dispatch was
  // reserved, its exact thread and original user input still bind recovery.
  const unloaded = t?.status?.type === 'notLoaded' && t.environments == null && state.phase !== 'thread-created';
  // With project association, the thread cwd is separate from the local execution environment.
  const workspaceMatches = state.projectRoot
    ? unloaded || hasAttemptEnvironment(t?.environments, state.cwd)
    : t?.cwd === state.cwd;
  if (t?.id !== state.threadId || !workspaceMatches || t.ephemeral !== false || t.historyMode !== 'paginated' ||
      (Object.hasOwn(t, 'sessionId') && t.sessionId !== state.threadId) ||
      (Object.hasOwn(t, 'parentThreadId') && t.parentThreadId !== null)) {
    throw failure('APP_SERVER_THREAD_BINDING_INVALID');
  }
  return t;
}

async function readTurns(connection, state, threadId = state.threadId) {
  const turns = [];
  const ids = new Set();
  try {
    for await (const rows of pages(connection, 'thread/turns/list', {
      threadId, limit: 100, sortDirection: 'asc', itemsView: 'notLoaded'
    }, 'APP_SERVER_HISTORY_UNVERIFIED')) {
      for (const turn of rows) {
        if (!NATIVE_ID.test(turn?.id ?? '') || ids.has(turn.id) ||
            !(turn.status === 'inProgress' || TERMINAL.has(turn.status))) {
          throw failure('APP_SERVER_TURN_BINDING_INVALID');
        }
        ids.add(turn.id);
        turns.push(turn);
      }
    }
  } catch (error) {
    // Naming can fail before native Codex materializes the thread. Only the
    // checkpoint preceding the first dispatch may treat that as empty history.
    if (error.code === 'APP_SERVER_THREAD_UNMATERIALIZED' &&
        (state.phase === 'thread-created' || (state.teamWorkflow || state.handoffContract) && threadId !== state.threadId)) return [];
    throw error;
  }
  if (turns.slice(0, -1).some(turn => !TERMINAL.has(turn.status))) {
    throw failure('APP_SERVER_TURN_BINDING_INVALID');
  }
  return turns;
}

// A normal native continuation of the same Coordinator conversation. The
// persisted input identity lets a reconnect observe this one write safely.
const REPORT_RECONCILIATION_INPUT = 'Reconcile your final report for the original Relay assignment with the latest Developer result and any late messages. Return a substantive final answer with the exact result, validation and unresolved limitations. If the evidence is insufficient, state what remains unverified. Do not start new work, delegate, or make changes.';

function validReportReconciliation(state) {
  const request = state.reportReconciliation;
  return request === undefined || state.teamWorkflow && state.handoffContract &&
    NATIVE_ID.test(request?.messageId ?? '') && request.messageId !== state.messageId &&
    NATIVE_ID.test(request.afterTurnId ?? '') && /^[a-f0-9]{64}$/.test(request.inputSha256 ?? '');
}

async function inspectTurn(connection, state, turnId, first, previous, reconciliationAllowed) {
  let cursor = previous?.cursor;
  let semanticMessage = previous?.prefix?.semanticMessage;
  let markerVerified = previous?.prefix?.markerVerified ?? false;
  let reconciliationVerified = previous?.prefix?.reconciliationVerified ?? false;
  let developerActivity = previous?.prefix?.developerActivity ?? false;
  let usedSubagents = previous?.prefix?.usedSubagents ?? false;
  let observedSubagents = previous?.prefix?.observedSubagents ?? false;
  let teamStarts = previous?.prefix?.teamStarts ?? [];
  const seen = new Set();
  for (;;) {
    const page = checkedPage(await connection.request('thread/items/list', {
      threadId: state.threadId, turnId, sortDirection: 'asc', limit: 25, cursor,
      deferOutput: { commandExecution: true, mcpToolCall: true }
    }), 'APP_SERVER_HISTORY_UNVERIFIED');
    const prefix = { markerVerified, reconciliationVerified, developerActivity, semanticMessage, usedSubagents, observedSubagents, teamStarts };
    const rows = page.data;
    for (const row of rows) {
      const item = row?.item;
      if (row?.turnId !== turnId || !item || typeof item.type !== 'string') throw failure('APP_SERVER_HISTORY_UNVERIFIED');
      if (item.type === 'userMessage') {
        const [content, other] = item.content ?? [];
        const binding = first && !markerVerified ? state : reconciliationAllowed && !reconciliationVerified
          ? state.reportReconciliation : undefined;
        if (!binding || item.clientId !== binding.messageId || content?.type !== 'text' || other ||
            typeof content.text !== 'string' || hash(content.text) !== binding.inputSha256) {
          throw failure('APP_SERVER_TURN_BINDING_INVALID', 'Native history contains input outside the original Relay assignment or its reserved reconciliation');
        }
        if (first) markerVerified = true;
        else reconciliationVerified = true;
      }
      if (['agentMessage', 'reasoning', 'commandExecution', 'mcpToolCall', 'dynamicToolCall'].includes(item.type)) {
        developerActivity = true;
      }
      if (!state.handoffContract && item.type === 'agentMessage' && (item.phase === 'final_answer' || item.phase == null)) {
        semanticMessage = item.text;
      }
      if ((state.teamWorkflow || state.handoffContract) && item.type === 'subAgentActivity' && item.kind === 'started' &&
          typeof item.agentThreadId === 'string' && NATIVE_ID.test(item.agentThreadId) && item.agentThreadId !== state.threadId) {
        teamStarts = [...teamStarts, { threadId: item.agentThreadId, model: item.model, effort: item.reasoningEffort }];
      }
      if (item.type === 'subAgentActivity' || item.type === 'collabAgentToolCall') usedSubagents = true;
      if ((item.type === 'subAgentActivity' && typeof item.agentThreadId === 'string' &&
          NATIVE_ID.test(item.agentThreadId) && item.agentThreadId !== state.threadId) ||
          (item.type === 'collabAgentToolCall' && item.status === 'completed' && item.senderThreadId === state.threadId &&
          Array.isArray(item.receiverThreadIds) &&
          item.receiverThreadIds.some(id => typeof id === 'string' && NATIVE_ID.test(id) && id !== state.threadId))) {
        observedSubagents = true;
      }
    }
    // Reuse the last native page boundary while a turn is active. Its tail
    // can grow or change. Re-reading it must begin with the state from before
    // that page, so its original marker is not a duplicate and its old final
    // text cannot survive an updated native payload.
    if (!page.nextCursor) return { markerVerified, reconciliationVerified, developerActivity, semanticMessage, usedSubagents, observedSubagents, teamStarts,
      cursor: first && !markerVerified ? undefined : cursor, prefix: first && !markerVerified ? undefined : prefix };
    if (seen.has(page.nextCursor)) throw failure('APP_SERVER_HISTORY_UNVERIFIED');
    seen.add(page.nextCursor);
    cursor = page.nextCursor;
  }
}

async function readGoal(connection, threadId) {
  let response;
  try { response = await connection.request('thread/goal/get', { threadId }); }
  catch (error) {
    if (error.code !== 'APP_SERVER_GOALS_DISABLED') throw error;
    // The global API gate and the loaded thread can have different effective
    // feature settings. Only an explicit native thread-level false proves that
    // an unavailable goal API cannot conceal automatically continuing work.
    let disabled = false;
    for await (const features of pages(connection, 'experimentalFeature/list', {
      threadId, limit: 100
    }, 'APP_SERVER_GOAL_UNVERIFIED')) {
      for (const feature of features) {
        if (feature?.name === 'goals') {
          if (typeof feature.enabled !== 'boolean' || disabled) throw failure('APP_SERVER_GOAL_UNVERIFIED');
          if (feature.enabled) throw failure('APP_SERVER_GOAL_UNVERIFIED', 'Native goal API is disabled while the thread enables goals');
          disabled = true;
        }
      }
    }
    if (!disabled) throw failure('APP_SERVER_GOAL_UNVERIFIED');
    return null;
  }
  const goal = response?.goal;
  if (goal === null) return null;
  if (!goal || goal.threadId !== threadId || !GOAL_STATUSES.has(goal.status) ||
      typeof goal.objective !== 'string' || !Number.isSafeInteger(goal.tokensUsed) || goal.tokensUsed < 0 ||
      !Number.isSafeInteger(goal.timeUsedSeconds) || goal.timeUsedSeconds < 0 ||
      !(goal.tokenBudget === null || (Number.isSafeInteger(goal.tokenBudget) && goal.tokenBudget > 0))) {
    throw failure('APP_SERVER_GOAL_UNVERIFIED');
  }
  return goal;
}

async function readExecution(connection, state, cache) {
  const turns = await readTurns(connection, state);
  if (!turns.length) return { turns, markerVerified: false };
  const root = state.turnId ?? turns[0].id;
  if (turns[0].id !== root || (turns[0].rootTurnId != null && turns[0].rootTurnId !== root) ||
      turns.slice(1).some(turn => turn.rootTurnId !== root) ||
      (state.latestTurnId && !turns.some(turn => turn.id === state.latestTurnId))) {
    throw failure('APP_SERVER_TURN_BINDING_INVALID', 'Native continuation is not attributable to the original admitted turn');
  }
  const reconciliationAfter = state.reportReconciliation
    ? turns.findIndex(turn => turn.id === state.reportReconciliation.afterTurnId && turn.status === 'completed') : -1;
  if (state.reportReconciliation && reconciliationAfter < 0) throw failure('APP_SERVER_TURN_BINDING_INVALID');
  let index = 0;
  for (const [id, status] of cache.terminal) {
    if (turns[index]?.id !== id || turns[index]?.status !== status) throw failure('APP_SERVER_TURN_BINDING_INVALID');
    index++;
  }
  for (const [index, turn] of turns.entries()) {
    if (cache.terminal.has(turn.id)) continue;
    const inspected = await inspectTurn(connection, state, turn.id, index === 0,
      cache.active?.id === turn.id ? cache.active.inspected : undefined,
      reconciliationAfter >= 0 && index > reconciliationAfter &&
        (!cache.reconciliationTurnId || cache.reconciliationTurnId === turn.id));
    if (inspected.reconciliationVerified) cache.reconciliationTurnId = turn.id;
    if (index === 0) cache.markerVerified = inspected.markerVerified;
    cache.developerActivity ||= inspected.developerActivity;
    cache.usedSubagents ||= inspected.usedSubagents;
    cache.observedSubagents ||= inspected.observedSubagents;
    cache.latest = inspected;
    if (state.teamWorkflow || state.handoffContract) cache.teamStarts.set(turn.id, inspected.teamStarts);
    // A terminal status can arrive before its input projection. Never
    // freeze a suffix that still might contain the reserved reconciliation.
    if (TERMINAL.has(turn.status) && index === cache.terminal.size &&
        (index > 0 || cache.markerVerified) &&
        (reconciliationAfter < 0 || index <= reconciliationAfter || cache.reconciliationTurnId)) {
      cache.terminal.set(turn.id, turn.status);
      cache.active = undefined;
    } else cache.active = { id: turn.id, inspected };
  }
  return { turns, markerVerified: cache.markerVerified, reconciliationTurnId: cache.reconciliationTurnId, developerActivity: cache.developerActivity, usedSubagents: cache.usedSubagents,
    observedSubagents: cache.observedSubagents, semanticMessage: cache.latest?.semanticMessage,
    teamStarts: [...cache.teamStarts.values()].flat() };
}

async function readDescendants(connection, state, { inspectOnly = false } = {}) {
  const descendants = [];
  const ids = new Set();
  for await (const threads of pages(connection, 'thread/list', {
    ancestorThreadId: state.threadId, limit: 100,
    sourceKinds: ['subAgent', 'subAgentThreadSpawn', 'subAgentOther', 'subAgentCompact', 'subAgentReview']
  }, 'APP_SERVER_DESCENDANTS_UNVERIFIED')) {
    for (const thread of threads) {
      if (!NATIVE_ID.test(thread?.id ?? '') || thread.id === state.threadId || ids.has(thread.id) ||
          !['idle', 'notLoaded', 'active'].includes(thread.status?.type)) {
        throw failure('APP_SERVER_DESCENDANTS_UNVERIFIED');
      }
      ids.add(thread.id);
      // Native ephemeral children cannot persist goals and the goal API rejects
      // them. Their explicit ephemeral identity is the native evidence here.
      let latestTurn;
      if (inspectOnly || state.teamWorkflow || state.handoffContract) {
        if (thread.environments != null && !hasAttemptEnvironment(thread.environments, state.cwd)) {
          throw failure('APP_SERVER_TURN_BINDING_INVALID', 'Native team work reported a different execution workspace');
        }
        const turns = await readTurns(connection, state, thread.id);
        if (turns.some(turn => turn.rootTurnId !== state.turnId)) {
          throw failure('APP_SERVER_TURN_BINDING_INVALID', 'Native team work is outside the admitted causal root');
        }
        latestTurn = turns.at(-1);
      }
      descendants.push({ ...thread, latestTurn, goal: thread.ephemeral === true ? null : await readGoal(connection, thread.id) });
    }
  }
  return descendants;
}

async function stopOwnedWork(connection, state, goal, descendants) {
  let uncertain = false;
  const work = [];
  for (const entry of [{ id: state.threadId, goal }, ...descendants]) {
    const turns = await readTurns(connection, state, entry.id);
    const latest = turns.at(-1);
    if (entry.id !== state.threadId && (entry.goal?.status === 'active' || latest?.status === 'inProgress') &&
        latest?.rootTurnId !== state.turnId) {
      throw failure('APP_SERVER_TURN_BINDING_INVALID', 'Refusing to stop a descendant without admitted causal provenance');
    }
    if (entry.id === state.threadId && turns.some((turn, index) =>
      index === 0 ? turn.id !== state.turnId : turn.rootTurnId !== state.turnId)) {
      throw failure('APP_SERVER_TURN_BINDING_INVALID');
    }
    work.push({ ...entry, latest });
  }
  // First suppress future goal starts. V2 child goal mutation can be rejected by
  // native ownership policy; still interrupt proven current work, then retain
  // uncertain containment instead of claiming the child's active goal is stopped.
  for (const entry of work) {
    if (entry.goal?.status !== 'active') continue;
    try {
      await connection.request('thread/goal/set', { threadId: entry.id, status: 'paused', origin: 'automatic' });
    } catch (error) {
      if (error.reconnectable) throw error;
      if (error.code !== 'APP_SERVER_REQUEST_REJECTED') throw error;
      uncertain = true;
    }
  }
  for (const { id: threadId } of work) {
    const turns = await readTurns(connection, state, threadId);
    const active = turns.at(-1);
    if (active?.status !== 'inProgress') continue;
    if ((threadId !== state.threadId || active.id !== state.turnId) && active.rootTurnId !== state.turnId) {
      throw failure('APP_SERVER_TURN_BINDING_INVALID', 'Refusing to interrupt work outside the admitted causal root');
    }
    try { await connection.request('turn/interrupt', { threadId, turnId: active.id }); }
    catch (error) {
      if (error.reconnectable) throw error;
      if (error.code !== 'APP_SERVER_REQUEST_REJECTED') throw error;
      // The exact turn may have completed or a same-root successor may have
      // started. The next original-history read reconciles either race.
    }
  }
  if (uncertain) throw failure('APP_SERVER_GOAL_STOP_UNCERTAIN', 'Native ownership policy did not confirm stopping a task-owned goal');
}

async function verifySettled(connection, state, root, descendants, goal, verifyReport, { inspectOnly = false } = {}) {
  const before = (await readTurns(connection, state)).at(-1);
  if (before?.id !== (state.latestTurnId ?? state.turnId) || before?.status !== state.status) return false;
  const unloaded = new Set();
  for (const { id: threadId, status } of [...descendants, root]) {
    if (inspectOnly || state.handoffContract) {
      const queue = checkedPage(await connection.request('thread/queue/list', { threadId, limit: 1 }),
        'APP_SERVER_TERMINALS_UNVERIFIED');
      if (queue.nextCursor || queue.data.length) return false;
    }
    let native;
    try {
      native = checkedPage(await connection.request('thread/backgroundTerminals/list', { threadId, limit: 1 }),
        'APP_SERVER_TERMINALS_UNVERIFIED');
    } catch (error) {
      if ((!state.handoffContract && !inspectOnly) || error.code !== 'APP_SERVER_TERMINAL_THREAD_UNLOADED' ||
          status?.type !== 'notLoaded') throw error;
      // The pinned App Server drops the thread handle after shutdown drains
      // its tracked process manager. The exact unloaded error is meaningful
      // only with matching history and an unloaded status on both readbacks.
      unloaded.add(threadId);
      continue;
    }
    if (native.nextCursor || native.data.length) {
      if (inspectOnly) return false;
      await connection.request('thread/backgroundTerminals/clean', { threadId });
      const after = checkedPage(await connection.request('thread/backgroundTerminals/list', { threadId, limit: 1 }),
        'APP_SERVER_TERMINALS_UNVERIFIED');
      if (after.nextCursor || after.data.length) {
        throw failure('APP_SERVER_TERMINALS_UNVERIFIED', 'App Server still reports background terminals owned by the admitted task');
      }
    }
  }
  if (inspectOnly || state.teamWorkflow || state.handoffContract || descendants.length) {
    const after = await readDescendants(connection, state, { inspectOnly });
    if (after.length !== descendants.length) return false;
    for (const child of after) {
      const previous = descendants.find(entry => entry.id === child.id);
      if (!previous || descendantActive(child) || unloaded.has(child.id) && child.status.type !== 'notLoaded' ||
          child.latestTurn?.id !== previous.latestTurn?.id ||
          child.latestTurn?.status !== previous.latestTurn?.status) return false;
    }
  }
  const finalGoal = await readGoal(connection, state.threadId);
  if (finalGoal?.status === 'active' || state.handoffContract && finalGoal?.status !== goal?.status) return false;
  const t = await readThread(connection, state);
  if (!['idle', 'notLoaded'].includes(t.status?.type)) {
    throw failure('APP_SERVER_THREAD_NOT_SETTLED', 'App Server thread has not settled after its admitted turn');
  }
  if (unloaded.has(t.id) && t.status.type !== 'notLoaded') return false;
  if (verifyReport && !await verifyReport()) return false;
  // A descendant can settle and wake the root during the containment reads.
  // Confirm the same terminal root turn again before collecting its result.
  const final = (await readTurns(connection, state)).at(-1);
  return final?.id === (state.latestTurnId ?? state.turnId) && final.status === state.status;
}

// Inspect the exact admitted native assignment even when the historical
// semantic result never arrived. Only native reads can establish containment.
export async function inspectAppServerSettlement(envelope, checkpoint, { connect = connectAppServer } = {}) {
  const { attemptId, appServerTarget: target, thread, profile, subagentsAllowed } = envelope;
  const teamWorkflow = appServerTeamEnabled(target, subagentsAllowed) ? target.teamWorkflow : undefined;
  if (envelope.backend !== 'app-server' || !checkpoint || !target ||
      !['turn-starting', 'turn-started', 'terminal'].includes(checkpoint.phase) ||
      checkpoint.attemptId !== attemptId || checkpoint.socketPath !== target.socketPath ||
      checkpoint.projectRoot !== target.projectRoot || checkpoint.cwd !== join(target.workspaceRoot, attemptId) ||
      checkpoint.taskTitle !== thread || checkpoint.model !== profile.cliModelId || checkpoint.effort !== profile.effort ||
      checkpoint.speed !== profile.speed || checkpoint.subagentsAllowed !== subagentsAllowed ||
      checkpoint.teamWorkflow !== teamWorkflow || checkpoint.handoffContract !== target.handoffContract ||
      !NATIVE_ID.test(checkpoint.threadId ?? '') || !NATIVE_ID.test(checkpoint.messageId ?? '') ||
      !/^[a-f0-9]{64}$/.test(checkpoint.inputSha256 ?? '') ||
      (checkpoint.phase !== 'turn-starting' && !NATIVE_ID.test(checkpoint.turnId ?? '')) ||
      (checkpoint.latestTurnId !== undefined && !NATIVE_ID.test(checkpoint.latestTurnId)) ||
      !validReportReconciliation(checkpoint) || typeof checkpoint.serverHome !== 'string' || !checkpoint.serverHome.startsWith('/')) {
    throw failure('APP_SERVER_CHECKPOINT_INVALID');
  }
  const deadline = AbortSignal.timeout(30_000);
  const connection = await connect(target.socketPath, { onNotification() {}, ownsRequest: () => false });
  const close = () => connection.close();
  deadline.addEventListener('abort', close, { once: true });
  try {
    if (deadline.aborted) throw failure('APP_SERVER_SETTLEMENT_TIMEOUT');
    if (connection.codexHome !== checkpoint.serverHome) throw failure('APP_SERVER_INSTANCE_MISMATCH');
    verifyTargetIdentity(connection, target);
    await selectAppServerPermissionProfile(connection, target);
    const root = await readThread(connection, checkpoint);
    const execution = await readExecution(connection, checkpoint, { terminal: new Map(), teamStarts: new Map() });
    const tail = execution.turns.at(-1);
    if (!execution.markerVerified || checkpoint.reportReconciliation && !execution.reconciliationTurnId ||
        !TERMINAL.has(tail?.status) || !['idle', 'notLoaded'].includes(root.status?.type)) {
      throw failure('APP_SERVER_SETTLEMENT_UNPROVEN');
    }
    const state = { ...checkpoint, turnId: execution.turns[0].id, latestTurnId: tail.id, status: tail.status };
    const goal = await readGoal(connection, state.threadId);
    const descendants = await readDescendants(connection, state, { inspectOnly: true });
    if (goal?.status === 'active' || descendants.some(descendantActive) ||
        execution.teamStarts.some(item => !descendants.some(child => child.id === item.threadId)) ||
        !await verifySettled(connection, state, root, descendants, goal, undefined, { inspectOnly: true })) {
      throw failure('APP_SERVER_SETTLEMENT_UNPROVEN');
    }
    const containment = `turn_${tail.status}`;
    return { child: 'started', containment, appServer: { ...state, phase: 'terminal', containment,
      goalStatus: goal?.status ?? null } };
  } catch (error) {
    if (deadline.aborted) throw failure('APP_SERVER_SETTLEMENT_TIMEOUT');
    throw error;
  } finally {
    deadline.removeEventListener('abort', close);
    connection.close();
  }
}

function descendantActive(child) {
  return child.status.type === 'active' || child.goal?.status === 'active' || child.latestTurn?.status === 'inProgress';
}

async function hasDeveloperActivity(connection, threadId, turnId) {
  try {
    for await (const rows of pages(connection, 'thread/items/list', {
      threadId, turnId, limit: 25, deferOutput: { commandExecution: true, mcpToolCall: true }
    }, 'APP_SERVER_HISTORY_UNVERIFIED')) {
      if (rows.some(row => row?.turnId === turnId &&
        ['agentMessage', 'reasoning', 'commandExecution', 'mcpToolCall', 'dynamicToolCall'].includes(row.item?.type))) return true;
    }
  } catch (error) {
    // Child item bodies supply optional activity evidence. Turn and goal
    // snapshots already establish whether the descendant is still active.
    if (!['APP_SERVER_REQUEST_REJECTED', 'APP_SERVER_HISTORY_UNVERIFIED'].includes(error.code)) throw error;
  }
  return false;
}

function resultFromCheckpoint(state) {
  const appServer = state;
  const containment = `turn_${state.status}`;
  if (state.failureCode) throw failure(state.failureCode, state.unfinishedGoal
    ? `Native goal on task-owned thread ${state.unfinishedGoal.threadId} is ${state.unfinishedGoal.status}`
    : state.handoffContract ? 'Native App Server execution ended with a recorded execution limitation'
      : 'App Server execution settled without a valid successful semantic response');
  const executionWarnings = THREAD_NAME_WARNINGS.has(state.threadNameWarning) ? [state.threadNameWarning] : [];
  if (state.handoffContract) {
    if (typeof state.nativeReport !== 'string' || !state.nativeReport.trim() ||
        Buffer.byteLength(state.nativeReport) > NATIVE_REPORT_BYTES ||
        !reportMatchesSettlement(state) ||
        state.status !== 'completed' || state.cancellationRequested || state.nativeReportPartial) throw failure('APP_SERVER_CHECKPOINT_INVALID');
    if (state.nativeReportTruncated) executionWarnings.push(NATIVE_REPORT_TRUNCATED);
    return { nativeReport: state.nativeReport, containment, appServer, executionWarnings,
      codexUsage: normalizeCodexUsage(state.codexUsage) };
  }
  return {
    result: { ...normalizeCodexSemanticResult(state.result), threadId: state.threadId, sessionId: state.threadId },
    containment, codexUsage: normalizeCodexUsage(state.codexUsage), appServer,
    executionWarnings
  };
}

// The caller binds this operation to the protected attempt lock and synchronously
// persists every checkpoint before we send its corresponding write to the server.
export async function executeAppServer(
  { attemptId, target, cwd, taskTitle, profile, subagentsAllowed, inputText, toolchainRoot, repository, credentialOperation },
  { checkpoint, saveCheckpoint, signal, onDeveloperActivity, mode = 'execute', connect = connectAppServer,
    pollMs = POLL_MS, recoveryMs = RECOVERY_MS } = {}
) {
  let state = checkpoint;
  let connection;
  let credentialBinding;
  let executionError;
  let cancellationLeaseRetired = false;
  const cancelCredentialBinding = () => credentialBinding?.close().catch(() => {});
  let executionCache;
  let reportedDeveloperActivity = false;
  const telemetry = appServerTelemetry();
  const makeCheckpoint = async fields => {
    const next = { ...state, ...fields };
    await saveCheckpoint(next);
    state = next;
  };
  try {
    if (typeof saveCheckpoint !== 'function' || !['execute', 'reconcile', 'interrupt'].includes(mode) ||
        !/^(?:run|event)-[1-9][0-9]*$/.test(attemptId ?? '') ||
        typeof target?.workspaceRoot !== 'string' || !target.workspaceRoot.startsWith('/') ||
        typeof target?.socketPath !== 'string' || !target.socketPath.startsWith('/') ||
        cwd !== join(target.workspaceRoot, attemptId) || typeof inputText !== 'string' ||
        typeof taskTitle !== 'string' || !taskTitle.trim() || !profile?.cliModelId || !profile.effort ||
        typeof subagentsAllowed !== 'boolean') throw failure('APP_SERVER_EXECUTION_INVALID');
    const handoffContract = target.handoffContract;
    if (handoffContract !== undefined && handoffContract !== NATIVE_REPORT_HANDOFF) {
      throw failure('APP_SERVER_EXECUTION_INVALID');
    }
    // A checkpoint established before the wording change binds the original bytes.
    if (handoffContract && state?.inputSha256 !== hash(inputText)) {
      const previousInput = `${inputText}\n${PREVIOUS_OUTCOME_REPORTING_GUIDANCE}`;
      inputText = state?.inputSha256 === hash(previousInput) ? previousInput : `${inputText}\n${OUTCOME_REPORTING_GUIDANCE}`;
    }
    const teamWorkflow = appServerTeamEnabled(target, subagentsAllowed) ? target.teamWorkflow : undefined;
    const rootProfile = teamWorkflow ? COORDINATOR_PROFILE : profile;
    const tier = nativeServiceTier(profile.speed);
    const tierSelection = tier === undefined ? {} : { serviceTier: tier };
    const { projectRoot } = target;
    const startupCwd = projectRoot ? runtimeDirectory(cwd) : cwd;
    const environments = [{ environmentId: 'local', cwd, runtimeWorkspaceRoots: [cwd] }];
    if (state && (state.attemptId !== attemptId || state.cwd !== cwd || state.socketPath !== target.socketPath ||
        state.projectRoot !== target.projectRoot ||
        state.taskTitle !== taskTitle || state.model !== profile.cliModelId || state.effort !== profile.effort ||
        state.speed !== profile.speed ||
        state.subagentsAllowed !== subagentsAllowed ||
        state.teamWorkflow !== teamWorkflow || state.handoffContract !== handoffContract ||
        (state.developerCredentialBinding !== undefined && (state.developerCredentialBinding !== 1 ||
          target.developerPublication !== 'github-native-v1' || !credentialOperation)) ||
        !validReportReconciliation(state) || state.inputSha256 !== hash(inputText) || !NATIVE_ID.test(state.messageId ?? '') ||
        typeof state.serverHome !== 'string' || !state.serverHome.startsWith('/') ||
        (state.latestTurnId !== undefined && !NATIVE_ID.test(state.latestTurnId)) ||
        (state.cancellationRequested !== undefined && typeof state.cancellationRequested !== 'boolean') ||
        !['thread-starting', 'thread-created', 'turn-starting', 'turn-started', 'terminal'].includes(state.phase) ||
        (state.phase !== 'thread-starting' && !NATIVE_ID.test(state.threadId ?? '')) ||
        (['turn-started', 'terminal'].includes(state.phase) && !NATIVE_ID.test(state.turnId ?? '')))) {
      throw failure('APP_SERVER_CHECKPOINT_INVALID');
    }
    if (state?.phase === 'terminal') {
      if (!TERMINAL.has(state.status) || state.containment !== `turn_${state.status}`) throw failure('APP_SERVER_CHECKPOINT_INVALID');
      if (state.developerCredentialBinding === 1) await credentialOperation?.('developer-credential-settle', {});
      return resultFromCheckpoint(state);
    }
    if (state?.phase === 'thread-starting') {
      throw failure('APP_SERVER_THREAD_START_UNCERTAIN', 'App Server thread creation was not acknowledged; no turn was dispatched');
    }
    if (mode !== 'execute' && !['turn-starting', 'turn-started'].includes(state?.phase)) {
      throw failure('APP_SERVER_TURN_NOT_DISPATCHED', 'The protected checkpoint contains no App Server turn dispatch');
    }
    const open = async () => {
      const client = await connect(target.socketPath, {
        onNotification: (method, params) => telemetry.receive(state, method, params),
        ownsRequest: params => !!state?.threadId && params?.threadId === state.threadId
      });
      try {
        verifyTargetIdentity(client, target);
      } catch (error) {
        client.close();
        throw error;
      }
      if (state && client.codexHome !== state.serverHome) {
        client.close();
        throw failure('APP_SERVER_INSTANCE_MISMATCH', 'App Server did not return the original protected server identity');
      }
      // Reconstruct inspection evidence from native history after reconnect.
      // Cache terminal turns and their small inspection summaries in memory;
      // the protected checkpoint has no lifetime history or body inventory.
      executionCache = { terminal: new Map(), teamStarts: new Map(), markerVerified: false, usedSubagents: false, observedSubagents: false };
      return client;
    };
    if (!state) {
      if (signal?.aborted) throw failure('APP_SERVER_TURN_NOT_DISPATCHED');
      if (await realpath(cwd) !== cwd || resolve(cwd) !== cwd) throw failure('APP_SERVER_WORKSPACE_UNQUALIFIED');
      connection = await open();
      const permissionId = await selectAppServerPermissionProfile(connection, target);
      const privileged = target.environment === 'privileged';
      const messageId = randomUUID();
      const config = await threadConfiguration(cwd, rootProfile, subagentsAllowed, toolchainRoot);
      if (target.developerPublication === 'github-native-v1') {
        if (!credentialOperation) throw failure('DEVELOPER_GITHUB_ISSUER_UNAVAILABLE');
        const scratch = runtimeDirectory(cwd);
        credentialBinding = await bindDeveloperCredential({ scratch, invoke: credentialOperation });
        if (signal?.aborted) throw failure('APP_SERVER_TURN_NOT_DISPATCHED');
        const env = developerCredentialEnvironment(scratch, repository,
          config.shell_environment_policy.set);
        config.shell_environment_policy.set = env;
        await verifyDeveloperCredentialAccess(connection, { cwd, env, permissionProfile: permissionId });
      }
      if (privileged) config.projects = { [cwd]: { trust_level: 'trusted' } };
      if (teamWorkflow) Object.assign(config, {
        'features.wake_on_agent_messages': true,
        'agents.default_subagent_model': profile.cliModelId,
        'agents.default_subagent_reasoning_effort': profile.effort
      });
      if (tier === 'priority') config['features.fast_mode'] = true;
      await makeCheckpoint({ attemptId, socketPath: target.socketPath, serverHome: connection.codexHome, cwd,
        ...(target.projectRoot ? { projectRoot: target.projectRoot } : {}), messageId, inputSha256: hash(inputText), phase: 'thread-starting', taskTitle,
        model: profile.cliModelId, effort: profile.effort, ...(teamWorkflow ? { teamWorkflow } : {}),
        ...(handoffContract ? { handoffContract } : {}),
        ...(credentialBinding ? { developerCredentialBinding: 1 } : {}),
        ...(profile.speed === undefined ? {} : { speed: profile.speed }), subagentsAllowed });
      // Start inside the checkout so Codex loads its project configuration and
      // trust. A startup cwd distinct from the workspace root also preserves
      // the saved writable roots when the first turn changes the thread cwd.
      const started = await connection.request('thread/start', {
        cwd: startupCwd, model: rootProfile.cliModelId, allowProviderModelFallback: false, runtimeWorkspaceRoots: [cwd],
        environments, ...tierSelection,
        ...(teamWorkflow ? { developerInstructions: coordinatorInstructions({ attemptId, cwd, profile, nativeReport: !!handoffContract,
          directPublication: target.developerPublication === 'github-native-v1', environment: target.environment ?? 'standard', projectRoot: target.projectRoot }) } : {}),
        ...(privileged ? { sandbox: 'danger-full-access' } : { permissions: permissionId }),
        approvalPolicy: 'never', config, ephemeral: false, historyMode: 'paginated',
        daybreakEnabled: false, daybreakProgramPropagationEnrolled: false
      });
      if (NATIVE_ID.test(started?.thread?.id ?? '')) {
        await makeCheckpoint({ phase: 'thread-created', threadId: started.thread.id, ...(permissionId === undefined ? {} : { permissionId }) });
      }
      verifyStart(started, cwd, startupCwd, rootProfile, permissionId, privileged);
      if (teamWorkflow) {
        const enabled = new Set();
        for await (const features of pages(connection, 'experimentalFeature/list', {
          threadId: state.threadId, limit: 100
        }, 'APP_SERVER_TEAM_UNSUPPORTED')) {
          for (const feature of features) if (feature?.enabled === true) enabled.add(feature.name);
        }
        if (!enabled.has('multi_agent_v2') || !enabled.has('wake_on_agent_messages')) {
          throw failure('APP_SERVER_TEAM_UNSUPPORTED', 'The App Server must enable native V2 delegation and idle wake for the Coordinator thread');
        }
      }
      // On the qualified native release, explicit default suppresses the
      // inherited tier even if the native tier feature is disabled (null).
      const tierMatches = tier === undefined || started.serviceTier === tier || tier === 'default' && started.serviceTier === null;
      let unsupportedDeveloperTier = false;
      if (tierMatches && teamWorkflow && tier === 'priority') {
        // Native V2 filters the shared preference against the child model.
        // A root readback alone cannot reveal an omitted Developer tier.
        for await (const models of pages(connection, 'model/list', {
          modelProvider: started.modelProvider, includeHidden: true, limit: 100
        }, 'CODEX_SERVICE_TIER_UNCONFIRMED')) {
          const developer = models.find(model => model?.model === profile.cliModelId);
          if (!developer) continue;
          unsupportedDeveloperTier = Array.isArray(developer.serviceTiers)
            && !developer.serviceTiers.some(service => service?.id === tier);
          break;
        }
      }
      await makeCheckpoint({ policyVerified: tierMatches && !unsupportedDeveloperTier, codexProfile: normalizeAppServerCodexProfile({
        selectedModel: started.model, selectedEffort: started.reasoningEffort,
        selectedServiceTier: tier === undefined ? undefined : started.serviceTier
      }) });
      if (!tierMatches) {
        throw failure('CODEX_SERVICE_TIER_UNCONFIRMED', 'App Server did not confirm the admitted service tier before turn dispatch');
      }
      if (unsupportedDeveloperTier) {
        throw failure('APP_SERVER_TEAM_FAST_UNSUPPORTED',
          `Native Codex does not advertise priority for the admitted Developer model ${profile.cliModelId}`);
      }
    }
    if (!credentialBinding && state.developerCredentialBinding === 1 && !state.cancellationRequested &&
        mode !== 'interrupt' && !signal?.aborted) {
      credentialBinding = await bindDeveloperCredential({ scratch: runtimeDirectory(cwd), invoke: credentialOperation });
    }
    signal?.addEventListener('abort', cancelCredentialBinding, { once: true });
    if (signal?.aborted) cancelCredentialBinding();
    if (state.phase === 'thread-created') {
      if (state.policyVerified !== true) throw failure('APP_SERVER_THREAD_POLICY_UNVERIFIED');
      if (signal?.aborted) throw failure('APP_SERVER_TURN_NOT_DISPATCHED');
      connection ??= await open();
      let thread = await readThread(connection, state);
      if (thread.status?.type !== 'idle') throw failure('APP_SERVER_THREAD_NOT_FRESH');
      if (thread.name !== taskTitle) {
        let warning = state.threadNameWarning;
        // Naming is presentation only. Persist the one attempt before sending
        // it so recovery never chases a provider-normalized title or replaces
        // the original thread to repair its display.
        if (state.threadNameAttempted !== true) {
          await makeCheckpoint({ threadNameAttempted: true });
          try { await connection.request('thread/name/set', { threadId: state.threadId, name: taskTitle }); }
          catch (error) {
            warning = 'APP_SERVER_THREAD_NAME_FAILED';
            await makeCheckpoint({ threadNameWarning: warning });
            if (error.reconnectable) {
              connection.close();
              connection = await open();
            }
          }
          // A transport reconnect may restore the optional readback. Any
          // native identity actually returned must still match this attempt.
          for (let read = 0; read < 2; read++) {
            try {
              thread = await readThread(connection, state);
              if (thread.name !== taskTitle) warning ??= 'APP_SERVER_THREAD_NAME_MISMATCH';
              break;
            } catch (error) {
              if (!error.reconnectable && error.code !== 'APP_SERVER_REQUEST_REJECTED') throw error;
              if (error.reconnectable) {
                connection.close();
                connection = await open();
                if (read === 0) continue;
              }
              warning ??= 'APP_SERVER_THREAD_NAME_UNVERIFIED';
              break;
            }
          }
        } else warning ??= 'APP_SERVER_THREAD_NAME_UNVERIFIED';
        if (warning && warning !== state.threadNameWarning) await makeCheckpoint({ threadNameWarning: warning });
      }
      if (thread.status?.type !== 'idle') throw failure('APP_SERVER_THREAD_NOT_FRESH');
      if ((await readTurns(connection, state)).length) throw failure('APP_SERVER_THREAD_NOT_FRESH');
      if (signal?.aborted) throw failure('APP_SERVER_TURN_NOT_DISPATCHED');
      await makeCheckpoint({ phase: 'turn-starting' });
      try {
        const started = (await connection.request('turn/start', {
          // Persist the Desktop project cwd and keep the original attempt as
          // the only execution environment in this same native write.
          cwd: projectRoot ?? cwd, ...(projectRoot ? { environments } : {}),
          model: rootProfile.cliModelId, effort: rootProfile.effort, threadId: state.threadId, ...tierSelection,
          approvalPolicy: 'never', permissions: state.permissionId, clientUserMessageId: state.messageId,
          input: [{ type: 'text', text: inputText, text_elements: [] }],
          ...(teamWorkflow || handoffContract ? {} : { outputSchema: CODEX_RESULT_SCHEMA })
        }))?.turn;
        if (!NATIVE_ID.test(started?.id ?? '')) throw failure('APP_SERVER_TURN_START_UNVERIFIED');
        await makeCheckpoint({ phase: 'turn-started', turnId: started.id });
      } catch (error) {
        if (!error.reconnectable && error.code !== 'APP_SERVER_REQUEST_REJECTED' && error.code !== 'APP_SERVER_TURN_START_UNVERIFIED') throw error;
        // The server can accept input even if the response did not arrive.
        // Preserve the write intent and recover only on the original thread.
        connection.close();
        connection = undefined;
      }
    }

    let unavailableUntil = Date.now() + recoveryMs;
    let stopUntil, dispositionUntil, developerSelection;
    for (;;) {
      if ((mode === 'interrupt' || signal?.aborted) && !state.cancellationRequested) {
        await makeCheckpoint({ cancellationRequested: true });
      }
      if (state.cancellationRequested && stopUntil === undefined) {
        stopUntil = Date.now() + recoveryMs;
        if (state.developerCredentialBinding === 1) {
          // Revoke the original lease before observing native settlement. An
          // uncertain deletion must not prevent interrupting the original turn.
          cancellationLeaseRetired = await (credentialBinding
            ? credentialBinding.close() : credentialOperation('developer-credential-settle', {}))
            .then(() => true, () => false);
        }
      }
      if (Date.now() > (stopUntil ?? unavailableUntil)) {
        throw failure('APP_SERVER_TURN_UNCERTAIN', 'App Server did not settle the original turn within the reconciliation window');
      }
      try {
        connection ??= await open();
        const thread = await readThread(connection, state);
        if (thread.status?.type === 'systemError') throw failure('APP_SERVER_THREAD_UNCERTAIN', 'Native thread reports a system error');
        const inspected = await readExecution(connection, state, executionCache);
        if (inspected.markerVerified) {
          const turn = inspected.turns.at(-1);
          const observed = telemetry.capture(inspected.turns, state);
          if (state.phase === 'turn-starting' || state.latestTurnId !== turn.id) {
            await makeCheckpoint({ phase: 'turn-started', turnId: inspected.turns[0].id, latestTurnId: turn.id, ...observed });
          } else if (observed.unsupportedTier !== state.unsupportedTier ||
              JSON.stringify(observed.codexUsage) !== JSON.stringify(state.codexUsage) ||
              JSON.stringify(observed.codexProfile) !== JSON.stringify(state.codexProfile)) {
            await makeCheckpoint(observed);
          }
          const usedModel = observed.codexUsage.source === APP_SERVER_USAGE_SOURCE && observed.codexUsage.total_tokens > 0;
          if (!teamWorkflow && !reportedDeveloperActivity && (inspected.developerActivity || usedModel)) {
            reportedDeveloperActivity = true;
            onDeveloperActivity?.({ threadId: state.threadId, turnId: state.turnId });
          }
          const goal = await readGoal(connection, state.threadId);
          const descendants = subagentsAllowed || inspected.usedSubagents || state.cancellationRequested ||
            (TERMINAL.has(turn.status) && goal?.status !== 'active')
            ? await readDescendants(connection, state) : [];
          const usedSubagents = inspected.usedSubagents || descendants.length > 0;
          let developerProfileMismatch = false;
          if (teamWorkflow) {
            for (const child of descendants) {
              if (child.parentThreadId !== state.threadId || child.agentRole !== 'developer') continue;
              const selection = inspected.teamStarts.find(item => item.threadId === child.id);
              const turnId = child.latestTurn?.id;
              if (selection?.model && selection.effort && turnId) developerSelection ??= { ...selection, turnId };
              if ((selection?.model && selection.model !== state.model) ||
                  (selection?.effort && selection.effort !== state.effort)) developerProfileMismatch = true;
              if (!reportedDeveloperActivity && turnId && await hasDeveloperActivity(connection, child.id, turnId)) {
                reportedDeveloperActivity = true;
                onDeveloperActivity?.({ threadId: state.threadId, turnId: state.turnId,
                  developerThreadId: child.id, developerTurnId: turnId });
              }
            }
          }
          // A healthy continuing goal or child is ordinary execution. Only loss
          // of verifiable native evidence uses the transport recovery window.
          unavailableUntil = Date.now() + recoveryMs;
          const active = !TERMINAL.has(turn.status) || goal?.status === 'active' ||
            !['idle', 'notLoaded'].includes(thread.status?.type) || descendants.some(descendantActive);
          const unfinished = (teamWorkflow ? [goal] : [goal, ...descendants.map(child => child.goal)])
            .find(item => item && item.status !== 'complete');
          const missingDescendant = inspected.teamStarts.some(item => !descendants.some(child => child.id === item.threadId));
          const readReport = () => inspectNativeReport({
            turns: inspected.turns, descendants, team: !!teamWorkflow || descendants.length > 0, rootId: state.threadId,
            reconciliation: inspected.reconciliationTurnId ? { turnId: inspected.reconciliationTurnId,
              messageId: state.reportReconciliation.messageId } : undefined,
            items: turnId => pages(connection, 'thread/items/list', {
              threadId: state.threadId, turnId, sortDirection: 'desc', limit: 25,
              deferOutput: { commandExecution: true, mcpToolCall: true }
            }, 'APP_SERVER_HISTORY_UNVERIFIED')
          });
          let result;
          let report;
          let lateEvidence, needsReconciliation;
          const reconciliationPending = state.reportReconciliation && !inspected.reconciliationTurnId;
          let reportFailure;
          if (!active && !missingDescendant && turn.status === 'completed' && !state.cancellationRequested) {
            if (handoffContract) {
              try {
                ({ report, lateEvidence, needsReconciliation } = await readReport() ?? {});
              } catch (error) {
                if (error.reconnectable) throw error;
                reportFailure = 'APP_SERVER_REPORT_UNVERIFIED';
              }
            } else {
              try { result = normalizeCodexSemanticResult(JSON.parse(inspected.semanticMessage)); }
              catch { /* An intermediate turn may report progress in ordinary language. */ }
            }
          }
          if (needsReconciliation && !active && !unfinished && !missingDescendant && !developerProfileMismatch &&
              !observed.unsupportedTier && !state.reportReconciliation && teamWorkflow && mode === 'execute' &&
              !state.cancellationRequested && !signal?.aborted &&
              await verifySettled(connection, { ...state, status: turn.status }, thread, descendants, goal,
                async () => JSON.stringify(report) === JSON.stringify((await readReport())?.report))) {
            if (signal?.aborted) continue;
            const request = { messageId: randomUUID(), afterTurnId: turn.id, inputSha256: hash(REPORT_RECONCILIATION_INPUT) };
            await makeCheckpoint({ reportReconciliation: request });
            if (signal?.aborted) {
              await makeCheckpoint({ reportReconciliation: undefined, cancellationRequested: true });
              continue;
            }
            try {
              await connection.request('turn/start', {
                threadId: state.threadId, rootTurnId: state.turnId, parentTurnId: request.afterTurnId,
                clientUserMessageId: request.messageId,
                input: [{ type: 'text', text: REPORT_RECONCILIATION_INPUT, text_elements: [] }]
              });
            } catch (error) {
              if (!error.reconnectable && error.code !== 'APP_SERVER_REQUEST_REJECTED') throw error;
              connection.close();
              connection = undefined;
            }
            dispositionUntil = undefined;
            continue;
          }
          // Historical team attempts retain the old semantic-result boundary.
          // New attempts require attributable final prose and native containment.
          let awaitingDisposition = reconciliationPending || !state.cancellationRequested && turn.status === 'completed' &&
            (handoffContract ? (!report || report.nativeReportPartial) && !unfinished && !reportFailure : teamWorkflow && !result);
          let dispositionFailure = reportFailure;
          if (mode === 'reconcile' && needsReconciliation && !state.reportReconciliation) awaitingDisposition = false;
          if (active || (!awaitingDisposition && !missingDescendant)) dispositionUntil = undefined;
          else {
            dispositionUntil ??= Date.now() + recoveryMs;
            if (Date.now() >= dispositionUntil) {
              if (reconciliationPending) throw failure('APP_SERVER_REPORT_UNVERIFIED',
                'The reserved Coordinator reconciliation was not confirmed in original native history');
              if (report?.nativeReportPartial && !missingDescendant) awaitingDisposition = false;
              else {
                dispositionFailure = handoffContract ? 'APP_SERVER_REPORT_UNVERIFIED' : 'APP_SERVER_TEAM_RESULT_UNVERIFIED';
                if (missingDescendant || !handoffContract) throw failure(dispositionFailure,
                  'Native descendant settlement or the original result is unverified');
                awaitingDisposition = false;
              }
            }
          }
          if (state.cancellationRequested && active) {
            await stopOwnedWork(connection, state, goal, descendants);
          } else if (!active && !awaitingDisposition && !missingDescendant &&
              await verifySettled(connection, { ...state, status: turn.status }, thread, descendants, goal,
                report && (async () => JSON.stringify(report) === JSON.stringify((await readReport())?.report)))) {
            if (signal?.aborted && !state.cancellationRequested) continue;
            const finalTelemetry = telemetry.capture(inspected.turns, state);
            let failureCode;
            if (usedSubagents && !subagentsAllowed) failureCode = 'APP_SERVER_UNAUTHORIZED_SUBAGENTS';
            else if (turn.status !== 'completed') failureCode = `APP_SERVER_TURN_${turn.status.toUpperCase()}`;
            else if (state.cancellationRequested) failureCode = 'APP_SERVER_EXECUTION_INTERRUPTED';
            else if (developerProfileMismatch) failureCode = 'APP_SERVER_TEAM_DEVELOPER_UNVERIFIED';
            else if (finalTelemetry.unsupportedTier) failureCode = 'CODEX_SERVICE_TIER_UNSUPPORTED';
            else if (unfinished && result?.status !== 'blocked') {
              failureCode = 'APP_SERVER_GOAL_' + unfinished.status.replace(/[A-Z]/g, c => '_' + c).toUpperCase();
            } else if (dispositionFailure) failureCode = dispositionFailure;
            else if (report?.nativeReportPartial) failureCode = 'APP_SERVER_REPORT_TIMING_UNVERIFIED';
            else if (!handoffContract && !result) failureCode = 'CODEX_RESULT_INVALID';
            const observedSubagents = inspected.observedSubagents || descendants.length > 0;
            await makeCheckpoint({ phase: 'terminal', status: turn.status, containment: `turn_${turn.status}`,
              ...finalTelemetry, codexProfile: { ...finalTelemetry.codexProfile, subagentsUsed: observedSubagents },
              subagentsUsed: observedSubagents, goalStatus: goal?.status ?? null,
              ...(developerSelection ? { developerSelection } : {}),
              ...(unfinished ? { unfinishedGoal: { threadId: unfinished.threadId, status: unfinished.status } } : {}),
              ...report, ...(failureCode ? { failureCode } : handoffContract ? {} : { result }) });
            return resultFromCheckpoint(state);
          }
          if (dispositionFailure) throw failure(dispositionFailure, 'Native settlement could not be verified');
          if (mode === 'reconcile' && !credentialBinding && !state.cancellationRequested &&
              (!report?.nativeReportPartial || lateEvidence)) {
            throw failure('APP_SERVER_TURN_ACTIVE', 'The admitted native execution has continuing work or settlement is still unverified');
          }
        }
      } catch (error) {
        if (!error.reconnectable && error.code !== 'APP_SERVER_THREAD_NOT_SETTLED') throw error;
        connection?.close();
        connection = undefined;
      }
      await delay(pollMs);
    }
  } catch (error) {
    executionError = error;
    let containment = 'not_required';
    if (error.code === 'APP_SERVER_CHECKPOINT_INVALID' || ['turn-starting', 'turn-started'].includes(state?.phase)) {
      containment = 'unknown';
    } else if (state?.phase === 'terminal' && TERMINAL.has(state.status) && state.containment === `turn_${state.status}`) {
      containment = state.containment;
    }
    error.details = {
      ...error.details,
      containment, childState: containment === 'not_required' ? 'not_started' : state?.turnId ? 'started' : 'unknown',
      executionId: attemptId, appServer: state, codexUsage: normalizeCodexUsage(state?.codexUsage),
      executionWarnings: [
        ...(THREAD_NAME_WARNINGS.has(state?.threadNameWarning) ? [state.threadNameWarning] : []),
        ...(state?.nativeReportTruncated ? [NATIVE_REPORT_TRUNCATED] : [])
      ]
    };
    throw error;
  } finally {
    connection?.close();
    signal?.removeEventListener('abort', cancelCredentialBinding);
    try {
      if (checkpoint?.phase !== 'terminal' && state?.developerCredentialBinding === 1 &&
          state.cancellationRequested && state.phase === 'terminal' && !cancellationLeaseRetired) {
        // Retry any uncertain deletion against protected state. The original
        // close promise deliberately remains idempotent and can still reject.
        await credentialOperation('developer-credential-settle', {});
      } else {
        await credentialBinding?.close();
      }
    }
    catch {
      const error = failure('DEVELOPER_GITHUB_REVOCATION_FAILED');
      error.details = { ...executionError?.details, executionId: attemptId, appServer: state,
        childState: state?.turnId ? 'started' : 'not_started',
        containment: state?.phase === 'terminal' ? state.containment : state?.turnId ? 'unknown' : 'not_required' };
      throw error;
    }
  }
}
