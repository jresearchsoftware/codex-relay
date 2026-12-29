import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import vm from 'node:vm';

const skill = readFileSync(new URL('../skill/SKILL.md', import.meta.url), 'utf8');
const helperCode = readFileSync(new URL('../skill/scripts/dispatcher.js', import.meta.url), 'utf8');
const sessionCode = readFileSync(new URL('../skill/scripts/session.js', import.meta.url), 'utf8');
const blocks = [...skill.matchAll(/^```js\n([\s\S]*?)^```/gm)].map(match => match[1]);
const loader = blocks.find(block => block.startsWith("store('nd.open',null)"));
const observation = blocks.find(block => block.includes('text(await s.observe())'));
const delivery = blocks.find(block => block.includes('text(await s.deliver('));
const settlement = blocks.find(block => block.includes("s.settle({kind:'event'"));
const binding = { hostId: 'local', threadId: 'dispatcher', turnId: 'current', processedIds: [] };
const final = text => ({ type: 'agentMessage', phase: 'final_answer', text });
const turn = (id, status, text = '') => ({ id, status, items: [final(text)] });
const native = (id, sender = 'sender', input = '{"action":"LIST"}') => ({ type: 'functionCallOutput', id,
  namespace: 'codex_app', name: 'send_message_to_thread', output: { truncated: false,
    text: `<codex_delegation><source_thread_id>${sender}</source_thread_id><input>${input}</input></codex_delegation>` } });

// Every cell gets a fresh VM and store/load clone both directions. The loader,
// observe, delivery and settlement cells come from the actual shipped Skill.
async function fixture({ read, send, clock = { now: 0 }, wrap = value => value, alias = 'codex_app__' } = {}) {
  const cache = new Map(), output = [], loads = [];
  const items = [native('watch')];
  const tools = { exec_command: async () => ({ exit_code: 0, output: JSON.stringify({ 'dispatcher.js': helperCode, 'session.js': sessionCode }) }) };
  const calls = [];
  for (const name of ['list_threads', 'read_thread', 'wait_threads']) tools[alias + name] = async args => {
    calls.push({ name, args, at: clock.now });
    return wrap(read ? await read(name, args, items) : args.threadId === 'dispatcher'
      ? { thread: { id: 'dispatcher', hostId: 'local' }, turns: [{ id: 'current', status: 'inProgress', items, nextItemCursor: null }] }
      : { thread: { id: args.threadId, hostId: args.hostId }, turns: [turn('anchor', 'completed', 'READY')] });
  };
  tools[alias + 'send_message_to_thread'] = async args => send ? send(args, cache) : { fixture: 'confirmed', recipient: args.threadId };
  const cell = async code => {
    const DateInCell = class extends Date { static now() { return clock.now; } };
    const context = { tools, text: value => output.push(structuredClone(value)), Date: DateInCell,
      setTimeout: (callback, ms) => { if (clock.sleep) clock.sleep(ms); else clock.now += ms; callback(); return 1; },
      load: key => { loads.push(key); return structuredClone(cache.get(key)); },
      store: (key, value) => cache.set(key, structuredClone(value)) };
    return new vm.Script('(async()=>{\n' + code + '\n})()').runInNewContext(context);
  };
  await cell(loader);
  await cell(`const s=(0,eval)(load('nd.open'));s.bind(${JSON.stringify(binding)});await s.inbox()`);
  const register = async (id = 'watch', sender = 'sender', spec = {}) => cell(`const s=(0,eval)(load('nd.open'));
s.subscribe(${JSON.stringify(id)},${JSON.stringify(sender)},${JSON.stringify({ hostId: 'local', threadId: 'source', turnId: 'anchor', mode: 'marker', markers: ['READY'], ...spec })})`);
  return { cell, cache, output, loads, items, calls, clock, register };
}

test('exact shipped event invocation and separate settlement work with deep-copy state and bind the selected recipient', async () => {
  let sends = 0;
  const f = await fixture({ send: async (args, cache) => {
    sends++; assert.equal(cache.get('nd.state').rows[0].state, 'sending', 'saved before native send');
    assert.equal(args.threadId, 'sender'); assert.equal(JSON.parse(args.prompt).registrationTurn, 'anchor');
    return 'Opaque native response';
  } });
  await f.register(); await f.cell(observation);
  const before = f.loads.length;
  await f.cell(delivery.replace('VERIFIED_EVENT_KEY', 'event-1'));
  assert.equal(f.loads.slice(before).filter(key => key === 'nd.state').length, 1);
  assert.equal(sends, 1); assert.equal(f.cache.get('nd.state').rows[0].state, 'sending');
  await f.cell(settlement.replace('VERIFIED_EVENT_KEY', 'event-1'));
  assert.equal(f.cache.get('nd.state').rows.length, 0);
});

