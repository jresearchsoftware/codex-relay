import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {test} from 'node:test';
const root=fileURLToPath(new URL('../../',import.meta.url));
test('Native deployment migration preserves App keys and runner bindings without old execution outputs',()=>{
 const script=String.raw`
import copy,json,subprocess,sys
from pathlib import Path
sys.path.insert(0,'deploy')
import config
raw=subprocess.check_output(['git','show','c7460990234cd046b95fe33218a1c0fcc4d83c17:deploy/example.json'],text=True)
old=json.loads(raw);before=copy.deepcopy(old)
current=config.loads(raw,Path.cwd());consumer=current['consumer'];compiled=config.compile_inputs(current)
assert old==before
for key in ['defaultProfile','taskBranchPrefix','routingWorkflow','recoveryWorkflow','writerIdentity','remediationIdentity']:
 assert key not in consumer,key
assert consumer['writerApp']==before['consumer']['writerApp'] and consumer['reviewerApp']==before['consumer']['reviewerApp']
assert consumer['paths']['credentialKeyFile']==before['consumer']['paths']['credentialKeyFile']
assert consumer['generalRunnerPool']==before['consumer']['generalRunnerPool']
assert len(consumer['executionSlots'])==32 and set(consumer['executionSlots'][0])=={'id','runnerName','runnerUser'}
assert compiled['relay_native_consumer']=={key:consumer[key] for key in ['version','repository','owner','baseBranch']}
assert compiled['relay_production_operation_lock_path']=='/run/codex-relay/production-operation.lock'
for namespace in ['codex-relay','native-disposable']:
 candidate=copy.deepcopy(current);candidate['environment']['namespace']=namespace
 values=config.compile_inputs(candidate)
 assert values['relay_production_local_apply_helper_path']=='/opt/'+namespace+'/relay-production-local-apply'
 assert values['relay_production_local_apply_sudoers_file']=='/etc/sudoers.d/'+namespace+'-production-apply'
 assert values['relay_production_local_apply_checkout_root']=='/var/lib/'+namespace+'/runner/work/sample-project/sample-project'
 assert values['relay_production_local_apply_stage_root']=='/var/lib/'+namespace+'/production-apply'
 assert values['relay_owner_lifecycle_helper_path']=='/usr/local/sbin/'+namespace+'-owner-lifecycle'
 assert values['relay_owner_lifecycle_sudoers_file']=='/etc/sudoers.d/'+namespace+'-owner-lifecycle'
 assert values['relay_production_operation_lock_path']=='/run/'+namespace+'/production-operation.lock'
 expected_runner='relay-runner.service' if namespace=='codex-relay' else namespace+'-runner.service'
 assert values['relay_runner_service_name']==values['relay_production_runner_service_name']==expected_runner

assert not any(key in compiled for key in ['relay_task_branch_prefix','relay_default_model','relay_controller_service_name','relay_writer_claim_root'])
print('NATIVE_DEPLOYMENT_CONFIG_PASS')
`;
 const result=spawnSync('python3',['-c',script],{cwd:root,encoding:'utf8'});
 assert.equal(result.status,0,result.stderr);assert.match(result.stdout,/NATIVE_DEPLOYMENT_CONFIG_PASS/);
});
