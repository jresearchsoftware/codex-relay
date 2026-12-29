"""Run fixed non-Git recovery across protected original/selected source boundaries.

Only remote source/main observations, target I/O and deployment locks are modeled.
The shell, owner handler, protected full-tree readers, operation, CLI arguments,
config parser and compiler are real. The backend stops with a nonzero sentinel
before mutation; this fixture never fabricates a VERIFIED deployment result.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import textwrap

from jinja2 import Environment, StrictUndefined
import pytest

REPO = Path(__file__).resolve().parents[2]
DISPATCH = 'e' * 40
UUID = '12345678-1234-4234-8234-123456789abc'
CLOSURE = ['owner_lifecycle.py', 'lifecycle.py', 'lifecycle_process.py', 'timing.py',
           'config.py', 'installed_config.py', 'deployment_lock.py', 'git_intent.py', 'repository_source.py']


def git(root, *args):
    return subprocess.check_output(['/usr/bin/git', '-c', 'core.hooksPath=/dev/null',
        '-c', 'core.fsmonitor=false', '-C', str(root), *args], text=True,
        env={'PATH':'/usr/bin:/bin','HOME':'/nonexistent','GIT_CONFIG_NOSYSTEM':'1','GIT_CONFIG_GLOBAL':'/dev/null'}).strip()


def seal(source, install, config_raw, *, native, consumer=None, receipt=False):
    git(source,'init','--quiet','--template=');git(source,'add','.')
    git(source,'-c','user.name=fixture','-c','user.email=fixture@example.invalid','commit','--quiet','-m','exact source fixture')
    revision=git(source,'rev-parse','HEAD');tree=git(source,'rev-parse','HEAD^{tree}')
    release=install/'releases'/revision;target=release/'reviewed-source';target.mkdir(parents=True)
    archive=source.parent/(source.name+'.tar')
    subprocess.run(['/usr/bin/git','-C',str(source),'archive','--format=tar','--output='+str(archive),revision],check=True)
    with tarfile.open(archive) as stream:stream.extractall(target)
    for path in [install,release.parent,release,target,*target.rglob('*')]:
        path.chmod(0o755 if path.is_dir() or path.stat().st_mode&0o111 else 0o644)
    config_sha=hashlib.sha256(config_raw).hexdigest()
    snapshot=release/'deployment-config.json';snapshot.write_bytes(config_raw);snapshot.chmod(0o600)
    manifest={'schemaVersion':'1.0','commit':revision,'resolvedRevision':revision,'installedRevision':revision,
        'gitTree':tree,'deploymentConfigSha256':config_sha,'consumerRevision':consumer}
    if native:
        manifest.update(runtime='native',nativeServices={'productionRunner':'relay-runner.service'})
        provenance={'source':'owner-file','config_sha256':config_sha,
                    'product_repository':'example/product','product_sha':revision}
        if receipt:
            provenance.update(source='owner-checkout',config_repository='example/private-config',config_sha='c'*40,
                              config_blob_sha='d'*40,config_path='deploy/relay.json',source_policy='accepted-main')
        manifest['gitConfigReceipt']=provenance
    manifest_path=release/'artifact-manifest.json';manifest_path.write_text(json.dumps(manifest));manifest_path.chmod(0o640)
    (target/'.relay-source.json').write_text(json.dumps({'revision':revision,'tree':tree}))
    (target/'.relay-source.json').chmod(0o644)
    return {'source':target,'revision':revision,'manifest':manifest,'manifestPath':manifest_path,'snapshot':snapshot}


@pytest.fixture
def recovery_contour(request):
    if os.geteuid()!=0 or sys.platform!='linux':pytest.skip('protected root Native recovery boundary')
    temporary=tempfile.TemporaryDirectory(prefix='relay-owner-native-recovery-',dir='/run')
    request.addfinalizer(temporary.cleanup)
    root=Path(temporary.name)
    for name in ['opt','etc','var/lib','var/log','run']:(root/name).mkdir(parents=True,exist_ok=True)
    namespace='owner-recovery-fixture';install=root/'opt'/namespace
    stage=root/'var/lib'/namespace/'production-apply';stage.mkdir(parents=True,mode=0o700)
    control=root/'control.json';checkpoint=root/'checkpoint.json';old_called=root/'old-parser-executed'
    def construct(policy='checkout',consumer='b'*40,receipt=False,fault=None):
        control.write_text(json.dumps({'fault':fault}));control.chmod(0o600)
        config=json.loads((REPO/'deploy/example.json').read_text())
        config['environment']['namespace']=namespace
        config['environment']['localApply']={'source':'installed'} if policy=='installed' else {'configPath':'deploy/relay.json'}
        config['source']={'repository':'https://github.com/example/product.git','revision':'main'}
        config['consumer']['repository']='example/product' if policy=='installed' else 'example/consumer'
        config['consumer']['paths']={k:v.replace('/codex-relay/','/'+namespace+'/') for k,v in config['consumer']['paths'].items()}
        original_raw=(json.dumps(config,indent=2)+'\n').encode()
        original_git=root/'original-git';(original_git/'deploy').mkdir(parents=True)
        for name in CLOSURE:(original_git/'deploy'/name).write_text('# protected original dependency\n')
        (original_git/'deploy/owner_lifecycle.py').write_text(
            'from pathlib import Path\nPath('+repr(str(old_called))+').touch()\nraise SystemExit("ORIGINAL_PARSER_MUST_NOT_EXECUTE")\n')
        original=seal(original_git,install,original_raw,native=False,consumer='b'*40)
        current=install/'current';current.symlink_to(original['source'].parent)
        desired=json.loads(json.dumps(config));desired['consumer']['generalRunnerPool']['desiredCapacity']=2
        desired_raw=(json.dumps(desired,indent=4)+'\n\n').encode()
        settings=root/'etc'/namespace;settings.mkdir(mode=0o700)
        global_consumer=settings/'consumer.json'
        global_consumer.write_text(json.dumps(desired['consumer']));global_consumer.chmod(0o644)
        global_raw=global_consumer.read_bytes()
        candidate_git=root/'candidate-git';(candidate_git/'deploy').mkdir(parents=True)
        for path in (REPO/'deploy').glob('*.py'):shutil.copyfile(path,candidate_git/'deploy'/path.name)
        for relative in ['deploy/installation-contract.json','deploy/ansible/group_vars/all.yml']:
            target=candidate_git/relative;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(REPO/relative,target)
        for path in (REPO/'consumer').glob('*.mjs'):
            target=candidate_git/'consumer'/path.name;target.parent.mkdir(exist_ok=True);shutil.copyfile(path,target)
        owner=candidate_git/'deploy/owner_lifecycle.py'
        code=owner.read_text().replace("Path('/var/lib')",'Path('+repr(str(root/'var/lib'))+')')
        before,after=code.rsplit("if __name__ == '__main__':",1)
        owner.write_text(before+'if False:'+after+textwrap.dedent('''
            import shutil
            fixture=Path(@FIXTURE@)
            observed_main=[]
            def fixture_main(repository):
                observed_main.append(repository)
                return 'f'*40 if json.loads((fixture/'control.json').read_text())['fault']=='stale-dispatch' else @DISPATCH@
            public_main=fixture_main
            def fixture_source(destination,repository,head):
                actual=subprocess.check_output(['/usr/bin/git','-C',str(fixture/'candidate-git'),'rev-parse','HEAD'],text=True).strip()
                assert repository=='example/product' and head==actual
                shutil.copytree(fixture/'candidate-git',destination)
                (fixture/'source-read.json').write_text(json.dumps({'head':head,'mainReads':observed_main}))
                return destination
            acquire_source=fixture_source
            original_primitive=public_primitive
            def fixture_primitive(argv,**options):
                try:return original_primitive(argv,**options)
                except subprocess.CalledProcessError as error:
                    (fixture/'child-failure.json').write_text(json.dumps({'stdout':str(error.stdout),'stderr':str(error.stderr)}))
                    raise
            public_primitive=fixture_primitive
            report_failure=lambda *args,**kwargs:{'status':'unavailable'}
            raise SystemExit(main())
        ''').replace('@FIXTURE@',repr(str(root))).replace('@DISPATCH@',repr(DISPATCH)))
        cli=candidate_git/'deploy/relay-deploy.py'
        before,after=cli.read_text().rsplit("if __name__ == '__main__':",1)
        cli.write_text(before+'if False:'+after+textwrap.dedent('''
            from types import SimpleNamespace
            import native_installation as native
            import native_inventory
            fixture=Path(@FIXTURE@)
            original_arguments=arguments
            def fixture_arguments():
                global observed_args
                observed_args=original_arguments()
                observed_args.log_root=fixture/'private-logs'
                return observed_args
            arguments=fixture_arguments
            def target(_target,key,argv,**options):
                data=json.loads(options.get('input') or '{}')
                assert _target['connection']=='local'
                value=native_inventory.inventory(data['namespace'],data['pool'],data['productionService'],root=fixture) if 'namespace' in data else {'status':'PASS'}
                return SimpleNamespace(returncode=0,stdout=json.dumps(value),stderr='')
            native.run_target=target
            def qualify(target,key):
                assert target['connection']=='local'
            native.qualify_identity=qualify
            apply_guard=lambda *args:SimpleNamespace(poll=lambda:None)
            release_guard=lambda *args:None
            report_failure=lambda *args,**kwargs:{'status':'unavailable'}
            def backend(argv,cwd,env,log,*guards):
                inventory=json.loads(Path(argv[argv.index('-i')+1]).read_text())
                values,=inventory['all']['children']['relay']['hosts'].values()
                (fixture/'checkpoint.json').write_text(json.dumps({'raw':values['relay_installed_deployment_config'],
                    'consumer':values['relay_consumer_revision'],'receipt':values['relay_git_config_receipt'],
                    'source':values['relay_source_identity']['revision'],'services':values['relay_native_services'],
                    'recovery':observed_args.install_recovery_operation,'target':observed_args.install_recovery_target,
                    'starting':observed_args.expected_installed_head,'phase':values['relay_native_phase'],
                    'recoveryRoot':values['relay_owner_lifecycle_recovery_root']}))
                raise SystemExit(73)
            run_backend=backend
            raise SystemExit(main())
        ''').replace('@FIXTURE@',repr(str(root))))
        selected=seal(candidate_git,install,desired_raw,native=True,consumer=consumer,receipt=receipt)
        operation={'schemaVersion':'2','state':'RECOVERY_REQUIRED','phase':'apply','target_head':selected['revision'],
            'operationId':UUID,'configSha256':hashlib.sha256(desired_raw).hexdigest(),'previousRevision':original['revision'],
            'previousActive':{'relay-runner.service':{'active':True,'enabled':False}},'previousConfig':original_raw.decode()}
        if fault=='uuid':operation['operationId']='invalid'
        elif fault=='digest':operation['configSha256']='f'*64
        elif fault=='previous':operation['previousRevision']='f'*40
        elif fault=='target':operation['target_head']='f'*40
        record=root/'var/lib'/(namespace+'-production-operation.json')
        record.write_text(json.dumps(operation,indent=2)+'\n');record.chmod(0o600);before_record=record.read_bytes()
        if fault=='native-manifest':
            selected['manifest'].pop('runtime');selected['manifestPath'].write_text(json.dumps(selected['manifest']))
        elif fault in ['consumer-provenance','receipt-type','receipt-binding']:
            if fault=='consumer-provenance':selected['manifest']['consumerRevision']='main'
            elif fault=='receipt-type':selected['manifest']['gitConfigReceipt']='invalid'
            else:selected['manifest']['gitConfigReceipt']['product_sha']='f'*40
            selected['manifestPath'].write_text(json.dumps(selected['manifest']))
        elif fault=='selected-tree':
            path=selected['source']/'deploy/native_inventory.py';path.write_text(path.read_text()+'\n# changed\n')
        elif fault=='selected-mode':(selected['source']/'deploy/owner_lifecycle.py').chmod(0o664)
        template=(REPO/'deploy/ansible/roles/relay_runner/templates/relay-owner-lifecycle.j2').read_text()
        helper=root/'owner-helper';helper.write_text(Environment(undefined=StrictUndefined).from_string(template).render(
            relay_install_root=str(install),relay_owner_lifecycle_recovery_root=str(selected['source'])).replace(
                '/usr/bin/nsenter --mount=/proc/1/ns/mnt --','/usr/bin/env'));helper.chmod(0o750)
        request='recover:'+('f'*40 if fault=='installed' else original['revision'])+':'+DISPATCH
        result=subprocess.run([str(helper),request],capture_output=True,text=True,timeout=30)
        return {'result':result,'checkpoint':json.loads(checkpoint.read_text()) if checkpoint.exists() else None,
            'sourceRead':json.loads((root/'source-read.json').read_text()) if (root/'source-read.json').exists() else None,
            'failure':(root/'child-failure.json').read_text() if (root/'child-failure.json').exists() else '',
            'globalConsumer':global_consumer,'globalRaw':global_raw,
            'record':record,'recordRaw':before_record,'current':current,'original':original,'selected':selected,
            'raw':desired_raw,'oldCalled':old_called,'stage':stage,'namespace':namespace}
    return construct


@pytest.mark.parametrize('policy,consumer,receipt',[
    ('checkout','b'*40,True),('checkout',None,False),('installed','b'*40,False),('installed',None,False)])
def test_fixed_recover_reaches_actual_cli_with_original_operation_and_provenance(recovery_contour,policy,consumer,receipt):
    case=recovery_contour(policy,consumer,receipt)
    proof=case['checkpoint'];result=case['result']
    assert proof is not None,result.stdout+result.stderr+case['failure']
    assert result.returncode!=0 and 'RESULT=VERIFIED' not in result.stdout
    assert proof['raw'].encode()==case['raw'] and proof['consumer']==consumer
    assert proof['receipt']==case['selected']['manifest']['gitConfigReceipt']
    assert proof['source']==proof['target']==case['selected']['revision'] and proof['recovery']==UUID
    assert proof['starting']==case['original']['revision'] and proof['phase']=='stage'
    assert proof['services']=={'productionRunner':'relay-runner.service'}
    assert proof['recoveryRoot']=='/opt/'+case['namespace']+'/releases/'+case['selected']['revision']+'/reviewed-source'
    assert case['sourceRead']=={'head':case['selected']['revision'],'mainReads':[
        'example/product' if policy=='installed' else 'example/consumer']}
    assert case['record'].read_bytes()==case['recordRaw']
    assert case['globalConsumer'].read_bytes()==case['globalRaw']
    assert case['current'].readlink()==case['original']['source'].parent
    assert not case['oldCalled'].exists() and list(case['stage'].iterdir())==[]


@pytest.mark.parametrize('fault',['installed','uuid','digest','previous','target','native-manifest',
                                  'selected-tree','selected-mode','stale-dispatch','consumer-provenance','receipt-type','receipt-binding'])
def test_fixed_recover_rejects_rebinding_or_unproven_sources_before_cli_mutation(recovery_contour,fault):
    case=recovery_contour(fault=fault);result=case['result']
    assert result.returncode!=0 and case['checkpoint'] is None,result.stdout+result.stderr
    assert not case['oldCalled'].exists() and case['record'].read_bytes()==case['recordRaw']
    assert case['globalConsumer'].read_bytes()==case['globalRaw']
    assert case['current'].readlink()==case['original']['source'].parent
    assert list(case['stage'].iterdir())==[] and 'RESULT=VERIFIED' not in result.stdout
