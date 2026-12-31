"""Historical service ownership is checked before any stop or withdrawal."""
from pathlib import Path
import subprocess
import sys
import pytest
sys.path.insert(0,str(Path(__file__).parents[1]))
import native_transition as transition

BASELINE='e75fe9a1bee20cdac82d573949ad0d89afbb4c42'
TEMPLATE='deploy/ansible/roles/relay_controller/templates/relay-manual-outcome.socket.j2'


@pytest.fixture
def legacy_scratch(monkeypatch, tmp_path):
    import os
    if os.geteuid() != 0:
        # These parser/argv unit fixtures mock root protection separately.
        # Ordinary CI cannot allocate /run; root qualification keeps real /run.
        allocate = transition.tempfile.TemporaryDirectory
        def private_scratch(*args, **kwargs):
            assert kwargs['dir'] == '/run'
            return allocate(*args, **{**kwargs, 'dir': tmp_path})
        monkeypatch.setattr(transition.tempfile, 'TemporaryDirectory', private_scratch)


@pytest.fixture
def original(tmp_path):
    import hashlib,json
    fixture=Path(__file__).parent/'fixtures/historical-e75'
    metadata=json.loads((fixture/'PROVENANCE.json').read_text())
    raw=(fixture/'relay-manual-outcome.socket.j2').read_bytes()
    assert metadata['revision']==BASELINE
    assert metadata['files']['relay-manual-outcome.socket.j2']=={'sourcePath':TEMPLATE,'sha256':hashlib.sha256(raw).hexdigest()}
    source=tmp_path/'original-source';path=source/TEMPLATE;path.parent.mkdir(parents=True);path.write_bytes(raw)
    context={'install':Path('/opt/fixture'),'source':source,'config':{'environment':{'reviewerUser':'fixture-reviewer'},'consumer':{'paths':{'claimRoot':'/var/lib/fixture/writer-claims'}}}}
    service_name='relay-manual-outcome@.service.j2'
    service=(fixture/service_name).read_bytes()
    assert metadata['files'][service_name]['sha256']==hashlib.sha256(service).hexdigest()
    (source/'deploy/ansible/roles/relay_controller/templates'/service_name).write_bytes(service)
    rendered=raw.decode().replace('{{ relay_namespace }}','fixture').replace('{{ relay_reviewer_group }}','fixture-reviewer')
    return context,rendered


def test_genuine_historical_manual_socket_without_opt_marker_is_owned(original):
    context,rendered=original
    assert '/opt/fixture' not in rendered
    assert transition.legacy_unit_owned(context,'fixture-relay-manual-outcome.socket',rendered)


@pytest.mark.parametrize('fault',['socket','group','extra-directive','comment-only','other-unit'])
def test_foreign_manual_socket_cannot_be_adopted_for_withdrawal(original,fault):
    context,rendered=original
    unit='fixture-relay-manual-outcome.socket'
    if fault=='socket':rendered=rendered.replace('/run/fixture-manual-outcome.sock','/run/foreign.sock')
    elif fault=='group':rendered=rendered.replace('SocketGroup=fixture-reviewer','SocketGroup=foreign')
    elif fault=='extra-directive':rendered+='\nService=foreign.service\n'
    elif fault=='comment-only':rendered='# /opt/fixture\n[Socket]\nListenStream=/run/foreign.sock\n'
    else:unit='foreign-relay-manual-outcome.socket'
    assert not transition.legacy_unit_owned(context,unit,rendered)


