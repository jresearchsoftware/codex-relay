import { createHash, randomUUID } from 'node:crypto';
import { chmod, lstat, mkdir, readdir, realpath, symlink, writeFile } from 'node:fs/promises';
import { basename, dirname, join, resolve } from 'node:path';
import { setTimeout as delay } from 'node:timers/promises';
import { CODEX_RESULT_SCHEMA, normalizeCodexSemanticResult } from '../../runtime/src/codex-result-schema.mjs';
import { connectAppServer } from './app-server-connection.mjs';
import { normalizeCodexUsage } from './codex-usage.mjs';

const NATIVE_ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const TERMINAL = new Set(['completed', 'interrupted', 'failed']);
const POLL_MS = 2000;
const RECOVERY_MS = 60_000;
// Match the automatic CLI worker budget. Reconciliation has its own window.
const TURN_TIMEOUT_MS = 90 * 60 * 1000;
const THREAD_NAME_WARNINGS = new Set([
  'APP_SERVER_THREAD_NAME_FAILED', 'APP_SERVER_THREAD_NAME_MISMATCH', 'APP_SERVER_THREAD_NAME_UNVERIFIED'
]);
const hash = value => createHash('sha256').update(value).digest('hex');
const failure = (code, message = code) => Object.assign(new Error(message), { code });

async function helperReads(serverHome) {
  // Narrow read access to Codex's arg0 helper links and their binaries.
  // Never grant the sandbox access to the server HOME, sessions or auth files.
  const helperRoot = join(serverHome, 'tmp', 'arg0-linux');
  const root = await lstat(helperRoot);
  if (!root.isDirectory() || root.mode & 0o022 || await realpath(helperRoot) !== helperRoot) {
    throw failure('APP_SERVER_RUNTIME_UNQUALIFIED', 'App Server Linux sandbox helpers require a protected native runtime directory');
  }
  const entries = (await readdir(helperRoot, { withFileTypes: true }))
    .filter(entry => entry.isDirectory() && entry.name.startsWith('codex-arg0'));
  if (!entries.length) throw failure('APP_SERVER_RUNTIME_UNQUALIFIED', 'App Server Linux sandbox helper is missing');
  const readable = { [helperRoot]: 'read' };
  for (const entry of entries) {
    const path = join(helperRoot, entry.name, 'codex-linux-sandbox');
    const directory = await lstat(dirname(path));
    const binary = await realpath(path);
    const info = await lstat(binary);
    if (!directory.isDirectory() || directory.mode & 0o022 || !info.isFile() ||
        !['codex', 'codex-linux-sandbox'].includes(basename(binary)) ||
        !(info.mode & 0o111) || info.mode & 0o022) {
      throw failure('APP_SERVER_RUNTIME_UNQUALIFIED', 'App Server Linux sandbox helper executable is unqualified');
    }
    readable[binary] = 'read';
  }
  return readable;
}

