import { execFileSync } from 'node:child_process';
import { isAbsolute, normalize } from 'node:path';
import { pathToFileURL } from 'node:url';
import { connectAppServer, verifyTargetIdentity } from '../controller/src/app-server-connection.mjs';

const nativeId = /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/i;
const taskUrl = /^https:\/\/github\.com\/jresearchsoftware\/codex-relay\/issues\/[1-9][0-9]*$/;
const relayOrigin = /^(?:https:\/\/github\.com\/|git@github\.com:|ssh:\/\/git@github\.com\/)jresearchsoftware\/codex-relay(?:\.git)?$/i;
const subagentSources = ['subAgent', 'subAgentThreadSpawn', 'subAgentOther', 'subAgentCompact', 'subAgentReview'];
const fullAccess = ':danger-full-access';

function requireEvidence(condition, message) {
  if (!condition) throw new Error(message);
}

function checkRequest(request) {
  requireEvidence(request?.route === 'native' && request.target === 'privileged-test' &&
    request.ownerAuthorized === true, 'Explicit owner authorization for Native Privileged TEST is required');
  requireEvidence(['prepare', 'check-coordinator', 'verify-developer'].includes(request.action),
    'Unknown Native Privileged TEST action');
  requireEvidence(taskUrl.test(request.task) && nativeId.test(request.coordinatorThreadId),
    'A canonical Task and exact Coordinator thread ID are required');
  for (const key of ['socketPath', 'codexHome', 'projectRoot', 'worktree']) {
    const path = request[key];
    requireEvidence(typeof path === 'string' && isAbsolute(path) && normalize(path) === path &&
      !/[\r\n\0]/.test(path), `A canonical absolute ${key} is required`);
  }
  requireEvidence(request.projectRoot !== request.worktree && typeof request.environmentId === 'string' &&
    request.environmentId.length > 0 &&
    (request.projectId === null || typeof request.projectId === 'string' && request.projectId.length > 0),
    'Expected App project, environment and distinct managed worktree are required');
  requireEvidence(nativeId.test(request.turnId) && typeof request.input === 'string' &&
    request.input.includes(request.task) && request.input.includes('Task Coordinator') &&
    request.input.includes('Native Privileged TEST'), 'Exact Coordinator turn input and Task binding are required');
  if (request.action === 'verify-developer') {
    requireEvidence(nativeId.test(request.developerThreadId) && typeof request.developerWork === 'string' &&
      request.developerWork.trim() === request.developerWork && request.developerWork.length > 0 &&
      !/[\r\n]/.test(request.developerWork), 'Fresh Developer identity and its bounded work are required');
  }
}

function readGit(cwd, args) {
  try {
    return execFileSync('git', ['-C', cwd, ...args], {
      encoding: 'utf8', timeout: 5000, stdio: ['ignore', 'pipe', 'ignore']
    }).replace(/\n$/, '');
  } catch {
    throw new Error('Git could not read the intended Project Root or managed worktree');
  }
}

function checkWorktree({ projectRoot, worktree }) {
  const args = ['rev-parse', '--path-format=absolute', '--show-toplevel', '--absolute-git-dir', '--git-common-dir'];
  const [projectTop, projectGitDir, projectCommon] = readGit(projectRoot, args).split('\n');
  const [worktreeTop, worktreeGitDir, worktreeCommon] = readGit(worktree, args).split('\n');
  requireEvidence(projectTop === projectRoot && worktreeTop === worktree &&
    projectCommon && worktreeCommon === projectCommon && worktreeGitDir &&
    worktreeGitDir !== projectGitDir && worktreeGitDir !== worktreeCommon,
  'The intended workspace is not a linked worktree of the selected Project Root');
  requireEvidence(relayOrigin.test(readGit(projectRoot, ['config', '--local', '--get', 'remote.origin.url'])),
    'The selected Project Root does not have the canonical Relay origin');
}

function checkThread(thread, binding, developer = false) {
  const threadId = developer ? binding.developerThreadId : binding.coordinatorThreadId;
  const environment = thread?.environments?.[0];
  requireEvidence(thread?.id === threadId &&
    thread.parentThreadId === (developer ? binding.coordinatorThreadId : null) &&
    (developer ? thread.agentRole === 'developer' : thread.projectId === binding.projectId) &&
    (thread.cwd === binding.worktree || thread.cwd === binding.projectRoot) &&
    Array.isArray(thread.environments) && thread.environments.length === 1 &&
    environment?.environmentId === binding.environmentId && environment.cwd === binding.worktree,
  developer ? 'Developer thread, role, parent or environment mismatch' : 'Coordinator thread, project or environment mismatch');
  requireEvidence(['idle', 'active'].includes(thread.status?.type) &&
    !thread.status?.activeFlags?.length, 'Thread is unloaded, unavailable or waiting for approval or input');
  return thread;
}