def test_original_settings_and_successful_reserved_history_remain_available(tmp_path):
    import hashlib,json,os,sqlite3,tempfile
    if os.getuid()!=0:pytest.skip('root protected migration archive')
    with tempfile.TemporaryDirectory(prefix='legacy-settings-',dir='/run') as directory:
        root=Path(directory)
        config=root/'etc/fixture';config.mkdir(parents=True)
        (root/'etc/systemd/system').mkdir(parents=True)
        (config/'consumer.json').write_text('{"original":"installation binding"}')
        (config/'reviewer-mcp.json').write_text('{"original":"protected runtime"}')
        for path in config.iterdir():path.chmod(0o600)
        database=root/'var/lib/fixture/reviewer/reviewer-relay.sqlite3';database.parent.mkdir(parents=True)
        with sqlite3.connect(database) as connection:
            connection.execute('CREATE TABLE operations(operation_id TEXT,status TEXT)')
            connection.execute('INSERT INTO operations VALUES (?,?)',('successful-replay-reservation','RESERVED'))
        before=hashlib.sha256(database.read_bytes()).hexdigest()
        context={'revision':BASELINE,'manifest':{'gitTree':'b'*40},'install':Path('/opt/fixture'),
                 'source':Path('/opt/fixture/releases')/BASELINE/'reviewed-source','config':{'environment':{}}}
        transition.archive_legacy_settings(context,root=root)
        archive=transition.retirement_root(context,root)
        assert (archive/'files/config/consumer.json').read_bytes()==(config/'consumer.json').read_bytes()
        assert (archive/'files/config/reviewer-mcp.json').read_bytes()==(config/'reviewer-mcp.json').read_bytes()
        # Ordinary successful RESERVED history neither becomes a live counter
        # nor gets rewritten by this migration. Original recovery inputs remain.
        assert hashlib.sha256(database.read_bytes()).hexdigest()==before
        (config/'consumer.json').unlink();(config/'reviewer-mcp.json').unlink()
        transition.archive_legacy_settings(context,root=root)
        assert hashlib.sha256(database.read_bytes()).hexdigest()==before
        manifest=json.loads((archive/'manifest.json').read_text())
        assert manifest['publicationCompletion']=='not-inferred-from-containment'


def test_a_live_original_manual_publication_is_held_without_killing_it(monkeypatch):
    from types import SimpleNamespace
    calls=[]
    context={'install':Path('/opt/fixture')}
    def command(argv,**options):
        calls.append(argv)
        return SimpleNamespace(stdout=b'fixture-relay-manual-outcome@1.service loaded active running original publication\n')
    monkeypatch.setattr(transition.maintenance,'command',command)
    monkeypatch.setattr(transition.maintenance,'service',lambda unit:{'ActiveState':'active','MainPID':'123','ControlPID':'0'})
    with pytest.raises(ValueError,match='LEGACY_PUBLICATION_PROCESS_UNSETTLED'):
        transition.manual_publication_processes_stopped(context)
    assert len(calls)==1 and 'list-units' in calls[0]


def test_systemd_template_definition_is_owned_without_invalid_process_query(monkeypatch, original):
    from types import SimpleNamespace
    context, _ = original
    context['config']['environment']['instance'] = {}
    context['manifest'] = {}
    template = 'fixture-relay-manual-outcome@.service'
    raw = (context['source']/'deploy/ansible/roles/relay_controller/templates/relay-manual-outcome@.service.j2').read_text().replace('{{ relay_install_root }}','/opt/fixture').replace('{{ relay_writer_claim_root }}','/var/lib/fixture/writer-claims')
    monkeypatch.setattr(transition, 'legacy_unit_owned', lambda c,u,text: u==template and text==raw)
    class UnitPath:
        def __init__(self, path): self.path = str(path)
        def __truediv__(self, name): return UnitPath(self.path + '/' + name)
        def exists(self): return self.path.endswith('/' + template)
        def read_text(self): return raw
    monkeypatch.setattr(transition, 'Path', UnitPath)
    monkeypatch.setattr(transition.operation, 'protected', lambda _: None)
    monkeypatch.setattr(transition.maintenance, 'command', lambda *_a, **_k: pytest.fail('template is not a process'))
    transition.preserve_stop_boundary(context)


