import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import vm from 'node:vm';

const skill = readFileSync(new URL('../skill/SKILL.md', import.meta.url), 'utf8');
const helperCode = readFileSync(new URL('../skill/scripts/dispatcher.js', import.meta.url), 'utf8');
const sessionCode = readFileSync(new URL('../skill/scripts/session.js', import.meta.url), 'utf8');
const blocks = [...skill.matchAll(/^```js\n([\s\S]*?)^```/gm)].map(match => match[1]);
const loader = blocks.find(block => block.includes("store('nd.open',null)"));
const observation = blocks.find(block => block.includes('text(await s.observe())'));
const delivery = blocks.find(block => block.includes('text(await s.deliver('));
const settlement = blocks.find(block => block.includes("s.settle({kind:'event'"));
const client = blocks.find(block => block.includes("const watch={action:'WATCH'"));
const freshBinding = blocks.find(block => block.includes("s.bind({hostId:'local',threadId:'CURRENT_DISPATCHER_THREAD'"));
const binding = { hostId: 'local', threadId: 'dispatcher', turnId: 'current', processedIds: [] };
const final = text => ({ type: 'agentMessage', phase: 'final_answer', text });
const turn = (id, status, text = '') => ({ id, status, items: [final(text)] });
const native = (id, sender = 'sender', input = '{"action":"LIST"}') => ({ type: 'functionCallOutput', id,
  namespace: 'codex_app', name: 'send_message_to_thread', output: { truncated: false,
    text: `<codex_delegation><source_thread_id>${sender}</source_thread_id><input>${input}</input></codex_delegation>` } });

// Every cell gets a fresh VM and store/load clone both directions. The loader,
// observe, delivery and settlement cells come from the actual shipped Skill.
async function fixture({ read, send, clock = { now: 0 }, wrap = value => value, alias = 'codex_app__', initialSender = 'sender' } = {}) {
  const cache = new Map(), output = [], loads = [], codeReads = [];
  const items = [native('watch',initialSender)];
  const tools = { exec_command: async args => {
    codeReads.push(args);
    return { exit_code: 0, output: JSON.stringify({ 'dispatcher.js': helperCode, 'session.js': sessionCode }) };
  } };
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
  return { cell, cache, output, loads, items, calls, clock, register, codeReads, tools };
}

const bootCurrent = (turnId = 'current') => freshBinding.replace('CURRENT_DISPATCHER_THREAD', 'dispatcher')
  .replace('CURRENT_DISPATCHER_TURN', turnId);
const replyCell = id => `const s=(0,eval)(load('nd.open'));text(await s.deliver({kind:'reply',id:'${id}'},tools.codex_app__send_message_to_thread));s.settle({kind:'reply',id:'${id}'},'sent')`;