test('exact shipped invocation pauses a thrown/unknown send and refuses replay across copy-on-load cells', async () => {
  for (const thrown of [false, true]) {
    let sends = 0;
    const f = await fixture({ send: async () => { sends++; if (thrown) throw Error('Response lost'); return {}; } });
    await f.register(); await f.cell(observation);
    const sendCell = delivery.replace('VERIFIED_EVENT_KEY', 'event-1');
    if (thrown) await assert.rejects(f.cell(sendCell), /Response lost/);
    else {
      await f.cell(sendCell);
      assert.equal(f.cache.get('nd.state').rows[0].state, 'sending', 'no guessed success for {}');
      await f.cell(settlement.replace('VERIFIED_EVENT_KEY', 'event-1').replace("'sent'", "'unknown'"));
    }
    assert.equal(f.cache.get('nd.state').rows[0].reason, 'delivery-unknown');
    await assert.rejects(f.cell(sendCell), /not ready/); assert.equal(sends, 1);
  }
});

test('cancellation at the delivery checkpoint cannot redirect an authorized A selection to ready B', async () => {
  let sends = 0;
  const f = await fixture({ send: async () => { sends++; return 'confirmed'; } });
  f.items.push(native('watch-b', 'second'));
  await f.cell("const s=(0,eval)(load('nd.open'));await s.inbox()");
  await f.register(); await f.register('watch-b', 'second'); await f.cell(observation);
  f.items.push(native('cancel-a'));
  const sendCell = delivery.replace('VERIFIED_EVENT_KEY', 'event-1');
  await f.cell(sendCell); assert.equal(f.output.at(-1).reason, 'inbox'); assert.equal(sends, 0);
  await f.cell("const s=(0,eval)(load('nd.open'));s.cancel('cancel-a','sender',{hostId:'local',threadId:'source',turnId:'anchor'})");
  await assert.rejects(f.cell(sendCell), /no longer exists/); assert.equal(sends, 0);
  assert.equal(f.cache.get('nd.state').rows[0]._deliveryKey, 'event-2');
  await f.cell(delivery.replace('VERIFIED_EVENT_KEY', 'event-2')); assert.equal(sends, 1);
});

test('session replies retain LIST shape, auto-receipt only handled items/outcomes, and progress across copied cells', async () => {
  const payloads = [];
  const f = await fixture({ send: async args => { payloads.push(JSON.parse(args.prompt)); return 'confirmed'; } });
  await f.register();
  f.items.push(native('list-one'), native('list-two'));
  await f.cell("const s=(0,eval)(load('nd.open'));await s.inbox();s.snapshot('list-one','sender');s.snapshot('list-two','sender')");
  assert.equal(f.cache.get('nd.state').inbox.pending.length, 2);
  for (const id of ['list-one', 'list-two']) {
    await f.cell(`const s=(0,eval)(load('nd.open'));text(await s.deliver({kind:'reply',id:'${id}'},tools.codex_app__send_message_to_thread))`);
    await f.cell(`const s=(0,eval)(load('nd.open'));s.settle({kind:'reply',id:'${id}'},'sent')`);
  }
  assert.equal(payloads.length, 2); assert.equal(payloads[0].length, 1);
  assert.equal(Object.hasOwn(payloads[0][0], '_deliveryKey'), false);
  assert.deepEqual(f.cache.get('nd.state').inbox.processedIds, ['watch', 'list-one', 'list-two']);
  assert.equal(f.cache.get('nd.state').inbox.pending.length, 0);
});

test('positively verified direct LIST non-delivery preserves its pending receipt and permits a later reconciled attempt', async () => {
  let sends = 0;
  const f = await fixture({ send: async () => { sends++; return 'Fixture native response'; } });
  await f.register(); f.items.push(native('list'));
  await f.cell("const s=(0,eval)(load('nd.open'));await s.inbox();s.snapshot('list','sender')");
  const reply = "const s=(0,eval)(load('nd.open'));text(await s.deliver({kind:'reply',id:'list'},tools.codex_app__send_message_to_thread))";
  await f.cell(reply);
  await f.cell("const s=(0,eval)(load('nd.open'));s.settle({kind:'reply',id:'list'},'not-sent')");
  let state = f.cache.get('nd.state');
  assert.equal(state.inbox.handled.find(record => record.id === 'list').replyState, 'ready');
  assert.equal(state.inbox.pending[0].id, 'list'); assert.equal(state.inbox.processedIds.includes('list'), false);
  await f.cell(reply);
  await f.cell("const s=(0,eval)(load('nd.open'));s.settle({kind:'reply',id:'list'},'sent')");
  state = f.cache.get('nd.state');
  assert.equal(sends, 2); assert.equal(state.inbox.pending.length, 0); assert.ok(state.inbox.processedIds.includes('list'));
});

