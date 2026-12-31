// Volatile session facade. No wire parser. Only deliver receives a send callback.
((factory,read,load,store) => {
  const nd=factory(read)
  let state=load('nd.state') // One load per cell, including event selection/settlement.
  const check=(ok,message)=>{if(!ok) throw Error(message)}
  const current=()=>{
    check(state?.schema===1 && Array.isArray(state.rows) && state.inbox
      && Number.isSafeInteger(state.nextKey) && state.nextKey>0, 'Bind verified state; reconcile actual loss manually')
    return state
  }
  const save=()=>store('nd.state',current())
  const receipt=id=>{
    if (state.inbox.pending?.some(item=>item.id===id)) nd.ackInbox(state.inbox,[id])
  }
  function bind(inbox) {
    check(inbox?.hostId==='local' && inbox.threadId && inbox.turnId && Array.isArray(inbox.processedIds), 'Require verified current local inbox')
    if (state) {
      current()
      if (state.inbox.hostId===inbox.hostId && state.inbox.threadId===inbox.threadId && state.inbox.turnId===inbox.turnId) return
      check(state.inbox.hostId===inbox.hostId && state.inbox.threadId===inbox.threadId, 'Keep the owner-designated dispatcher thread')
      check(state.inbox.reconciledTo===inbox.turnId && load('nd.pumpRunning')!==true
        && !(state.inbox.pending??[]).some(item=>!state.inbox.handled?.some(record=>record.id===item.id))
        && !(state.inbox.handled??[]).some(record=>['sending','unknown'].includes(record.replyState))
        && !state.rows.some(row=>row.state==='sending' || row.reason==='delivery-unknown'),
      'Reconcile the old native cell, pending input and uncertain deliveries before changing the inbox turn')
      const old=state.inbox
      state.inbox={...inbox,processedIds:[...new Set([...old.processedIds,...inbox.processedIds])],
        pending:old.pending??[],handled:old.handled??[],
        ...(old.waitRecovery ? {waitRecovery:old.waitRecovery} : {})}
    } else state={schema:1,rows:[],inbox,nextKey:1}
    save()
  }
  function subscribe(id,sender,spec) {
    current()
    const record=nd.subscribe(state.rows,state.inbox,id,sender,spec)
    const row=state.rows.find(row=>row.sender===sender && row.hostId===spec.hostId
      && row.threadId===spec.threadId && row.turnId===spec.turnId)
    if (row && !row._deliveryKey) row._deliveryKey='event-'+state.nextKey++
    receipt(id); save(); return record
  }
  function cancel(id,sender,spec) {
    current();const record=nd.cancel(state.rows,state.inbox,id,sender,spec)
    receipt(id);save();return record
  }
  function snapshot(id,sender) {
    current();const record=nd.snapshot(state.rows,state.inbox,id,sender)
    save();return record
  }
  function reject(id,sender,reason) {
    current();const record=nd.reject(state.inbox,id,sender,reason)
    receipt(id);save();return record
  }
  async function inbox() {
    current();const pending=await nd.readInbox(state.inbox)
    save();return pending
  }
  async function reconcile() {
    current()
    check(load('nd.pumpRunning')!==true,'Reconcile the actual old cell before reading its stopped inbox')
    const pending=await nd.readInbox(state.inbox,{stopped:true})
    save();return pending
  }
  function selected(selection) {
    current()
    check(selection && typeof selection==='object' && !Array.isArray(selection), 'Choose one verified delivery')
    if (selection.kind==='event') {
      check(Object.keys(selection).every(key=>['kind','key'].includes(key)), 'Unsupported event selection')
      const matches=state.rows.filter(row=>row._deliveryKey===selection.key)
      check(typeof selection.key==='string' && matches.length===1, 'Selected event no longer exists; never substitute another')
      const row=matches[0]
      return {sender:row.sender,begin:()=>nd.beginSend(state.rows,row),settle:outcome=>nd.settleSend(state.rows,row,outcome),row}
    }
    check(selection.kind==='reply' && Object.keys(selection).every(key=>['kind','id'].includes(key)), 'Unsupported reply selection')
    const record=state.inbox.handled?.find(record=>record.id===selection.id && record.operation==='snapshot')
    check(record,'Choose a handled sender-bound LIST')
    return {sender:record.sender,begin:()=>nd.beginReply(state.inbox,selection.id),
      settle:outcome=>nd.settleReply(state.inbox,selection.id,outcome),record}
  }
  function deliveries() {
    current()
    return [...(state.inbox.handled??[]).filter(record=>record.replyState==='ready').map(record=>({kind:'reply',id:record.id,recipient:record.sender})),
      ...state.rows.filter(row=>row.state==='ready').map(row=>({kind:'event',key:row._deliveryKey,recipient:row.sender,event:row.event}))]
  }
  async function deliver(selection,send) {
    check(typeof send==='function','Native send unavailable; no attempt made')
    await inbox() // Sole forced pre-send checkpoint, never cached source history.
    if (state.inbox.pending.some(item=>!state.inbox.handled?.some(record=>record.id===item.id))) return {reason:'inbox',pending:state.inbox.pending}
    const chosen=selected(selection),payload=chosen.begin()
    save() // Attempt recorded before crossing the send boundary.
    try {return {reason:'attempt',selection,response:await send({hostId:'local',threadId:chosen.sender,prompt:JSON.stringify(payload)})}}
    catch(error) {chosen.settle('unknown');if(chosen.record) receipt(selection.id);save();throw error}
  }
  function settle(selection,outcome) {
    const chosen=selected(selection);chosen.settle(outcome)
    if(chosen.record && outcome!=='not-sent') receipt(selection.id)
    save()
  }
  function pause(selection) {
    const chosen=selected(selection)
    if(chosen.record) {check(chosen.record.replyState==='ready','Only an unattempted reply may pause');chosen.record.replyState='paused';receipt(selection.id)}
    else {check(chosen.row.state==='ready','Only an unattempted event may pause');chosen.row.state='paused';chosen.row.reason='permission'}
    save()
  }
  async function observe() {
    current()
    check(load('nd.pumpRunning')!==true,'Wait for the existing cell; never start another pump')
    store('nd.pumpRunning',true)
    try {
      const reason=await nd.pump(state.rows,{inbox:state.inbox,checkpoint:save})
      return {reason,pending:state.inbox.pending,deliveries:deliveries(),next:nd.next(state.rows)}
    } finally {save();store('nd.pumpRunning',false)}
  }
  return {bind,subscribe,cancel,snapshot,reject,inbox,reconcile,deliveries,deliver,settle,pause,observe,discover:nd.discover}
})