async function threadConfiguration(connection, cwd, profile, subagentsAllowed, permissionId, socketPath, toolchainRoot) {
  const effective = (await connection.request('config/read', { cwd, includeLayers: false }))?.config;
  const configuredMcp = effective?.mcp_servers ?? {};
  if (!effective || typeof effective !== 'object' || Array.isArray(effective) ||
      typeof configuredMcp !== 'object' || Array.isArray(configuredMcp)) {
    throw failure('APP_SERVER_CONFIG_UNQUALIFIED', 'App Server did not return effective configuration for isolating inherited tools');
  }
  const filesystem = await helperReads(connection.codexHome).catch(error => {
    if (error.code === 'APP_SERVER_RUNTIME_UNQUALIFIED') throw error;
    throw failure('APP_SERVER_RUNTIME_UNQUALIFIED', 'Relay cannot read the protected App Server Linux sandbox helper paths');
  });
  const scratch = join(cwd, '.git', 'relay-runtime');
  // The controller may run with umask 077. The admitted model identity needs
  // the inherited checkout group to create its own sandbox runtime files.
  await mkdir(scratch, { mode: 0o700 });
  // Match the CLI's task-local OpenSSL defaults before opening the directory
  // to the checkout group. Native tools can start without host OpenSSL config.
  const opensslConfig = join(scratch, 'openssl.cnf');
  await writeFile(opensslConfig, '[req]\ndistinguished_name = req_distinguished_name\n[req_distinguished_name]\n',
    { mode: 0o640, flag: 'wx' });
  await chmod(opensslConfig, 0o640);
  // Debian resolves these public tool names through /etc/alternatives. Use
  // the same /usr targets as the CLI launcher without exposing host /etc.
  const bin = join(scratch, 'bin');
  await mkdir(bin, { mode: 0o750 });
  for (const name of ['cc', 'c++', 'awk']) {
    let target;
    try { target = await realpath(join('/usr/bin', name)); }
    catch (error) {
      if (error.code === 'ENOENT') continue;
      throw error;
    }
    if (target.startsWith('/usr/')) await symlink(target, join(bin, name));
  }
  await chmod(bin, 0o750);
  await chmod(scratch, 0o2770);
  const environment = {
    PATH: [...(toolchainRoot ? [join(toolchainRoot, 'bin')] : []), bin, '/usr/local/bin', '/usr/bin', '/bin'].join(':'),
    HOME: scratch, USERPROFILE: scratch, CODEX_HOME: scratch,
    XDG_CONFIG_HOME: join(scratch, 'config'), XDG_CACHE_HOME: join(scratch, 'cache'),
    XDG_DATA_HOME: join(scratch, 'data'), XDG_STATE_HOME: join(scratch, 'state'),
    CARGO_HOME: join(scratch, 'cache', 'cargo'), TMP: scratch, TEMP: scratch, TMPDIR: scratch,
    LANG: 'C.UTF-8', TZ: 'UTC', OPENSSL_CONF: opensslConfig,
    GIT_CONFIG_NOSYSTEM: '1', GIT_CONFIG_SYSTEM: '/dev/null', GIT_CONFIG_GLOBAL: '/dev/null',
    GIT_CONFIG_COUNT: '1', GIT_CONFIG_KEY_0: 'safe.directory', GIT_CONFIG_VALUE_0: cwd,
    GIT_TERMINAL_PROMPT: '0', GCM_INTERACTIVE: 'Never', GIT_OPTIONAL_LOCKS: '0', GIT_SSH_COMMAND: 'false'
  };
  const environmentNames = Object.keys(environment);
  const clearedEnvironment = Object.fromEntries(Object.keys(effective.shell_environment_policy?.set ?? {})
    .map(name => [name, '']));
  return {
    // Keep literal server keys and a valid transport even for servers defined
    // exclusively in the daemon's CLI layer. Never copy credentials or commands.
    mcp_servers: Object.fromEntries(Object.entries(configuredMcp).map(([name, server]) => [
      name, { enabled: false, ...(server?.url ? { url: 'https://disabled.invalid' } : { command: '/usr/bin/false' }) }
    ])),
    permissions: {
      [permissionId]: {
        filesystem: {
          ':minimal': 'read', '/etc': 'none',
          ':workspace_roots': { '.': 'write', '.git': 'write' },
          ...filesystem, ...(toolchainRoot ? { [toolchainRoot]: 'read' } : {}), [socketPath]: 'none'
        },
        network: { enabled: true }
      }
    },
    default_permissions: permissionId,
    model_reasoning_effort: profile.effort,
    allow_login_shell: false,
    // Legacy notify is independent of the hooks feature and also runs in the host.
    notify: [],
    // Override individual keys so unrelated daemon CLI settings retain their values.
    // Host-owned integrations can use daemon credentials or run outside the turn sandbox.
    'features.apps': false,
    'features.plugins': false,
    'features.hooks': false,
    'features.remote_plugin': false,
    'features.browser_use': false,
    'features.browser_use_external': false,
    'features.browser_use_full_cdp_access': false,
    'features.computer_use': false,
    'features.image_generation': false,
    'features.shell_snapshot': false,
    'features.skill_mcp_dependency_install': false,
    'features.memories': false,
    'features.agent_message_board_mcp': false,
    // Native goals can automatically start another turn on a persistent thread.
    'features.goals': false,
    'features.multi_agent': subagentsAllowed,
    'features.multi_agent_v2': subagentsAllowed,
    'features.use_legacy_landlock': false,
    'agents.enabled': subagentsAllowed,
    shell_environment_policy: {
      inherit: 'none',
      experimental_use_profile: false,
      // Native config merges set entries, then applies a case-insensitive include_only.
      include_only: environmentNames,
      set: { ...clearedEnvironment, ...environment }
    }
  };
}