test('cached read bootstrap normalizes raw JSON, MCP content and direct objects with both native aliases', async () => {
  for (const alias of ['codex_app__', 'mcp__codex_app__']) for (const wrap of [value => value,
    value => JSON.stringify(value), value => ({ content: [{ type: 'text', text: JSON.stringify(value) }] })]) {
    const f = await fixture({ alias, wrap }); await f.register(); await f.cell(observation);
    assert.equal(f.output.at(-1).reason, 'deliver'); assert.equal(f.cache.get('nd.state').rows[0].event.marker, 'READY');
  }
});

test('cached bootstrap preserves transient wait causes and manual error boundaries across both native aliases', async () => {
  for (const alias of ['codex_app__', 'mcp__codex_app__']) for (const kind of ['thrown', 'mcp', 'json-rpc', 'raw-json', 'denied', 'malformed', 'abort', 'syntax']) {
    let waits = 0;
    const f = await fixture({ alias, read: async (name, args, items) => {
      if (name === 'wait_threads') {
        waits++;
        const error = { code: -32000, message: 'Codex app tool request failed' };
        if (kind === 'thrown') throw Object.assign(Error(error.message), { code: error.code });
        if (kind === 'abort' || kind === 'syntax') throw Object.assign(Error(error.message), { code: error.code,
          cause: kind === 'abort' ? new DOMException('Aborted', 'AbortError') : new SyntaxError('Malformed') });
        if (kind === 'malformed') return '{broken';
        if (kind === 'denied') error.data = { code: -32602, message: 'Invalid request' };
        return kind === 'mcp' || kind === 'denied' ? { isError: true, content: [{ type: 'text', text: JSON.stringify(error) }] }
          : kind === 'raw-json' ? JSON.stringify({ error }) : { error };
      }
      return args.threadId === 'dispatcher' ? { thread: { id: 'dispatcher', hostId: 'local' },
        turns: [{ id: 'current', status: 'inProgress', items, nextItemCursor: null }] }
        : { thread: { id: 'source', hostId: 'local' }, turns: [turn('anchor', waits ? 'completed' : 'inProgress', 'READY')] };
    } });
    await f.register();
    if (['denied', 'malformed', 'abort', 'syntax'].includes(kind)) {
      await assert.rejects(f.cell(observation)); assert.equal(f.cache.get('nd.state').rows[0].state, 'watching');
    } else { await f.cell(observation); assert.equal(f.output.at(-1).reason, 'deliver'); }
    assert.equal(waits, 1);
  }
});

test('named plain and cross-realm errors retain nested denial or invalid evidence outside cause/data', async () => {
  for (const message of ['Permission denied', 'Invalid request']) for (const objectKind of ['plain', 'error']) {
    let waits=0;
    const f=await fixture({read:async(name,args,items)=>{
      if(name==='wait_threads') {
        waits++;
        const detail={transport:{details:{message}}};
        throw objectKind==='plain'
          ? {name:'McpError',code:-32000,message:'Codex app tool request failed',...detail}
          : Object.assign(Error('Codex app tool request failed'),{code:-32000,...detail});
      }
      return args.threadId==='dispatcher'
        ? {thread:{id:'dispatcher',hostId:'local'},turns:[{id:'current',status:'inProgress',items,nextItemCursor:null}]}
        : {thread:{id:'source',hostId:'local'},turns:[turn('anchor',waits?'completed':'inProgress','READY')]};
    }});
    await f.register();await assert.rejects(f.cell(observation));
    assert.equal(waits,1);assert.equal(f.cache.get('nd.state').rows[0].state,'watching');
    assert.equal(f.cache.get('nd.state').rows[0].event,undefined);
  }
});

