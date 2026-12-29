"""Fresh real Git-intent validation cannot retarget an original Native recovery.

Fixed helper, owner/CLI, protected source/config/operation readers and compiler
run for real. GitHub responses and source acquisition are local fixtures; target
I/O/locks are modeled and the backend stops nonzero before any mutation.
"""
import copy
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import textwrap

from jinja2 import Environment, StrictUndefined
import pytest
from test_owner_native_recovery import seal, CLOSURE, UUID
from test_git_intent import fixture as api_fixture, CONFIG_SHA, PRIVATE, PUBLIC, PATH, TOKEN

REPO=Path(__file__).resolve().parents[2]


@pytest.fixture
def git_recovery(request):
    if sys.platform!='linux' or os.geteuid()!=0:pytest.skip('protected root Git recovery boundary')
    temporary=tempfile.TemporaryDirectory(prefix='relay-owner-git-recovery-',dir='/run')
    request.addfinalizer(temporary.cleanup)
    root=Path(temporary.name);namespace='git-recovery-fixture';install=root/'opt'/namespace
    for name in ['opt','etc','var/lib','var/log','run']:(root/name).mkdir(parents=True,exist_ok=True)
    stage=root/'var/lib'/namespace/'production-apply';stage.mkdir(parents=True,mode=0o700)
    settings=root/'etc'/namespace;settings.mkdir(mode=0o700)
    def construct(*,advanced=True,selector='main',fault=None):
        config=json.loads((REPO/'deploy/example.json').read_text())
        config['environment']['namespace']=namespace
        config['environment']['localApply']={'source':'git','repository':PRIVATE,'configPath':PATH,'poolReservation':'same-run-v1'}
        config['source']={'repository':'https://github.com/'+PUBLIC+'.git','revision':'main'}
        config['consumer']['owner']='owner';config['consumer']['repository']='example/consumer'
        config['consumer']['paths']={k:v.replace('/codex-relay/','/'+namespace+'/') for k,v in config['consumer']['paths'].items()}
        original_raw=(json.dumps(config,indent=2)+'\n').encode()
        original_git=root/'original-git';(original_git/'deploy').mkdir(parents=True)
        for name in CLOSURE:(original_git/'deploy'/name).write_text('# protected original source\n')
        old_called=root/'old-parser-called'
        (original_git/'deploy/owner_lifecycle.py').write_text('from pathlib import Path\nPath('+repr(str(old_called))+').touch()\nraise SystemExit(90)\n')
        original=seal(original_git,install,original_raw,native=False,consumer=CONFIG_SHA)
        current=install/'current';current.symlink_to(original['source'].parent)
        config['consumer']['generalRunnerPool']['desiredCapacity']=2
        raw=(json.dumps(config,indent=4)+'\n\n').encode()
        candidate_git=root/'candidate-git';(candidate_git/'deploy').mkdir(parents=True)
        for path in (REPO/'deploy').glob('*.py'):shutil.copyfile(path,candidate_git/'deploy'/path.name)
        for relative in ['deploy/installation-contract.json','deploy/ansible/group_vars/all.yml']:
            path=candidate_git/relative;path.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(REPO/relative,path)
        for path in (REPO/'consumer').glob('*.mjs'):
            target=candidate_git/'consumer'/path.name;target.parent.mkdir(exist_ok=True);shutil.copyfile(path,target)
        owner=candidate_git/'deploy/owner_lifecycle.py'
        code=owner.read_text().replace("Path('/var/lib')",'Path('+repr(str(root/'var/lib'))+')').replace(
            "Path('/etc')",'Path('+repr(str(root/'etc'))+')')
        before,after=code.rsplit("if __name__ == '__main__':",1)
        owner.write_text(before+'if False:'+after+textwrap.dedent('''
            import copy,shutil
            fixture=Path(@ROOT@)
            api_calls=[]
            def api(path,token=None):
                assert token==(@TOKEN@ if path.startswith('/repos/'+@PRIVATE@) else None)
                api_calls.append(path);(fixture/'api-calls.json').write_text(json.dumps(api_calls))
                if json.loads((fixture/'control.json').read_text())['fault']=='record-race':
                    record=fixture/'var/lib'/(@NAMESPACE@+'-production-operation.json')
                    value=json.loads(record.read_text());value['previousActive']['relay-runner.service']['enabled']=True
                    record.write_text(json.dumps(value))
                return copy.deepcopy(json.loads((fixture/'api-values.json').read_text())[path])
            git_intent.github_api=api
            original_config=selected_config
            def config_fixture(source,raw):
                config,values=original_config(source,raw)
                assert values['relay_install_root']=='/opt/'+@NAMESPACE@
                values['relay_install_root']=str(fixture/'opt'/@NAMESPACE@)
                return config,values
            selected_config=config_fixture
            def source_fixture(directory,repository,head):
                actual=subprocess.check_output(['/usr/bin/git','-C',str(fixture/'candidate-git'),'rev-parse','HEAD'],text=True).strip()
                assert repository==@PUBLIC@ and head==actual
                shutil.copytree(fixture/'candidate-git',directory)
                (fixture/'source-read').write_text(head)
                if json.loads((fixture/'control.json').read_text())['fault']=='record-during-source':
                    record=fixture/'var/lib'/(@NAMESPACE@+'-production-operation.json')
                    value=json.loads(record.read_text());value['previousActive']['relay-runner.service']['enabled']=True
                    record.write_text(json.dumps(value))
                return directory
            acquire_source=source_fixture
            report_failure=lambda *args,**kwargs:{'status':'unavailable'}
            original_primitive=public_primitive
            def primitive(argv,**options):
                try:return original_primitive(argv,**options)
                except subprocess.CalledProcessError as error:
                    (fixture/'child-error').write_text(str(error.stderr))
                    raise
            public_primitive=primitive
            raise SystemExit(main())
        ''').replace('@ROOT@',repr(str(root))).replace('@TOKEN@',repr(TOKEN)).replace('@PRIVATE@',repr(PRIVATE))
            .replace('@PUBLIC@',repr(PUBLIC)).replace('@NAMESPACE@',repr(namespace)))
        cli=candidate_git/'deploy/relay-deploy.py';before,after=cli.read_text().rsplit("if __name__ == '__main__':",1)
        cli.write_text(before+'if False:'+after+textwrap.dedent('''
            from types import SimpleNamespace
            import native_installation as native
            import native_inventory
            fixture=Path(@ROOT@)
            original_arguments=arguments
            def fixture_arguments():
                global observed_args
                observed_args=original_arguments();observed_args.log_root=fixture/'private-logs'
                return observed_args
            arguments=fixture_arguments
            def target(_target,key,argv,**options):
                data=json.loads(options.get('input') or '{}')
                value=native_inventory.inventory(data['namespace'],data['pool'],data['productionService'],root=fixture) if 'namespace' in data else {'status':'PASS'}
                return SimpleNamespace(returncode=0,stdout=json.dumps(value),stderr='')
            native.run_target=target
            native.qualify_identity=lambda *args:None
            apply_guard=lambda *args:SimpleNamespace(poll=lambda:None)
            release_guard=lambda *args:None
            report_failure=lambda *args,**kwargs:{'status':'unavailable'}
            def backend(argv,cwd,env,log,*guards):
                inventory=json.loads(Path(argv[argv.index('-i')+1]).read_text())
                values,=inventory['all']['children']['relay']['hosts'].values()
                (fixture/'checkpoint.json').write_text(json.dumps({'raw':values['relay_installed_deployment_config'],
                    'receipt':values['relay_git_config_receipt'],'source':values['relay_source_identity']['revision'],
                    'operation':observed_args.install_recovery_operation,'target':observed_args.install_recovery_target,
                    'starting':observed_args.expected_installed_head,'attempt':observed_args.native_reservation_attempt}))
                raise SystemExit(73)
            run_backend=backend
            raise SystemExit(main())
        ''').replace('@ROOT@',repr(str(root))))
        selected=seal(candidate_git,install,raw,native=True,consumer=CONFIG_SHA)
        if selector=='explicit':
            config['source']['revision']=selected['revision'];raw=(json.dumps(config,indent=4)+'\n\n').encode()
            selected['snapshot'].write_bytes(raw)
            selected['manifest']['deploymentConfigSha256']=hashlib.sha256(raw).hexdigest()
        blob=hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()
        receipt={'config_repository':PRIVATE,'config_repository_id':17,'config_path':PATH,'config_sha':CONFIG_SHA,
            'config_blob_sha':blob,'config_sha256':hashlib.sha256(raw).hexdigest(),'product_repository':PUBLIC,
            'product_repository_id':18,'product_sha':selected['revision'],'source_policy':'accepted-main',
            'workflow_run_id':23,'action':'apply'}
        selected['manifest']['gitConfigReceipt']=copy.deepcopy(receipt)
        if fault=='receipt-target':selected['manifest']['gitConfigReceipt']['product_sha']='f'*40
        elif fault=='receipt-repository':selected['manifest']['gitConfigReceipt']['config_repository']='foreign/config'
        elif fault=='repository-id':selected['manifest']['gitConfigReceipt']['config_repository_id']=99
        elif fault=='config-commit':selected['manifest']['gitConfigReceipt']['config_sha']='c'*40
        selected['manifestPath'].write_text(json.dumps(selected['manifest']))
        locator={'repository':PRIVATE,'configPath':PATH,'owner':'owner','productRepository':PUBLIC}
        (settings/'deployment-source.json').write_text(json.dumps(locator));(settings/'deployment-source.json').chmod(0o600)
        global_consumer=settings/'consumer.json';global_consumer.write_text(json.dumps(config['consumer']));global_consumer.chmod(0o644)
        operation={'schemaVersion':'2','state':'RECOVERY_REQUIRED','phase':'apply','target_head':selected['revision'],
            'operationId':UUID,'configSha256':hashlib.sha256(raw).hexdigest(),'previousRevision':original['revision'],
            'previousActive':{'relay-runner.service':{'active':True,'enabled':False}},'previousConfig':original_raw.decode()}
        if fault=='record-target':operation['target_head']='f'*40
        elif fault=='record-digest':operation['configSha256']='f'*64
        elif fault=='record-previous':operation['previousRevision']='f'*40
        elif fault=='record-uuid':operation['operationId']='invalid'
        record=root/'var/lib'/(namespace+'-production-operation.json');record.write_text(json.dumps(operation));record.chmod(0o600)
        before_record=record.read_bytes();before_snapshot=selected['snapshot'].read_bytes();before_manifest=selected['manifestPath'].read_bytes()
        if fault=='source-tree':
            path=selected['source']/'deploy/native_inventory.py';path.write_text(path.read_text()+'\n# tampered\n')
        elif fault=='source-mode':(selected['source']/'deploy/native_inventory.py').chmod(0o664)
        fresh_raw=raw
        if fault in ['changed-config','changed-target','changed-owner','changed-namespace']:
            changed=json.loads(raw)
            if fault=='changed-config':changed['consumer']['generalRunnerPool']['desiredCapacity']=3
            elif fault=='changed-target':changed['source']['revision']='f'*40
            elif fault=='changed-owner':changed['consumer']['owner']='other-owner'
            else:changed['environment']['namespace']='foreign'
            fresh_raw=(json.dumps(changed)+'\n').encode()
        _,_,values,_,_=api_fixture(fresh_raw)
        run=values['/repos/'+PRIVATE+'/actions/runs/31'];run['run_attempt']=2
        if fault=='foreign-owner':run['actor']['login']='foreign'
        elif fault=='wrong-workflow':run['event']='pull_request'
        elif fault=='wrong-project':run['head_repository']['id']=99
        elif fault=='stale-config':values['/repos/'+PRIVATE+'/git/ref/heads/main']['object']['sha']='c'*40
        main='f'*40 if advanced else selected['revision']
        values['/repos/'+PUBLIC+'/git/ref/heads/main']['object']['sha']=main
        if selector=='explicit':
            values['/repos/'+PUBLIC+'/compare/'+selected['revision']+'...'+main+'?per_page=1&page=2']={
                'status':'ahead' if advanced else 'identical','base_commit':{'sha':selected['revision']},
                'merge_base_commit':{'sha':selected['revision']},'behind_by':0}
        (root/'api-values.json').write_text(json.dumps(values));(root/'control.json').write_text(json.dumps({'fault':fault}))
        pool=root/'var/lib/codex-relay-pools'/config['environment']['generalRunner']['name'];pool.mkdir(parents=True)
        (pool/'pool.json').write_text('{}')
        template=(REPO/'deploy/ansible/roles/relay_runner/templates/relay-owner-lifecycle.j2').read_text()
        helper=root/'owner-helper';helper.write_text(Environment(undefined=StrictUndefined).from_string(template).render(
            relay_install_root=str(install),relay_owner_lifecycle_recovery_root=str(selected['source'])).replace(
                '/usr/bin/nsenter --mount=/proc/1/ns/mnt --','/usr/bin/env'));helper.chmod(0o750)
        result=subprocess.run([str(helper),'git-result-v1:recover:'+original['revision']+':'+CONFIG_SHA+':31:2'],
            input=TOKEN+'\n',capture_output=True,text=True,timeout=30)
        checkpoint=root/'checkpoint.json'
        return {'result':result,'checkpoint':json.loads(checkpoint.read_text()) if checkpoint.exists() else None,
            'childError':(root/'child-error').read_text() if (root/'child-error').exists() else '',
            'apiCalls':json.loads((root/'api-calls.json').read_text()) if (root/'api-calls.json').exists() else [],
            'sourceRead':(root/'source-read').read_text() if (root/'source-read').exists() else None,
            'record':record,'recordRaw':before_record,'selected':selected,'snapshotRaw':before_snapshot,'manifestRaw':before_manifest,
            'receipt':receipt,'raw':raw,'oldCalled':old_called,'current':current,'original':original,'stage':stage}
    return construct