@pytest.mark.parametrize('fault',[None,'foreign-exec','foreign-claim','comment-only'])
def test_only_exact_original_manual_template_can_be_withdrawn(original,fault):
    context,_=original
    raw=(context['source']/'deploy/ansible/roles/relay_controller/templates/relay-manual-outcome@.service.j2').read_text().replace('{{ relay_install_root }}','/opt/fixture').replace('{{ relay_writer_claim_root }}','/var/lib/fixture/writer-claims')
    if fault=='foreign-exec':raw=raw.replace('ExecStart=/opt/fixture/relay-manual-outcome-writer','ExecStart=/opt/foreign/worker')
    elif fault=='foreign-claim':raw=raw.replace('ReadWritePaths=/var/lib/fixture/writer-claims','ReadWritePaths=/var/lib/foreign')
    elif fault=='comment-only':raw='# /opt/fixture\n[Service]\nExecStart=/opt/foreign/worker\n'
    assert transition.legacy_unit_owned(context,'fixture-relay-manual-outcome@.service',raw) is (fault is None)


@pytest.mark.parametrize('action',['status','quiesce','drain'])
def test_frozen_original_reader_preserves_original_writer_lock_selection(monkeypatch, tmp_path, action, legacy_scratch):
    import json
    from types import SimpleNamespace
    original=tmp_path/'original-source';original.mkdir()
    archive=tmp_path/'archive';consumer=archive/'files/config/consumer.json';consumer.parent.mkdir(parents=True)
    consumer.write_text(json.dumps({'repository':'example/project','paths':{'claimRoot':'/var/lib/fixture/writer-claims'}}))
    context={'source':original,'install':Path('/opt/fixture'),'config':{'environment':{}}}
    monkeypatch.setattr(transition,'retirement_root',lambda _:archive)
    checked=[];monkeypatch.setattr(transition.operation,'protected',lambda p:checked.append(str(p)))
    calls=[]
    def run(argv,**options):
        calls.append(argv)
        assert json.loads(Path(options['env']['RELAY_CONSUMER_CONFIG']).read_text())['repository']=='example/project'
        return SimpleNamespace(returncode=0,stdout=b'{"phase":"drained"}')
    monkeypatch.setattr(transition.subprocess,'run',run)
    assert transition.legacy_call(context,action)=={'phase':'drained'}
    frozen=['/usr/bin/node',str(original/'controller/src/admission-cli.mjs'),action]
    if action=='drain':assert calls==[frozen]
    else:
        lock='/var/lib/fixture/writer-claims/publication-v2.lock'
        assert calls==[['/usr/bin/flock','-w','180',lock,*frozen]] and lock in checked


@pytest.mark.parametrize('duplicate',[b'"repository":"example/project","repository":"example/project"',b'"repository":"example/project","\\u0072epository":"example/project"'])
def test_frozen_consumer_bytes_reach_original_parser_without_reserialization(monkeypatch, tmp_path, duplicate, legacy_scratch):
    from types import SimpleNamespace
    archive=tmp_path/'archive';path=archive/'files/config/consumer.json';path.parent.mkdir(parents=True)
    raw=b'{ '+duplicate+b',"paths":{"claimRoot":"/var/lib/fixture/writer-claims"} }\n';path.write_bytes(raw)
    monkeypatch.setattr(transition,'retirement_root',lambda _:archive)
    monkeypatch.setattr(transition.operation,'protected',lambda _:None)
    def reject_original(argv,**options):
        assert Path(options['env']['RELAY_CONSUMER_CONFIG']).read_bytes()==raw
        return SimpleNamespace(returncode=1,stdout=b'')
    monkeypatch.setattr(transition.subprocess,'run',reject_original)
    context={'source':tmp_path,'install':Path('/opt/fixture'),'config':{'environment':{}}}
    with pytest.raises(ValueError,match='LEGACY_SETTLEMENT_UNPROVEN'):
        transition.legacy_call(context,'status')