function verifyStart(started, cwd, profile, permissionId) {
  const t = started?.thread;
  const s = started?.sandbox;
  const [environment, other] = t?.environments ?? [];
  if (!NATIVE_ID.test(t?.id ?? '') || t.ephemeral !== false || t.historyMode !== 'paginated' ||
      t.parentThreadId !== null || t.sessionId !== t.id || t.status?.type !== 'idle' || t.cwd !== cwd ||
      started.cwd !== cwd || started.runtimeWorkspaceRoots?.join('\0') !== cwd ||
      environment?.environmentId !== 'local' || environment.cwd !== cwd || other ||
      environment.runtimeWorkspaceRoots?.join('\0') !== cwd ||
      started.model !== profile.cliModelId || started.reasoningEffort !== profile.effort ||
      started.approvalPolicy !== 'never' || started.activePermissionProfile?.id !== permissionId ||
      started.activePermissionProfile?.extends !== null ||
      s?.type !== 'workspaceWrite' || s.excludeSlashTmp !== true ||
      s.excludeTmpdirEnvVar !== true || !Array.isArray(s.writableRoots) ||
      !s.writableRoots.includes(join(cwd, '.git')) || s.writableRoots.some(path => path !== cwd && path !== join(cwd, '.git'))) {
    throw failure('APP_SERVER_THREAD_POLICY_UNVERIFIED', 'App Server did not confirm the admitted local workspace, profile and permissions');
  }
}

function checkedPage(response, code) {
  if (!Array.isArray(response?.data) ||
      !(response.nextCursor === null || (typeof response.nextCursor === 'string' && response.nextCursor.length))) throw failure(code);
  return response;
}

async function* pages(connection, method, parameters, code) {
  let cursor;
  const seen = new Set();
  do {
    const page = checkedPage(await connection.request(method, { ...parameters, cursor }), code);
    if (seen.has(page.nextCursor)) throw failure(code, 'App Server repeated a pagination cursor');
    cursor = page.nextCursor;
    if (cursor) seen.add(cursor);
    yield page.data;
  } while (cursor);
}

async function verifyNoMcp(connection, threadId) {
  for await (const servers of pages(connection, 'mcpServerStatus/list', {
    threadId, limit: 100, detail: 'toolsAndAuthOnly'
  }, 'APP_SERVER_MCP_UNVERIFIED')) {
    if (servers.some(server => server?.runtimeStatus !== 'disabled')) {
      throw failure('APP_SERVER_MCP_UNVERIFIED', 'App Server did not confirm that inherited MCP tools were disabled for this thread');
    }
  }
}

async function readThread(connection, state) {
  const t = (await connection.request('thread/read', { threadId: state.threadId, includeTurns: false }))?.thread;
  if (t?.id !== state.threadId || t.cwd !== state.cwd || t.ephemeral !== false || t.historyMode !== 'paginated') {
    throw failure('APP_SERVER_THREAD_BINDING_INVALID');
  }
  return t;
}

async function onlyTurn(connection, state) {
  const turns = checkedPage(await connection.request('thread/turns/list', {
    threadId: state.threadId, limit: 2, itemsView: 'notLoaded'
  }), 'APP_SERVER_HISTORY_UNVERIFIED');
  if (turns.nextCursor || turns.data.length > 1 ||
      turns.data.some(turn => !NATIVE_ID.test(turn.id ?? '') || (state.turnId && turn.id !== state.turnId) ||
      !(turn.status === 'inProgress' || TERMINAL.has(turn.status)))) {
    throw failure('APP_SERVER_TURN_BINDING_INVALID', 'App Server thread has unexpected turn history; retain the original attempt for reconciliation');
  }
  return turns.data[0];
}