@pytest.mark.parametrize('advanced,selector',[(False,'main'),(True,'main'),(True,'explicit')])
def test_fresh_owner_authority_keeps_original_pair_when_product_main_advances(git_recovery,advanced,selector):
    case=git_recovery(advanced=advanced,selector=selector);proof=case['checkpoint'];result=case['result']
    assert proof is not None,result.stdout+result.stderr+case['childError']
    assert result.returncode!=0 and 'RESULT=VERIFIED' not in result.stdout
    assert TOKEN not in result.stdout+result.stderr+case['childError']
    assert proof['source']==proof['target']==case['selected']['revision'] and proof['operation']==UUID
    assert proof['starting']==case['original']['revision'] and proof['raw'].encode()==case['raw']
    assert proof['receipt']=={**case['receipt'],'workflow_run_id':31,'action':'recover'}
    assert proof['attempt']==2 and case['sourceRead']==case['selected']['revision']
    assert '/repos/'+PUBLIC+'/git/ref/heads/main' in case['apiCalls']
    assert case['record'].read_bytes()==case['recordRaw'] and not case['oldCalled'].exists()
    assert case['selected']['snapshot'].read_bytes()==case['snapshotRaw']
    assert case['selected']['manifestPath'].read_bytes()==case['manifestRaw']
    assert case['current'].readlink()==case['original']['source'].parent and list(case['stage'].iterdir())==[]


