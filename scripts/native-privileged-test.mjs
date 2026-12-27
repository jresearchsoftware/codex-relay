import { isAbsolute, normalize } from 'node:path';
import { pathToFileURL } from 'node:url';
import { connectAppServer, verifyTargetIdentity } from '../controller/src/app-server-connection.mjs';

const nativeId = /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/i;
const fullAccess = ':danger-full-access';

function requireEvidence(condition, message) {
  if (!condition) throw new Error(message);
}

function checkRequest(request) {
  requireEvidence(request?.route === 'native' && request.target === 'privileged-test' &&
    request.ownerAuthorized === true, 'Explicit owner authorization for Native Privileged TEST is required');
  requireEvidence(request.action === 'prepare', 'Unknown Native Privileged TEST action');
  requireEvidence(nativeId.test(request.threadId), 'An exact native thread ID is required');
  for (const key of ['socketPath', 'codexHome', 'projectRoot', 'worktree']) {
    const path = request[key];
    requireEvidence(typeof path === 'string' && isAbsolute(path) && normalize(path) === path &&
      !/[\r\n\0]/.test(path), `A canonical absolute ${key} is required`);
  }
  requireEvidence(request.projectRoot !== request.worktree && typeof request.environmentId === 'string' &&
    request.environmentId.length > 0 &&
    (request.projectId === null || typeof request.projectId === 'string' && request.projectId.length > 0),
    'Expected App project, environment and distinct workspace paths are required');
}

function checkThread(thread, binding) {
  const environment = thread?.environments?.[0];
  requireEvidence(thread?.id === binding.threadId && thread.projectId === binding.projectId &&
    (thread.cwd === binding.worktree || thread.cwd === binding.projectRoot) &&
    Array.isArray(thread.environments) && thread.environments.length === 1 &&
    environment?.environmentId === binding.environmentId && environment.cwd === binding.worktree,
  'Thread, project or workspace mismatch');
  requireEvidence(thread.status?.type === 'idle' && !thread.status?.activeFlags?.length,
    'Thread is not loaded and idle, or is waiting for approval or input');
}

async function checkQueue(connection, threadId) {
  const queued = await connection.request('thread/queue/list', { threadId, limit: 1 });
  requireEvidence(Array.isArray(queued?.data) && queued.data.length === 0 && queued.nextCursor === null,
    'Pending thread input or unavailable queue readback requires reconciliation');
}

async function checkIdle(connection, binding) {
  const { thread } = await connection.request('thread/read', { threadId: binding.threadId });
  checkThread(thread, binding);
}

async function readPolicy(connection, binding) {
  // Rejoin a loaded thread without input or settings overrides.
  const snapshot = await connection.request('thread/resume', { threadId: binding.threadId, excludeTurns: true });
  checkThread(snapshot?.thread, binding);
  requireEvidence(typeof snapshot.sandbox?.type === 'string' && typeof snapshot.approvalPolicy === 'string',
    'Effective sandbox and approval policy readback is unavailable');
  return snapshot.sandbox.type === 'dangerFullAccess' && snapshot.approvalPolicy === 'never';
}

async function prepare(connection, binding) {
  const { threadId } = binding;
  // Avoid rejoining an unloaded or working thread to inspect its policy.
  await checkIdle(connection, binding);
  let updated = false;
  if (await readPolicy(connection, binding)) {
    await checkQueue(connection, threadId);
  } else {
    // Work may have arrived while effective policy was being read.
    await checkIdle(connection, binding);
    await checkQueue(connection, threadId);
    try {
      await connection.request('thread/settings/update', {
        threadId, permissions: fullAccess, approvalPolicy: 'never'
      });
    } catch (error) {
      if (!error.reconnectable) throw error;
      throw new Error('Thread settings update has uncertain delivery; read the original thread before any further effect',
        { cause: error });
    }
    updated = true;
    try {
      requireEvidence(await readPolicy(connection, binding), 'Effective mode did not read back as Full Access and never');
      await checkQueue(connection, threadId);
    } catch (error) {
      throw new Error(`Thread policy or idle readback failed after settings selection. ${error.message}`, { cause: error });
    }
  }
  return { status: 'thread-policy-verified', updated };
}

export async function nativePrivilegedTest(binding) {
  checkRequest(binding);
  const connection = await connectAppServer(binding.socketPath, {
    onNotification() {},
    ownsRequest: () => false
  });
  try {
    verifyTargetIdentity(connection, binding);
    return { threadId: binding.threadId, approvalPolicy: 'never', sandbox: 'dangerFullAccess',
      ...await prepare(connection, binding) };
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
