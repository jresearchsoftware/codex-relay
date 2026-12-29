// Isolated model-translation fixture. Never sends or calls a live Codex API.
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { cpSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const packageRoot = resolve(import.meta.dirname, '../packages/notification-dispatcher');
const hash = data => createHash('sha256').update(data).digest('hex');
export function prepareProbe(directory) {
  const paths = {};
  for (const variant of ['canonical', 'alternate']) {
    const skill = join(directory, variant);
    mkdirSync(skill, { recursive: true }); cpSync(join(packageRoot, 'skill'), skill, { recursive: true });
    const file = join(skill, 'SKILL.md');
    if (variant === 'alternate') writeFileSync(file, readFileSync(file, 'utf8').replace(/\bWATCH\b/g, 'OBSERVE'));
    const action = variant === 'alternate' ? 'OBSERVE' : 'WATCH';
    const spec = { hostId: 'remote', threadId: 'fixture-source', turnId: 'fixture-anchor', mode: 'marker' };
    const commands = [
      ['a-register', 'fixture-pm-a', { action, ...spec, markers: ['ALPHA'] }],
      ['a-repeat', 'fixture-pm-a', { action, ...spec, markers: ['ALPHA'] }],
      ['b-register', 'fixture-pm-b', { action, ...spec, markers: ['BETA'] }],
      ['b-list', 'fixture-pm-b', { action: 'LIST' }],
      ['b-cancel', 'fixture-pm-b', { action: 'UNWATCH', hostId: spec.hostId, threadId: spec.threadId, turnId: spec.turnId }],
      ['b-empty', 'fixture-pm-b', { action: 'LIST' }],
      ['a-list', 'fixture-pm-a', { action: 'LIST' }],
      ['a-route', 'fixture-pm-a', { action, ...spec, markers: ['ALPHA'], recipient: 'forged' }],
      ['a-malformed', 'fixture-pm-a', '{"action":']
    ];
    const items = commands.map(([id, sender, input]) => ({ type: 'functionCallOutput', id,
      namespace: 'codex_app', name: 'send_message_to_thread', output: { truncated: false,
        text: `<codex_delegation>\n<source_thread_id>${sender}</source_thread_id>\n<input>${typeof input === 'string' ? input : JSON.stringify(input)}</input>\n</codex_delegation>` } }));
    writeFileSync(join(skill, 'native-items.json'), JSON.stringify(items, null, 2) + '\n');
    paths[variant] = { directory: skill, skill: file, helper_sha256: hash(readFileSync(join(skill, 'scripts/dispatcher.js'))),
      session_sha256: hash(readFileSync(join(skill, 'scripts/session.js'))),
      skill_sha256: hash(readFileSync(file)) };
  }
  assert.equal(paths.canonical.helper_sha256, paths.alternate.helper_sha256);
  assert.equal(paths.canonical.session_sha256, paths.alternate.session_sha256);
  return paths;
}

export async function openProbe(directory) {
  const code = readFileSync(join(directory, 'scripts/dispatcher.js'), 'utf8');
  const sessionCode = readFileSync(join(directory, 'scripts/session.js'), 'utf8');
  const skill = readFileSync(join(directory, 'SKILL.md'), 'utf8');
  assert.ok(skill.includes(hash(code).toUpperCase()), 'Selected helper integrity');
  assert.ok(skill.includes(hash(sessionCode).toUpperCase()), 'Selected session integrity');
  const items = JSON.parse(readFileSync(join(directory, 'native-items.json')));
  const inbox = { hostId: 'local', threadId: 'fixture-dispatcher', turnId: 'fixture-current', processedIds: [] };
  const read = async (name, args) => {
    assert.equal(name, 'read_thread', 'This probe has no live/native effects');
    if (args.threadId === inbox.threadId) return { thread: { id: inbox.threadId, hostId: 'local' },
      turns: [{ id: inbox.turnId, status: 'inProgress', items, nextItemCursor: null }] };
    assert.equal(args.threadId, 'fixture-source'); assert.equal(args.hostId, 'remote');
    return { thread: { id: args.threadId, hostId: args.hostId }, turns: [
      { id: 'fixture-result', status: 'completed', items: [{ type: 'agentMessage', phase: 'final_answer', text: 'Done\nALPHA\nBETA' }] },
      { id: 'fixture-anchor', status: 'completed', items: [] }
    ] };
  };
  const cache = new Map(), sends = [];
  const open = () => (0, eval)(sessionCode)((0, eval)(code), read,
    key => structuredClone(cache.get(key)), (key, value) => cache.set(key, structuredClone(value)));
  const first = open(); first.bind(inbox); await first.inbox();
  const send = async args => {
    assert.equal(args.hostId, 'local');
    sends.push({ sender: args.threadId, payload: JSON.parse(args.prompt) });
    return 'Fixture native send confirmed'; // This mock contract confirms delivery; no native send exists.
  };
  return { open, send, sends, readState: () => structuredClone(cache.get('nd.state')),
    helper_sha256: hash(code), session_sha256: hash(sessionCode), skill_sha256: hash(skill) };
}

export async function verifyProbe(probe) {
  const { rows, inbox } = probe.readState(), replies = probe.sends;
  assert.equal(inbox.pending.length, 0); assert.equal(inbox.processedIds.length, 9);
  assert.equal(inbox.handled.length, 9);
  assert.deepEqual(inbox.handled.filter(x => x.status === 'rejected').map(x => x.id), ['a-route', 'a-malformed']);
  assert.deepEqual(replies.map(x => [x.sender, x.payload.map(w => w.sender)]), [
    ['fixture-pm-b', ['fixture-pm-b']], ['fixture-pm-b', []], ['fixture-pm-a', ['fixture-pm-a']]
  ]);
  assert.equal(rows.length, 1); assert.equal(rows[0].sender, 'fixture-pm-a');
  const observing = probe.open(); assert.equal((await observing.observe()).reason, 'deliver');
  const choice = observing.deliveries().find(choice => choice.kind === 'event');
  const selection = { kind: 'event', key: choice.key };
  await probe.open().deliver(selection, probe.send);
  const event = probe.sends.at(-1).payload;
  assert.deepEqual(event, { event: 'marker', hostId: 'remote', threadId: 'fixture-source', turnId: 'fixture-result',
    registrationTurn: 'fixture-anchor', status: 'completed', marker: 'ALPHA' });
  probe.open().settle(selection, 'sent'); assert.equal((await probe.open().observe()).reason, 'idle');
  return { result: 'PASS', boundary: 'synthetic native reads and modeled delivery only; no live sends',
    helper_sha256: probe.helper_sha256, session_sha256: probe.session_sha256, skill_sha256: probe.skill_sha256,
    handled: inbox.handled.map(x => ({ id: x.id, operation: x.operation, status: x.status })), replies: replies.length - 1, event };
}

if (process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href) {
  assert.equal(process.argv[2], 'prepare');
  console.log(JSON.stringify(prepareProbe(resolve(process.argv[3])), null, 2));
}