@pytest.mark.parametrize('fault',['receipt-target','receipt-repository','repository-id','config-commit','record-target',
    'record-digest','record-previous','record-uuid','source-tree','source-mode','changed-config','changed-target',
    'changed-owner','changed-namespace','foreign-owner','wrong-workflow','wrong-project','stale-config','record-race','record-during-source'])
def test_recovery_holds_changed_authority_pair_or_protected_evidence(git_recovery,fault):
    case=git_recovery(fault=fault);result=case['result']
    assert result.returncode!=0 and case['checkpoint'] is None,result.stdout+result.stderr
    if fault in ['receipt-target','receipt-repository','record-target','record-digest','record-previous','record-uuid','source-tree','source-mode']:
        assert case['apiCalls']==[]
    assert (case['sourceRead'] is not None)==(fault=='record-during-source')
    assert not case['oldCalled'].exists()
    if fault not in ['record-race','record-during-source']:assert case['record'].read_bytes()==case['recordRaw']
    assert case['selected']['snapshot'].read_bytes()==case['snapshotRaw']
    assert case['selected']['manifestPath'].read_bytes()==case['manifestRaw']
    assert case['current'].readlink()==case['original']['source'].parent and list(case['stage'].iterdir())==[]
    assert 'RESULT=VERIFIED' not in result.stdout
    assert TOKEN not in result.stdout+result.stderr+case['childError']
