"""Original-pair binding and released-fence recovery; external runners are modeled."""
import copy
import hashlib
import json
import os
from pathlib import Path
from types import SimpleNamespace
import tempfile
import shutil
import subprocess
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest
import managed_pool as pool
import native_reservation_recovery as recovery
from test_managed_pool_maintenance import fixture, Host
from test_owner_native_recovery import seal, UUID, REPO


class InstallationInterrupted(RuntimeError):
    """An explicit fixture crash after a real durable boundary."""


@pytest.mark.parametrize('fault', [None, 'operation', 'target', 'raw', 'current', 'snapshot', 'intent',
                                 'legacy-active', 'legacy-inactive'])
def test_root_preparation_binds_helper_current_and_original_target_separately(request, fault):
    if os.geteuid() != 0:
        pytest.skip('protected root original-pair fixture')
    temporary = tempfile.TemporaryDirectory(prefix='relay-reservation-binding-', dir='/run')
    request.addfinalizer(temporary.cleanup)
    root = Path(temporary.name)
    config = json.loads((REPO / 'deploy/example.json').read_text())
    if fault in ['legacy-active','legacy-inactive']:
        config['environment']['runner']={'user':'legacy-production','name':'legacy-production',
            'group':'legacy-production','scope':'organization','labels':['legacy']}
    config['source'] = {'repository':'https://github.com/example/product.git','revision':'main'}
    from config import loads
    config = loads(json.dumps(config), REPO)
    namespace = config['environment']['namespace']
    install = root / 'opt' / namespace
    for name in ['var/lib', 'helper', 'original', 'target']:
        (root / name).mkdir(parents=True)
    shutil.copytree(REPO / 'consumer', root / 'helper/consumer')
    (root / 'original/fixture').write_text('original immutable source\n')
    raw = (json.dumps(config, indent=2) + '\n').encode()
    original = seal(root / 'original', install, raw, native=False)
    (root / 'target/fixture').write_text('target immutable source\n')
    selected = seal(root / 'target', install, raw, native=True)
    (install / 'current').symlink_to(original['source'].parent)
    record = {'schemaVersion':'2', 'state':'RECOVERY_REQUIRED', 'phase':'apply',
        'operationId':UUID, 'target_head':selected['revision'], 'configSha256':hashlib.sha256(raw).hexdigest(),
        'previousRevision':original['revision'], 'previousConfig':raw.decode(), 'previousActive':{}}
    path = root / 'var/lib' / (namespace + '-production-operation.json')
    path.write_text(json.dumps(record));path.chmod(0o600)
    contract = pool.pool_contract(config)
    state_root = root / 'var/lib/codex-relay-pools' / contract['name']
    state_root.mkdir(parents=True)
    state_path = state_root / 'pool.json'
    state = {'maintenance': {'operation':UUID, 'nativeReservation':{'primary':{'jobId':123}}}}
    state_path.write_text(json.dumps(state));state_path.chmod(0o600)
    args = SimpleNamespace(connection='local', authorize_install_recovery=True, local_reconcile=False,
        native_reservation_attempt=None, git_config_receipt=None, config=selected['snapshot'],
        install_recovery_operation=UUID, install_recovery_target=selected['revision'],
        expected_installed_head=original['revision'], resolved_revision=None, phase='prepare-reservation-recovery')
    if fault == 'operation': args.install_recovery_operation='22345678-1234-4234-8234-123456789abc'
    if fault == 'target': args.install_recovery_target='a'*40
    if fault == 'raw': record['configSha256']='a'*64;path.write_text(json.dumps(record))
    if fault == 'current': args.expected_installed_head='a'*40
    if fault == 'snapshot': args.config=original['snapshot']
    if fault == 'intent':state['maintenance']['operation']='different';state_path.write_text(json.dumps(state))
    if fault in ['legacy-active','legacy-inactive']:
        unit=namespace+'-runner.service'
        record['previousActive']={unit:{'active':fault=='legacy-active','enabled':False}}
        path.write_text(json.dumps(record))
        selected['manifest']['nativeServices']={'productionRunner':unit}
        selected['manifestPath'].write_text(json.dumps(selected['manifest']))
    protected_before = {p:p.read_bytes() for p in [path,selected['manifestPath'],selected['snapshot'],state_path]}
    before = path.read_bytes()
    if fault:
        with pytest.raises(ValueError):recovery.bind(args, root / 'helper', filesystem_root=root)
    else:
        bound, context, receipt, unchanged = recovery.bind(args, root / 'helper', filesystem_root=root)
        assert bound.phase == 'install' and context['revision'] == selected['revision']
        assert selected['revision'] != original['revision']
        assert bound.install_recovery_operation == UUID and receipt['product_sha'] == selected['revision']
        unchanged()
        record['previousConfig']+=' ';path.write_text(json.dumps(record))
        with pytest.raises(ValueError,match='ORIGINAL_CHANGED'):unchanged()
        path.write_bytes(before)
    assert path.read_bytes() == before
    assert {p:p.read_bytes() for p in protected_before}==protected_before