def test_private_original_view_preserves_canonical_context_without_parent_effects(tmp_path):
    import json,os,shutil
    if os.geteuid()!=0 or not shutil.which('unshare'):
        pytest.skip('root Linux private mount proof')
    etc=tmp_path/'private-etc';home=etc/'fixture';home.mkdir(parents=True)
    canonical='/etc/fixture/consumer.json';parent_raw=b'{"consumer":"native"}\n';original_raw=b'{"consumer":"original"}\n'
    (home/'consumer.json').write_bytes(parent_raw)
    (home/'serial-pool-compat-v1.json').write_text('{"originalReceipt":"preserved"}\n')
    original=tmp_path/'original.json';original.write_bytes(original_raw);original.chmod(0o644)
    record=tmp_path/'operation.json';record.write_bytes(b'{"operationId":"unchanged-original-uuid"}\n')
    probe=r'''
import errno,json,sys
from pathlib import Path
canonical,record=sys.argv[1:3]
p=Path(canonical)
assert p.read_bytes()==b'{"consumer":"original"}\n'
assert p.stat().st_mode&0o777==0o644
assert json.loads(p.with_name('serial-pool-compat-v1.json').read_text())=={'originalReceipt':'preserved'}
try:p.write_text('must not change any original/parent config')
except OSError as e:assert e.errno==errno.EROFS
else:raise AssertionError('original view writable')
assert Path(record).read_bytes()==b'{"operationId":"unchanged-original-uuid"}\n'
print('PRIVATE_ORIGINAL_CONTEXT_VERIFIED')
'''
    inner=transition.original_consumer_view(original,canonical,['/usr/bin/python3','-I','-c',probe,canonical,str(record)])
    outer=r'''
import json,subprocess,sys
from pathlib import Path
etc,canonical,record,argv=sys.argv[1:]
subprocess.run(['/usr/bin/mount','--bind',etc,'/etc'],check=True,capture_output=True)
p=Path(canonical);before=p.read_bytes();state=Path(record).read_bytes()
r=subprocess.run(json.loads(argv),check=True,capture_output=True,text=True)
assert r.stdout=='PRIVATE_ORIGINAL_CONTEXT_VERIFIED\n'
assert p.read_bytes()==before==b'{"consumer":"native"}\n' and Path(record).read_bytes()==state
print('PARENT_CONFIG_AND_ORIGINAL_OPERATION_UNCHANGED')
'''
    result=subprocess.run(['/usr/bin/unshare','--mount','--propagation','private','--','/usr/bin/python3','-I','-c',outer,
        str(etc),canonical,str(record),json.dumps(inner)],capture_output=True,text=True,timeout=30)
    assert result.returncode==0,result.stderr
    assert result.stdout=='PARENT_CONFIG_AND_ORIGINAL_OPERATION_UNCHANGED\n'
    assert (home/'consumer.json').read_bytes()==parent_raw and original.read_bytes()==original_raw