test('canonical cold startup loads missing code and state, consumes only fresh native input, observes both modes and settles idle once', async () => {
  for (const mode of ['marker', 'turn-completed']) {
    let cold = false, completed = false;
    const sent = [], currentItems = [];
    const historicalItems = [native('old-watch', 'old-pm', '{"action":"WATCH"}'), native('old-list', 'old-pm'),
      native('old-cancel', 'cancelled-pm', '{"action":"UNWATCH"}'),
      { type: 'agentMessage', phase: 'final_answer', text: 'Old callback outcome unknown; notification permission withdrawn.' }];
    const f = await fixture({ read: async (name, args, items) => {
      if (name === 'wait_threads') {
        assert.equal(completed, false); completed = true;
        return { timedOut: false, wake: { reason: 'turnCompleted' } };
      }
      if (args.threadId === 'dispatcher') return { thread: { id: 'dispatcher', hostId: 'local' }, turns: cold
        ? [{ id: 'fresh', status: 'inProgress', items: currentItems, nextItemCursor: null },
          { id: 'old', status: 'completed', items: historicalItems, nextItemCursor: null }]
        : [{ id: 'current', status: 'inProgress', items, nextItemCursor: null }] };
      assert.equal(args.threadId, 'fresh-source', 'historical source is never observed again');
      return { thread: { id: args.threadId, hostId: args.hostId }, turns: [turn('fresh-anchor', completed ? 'completed' : 'inProgress', completed ? 'READY' : '')] };
    }, send: async args => { sent.push({ recipient: args.threadId, payload: JSON.parse(args.prompt) }); return 'Confirmed synthetic send'; } });
    // Simulate complete cache loss between turns. No bespoke reload instruction
    // or seeded subscription is involved: execute the loader and bind cells
    // extracted from the canonical Skill, then explicit model translations.
    for (const key of ['nd.open', 'nd.code', 'nd.session', 'nd.state']) f.cache.delete(key);
    cold = true;
    const spec = { hostId: 'local', threadId: 'fresh-source', turnId: 'fresh-anchor', mode,
      markers: mode === 'marker' ? ['READY'] : undefined };
    currentItems.push({ type: 'agentMessage', phase: 'commentary', text: JSON.stringify({ action: 'WATCH', ...spec }) },
      native('fresh-watch', 'fresh-pm', JSON.stringify({ action: 'WATCH', ...spec })),
      native('fresh-list', 'fresh-pm'), native('other-list', 'other-pm'));
    await f.cell(loader); await f.cell(bootCurrent('fresh'));
    assert.equal(f.codeReads.length, 2);
    assert.deepEqual(f.output.at(-1).map(item => item.id), ['fresh-watch', 'fresh-list', 'other-list']);
    await f.register('fresh-watch', 'fresh-pm', spec);
    await f.cell("const s=(0,eval)(load('nd.open'));s.snapshot('fresh-list','fresh-pm');s.snapshot('other-list','other-pm')");
    await f.cell(replyCell('fresh-list')); await f.cell(replyCell('other-list'));
    assert.equal(sent[0].recipient, 'fresh-pm'); assert.equal(sent[0].payload[0].state, 'watching');
    assert.equal(sent[0].payload[0].turnId, 'fresh-anchor');
    assert.deepEqual(sent[1], { recipient: 'other-pm', payload: [] });
    await f.cell(observation);
    assert.equal(f.calls.filter(call => call.name === 'wait_threads').length, 1, 'real selected helper invokes the native wait boundary');
    assert.equal(f.output.at(-1).reason, 'deliver');
    await f.cell(delivery.replace('VERIFIED_EVENT_KEY', 'event-1'));
    await f.cell(settlement.replace('VERIFIED_EVENT_KEY', 'event-1'));
    await f.cell(observation);
    assert.equal(f.output.at(-1).reason, 'idle');
    assert.equal(f.cache.get('nd.pumpRunning'), false);
    assert.equal(sent.length, 3, 'two fresh scoped LIST replies and exactly one callback, no historical send');
    assert.equal(sent[2].recipient, 'fresh-pm');
    assert.equal(sent[2].payload.event, mode); assert.equal(sent[2].payload.turnId, 'fresh-anchor');
    assert.equal(sent[2].payload.registrationTurn, 'fresh-anchor');
    assert.equal(f.cache.get('nd.state').rows.length, 0);
    await f.cell(loader);
    assert.equal(f.codeReads.length, 2, 'warm startup reuses all cached code');
    assert.equal(sent.length, 3);
  }
});