function prompt(item) {
  if (item.type === 'userMessage' && item.content?.length === 1 && item.content[0]?.type === 'text') {
    return item.content[0].text;
  }
  if (item.type === 'functionCallOutput' && item.kind === 'delegation' && !item.isSteer &&
    typeof item.output === 'string') return item.output;
}

async function turnItems(connection, threadId, turnId) {
  const items = [];
  const seen = new Set();
  let cursor;
  do {
    const page = await connection.request('thread/items/list', {
      threadId, turnId, cursor, sortDirection: 'asc', limit: 25,
      deferOutput: { commandExecution: true, mcpToolCall: true }
    });
    requireEvidence(Array.isArray(page?.data) && page.data.every(row => row?.turnId === turnId && row.item) &&
      (page.nextCursor === null || typeof page.nextCursor === 'string' && page.nextCursor.length && !seen.has(page.nextCursor)),
    'Native assignment or spawn history is unavailable');
    items.push(...page.data.map(row => row.item));
    cursor = page.nextCursor;
    seen.add(cursor);
  } while (cursor);
  return items;
}

async function readFrontier(connection, threadId) {
  const page = await connection.request('thread/turns/list', {
    threadId, sortDirection: 'desc', limit: 1, itemsView: 'notLoaded'
  });
  const turn = page?.data?.[0];
  requireEvidence(nativeId.test(turn?.id), 'Native turn history is unavailable');
  return turn;
}

async function checkQuiet(connection, threadId) {
  const queued = await connection.request('thread/queue/list', { threadId, limit: 1 });
  requireEvidence(queued?.data?.length === 0 && queued.nextCursor === null,
    'Pending Coordinator input or unavailable queue readback requires reconciliation');
  for (const archived of [false, true]) {
    const children = await connection.request('thread/list', {
      ancestorThreadId: threadId, sourceKinds: subagentSources, archived, limit: 1
    });
    requireEvidence(children?.data?.length === 0 && children.nextCursor === null,
      'Existing child or unavailable child inventory requires reconciliation');
  }
}

async function checkCoordinator(connection, binding, expectedStatus, expectedTurnStatus) {
  const threadId = binding.coordinatorThreadId;
  const { thread } = await connection.request('thread/read', { threadId });
  checkThread(thread, binding);
  requireEvidence(thread.status.type === expectedStatus, 'Coordinator status changed before the intended action');
  const turn = await readFrontier(connection, threadId);
  requireEvidence(turn.id === binding.turnId && turn.status === expectedTurnStatus,
    'Coordinator has moved beyond the expected turn or that turn has not settled');
  const items = await turnItems(connection, threadId, turn.id);
  const openingPrompt = items.map(prompt).find(text => text !== undefined);
  requireEvidence(openingPrompt === binding.input, 'Coordinator input does not match the authorized assignment or continuation');
  return items;
}

async function readPolicy(connection, binding, developer = false) {
  const threadId = developer ? binding.developerThreadId : binding.coordinatorThreadId;
  // Rejoin a loaded thread without input or settings overrides.
  const snapshot = await connection.request('thread/resume', { threadId, excludeTurns: true });
  checkThread(snapshot?.thread, binding, developer);
  requireEvidence(typeof snapshot.sandbox?.type === 'string' && typeof snapshot.approvalPolicy === 'string',
    'Effective sandbox and approval policy readback is unavailable');
  return snapshot.sandbox.type === 'dangerFullAccess' && snapshot.approvalPolicy === 'never';
}

