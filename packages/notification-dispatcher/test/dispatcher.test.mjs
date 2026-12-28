import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { execFileSync } from 'node:child_process';

const code = readFileSync(new URL('../skill/scripts/dispatcher.js', import.meta.url), 'utf8');
const factory = (0, eval)(code);
const source = { hostId: 'local', threadId: 'source', turnId: 'anchor' };
const watch = (extra = {}) => ({ action: 'WATCH', ...source, mode: 'marker', markers: ['READY'], ...extra });
const final = (text, extra = {}) => ({ type: 'agentMessage', phase: 'final_answer', text, ...extra });
const turn = (id, text, status = 'completed', extra = {}) => ({ id, status, items: [final(text)], ...extra });
const page = (turns, extra = {}) => ({ thread: { id: 'source', hostId: 'local' }, turns, ...extra });
const inboxBinding = () => ({ hostId: 'local', threadId: 'dispatcher', turnId: 'current', processedIds: [] });
const inboxPage = (items = [], extra = {}) => ({ thread: { id: 'dispatcher', hostId: 'local' },
  turns: [{ id: 'current', status: 'inProgress', items, nextItemCursor: null, ...extra }] });
const delegation = (id, command = '{"action":"LIST"}') => ({ type: 'functionCallOutput', id,
  name: 'send_message_to_thread', namespace: 'codex_app',
  output: { truncated: false, text: `<codex_delegation>\n  <source_thread_id>sender</source_thread_id>\n  <input>${command}</input>\n</codex_delegation>` } });

test('public package inventory, license and selected helper remain coherent', () => {
  const facts = JSON.parse(execFileSync('python3', ['scripts/qualify-notification-dispatcher.py'], { encoding: 'utf8' }));
  assert.equal(facts.structural, 'PASS');
  assert.equal(facts.version, '1.1.0');
  assert.deepEqual(facts.included_dependencies, []);
});
test('both copyable native adapters normalize raw JSON strings, MCP content and direct objects', async () => {
  const skill = readFileSync(new URL('../skill/SKILL.md', import.meta.url), 'utf8');
  const adapters = [...skill.matchAll(/const nd=\(0,eval\)\(load\('nd.code'\)\)\(async \(name,args\)=>\{[\s\S]*?\n\}\)/g)];
  assert.equal(adapters.length, 2);
  const forms = [value => JSON.stringify(value), value => ({ content: [{ type: 'text', text: JSON.stringify(value) }] }), value => value];
  for (const [snippet] of adapters) for (const alias of ['codex_app__read_thread', 'mcp__codex_app__read_thread']) {
    for (const wrap of forms) {
      const tools = { [alias]: async args => wrap(args.threadId === 'dispatcher' ? inboxPage([delegation('input')])
        : page([turn('anchor', 'READY')])) };
      const nd = Function('tools', 'load', snippet + ';return nd')(tools, () => code);
      assert.equal((await nd.readInbox(inboxBinding()))[0].id, 'input');
      const rows = register(nd);
      assert.equal(await nd.run(rows, 0), 'deliver'); assert.equal(rows[0].event.marker, 'READY');
    }
    const nd = Function('tools', 'load', snippet + ';return nd')({ [alias]: async () => JSON.stringify({ isError: true }) }, () => code);
    await assert.rejects(nd.readInbox(inboxBinding()), /App read failed: read_thread/);
  }
});
test('both adapters retain transient native error evidence and reject denied or malformed wait results', async () => {
  const skill = readFileSync(new URL('../skill/SKILL.md', import.meta.url), 'utf8');
  const adapters = [...skill.matchAll(/const nd=\(0,eval\)\(load\('nd.code'\)\)\(async \(name,args\)=>\{[\s\S]*?\n\}\)/g)];
  for (const [snippet] of adapters) for (const alias of ['codex_app__', 'mcp__codex_app__']) {
    for (const kind of ['thrown', 'mcp', 'json-rpc', 'raw-json', 'denied', 'malformed',
      'nested-abort', 'nested-syntax', 'mcp-nested-abort', 'mcp-nested-syntax']) {
      let waits = 0;
      const tools = { [alias + 'read_thread']: async args => args.threadId === 'dispatcher' ? inboxPage()
        : page([turn('anchor', 'READY', waits ? 'completed' : 'inProgress')]),
      [alias + 'wait_threads']: async () => {
        waits++;
        if (kind === 'thrown') throw waitFailure();
        if (kind === 'nested-abort') throw Object.assign(waitFailure(), { cause: new DOMException('This operation was aborted', 'AbortError') });
        if (kind === 'nested-syntax') throw Object.assign(waitFailure(), { data: { cause: new SyntaxError('Unexpected token in JSON') } });
        if (kind === 'malformed') return '{broken';
        const error = { code: -32000, message: 'Codex app tool request failed',
          ...(kind === 'denied' ? { data: { code: -32602, message: 'Invalid request' } } : {}) };
        if (kind.startsWith('mcp-nested-')) error.data = { cause: { name: kind.endsWith('abort') ? 'AbortError' : 'SyntaxError',
          message: kind.endsWith('abort') ? 'This operation was aborted' : 'Unexpected token in JSON' } };
        return kind === 'mcp' || kind === 'denied' || kind.startsWith('mcp-nested-')
          ? { isError: true, content: [{ type: 'text', text: JSON.stringify(error) }] }
          : kind === 'raw-json' ? JSON.stringify({ error }) : { error };
      } };
      const nd = Function('tools', 'load', snippet + ';return nd')(tools, () => code);
      const rows = register(nd);
      if (['denied', 'malformed'].includes(kind) || kind.includes('nested-')) {
        await assert.rejects(nd.pump(rows, { inbox: inboxBinding() }));
        assert.equal(rows[0].state, 'watching'); assert.equal(rows[0].event, undefined);
      }
      else { assert.equal(await nd.pump(rows, { inbox: inboxBinding() }), 'deliver'); assert.equal(rows[0].event.marker, 'READY'); }
      assert.equal(waits, 1);
    }
  }
});
function helper(read, sleep = async () => {}, now = () => Date.now(), self = async () => inboxPage()) {
  const nd = factory(async (name, args) => {
    assert.ok(['list_threads', 'read_thread', 'wait_threads'].includes(name));
    if (name === 'read_thread' && args.threadId === 'dispatcher') return self(args);
    return read(name, args);
  }, sleep, now);
  return { ...nd, pump: (rows, options = {}) => nd.pump(rows, { inbox: inboxBinding(), ...options }) };
}
function register(nd, cmd = watch(), sender = 'sender', rows = []) {
  nd.command(rows, sender, cmd);
  return rows;
}

test('unique local discovery follows every page and deduplicates one identity', async () => {
  const calls = [];
  const nd = helper(async (name, args) => {
    assert.equal(name, 'list_threads'); calls.push(args);
    return args.cursor ? { threads: [{ id: 'dispatcher', title: 'Notification Dispatcher', hostId: 'local' }] }
      : { threads: [{ id: 'remote', title: 'Notification Dispatcher', hostId: 'remote' },
        { id: 'dispatcher', title: 'Notification Dispatcher', hostId: 'local' }], nextCursor: 'page2' };
  });
  assert.equal(await nd.discover(), 'dispatcher');
  assert.equal(calls.length, 2);
  assert.equal(calls[1].cursor, 'page2');
  assert.equal(calls[0].hostId, 'local');
});