test('code-only loss preserves rows, LIST snapshots and unknown attempts; existing stopped-turn reconciliation still owns rebind', async () => {
  let actualTurn = 'current', sends = 0;
  const f = await fixture({ read: async (name, args, items) => args.threadId === 'dispatcher'
    ? { thread: { id: 'dispatcher', hostId: 'local' }, turns: [{ id: actualTurn, status: 'inProgress', items: actualTurn === 'current' ? items : [], nextItemCursor: null },
      ...(actualTurn === 'current' ? [] : [{ id: 'current', status: 'interrupted', items, nextItemCursor: null }])] }
    : { thread: { id: args.threadId, hostId: args.hostId }, turns: [turn('anchor', 'completed', 'READY')] },
    send: async () => { sends++; throw Error('Old send uncertain'); } });
  await f.register(); await f.cell(observation); f.items.push(native('unattempted-list'));
  await f.cell("const s=(0,eval)(load('nd.open'));await s.inbox();s.snapshot('unattempted-list','sender')");
  await assert.rejects(f.cell(delivery.replace('VERIFIED_EVENT_KEY', 'event-1')), /Old send uncertain/);
  const before = structuredClone(f.cache.get('nd.state'));
  for (const key of ['nd.open', 'nd.code', 'nd.session']) f.cache.delete(key);
  await f.cell(loader);
  assert.deepEqual(f.cache.get('nd.state'), before, 'loader never resets surviving subscription/delivery state');
  actualTurn = 'next';
  await f.cell("const s=(0,eval)(load('nd.open'));await s.reconcile()");
  await assert.rejects(f.cell(bootCurrent('next')), /uncertain deliveries/);
  assert.equal(f.cache.get('nd.state').rows[0].reason, 'delivery-unknown');
  assert.equal(f.cache.get('nd.state').inbox.handled.find(row => row.id === 'unattempted-list').replyState, 'ready');
  assert.equal(sends, 1, 'cold code reload never retries an uncertain send');
});

test('canonical loader refuses another pump and fails closed on selected runtime read failure without erasing state', async () => {
  const f = await fixture(); await f.register();
  const before = structuredClone(f.cache.get('nd.state'));
  f.cache.set('nd.pumpRunning', true); f.cache.delete('nd.code');
  await assert.rejects(f.cell(loader), /existing native cell/);
  assert.equal(f.codeReads.length, 1); assert.deepEqual(f.cache.get('nd.state'), before);
  f.cache.set('nd.pumpRunning', false);
  f.tools.exec_command = async () => ({ exit_code: 1, output: 'Selected digest mismatch' });
  await assert.rejects(f.cell(loader), /Cannot load selected Dispatcher runtime/);
  assert.deepEqual(f.cache.get('nd.state'), before);
  assert.equal(f.cache.get('nd.open'), null);
});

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
    ? {thread:{id:'dispatcher',hostId:'local'},turns:[{id:actualTurn,status:'inProgress',items:actualTurn==='current'?items:[],nextItemCursor:null},
      ...(actualTurn==='current'?[]:[{id:'current',status:'completed',items,nextItemCursor:null}])]}
    : {thread:{id:'source',hostId:'local'},turns:[turn('anchor','completed','READY')]}});await f.register();
  const saved=f.cache.get('nd.state');saved.inbox.waitRecovery={failures:4,retryAt:75000};f.cache.set('nd.state',saved);
  actualTurn='next';await f.cell("const s=(0,eval)(load('nd.open'));await s.reconcile();s.bind({hostId:'local',threadId:'dispatcher',turnId:'next',processedIds:[]})");
  let state=f.cache.get('nd.state');
  assert.equal(state.rows[0]._deliveryKey,'event-1');assert.equal(state.rows[0].turnId,'anchor');assert.equal(state.nextKey,2);
  assert.deepEqual(state.inbox.waitRecovery,{failures:4,retryAt:75000});assert.equal(state.inbox.turnId,'next');
  await f.cell(observation);assert.equal(f.output.at(-1).reason,'deliver');
  assert.equal(f.cache.get('nd.state').rows[0].event.registrationTurn,'anchor');
  await assert.rejects(f.cell("const s=(0,eval)(load('nd.open'));s.bind({hostId:'local',threadId:'other',turnId:'next',processedIds:[]})"),/designated dispatcher/);
  state.inbox.pending=[native('unprocessed')];f.cache.set('nd.state',state);
  await assert.rejects(f.cell("const s=(0,eval)(load('nd.open'));s.bind({hostId:'local',threadId:'dispatcher',turnId:'third',processedIds:[]})"),/Reconcile the old/);
});