test('event keys retain their high-water mark after empty rows, re-entry and duplicate handled IDs', async () => {
  const f = await fixture(); await f.register(); await f.cell(observation);
  await f.cell(delivery.replace('VERIFIED_EVENT_KEY', 'event-1'));
  await f.cell(settlement.replace('VERIFIED_EVENT_KEY', 'event-1'));
  await f.register(); // A repeated already-handled native ID cannot resurrect a sent watch.
  assert.equal(f.cache.get('nd.state').rows.length, 0); assert.equal(f.cache.get('nd.state').nextKey, 2);
  f.items.push(native('fresh'));
  await f.cell("const s=(0,eval)(load('nd.open'));await s.inbox()");
  await f.register('fresh', 'sender', { turnId: 'fresh-anchor' });
  await f.register('fresh', 'sender', { turnId: 'fresh-anchor' });
  assert.equal(f.cache.get('nd.state').rows[0]._deliveryKey, 'event-2'); assert.equal(f.cache.get('nd.state').nextKey, 3);
  await assert.rejects(f.cell(delivery.replace('VERIFIED_EVENT_KEY', 'event-1')), /no longer exists/);
});

test('verified stopped-turn rebinding retains watches, keys and recovery while refusing unresolved state or another dispatcher', async () => {
  let actualTurn='current';
  const f = await fixture({read:async(name,args,items)=>args.threadId==='dispatcher'
    ? {thread:{id:'dispatcher',hostId:'local'},turns:[{id:actualTurn,status:'inProgress',items:actualTurn==='current'?items:[],nextItemCursor:null}]}
    : {thread:{id:'source',hostId:'local'},turns:[turn('anchor','completed','READY')]}});await f.register();
  const saved=f.cache.get('nd.state');saved.inbox.waitRecovery={failures:4,retryAt:75000};f.cache.set('nd.state',saved);
  actualTurn='next';await f.cell("const s=(0,eval)(load('nd.open'));s.bind({hostId:'local',threadId:'dispatcher',turnId:'next',processedIds:[]})");
  let state=f.cache.get('nd.state');
  assert.equal(state.rows[0]._deliveryKey,'event-1');assert.equal(state.rows[0].turnId,'anchor');assert.equal(state.nextKey,2);
  assert.deepEqual(state.inbox.waitRecovery,{failures:4,retryAt:75000});assert.equal(state.inbox.turnId,'next');
  await f.cell(observation);assert.equal(f.output.at(-1).reason,'deliver');
  assert.equal(f.cache.get('nd.state').rows[0].event.registrationTurn,'anchor');
  await assert.rejects(f.cell("const s=(0,eval)(load('nd.open'));s.bind({hostId:'local',threadId:'other',turnId:'next',processedIds:[]})"),/designated dispatcher/);
  state.inbox.pending=[native('unprocessed')];f.cache.set('nd.state',state);
  await assert.rejects(f.cell("const s=(0,eval)(load('nd.open'));s.bind({hostId:'local',threadId:'dispatcher',turnId:'third',processedIds:[]})"),/Reconcile the old/);
});

test('active interruption returns the actual shipped observe cell immediately without a post-signal native operation', async () => {
  let signalled = false;
  const f = await fixture({ read: async (name, args, items) => {
    assert.equal(signalled, false, 'no read after native signal in this cell');
    if (name === 'wait_threads') { signalled = true; return { message: 'Wait interrupted by new input.', timedOut: false }; }
    return args.threadId === 'dispatcher' ? { thread: { id: 'dispatcher', hostId: 'local' },
      turns: [{ id: 'current', status: 'inProgress', items, nextItemCursor: null }] }
      : { thread: { id: 'source', hostId: 'local' }, turns: [turn('anchor', 'inProgress')] };
  } });
  await f.register(); await f.cell(observation);
  assert.equal(f.output.at(-1).reason, 'inbox'); assert.deepEqual(f.output.at(-1).pending, []);
  assert.equal(f.cache.get('nd.pumpRunning'), false); assert.equal(f.cache.get('nd.state').rows[0].state, 'watching');
});

test('the actual observe cell ends 45 seconds after active becomes inactive and only the next cell sees provider-hidden input', async () => {
  const clock = { now: 0 }; let visible = false;
  const queued = native('hidden-list');
  const f = await fixture({ clock, read: async (name, args, items) => {
    if (name === 'wait_threads') { clock.now = 20000; return { timedOut: false, wake: { reason: 'turnCompleted' } }; }
    if (args.threadId === 'dispatcher') return { thread: { id: 'dispatcher', hostId: 'local' },
      turns: [{ id: 'current', status: 'inProgress', items: [...items, ...(visible && clock.now >= 33000 ? [queued] : [])], nextItemCursor: null }] };
    return { thread: { id: 'source', hostId: 'local' }, turns: [turn('anchor', clock.now < 20000 ? 'inProgress' : 'completed', 'Intermediate')] };
  } });
  await f.register(); await f.cell(observation);
  assert.equal(clock.now, 65000); assert.equal(f.output.at(-1).reason, 'inactive');
  assert.deepEqual(f.output.at(-1).pending, []); assert.equal(f.cache.get('nd.pumpRunning'), false);
  assert.equal(f.cache.get('nd.state').rows[0].last, 'anchor');
  visible = true; // Modeled provider exposes its queued input at the real cell boundary.
  await f.cell("const s=(0,eval)(load('nd.open'));text(await s.inbox())");
  assert.deepEqual(f.output.at(-1).map(item => item.id), ['hidden-list']);
  assert.equal(f.cache.get('nd.state').inbox.processedIds.includes('hidden-list'), false);
});