@pytest.mark.parametrize('fault',['missing','changed'])
def test_known_archived_serial_receipt_cannot_disappear_or_change_silently(monkeypatch, tmp_path, legacy_scratch, fault):
    import json
    archive=tmp_path/'archive';folder=archive/'files/config';folder.mkdir(parents=True)
    (folder/'consumer.json').write_text(json.dumps({'repository':'example/project','paths':{'claimRoot':'/var/lib/fixture/writer-claims'}}))
    (folder/'serial-pool-compat-v1.json').write_bytes(b'{"original":"sealed receipt"}\n')
    etc=tmp_path/'etc';settings=etc/'fixture';settings.mkdir(parents=True)
    current=settings/'consumer.json';current.write_bytes(b'{"native":"current consumer"}\n');before=current.read_bytes()
    if fault=='changed':(settings/'serial-pool-compat-v1.json').write_bytes(b'{"foreign":"changed receipt"}\n')
    real_path=Path
    monkeypatch.setattr(transition,'Path',lambda *args:etc if args==('/etc',) else real_path(*args))
    monkeypatch.setattr(transition,'retirement_root',lambda _:archive)
    monkeypatch.setattr(transition.operation,'protected',lambda _:None)
    class LocalFiles:
        def read(self,name):return real_path(name).read_bytes()
    monkeypatch.setattr(transition.maintenance,'ProtectedFiles',LocalFiles)
    monkeypatch.setattr(transition.subprocess,'run',lambda *_a,**_k:pytest.fail('cannot silently select another old gate'))
    context={'source':tmp_path,'install':real_path('/opt/fixture'),'config':{'environment':{}}}
    with pytest.raises(FileNotFoundError if fault=='missing' else ValueError,
                       match=None if fault=='missing' else 'LEGACY_SERIAL_RECEIPT_CHANGED'):
        transition.legacy_call(context,'status')
    assert current.read_bytes()==before


@pytest.mark.parametrize('mode',[0o640,0o644])
def test_failed_ingress_withdrawal_restores_original_metadata_under_owner_umask(monkeypatch, tmp_path, mode):
    import os
    config=tmp_path/'conf';config.mkdir()
    fragment=config/'fixture.conf';raw=b'server {\n    server_name fixture.example.invalid;\n}\n';fragment.write_bytes(raw);fragment.chmod(mode)
    foreign=config/'foreign.conf';foreign.write_bytes(b'foreign shared service configuration\n')
    source=tmp_path/'source';template=source/'deploy/ansible/roles/relay_nginx/templates/codex-relay.conf.j2'
    template.parent.mkdir(parents=True);template.write_text('server {\n    server_name {{ relay_nginx_server_name }};\n}\n')
    real_path=Path;monkeypatch.setattr(transition,'Path',lambda *args:config if args==('/etc/nginx/conf.d',) else real_path(*args))
    monkeypatch.setattr(transition.operation,'protected',lambda _:None)
    calls=[]
    def command(argv,**kwargs):
        calls.append(argv)
        if len(calls)==1:raise ValueError('fixture-nginx-check-failed')
    monkeypatch.setattr(transition.maintenance,'command',command)
    context={'install':real_path('/opt/fixture'),'source':source,'config':{'environment':{'ingress':{
        'ownershipRoot':str(tmp_path/'shared'),'serverName':'fixture.example.invalid'}}}}
    before=fragment.stat();previous=os.umask(0o077)
    try:
        with pytest.raises(ValueError,match='fixture-nginx-check-failed'):transition.retire_ingress(context)
    finally:os.umask(previous)
    after=fragment.stat()
    assert fragment.read_bytes()==raw and (after.st_uid,after.st_gid,after.st_mode)==(before.st_uid,before.st_gid,before.st_mode)
    assert foreign.read_bytes()==b'foreign shared service configuration\n'
    assert calls==[['/usr/sbin/nginx','-t'],['/usr/sbin/nginx','-t'],['/usr/bin/systemctl','reload','nginx.service']]