test('the shipped client always requests protocol-1 LIST after WATCH, including an uncertain WATCH transport', async () => {
  assert.ok(client);
  for (const alias of ['codex_app__', 'mcp__codex_app__']) for (const uncertain of [false, true]) {
    const calls=[];
    const f=await fixture({alias,send:async args=>{
      calls.push(args);
      if (uncertain && JSON.parse(args.prompt).action==='WATCH') throw Error('WATCH response lost');
      return 'Native response requiring inspection';
    }});
    if (uncertain) await assert.rejects(f.cell(client),/WATCH response lost/);
    else await f.cell(client);
    assert.deepEqual(calls.map(call=>JSON.parse(call.prompt).action),['WATCH','LIST']);
    assert.ok(calls.every(call=>call.hostId==='local' && call.threadId==='VERIFIED_DISPATCHER'));
    assert.deepEqual(JSON.parse(calls[1].prompt),{action:'LIST'});
    assert.equal(f.cache.get('nd.state').rows.length,0,'client does not claim dispatcher observation from send success');
  }
});

test('two PMs survive an unprocessed WATCH across rebinding; delayed old LIST stays old and fresh LIST confirms its own sender', async () => {
  let actualTurn='current';const currentItems=[],sent=[];
  const f=await fixture({initialSender:'pm-a',read:async(name,args,items)=>args.threadId==='dispatcher'
    ? {thread:{id:'dispatcher',hostId:'local'},turns:actualTurn==='current'
      ? [{id:'current',status:'inProgress',items,nextItemCursor:null}]
      : [{id:actualTurn,status:'inProgress',items:currentItems,nextItemCursor:null},
        {id:'current',status:'interrupted',items,nextItemCursor:null}]}
    : {thread:{id:args.threadId,hostId:args.hostId},turns:[turn('anchor','inProgress')]},
    send:async args=>{sent.push({recipient:args.threadId,payload:JSON.parse(args.prompt)});return 'Confirmed fixture send'}});
  await f.register('watch','pm-a');
  f.items.push(native('list-a','pm-a'),native('stale-b','pm-b'));
  await f.cell("const s=(0,eval)(load('nd.open'));await s.inbox();s.snapshot('list-a','pm-a');s.snapshot('stale-b','pm-b')");
  await f.cell("const s=(0,eval)(load('nd.open'));await s.deliver({kind:'reply',id:'list-a'},tools.codex_app__send_message_to_thread);s.settle({kind:'reply',id:'list-a'},'sent')");
  assert.equal(sent[0].recipient,'pm-a');assert.equal(sent[0].payload[0].sender,'pm-a');
  f.items.push(native('watch-b','pm-b')); // Delivered to old turn, never processed there.
  actualTurn='next';
  const bind="s.bind({hostId:'local',threadId:'dispatcher',turnId:'next',processedIds:[]})";
  await assert.rejects(f.cell("const s=(0,eval)(load('nd.open'));await s.inbox()"),/current turn changed/);
  await assert.rejects(f.cell("const s=(0,eval)(load('nd.open'));"+bind),/Reconcile the old/);
  await f.cell("const s=(0,eval)(load('nd.open'));text(await s.reconcile())");
  assert.deepEqual(f.output.at(-1).map(item=>item.id),['stale-b','watch-b']);
  await assert.rejects(f.cell("const s=(0,eval)(load('nd.open'));"+bind),/Reconcile the old/);
  await f.register('watch-b','pm-b');
  await f.cell("const s=(0,eval)(load('nd.open'));"+bind+";await s.inbox()");
  let state=f.cache.get('nd.state');
  assert.deepEqual(state.rows.map(row=>[row.sender,row.turnId,row._deliveryKey]),[['pm-a','anchor','event-1'],['pm-b','anchor','event-2']]);
  assert.equal(state.inbox.handled.find(row=>row.id==='stale-b').result.length,0,'old snapshot is not silently refreshed');
  await f.cell("const s=(0,eval)(load('nd.open'));await s.deliver({kind:'reply',id:'stale-b'},tools.codex_app__send_message_to_thread);s.settle({kind:'reply',id:'stale-b'},'sent')");
  assert.deepEqual(sent[1],{recipient:'pm-b',payload:[]});
  currentItems.push(native('fresh-b','pm-b'));
  await f.cell("const s=(0,eval)(load('nd.open'));await s.inbox();s.snapshot('fresh-b','pm-b');await s.deliver({kind:'reply',id:'fresh-b'},tools.codex_app__send_message_to_thread);s.settle({kind:'reply',id:'fresh-b'},'sent')");
  assert.equal(sent[2].recipient,'pm-b');assert.equal(sent[2].payload.length,1);
  assert.equal(sent[2].payload[0].sender,'pm-b');assert.equal(sent[2].payload[0].state,'watching');
  assert.equal(sent[2].payload[0].turnId,'anchor');
  state=f.cache.get('nd.state');
  assert.ok(state.inbox.processedIds.includes('watch-b'));assert.ok(state.inbox.processedIds.includes('fresh-b'));
  assert.equal(state.rows.find(row=>row.sender==='pm-a')._deliveryKey,'event-1');
});

