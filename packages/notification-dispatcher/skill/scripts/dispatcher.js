// Read-only factory for functions.exec. The caller owns consent and delivery.
((read, sleep = ms => new Promise(resolve => setTimeout(resolve, ms)), now = () => Date.now()) => {
  const title = 'Notification Dispatcher'
  const check = (ok, message) => { if (!ok) throw Error(message) }
  const id = s => typeof s === 'string' && /^[a-zA-Z0-9_:.-]{1,256}$/.test(s)
  const target = w => ({hostId:w.hostId, threadId:w.threadId})
  const same = (a,b) => a.hostId === b.hostId && a.threadId === b.threadId
  const cursorKey = w => JSON.stringify([w.hostId,w.threadId])
  const waitCursors = new Map()
  const waitRecovery = {failures:0,retryAt:0}
  const observation = {inactiveDelayMs:5000}
  function transientWait(error) {
    // Retry observation only. Unknown/denied requests and malformed evidence keep
    // their existing reconciliation path, even inside a generic MCP envelope.
    if (['SyntaxError','AbortError'].includes(error?.name)) return false
    let detail
    try { detail=JSON.stringify(error, (key,value)=>value && typeof value==='object'
      && typeof value.name==='string' && typeof value.message==='string'
      ? {...value,name:value.name,code:value.code,message:value.message,cause:value.cause,data:value.data} : value) ?? String(error) }
    catch { return false }
    if (/AbortError|SyntaxError|-3260[012]|-32800|denied|forbidden|unauthori[sz]ed|permission|invalid|cancel(?:led|ed|lation)|unavailable|not found|unsupported|malformed|parse error/i.test(detail)) return false
    return /\b(?:ECONNRESET|ECONNABORTED|ETIMEDOUT|EPIPE|EAI_AGAIN|UND_ERR_CONNECT_TIMEOUT|UND_ERR_SOCKET)\b/.test(detail)
      || /\b(?:timed out|connection (?:reset|closed)|socket hang up)\b/i.test(detail)
      || /-32000/.test(detail) && /Codex app tool request failed/i.test(detail)
  }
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
  // Constrained operations, not a wire parser. The Skill/model interprets native
  // input and permission; every operation is tied to that pending native item.
  function handling(inbox,itemId,sender,operation,apply) {
    check(id(sender) && sender!==inbox.threadId, 'Require verified native sender; no self-loop')
    inbox.handled??=[]
    const old=inbox.handled.find(x=>x.id===itemId)
    if (old) {
      check(old.sender===sender && old.operation===operation, 'Conflicting handled item')
      return old
    }
    const item=inbox.pending?.find(x=>x.id===itemId)
    check(item, 'Handle only a pending native item')
    const parts=/^<codex_delegation>\s*<source_thread_id>([a-zA-Z0-9_:.-]{1,256})<\/source_thread_id>\s*<input>([\s\S]*)<\/input>\s*<\/codex_delegation>$/.exec(item.output.text)
    check(parts && parts[1]===sender, 'Verified sender differs from native wrapper')
    check(!inbox.pending.slice(0,inbox.pending.indexOf(item)).some(x=>!inbox.handled.some(h=>h.id===x.id)), 'Handle native items in arrival order')
    const record={id:itemId,sender,operation,nativeText:item.output.text,status:'handled'}
    apply(record)
    inbox.handled.push(record)
    return record
  }
  function source(spec,fields) {
    check(spec && typeof spec==='object' && !Array.isArray(spec)
      && Object.keys(spec).every(k=>fields.includes(k)), 'Unsupported operation fields')
    check(id(spec.hostId) && id(spec.threadId) && id(spec.turnId), 'Missing source or initial turn')
  }
  function subscribe(rows,inbox,itemId,sender,spec) {
    return handling(inbox,itemId,sender,'subscribe',()=>{
      source(spec,['hostId','threadId','turnId','mode','markers'])
      check(!same(spec,inbox), 'Do not observe the dispatcher itself')
      const {mode,markers}=spec
      if (mode==='marker') check(Array.isArray(markers) && markers.length && markers.every(s=>
        typeof s==='string' && s.trim() && !/[\n\r]/.test(s)), 'Expected exact nonempty lines')
      else check(mode==='turn-completed' && markers===undefined, 'Unsupported mode')
      const old=rows.find(w=>w.sender===sender && same(w,spec) && w.turnId===spec.turnId)
      if (old) check(old.mode===mode && JSON.stringify(old.markers)===JSON.stringify(markers), 'Conflicting watch; unwatch first')
      else rows.push({...target(spec),sender,turnId:spec.turnId,mode,
        ...(markers ? {markers:[...markers]} : {}),state:'watching'})
    })
  }
  function cancel(rows,inbox,itemId,sender,spec) {
    return handling(inbox,itemId,sender,'cancel',()=>{
      source(spec,['hostId','threadId','turnId'])
      check(!rows.some(w=>w.sender===sender && same(w,spec) && w.turnId===spec.turnId
        && (w.state==='sending' || w.reason==='delivery-unknown')),
      'Reconcile the uncertain delivery before receipting cancellation; keep UNWATCH pending')
      for (let i=rows.length-1;i>=0;i--)
        if (rows[i].sender===sender && same(rows[i],spec) && rows[i].turnId===spec.turnId) rows.splice(i,1)
    })
  }
  function snapshot(rows,inbox,itemId,sender) {
    return handling(inbox,itemId,sender,'snapshot',record=>{
      // The session's volatile selection key is not part of a public LIST row.
      record.result=JSON.parse(JSON.stringify(rows.filter(w=>w.sender===sender).map(({_deliveryKey,...row})=>row)))
      record.replyState='ready'
    })
  }
  function reject(inbox,itemId,sender,reason) {
    return handling(inbox,itemId,sender,'reject',record=>{
      check(typeof reason==='string' && reason.length>0 && reason.length<=180, 'Require a local rejection reason')
      record.status='rejected'; record.reason=reason
    })
  }
  async function sourceAnswer(w,t,sourceRead) {
    let page=t
    const seen=new Set()
    while (true) {
      check(Array.isArray(page.items), 'Missing source items')
      const cursor=page.nextItemCursor
      check(!cursor || typeof cursor==='string' && !seen.has(cursor), 'Repeated or invalid source item cursor')
      check(!page.itemPage?.hasMore || cursor, 'Incomplete source item page')
      // Native pages are newest chunks, chronological within each chunk.
      // A final here is newer than every final behind the older-item cursor.
      const answer=page.items.filter(i=>i.type==='agentMessage' && i.phase==='final_answer').at(-1)
      if (answer) {
        check(!answer.truncated && typeof answer.text==='string' && answer.text.length<20000, 'Incomplete answer')
        return answer
      }
      if (!cursor) {
        check(page.items.length<100 || page.itemPage?.hasMore===false
          || Object.hasOwn(page,'nextItemCursor') && cursor===null, 'Check clipped turn')
        return undefined
      }
      seen.add(cursor)
      page=await sourceRead('read_thread',{...target(w),includeTurns:true,turnLimit:1,itemCursor:cursor,itemLimit:100,maxOutputCharsPerItem:20000})
      check(page.threadId===w.threadId && page.turnId===t.id, 'Wrong source item continuation')
    }
  }
  async function inspect(w,sourceRead) {
    const anchor = w.last || w.turnId
    let cursor, history = []
    const seen = new Set()
    while (true) {
      check(!seen.has(cursor), 'Repeated source cursor')
      seen.add(cursor)
      const x = await sourceRead('read_thread',{...target(w),turnLimit:10,itemLimit:100,maxOutputCharsPerItem:20000,...(cursor?{cursor}:{})})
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
        const answer = await sourceAnswer(w,t,sourceRead)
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
  async function readInbox(inbox,{stopped=false}={}) {
    check(inbox && id(inbox.hostId) && id(inbox.threadId) && id(inbox.turnId), 'Bind the current dispatcher thread and turn')
    check(Array.isArray(inbox.processedIds) && inbox.processedIds.every(s=>typeof s==='string' && s.length>0), 'Missing explicit processed item receipts')
    const args = {...target(inbox),includeTurns:true,includeOutputs:true,turnLimit:1,itemLimit:100,maxOutputCharsPerItem:20000}
    const first = await read('read_thread',args)
    check(first.thread?.id===inbox.threadId && first.thread?.hostId===inbox.hostId, 'Wrong inbox thread')
    let turn = first.turns?.[0]
    let currentTurn
    const intervening=[]
    if (stopped) {
      check(id(turn?.id) && turn.id!==inbox.turnId && turn.status==='inProgress', 'Require a different verified current dispatcher turn')
      currentTurn=turn.id
      let history=first
      const cursors=new Set(),turns=new Set()
      while (true) {
        check(Array.isArray(history.turns), 'Missing old inbox turns')
        let found=false
        for (const candidate of history.turns) {
          check(id(candidate.id) && !turns.has(candidate.id), 'Repeated or invalid old inbox turn')
          turns.add(candidate.id)
          if (candidate.id===currentTurn) continue
          check(['completed','failed','interrupted'].includes(candidate.status), 'Old dispatcher turn is not stopped')
          if (candidate.id===inbox.turnId) {turn=candidate;found=true;break}
          intervening.push(candidate)
        }
        if (found) break
        const cursor=history.page?.nextCursor
        check(typeof cursor==='string' && cursor && !cursors.has(cursor), 'Old inbox turn missing; reconcile true history loss')
        cursors.add(cursor)
        history=await read('read_thread',{...args,cursor})
        check(history.thread?.id===inbox.threadId && history.thread?.hostId===inbox.hostId, 'Wrong old inbox thread')
      }
    } else check(turn?.id===inbox.turnId && turn.status==='inProgress', 'Dispatcher current turn changed; reconcile binding')
    const identity = item => JSON.stringify([item.type,item.namespace,item.name,item.tool,
      item.type==='functionCallOutput' && item.namespace==='codex_app' && item.name==='send_message_to_thread'
        && item.output?.text?.trimStart().startsWith('<codex_delegation') ? item.output.text : null])
    const stable = item => typeof item.id==='string' && item.id.length>0 &&
      (item.type==='functionCallOutput' || item.type==='dynamicToolCall' && item.status==='completed')
    const turnItems=async (sourceTurn,frontier) => {
      const seen = new Set(), chunks = []
      let page = sourceTurn, found = !frontier
      while (true) {
        check(Array.isArray(page.items), 'Missing inbox items')
        const at = frontier ? page.items.findIndex(item=>item.id===frontier.id) : -1
        if (at>=0) {
          check(identity(page.items[at])===frontier.identity, 'Conflicting inbox history frontier')
          chunks.unshift(page.items.slice(at+1))
          found=true
          break
        }
        // Native pages are newest chunks; each chunk is chronological.
        chunks.unshift(page.items)
        const cursor = page.nextItemCursor
        check(!page.itemPage?.hasMore || cursor, 'Incomplete inbox item page without supported cursor')
        if (!cursor) break
        check(typeof cursor==='string' && !seen.has(cursor), 'Repeated or invalid inbox item cursor')
        seen.add(cursor)
        page = await read('read_thread',{...args,itemCursor:cursor})
        check(page.threadId===inbox.threadId && page.turnId===sourceTurn.id, 'Wrong inbox continuation')
      }
      check(found, 'Inbox history frontier missing; reconcile true history loss')
      return chunks.flat()
    }
    const originalItems=await turnItems(turn,inbox.frontier),items=[...originalItems],incoming=new Map()
    // Drain every terminal turn since the original binding, oldest first. The
    // current in-progress inbox is read after bind, including its cancellations.
    for (const newer of intervening.reverse()) items.push(...await turnItems(newer))
    for (const item of items) {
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
        const prior = (inbox.pending??[]).find(x=>x.id===item.id)
        const handled = (inbox.handled??[]).find(x=>x.id===item.id)
        check((!prior || prior.output.text===output.text) && (!handled || handled.nativeText===output.text), 'Conflicting retained native item identity')
        incoming.set(item.id,{type:item.type,id:item.id,name:item.name,namespace:item.namespace,output:{text:output.text,truncated:false}})
    }
    // Reading is not acknowledgement. Only the model can receipt a processed command.
    const pending = [...(inbox.pending??[])]
    for (const item of incoming.values())
      if (!inbox.processedIds.includes(item.id) && !pending.some(x=>x.id===item.id)) pending.push(item)
    inbox.pending=pending
    // Retain the original turn's frontier so repeated reconciliation can safely
    // re-read intervening turns with the existing handled/processed-ID receipts.
    const newest=originalItems.filter(stable).at(-1)
    if (newest) inbox.frontier={id:newest.id,identity:identity(newest)}
    inbox.lastReadAt=now()
    if (stopped) inbox.reconciledTo=currentTurn
    return inbox.pending
  }
  function beginReply(inbox,itemId) {
    const record=inbox.handled?.find(x=>x.id===itemId)
    check(record?.status==='handled' && record.operation==='snapshot' && record.replyState==='ready', 'LIST reply is not ready')
    record.replyState='sending'
    return record.result
  }
  function settleReply(inbox,itemId,outcome) {
    const record=inbox.handled?.find(x=>x.id===itemId)
    check(record?.operation==='snapshot' && ['sending','unknown'].includes(record.replyState), 'No LIST reply to reconcile')
    check(['sent','unknown','not-sent'].includes(outcome), 'Unknown LIST delivery outcome')
    record.replyState=outcome==='not-sent' ? 'ready' : outcome
  }
  function ackInbox(inbox, ids) {
    check(Array.isArray(ids) && ids.length>0 && new Set(ids).size===ids.length, 'Expected processed native item IDs')
    check(Array.isArray(inbox?.processedIds) && Array.isArray(inbox.pending)
      && ids.every(id=>inbox.pending.some(item=>item.id===id)), 'Receipt requires a pending native item')
    check(ids.every(id=>inbox.handled?.some(x=>x.id===id && ['handled','rejected'].includes(x.status)
      && (x.operation!=='snapshot' || ['sent','unknown','paused'].includes(x.replyState)))), 'Handle/reconcile each item before receipt')
    for (const id of ids) if (!inbox.processedIds.includes(id)) inbox.processedIds.push(id)
    inbox.pending=inbox.pending.filter(item=>!ids.includes(item.id))
  }
  async function run(rows, budgetMs=300000, stopOnError=false, interrupt, recovery=waitRecovery, timing=observation) {
    check(Number.isFinite(budgetMs) && budgetMs >= 0, 'Invalid observation budget')
    const end = now()+budgetMs
    const inactiveExpired=()=>timing.inactiveSince!==undefined && timing.inactiveReturnMs!==undefined
      && (now()<timing.inactiveSince || now()-timing.inactiveSince>=timing.inactiveReturnMs)
    const remaining=()=>timing.inactiveSince===undefined || timing.inactiveReturnMs===undefined ? Infinity
      : Math.max(0,timing.inactiveSince+timing.inactiveReturnMs-now())
    const pause = async duration => {
      const until=Math.min(end,now()+Math.min(duration,remaining()))
      while (now()<until) {
        if (inactiveExpired()) return false
        if (interrupt && await interrupt()) return true
        await sleep(Math.min(interrupt?.sleepMs?.()??5000,Math.max(0,until-now())))
      }
      return !inactiveExpired() && interrupt ? await interrupt() : false
    }
    let quickWake = false
    while (true) {
      if (inactiveExpired()) return 'inactive'
      if (interrupt && await interrupt(now()<recovery.retryAt)) return 'inbox'
      const active = []
      // Share identical source pages only within this pass. Inbox and delivery
      // checkpoints never use this cache, and no history survives here by ref.
      const pages=new Map()
      const sourceRead=(name,args)=>{
        const key=JSON.stringify([name,args])
        if (!pages.has(key)) pages.set(key,read(name,args))
        return pages.get(key)
      }
      let pending = false
      let failed = false
      for (const w of rows.filter(w=>w.state==='watching')) {
        try {
          if (await inspect(w,sourceRead)) {
            if (!active.some(a=>same(a,w))) active.push(target(w))
          } else if (w.state==='watching') pending=true
        } catch(e) { w.state='paused'; w.reason=String(e).slice(0,180); failed=true }
      }
      if (failed && stopOnError) return 'error'
      if (active.length) delete timing.inactiveSince
      else if (timing.inactiveSince===undefined) timing.inactiveSince=now()
      if (interrupt && await interrupt()) return 'inbox'
      if (next(rows)==='deliver') return 'deliver'
      if (next(rows)==='idle') return 'idle'
      if (inactiveExpired()) return 'inactive'
      if (now()>=end) return 'resume'
      if (now()<recovery.retryAt) {
        // Keep verified source positions and inspect history/inbox every five
        // seconds during recovery, including events that never produce a wake.
        await sleep(Math.min(5000,recovery.retryAt-now(),end-now(),remaining()))
        continue
      }
      if (!active.length) {
        // An inactive source has no useful native wait to interrupt. Recheck
        // history adaptively. A separate bounded return lets the provider expose
        // queued commands even when no self-read can see them inside this cell.
        const delay=timing.inactiveDelayMs
        check([5000,10000,15000].includes(delay), 'Invalid inactive recheck state')
        if (await pause(delay)) return 'inbox'
        timing.inactiveDelayMs=delay===5000 ? 10000 : 15000
        continue
      }
      timing.inactiveDelayMs=5000
      if (quickWake) {
        if (await pause(5000)) return 'inbox'
        return 'resume'
      }
      const started = now()
      const targets = active.map(t=>({...t,
        ...(waitCursors.has(cursorKey(t)) ? {afterCursor:waitCursors.get(cursorKey(t))} : {})}))
      let result
      try { result=await read('wait_threads',{targets,timeoutMs:Math.min(pending?10000:120000,Math.max(1,end-now()))}) }
      catch(e) {
        if (!transientWait(e)) throw e
        for (const t of targets) waitCursors.delete(cursorKey(t))
        recovery.failures=Math.min(5,recovery.failures+1)
        recovery.retryAt=now()+Math.min(60000,5000*2**(recovery.failures-1))
        quickWake=false
        continue
      }
      // Confirmed native control result, not a marker or text from a source item.
      if (result?.timedOut===false && result.message==='Wait interrupted by new input.'
        && !Object.hasOwn(result,'wake') && !Object.hasOwn(result,'polls')) {
        recovery.failures=0; recovery.retryAt=0
        return 'inbox'
      }
      check(typeof result?.timedOut==='boolean' && !Object.hasOwn(result,'message'), 'Unsupported native wait result')
      for (const poll of result.polls ?? []) {
        const address = {hostId:poll.thread?.hostId,threadId:poll.thread?.id}
        if (typeof poll.cursor==='string' && targets.some(t=>same(t,address)))
          waitCursors.set(cursorKey(address),poll.cursor)
      }
      recovery.failures=0; recovery.retryAt=0
      quickWake = now()-started < 1000
      if (!result.timedOut && result.wake?.reason !== 'turnCompleted') {
        if (quickWake && await pause(5000)) return 'inbox'
        return 'resume'
      }
    }
  }
  async function pump(rows, {inbox,checkpoint=()=>{},sliceMs=300000,inactiveReturnMs=45000}={}) {
    check(Number.isFinite(sliceMs) && sliceMs>0, 'Invalid pump slice')
    check(Number.isFinite(inactiveReturnMs) && inactiveReturnMs>=30000 && inactiveReturnMs<=60000, 'Inactive return must be 30–60 seconds')
    const timing=inbox?.observation??{inactiveDelayMs:5000}
    // Exactly one pump per exec cell. Only a new invocation after model return
    // starts a fresh budget; internal run slices/recovery never reset it.
    delete timing.inactiveSince
    timing.inactiveReturnMs=inactiveReturnMs
    if (inbox) inbox.observation=timing
    const save=()=>{ check(!checkpoint(rows)?.then, 'Use a synchronous volatile checkpoint') }
    const interval=()=>now()<(inbox?.waitRecovery?.retryAt??0) ? 5000 : 15000
    const interrupt = async (force=false) => {
      if (force || typeof inbox?.lastReadAt!=='number' || now()<inbox.lastReadAt || now()-inbox.lastReadAt>=interval()) await readInbox(inbox)
      return (inbox.pending??[]).length>0
    }
    interrupt.sleepMs=()=>Math.max(1,Math.min(interval(),interval()-(now()-inbox.lastReadAt)))
    save()
    if (await interrupt(true)) { save(); return 'inbox' }
    while (true) {
      if (await interrupt()) { save(); return 'inbox' }
      if (next(rows)!=='observe') return next(rows)
      const started = now()
      let reason
      try { reason=await run(rows,sliceMs,true,interrupt,inbox.waitRecovery??={failures:0,retryAt:0},timing) }
      finally { save() }
      // In particular, do not read again after native interruption: that can
      // keep the current exec cell alive while the provider queues its input.
      if (reason==='inbox' || reason==='inactive') return reason
      if (reason==='error') return reason
      // Ordinary slice completion stays inside this awaited cell, never a model handoff.
      if (next(rows)==='observe' && now()-started<1000) {
        const until=Math.min(started+5000,timing.inactiveSince===undefined ? Infinity : timing.inactiveSince+inactiveReturnMs)
        while (now()<until) {
          if (await interrupt()) { save(); return 'inbox' }
          await sleep(Math.min(interrupt.sleepMs(),Math.max(0,until-now())))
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
  return {discover,readInbox,subscribe,cancel,snapshot,reject,beginReply,settleReply,ackInbox,run,pump,next,beginSend,settleSend}
})