@pytest.mark.parametrize('window', ['before-pause', 'after-pause'])
def test_fresh_six_member_recovery_preserves_original_operation_and_uses_new_proof(window):
    values = fixture(6)
    contract, state, github, host = values
    original_labels = {key:copy.deepcopy(value['labels']) for key,value in github.values.items()}
    original_registration = copy.deepcopy(host.local)
    operation = {'operationId':UUID, 'target_head':'a'*40, 'configSha256':'b'*64}
    record = json.dumps(operation,sort_keys=True)
    oldproof = {slot:{'jobId':number+100,'pid':number+200} for number,slot in enumerate(host.local)}
    newproof = {slot:{'jobId':number+300,'pid':number+400} for number,slot in enumerate(host.local)}
    events=[]
    def maintain(action, **kw):
        assert json.dumps(operation,sort_keys=True) == record
        return pool.maintenance(*values,operation=UUID,action=action,timeout=0,**kw)
    if window == 'after-pause':
        maintain('pause',reservation=lambda *_:oldproof)
        host.unverified_runtimes.add(contract['maintenance'])
        with pytest.raises(pool.PoolError,match='HOLDER_STILL_LIVE'):
            maintain('pause',released_reservation=lambda *_:pool.require(False,'RECOVERY_HOLDER_STILL_LIVE'))
        assert all(value['labels']==[] for value in github.values.values())
        assert state.value['maintenance']['nativeReservation'] == oldproof
        def released(members,snapshots,proof):
            assert proof==oldproof and set(snapshots)==set(host.local)
            events.append('old-holders-released')
        maintain('pause',released_reservation=released)
        maintain('drain',released_reservation=released)
        # Installer reconciliation must preserve the maintenance fence while
        # runtime is unhealthy. Only actual runtime repair can precede restore.
        assert pool.reconcile(contract,state,github,host)['ready']==[]
        with pytest.raises(pool.PoolError,match='NATIVE_RUNTIME_UNVERIFIED'):
            maintain('recover-reservation',check_released=released)
        assert all(value['labels']==[] for value in github.values.values())
        host.unverified_runtimes.clear();events.append('runtime-repaired')
        maintain('recover-reservation',check_released=released)
        assert 'maintenance' not in state.value
        assert json.dumps(operation,sort_keys=True)==record
    maintain('pause',reservation=lambda *_:newproof)
    assert state.value['maintenance']['nativeReservation']==newproof
    maintain('drain',reservation=lambda *_:newproof)
    maintain('restart',reservation=lambda *_:newproof)
    maintain('resume',reservation=lambda *_:newproof)
    assert {key:value['labels'] for key,value in github.values.items()} == original_labels
    assert host.local == original_registration and len(host.services)==6
    assert 'maintenance' not in state.value
    assert json.dumps(operation,sort_keys=True)==record
    # This component case does not claim installer completion. The CLI
    # composition below exercises the actual operation.complete call.


