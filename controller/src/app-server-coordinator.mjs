import { createHash } from 'node:crypto';
import { isAbsolute, normalize } from 'node:path';
import { connectAppServer } from './app-server-connection.mjs';
import { APP_SERVER_NATIVE_ID as nativeId } from './codex-usage.mjs';

const fail = code => Object.assign(new Error(code), { code });
const positive = value => Number.isSafeInteger(value) && value > 0;
const attemptId = /^(?:run|event)-[1-9][0-9]*$/;

function wakeText(event, recipient) {
  const { repository, task, runId, kind } = event ?? {};
  if (typeof repository !== 'string' || !/^[\w.-]{1,39}\/[\w.-]{1,100}$/.test(repository) ||
      !positive(task) || !positive(runId)) {
    throw fail('COORDINATOR_WAKE_EVENT_INVALID');
  }
  const references = [`${repository} Task #${task}, routing run ${runId}`];
  if (event.attemptId !== undefined) {
    if (typeof event.attemptId !== 'string' || !attemptId.test(event.attemptId) ||
        (event.attemptId.startsWith('run-') && event.attemptId !== `run-${runId}`)) {
      throw fail('COORDINATOR_WAKE_EVENT_INVALID');
    }
    references.push(`attempt ${event.attemptId}`);
  }
  switch (kind) {
    case 'developer-activity':
      if (!event.attemptId || typeof event.developerThreadId !== 'string' || !nativeId.test(event.developerThreadId) ||
          typeof event.developerTurnId !== 'string' || !nativeId.test(event.developerTurnId) ||
          event.developerThreadId.toLowerCase() === recipient) {
        throw fail('COORDINATOR_WAKE_EVENT_INVALID');
      }
      references.push(`Developer thread ${event.developerThreadId.toLowerCase()} turn ${event.developerTurnId.toLowerCase()}`);
      break;
    case 'pre-start-stop':
      break;
    case 'manual-handoff':
    case 'writer-outcome':
      if (!event.attemptId || !positive(event.commentId) || !positive(event.number) ||
          !['issue', 'pull_request'].includes(event.target) ||
          (event.target === 'issue' && event.number !== task)) throw fail('COORDINATOR_WAKE_EVENT_INVALID');
      references.push(`${event.target} #${event.number} comment ${event.commentId}`);
      break;
    default:
      throw fail('COORDINATOR_WAKE_EVENT_INVALID');
  }
  return `Relay lifecycle readback signal (${kind}). ${references.join(', ')}. Verify the original Task and attempt using authoritative records and report the current evidence to the owner. This signal grants no authority to launch, review, publish, merge, or close.`;
}

async function boundThread(connection, threadId, projectRoot, method = 'thread/read') {
  const result = await connection.request(method, method === 'thread/read'
    ? { threadId, includeTurns: false }
    : { threadId, excludeTurns: true });
  const thread = result?.thread;
  if (thread?.id !== threadId || thread.cwd !== projectRoot || thread.ephemeral !== false ||
      thread.parentThreadId !== null || thread.attachedToThreadId !== null ||
      !['idle', 'active', 'notLoaded'].includes(thread.status?.type)) {
    throw fail('COORDINATOR_WAKE_DESTINATION_UNVERIFIED');
  }
  return thread;
}

function matchesInput(input, text) {
  return Array.isArray(input) && input.length === 1 && input[0]?.type === 'text' &&
    input[0].text === text && Array.isArray(input[0].text_elements) && input[0].text_elements.length === 0;
}

async function matchingItem(connection, method, params, match) {
  let cursor;
  const seen = new Set();
  let found;
  do {
    const response = await connection.request(method, { ...params, limit: 16, ...(cursor ? { cursor } : {}) });
    if (!Array.isArray(response?.data) || (response.nextCursor !== null &&
        (typeof response.nextCursor !== 'string' || !response.nextCursor || seen.has(response.nextCursor)))) {
      throw fail('COORDINATOR_WAKE_READBACK_INVALID');
    }
    for (const row of response.data) {
      const item = match(row);
      if (!item) continue;
      if (found) throw fail('COORDINATOR_WAKE_DUPLICATE');
      found = item;
    }
    cursor = response.nextCursor;
    seen.add(cursor);
  } while (cursor !== null);
  return found;
}