test('unavailable, ambiguous and broken discovery never select a fallback', async () => {
  for (const threads of [[], ['one', 'two'].map(id => ({ id, title: 'Notification Dispatcher', hostId: 'local' }))]) {
    await assert.rejects(helper(async () => ({ threads })).discover(), /Expected one dispatcher/);
  }
  await assert.rejects(helper(async () => { throw Error('unavailable'); }).discover(), /unavailable/);
  await assert.rejects(helper(async () => ({ threads: [], nextCursor: 'same' })).discover(), /Repeated history cursor/);
});

test('unversioned commands preserve idempotency, conflicts and sender-scoped LIST/cancellation', () => {
  const nd = helper(() => {}), rows = register(nd);
  const first = rows[0];
  assert.equal(nd.command(rows, 'sender', watch()), first);
  assert.throws(() => nd.command(rows, 'sender', watch({ markers: ['OTHER'] })), /Conflicting watch/);
  nd.command(rows, 'other-sender', watch());
  assert.deepEqual(nd.command(rows, 'sender', { action: 'LIST' }), [first]);
  assert.equal(rows.length, 2);
  nd.command(rows, 'other-sender', { action: 'UNWATCH', ...source });
  assert.deepEqual(rows, [first]);
  nd.command(rows, 'sender', { action: 'UNWATCH', ...source });
  nd.command(rows, 'sender', { action: 'UNWATCH', ...source });
  assert.equal(rows.length, 0);
});

test('commands accept exactly the two modes and reject return addresses as data', () => {
  const nd = helper(() => {});
  const invalid = [null, [], { action: 'RUN', command: 'ignored' }, watch({ mode: 'regex' }),
    watch({ markers: [''] }), watch({ markers: ['READY\nOTHER'] }), watch({ markers: ['\rREADY'] }),
    watch({ mode: 'turn-completed' }), watch({ recipient: 'arbitrary' }), watch({ callback: 'arbitrary' }),
    watch({ returnAddress: 'arbitrary' }), { action: 'LIST', sender: 'forged' },
    { action: 'UNWATCH', ...source, callback: 'arbitrary' }];
  for (const cmd of invalid) assert.throws(() => nd.command([], 'sender', cmd));
  assert.throws(() => nd.command([], '', watch()), /Missing local sender/);
  const rows = register(nd, watch({ mode: 'turn-completed', markers: undefined }));
  assert.equal(rows.length, 1);
});

test('turn-completed watches only the exact old turn, including terminal failure statuses', async () => {
  for (const status of ['completed', 'failed', 'interrupted']) {
    const nd = helper(async () => page([turn('later', 'later'), turn('anchor', 'old', status), turn('older', 'older')]));
    const rows = register(nd, watch({ mode: 'turn-completed', markers: undefined }));
    assert.equal(await nd.run(rows, 0), 'deliver');
    assert.deepEqual(rows[0].event, { event: 'turn-completed', hostId: 'local', threadId: 'source',
      turnId: 'anchor', registrationTurn: 'anchor', status });
  }
});

test('marker anchor is inclusive and older results cannot satisfy a new watch', async () => {
  const nd = helper(async () => page([turn('anchor', 'READY'), turn('older', 'READY')]));
  const rows = register(nd);
  await nd.run(rows, 0);
  assert.equal(rows[0].event.turnId, 'anchor');
  const waiting = helper(async () => page([turn('anchor', 'working'), turn('older', 'READY')]));
  const pending = register(waiting);
  assert.equal(await waiting.run(pending, 0), 'resume');
  assert.equal(pending[0].state, 'watching');
});

test('intermediate turns stay pending and later matching final preserves registration identity', async () => {
  let history = [turn('anchor', 'intermediate')];
  const nd = helper(async () => page(history)), rows = register(nd);
  assert.equal(await nd.run(rows, 0), 'resume');
  history = [turn('newest', 'unrelated'), turn('result', 'text\r\nREADY\r\n'), ...history];
  assert.equal(await nd.run(rows, 0), 'deliver');
  assert.equal(rows[0].event.turnId, 'result');
  assert.equal(rows[0].event.registrationTurn, 'anchor');
});

test('only exact case-sensitive full lines of the last final assistant answer match', async () => {
  for (const text of ['READY_EXTRA', 'ready', ' READY', 'READY ', 'READY.', 'prefix READY suffix']) {
    const nd = helper(async () => page([turn('anchor', text)])), rows = register(nd);
    assert.equal(await nd.run(rows, 0), 'resume', text);
  }
  const nd = helper(async () => page([turn('anchor', '', 'completed', { items: [
    { type: 'userMessage', text: 'READY' }, { type: 'toolResult', text: 'READY' },
    { type: 'agentMessage', phase: 'commentary', text: 'READY' }, final('READY'), final('intermediate')
  ] })]));
  const rows = register(nd);
  assert.equal(await nd.run(rows, 0), 'resume');
});

test('paginated history stops at anchor and subsequent scans exclude previously inspected turns', async () => {
  const cursors = [];
  let pass = 0;
  const nd = helper(async (name, args) => {
    cursors.push(args.cursor);
    if (pass) return page([turn('result', 'READY'), turn('middle', 'intermediate')]);
    return args.cursor ? page([turn('anchor', 'starting'), turn('older', 'READY')])
      : page([turn('middle', 'intermediate')], { page: { nextCursor: 'older-page' } });
  }), rows = register(nd);
  assert.equal(await nd.run(rows, 0), 'resume');
  assert.equal(rows[0].last, 'middle');
  assert.deepEqual(cursors, [undefined, 'older-page']);
  pass++;
  assert.equal(await nd.run(rows, 0), 'deliver');
  assert.equal(rows[0].event.turnId, 'result');
});

test('incomplete item pages, clipped finals, missing anchors and wrong identity pause safely', async () => {
  for (const response of [page([turn('anchor', 'READY', 'completed', { itemPage: { hasMore: true } })]),
    page([turn('anchor', '', 'completed', { items: [final('READY', { truncated: true })] })]),
    page([turn('anchor', 'x'.repeat(20000))]), page([turn('other', 'READY')]),
    { ...page([turn('anchor', 'READY')]), thread: { id: 'wrong', hostId: 'local' } },
    page([turn('anchor', '', 'failed')])]) {
    const nd = helper(async () => response), rows = register(nd);
    assert.equal(await nd.run(rows, 0), 'idle');
    assert.equal(rows[0].state, 'paused');
    assert.equal(rows[0].event, undefined);
  }
});

test('complete latest final in a newest 100-item chunk delivers despite an older-item cursor', async () => {
  for (const pump of [false, true]) {
    let reads = 0;
    const nd = helper(async (name, args) => {
      assert.equal(name, 'read_thread'); assert.equal(args.itemCursor, undefined); reads++;
      return page([turn('anchor', '', 'completed', { items: [
        ...Array.from({ length: 99 }, (_, i) => ({ type: 'dynamicToolCall', id: 'tool-' + i, status: 'completed' })),
        final('Task finished\nREADY', { truncated: false })
      ], nextItemCursor: 'older-items', itemPage: { hasMore: true } })]);
    });
    const rows = register(nd);
    assert.equal(pump ? await nd.pump(rows) : await nd.run(rows, 0), 'deliver');
    assert.equal(reads, 1); assert.equal(rows[0].state, 'ready');
    assert.equal(rows[0].event.turnId, 'anchor'); assert.equal(rows[0].event.registrationTurn, 'anchor');
    assert.equal(rows[0].event.marker, 'READY');
  }
});