@pytest.fixture
def coupled_installer(request, monkeypatch):
    """Real CLI/installer/pool/proof composition; external effects are modeled.

    Root files, Git identities, original-pair verification, pool persistence,
    reservation validation and completion are real. Target Ansible/systemd,
    GitHub responses, credentials and holder process observations use bounded
    doubles. The original primary PID/start ticks and release use a real child.
    The historical current tree is synthetic and e75-shaped, not e75 qualification.
    The optional same-sha mode instead starts from a Native release whose old
    installed configuration shares product bytes with the new desired input.
    """
    if os.geteuid()!=0:pytest.skip('protected root installer composition')
    import importlib.util
    import io
    import pwd
    import native_installation as engine
    import native_operation
    import native_inventory
    import managed_pool_transport as transport
    import pool_authorization
    import runner_reservation
    import source_verification
    from config import loads
    from test_managed_pool import inputs
    temporary=tempfile.TemporaryDirectory(prefix='relay-native-reserved-composition-',dir='/run')
    request.addfinalizer(temporary.cleanup)
    root=Path(temporary.name)
    for name in ['opt','etc','var/lib','var/log','run']:(root/name).mkdir(parents=True,exist_ok=True)
    value=inputs(6)
    value['source']={'repository':'https://github.com/example/product.git','revision':'main'}
    value['environment']['localApply']={'source':'git','repository':'example-org/private-config',
        'configPath':'prod/relay.json','poolReservation':'same-run-v1'}
    config=loads(json.dumps(value),REPO)
    namespace=config['environment']['namespace'];install=root/'opt'/namespace
    same_sha=getattr(request,'param',None)=='same-sha'
    previous_raw=(json.dumps(config,indent=2)+'\n').encode()
    if same_sha:
        value['consumer']['validationWorkflow']='.github/workflows/native-config-only-validation.yml'
        config=loads(json.dumps(value),REPO)
    raw=(json.dumps(config,indent=2)+'\n').encode()
    source_names=['consumer','deploy/ansible/group_vars/all.yml','deploy/installation-contract.json',
                  'deploy/native_transition.py',
                  'deploy/ansible/roles/relay_runner/templates/relay-managed-pool.service.j2']
    for label in ['original','target','helper']:
        source=root/label;source.mkdir()
        for name in source_names:
            target=source/name;target.parent.mkdir(parents=True,exist_ok=True)
            if (REPO/name).is_dir():shutil.copytree(REPO/name,target)
            else:shutil.copyfile(REPO/name,target)
        (source/'identity-fixture').write_text(label+' immutable source\n')
    if same_sha:
        selected=seal(root/'target',install,previous_raw,native=True,consumer='b'*40)
        original=selected
    else:
        original=seal(root/'original',install,raw,native=False,consumer='c'*40)
        selected=seal(root/'target',install,raw,native=True,consumer='c'*40)
    receipt={'config_repository':'example-org/private-config','config_repository_id':17,'config_path':'prod/relay.json',
        'config_sha':'c'*40,'config_blob_sha':hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest(),
        'config_sha256':hashlib.sha256(raw).hexdigest(),'product_repository':'example/product','product_repository_id':18,
        'product_sha':selected['revision'],'source_policy':'accepted-main','workflow_run_id':101,'action':'apply'}
    previous_receipt={**receipt,'config_sha':'b'*40,
        'config_blob_sha':hashlib.sha1(b'blob '+str(len(previous_raw)).encode()+b'\0'+previous_raw).hexdigest(),
        'config_sha256':hashlib.sha256(previous_raw).hexdigest()}
    selected['manifest']['gitConfigReceipt']=previous_receipt if same_sha else receipt
    selected['manifestPath'].write_text(json.dumps(selected['manifest']))
    (install/'current').symlink_to(original['source'].parent)
    from test_owner_native_recovery import git
    helper=root/'helper'
    git(helper,'init','--quiet','--template=');git(helper,'add','.')
    git(helper,'-c','user.name=fixture','-c','user.email=fixture@example.invalid','commit','--quiet','-m','repair helper')
    helper_sha=git(helper,'rev-parse','HEAD')
    assert len({helper_sha,original['revision'],selected['revision']})==(2 if same_sha else 3)
    record=root/'var/lib'/(namespace+'-production-operation.json')
    retained={'schemaVersion':'2','state':'RECOVERY_REQUIRED','phase':'apply','operationId':UUID,
        'target_head':selected['revision'],'configSha256':hashlib.sha256(raw).hexdigest(),
        'previousRevision':original['revision'],'previousConfig':raw.decode(),
        'previousActive':{namespace+'-app-server.service':{'active':True,'enabled':False}}}
    if same_sha:
        retained=record_bytes=None
    else:
        record.write_text(json.dumps(retained,indent=4)+'\n');record.chmod(0o600);record_bytes=record.read_bytes()
    original_record={'value':retained,'bytes':record_bytes,'inputs':None}
    contract,memory,github,host=fixture(6)
    expected=pool.pool_contract(config)
    assert pool.binding(contract)==pool.binding(expected)
    contract=expected
    state_root=root/'var/lib/codex-relay-pools'/contract['name'];state_root.mkdir(parents=True,mode=0o700)
    store=pool.State(state_root);store.write(memory.read())
    (state_root/'pool.lock').write_bytes(b'');(state_root/'pool.lock').chmod(0o600)
    original_labels={key:copy.deepcopy(row['labels']) for key,row in github.values.items()}
    original_ids=copy.deepcopy(host.local)
    events=[];proofs=[]
    context={'run':101,'attempt':1,'fail_health':False,'root_repair':False,'initial':False}
    def idle_listener(member):
        events.append(('idle-listener',member['id']))
        pool.require(not context.get('foreign_worker',False),'RECOVERY_FOREIGN_WORKER')
        return True
    host.verify_idle_listener=idle_listener
    token='synthetic-reservation-workflow-token'
    real_path=Path
    def transport_path(*parts):
        path=real_path(*parts)
        return root/path.relative_to('/') if path==real_path('/var/lib/codex-relay-pools') else path
    monkeypatch.setattr(transport,'Path',transport_path)
    monkeypatch.setattr(pool,'Host',lambda *_:host)
    monkeypatch.setattr(pool,'GitHub',lambda credential,organization:github)
    monkeypatch.setattr(pool_authorization,'installation_authorization',lambda _:dict(
        organization=contract['organization'],appId=contract['appId'],installationId=contract['installationId'],
        installationToken='synthetic-app-token'))
    real_user=pwd.getpwnam
    monkeypatch.setattr(pwd,'getpwnam',lambda name:SimpleNamespace(pw_uid=65534) if name==contract['runnerUser'] else real_user(name))
    monkeypatch.setattr(pool,'installation_plan',lambda *args,**kwargs:{'status':'PASS','createParents':[],
        'members':{key:{'createDirectories':[],'installPackage':False,'installUnit':False,'retiring':False}
                   for key in host.local}})
    def process(slot, holder, environment, *, min_hold_seconds):
        assert environment[b'GITHUB_RUN_ID']==str(context['run']).encode()
        assert environment[b'GITHUB_RUN_ATTEMPT']==str(context['attempt']).encode()
        assert environment[b'GITHUB_JOB']==b'reserve' and environment[b'RELAY_HOLDER_SLOT']==slot.encode()
        number=list(host.local).index(slot)+1;base=1_000_000_000+context['run']*100
        return {'pid':base+number,'started':str(base+number),'cgroup':'/system.slice/'+holder['service'],
                'workerPid':base+number+50,'workerStarted':str(base+number+50)}
    original_verify=runner_reservation.verify_runner_reservation
    def reservation(**kwargs):
        result=original_verify(**kwargs,local_holder=process)
        proofs.append(copy.deepcopy(result));return result
    monkeypatch.setattr(runner_reservation,'verify_runner_reservation',reservation)
    released=runner_reservation.verify_released_reservation
    def released_proof(members,snapshots,proof):
        events.append(('released-check',copy.deepcopy(proof)))
        return released(members,snapshots,proof)
    monkeypatch.setattr(runner_reservation,'verify_released_reservation',released_proof)
    def api(path,credential):
        assert credential==token
        assert path==f"/repos/example-org/private-config/actions/runs/{context['run']}/attempts/{context['attempt']}/jobs?per_page=100"
        rows=[]
        for number,member in enumerate(contract['members'][:6],1):
            rows.append({'id':context['run']*1000+number,'run_id':context['run'],
                'run_attempt':context.get('response_attempt',context['attempt']),
                'head_sha':'c'*40,'name':runner_reservation.holder_job_name(member['id']),
                'status':'in_progress','conclusion':None,'runner_id':host.local[member['id']],
                'runner_name':member['name'],'runner_group_id':7,'labels':[member['label']]})
        events.append(('workflow-proof',context['run'],context['attempt']))
        return {'total_count':6,'jobs':rows}
    monkeypatch.setattr(runner_reservation,'github_api',api)
    spec=importlib.util.spec_from_file_location('reserved_recovery_cli_fixture',REPO/'deploy/relay-deploy.py')
    cli=importlib.util.module_from_spec(spec);spec.loader.exec_module(cli)
    guard=SimpleNamespace(poll=lambda:None)
    monkeypatch.setattr(cli,'apply_guard',lambda *args:guard)
    monkeypatch.setattr(cli,'release_guard',lambda *args:None)
    monkeypatch.setattr(engine,'qualify_identity',lambda *args:None)
    bind=recovery.bind
    monkeypatch.setattr(recovery,'bind',lambda args,source:bind(args,source,filesystem_root=root))
    actual_read=native_operation.read
    def selected_operation(path,**kwargs):
        canonical=real_path('/var/lib')/(namespace+'-production-operation.json')
        return actual_read(record if real_path(path)==canonical else path,**kwargs)
    monkeypatch.setattr(native_operation,'read',selected_operation)
    actual_preflight=transport.preflight_pool
    def preflight(*args,**kwargs):
        if not context['root_repair']:
            return 'MANAGED_POOL_PREFLIGHT=PASS'  # external ordinary transport
        assert kwargs['maintenance_reader']=={'source':str(helper),'helperRevision':helper_sha,
            'recoveryOperation':original_record['value']['operationId']}
        # Exercise the actual explicit-local preflight and its protected helper,
        # operation and pool-state binding. GitHub and App Server activity remain
        # the same declared external models as the rest of this composition.
        result=actual_preflight(*args,**kwargs)
        events.append(('root-preflight',))
        return result
    monkeypatch.setattr(transport,'preflight_pool',preflight)
    def unchanged():
        assert host.local==original_ids
        if original_record['value'] is None:
            assert context['initial'] and not record.exists()
            assert not native_operation.inputs_path(record).exists()
        else:
            assert record.read_bytes()==original_record['bytes']
            assert native_operation.read(record)==original_record['value']
            if original_record['inputs'] is not None:
                assert native_operation.inputs_path(record).read_bytes()==original_record['inputs']
        if same_sha:
            from native_maintenance import installed
            reader=({'recovery_operation':original_record['value']['operationId']}
                    if context.get('torn_pair') else {})
            installed_pair=installed(selected['source'],**reader)
            installed_raw=installed_pair['configRaw'].encode()
            assert installed_raw in [previous_raw,raw]
            manifest_receipt=installed_pair['manifest']['gitConfigReceipt']
            if installed_raw==previous_raw:assert manifest_receipt==previous_receipt
            else:assert manifest_receipt in [receipt,{**receipt,'workflow_run_id':731,'action':'recover'}]
        else:assert json.loads(selected['manifestPath'].read_text())['gitConfigReceipt']==receipt
    def native_target(target,key,argv,**kwargs):
        payload=json.loads(kwargs.get('input') or '{}')
        unchanged()
        if 'namespace' in payload:
            result=native_inventory.inventory(namespace,contract['name'],'relay-runner.service',root=root)
        elif 'packages' in payload:
            assert 'python3-apt' in payload['packages']
            events.append(('apt',));result={'status':'PASS'}
        elif payload.get('action')=='inspect':
            assert argv[-1].endswith('/deploy/native_preflight.py')
            result={'status':'NATIVE_PREFLIGHT_VERIFIED','revision':selected['revision']}
        elif payload.get('action')=='prepare':
            events.append(('prepare',))
            if context['root_repair']:
                assert argv[-1]==str(helper/'deploy/native_transition.py')
                assert Path(argv[-1]).is_file()
                assert payload['recoveryHelper']=={'revision':helper_sha,
                    'operationId':original_record['value']['operationId']}
            else:
                assert 'recoveryHelper' not in payload
            assert payload['recover']==(None if context['initial'] else original_record['value']['operationId'])
            assert payload['revision']==selected['revision']
            assert payload['desiredInputs']['configRaw'].encode()==raw
            services={namespace+'-app-server.service':{'active':True,'enabled':False}} if context['initial'] else {}
            result=native_operation.begin(record,selected['revision'],original['revision'],services,
                config_digest=payload['configSha256'],previous_config=previous_raw.decode(),
                recover=payload['recover'],desired_inputs=payload['desiredInputs'])
            if original_record['value'] is None:
                original_record.update(value=result,bytes=record.read_bytes(),
                    inputs=native_operation.inputs_path(record).read_bytes())
                case.retained=result;case.record_bytes=original_record['bytes'];case.inputs_bytes=original_record['inputs']
            unchanged()
            if context.get('interrupt')=='before-pause':
                raise InstallationInterrupted('after-record-before-pause')
        elif payload.get('action')=='activate':
            events.append(('activate',));result={'status':'NATIVE_SERVICES_ACTIVATED','revision':selected['revision']}
        elif payload.get('action')=='complete':
            assert 'maintenance' not in store.read()
            assert {key:row['labels'] for key,row in github.values.items()}==original_labels
            assert proofs[-1]['primary']['jobId']//1000==731
            events.append(('complete',));native_operation.complete(record,original_record['value'])
            result={'status':'NATIVE_INSTALLATION_VERIFIED','revision':selected['revision']}
        else:
            assert argv==['/opt/'+namespace+'/relay-native-maintenance','verify']
            events.append(('runtime-verify',))
            if same_sha:
                # Final verification never receives the partial-pair exception.
                from native_maintenance import installed
                assert installed(selected['source'])['configRaw'].encode()==raw
            host.verify_runtime(store.read()['consumers'])
            result={'status':'NATIVE_RUNTIME_VERIFIED','revision':selected['revision']}
        return SimpleNamespace(returncode=0,stdout=json.dumps(result),stderr='')
    monkeypatch.setattr(engine,'run_target',native_target)
    def backend(argv,cwd,environment,log,*guards):
        inventory=json.loads(Path(argv[argv.index('-i')+1]).read_text())
        values,=inventory['all']['children']['relay']['hosts'].values()
        if '--check' in argv:
            assert values['relay_manage_base_packages'] is False
            return 0  # Read-only Ansible preview; installed qualifier executes it.
        assert 'relay_manage_base_packages' not in values
        unchanged()
        phase=values['relay_native_phase'];events.append(('backend',phase))
        assert phase in ['stage','apply']
        assert values['relay_native_target']==selected['revision']
        assert values['relay_source_identity']['revision']==selected['revision']
        assert values['relay_installed_deployment_config'].encode()==raw
        assert values['relay_git_config_receipt']['product_sha']==selected['revision']
        if context['root_repair']:
            assert Path(values['relay_review_root'])==selected['source']
            assert Path(cwd)==selected['source']/'deploy/ansible'
            assert values['relay_source_archive']==''
            assert values['relay_git_config_receipt']==receipt
        else:
            assert values['relay_git_config_receipt']==(receipt if context['initial'] else
                {**receipt,'workflow_run_id':731,'action':'recover'})
        if phase=='apply':
            assert store.read()['maintenance']['phase']=='drained'
            assert all(not row['labels'] for row in github.values.values())
            if not context['fail_health']:host.unverified_runtimes.clear()
            if same_sha:
                # Model the actual installed-config Ansible effect only here,
                # after staging, operation creation and pool fencing/drain.
                selected['snapshot'].write_bytes(raw)
                if context.get('interrupt')=='after-config-before-manifest':
                    context['torn_pair']=True
                    events.append(('installed-config-leaf',hashlib.sha256(raw).hexdigest()))
                    raise InstallationInterrupted('after-config-before-manifest')
                manifest=json.loads(selected['manifestPath'].read_text())
                manifest.update(deploymentConfigSha256=hashlib.sha256(raw).hexdigest(),
                    consumerRevision=values['relay_consumer_revision'],
                    requestedRevision=values['relay_requested_revision'],
                    gitConfigReceipt=values['relay_git_config_receipt'])
                selected['manifestPath'].write_text(json.dumps(manifest))
                events.append(('installed-config',hashlib.sha256(raw).hexdigest()))
            (install/'current').unlink();(install/'current').symlink_to(selected['source'].parent)
        return 0
    monkeypatch.setattr(cli,'run_backend',backend)
    original_maintenance=transport.maintain_reserved_pool
    def transport_observer(*args,**kwargs):
        unchanged()
        action=args[2];events.append(('pool',action,kwargs.get('released',False)))
        if context['root_repair']:
            assert kwargs['maintenance_reader']=={'source':str(helper),'helperRevision':helper_sha,
                'recoveryOperation':original_record['value']['operationId']}
        value=original_maintenance(*args,**kwargs)
        if context['initial'] and action=='pause':
            oldproof[0]=copy.deepcopy(store.read()['maintenance']['nativeReservation'])
            if context.get('interrupt')=='after-pause':
                raise InstallationInterrupted('after-pool-pause')
        if context['root_repair']:
            unchanged()
            if 'maintenance' in store.read():
                assert store.read()['maintenance']['nativeReservation']==oldproof[0]
        return value
    monkeypatch.setattr(transport,'maintain_reserved_pool',transport_observer)
    old_process=[None]
    def release_old():
        child=old_process[0]
        if child is not None:
            if child.poll() is None:child.terminate()
            child.wait(timeout=10)
    request.addfinalizer(release_old)
    def owner(run,attempt):
        context.update(run=run,attempt=attempt,root_repair=False)
        primary=contract['members'][0];base=1_000_000_000+run*100
        if run==101:
            child=subprocess.Popen(['/usr/bin/sleep','180'])
            old_process[0]=child
            _,started=runner_reservation.process_identity(Path('/proc')/str(child.pid))
            pid=child.pid
        else:pid,started=base,str(base)
        host.transport={'pid':pid,'started':started,'cgroup':'/system.slice/'+primary['service']}
    oldproof=[None]
    def pause_old():
        owner(101,1)
        transport.maintain_reserved_pool(config,UUID,'pause',guard,guard,selected['source'],
            {'config_repository':'example-org/private-config','config_sha':'c'*40,
             'workflow_run_id':101,'workflow_run_attempt':1},token)
        oldproof[0]=copy.deepcopy(store.read()['maintenance']['nativeReservation'])
        host.transport=None
    def execute(root_repair=False, *, initial=False, interrupt=None):
        context.update(root_repair=root_repair,initial=initial,interrupt=interrupt)
        current=original['revision'] if (install/'current').readlink()==original['source'].parent else selected['revision']
        config_path=selected['snapshot']
        original_inputs=None
        if same_sha and not root_repair:
            if initial:staged_raw=raw
            else:
                # This is the owner transport's protected desired-pair read,
                # not a choice between old/new raw based on product SHA.
                from native_maintenance import installed
                original_inputs=recovery.desired_pair(record,native_operation.read(record),
                    installed(selected['source']))
                staged_raw=original_inputs['configRaw'].encode()
                assert staged_raw==raw
            config_path=root/'desired-config.json';config_path.write_bytes(staged_raw);config_path.chmod(0o600)
        args=['relay-deploy.py','--config',str(config_path),'--connection','local',
            '--phase','prepare-reservation-recovery' if root_repair else 'install',
            '--expected-installed-head',current,'--log-root',str(root/'logs')]
        if not initial:
            args+=['--authorize-install-recovery','--install-recovery-operation',
                original_record['value']['operationId'],'--install-recovery-target',selected['revision']]
        if not root_repair:
            run,attempt=(101,1) if initial else (731,2)
            owner(run,attempt)
            fresh=receipt if initial else {**(original_inputs['receipt'] if original_inputs else receipt),
                'workflow_run_id':731,'action':'recover'}
            path=root/'fresh-receipt.json';path.write_text(json.dumps(fresh));path.chmod(0o600)
            args+=['--native-reservation-attempt',str(attempt),'--git-config-receipt',str(path)]
        else:host.transport=None
        monkeypatch.setattr(cli,'ROOT',helper if root_repair else root/'target')
        monkeypatch.setattr(sys,'argv',args)
        if not root_repair:monkeypatch.setattr(sys,'stdin',io.TextIOWrapper(io.BytesIO((token+'\n').encode())))
        parsed=cli.arguments()
        if initial:
            assert parsed.phase=='install' and not parsed.authorize_install_recovery
            assert parsed.install_recovery_operation is None and parsed.install_recovery_target is None
            assert not parsed.authorize_lifecycle_recovery and not record.exists()
        cli.run(parsed)
    case=SimpleNamespace(root=root,config=config,execute=execute,pause_old=pause_old,oldproof=oldproof,record=record,
        record_bytes=record_bytes,retained=retained,helper_sha=helper_sha,selected=selected,original=original,
        context=context,host=host,store=store,github=github,labels=original_labels,ids=original_ids,
        events=events,proofs=proofs,unchanged=unchanged,old_process=old_process,release_old=release_old,
        raw=raw,previous_raw=previous_raw,receipt=receipt,inputs_bytes=None)
    return case