test('a current-turn UNWATCH wins over an event whose marker arrives during stopped-turn recovery', async () => {
  let changed=false,completed=false;const currentItems=[],sent=[];
  const f=await fixture({read:async(name,args,items)=>args.threadId==='dispatcher'
    ? {thread:{id:'dispatcher',hostId:'local'},turns:[{id:changed?'next':'current',status:'inProgress',items:changed?currentItems:items,nextItemCursor:null},
      ...(changed?[{id:'current',status:'completed',items,nextItemCursor:null}]:[])]}
    : {thread:{id:'source',hostId:'local'},turns:[...(completed?[turn('result','completed','READY')]:[]),turn('anchor',completed?'completed':'inProgress','intermediate')]},
    send:async args=>{sent.push(args);return 'Confirmed fixture send'}});
  await f.register();
  changed=true;
  await f.cell("const s=(0,eval)(load('nd.open'));await s.reconcile();s.bind({hostId:'local',threadId:'dispatcher',turnId:'next',processedIds:[]})");
  completed=true;await f.cell(observation);
  assert.equal(f.cache.get('nd.state').rows[0].event.turnId,'result');
  currentItems.push(native('cancel','sender'));
  await f.cell(delivery.replace('VERIFIED_EVENT_KEY','event-1'));
  assert.equal(f.output.at(-1).reason,'inbox');assert.equal(sent.length,0);
  await f.cell("const s=(0,eval)(load('nd.open'));s.cancel('cancel','sender',{hostId:'local',threadId:'source',turnId:'anchor'})");
  await assert.rejects(f.cell(delivery.replace('VERIFIED_EVENT_KEY','event-1')),/no longer exists/);
  assert.equal(sent.length,0);assert.equal(f.cache.get('nd.state').rows.length,0);
});