async function prepare(connection, binding) {
  const threadId = binding.coordinatorThreadId;
  await checkCoordinator(connection, binding, 'idle', 'completed');
  await checkQuiet(connection, threadId);
  let updated = false;
  if (!await readPolicy(connection, binding)) {
    await checkCoordinator(connection, binding, 'idle', 'completed');
    await checkQuiet(connection, threadId);
    try {
      await connection.request('thread/settings/update', {
        threadId, permissions: fullAccess, approvalPolicy: 'never'
      });
    } catch (error) {
      if (!error.reconnectable) throw error;
      throw new Error('Coordinator settings update has uncertain delivery; read the original thread before any further effect',
        { cause: error });
    }
    updated = true;
  }
  try {
    requireEvidence(await readPolicy(connection, binding), 'Effective mode did not read back as Full Access and never');
    await checkCoordinator(connection, binding, 'idle', 'completed');
    await checkQuiet(connection, threadId);
  } catch (error) {
    throw new Error(`Coordinator policy or assignment readback failed after settings selection. ${error.message}`, { cause: error });
  }
  return { status: 'coordinator-policy-verified', updated };
}

async function verifyDeveloper(connection, binding) {
  const { coordinatorThreadId, developerThreadId } = binding;
  const { thread } = await connection.request('thread/read', { threadId: coordinatorThreadId });
  checkThread(thread, binding);
  const items = await turnItems(connection, coordinatorThreadId, binding.turnId);
  requireEvidence(items.some(item => prompt(item) === binding.input), 'Coordinator continuation input was not observed');
  const starts = items.filter(item => item.type === 'subAgentActivity' && item.kind === 'started')
    .map(item => item.agentThreadId);
  const legacySpawns = items.filter(item => item.type === 'collabAgentToolCall' && item.tool === 'spawnAgent' &&
    item.status === 'completed' && item.senderThreadId === coordinatorThreadId);
  const spawned = new Set([...starts, ...legacySpawns.flatMap(item => item.receiverThreadIds ?? [])]);
  requireEvidence(spawned.size === 1 && spawned.has(developerThreadId),
  'The original continuation did not establish one fresh Developer spawn');
  const child = await connection.request('thread/read', { threadId: developerThreadId });
  checkThread(child?.thread, binding, true);
  const turn = await readFrontier(connection, developerThreadId);
  requireEvidence(turn.rootTurnId === binding.turnId && turn.status === 'completed',
    'Developer readiness turn is incomplete, stale or outside the original continuation');
  const childItems = await turnItems(connection, developerThreadId, turn.id);
  // V2 spawn input is internal agent mail and is not a user-message item in
  // public App Server history. Match the child's receipt in the causal turn.
  const receipt = `Ready for ${binding.task} — ${binding.developerWork}`;
  requireEvidence(childItems.some(item => item.type === 'agentMessage' && item.phase !== 'commentary' &&
    typeof item.text === 'string' && item.text.trim() === receipt),
  'Developer acknowledgement of the assigned work was not observed');
  requireEvidence(await readPolicy(connection, binding, true),
    'Developer readback did not confirm Full Access and never');
  return { status: 'developer-policy-and-assignment-verified', developerThreadId, developerTurnId: turn.id };
}

export async function nativePrivilegedTest(binding) {
  checkRequest(binding);
  checkWorktree(binding);
  const connection = await connectAppServer(binding.socketPath, {
    onNotification() {},
    ownsRequest: () => false
  });
  try {
    verifyTargetIdentity(connection, binding);
    let result;
    if (binding.action === 'prepare') {
      result = await prepare(connection, binding);
    } else if (binding.action === 'check-coordinator') {
      await checkCoordinator(connection, binding, 'active', 'inProgress');
      await checkQuiet(connection, binding.coordinatorThreadId);
      requireEvidence(await readPolicy(connection, binding), 'Coordinator continuation did not retain Full Access and never');
      result = { status: 'coordinator-continuation-verified' };
    } else {
      result = await verifyDeveloper(connection, binding);
    }
    return { task: binding.task, coordinatorThreadId: binding.coordinatorThreadId,
      turnId: binding.turnId, approvalPolicy: 'never', sandbox: 'dangerFullAccess', ...result };
  } finally {
    connection.close();
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  try {
    let source = '';
    for await (const chunk of process.stdin.setEncoding('utf8')) {
      source += chunk;
      requireEvidence(source.length <= 256 * 1024, 'Native TEST request exceeds the input limit');
    }
    let request;
    try { request = JSON.parse(source); }
    catch { throw new Error('Invalid Native TEST request JSON'); }
    console.log(JSON.stringify(await nativePrivilegedTest(request)));
  } catch (error) {
    const code = error.protocolCode ?? error.code;
    console.error(`${error.message}${code ? ` (${code})` : ''}`);
    process.exitCode = 1;
  }
}
