import assert from 'node:assert/strict';
import test from 'node:test';
import { deliverCoordinatorWake } from '../src/app-server-coordinator.mjs';

const threadId = '02200000-0000-7000-8000-000000000001';
const developerThreadId = '02200000-0000-7000-8000-000000000002';
const turnId = '02200000-0000-7000-8000-000000000003';
const projectRoot = '/srv/relay-project';
const baseEvent = { repository: 'example-org/test', task: 315, runId: 123 };
const developerEvent = { ...baseEvent, kind: 'developer-activity', attemptId: 'run-123',
  developerThreadId, developerTurnId: turnId };

function fixture({ status = 'idle', cwd = projectRoot, loseReply = false, resumeFails = false } = {}) {
  const methods = [];
  const reservations = new Set();
  const pending = [];
  const history = [];
  let connectionCount = 0;
  const thread = () => ({ id: threadId, cwd, ephemeral: false, attachedToThreadId: null,
    parentThreadId: null, status: { type: status } });
  function consume() {
    for (const queued of pending.splice(0)) {
      history.push({ turnId, item: { type: 'userMessage', id: queued.id,
        clientId: queued.clientUserMessageId, content: queued.input } });
    }
  }
  const connect = async () => {
    connectionCount++;
    return {
      async request(method, params) {
        methods.push(method);
        assert.equal(params.threadId, threadId);
        if (method === 'thread/read') return { thread: thread() };
        if (method === 'thread/queue/list') return { data: pending.slice(), nextCursor: null };
        if (method === 'thread/items/list') {
          // Retained history may span several native pages.
          return params.cursor ? { data: history.slice(), nextCursor: null } : { data: [], nextCursor: 'history' };
        }
        if (method === 'thread/queue/add') {
          assert.ok(reservations.has(params.clientUserMessageId));
          const queuedSubmission = { ...params, id: 'queued-id' };
          pending.push(queuedSubmission);
          if (status === 'idle') consume();
          if (loseReply) throw new Error('injected loss');
          return { queuedSubmission };
        }
        if (method === 'thread/resume') {
          assert.deepEqual(params, { threadId, excludeTurns: true });
          if (resumeFails) throw new Error('injected refusal');
          status = 'idle';
          consume();
          return { thread: thread() };
        }
        assert.fail(`unexpected call ${method}`);
      },
      close() {}
    };
  };
  const reserve = async ({ messageId }) => {
    if (reservations.has(messageId)) return false;
    reservations.add(messageId);
    return true;
  };
  return {
    deliver: (options = {}) => deliverCoordinatorWake({ socketPath: '/run/relay/control.sock', projectRoot, threadId,
      event: developerEvent, reserve, connect, ...options }),
    methods, reservations, pending, history, connections: () => connectionCount
  };
}

test('lost enqueue response reconciles with the original consumed item across connections', async () => {
  const target = fixture({ loseReply: true });
  const returned = await target.deliver();
  assert.equal(returned.status, 'consumed');
  assert.equal(returned.turnId, turnId);
  assert.equal(target.connections(), 2);
  assert.deepEqual(await target.deliver({ reserve: undefined }), returned);
  assert.deepEqual(await target.deliver(), returned);
  assert.equal(target.methods.filter(method => method === 'thread/queue/add').length, 1);
  assert.equal(target.history.length, 1);
});

test('uncertain send reservation suppresses enqueue even with empty native readback', async () => {
  const target = fixture();
  const first = await target.deliver({ reserve: undefined });
  assert.equal(first.status, 'unobserved');
  target.reservations.add(first.messageId);
  assert.deepEqual(await target.deliver(), { ...first, status: 'uncertain' });
  assert.ok(!target.methods.includes('thread/queue/add'));
});

test('concurrent producers sharing an intent can enqueue only once', async () => {
  const target = fixture();
  await Promise.all([target.deliver(), target.deliver()]);
  assert.equal(target.methods.filter(method => method === 'thread/queue/add').length, 1);
  assert.equal(target.history.length, 1);
  assert.equal((await target.deliver({ reserve: undefined })).status, 'consumed');
});

test('saved recipient resumes by exact ID and readback preserves the resulting turn', async () => {
  const target = fixture({ status: 'notLoaded' });
  const returned = await target.deliver();
  assert.equal(returned.resume, 'acknowledged');
  assert.equal(returned.status, 'consumed');
  assert.equal(returned.turnId, turnId);
  assert.equal(target.pending.length, 0);
  assert.equal(target.history.length, 1);
});

test('refused cold resume leaves one recoverable queue item', async () => {
  const target = fixture({ status: 'notLoaded', resumeFails: true });
  const returned = await target.deliver();
  assert.equal(returned.status, 'pending');
  assert.equal(returned.resume, 'unconfirmed');
  assert.equal((await target.deliver({ reserve: undefined })).status, 'pending');
  assert.equal(target.pending.length, 1);
  assert.equal(target.methods.filter(method => method === 'thread/resume').length, 1);
});

test('wrong folder, self-wake, and changed native input do not trigger another send', async () => {
  const foreign = fixture({ cwd: '/srv/other-project' });
  await assert.rejects(foreign.deliver(), { code: 'COORDINATOR_WAKE_DESTINATION_UNVERIFIED' });
  assert.deepEqual(foreign.methods, ['thread/read']);
  const target = fixture();
  await assert.rejects(target.deliver({ event: { ...developerEvent, developerThreadId: threadId } }),
    { code: 'COORDINATOR_WAKE_EVENT_INVALID' });
  await assert.rejects(target.deliver({ event: { ...developerEvent, runId: 456 } }),
    { code: 'COORDINATOR_WAKE_EVENT_INVALID' });
  assert.equal(target.connections(), 0);
  await target.deliver();
  target.history[0].item.content[0].text = 'Unrelated input';
  await assert.rejects(target.deliver(), { code: 'COORDINATOR_WAKE_IDENTITY_CONFLICT' });
  assert.equal(target.methods.filter(method => method === 'thread/queue/add').length, 1);
});

test('each lifecycle reference produces distinct fixed readback input', async () => {
  const target = fixture();
  const events = [
    { ...baseEvent, kind: 'pre-start-stop' },
    { ...baseEvent, kind: 'manual-handoff', attemptId: 'run-123', target: 'issue', number: 315, commentId: 983 },
    { ...baseEvent, kind: 'writer-outcome', attemptId: 'run-123', target: 'pull_request', number: 400, commentId: 984 }
  ];
  const ids = await Promise.all(events.map(async event => (await target.deliver({ event })).messageId));
  assert.equal(new Set(ids).size, events.length);
  for (const { kind } of events) {
    const text = target.history.map(row => row.item.content[0].text).find(value => value.includes(`(${kind})`));
    assert.match(text, /Task #315, routing run 123/);
    assert.match(text, /grants no authority to launch/);
  }
});