test('source item pagination advances a nonmatching intermediate and later delivers the exact marker', async () => {
  let later = false;
  const calls = [];
  const intermediate = turn('anchor', '', 'completed', { items: Array.from({ length: 100 }, (_, i) =>
    ({ type: 'dynamicToolCall', id: 'tool-' + i })), nextItemCursor: 'anchor-items' });
  const nd = helper(async (name, args) => {
    calls.push({ cursor: args.cursor, itemCursor: args.itemCursor });
    if (args.itemCursor) {
      assert.equal(args.itemCursor, 'anchor-items');
      return { threadId: 'source', turnId: 'anchor', items: [final('Intermediate\nREADY_EXTRA')], nextItemCursor: 'older-unneeded' };
    }
    return page(later ? [turn('result', 'Done\nREADY', 'completed', { nextItemCursor: 'result-older' }), intermediate] : [intermediate]);
  });
  const rows = register(nd);
  assert.equal(await nd.run(rows, 0), 'resume'); assert.equal(rows[0].state, 'watching');
  assert.equal(rows[0].last, 'anchor'); assert.equal(rows[0].event, undefined);
  later = true;
  assert.equal(await nd.run(rows, 0), 'deliver');
  assert.equal(rows[0].event.turnId, 'result'); assert.equal(rows[0].event.registrationTurn, 'anchor');
  assert.deepEqual(calls.map(x => x.itemCursor), [undefined, 'anchor-items', undefined]);
});

test('older matching finals never override a newer complete nonmatching final across source item chunks', async () => {
  for (const finalOnFirstPage of [true, false]) {
    const calls = [];
    const nd = helper(async (name, args) => {
      calls.push(args.itemCursor);
      if (args.itemCursor === 'latest-final') return { threadId: 'source', turnId: 'anchor',
        items: [final('Older\nREADY'), final('Latest does not match')], nextItemCursor: 'older-matching' };
      if (args.itemCursor) return { threadId: 'source', turnId: 'anchor', items: [final('READY')], nextItemCursor: null };
      return page([turn('anchor', '', 'completed', { items: finalOnFirstPage
        ? [final('Older\nREADY'), final('Latest does not match')]
        : Array.from({ length: 100 }, (_, i) => ({ type: 'dynamicToolCall', id: 'tool-' + i })),
        nextItemCursor: finalOnFirstPage ? 'older-matching' : 'latest-final' })]);
    });
    const rows = register(nd);
    assert.equal(await nd.run(rows, 0), 'resume'); assert.equal(rows[0].state, 'watching');
    assert.equal(rows[0].last, 'anchor'); assert.equal(rows[0].event, undefined);
    assert.deepEqual(calls, finalOnFirstPage ? [undefined] : [undefined, 'latest-final']);
  }
});

test('source item pagination preserves true clipping, continuation identity and cursor-conflict errors', async () => {
  const emptyNewest = turn('anchor', '', 'completed', { items: Array.from({ length: 100 }, () => ({ type: 'dynamicToolCall' })), nextItemCursor: 'older' });
  const continuations = [
    { threadId: 'wrong', turnId: 'anchor', items: [final('READY')], nextItemCursor: null },
    { threadId: 'source', turnId: 'wrong', items: [final('READY')], nextItemCursor: null },
    { threadId: 'source', turnId: 'anchor', items: [], nextItemCursor: 'older' },
    { threadId: 'source', turnId: 'anchor', items: [final('READY', { truncated: true })], nextItemCursor: null },
    { threadId: 'source', turnId: 'anchor', items: [final('x'.repeat(20000))], nextItemCursor: null },
    { threadId: 'source', turnId: 'anchor', items: [final('READY')], itemPage: { hasMore: true } },
    { threadId: 'source', turnId: 'anchor', nextItemCursor: null }
  ];
  for (const response of continuations) {
    const nd = helper(async (name, args) => args.itemCursor ? response : page([emptyNewest]));
    const rows = register(nd);
    assert.equal(await nd.run(rows, 0), 'idle'); assert.equal(rows[0].state, 'paused');
    assert.equal(rows[0].event, undefined);
  }
  let reads = 0;
  const nd = helper(async (name, args) => {
    reads++; assert.equal(args.itemCursor, undefined);
    return page([turn('anchor', '', 'completed', { items: [final('READY'), final('Later\nREADY', { truncated: true })], nextItemCursor: 'older' })]);
  });
  const rows = register(nd);
  assert.equal(await nd.run(rows, 0), 'idle'); assert.equal(reads, 1); assert.equal(rows[0].state, 'paused');
});

test('status-only exact-turn observation does not require source item history or complete final text', async () => {
  let reads = 0;
  const nd = helper(async (name, args) => {
    assert.equal(args.itemCursor, undefined); reads++;
    return page([{ id: 'anchor', status: 'completed', nextItemCursor: 'unneeded', itemPage: { hasMore: true } }]);
  });
  const rows = register(nd, watch({ mode: 'turn-completed', markers: undefined }));
  assert.equal(await nd.run(rows, 0), 'deliver'); assert.equal(reads, 1);
  assert.equal(rows[0].event.status, 'completed');
});

test('one failed source does not suppress simultaneous ready routes for multiple senders', async () => {
  const nd = helper(async (name, args) => {
    if (args.threadId === 'broken') throw Error('inaccessible');
    return page([turn('anchor', 'READY')]);
  });
  const rows = register(nd, watch({ threadId: 'broken' }));
  nd.command(rows, 'sender', watch()); nd.command(rows, 'second', watch());
  assert.equal(await nd.run(rows), 'deliver');
  assert.equal(rows[0].state, 'paused');
  assert.equal(rows.filter(row => row.state === 'ready').length, 2);
});

test('mixed active and idle observation catches a full missed idle restart/completion', async () => {
  const waits = []; let completed = false;
  const nd = helper(async (name, args) => {
    if (name === 'wait_threads') { waits.push(args); completed = true; return { timedOut: true }; }
    const turns = completed && args.threadId === 'initially-idle'
      ? [turn('result', 'READY'), turn('anchor', 'working')]
      : [turn('anchor', completed ? 'READY' : 'working', !completed ? 'inProgress' : 'completed')];
    if (!completed && args.threadId === 'initially-idle') turns[0].status = 'completed';
    return { ...page(turns),
      thread: { id: args.threadId, hostId: 'local' } };
  });
  const rows = register(nd, watch({ threadId: 'active' }));
  nd.command(rows, 'second', watch({ threadId: 'initially-idle' }));
  assert.equal(await nd.run(rows), 'deliver');
  assert.equal(waits.length, 1);
  assert.deepEqual(waits[0].targets, [{ hostId: 'local', threadId: 'active' }]);
  assert.ok(waits[0].timeoutMs <= 10000);
  assert.ok(rows.every(row => row.state === 'ready'));
});

test('early wait return allows dynamic registration and cancellation before observation resumes', async () => {
  let nd, rows, ready = false, waits = 0;
  nd = helper(async (name, args) => {
    if (name === 'wait_threads') {
      waits++; assert.ok(args.timeoutMs <= 120000);
      nd.command(rows, 'second', watch({ threadId: 'added' }));
      nd.command(rows, 'sender', { action: 'UNWATCH', ...source });
      ready = true;
      return { timedOut: false, wake: null };
    }
    return { ...page([turn('anchor', 'READY', ready ? 'completed' : 'inProgress')]),
      thread: { id: args.threadId, hostId: 'local' } };
  });
  rows = register(nd);
  assert.equal(await nd.run(rows), 'resume');
  assert.equal(await nd.run(rows), 'deliver');
  assert.equal(waits, 1); assert.equal(rows.length, 1);
  assert.equal(rows[0].sender, 'second'); assert.equal(rows[0].event.threadId, 'added');
});