test('three-turn reconciliation drains intervening WATCH/LIST/UNWATCH chronologically across turn/item pages without losing either PM', async () => {
  let changed=false;const sent=[];
  const middle=[native('watch-b','pm-b'),native('list-b','pm-b'),native('cancel-a','pm-a'),native('list-a','pm-a')];
  const f=await fixture({initialSender:'pm-a',read:async(name,args,items)=>{
    if (args.threadId!=='dispatcher') return {thread:{id:args.threadId,hostId:args.hostId},turns:[turn('anchor','completed','READY')]};
    if (!changed) return {thread:{id:'dispatcher',hostId:'local'},turns:[{id:'current',status:'inProgress',items,nextItemCursor:null}]};
    if (args.itemCursor) return {threadId:'dispatcher',turnId:'middle',items:middle.slice(0,2),nextItemCursor:null};
    if (args.cursor==='middle-page') return {thread:{id:'dispatcher',hostId:'local'},turns:[
      {id:'middle',status:'completed',items:middle.slice(2),nextItemCursor:'older-middle-items',itemPage:{hasMore:true}}],page:{nextCursor:'old-page'}};
    if (args.cursor==='old-page') return {thread:{id:'dispatcher',hostId:'local'},turns:[{id:'current',status:'interrupted',items,nextItemCursor:null}]};
    return {thread:{id:'dispatcher',hostId:'local'},turns:[{id:'next',status:'inProgress',items:[],nextItemCursor:null}],page:{nextCursor:'middle-page'}};
  },send:async args=>{sent.push({recipient:args.threadId,payload:JSON.parse(args.prompt)});return 'Confirmed fixture send'}});
  await f.register('watch','pm-a');changed=true;
  await f.cell("const s=(0,eval)(load('nd.open'));text(await s.reconcile())");
  assert.deepEqual(f.output.at(-1).map(item=>item.id),middle.map(item=>item.id));
  await f.register('watch-b','pm-b');
  await f.cell("const s=(0,eval)(load('nd.open'));s.snapshot('list-b','pm-b');s.cancel('cancel-a','pm-a',{hostId:'local',threadId:'source',turnId:'anchor'});s.snapshot('list-a','pm-a')");
  await f.cell("const s=(0,eval)(load('nd.open'));text(await s.reconcile())");
  assert.deepEqual(f.output.at(-1).map(item=>item.id),['list-b','list-a'],'repeated drain reuses receipts without replay');
  assert.equal(f.cache.get('nd.state').rows.length,1);
  await f.cell("const s=(0,eval)(load('nd.open'));s.bind({hostId:'local',threadId:'dispatcher',turnId:'next',processedIds:[]});await s.inbox()");
  for (const id of ['list-b','list-a']) await f.cell("const s=(0,eval)(load('nd.open'));await s.deliver({kind:'reply',id:'"+id+"'},tools.codex_app__send_message_to_thread);s.settle({kind:'reply',id:'"+id+"'},'sent')");
  assert.deepEqual(sent.map(entry=>[entry.recipient,entry.payload.map(row=>row.sender)]),[['pm-b',['pm-b']],['pm-a',[]]]);
  await f.cell(observation);await f.cell(delivery.replace('VERIFIED_EVENT_KEY','event-2'));
  await f.cell(settlement.replace('VERIFIED_EVENT_KEY','event-2'));
  assert.equal(sent.length,3);assert.equal(sent[2].recipient,'pm-b');
  assert.equal(sent[2].payload.registrationTurn,'anchor');
  assert.equal(f.cache.get('nd.state').rows.length,0,'cancelled A never receives the ready source callback');
});

test('unsettled or incomplete intervening history blocks transition without erasing the original watch', async () => {
  for (const bad of ['in-progress','missing-items','conflicting-native-id']) {
    let changed=false;
    const f=await fixture({read:async(name,args,items)=>({thread:{id:'dispatcher',hostId:'local'},turns:changed
      ? [{id:'next',status:'inProgress',items:[],nextItemCursor:null},
        {id:'middle',status:bad==='in-progress'?'inProgress':'completed',
          ...(bad==='missing-items'?{}:{items:bad==='conflicting-native-id'?[native('watch','other')]:[],nextItemCursor:null})},
        {id:'current',status:'interrupted',items,nextItemCursor:null}]
      : [{id:'current',status:'inProgress',items,nextItemCursor:null}]})});
    await f.register();const saved=f.cache.get('nd.state');changed=true;
    await assert.rejects(f.cell("const s=(0,eval)(load('nd.open'));await s.reconcile()"));
    assert.deepEqual(f.cache.get('nd.state'),saved);
    await assert.rejects(f.cell("const s=(0,eval)(load('nd.open'));s.bind({hostId:'local',threadId:'dispatcher',turnId:'next',processedIds:[]})"),/Reconcile the old/);
  }
});

