// Bounded deterministic comparisons, never model-token or live Windows claims.
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const root=resolve(import.meta.dirname,'../packages/notification-dispatcher');
const hash=value=>createHash('sha256').update(value).digest('hex');
const beforeRoot=resolve(root,'test/fixtures/613939aa');
const provenance=JSON.parse(readFileSync(resolve(beforeRoot,'PROVENANCE.json')));
const before=readFileSync(resolve(beforeRoot,'dispatcher.js'),'utf8');
const oldSkill=readFileSync(resolve(beforeRoot,'SKILL.txt'),'utf8');
for(const [name,value] of [['dispatcher.js',before],['SKILL.txt',oldSkill]]) assert.equal(hash(value),provenance.files[name].sha256);
assert.equal(provenance.source_revision,'613939aa39110f00de9d109375c5b946fdb62aff');
const after=readFileSync(resolve(root,'skill/scripts/dispatcher.js'),'utf8');
const newSkill=readFileSync(resolve(root,'skill/SKILL.md'),'utf8');
const factory=code=>(0,eval)(code);
const item=(id,sender,input='{"action":"WATCH"}')=>({type:'functionCallOutput',id,namespace:'codex_app',name:'send_message_to_thread',
  output:{truncated:false,text:`<codex_delegation><source_thread_id>${sender}</source_thread_id><input>${input}</input></codex_delegation>`}});

async function trace(code,mode,{horizon=315000,hiddenInput=false}={}) {
  let time=0,providerBoundary=false,pumps=0;
  const calls=[],returns=[],cutoff={measurement:'end of identical observation window'};
  const items=[item('watch-a','sender-a'),item('watch-b','sender-b')];
  const inbox={hostId:'local',threadId:'dispatcher',turnId:'current',processedIds:[]},rows=[];
  const nd=factory(code)(async(name,args)=>{
    calls.push({name,args,time});
    if(name==='wait_threads') {time+=args.timeoutMs;return {timedOut:true}}
    assert.equal(name,'read_thread');
    if(args.threadId==='dispatcher') return {thread:{id:'dispatcher',hostId:'local'},turns:[{id:'current',status:'inProgress',
      items:[...items,...(hiddenInput && time>=33000 && (providerBoundary || time>=600000) ? [item('queued-list','sender-a','{"action":"LIST"}')] : [])],nextItemCursor:null}]};
    return {thread:{id:'source',hostId:'local'},turns:[{id:'anchor',status:mode==='active'?'inProgress':'completed',
      items:[{type:'agentMessage',phase:'final_answer',text:'Intermediate'}]}]};
  },async ms=>{time+=ms},()=>time);
  inbox.pending=items;
  for(const [index,sender] of ['sender-a','sender-b'].entries()) {
    const id=items[index].id;
    nd.subscribe(rows,inbox,id,sender,{hostId:'local',threadId:'source',turnId:'anchor',mode:'marker',markers:['READY']});
    nd.ackInbox(inbox,[id]);
  }
  while(time<horizon) {
    pumps++;
    let reason;
    try {reason=await nd.pump(rows,{inbox,sliceMs:horizon,checkpoint:()=>{if(time>=horizon)throw cutoff}})}
    catch(error) {if(error!==cutoff)throw error;break}
    returns.push({time,reason});
    if(reason==='inactive') providerBoundary=true;
    else {assert.ok(hiddenInput && reason==='inbox');break}
    assert.ok(pumps<30,'bounded model-handoff test driver');
  }
  const measured=calls.filter(call=>call.time<horizon);
  const source=measured.filter(call=>call.name==='read_thread' && call.args.threadId==='source');
  assert.ok(rows.every(row=>row.state==='watching'),'measurement cutoff never mutates or expires watches');
  return {duration_ms:time,pump_invocations:pumps,pump_returns_before_cutoff:returns,
    source_reads:source.length,unique_source_reads:new Set(source.map(call=>JSON.stringify([call.time,call.args]))).size,
    inbox_reads:measured.filter(call=>call.name==='read_thread' && call.args.threadId==='dispatcher').length,
    native_waits:measured.filter(call=>call.name==='wait_threads').length,pending:inbox.pending.map(item=>item.id)};
}
const blocks=skill=>[...skill.matchAll(/^```js\n([\s\S]*?)^```/gm)].map(match=>match[1]);
function routineBytes(skill,previous) {
  const cells=blocks(skill),adapter=previous?cells.find(cell=>cell.startsWith("const nd=(0,eval)(load('nd.code'))")):'';
  return {cold_loader:Buffer.byteLength(cells[0]),
    observation:Buffer.byteLength(cells.find(cell=>cell.includes(previous?'const reason=await nd.pump':'text(await s.observe())'))),
    handling:Buffer.byteLength(cells.find(cell=>cell.includes(previous?"const record=nd.subscribe":"s.subscribe('PENDING_ID'")))+Buffer.byteLength(adapter),
    delivery:Buffer.byteLength(cells.find(cell=>cell.includes(previous?'async function deliver':'text(await s.deliver(')))+Buffer.byteLength(adapter),
    setup_excluded_from_routine:true,unit:'UTF-8 source bytes of documented complete code cells; not actual model tokens'};
}
export async function compareWork() {
  const active={before:await trace(before,'active'),after:await trace(after,'active')};
  const inactive={before:await trace(before,'inactive'),after:await trace(after,'inactive')};
  const invisible={before:await trace(before,'inactive',{horizon:660000,hiddenInput:true}),
    after:await trace(after,'inactive',{horizon:660000,hiddenInput:true})};
  return {baseline:provenance.source_revision,before_helper_sha256:hash(before),after_helper_sha256:hash(after),
    after_session_sha256:hash(readFileSync(resolve(root,'skill/scripts/session.js'))),
    parameters:{quiet_window_ms:315000,same_source_watches:2,source_pages:1,native_read_latency_ms:0,model_latency_ms:0,
      cutoff:'test-only checkpoint exception; calls at/after quiet-window endpoint excluded',
      hidden_input:'queued at33s, invisible until pump completion/model boundary or modeled600s outer boundary'},
    quiet_active:active,quiet_inactive:inactive,hidden_input_correctness:invisible,
    documented_code_bytes:{before:routineBytes(oldSkill,true),after:routineBytes(newSkill,false)},
    actual_model_tokens:'UNAVAILABLE',actual_cache_usage:'UNAVAILABLE',
    limits:['Deterministic same-input read/cell/code comparison, not live Windows timing, billing or token savings.',
      'Inactive model returns deliberately trade model re-entry for provider-visibility refresh.',
      'Old exact shipped copy-load delivery fails; it is a separate correctness regression, not a successful-workload cost baseline.']};
}
if(process.argv[1] && import.meta.url===pathToFileURL(resolve(process.argv[1])).href) console.log(JSON.stringify(await compareWork(),null,2));