test('idle sources back off once, empty/paused sets return idle and source attention preserves observation', async () => {
  const sleeps = [];
  const nd = helper(async name => name === 'wait_threads' ? { timedOut: false, wake: null, polls: [] }
    : page([turn('anchor', 'working')]), async ms => sleeps.push(ms));
  assert.equal(await nd.run(register(nd)), 'resume'); assert.deepEqual(sleeps, [5000]);
  assert.equal(await nd.run([]), 'idle');
  const attention = helper(async name => name === 'wait_threads'
    ? { timedOut: false, wake: { reason: 'needsApproval' } }
    : page([turn('anchor', '', 'inProgress')]));
  const watching = register(attention);
  assert.equal(await attention.run(watching), 'resume');
  assert.equal(attention.next(watching), 'observe');
  await assert.rejects(nd.run([], NaN), /Invalid observation budget/);
});

test('long active source survives more than two long timeouts and budget yields through one delivery', async () => {
  let time = 0, waits = 0, yields = 0;
  const completedAt = 33 * 60 * 1000;
  const nd = helper(async (name, args) => {
    if (name === 'wait_threads') {
      waits++; time += args.timeoutMs;
      return { timedOut: true };
    }
    return page([turn('anchor', 'finished', time < completedAt ? 'inProgress' : 'completed')]);
  }, async ms => { time += ms; }, () => time);
  const rows = register(nd, watch({ mode: 'turn-completed', markers: undefined }));
  while (nd.next(rows) === 'observe') {
    assert.ok(yields++ < 20, 'bounded test driver');
    const reason = await nd.run(rows);
    if (reason !== 'deliver') {
      assert.equal(reason, 'resume');
      assert.equal(rows[0].state, 'watching');
      assert.equal(nd.next(rows), 'observe');
    }
  }
  assert.ok(time >= completedAt && waits > 2 && yields > 2);
  const sent = [nd.beginSend(rows, rows[0])];
  assert.equal(sent[0].turnId, 'anchor');
  assert.equal(sent[0].status, 'completed');
  nd.settleSend(rows, rows[0], 'sent');
  assert.equal(nd.next(rows), 'idle');
  assert.equal(await nd.run(rows), 'idle');
  assert.equal(sent.length, 1);
});

test('intermediate final plus idle/no-change for over 27 minutes continues through one exact marker delivery', async () => {
  let time = 0, reads = 0, yields = 0;
  const markerAt = 28 * 60 * 1000;
  const nd = helper(async name => {
    if (name === 'wait_threads') return { timedOut: false, wake: null, polls: [] };
    assert.equal(name, 'read_thread'); reads++;
    const intermediate = turn('anchor', 'Intermediate result\nRELAY_HANDOFF_EXTRA');
    return page(time < markerAt ? [intermediate]
      : [turn('result', 'Final result\nRELAY_HANDOFF'), intermediate]);
  }, async ms => { assert.ok(ms > 0 && ms <= 5000); time += ms; }, () => time);
  const rows = register(nd, watch({ markers: ['RELAY_HANDOFF'] }));
  while (nd.next(rows) === 'observe') {
    assert.ok(yields++ < 400, 'bounded test driver');
    const reason = await nd.run(rows);
    if (reason !== 'deliver') {
      assert.equal(rows[0].last, 'anchor');
      assert.equal(rows[0].state, 'watching');
      assert.equal(nd.next(rows), 'observe');
    }
  }
  assert.ok(time >= markerAt && reads > 300);
  const sent = [nd.beginSend(rows, rows[0])];
  assert.equal(sent[0].marker, 'RELAY_HANDOFF');
  assert.equal(sent[0].turnId, 'result');
  assert.equal(sent[0].registrationTurn, 'anchor');
  nd.settleSend(rows, rows[0], 'sent');
  assert.equal(nd.next(rows), 'idle');
  assert.equal(await nd.run(rows), 'idle');
  assert.equal(sent.length, 1);
});

test('repeated immediate empty/timeout/stale wakes have code-owned backoff without expiry or hot loops', async () => {
  for (const result of [{ timedOut: false, wake: null }, { timedOut: true },
    { timedOut: false, wake: { reason: 'turnCompleted' } }]) {
    let time = 0, waits = 0, sleeps = 0;
    const nd = helper(async name => {
      if (name === 'wait_threads') { waits++; return result; }
      return page([turn('anchor', '', 'inProgress')]);
    }, async ms => { assert.equal(ms, 5000); sleeps++; time += ms; }, () => time);
    const rows = register(nd);
    for (let i = 0; i < 400; i++) {
      assert.equal(await nd.run(rows), 'resume');
      assert.equal(nd.next(rows), 'observe');
      assert.equal(rows[0].state, 'watching');
    }
    assert.equal(waits, 400); assert.equal(sleeps, 400);
    assert.equal(time, 400 * 5000);
    nd.command(rows, 'sender', { action: 'UNWATCH', ...source });
    nd.command(rows, 'other-sender', watch({ mode: 'turn-completed', markers: undefined }));
    assert.equal(nd.next(rows), 'observe');
    assert.equal(rows.length, 1); assert.equal(rows[0].sender, 'other-sender');
  }
});

test('one-shot sending is recorded first; uncertain delivery pauses without automatic retry', async () => {
  const nd = helper(async () => page([turn('anchor', 'READY')])), rows = register(nd);
  await nd.run(rows, 0);
  const row = rows[0], event = nd.beginSend(rows, row);
  assert.equal(row.state, 'sending'); assert.equal(event, row.event);
  assert.throws(() => nd.beginSend(rows, row), /not ready/);
  nd.settleSend(rows, row, 'unknown');
  assert.equal(row.state, 'paused'); assert.equal(row.reason, 'delivery-unknown');
  assert.equal(await nd.run(rows), 'idle');
  assert.throws(() => nd.beginSend(rows, row), /not ready/);
  nd.settleSend(rows, row, 'sent'); assert.equal(rows.length, 0);
  assert.throws(() => nd.settleSend(rows, row, 'sent'), /No send/);
});

test('one continuous pump holds a 120-second exact-turn source past three normal resume slices', async () => {
  let time = 0, waits = 0, settled = false, cursor;
  const checkpoints = [];
  const nd = helper(async (name, args) => {
    if (name === 'wait_threads') {
      assert.equal(args.targets[0].afterCursor, cursor);
      waits++; time += args.timeoutMs; cursor = 'position-' + waits;
      return { timedOut: true, wake: null, polls: [{ cursor, changed: true,
        thread: { id: 'source', hostId: 'local' }, latestTurn: { id: 'anchor', status: 'inProgress' } }] };
    }
    return page([turn('anchor', 'finished', time < 120000 ? 'inProgress' : 'completed')]);
  }, async ms => { time += ms; }, () => time);
  const rows = register(nd, watch({ mode: 'turn-completed', markers: undefined }));
  const running = nd.pump(rows, { sliceMs: 20000, checkpoint: current => {
    checkpoints.push(time);
    if (time === 60000) {
      assert.equal(settled, false);
      assert.equal(current[0].state, 'watching');
    }
  } }).then(reason => { settled = true; return reason; });
  assert.equal(await running, 'deliver');
  assert.ok(checkpoints.includes(60000));
  assert.equal(time, 120000); assert.equal(waits, 6);
  assert.equal(nd.beginSend(rows, rows[0]).turnId, 'anchor');
  nd.settleSend(rows, rows[0], 'sent');
  assert.equal(await nd.pump(rows), 'idle');
});