test('inactive recovery caps 60-second retry backoff at the model boundary and retains recovery/history across cells', async () => {
  const clock = { now: 0 };
  const f = await fixture({ clock, read: async (name, args, items) => {
    assert.equal(name, 'read_thread', 'inactive recovery never starts a useless wait');
    if (args.threadId === 'dispatcher') return { thread: { id: 'dispatcher', hostId: 'local' },
      turns: [{ id: 'current', status: 'inProgress', items, nextItemCursor: null }] };
    return { thread: { id: 'source', hostId: 'local' }, turns: [...(clock.now >= 50000 ? [turn('result', 'completed', 'READY')] : []), turn('anchor', 'completed', 'Intermediate')] };
  } });
  await f.register();
  const state = f.cache.get('nd.state'); state.inbox.waitRecovery = { failures: 5, retryAt: 60000 }; f.cache.set('nd.state', state);
  await f.cell(observation);
  assert.equal(clock.now, 45000); assert.equal(f.output.at(-1).reason, 'inactive');
  assert.deepEqual(f.cache.get('nd.state').inbox.waitRecovery, { failures: 5, retryAt: 60000 });
  assert.equal(f.cache.get('nd.state').rows[0].last, 'anchor');
  await f.cell(observation); assert.equal(clock.now, 50000); assert.equal(f.output.at(-1).reason, 'deliver');
  assert.equal(f.cache.get('nd.state').rows[0].event.registrationTurn, 'anchor');
  assert.equal(f.cache.get('nd.state').rows[0].event.turnId, 'result');
  for (const address of ['dispatcher', 'source']) {
    const reads = f.calls.filter(call => call.name === 'read_thread' && call.args.threadId === address).map(call => call.at);
    assert.ok(reads.every((at, index) => !index || at - reads[index - 1] <= 5000));
  }
});

test('fresh inactive invocations get fresh budgets and clock rollback cannot extend one into a future deadline', async () => {
  const clock = { now: 100000, elapsed: 0, rolled: false, sleep(ms) {
    this.elapsed += ms;
    if (!this.rolled) { this.now -= 60000; this.rolled = true; } else this.now += ms;
  } };
  const f = await fixture({ clock, read: async (name, args, items) => {
    assert.equal(name, 'read_thread');
    return args.threadId === 'dispatcher' ? { thread: { id: 'dispatcher', hostId: 'local' },
      turns: [{ id: 'current', status: 'inProgress', items, nextItemCursor: null }] }
      : { thread: { id: 'source', hostId: 'local' }, turns: [turn('anchor', 'completed', 'Intermediate')] };
  } });
  await f.register(); await f.cell(observation);
  assert.equal(f.output.at(-1).reason, 'inactive'); assert.equal(clock.elapsed, 5000);
  const before = clock.elapsed; await f.cell(observation);
  assert.equal(f.output.at(-1).reason, 'inactive'); assert.equal(clock.elapsed - before, 45000, 'no hot loop from an old expired deadline');
});

test('active quiet observation keeps multiple waits in the same actual long cell without a 45-second model return', async () => {
  const clock = { now: 0 };
  const f = await fixture({ clock, read: async (name, args, items) => {
    if (name === 'wait_threads') { clock.now += Math.min(args.timeoutMs, 300000 - clock.now); return { timedOut: true }; }
    return args.threadId === 'dispatcher' ? { thread: { id: 'dispatcher', hostId: 'local' },
      turns: [{ id: 'current', status: 'inProgress', items, nextItemCursor: null }] }
      : { thread: { id: 'source', hostId: 'local' }, turns: [turn('anchor', clock.now < 300000 ? 'inProgress' : 'completed', 'READY')] };
  } });
  await f.register(); await f.cell(observation);
  assert.equal(clock.now, 300000); assert.equal(f.output.at(-1).reason, 'deliver');
  assert.equal(f.calls.filter(call => call.name === 'wait_threads').length, 3);
});