test('stopped inbox recovery follows both turn and item pages and refuses missing or unverifiable history without resetting state', async () => {
  for (const bad of [false,'missing','active-old','wrong-thread','wrong-items']) {
    let changed=false;
    const f=await fixture({read:async(name,args,items)=>{
      assert.equal(args.threadId,'dispatcher');
      if (!changed) return {thread:{id:'dispatcher',hostId:'local'},turns:[{id:'current',status:'inProgress',items,nextItemCursor:null}]};
      if (args.itemCursor) return {threadId:'dispatcher',turnId:bad==='wrong-items'?'other':'current',items:[...items,native('late-watch','second')],nextItemCursor:null};
      if (args.cursor) return {thread:{id:bad==='wrong-thread'?'other':'dispatcher',hostId:'local'},turns:bad==='missing'?[]:
        [{id:'current',status:bad==='active-old'?'inProgress':'interrupted',items:[],nextItemCursor:'older-items',itemPage:{hasMore:true}}]};
      return {thread:{id:'dispatcher',hostId:'local'},turns:[{id:'next',status:'inProgress',items:[]}],page:{nextCursor:'older-turns'}};
    }});
    await f.register();const before=f.cache.get('nd.state');changed=true;
    if (bad) {
      await assert.rejects(f.cell("const s=(0,eval)(load('nd.open'));await s.reconcile()"));
      assert.deepEqual(f.cache.get('nd.state'),before);
    } else {
      await f.cell("const s=(0,eval)(load('nd.open'));text(await s.reconcile())");
      assert.deepEqual(f.output.at(-1).map(item=>item.id),['late-watch']);
      assert.equal(f.cache.get('nd.state').inbox.reconciledTo,'next');
      assert.equal(f.cache.get('nd.state').rows[0]._deliveryKey,'event-1');
    }
  }
});

test('unknown event or LIST sends block binding after old-inbox reconciliation and cannot be replayed', async () => {
  for (const kind of ['event','reply']) {
    let changed=false,sends=0;
    const f=await fixture({read:async(name,args,items)=>args.threadId==='dispatcher'
      ? {thread:{id:'dispatcher',hostId:'local'},turns:[{id:changed?'next':'current',status:'inProgress',items:changed?[]:items,nextItemCursor:null},
        ...(changed?[{id:'current',status:'completed',items,nextItemCursor:null}]:[])]}
      : {thread:{id:'source',hostId:'local'},turns:[turn('anchor','completed','READY')]},
      send:async()=>{sends++;throw Error('Ambiguous native send')}});
    await f.register();
    const selection=kind==='event'?{kind:'event',key:'event-1'}:{kind:'reply',id:'list'};
    if (kind==='event') await f.cell(observation);
    else {
      f.items.push(native('list'));
      await f.cell("const s=(0,eval)(load('nd.open'));await s.inbox();s.snapshot('list','sender')");
    }
    const attempt="const s=(0,eval)(load('nd.open'));await s.deliver("+JSON.stringify(selection)+",tools.codex_app__send_message_to_thread)";
    await assert.rejects(f.cell(attempt),/Ambiguous native send/);
    changed=true;await f.cell("const s=(0,eval)(load('nd.open'));await s.reconcile()");
    await assert.rejects(f.cell("const s=(0,eval)(load('nd.open'));s.bind({hostId:'local',threadId:'dispatcher',turnId:'next',processedIds:[]})"),/uncertain deliveries/);
    await assert.rejects(f.cell(attempt));assert.equal(sends,1);
    assert.equal(f.cache.get('nd.state').inbox.turnId,'current');
  }
});

