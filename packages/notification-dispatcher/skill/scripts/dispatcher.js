// Read-only factory for functions.exec. The caller owns consent and delivery.
((read, sleep = ms => new Promise(resolve => setTimeout(resolve, ms)), now = () => Date.now()) => {
  const title = 'Notification Dispatcher'
  const check = (ok, message) => { if (!ok) throw Error(message) }
  const id = s => typeof s === 'string' && /^[a-zA-Z0-9_:.-]{1,256}$/.test(s)
  const target = w => ({hostId:w.hostId, threadId:w.threadId})
  const same = (a,b) => a.hostId === b.hostId && a.threadId === b.threadId
  const cursorKey = w => JSON.stringify([w.hostId,w.threadId])
  const waitCursors = new Map()
  async function discover() {
    const found = new Set(), seen = new Set()
    let cursor
    do {
      check(!seen.has(cursor), 'Repeated history cursor')
      seen.add(cursor)
      const page = await read('list_threads', {mode:'history',source:'codex',hostId:'local',limit:50,...(cursor ? {cursor} : {})})
      for (const t of page.threads)
        if (t.title === title && t.hostId === 'local' && id(t.id)) found.add(t.id)
      cursor = page.nextCursor
    } while (cursor)
    check(found.size === 1, 'Expected one dispatcher, found '+found.size)
    return [...found][0]
  }
  function command(rows, sender, cmd) {
    check(id(sender), 'Missing local sender')
    check(cmd && typeof cmd === 'object' && !Array.isArray(cmd), 'Expected JSON command')
    const fields = {LIST:['action'],UNWATCH:['action','hostId','threadId','turnId'],
      WATCH:['action','hostId','threadId','turnId','mode','markers']}
    check(Object.hasOwn(fields,cmd.action) && Object.keys(cmd).every(k=>fields[cmd.action].includes(k)), 'Unsupported command fields')
    const own = w => w.sender === sender
    if (cmd.action === 'LIST') return rows.filter(own)
    check(id(cmd.hostId) && id(cmd.threadId) && id(cmd.turnId), 'Missing source or initial turn')
    const match = w => own(w) && same(w,cmd) && w.turnId === cmd.turnId
    if (cmd.action === 'UNWATCH') {
      for (let i=rows.length-1;i>=0;i--) if (match(rows[i])) rows.splice(i,1)
      return rows.filter(own)
    }
    check(cmd.action === 'WATCH', 'Invalid registration')
    const markers = cmd.markers
    if (cmd.mode === 'marker') {
      check(Array.isArray(markers) && markers.length && markers.every(s =>
        typeof s === 'string' && s.trim() && !/[\n\r]/.test(s)), 'Expected exact nonempty lines')
    } else check(cmd.mode === 'turn-completed' && markers === undefined, 'Unsupported mode')
    const old = rows.find(match)
    if (old) {
      check(old.mode === cmd.mode && JSON.stringify(old.markers) === JSON.stringify(markers), 'Conflicting watch; unwatch first')
      return old
    }
    const w = {...target(cmd),sender,turnId:cmd.turnId,mode:cmd.mode,markers,state:'watching'}
    rows.push(w)
    return w
  }
  async function inspect(w) {
    const anchor = w.last || w.turnId
    let cursor, history = []
    const seen = new Set()
    while (true) {
      check(!seen.has(cursor), 'Repeated source cursor')
      seen.add(cursor)
      const x = await read('read_thread',{...target(w),turnLimit:10,itemLimit:100,maxOutputCharsPerItem:20000,...(cursor?{cursor}:{})})
      check(x.thread.id === w.threadId && x.thread.hostId === w.hostId, 'Wrong source')
      const at = x.turns.findIndex(t => t.id === anchor)
      if (at >= 0) {
        history.push(...x.turns.slice(0,at+(w.last?0:1)))
        break
      }
      history.push(...x.turns)
      cursor = x.page?.nextCursor
      check(cursor, 'Anchor missing; reconcile manually')
    }
    for (const t of history.reverse()) {
      if (t.status === 'inProgress') return true
      check(['completed','failed','interrupted'].includes(t.status), 'Unknown turn status')
      let marker
      if (w.mode === 'marker') {
        check(t.status === 'completed', 'Source stopped: '+t.status)
        const answer = t.items.filter(i=>i.type==='agentMessage' && i.phase==='final_answer').at(-1)
        check(!t.nextItemCursor && !t.itemPage?.hasMore && !answer?.truncated && (!answer || typeof answer.text === 'string' && answer.text.length < 20000), 'Incomplete answer')
        if (!answer && (t.items.length >= 100 || t.itemPage?.hasMore)) throw Error('Check clipped turn')
        marker = answer?.text.split(/\r?\n/).find(line=>w.markers.includes(line))
        if (marker === undefined) { w.last = t.id; continue }
      }
      w.event = {event:w.mode,...target(w),turnId:t.id,registrationTurn:w.turnId,status:t.status,...(marker===undefined?{}:{marker})}
      w.state = 'ready'
      return false
    }
    return false
  }
  function next(rows) {
    if (rows.some(w=>w.state==='ready')) return 'deliver'
    return rows.some(w=>w.state==='watching') ? 'observe' : 'idle'
  }
  async function readInbox(inbox) {
    check(inbox && id(inbox.hostId) && id(inbox.threadId) && id(inbox.turnId), 'Bind the current dispatcher thread and turn')
    check(Array.isArray(inbox.processedIds) && inbox.processedIds.every(s=>typeof s==='string' && s.length>0), 'Missing explicit processed item receipts')
    const args = {...target(inbox),includeTurns:true,includeOutputs:true,turnLimit:1,itemLimit:100,maxOutputCharsPerItem:20000}
    const first = await read('read_thread',args)
    check(first.thread?.id===inbox.threadId && first.thread?.hostId===inbox.hostId, 'Wrong inbox thread')
    const turn = first.turns?.[0]
    check(turn?.id===inbox.turnId && turn.status==='inProgress', 'Dispatcher current turn changed; reconcile binding')
    const seen = new Set(), incoming = new Map()
    let page = turn
    while (true) {
      check(Array.isArray(page.items), 'Missing inbox items')
      for (const item of page.items) {
        if (item.type!=='functionCallOutput' || item.namespace!=='codex_app' || item.name!=='send_message_to_thread') continue
        check(typeof item.id==='string' && item.id.length>0 && item.id.length<=1024, 'Missing native item identity')
        const output = item.output
        check(typeof output?.text==='string', 'Missing native tool output')
        // The dispatcher's own outbound tool result is not an incoming delegation.
        if (!output.text.trimStart().startsWith('<codex_delegation')) continue
        check(output?.truncated===false && typeof output.text==='string' && output.text.length<20000, 'Incomplete native delegation')
        check(/^<codex_delegation>\s*<source_thread_id>[a-zA-Z0-9_:.-]{1,256}<\/source_thread_id>\s*<input>[\s\S]*<\/input>\s*<\/codex_delegation>$/.test(output.text), 'Unrecognized native delegation wrapper')
        const old = incoming.get(item.id)
        check(!old || old.output.text===output.text, 'Conflicting duplicate native item identity')
        incoming.set(item.id,{type:item.type,id:item.id,name:item.name,namespace:item.namespace,output:{text:output.text,truncated:false}})
      }
      const cursor = page.nextItemCursor
      check(!page.itemPage?.hasMore || cursor, 'Incomplete inbox item page without supported cursor')
      if (!cursor) break
      check(typeof cursor==='string' && !seen.has(cursor), 'Repeated or invalid inbox item cursor')
      seen.add(cursor)
      page = await read('read_thread',{...args,itemCursor:cursor})
      check(page.threadId===inbox.threadId && page.turnId===inbox.turnId, 'Wrong inbox continuation')
    }
    // Reading is not acknowledgement. Only the model can receipt a processed command.
    inbox.pending = [...incoming.values()].filter(item=>!inbox.processedIds.includes(item.id))
    return inbox.pending
  }
  function ackInbox(inbox, ids) {
    check(Array.isArray(ids) && ids.length>0 && new Set(ids).size===ids.length, 'Expected processed native item IDs')
    check(Array.isArray(inbox?.processedIds) && Array.isArray(inbox.pending)
      && ids.every(id=>inbox.pending.some(item=>item.id===id)), 'Receipt requires a pending native item')
    for (const id of ids) if (!inbox.processedIds.includes(id)) inbox.processedIds.push(id)
    inbox.pending=inbox.pending.filter(item=>!ids.includes(item.id))
  }
  async function run(rows, budgetMs=300000, stopOnError=false, interrupt) {
    check(Number.isFinite(budgetMs) && budgetMs >= 0, 'Invalid observation budget')
    const end = now()+budgetMs
    const backoff = async () => {
      const until=Math.min(end,now()+5000)
      if (!interrupt) { await sleep(Math.max(0,until-now())); return false }
      while (now()<until) {
        if (await interrupt()) return true
        await sleep(Math.min(1000,Math.max(0,until-now())))
      }
      return await interrupt()
    }
    let quickWake = false
    while (true) {
      if (interrupt && await interrupt()) return 'inbox'
      const active = []
      const observed = []
      let pending = false
      let failed = false
      for (const w of rows.filter(w=>w.state==='watching')) {
        try {
          if (await inspect(w)) {
            if (!active.some(a=>same(a,w))) active.push(target(w))
          } else if (w.state==='watching') pending=true
          if (w.state==='watching' && !observed.some(a=>same(a,w))) observed.push(target(w))
        } catch(e) { w.state='paused'; w.reason=String(e).slice(0,180); failed=true }
      }
      if (failed && stopOnError) return 'error'
      if (interrupt && await interrupt()) return 'inbox'
      if (next(rows)==='deliver') return 'deliver'
      if (next(rows)==='idle') return 'idle'
      if (now()>=end) return 'resume'
      if (quickWake) {
        if (await backoff()) return 'inbox'
        return 'resume'
      }
      const started = now()
      const targets = (active.length ? active : observed).map(t=>({...t,
        ...(waitCursors.has(cursorKey(t)) ? {afterCursor:waitCursors.get(cursorKey(t))} : {})}))
      const result = await read('wait_threads',{targets,timeoutMs:Math.min(pending?10000:120000,Math.max(1,end-now()))})
      // Confirmed native control result, not a marker or text from a source item.
      if (result?.timedOut===false && result.message==='Wait interrupted by new input.'
        && !Object.hasOwn(result,'wake') && !Object.hasOwn(result,'polls')) return 'inbox'
      check(typeof result?.timedOut==='boolean' && !Object.hasOwn(result,'message'), 'Unsupported native wait result')
      for (const poll of result.polls ?? []) {
        const address = {hostId:poll.thread?.hostId,threadId:poll.thread?.id}
        if (typeof poll.cursor==='string' && targets.some(t=>same(t,address)))
          waitCursors.set(cursorKey(address),poll.cursor)
      }
      quickWake = now()-started < 1000
      if (!result.timedOut && result.wake?.reason !== 'turnCompleted') {
        if (quickWake && await backoff()) return 'inbox'
        return 'resume'
      }
    }
  }
  async function pump(rows, {inbox,checkpoint=()=>{},sliceMs=300000}={}) {
    check(Number.isFinite(sliceMs) && sliceMs>0, 'Invalid pump slice')
    const interrupt = async () => (await readInbox(inbox)).length>0
    await checkpoint(rows)
    while (true) {
      if (await interrupt()) { await checkpoint(rows); return 'inbox' }
      if (next(rows)!=='observe') return next(rows)
      const started = now()
      let reason
      try { reason=await run(rows,sliceMs,true,interrupt) }
      finally { await checkpoint(rows) }
      if (reason==='inbox') { await readInbox(inbox); await checkpoint(rows); return reason }
      if (reason==='error') return reason
      // Ordinary slice completion stays inside this awaited cell, never a model handoff.
      if (next(rows)==='observe' && now()-started<1000) {
        const until=started+5000
        while (now()<until) {
          if (await interrupt()) { await checkpoint(rows); return 'inbox' }
          await sleep(Math.min(1000,Math.max(0,until-now())))
        }
      }
    }
  }
  function beginSend(rows,w) {
    check(rows.includes(w) && w.state === 'ready' && w.event, 'Event is not ready')
    w.state = 'sending'
    return w.event
  }
  function settleSend(rows,w,outcome) {
    check(rows.includes(w) && (w.state === 'sending' || w.state === 'paused' && w.reason === 'delivery-unknown'), 'No send to reconcile')
    check(['sent','unknown','not-sent'].includes(outcome), 'Unknown delivery outcome')
    if (outcome === 'sent') rows.splice(rows.indexOf(w),1)
    else if (outcome === 'unknown') { w.state='paused'; w.reason='delivery-unknown' }
    else { w.state='ready'; delete w.reason }
  }
  return {discover,command,readInbox,ackInbox,run,pump,next,beginSend,settleSend}
})