test('one pump continues 33 minutes of active timeouts and budget slices to delivery', async () => {
  let time = 0, slices = 0;
  const nd = helper(async (name, args) => {
    if (name === 'wait_threads') { time += args.timeoutMs; return { timedOut: true, wake: null, polls: [] }; }
    return page([turn('anchor', 'done', time < 33 * 60000 ? 'inProgress' : 'completed')]);
  }, async ms => { time += ms; }, () => time);
  const rows = register(nd, watch({ mode: 'turn-completed', markers: undefined }));
  assert.equal(await nd.pump(rows, { checkpoint: () => { slices++; } }), 'deliver');
  assert.ok(time >= 33 * 60000 && slices > 3);
  assert.equal(rows[0].event.status, 'completed');
  nd.beginSend(rows, rows[0]); nd.settleSend(rows, rows[0], 'sent');
  assert.equal(rows.length, 0);
});

test('one pump holds idle/intermediate marker observation over 27 minutes with native inbox opportunities', async () => {
  let time = 0, waits = 0, sleeps = 0;
  const nd = helper(async (name, args) => {
    if (name === 'wait_threads') {
      waits++; assert.ok(args.timeoutMs <= 10000);
      assert.deepEqual(args.targets.map(({ afterCursor, ...address }) => address), [{ hostId: 'local', threadId: 'source' }]);
      return { timedOut: false, wake: null, polls: [] };
    }
    const intermediate = turn('anchor', 'Intermediate\nRELAY_HANDOFF_EXTRA');
    return page(time < 28 * 60000 ? [intermediate]
      : [turn('result', 'Done\nRELAY_HANDOFF'), intermediate]);
  }, async ms => { assert.ok(ms > 0 && ms <= 5000); sleeps++; time += ms; }, () => time);
  const rows = register(nd, watch({ markers: ['RELAY_HANDOFF'] }));
  assert.equal(await nd.pump(rows), 'deliver');
  assert.ok(time >= 28 * 60000 && waits > 300 && sleeps > 300);
  const event = nd.beginSend(rows, rows[0]);
  assert.equal(event.turnId, 'result'); assert.equal(event.registrationTurn, 'anchor');
  assert.equal(event.marker, 'RELAY_HANDOFF');
  nd.settleSend(rows, rows[0], 'sent');
  assert.equal(await nd.pump(rows), 'idle');
});

test('only the confirmed native inbox response releases a pump for cancellation and replacement', async () => {
  for (const active of [true, false]) {
    let time = 0, waits = 0, complete = false, inbox = true;
    const nd = helper(async name => {
      if (name === 'wait_threads') {
        waits++;
        if (inbox && waits === 4) return { message: 'Wait interrupted by new input.', timedOut: false };
        return { timedOut: false, wake: null, polls: [] };
      }
      return page([turn('anchor', complete ? 'READY' : 'Intermediate',
        active && !complete ? 'inProgress' : 'completed')]);
    }, async ms => { time += ms; }, () => time);
    const rows = register(nd, watch({ mode: 'turn-completed', markers: undefined }));
    if (!active) {
      rows.splice(0); nd.command(rows, 'sender', watch());
    }
    assert.equal(await nd.pump(rows), 'inbox');
    assert.equal(waits, 4); assert.equal(rows[0].state, 'watching');
    nd.command(rows, 'sender', { action: 'UNWATCH', ...source });
    nd.command(rows, 'second', watch({ mode: 'turn-completed', markers: undefined }));
    inbox = false; complete = true;
    assert.equal(await nd.pump(rows), 'deliver');
    assert.equal(rows.length, 1); assert.equal(rows[0].sender, 'second');
    nd.beginSend(rows, rows[0]); nd.settleSend(rows, rows[0], 'sent');
    assert.equal(await nd.pump(rows), 'idle');
  }
});

test('real evidence errors release the pump and unknown delivery is never resumed', async () => {
  const nd = helper(async () => { throw Error('Read unavailable'); });
  const rows = register(nd);
  assert.equal(await nd.pump(rows), 'error');
  assert.equal(rows[0].state, 'paused');
  assert.match(rows[0].reason, /Read unavailable/);
  assert.equal(await nd.pump(rows), 'idle');
  const delivery = helper(async () => page([turn('anchor', 'READY')]));
  const ready = register(delivery);
  assert.equal(await delivery.pump(ready), 'deliver');
  delivery.beginSend(ready, ready[0]); delivery.settleSend(ready, ready[0], 'unknown');
  assert.equal(await delivery.pump(ready), 'idle');
  assert.equal(ready[0].reason, 'delivery-unknown');
});

test('current-turn native inbox follows real flat item continuations and acknowledges only processed IDs', async () => {
  const first = delegation('initial-watch', JSON.stringify(watch()));
  const list = delegation('later-list'), cancel = delegation('later-cancel', JSON.stringify({ action: 'UNWATCH', ...source }));
  const unrelated = [final(list.output.text), { ...list, id: 'foreign-provider', namespace: 'other' },
    { ...list, id: 'different-tool', name: 'read_thread' },
    { ...list, id: 'outbound-result', output: { text: '{"sent":true}', truncated: false } }];
  const nd = helper(() => {}, undefined, undefined, async args => {
    assert.equal(args.includeOutputs, true); assert.equal(args.includeTurns, true);
    assert.equal(args.maxOutputCharsPerItem, 20000);
    if (!args.itemCursor) return inboxPage([list, cancel, ...unrelated], { nextItemCursor: 'opaque-items' });
    assert.equal(args.itemCursor, 'opaque-items');
    return { threadId: 'dispatcher', turnId: 'current', items: [first, list], nextItemCursor: null };
  });
  const inbox = inboxBinding(), rows = [];
  assert.deepEqual((await nd.readInbox(inbox)).map(x => x.id), ['initial-watch', 'later-list', 'later-cancel']);
  assert.deepEqual(inbox.processedIds, []); // Initial visible commands are never silently baselined.
  assert.equal((await nd.readInbox(inbox)).length, 3);
  nd.handleInbox(rows, inbox, 'initial-watch', 'sender');
  nd.ackInbox(inbox, ['initial-watch']);
  assert.deepEqual((await nd.readInbox(inbox)).map(x => x.id), ['later-list', 'later-cancel']);
  assert.throws(() => nd.ackInbox(inbox, ['not-read']), /pending native item/);
  nd.handleInbox(rows, inbox, 'later-list', 'sender'); nd.beginReply(inbox, 'later-list'); nd.settleReply(inbox, 'later-list', 'sent');
  nd.handleInbox(rows, inbox, 'later-cancel', 'sender');
  nd.ackInbox(inbox, ['later-list', 'later-cancel']);
  assert.deepEqual(await nd.readInbox(inbox), []);
});

test('inbox rejects wrong bindings, truncated delegations and incomplete or conflicting pagination', async () => {
  const input = delegation('native');
  const bad = [
    { thread: { id: 'other', hostId: 'local' }, turns: [] },
    inboxPage([input], { id: 'old-turn' }), inboxPage([input], { status: 'completed' }),
    inboxPage([{ ...input, output: { ...input.output, truncated: true } }]),
    inboxPage([{ ...input, output: { ...input.output, text: '<codex_delegation>broken</codex_delegation>' } }]),
    inboxPage([input, delegation('native', '{"action":"UNWATCH"}')]),
    inboxPage([input], { itemPage: { hasMore: true } })
  ];
  for (const response of bad) {
    const nd = helper(() => {}, undefined, undefined, async () => response);
    await assert.rejects(nd.readInbox(inboxBinding()));
  }
  for (const continuation of [
    { threadId: 'other', turnId: 'current', items: [], nextItemCursor: null },
    { threadId: 'dispatcher', turnId: 'other', items: [], nextItemCursor: null },
    { threadId: 'dispatcher', turnId: 'current', items: [], nextItemCursor: 'repeat' },
    { threadId: 'dispatcher', turnId: 'current', items: [{ ...input, output: { truncated: true } }], nextItemCursor: null }
  ]) {
    const nd = helper(() => {}, undefined, undefined, async args => args.itemCursor ? continuation
      : inboxPage([], { nextItemCursor: 'repeat' }));
    await assert.rejects(nd.pump([{ state: 'ready' }], { inbox: inboxBinding() }));
  }
  const raw = factory(() => {});
  await assert.rejects(raw.pump([]), /Bind the current dispatcher/);
});