async function inspectTurn(connection, state, turnId, terminal) {
  let semanticMessage, markerVerified = false, usedSubagents = false;
  for await (const rows of pages(connection, 'thread/items/list', {
    threadId: state.threadId, turnId, sortDirection: 'asc', limit: 25,
    deferOutput: { commandExecution: true, mcpToolCall: true }
  }, 'APP_SERVER_HISTORY_UNVERIFIED')) {
    for (const row of rows) {
      const item = row?.item;
      if (row?.turnId !== turnId || !item || typeof item.type !== 'string') throw failure('APP_SERVER_HISTORY_UNVERIFIED');
      if (item.type === 'userMessage' && !markerVerified) {
        const [content, other] = item.content ?? [];
        if (item.clientId !== state.messageId || content?.type !== 'text' || other ||
            typeof content.text !== 'string' || hash(content.text) !== state.inputSha256) {
          throw failure('APP_SERVER_TURN_BINDING_INVALID', 'App Server did not return the original Relay assignment as the first turn input');
        }
        markerVerified = true;
        if (!terminal) return { markerVerified };
      }
      if (item.type === 'agentMessage' && (item.phase === 'final_answer' || item.phase == null)) semanticMessage = item.text;
      if (item.type === 'subAgentActivity' || item.type === 'collabAgentToolCall') usedSubagents = true;
    }
  }
  return { markerVerified, semanticMessage, usedSubagents };
}

async function verifySettled(connection, state) {
  const descendants = new Set();
  for await (const threads of pages(connection, 'thread/list', {
    ancestorThreadId: state.threadId, limit: 100,
    sourceKinds: ['subAgent', 'subAgentThreadSpawn', 'subAgentOther', 'subAgentCompact', 'subAgentReview']
  }, 'APP_SERVER_DESCENDANTS_UNVERIFIED')) {
    for (const thread of threads) {
      if (!NATIVE_ID.test(thread?.id ?? '') || thread.id === state.threadId ||
          !['idle', 'notLoaded'].includes(thread.status?.type)) {
        throw failure('APP_SERVER_DESCENDANTS_UNVERIFIED', 'App Server has active or unverified descendants of the admitted thread');
      }
      descendants.add(thread.id);
    }
  }
  for (const threadId of [...descendants, state.threadId]) {
    const native = checkedPage(await connection.request('thread/backgroundTerminals/list', { threadId, limit: 1 }),
      'APP_SERVER_TERMINALS_UNVERIFIED');
    if (native.nextCursor || native.data.length) {
      await connection.request('thread/backgroundTerminals/clean', { threadId });
      const after = checkedPage(await connection.request('thread/backgroundTerminals/list', { threadId, limit: 1 }),
        'APP_SERVER_TERMINALS_UNVERIFIED');
      if (after.nextCursor || after.data.length) {
        throw failure('APP_SERVER_TERMINALS_UNVERIFIED', 'App Server still reports background terminals owned by the admitted task');
      }
    }
  }
  const t = await readThread(connection, state);
  if (!['idle', 'notLoaded'].includes(t.status?.type)) {
    throw failure('APP_SERVER_THREAD_NOT_SETTLED', 'App Server thread has not settled after its admitted turn');
  }
  const final = await onlyTurn(connection, state);
  if (final?.status !== state.status) throw failure('APP_SERVER_TURN_BINDING_INVALID');
  return descendants.size > 0;
}

function resultFromCheckpoint(state) {
  const appServer = state;
  const containment = `turn_${state.status}`;
  if (state.failureCode) throw failure(state.failureCode, 'App Server turn settled without a valid successful semantic response');
  return {
    result: { ...normalizeCodexSemanticResult(state.result), threadId: state.threadId, sessionId: state.threadId },
    containment, codexUsage: normalizeCodexUsage(), appServer,
    executionWarnings: THREAD_NAME_WARNINGS.has(state.threadNameWarning) ? [state.threadNameWarning] : []
  };
}

