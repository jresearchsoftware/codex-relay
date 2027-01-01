import assert from 'node:assert/strict';
import {readFileSync, mkdtempSync, writeFileSync, chmodSync, symlinkSync, rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {test} from 'node:test';
import {validateConsumer, parseConsumerJson, selectRepositoryConsumer, configuredRepositories,
  resolveAppServerTarget, loadConsumer} from '../consumer-config.mjs';
const example = JSON.parse(readFileSync(new URL('../fixtures/example.json',import.meta.url)));
const fresh=()=>structuredClone(example);
const rejected = value => assert.throws(()=>validateConsumer(value),{code:'CONSUMER_CONFIG_INVALID'});
test('Native contract keeps explicit separate Apps and no execution authority',()=>{
 const value=validateConsumer(fresh()); assert.deepEqual(configuredRepositories(value),[example.repository]);
 assert.ok(Object.isFrozen(value.writerApp));
 for (const field of ['taskBranchPrefix','routingWorkflow','recoveryWorkflow','defaultProfile','executionSlots']) rejected({...fresh(),[field]:{private:'source'}});
 for (const field of ['slug','appId','installationId','expectedActor']) {const changed=fresh();changed.reviewerApp[field]=changed.writerApp[field];rejected(changed);}
});
test('plural repository selection is explicit and retains only its target map',()=>{
 const value=fresh();delete value.repository;value.repositories=['example-org/first','example-org/second'];
 const config=validateConsumer(value);assert.throws(()=>selectRepositoryConsumer(config),{code:'CONSUMER_CONFIG_INVALID'});
 assert.equal(selectRepositoryConsumer(config,value.repositories[1]).repository,value.repositories[1]);
 rejected({...value,repositories:[value.repositories[0],value.repositories[0].toUpperCase()]});
});
const target=prefix=>({socketPath:'/run/'+prefix+'/control.sock',workspaceRoot:'/srv/'+prefix+'/work',codexHome:'/srv/'+prefix+'/home',projectRoot:'/srv/'+prefix+'/project'});
test('refresh opt-in is limited to complete registered main pairs and repository selection',()=>{
 const value=fresh();delete value.repository;value.repositories=['example-org/first','example-org/second'];
 value.repositoryAppServerTargets=Object.fromEntries(value.repositories.map((repo,index)=>[repo,{...target('standard'+index),privileged:target('owner'+index)}]));
 value.projectRootRefreshRepositories=[value.repositories[0]];
 const config=validateConsumer(value);
 assert.deepEqual(selectRepositoryConsumer(config,value.repositories[0]).projectRootRefreshRepositories,[value.repositories[0]]);
 assert.deepEqual(selectRepositoryConsumer(config,value.repositories[1]).projectRootRefreshRepositories,[]);
 rejected({...value,projectRootRefreshRepositories:['example-org/foreign']});
 rejected({...value,projectRootRefreshRepositories:[value.repositories[0],value.repositories[0]]});
 rejected({...value,baseBranch:'other'});
 const incomplete=structuredClone(value);delete incomplete.repositoryAppServerTargets[value.repositories[0]].privileged;rejected(incomplete);
});
test('paired Native homes sockets roots and worktree parents stay distinct',()=>{
 const value=fresh(),standard=target('standard');standard.privileged=target('owner');
 value.repositoryAppServerTargets={[value.repository]:standard};const config=validateConsumer(value);
 assert.equal(resolveAppServerTarget(config,config.repository,'privileged').codexHome,'/srv/owner/home');
 assert.equal(resolveAppServerTarget(config,'foreign/project'),undefined);
 for (const field of ['socketPath','workspaceRoot','codexHome','projectRoot']) {const changed=structuredClone(value);changed.repositoryAppServerTargets[value.repository].privileged[field]=standard[field];rejected(changed);}
 const refresh=validateConsumer({version:1,repository:value.repository,owner:value.owner,baseBranch:'main',repositoryAppServerTargets:value.repositoryAppServerTargets});assert.equal(refresh.baseBranch,'main');
});
test('malformed input diagnostics omit raw private source values',()=>{
 try {validateConsumer({...fresh(),owner:'private-source-value!'});assert.fail();}catch(error){assert.equal(error.code,'CONSUMER_CONFIG_INVALID');assert.ok(!JSON.stringify(error).includes('private-source-value'));}
 assert.throws(()=>parseConsumerJson('{"owner":"a","ow\\u006eer":"b"}'),{code:'CONSUMER_CONFIG_INVALID'});
 try {parseConsumerJson('{private-source-value');assert.fail();}catch(error){assert.equal(error.code,'CONSUMER_CONFIG_INVALID');assert.ok(!JSON.stringify(error).includes('private-source-value'));}
});
test('file loader requires explicit regular protected configuration',()=>{
 const root=mkdtempSync(join(tmpdir(),'relay-native-config-'));try{
 const file=join(root,'config.json');writeFileSync(file,JSON.stringify(fresh()),{mode:0o600});assert.deepEqual(loadConsumer(file),validateConsumer(fresh()));
 chmodSync(file,0o666);assert.throws(()=>loadConsumer(file),{code:'CONSUMER_CONFIG_INVALID'});chmodSync(file,0o600);
 symlinkSync(file,join(root,'alias.json'));assert.throws(()=>loadConsumer(join(root,'alias.json')),{code:'CONSUMER_CONFIG_INVALID'});
 assert.throws(()=>loadConsumer(),{code:'CONSUMER_CONFIG_INVALID'});
 }finally{rmSync(root,{recursive:true,force:true});}
});

test('Native direct control socket remains inside the owning Codex home',()=>{
 const value=fresh();
 value.repositoryAppServerTargets={[value.repository]:{socketPath:'/root/.codex/app-server-control/app-server-control.sock',
  codexHome:'/root/.codex',workspaceRoot:'/root/.codex/worktrees',projectRoot:'/root/projects/relay'}};
 const config=validateConsumer(value);
 assert.equal(resolveAppServerTarget(config,config.repository).socketPath,value.repositoryAppServerTargets[value.repository].socketPath);
 for(const field of ['workspaceRoot','projectRoot']){const bad=structuredClone(value);bad.repositoryAppServerTargets[value.repository][field]='/root/.codex/app-server-control';rejected(bad);}
});