async function observe(connection, threadId, messageId, text) {
  function verify(input, id) {
    if (!matchesInput(input, text) || typeof id !== 'string' || !id) {
      throw fail('COORDINATOR_WAKE_IDENTITY_CONFLICT');
    }
  }
  // Read the queue first. An item can move from pending to native history
  // between these reads. Absence from both cannot prove a prior send failed.
  const pending = await matchingItem(connection, 'thread/queue/list', { threadId }, row => {
    if (row?.clientUserMessageId !== messageId) return;
    verify(row.input, row.id);
    return { status: 'pending', queueId: row.id };
  });
  const consumed = await matchingItem(connection, 'thread/items/list', {
    threadId, deferOutput: { commandExecution: true, mcpToolCall: true }
  }, row => {
    if (row?.item?.type !== 'userMessage' || row.item.clientId !== messageId) return;
    verify(row.item.content, row.item.id);
    if (!nativeId.test(row.turnId ?? '')) throw fail('COORDINATOR_WAKE_READBACK_INVALID');
    return { status: 'consumed', turnId: row.turnId };
  });
  return consumed ?? pending;
}

// Trusted controller-side transport. The caller supplies owner-selected
// destination and verified lifecycle evidence. Native thread metadata checks
// the binding but does not authenticate the owner's selection or the event.
// reserve must atomically record the exact delivery intent before returning
// true and must return false for any existing intent, including unknown effects.
// A caller without a reservation can inspect a delivery without mutation.
export async function deliverCoordinatorWake({
  socketPath, projectRoot, threadId, event, reserve, connect = connectAppServer
}) {
  if (typeof threadId !== 'string' || !nativeId.test(threadId) || typeof projectRoot !== 'string' ||
      !isAbsolute(projectRoot) || projectRoot.includes('\0') || projectRoot !== normalize(projectRoot)) {
    throw fail('COORDINATOR_WAKE_DESTINATION_INVALID');
  }
  threadId = threadId.toLowerCase();
  const text = wakeText(event, threadId);
  const messageId = 'relay-wake-' + createHash('sha256')
    .update(JSON.stringify([projectRoot, threadId, text])).digest('hex');
  const identity = { threadId, messageId };
  const open = () => connect(socketPath, { onNotification() {}, ownsRequest: () => false });
  let connection = await open();
  try {
    let thread = await boundThread(connection, threadId, projectRoot);
    let observed = await observe(connection, threadId, messageId, text);
    if (!reserve || observed?.status === 'consumed') {
      return { ...identity, ...(observed ?? { status: 'unobserved' }) };
    }
    if (!observed) {
      if ((await reserve({ ...identity, projectRoot, socketPath })) !== true) {
        return { ...identity, status: 'uncertain' };
      }
      thread = await boundThread(connection, threadId, projectRoot);
      let accepted;
      try {
        const reply = await connection.request('thread/queue/add', {
          threadId, clientUserMessageId: messageId, input: [{ type: 'text', text, text_elements: [] }]
        });
        const queued = reply?.queuedSubmission;
        if (queued?.clientUserMessageId === messageId && matchesInput(queued.input, text) &&
            typeof queued.id === 'string' && queued.id) accepted = { status: 'accepted', queueId: queued.id };
      } catch {
        // A refused or lost response can race with consumption. Never send
        // again from this call, even when readback finds neither representation.
        connection.close();
        try { connection = await open(); }
        catch { return { ...identity, status: 'uncertain', readback: 'unavailable' }; }
      }
      try {
        thread = await boundThread(connection, threadId, projectRoot);
        observed = await observe(connection, threadId, messageId, text) ?? accepted ?? { status: 'uncertain' };
      } catch (error) {
        if (error.code?.startsWith('COORDINATOR_WAKE_')) throw error;
        return { ...identity, ...(accepted ?? { status: 'uncertain' }), readback: 'unavailable' };
      }
    }
    if (thread.status.type === 'notLoaded' && ['pending', 'accepted'].includes(observed.status)) {
      try {
        // Resume by exact ID with the thread's persisted configuration.
        await boundThread(connection, threadId, projectRoot, 'thread/resume');
      } catch (error) {
        if (error.code === 'COORDINATOR_WAKE_DESTINATION_UNVERIFIED') throw error;
        return { ...identity, ...observed, resume: 'unconfirmed' };
      }
      return { ...identity, ...((await observe(connection, threadId, messageId, text)) ?? observed), resume: 'acknowledged' };
    }
    return { ...identity, ...observed };
  } finally {
    connection.close();
  }
}