test('genuine volatile loss keeps history external: modeled PM recovery reads completed work directly and registers only its own outstanding source', async () => {
  let lost=false;const currentItems=[],sent=[];
  const f=await fixture({initialSender:'pm-a',read:async(name,args,items)=>args.threadId==='dispatcher'
    ? {thread:{id:'dispatcher',hostId:'local'},turns:[{id:lost?'next':'current',status:'inProgress',items:lost?currentItems:items,nextItemCursor:null},
      ...(lost?[{id:'current',status:'interrupted',items,nextItemCursor:null}]:[])]}
    : {thread:{id:args.threadId,hostId:args.hostId},turns:[turn(args.threadId==='source-a'?'anchor-a':'anchor-b',
      args.threadId==='source-a'?'inProgress':'completed',args.threadId==='source-a'?'':'Actual completed handoff\nREADY')]},
    send:async args=>{
      const payload=JSON.parse(args.prompt);sent.push({recipient:args.threadId,payload});
      if (payload.action) currentItems.push(native(payload.action==='WATCH'?'recovered-a':'verify-a','pm-a',args.prompt));
      return 'Confirmed modeled transport';
    }});
  await f.register('watch','pm-a',{threadId:'source-a',turnId:'anchor-a'});
  f.items.push(native('watch-b','pm-b'));
  await f.cell("const s=(0,eval)(load('nd.open'));await s.inbox()");
  await f.register('watch-b','pm-b',{threadId:'source-b',turnId:'anchor-b'});
  assert.equal(f.cache.get('nd.state').rows.length,2);
  f.cache.delete('nd.state');lost=true; // Actual deletion of the entire volatile runtime, not a bind/reset shortcut.
  await assert.rejects(f.cell("const s=(0,eval)(load('nd.open'));await s.reconcile()"),/Bind verified state/);
  // The driver models verified complete original PM/Dispatcher history and current
  // permission; it is not model/authority qualification. Source readback is real
  // through the selected cached read interface, with synthetic native history.
  await f.cell("text(await tools.codex_app__read_thread({hostId:'local',threadId:'source-b',includeTurns:true}))");
  assert.equal(f.output.at(-1).turns[0].items[0].text,'Actual completed handoff\nREADY');
  assert.equal(sent.length,0,'completed B gets direct readback, no registration/callback replay');
  await f.cell("const s=(0,eval)(load('nd.open'));s.bind({hostId:'local',threadId:'dispatcher',turnId:'next',processedIds:[]});await s.inbox()");
  assert.equal(f.cache.get('nd.state').rows.length,0,'bind cannot reconstruct or replay historical delegations');
  await f.cell(client.replace('VERIFIED_DISPATCHER','dispatcher').replace('SOURCE_HOST','local')
    .replace('SOURCE_THREAD','source-a').replace('INITIAL_WORK_TURN','anchor-a').replace('RELAY_HANDOFF','READY'));
  assert.deepEqual(sent.map(entry=>entry.payload.action),['WATCH','LIST']);
  await f.cell("const s=(0,eval)(load('nd.open'));await s.inbox()");
  await assert.rejects(f.register('recovered-a','pm-b',{threadId:'source-a',turnId:'anchor-a'}),/native wrapper/);
  await f.register('recovered-a','pm-a',{threadId:'source-a',turnId:'anchor-a'});
  await f.cell("const s=(0,eval)(load('nd.open'));s.snapshot('verify-a','pm-a');await s.deliver({kind:'reply',id:'verify-a'},tools.codex_app__send_message_to_thread);s.settle({kind:'reply',id:'verify-a'},'sent')");
  const state=f.cache.get('nd.state');assert.equal(state.rows.length,1);
  assert.equal(state.rows[0].sender,'pm-a');assert.equal(state.rows[0].turnId,'anchor-a');
  assert.equal(sent.length,3);assert.equal(sent[2].recipient,'pm-a');assert.equal(sent[2].payload.length,1);
  assert.ok(sent.every(entry=>!entry.payload.event),'loss recovery sends no duplicate callbacks');
});

test('UNWATCH cannot erase an unknown attempt; its pending cancellation wins after positive non-delivery reconciliation', async () => {
  let sends=0;
  const f=await fixture({send:async()=>{sends++;throw Error('Unknown outcome')}});
  await f.register();await f.cell(observation);
  await assert.rejects(f.cell(delivery.replace('VERIFIED_EVENT_KEY','event-1')),/Unknown outcome/);
  f.items.push(native('cancel-unknown'));
  await f.cell("const s=(0,eval)(load('nd.open'));await s.inbox()");
  const cancel="const s=(0,eval)(load('nd.open'));s.cancel('cancel-unknown','sender',{hostId:'local',threadId:'source',turnId:'anchor'})";
  await assert.rejects(f.cell(cancel),/keep UNWATCH pending/);
  let state=f.cache.get('nd.state');assert.equal(state.rows[0].reason,'delivery-unknown');
  assert.ok(state.inbox.pending.some(item=>item.id==='cancel-unknown'));
  await f.cell("const s=(0,eval)(load('nd.open'));s.settle({kind:'event',key:'event-1'},'not-sent')");
  await f.cell(delivery.replace('VERIFIED_EVENT_KEY','event-1'));assert.equal(f.output.at(-1).reason,'inbox');
  await f.cell(cancel);assert.equal(f.cache.get('nd.state').rows.length,0);assert.equal(sends,1);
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