test('idle immediate waits detect all LIST and UNWATCH inputs during backoff beyond forty seconds', async () => {
  let time = 0, waits = 0, selfReads = 0;
  const queued = [delegation('list'), delegation('cancel', JSON.stringify({ action: 'UNWATCH', ...source }))];
  const nd = helper(async name => {
    if (name === 'wait_threads') { waits++; return { timedOut: false, wake: null, polls: [] }; }
    return page([turn('anchor', 'Intermediate')]);
  }, async ms => { assert.ok(ms <= 1000); time += ms; }, () => time, async () => {
    selfReads++; return inboxPage(time >= 45000 ? queued : []);
  });
  const rows = register(nd), inbox = inboxBinding();
  assert.equal(await nd.pump(rows, { inbox }), 'inbox');
  assert.equal(time, 45000); assert.ok(waits >= 9 && selfReads > waits && selfReads <= 12);
  assert.equal(rows[0].state, 'watching');
  assert.deepEqual(inbox.pending.map(x => x.id), ['list', 'cancel']);
  assert.equal(nd.handleInbox(rows, inbox, 'list', 'sender').result.length, 1);
  nd.beginReply(inbox, 'list'); nd.settleReply(inbox, 'list', 'sent');
  nd.ackInbox(inbox, ['list']);
  nd.handleInbox(rows, inbox, 'cancel', 'sender'); nd.ackInbox(inbox, ['cancel']);
  assert.equal(await nd.pump(rows, { inbox }), 'idle');
  assert.equal(rows.length, 0); // Nothing was delivered; both commands were processed.
});

test('active registration arriving between native waits releases the pump without replaying receipts', async () => {
  let time = 0, waits = 0, complete = false;
  const incoming = delegation('add', JSON.stringify(watch({ threadId: 'added', mode: 'turn-completed', markers: undefined })));
  const nd = helper(async (name, args) => {
    if (name === 'wait_threads') { waits++; return { timedOut: false, wake: null, polls: [] }; }
    return { thread: { id: args.threadId, hostId: 'local' },
      turns: [turn('anchor', 'done', complete ? 'completed' : 'inProgress')] };
  }, async ms => { time += ms; }, () => time, async () => inboxPage(time >= 1000 ? [incoming] : []));
  const inbox = inboxBinding(), rows = register(nd, watch({ mode: 'turn-completed', markers: undefined }));
  assert.equal(await nd.pump(rows, { inbox }), 'inbox');
  assert.equal(waits, 1); assert.equal(time, 5000);
  nd.handleInbox(rows, inbox, 'add', 'sender');
  nd.ackInbox(inbox, ['add']); complete = true;
  assert.equal(await nd.pump(rows, { inbox }), 'deliver');
  assert.equal(rows.length, 2);
  for (const row of [...rows]) { nd.beginSend(rows, row); nd.settleSend(rows, row, 'sent'); }
  assert.equal(await nd.pump(rows, { inbox }), 'idle');
});

test('a cancel visible at the post-inspection checkpoint precedes ready delivery', async () => {
  let visible = false;
  const cancel = delegation('cancel-ready', JSON.stringify({ action: 'UNWATCH', ...source }));
  const nd = helper(async () => { visible = true; return page([turn('anchor', 'READY')]); },
    undefined, undefined, async () => inboxPage(visible ? [cancel] : []));
  const rows = register(nd), inbox = inboxBinding();
  assert.equal(await nd.pump(rows, { inbox }), 'inbox');
  assert.equal(rows[0].state, 'ready');
  assert.equal(inbox.pending[0].id, 'cancel-ready');
  nd.handleInbox(rows, inbox, 'cancel-ready', 'sender'); nd.ackInbox(inbox, ['cancel-ready']);
  assert.equal(await nd.pump(rows, { inbox }), 'idle'); assert.equal(rows.length, 0);
});

const waitFailure = () => Object.assign(Error('Codex app tool request failed'), { code: -32000 });

test('timeout then transient wait failure retains source identity/history and catches a marker 24 minutes later', async () => {
  let time = 0, waits = 0, cursor, selfReads = 0;
  const attempts = [], histories = [];
  const nd = helper(async (name, args) => {
    if (name === 'wait_threads') {
      attempts.push(time); waits++;
      if (waits === 1) {
        time += args.timeoutMs; cursor = 'before-failure';
        return { timedOut: true, polls: [{ thread: { id: 'source', hostId: 'local' }, cursor }] };
      }
      if (waits === 2) { assert.equal(args.targets[0].afterCursor, cursor); throw waitFailure(); }
      assert.equal(args.targets[0].afterCursor, undefined);
      time += args.timeoutMs;
      return { timedOut: true };
    }
    histories.push({ time, last: rows[0].last });
    return page(time < 26 * 60000 ? [turn('anchor', 'Intermediate')]
      : [turn('result', 'Finished\r\nREADY'), turn('anchor', 'Intermediate')]);
  }, async ms => { assert.ok(ms > 0 && ms <= 5000); time += ms; }, () => time,
  async () => { selfReads++; return inboxPage(); });
  const inbox = inboxBinding(), rows = register(nd), original = rows[0];
  assert.equal(await nd.pump(rows, { inbox, sliceMs: 20000 }), 'deliver');
  assert.equal(rows[0], original); assert.equal(original.last, 'anchor');
  assert.equal(attempts[2] - attempts[1], 5000);
  assert.ok(time >= 26 * 60000 && waits > 10 && selfReads > 10);
  assert.ok(histories.some(x => x.time === attempts[1] && x.last === 'anchor'));
  assert.deepEqual(nd.beginSend(rows, original), { event: 'marker', ...source, turnId: 'result',
    registrationTurn: 'anchor', status: 'completed', marker: 'READY' });
  nd.settleSend(rows, original, 'sent');
  assert.equal(await nd.pump(rows, { inbox }), 'idle');
});

test('repeated transient failures back off 5/10/20/40/60 seconds, poll history and reset after success in both modes', async () => {
  for (const mode of ['marker', 'turn-completed']) {
    let time = 0, waits = 0;
    const attempts = [], history = [], inboxReads = [];
    const nd = helper(async name => {
      if (name === 'wait_threads') {
        attempts.push(time); waits++;
        if (waits !== 8) throw waitFailure();
        return { timedOut: false, wake: null };
      }
      history.push(time);
      return page([turn('anchor', 'READY', time >= 325000 ? 'completed' : 'inProgress')]);
    }, async ms => { assert.ok(ms > 0 && ms <= 5000); time += ms; }, () => time,
    async () => { inboxReads.push(time); return inboxPage(); });
    const rows = register(nd, watch({ mode, markers: mode === 'marker' ? ['READY'] : undefined }));
    assert.equal(await nd.pump(rows, { sliceMs: 17000 }), 'deliver');
    assert.deepEqual(attempts, [0, 5000, 15000, 35000, 75000, 135000, 195000, 255000, 260000, 265000, 275000, 295000]);
    for (const reads of [history, inboxReads]) for (let i = 1; i < reads.length; i++)
      assert.ok(reads[i] - reads[i - 1] <= 5000, 'history and inbox remain checked during backoff');
    assert.equal(rows[0].event.event, mode); assert.equal(rows[0].state, 'ready');
  }
});