@pytest.fixture
def ingress_completion(monkeypatch, tmp_path):
    import hashlib,json
    from types import SimpleNamespace
    fixture=Path(__file__).parent/'fixtures/historical-e75'
    metadata=json.loads((fixture/'PROVENANCE.json').read_text())
    source=tmp_path/'original-source'
    templates={}
    for role,name in [('relay_docker_nginx','codex-relay-docker.conf.j2'),('relay_nginx','codex-relay.conf.j2')]:
        raw=(fixture/name).read_bytes()
        assert metadata['revision']==BASELINE
        assert metadata['files'][name]=={'sourcePath':f'deploy/ansible/roles/{role}/templates/{name}',
                                        'sha256':hashlib.sha256(raw).hexdigest()}
        path=source/metadata['files'][name]['sourcePath'];path.parent.mkdir(parents=True);path.write_bytes(raw)
        templates[role]=raw.decode()
    historical=Path(transition.__file__).parent/'legacy-templates/codex-relay-docker-c0e0b5c.conf.j2'
    assert hashlib.sha256(historical.read_bytes()).hexdigest()=='2d2fd7096c561630d29421a3f885b5b3ca38d7662b04a8c621ad800712c0f030'
    templates['historical-docker']=historical.read_text()
    install=tmp_path/'opt/fixture';install.mkdir(parents=True)
    docker=tmp_path/'shared/nginx-conf/fixture.conf';docker.parent.mkdir(parents=True)
    system=tmp_path/'etc/nginx/conf.d/fixture.conf';system.parent.mkdir(parents=True)
    foreign=docker.with_name('foreign.conf');foreign.write_bytes(b'foreign shared ingress\n')
    record=tmp_path/'var/lib/fixture-production-operation.json';record.parent.mkdir(parents=True)
    payload={'config':{'environment':{'namespace':'fixture'}},'revision':'a'*40,'operationId':'fixture-operation'}
    pending={'operationId':payload['operationId'],'target_head':payload['revision']}
    record.write_text(json.dumps(pending)+'\n')
    context={'install':install,'source':source,'revision':BASELINE,'manifest':{'runtime':'legacy'},
             'config':{'environment':{'ingress':{'ownershipRoot':str(tmp_path/'shared'),
                 'serverName':'fixture.example.invalid'},'reviewerBind':{'container':'fixture-nginx'}}}}
    routes={name:tmp_path/name.lstrip('/') for name in [
        '/opt','/var/lib','/etc','/etc/systemd/system','/etc/sudoers.d','/etc/nginx/conf.d']}
    real_path=Path
    monkeypatch.setattr(transition,'Path',lambda *args:routes[args[0]] if len(args)==1 and args[0] in routes else real_path(*args))
    events=[]
    def read(path):
        assert path==record
        return json.loads(path.read_text())
    def complete(path,value):
        assert path==record and value==pending
        events.append('complete');path.unlink()
    def original(path,value):
        assert path==install and value==pending
        return context
    monkeypatch.setattr(transition.operation,'read',read)
    monkeypatch.setattr(transition.operation,'complete',complete)
    # Protected host ownership and installed/runtime verification have separate
    # real-filesystem suites. This fixture confines completion to private files.
    monkeypatch.setattr(transition.operation,'protected',lambda path:events.append(('protected',path)))
    monkeypatch.setattr(transition.maintenance,'installed',lambda path:context)
    monkeypatch.setattr(transition.maintenance,'verify',lambda value:events.append('verify'))
    monkeypatch.setattr(transition,'original_context',original)
    monkeypatch.setattr(transition,'preserve_stop_boundary',lambda value:events.append('stop-boundary'))
    monkeypatch.setattr(transition,'old_units',lambda value:[])
    monkeypatch.setattr(transition.maintenance,'command',lambda argv,**options:events.append(argv))
    def render(template):
        values={'relay_nginx_server_name':'fixture.example.invalid','relay_nginx_public_port':'443',
                'relay_nginx_client_verify_depth':'2'}
        import re
        return re.sub(r'{{(.*?)}}',lambda match:values.get(match[1].strip(),'fixture-value'),template)
    return SimpleNamespace(payload=payload,templates=templates,render=render,docker=docker,system=system,
                           foreign=foreign,record=record,events=events)