def test_actual_installer_fresh_workflow_before_pause_uses_new_six_member_proof_and_completes(coupled_installer,capsys):
    case=coupled_installer
    with pytest.raises(ValueError,match='FENCED_INTENT_REQUIRED'):case.execute(root_repair=True)
    assert not case.events
    case.unchanged()
    # A fresh dispatch cannot consume jobs from another attempt. The actual
    # verifier rejects the response before intake withdrawal or backend Apply.
    import runner_reservation
    case.context['response_attempt']=3
    with pytest.raises(runner_reservation.RunnerReservationError,match='JOB_IDENTITY_CHANGED'):
        case.execute()
    case.unchanged()
    assert 'maintenance' not in case.store.read()
    assert {key:row['labels'] for key,row in case.github.values.items()}==case.labels
    assert ('backend','apply') not in case.events and ('complete',) not in case.events
    del case.context['response_attempt'];case.events.clear()
    case.execute()
    output=capsys.readouterr().out
    assert 'RELAY_DEPLOYMENT_RESULT=PASS' in output
    assert not case.record.exists() and 'maintenance' not in case.store.read()
    assert {key:row['labels'] for key,row in case.github.values.items()}==case.labels
    assert case.host.local==case.ids and len(case.host.services)==6
    assert case.events.index(('pool','resume',False))<case.events.index(('complete',))
    assert all(proof['primary']['jobId']//1000==731 and len(proof)==6 for proof in case.proofs)


def test_actual_root_repair_keeps_original_record_then_only_fresh_workflow_completes(coupled_installer,capsys):
    case=coupled_installer;case.pause_old();old=copy.deepcopy(case.oldproof[0])
    case.host.unverified_runtimes.add('/opt/codex-relay/relay-native-maintenance')
    # Real kernel evidence holds the original intent until this owned child
    # exits; all six GitHub jobs/Runner processes remain explicit models.
    import runner_reservation
    child=case.old_process[0]
    assert old['primary']['pid']==child.pid and child.poll() is None
    assert runner_reservation.process_identity(Path('/proc')/str(child.pid))[1]==old['primary']['started']
    case.events.clear()
    with pytest.raises(ValueError,match='HOLDER_STILL_LIVE'):case.execute(root_repair=True)
    assert case.events==[('pool','pause',True),('released-check',old)]
    assert all(not row['labels'] for row in case.github.values.values());case.unchanged()
    case.release_old();case.context['foreign_worker']=True;case.events.clear()
    with pytest.raises(pool.PoolError,match='RECOVERY_FOREIGN_WORKER'):case.execute(root_repair=True)
    assert not any(event[0] in ['apt','backend','activate','complete'] for event in case.events)
    assert 'maintenance' in case.store.read() and all(not row['labels'] for row in case.github.values.values())
    case.unchanged();case.context['foreign_worker']=False;case.context['fail_health']=True;case.events.clear()
    assert child.returncode is not None
    with pytest.raises(pool.PoolError,match='NATIVE_RUNTIME_UNVERIFIED'):case.execute(root_repair=True)
    assert 'maintenance' in case.store.read() and all(not row['labels'] for row in case.github.values.values())
    assert ('complete',) not in case.events and ('pool','recover-reservation',True) not in case.events
    case.unchanged();case.context['fail_health']=False;case.events.clear()
    case.execute(root_repair=True)
    output=capsys.readouterr().out
    assert 'RELAY_RESERVATION_RECOVERY=RUNTIME_PREPARED;operation='+UUID in output
    assert ';helper='+case.helper_sha+';target='+case.selected['revision']+';deployment=pending' in output
    assert 'RELAY_DEPLOYMENT_RESULT=PASS' not in output
    case.unchanged()
    assert 'maintenance' not in case.store.read()
    assert {key:row['labels'] for key,row in case.github.values.items()}==case.labels
    assert case.host.local==case.ids and len(case.host.services)==6
    assert ('complete',) not in case.events
    assert case.events.index(('pool','drain',True))<case.events.index(('apt',))<case.events.index(('backend','stage'))
    assert case.events.index(('backend','stage'))<case.events.index(('root-preflight',))<case.events.index(('prepare',))
    assert case.events.index(('backend','apply'))<case.events.index(('activate',))<case.events.index(('runtime-verify',))<case.events.index(('pool','recover-reservation',True))
    case.events.clear();case.execute()
    assert not case.record.exists() and 'maintenance' not in case.store.read()
    assert case.events.index(('pool','resume',False))<case.events.index(('complete',))
    assert case.proofs[-1]!=old and case.proofs[-1]['primary']['jobId']//1000==731
    assert case.host.local==case.ids and {key:row['labels'] for key,row in case.github.values.items()}==case.labels


@pytest.mark.parametrize('coupled_installer',['same-sha'],indirect=True)
@pytest.mark.parametrize('window',['before-pause','after-pause'])
def test_same_product_config_only_public_install_recovers_its_original_desired_input(
        coupled_installer,window,capsys):
    """The public installer creates both records; only external effects are modeled.

    No fixture mutation fabricates a pending operation. The same protected
    product release initially contains previousRaw, then modeled backend Apply
    publishes desiredRaw. Kernel primary release and pool/operation transitions
    remain real, including completion through the fresh workflow proof.
    """
    import native_operation
    from native_maintenance import installed
    case=coupled_installer
    assert case.original['revision']==case.selected['revision']!=case.helper_sha
    assert case.previous_raw!=case.raw and not case.record.exists()
    only_validation_changed=json.loads(case.previous_raw)
    only_validation_changed['consumer']['validationWorkflow']='.github/workflows/native-config-only-validation.yml'
    assert only_validation_changed==json.loads(case.raw)
    previous=installed(case.selected['source'])
    assert previous['configRaw'].encode()==case.previous_raw
    assert previous['config']['consumer']['generalRunnerPool']['desiredCapacity']==6
    with pytest.raises(InstallationInterrupted,match=(
            'after-record-before-pause' if window=='before-pause' else 'after-pool-pause')):
        case.execute(initial=True,interrupt=window)
    pending=native_operation.read(case.record)
    assert pending==case.retained
    assert pending['previousRevision']==pending['target_head']==case.selected['revision']
    assert pending['previousConfig'].encode()==case.previous_raw
    assert pending['configSha256']==hashlib.sha256(case.raw).hexdigest()
    assert pending['previousActive']=={case.config['environment']['namespace']+'-app-server.service':{'active':True,'enabled':False}}
    inputs=native_operation.read_inputs(case.record,pending)
    assert inputs=={'configRaw':case.raw.decode(),'receipt':case.receipt,
        'consumerRevision':'c'*40,'requestedRevision':case.selected['revision']}
    assert native_operation.inputs_path(case.record).stat().st_mode & 0o777==0o600
    assert case.selected['snapshot'].read_bytes()==case.previous_raw
    assert installed(case.selected['source'])==previous
    assert ('backend','apply') not in case.events and ('complete',) not in case.events
    case.unchanged()
    if window=='before-pause':
        assert 'maintenance' not in case.store.read() and case.oldproof[0] is None
        assert {key:row['labels'] for key,row in case.github.values.items()}==case.labels
        case.release_old()
    else:
        old=copy.deepcopy(case.oldproof[0])
        assert len(old)==6 and old['primary']['jobId']//1000==101
        assert case.store.read()['maintenance']['operation']==pending['operationId']
        assert case.store.read()['maintenance']['nativeReservation']==old
        assert all(not row['labels'] for row in case.github.values.values())
        case.events.clear()
        with pytest.raises(ValueError,match='HOLDER_STILL_LIVE'):
            case.execute(root_repair=True)
        assert not any(event[0] in ['apt','backend','activate','complete'] for event in case.events)
        assert case.selected['snapshot'].read_bytes()==case.previous_raw
        case.unchanged();case.release_old();case.events.clear()
        case.execute(root_repair=True)
        output=capsys.readouterr().out
        assert 'RELAY_RESERVATION_RECOVERY=RUNTIME_PREPARED;operation='+pending['operationId'] in output
        assert ';helper='+case.helper_sha+';target='+case.selected['revision']+';deployment=pending' in output
        assert 'RELAY_DEPLOYMENT_RESULT=PASS' not in output and ('complete',) not in case.events
        case.unchanged()
        assert 'maintenance' not in case.store.read()
        assert case.selected['snapshot'].read_bytes()==case.raw
        assert installed(case.selected['source'])['manifest']['gitConfigReceipt']==case.receipt
        assert {key:row['labels'] for key,row in case.github.values.items()}==case.labels
        assert case.events.index(('pool','drain',True))<case.events.index(('apt',))
        assert case.events.index(('backend','apply'))<case.events.index(('activate',))
        assert case.events.index(('runtime-verify',))<case.events.index(('pool','recover-reservation',True))
    case.events.clear();case.execute()
    output=capsys.readouterr().out
    assert 'RELAY_DEPLOYMENT_RESULT=PASS' in output
    assert not case.record.exists() and not native_operation.inputs_path(case.record).exists()
    assert 'maintenance' not in case.store.read()
    assert case.events.index(('pool','resume',False))<case.events.index(('complete',))
    assert case.proofs[-1]['primary']['jobId']//1000==731 and len(case.proofs[-1])==6
    if window=='after-pause':assert case.proofs[-1]!=old
    verified=installed(case.selected['source'])
    assert verified['revision']==previous['revision']==case.selected['revision']
    assert verified['configRaw'].encode()==case.raw
    assert verified['manifest']['gitConfigReceipt']=={**case.receipt,'workflow_run_id':731,'action':'recover'}
    assert verified['config']['consumer']['generalRunnerPool']['desiredCapacity']==6
    assert case.host.local==case.ids and len(case.host.services)==6
    assert {key:row['labels'] for key,row in case.github.values.items()}==case.labels


@pytest.mark.parametrize('coupled_installer',['same-sha'],indirect=True)
@pytest.mark.parametrize('fault',[None,'foreign-raw','foreign-manifest'])
def test_source_owned_config_manifest_split_recovers_only_through_original_operation(
        coupled_installer,fault,capsys):
    """Real protected partial reader, inputs and pool; backend effects modeled.

    The only initial mutation comes from public install's modeled backend,
    interrupted immediately after its desired config write. Negative cases
    alter config/manifest leaves and restore those owned fixture bytes only
    after the public recovery rejects them. Operation/input are never edited.
    """
    import native_operation
    from native_maintenance import installed
    case=coupled_installer
    before=installed(case.selected['source'])
    previous_manifest=case.selected['manifestPath'].read_bytes()
    assert before['revision']==case.original['revision']==case.selected['revision']!=case.helper_sha
    assert before['configRaw'].encode()==case.previous_raw!=case.raw
    with pytest.raises(InstallationInterrupted,match='after-config-before-manifest'):
        case.execute(initial=True,interrupt='after-config-before-manifest')
    pending=native_operation.read(case.record)
    operation_id=pending['operationId']
    input_path=native_operation.inputs_path(case.record)
    original_bytes=case.record.read_bytes(),input_path.read_bytes()
    old=copy.deepcopy(case.oldproof[0])
    assert pending['previousRevision']==pending['target_head']==case.selected['revision']
    assert pending['previousConfig'].encode()==case.previous_raw
    assert native_operation.read_inputs(case.record,pending)['configRaw'].encode()==case.raw
    assert case.selected['snapshot'].read_bytes()==case.raw
    assert case.selected['manifestPath'].read_bytes()==previous_manifest
    assert case.store.read()['maintenance']['phase']=='drained'
    assert case.store.read()['maintenance']['operation']==operation_id
    assert case.store.read()['maintenance']['nativeReservation']==old and len(old)==6
    assert all(not row['labels'] for row in case.github.values.values())
    assert ('activate',) not in case.events and ('runtime-verify',) not in case.events and ('complete',) not in case.events
    # Ordinary/final source inspection must reject this real torn protected pair.
    with pytest.raises(ValueError,match='INSTALLED_IDENTITY_UNPROVEN'):
        installed(case.selected['source'])
    previous=installed(case.selected['source'],recovery_operation=operation_id)
    assert previous==before and previous['configRaw'].encode()==case.previous_raw
    assert recovery.desired_pair(case.record,pending,previous)['configRaw'].encode()==case.raw
    case.unchanged()
    if fault:
        if fault=='foreign-raw':
            unknown=json.loads(case.raw)
            unknown['consumer']['validationWorkflow']='.github/workflows/unknown-input.yml'
            case.selected['snapshot'].write_text(json.dumps(unknown,indent=2)+'\n')
        else:
            foreign=json.loads(previous_manifest)
            foreign['gitConfigReceipt']['product_repository']='foreign/product'
            case.selected['manifestPath'].write_text(json.dumps(foreign))
        foreign_bytes=case.selected['snapshot'].read_bytes(),case.selected['manifestPath'].read_bytes()
        case.events.clear()
        with pytest.raises(ValueError):
            installed(case.selected['source'],recovery_operation=operation_id)
        with pytest.raises(ValueError):case.execute(root_repair=True)
        assert not any(event[0] in ['apt','backend','activate','complete'] for event in case.events)
        assert (case.record.read_bytes(),input_path.read_bytes())==original_bytes
        assert (case.selected['snapshot'].read_bytes(),case.selected['manifestPath'].read_bytes())==foreign_bytes
        assert case.store.read()['maintenance']['nativeReservation']==old
        assert all(not row['labels'] for row in case.github.values.values())
        # Restore only this deliberately changed fixture data, never its record.
        case.selected['snapshot'].write_bytes(case.raw)
        case.selected['manifestPath'].write_bytes(previous_manifest)
        case.unchanged()
    case.events.clear()
    with pytest.raises(ValueError,match='HOLDER_STILL_LIVE'):
        case.execute(root_repair=True)
    assert not any(event[0] in ['apt','backend','activate','complete'] for event in case.events)
    assert case.selected['manifestPath'].read_bytes()==previous_manifest
    assert (case.record.read_bytes(),input_path.read_bytes())==original_bytes
    case.release_old();case.events.clear()
    case.execute(root_repair=True)
    output=capsys.readouterr().out
    assert 'RELAY_RESERVATION_RECOVERY=RUNTIME_PREPARED;operation='+operation_id in output
    assert ';helper='+case.helper_sha+';target='+case.selected['revision']+';deployment=pending' in output
    assert 'RELAY_DEPLOYMENT_RESULT=PASS' not in output and ('complete',) not in case.events
    assert (case.record.read_bytes(),input_path.read_bytes())==original_bytes
    paired=installed(case.selected['source'])
    assert paired['revision']==before['revision'] and paired['configRaw'].encode()==case.raw
    assert paired['manifest']['gitConfigReceipt']==case.receipt
    assert 'maintenance' not in case.store.read()
    assert case.events.index(('pool','drain',True))<case.events.index(('apt',))<case.events.index(('backend','stage'))
    assert case.events.index(('backend','apply'))<case.events.index(('activate',))<case.events.index(('runtime-verify',))
    assert case.events.index(('runtime-verify',))<case.events.index(('pool','recover-reservation',True))
    assert {key:row['labels'] for key,row in case.github.values.items()}==case.labels
    assert case.host.local==case.ids and len(case.host.services)==6
    case.events.clear();case.execute()
    assert 'RELAY_DEPLOYMENT_RESULT=PASS' in capsys.readouterr().out
    assert not case.record.exists() and not input_path.exists() and 'maintenance' not in case.store.read()
    assert case.events.index(('pool','resume',False))<case.events.index(('complete',))
    assert case.proofs[-1]!=old and case.proofs[-1]['primary']['jobId']//1000==731
    assert len(case.proofs[-1])==6
    assert installed(case.selected['source'])['revision']==before['revision']
    assert case.host.local==case.ids and {key:row['labels'] for key,row in case.github.values.items()}==case.labels