test('marker and exact-turn events arriving during a failed wait gap are delivered before another attempt', async () => {
  for (const mode of ['marker', 'turn-completed']) {
    let time = 0, waits = 0;
    const nd = helper(async name => {
      if (name === 'wait_threads') { waits++; throw waitFailure(); }
      return page([turn('anchor', 'READY', time >= 30000 ? 'completed' : 'inProgress')]);
    }, async ms => { time += ms; }, () => time);
    const rows = register(nd, watch({ mode, markers: mode === 'marker' ? ['READY'] : undefined }));
    assert.equal(await nd.pump(rows), 'deliver');
    assert.equal(time, 30000); assert.equal(waits, 3);
    assert.equal(rows[0].event.status, 'completed');
  }
});

test('native registration and sender-isolated UNWATCH during recovery retain backoff across helper reload', async () => {
  let time = 0;
  const attempts = [], native = [];
  const read = async (name, args) => {
    if (name === 'wait_threads') { attempts.push(time); throw waitFailure(); }
    return { ...page([turn('anchor', 'working', 'inProgress')]), thread: { id: args.threadId, hostId: 'local' } };
  };
  const make = () => helper(read, async ms => { time += ms; }, () => time, async () => {
    if (time >= 20000 && !native.length) {
      native.push(delegation('add', JSON.stringify(watch({ threadId: 'added' }))),
        delegation('cancel', JSON.stringify({ action: 'UNWATCH', ...source })));
    }
    if (time >= 40000 && !native.some(x => x.id === 'cancel-second')) native.push({
      ...delegation('cancel-second', JSON.stringify({ action: 'UNWATCH', ...source })),
      output: { truncated: false, text: delegation('unused', JSON.stringify({ action: 'UNWATCH', ...source })).output.text.replace('<source_thread_id>sender', '<source_thread_id>second') } });
    return inboxPage(native);
  });
  let nd = make();
  const rows = register(nd), inbox = inboxBinding();
  nd.command(rows, 'second', watch());
  assert.equal(await nd.pump(rows, { inbox }), 'inbox');
  assert.equal(time, 20000); assert.deepEqual(attempts, [0, 5000, 15000]);
  for (const item of inbox.pending.slice()) { nd.handleInbox(rows, inbox, item.id, 'sender'); nd.ackInbox(inbox, [item.id]); }
  assert.deepEqual(rows.map(x => [x.sender, x.threadId]), [['second', 'source'], ['sender', 'added']]);
  nd = make(); // The copyable cell reloads the helper, but the volatile inbox keeps recovery state.
  native.push(delegation('cancel-added', JSON.stringify({ action: 'UNWATCH', ...source, threadId: 'added' })));
  assert.equal(await nd.pump(rows, { inbox }), 'inbox');
  nd.handleInbox(rows, inbox, 'cancel-added', 'sender'); nd.ackInbox(inbox, ['cancel-added']);
  assert.equal(await nd.pump(rows, { inbox }), 'inbox');
  assert.equal(time, 40000); assert.deepEqual(attempts, [0, 5000, 15000, 35000]);
  nd.handleInbox(rows, inbox, 'cancel-second', 'second'); nd.ackInbox(inbox, ['cancel-second']);
  assert.equal(await nd.pump(rows, { inbox }), 'idle'); assert.equal(attempts.length, 4);
});

test('independent watches across two senders use exact LF/CRLF lines, first alternative and actual result identity once', async () => {
  for (const newline of ['\n', '\r\n']) {
    const nd = helper(async () => page([turn('result', ['Done', 'ALPHA', 'BETA'].join(newline)),
      turn('anchor', 'Starting'), turn('earlier', 'Preparing')]));
    const rows = register(nd, watch({ markers: ['ALPHA'] }));
    nd.command(rows, 'second', watch({ markers: ['BETA'] }));
    nd.command(rows, 'sender', watch({ turnId: 'earlier', markers: ['BETA', 'ALPHA'] }));
    nd.command(rows, 'second', watch({ turnId: 'earlier', markers: ['GAMMA'] }));
    assert.equal(await nd.pump(rows), 'deliver');
    const sent = [];
    for (const row of rows.filter(x => x.state === 'ready')) {
      // Same final-inbox/permission boundary used by the Skill caller.
      assert.deepEqual(await nd.readInbox(inboxBinding()), []);
      sent.push({ recipient: row.sender, event: nd.beginSend(rows, row) }); nd.settleSend(rows, row, 'sent');
    }
    assert.deepEqual(sent, ['sender', 'second', 'sender'].map((recipient, i) => ({ recipient,
      event: { event: 'marker', hostId: 'local', threadId: 'source', turnId: 'result', registrationTurn: i === 2 ? 'earlier' : 'anchor',
        status: 'completed', marker: i === 1 ? 'BETA' : 'ALPHA' } })));
    assert.equal(await nd.run(rows, 0), 'resume'); assert.equal(rows.length, 1);
    assert.equal(rows[0].sender, 'second'); assert.equal(rows[0].state, 'watching');
  }
});

test('denied, invalid, cancelled, unavailable and unknown wait errors keep manual reconciliation', async () => {
  for (const error of [Error('App read failed: wait_threads'), Error('Native read unavailable: wait_threads'),
    ...['Permission denied', 'Invalid request', 'Request cancelled', 'Tool unavailable', 'Malformed result'].map(message =>
      Object.assign(waitFailure(), { cause: Error(message) })),
    Object.assign(waitFailure(), { cause: { code: -32601 } }), new SyntaxError('Codex app tool request failed -32000')]) {
  let waits = 0;
  const nd = helper(async name => {
    if (name === 'wait_threads') { waits++; throw error; }
    return page([turn('anchor', '', 'inProgress')]);
  });
  const inbox = inboxBinding(), rows = register(nd);
  await assert.rejects(nd.pump(rows, { inbox }), e => e === error);
  assert.equal(waits, 1); assert.equal(rows[0].state, 'watching');
  assert.equal(rows[0].event, undefined); assert.throws(() => nd.beginSend(rows, rows[0]), /not ready/);
  // The caller records/disposes the real read failure, then a native UNWATCH stays silent.
  rows[0].state = 'paused'; rows[0].reason = 'read-error-reconciliation';
  assert.equal(await nd.pump(rows, { inbox }), 'idle'); assert.equal(waits, 1);
  nd.command(rows, 'sender', { action: 'UNWATCH', ...source });
  assert.equal(rows.length, 0); assert.equal(await nd.pump(rows, { inbox }), 'idle');
  }
});

test('recovery cannot hide malformed waits, source/inbox failure, lost history or unknown sends/replies', async () => {
  for (const failure of ['malformed-wait', 'source', 'inbox', 'history']) {
    let time = 0, waits = 0;
    const nd = helper(async name => {
      if (name === 'wait_threads') {
        if (waits++) return { timedOut: 'yes' };
        throw waitFailure();
      }
      if (waits && failure === 'source') throw Error('Source read failed');
      if (waits && failure === 'history') return page([turn('unverifiable', 'READY')]);
      return page([turn('anchor', '', 'inProgress')]);
    }, async ms => { time += ms; }, () => time, async () => {
      if (waits && failure === 'inbox') throw Error('Inbox read failed');
      return inboxPage();
    });
    const rows = register(nd);
    if (['source', 'history'].includes(failure)) {
      assert.equal(await nd.pump(rows), 'error'); assert.equal(rows[0].state, 'paused');
    } else await assert.rejects(nd.pump(rows), failure === 'inbox' ? /Inbox read failed/ : /Unsupported native wait result/);
    assert.equal(rows[0].event, undefined);
  }
  let time = 0;
  const nd = helper(async name => {
    if (name === 'wait_threads') throw waitFailure();
    return page(time >= 10000 ? [turn('result', 'READY'), turn('anchor', 'working')] : [turn('anchor', 'working')]);
  }, async ms => { time += ms; }, () => time, async () => inboxPage([delegation('list')]));
  const rows = register(nd), inbox = inboxBinding();
  await nd.readInbox(inbox); nd.handleInbox(rows, inbox, 'list', 'sender');
  nd.beginReply(inbox, 'list'); nd.settleReply(inbox, 'list', 'unknown'); nd.ackInbox(inbox, ['list']);
  const unknown = nd.command(rows, 'second', watch());
  unknown.state = 'ready'; unknown.event = { event: 'marker' };
  nd.beginSend(rows, unknown); nd.settleSend(rows, unknown, 'unknown');
  assert.equal(await nd.pump(rows, { inbox }), 'deliver');
  assert.equal(unknown.reason, 'delivery-unknown'); assert.throws(() => nd.beginSend(rows, unknown), /not ready/);
  assert.throws(() => nd.beginReply(inbox, 'list'), /not ready/);
  assert.equal(inbox.handled.length, 1); assert.equal(rows.length, 2);
});