// The caller binds this operation to the protected attempt lock and synchronously
// persists every checkpoint before we send its corresponding write to the server.
export async function executeAppServer(
  { attemptId, target, cwd, taskTitle, profile, subagentsAllowed, inputText, toolchainRoot },
  { checkpoint, saveCheckpoint, signal, mode = 'execute', connect = connectAppServer, pollMs = POLL_MS } = {}
) {
  let state = checkpoint;
  let connection;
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
    if (state && (state.attemptId !== attemptId || state.cwd !== cwd || state.socketPath !== target.socketPath ||
        state.taskTitle !== taskTitle || state.model !== profile.cliModelId || state.effort !== profile.effort ||
        state.subagentsAllowed !== subagentsAllowed ||
        state.inputSha256 !== hash(inputText) || !NATIVE_ID.test(state.messageId ?? '') ||
        typeof state.serverHome !== 'string' || !state.serverHome.startsWith('/') ||
      (['turn-starting', 'turn-started'].includes(state.phase) && !Number.isSafeInteger(state.turnDeadline)) ||
        !['thread-starting', 'thread-created', 'turn-starting', 'turn-started', 'terminal'].includes(state.phase) ||
        (state.phase !== 'thread-starting' && !NATIVE_ID.test(state.threadId ?? '')) ||
        (['turn-started', 'terminal'].includes(state.phase) && !NATIVE_ID.test(state.turnId ?? '')))) {
      throw failure('APP_SERVER_CHECKPOINT_INVALID');
    }
    if (state?.phase === 'terminal') {
      if (!TERMINAL.has(state.status) || state.containment !== `turn_${state.status}`) throw failure('APP_SERVER_CHECKPOINT_INVALID');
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
        onNotification: () => {},
        ownsRequest: params => !!state?.threadId && params?.threadId === state.threadId
      });
      if (state && client.codexHome !== state.serverHome) {
        client.close();
        throw failure('APP_SERVER_INSTANCE_MISMATCH', 'App Server did not return the original protected server identity');
      }
      return client;
    };
    if (!state) {
      if (signal?.aborted) throw failure('APP_SERVER_TURN_NOT_DISPATCHED');
      if (await realpath(cwd) !== cwd || resolve(cwd) !== cwd) throw failure('APP_SERVER_WORKSPACE_UNQUALIFIED');
      connection = await open();
      const messageId = randomUUID();
      const permissionId = `relay_${messageId.replaceAll('-', '')}`;
      const config = await threadConfiguration(connection, cwd, profile, subagentsAllowed, permissionId, target.socketPath, toolchainRoot);
      await makeCheckpoint({ attemptId, socketPath: target.socketPath, serverHome: connection.codexHome, cwd,
        messageId, inputSha256: hash(inputText), phase: 'thread-starting', taskTitle,
        model: profile.cliModelId, effort: profile.effort, subagentsAllowed });
      const started = await connection.request('thread/start', {
        cwd, model: profile.cliModelId, allowProviderModelFallback: false, runtimeWorkspaceRoots: [cwd],
        environments: [{ environmentId: 'local', cwd, runtimeWorkspaceRoots: [cwd] }],
        permissions: permissionId, approvalPolicy: 'never', config, ephemeral: false, historyMode: 'paginated',
        daybreakEnabled: false, daybreakProgramPropagationEnrolled: false
      });
      if (NATIVE_ID.test(started?.thread?.id ?? '')) {
        await makeCheckpoint({ phase: 'thread-created', threadId: started.thread.id, permissionId });
      }
      verifyStart(started, cwd, profile, permissionId);
      await verifyNoMcp(connection, state.threadId);
      await makeCheckpoint({ policyVerified: true });
    }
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
      if (await onlyTurn(connection, state)) throw failure('APP_SERVER_THREAD_NOT_FRESH');
      if (signal?.aborted) throw failure('APP_SERVER_TURN_NOT_DISPATCHED');
      await makeCheckpoint({ phase: 'turn-starting', turnDeadline: Date.now() + TURN_TIMEOUT_MS });
      try {
        const started = (await connection.request('turn/start', {
          cwd, model: profile.cliModelId, effort: profile.effort, threadId: state.threadId,
          approvalPolicy: 'never', permissions: state.permissionId, clientUserMessageId: state.messageId,
          input: [{ type: 'text', text: inputText, text_elements: [] }], outputSchema: CODEX_RESULT_SCHEMA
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

    let unavailableUntil = Date.now() + RECOVERY_MS;
    let stopUntil;
    let interruptSent = false;
    for (;;) {
      if (mode === 'interrupt' || signal?.aborted || Date.now() >= state.turnDeadline) stopUntil ??= Date.now() + RECOVERY_MS;
      if (Date.now() > (stopUntil ?? unavailableUntil)) {
        throw failure('APP_SERVER_TURN_UNCERTAIN', 'App Server did not settle the original turn within the reconciliation window');
      }
      try {
        connection ??= await open();
        await readThread(connection, state);
        const turn = await onlyTurn(connection, state);
        if (turn) {
          const terminal = TERMINAL.has(turn.status);
          const inspected = await inspectTurn(connection, state, turn.id, terminal);
          if (inspected.markerVerified) {
            if (state.phase === 'turn-starting') await makeCheckpoint({ phase: 'turn-started', turnId: turn.id });
            if (terminal) {
              const descendantsUsed = await verifySettled(connection, { ...state, status: turn.status });
              const usedSubagents = descendantsUsed || inspected.usedSubagents;
              let result, failureCode;
              if (usedSubagents && !subagentsAllowed) failureCode = 'APP_SERVER_UNAUTHORIZED_SUBAGENTS';
              else if (turn.status !== 'completed') failureCode = `APP_SERVER_TURN_${turn.status.toUpperCase()}`;
              else {
                try { result = normalizeCodexSemanticResult(JSON.parse(inspected.semanticMessage)); }
                catch { failureCode = 'CODEX_RESULT_INVALID'; }
              }
              await makeCheckpoint({ phase: 'terminal', status: turn.status, containment: `turn_${turn.status}`,
                subagentsUsed: usedSubagents, ...(result ? { result } : { failureCode }) });
              return resultFromCheckpoint(state);
            }
            if (stopUntil && !interruptSent) {
              interruptSent = true;
              try { await connection.request('turn/interrupt', { threadId: state.threadId, turnId: state.turnId }); }
              catch (error) {
                if (!error.reconnectable && error.code !== 'APP_SERVER_REQUEST_REJECTED') throw error;
                connection.close();
                connection = undefined;
              }
            }
            if (mode === 'reconcile' && !stopUntil) {
              throw failure('APP_SERVER_TURN_ACTIVE', 'The original App Server turn is still active');
            }
            unavailableUntil = Date.now() + RECOVERY_MS;
          }
        }
      } catch (error) {
        if (!error.reconnectable && !['APP_SERVER_THREAD_NOT_SETTLED', 'APP_SERVER_DESCENDANTS_UNVERIFIED'].includes(error.code)) throw error;
        connection?.close();
        connection = undefined;
      }
      await delay(pollMs);
    }
  } catch (error) {
    let containment = 'not_required';
    if (error.code === 'APP_SERVER_CHECKPOINT_INVALID' || ['turn-starting', 'turn-started'].includes(state?.phase)) {
      containment = 'unknown';
    } else if (state?.phase === 'terminal' && TERMINAL.has(state.status) && state.containment === `turn_${state.status}`) {
      containment = state.containment;
    }
    error.details = {
      ...error.details,
      containment, childState: containment === 'not_required' ? 'not_started' : state?.turnId ? 'started' : 'unknown',
      executionId: attemptId, appServer: state,
      executionWarnings: THREAD_NAME_WARNINGS.has(state?.threadNameWarning) ? [state.threadNameWarning] : []
    };
    throw error;
  } finally {
    connection?.close();
  }
}