@pytest.mark.parametrize('shape',['historical-docker','relay_docker_nginx','relay_nginx'])
def test_completion_withdraws_only_known_ingress_shapes(ingress_completion,shape):
    case=ingress_completion
    docker=shape!='relay_nginx'
    fragment=case.docker if docker else case.system
    fragment.write_text(case.render(case.templates[shape]))
    assert transition.complete(case.payload)=={'status':'NATIVE_INSTALLATION_VERIFIED','revision':'a'*40}
    assert not fragment.exists() and not case.record.exists()
    assert case.foreign.read_bytes()==b'foreign shared ingress\n'
    check=(['/usr/bin/docker','exec','fixture-nginx','nginx','-t'] if docker else ['/usr/sbin/nginx','-t'])
    reload=(['/usr/bin/docker','exec','fixture-nginx','nginx','-s','reload'] if docker else
            ['/usr/bin/systemctl','reload','nginx.service'])
    assert case.events==['verify','stop-boundary',('protected',fragment),check,reload,
                         ['/usr/bin/systemctl','daemon-reload'],'verify','complete']


@pytest.mark.parametrize('fault',['extra-directive','changed-literal','unsafe-placeholder','server-name','system-location','protected-file'])
def test_completion_refuses_unproven_historical_ingress_without_removing_anything(monkeypatch,ingress_completion,fault):
    case=ingress_completion
    fragment=case.system if fault=='system-location' else case.docker
    raw=case.render(case.templates['historical-docker'])
    if fault=='extra-directive':raw+='include /foreign.conf;\n'
    elif fault=='changed-literal':raw=raw.replace('proxy_read_timeout 3600s;','proxy_read_timeout 3601s;')
    elif fault=='unsafe-placeholder':raw=raw.replace('listen 443 ssl;','listen 443; include /foreign.conf; # ssl;')
    elif fault=='server-name':raw=raw.replace('fixture.example.invalid','foreign.example.invalid')
    fragment.write_text(raw);before=fragment.stat();pending=case.record.read_bytes()
    if fault=='protected-file':
        def refuse(path):raise ValueError('NATIVE_OPERATION_PATH_UNSAFE')
        monkeypatch.setattr(transition.operation,'protected',refuse)
    diagnostic=('PATH_UNSAFE' if fault=='protected-file' else
                'INGRESS_NAMESPACE_UNPROVEN' if fault=='server-name' else 'INGRESS_SOURCE_SHAPE_CHANGED')
    with pytest.raises(ValueError,match=diagnostic):transition.complete(case.payload)
    assert fragment.read_text()==raw and transition.operation.stamp(fragment.stat())==transition.operation.stamp(before)
    assert case.record.read_bytes()==pending and case.foreign.read_bytes()==b'foreign shared ingress\n'
    assert not any(isinstance(event,list) or event=='complete' for event in case.events)


@pytest.mark.parametrize('failure',['check','reload'])
def test_completion_restores_historical_docker_ingress_after_nginx_failure(monkeypatch,ingress_completion,failure):
    case=ingress_completion
    raw=case.render(case.templates['historical-docker']).encode();case.docker.write_bytes(raw);case.docker.chmod(0o640)
    before=case.docker.stat();pending=case.record.read_bytes();commands=[]
    def command(argv,**options):
        assert not case.docker.exists() if len(commands)<(1 if failure=='check' else 2) else case.docker.read_bytes()==raw
        commands.append(argv)
        if len(commands)==(1 if failure=='check' else 2):raise ValueError('fixture-nginx-failure')
    monkeypatch.setattr(transition.maintenance,'command',command)
    with pytest.raises(ValueError,match='fixture-nginx-failure'):transition.complete(case.payload)
    after=case.docker.stat()
    assert case.docker.read_bytes()==raw and (after.st_uid,after.st_gid,after.st_mode)==(before.st_uid,before.st_gid,before.st_mode)
    assert case.record.read_bytes()==pending and case.foreign.read_bytes()==b'foreign shared ingress\n'
    check=['/usr/bin/docker','exec','fixture-nginx','nginx','-t']
    reload=['/usr/bin/docker','exec','fixture-nginx','nginx','-s','reload']
    assert commands==([check] if failure=='check' else [check,reload])+[check,reload]
    assert 'complete' not in case.events