test('history frontier advances across self-tool items with bounded incremental pages and retained pending order', async () => {
  const tool = id => ({ type: 'dynamicToolCall', id, tool: 'read_thread', status: 'completed', success: true, durationMs: 1 });
  const history = [delegation('initial', JSON.stringify(watch())), ...Array.from({ length: 500 }, (_, i) => tool('old-' + i))];
  let calls = 0;
  const nd = helper(() => {}, undefined, undefined, async args => {
    calls++;
    const end = args.itemCursor ? Number(args.itemCursor.slice('older-'.length)) : history.length;
    const start = Math.max(0, end - 100), items = history.slice(start, end);
    const nextItemCursor = start ? 'older-' + start : null;
    // The provider records this completed read after returning its observed window.
    history.push(tool('self-' + calls));
    return args.itemCursor ? { threadId: 'dispatcher', turnId: 'current', items, nextItemCursor }
      : inboxPage(items, { nextItemCursor });
  });
  const inbox = inboxBinding(), rows = [];
  await nd.readInbox(inbox); assert.equal(calls, 6);
  nd.handleInbox(rows, inbox, 'initial', 'sender'); nd.ackInbox(inbox, ['initial']);
  const initialCalls = calls;
  for (let i = 1; i <= 200; i++) {
    for (let n = 0; n < (i === 125 ? 250 : 20); n++) history.push(tool(`external-${i}-${n}`));
    if (i === 50) history.push(delegation('retained-list'));
    if (i === 100) history.push(delegation('retained-cancel', JSON.stringify({ action: 'UNWATCH', ...source })));
    const before = calls;
    await nd.readInbox(inbox);
    assert.equal(calls - before, i === 125 ? 3 : 1);
    assert.notEqual(inbox.frontier.id, 'initial');
  }
  assert.equal(calls - initialCalls, 202); // Thousands of old tool items do not add pages per checkpoint.
  assert.deepEqual(inbox.pending.map(x => x.id), ['retained-list', 'retained-cancel']);
  assert.equal(inbox.processedIds.length, 1);
  const frontierIndex = history.findIndex(x => x.id === inbox.frontier.id), frontier = history[frontierIndex];
  frontier.tool = 'conflicting-tool';
  await assert.rejects(nd.readInbox(inbox), /Conflicting inbox history frontier/);
  frontier.tool = 'read_thread';
  history.splice(frontierIndex, 1);
  const beforeLoss = calls;
  await assert.rejects(nd.readInbox(inbox), /true history loss/);
  assert.ok(calls - beforeLoss > 40); // Exhaust actual older pages before declaring loss.
  assert.deepEqual(inbox.pending.map(x => x.id), ['retained-list', 'retained-cancel']);
  history.splice(frontierIndex, 0, frontier); // Explicit fixture reconciliation restores the known boundary.
  frontier.durationMs = 99; frontier.success = false; // Lifecycle fields are not immutable identity.
  await nd.readInbox(inbox);
  const result = nd.handleInbox(rows, inbox, 'retained-list', 'sender');
  assert.equal(result.result.length, 1);
  nd.beginReply(inbox, result.id); nd.settleReply(inbox, result.id, 'sent'); nd.ackInbox(inbox, [result.id]);
  nd.handleInbox(rows, inbox, 'retained-cancel', 'sender'); nd.ackInbox(inbox, ['retained-cancel']);
  assert.equal(rows.length, 0); assert.deepEqual(await nd.readInbox(inbox), []);
  assert.equal(nd.handleInbox(rows, inbox, result.id, 'sender'), result);
  assert.throws(() => nd.beginReply(inbox, result.id), /not ready/);
});

test('native item handling rejects malformed JSON without mutation and guards LIST reply attempts/reconciliation', async () => {
  const malformed = '{"action":"UNWATCH","hostId":"local","threadId":"source","turnId":"anchor}';
  const native = [delegation('bad-cancel', malformed), delegation('list-once')];
  const nd = helper(() => {}, undefined, undefined, async () => inboxPage(native));
  const rows = register(nd), inbox = inboxBinding();
  await nd.readInbox(inbox);
  assert.throws(() => nd.ackInbox(inbox, ['bad-cancel']), /Handle\/reconcile/);
  const rejected = nd.handleInbox(rows, inbox, 'bad-cancel', 'sender');
  assert.equal(rejected.status, 'rejected'); assert.equal(rejected.reason, 'Invalid JSON');
  assert.equal(rows.length, 1); assert.equal(rows[0].state, 'watching');
  nd.ackInbox(inbox, ['bad-cancel']);
  assert.throws(() => nd.handleInbox(rows, inbox, 'list-once', 'different-sender'), /Verified sender/);
  const record = nd.handleInbox(rows, inbox, 'list-once', 'sender');
  assert.equal(nd.beginReply(inbox, record.id).length, 1);
  assert.equal(nd.handleInbox(rows, inbox, record.id, 'sender'), record);
  assert.throws(() => nd.beginReply(inbox, record.id), /not ready/);
  assert.throws(() => nd.ackInbox(inbox, [record.id]), /Handle\/reconcile/);
  nd.settleReply(inbox, record.id, 'unknown'); nd.ackInbox(inbox, [record.id]);
  assert.deepEqual(await nd.readInbox(inbox), []);
  assert.throws(() => nd.beginReply(inbox, record.id), /not ready/); // Unknown never blindly repeats.
  nd.settleReply(inbox, record.id, 'not-sent'); // Only after positive external non-delivery reconciliation.
  nd.beginReply(inbox, record.id); nd.settleReply(inbox, record.id, 'sent');
  assert.throws(() => nd.beginReply(inbox, record.id), /not ready/);
  assert.equal(rows.length, 1);
});

test('positive non-delivery reconciliation alone permits retry, and cancellation wins', async () => {
  const nd = helper(async () => page([turn('anchor', 'READY')])), rows = register(nd);
  await nd.run(rows, 0); const row = rows[0];
  nd.beginSend(rows, row); nd.settleSend(rows, row, 'unknown');
  nd.settleSend(rows, row, 'not-sent'); assert.equal(row.state, 'ready');
  nd.beginSend(rows, row); nd.settleSend(rows, row, 'sent');
  assert.equal(rows.length, 0);
  nd.command(rows, 'sender', watch()); await nd.run(rows, 0);
  const cancelled = rows[0]; nd.command(rows, 'sender', { action: 'UNWATCH', ...source });
  assert.throws(() => nd.beginSend(rows, cancelled), /not ready/);
});
