"""Archived Repair evidence retains active/inactive App Server and runner intent."""
import copy
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys

import pytest
import yaml

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import config
import managed_pool
import native_maintenance as maintenance
import native_operation as operation
from test_native_operation import OWNER_UID, record, desired


def contour(record,monkeypatch,*,production=False,standard=True,proxy=None,proxy_configured=True,legacy_managed=True):
    units={'example-app-server.service':{'active':standard,'enabled':False},
        'example-app-server-control.socket':{'active':standard,'enabled':False}}
    if legacy_managed:
        units['example-runner.service']={'active':production,'enabled':False}
    if proxy is not None:
        units['example-owner-app-server-proxy.socket']=dict(proxy)
    original=desired()
    failed=operation.begin(record,'a'*40,'b'*40,units,
        config_digest=original['receipt']['config_sha256'],previous_config=json.dumps(
            {'environment':{'ownerAppServerProxy':proxy_configured}}),
        desired_inputs=original,owner_uid=OWNER_UID)
    corrected=desired(target='c'*40)
    value=operation.begin_repair(record,failed['operationId'],'c'*40,
        corrected['receipt']['config_sha256'],corrected,owner_uid=OWNER_UID)
    operation.complete(record,value,owner_uid=OWNER_UID)
    assert not record.exists()
    archived=operation.read(operation.repair_archive_path(record,value),owner_uid=OWNER_UID)
    values={'relay_production_runner_user':'production-user','relay_github_repository':'example/project',
        'relay_production_runner_registration_group':'production-group','relay_production_runner_name':'production-runner',
        'relay_state_root':'/var/lib/example','relay_runner_labels':['production-label']}
    monkeypatch.setattr(config,'compile_inputs',lambda _:values)
    states={unit:{'LoadState':'loaded','ActiveState':'active' if intent['active'] else 'inactive',
        'MainPID':'1234' if intent['active'] and unit.endswith('.service') else '0',
        'ControlPID':'0','UnitFileState':'disabled','User':'production-user','Group':'production-user',
        'ControlGroup':'/system.slice/'+unit} for unit,intent in units.items()}
    monkeypatch.setattr(maintenance,'service',lambda unit:copy.deepcopy(states[unit]))
    context={'install':Path('/opt/example'),'revision':'c'*40,
             'config':{'environment':{'namespace':'example','ownerAppServerProxy':proxy is not None,
                'runner':{'user':'production-user','group':'production-group',
                          'name':'production-runner','labels':['production-label']}}},
             'manifest':{'nativeServices':{'productionRunner':'example-runner.service'} if legacy_managed else {}}}
    return context,archived,states


def test_stopped_previous_active_standard_cannot_get_new_success_from_archive(record,monkeypatch):
    context,value,states=contour(record,monkeypatch)
    states['example-app-server.service'].update(ActiveState='inactive',MainPID='0')
    with pytest.raises(ValueError,match='PRESERVED_ACTIVE_SERVICE_UNPROVEN'):
        maintenance.verify_preserved_services(context,value)
    assert not record.exists()  # No synthetic pending record is manufactured.


def test_intentionally_inactive_standard_and_unregistered_production_stay_inactive(record,monkeypatch):
    context,value,_=contour(record,monkeypatch,standard=False)
    monkeypatch.setattr(managed_pool,'Host',lambda *_:pytest.fail('inactive Production needs no registration or activation'))
    assert maintenance.verify_preserved_services(context,value)=={
        'production':'preserved-inactive','serviceIntent':'verified'}


def test_ordinary_schema_two_and_repair_schema_three_keep_separate_authority(record,monkeypatch):
    context,repair,_=contour(record,monkeypatch,standard=False)
    ordinary=json.loads(repair['repair']['failedRecordRaw'])
    ordinary_context={**context,'revision':ordinary['target_head']}
    assert maintenance.verify_ordinary_services(ordinary_context,ordinary)=={
        'production':'preserved-inactive','serviceIntent':'verified'}
    with pytest.raises(ValueError,match='REPAIR_SERVICE_INTENT_BINDING_UNPROVEN'):
        maintenance.verify_preserved_services(ordinary_context,ordinary)
    with pytest.raises(ValueError,match='ORDINARY_SERVICE_INTENT_BINDING_UNPROVEN'):
        maintenance.verify_ordinary_services(context,repair)
    # Neither readback fabricates another pending record.
    assert not record.exists()


@pytest.mark.parametrize('fault',[None,'stopped','wrong-user','unregistered','offline','foreign-registration'])
def test_preserved_active_production_needs_actual_service_identity_registration_and_readiness(record,monkeypatch,fault):
    context,value,states=contour(record,monkeypatch,production=True)
    if fault=='stopped':states['example-runner.service'].update(ActiveState='inactive',MainPID='0')
    elif fault=='wrong-user':states['example-runner.service']['User']='other-user'
    class Host:
        def __init__(self,contract):
            assert contract=={'runnerUser':'production-user','organization':'example','group':'production-group'}
        def registration(self,member):
            assert member=={'root':'/opt/example/runner','name':'production-runner',
                'state':'/var/lib/example/runner','service':'example-runner.service'}
            return None if fault=='unregistered' else 7
    monkeypatch.setattr(managed_pool,'Host',Host)
    remote=[{'id':8 if fault=='foreign-registration' else 7,'name':'production-runner',
        'status':'offline' if fault=='offline' else 'online','labels':[{'name':'production-label'}]}]
    if fault:
        with pytest.raises(ValueError):maintenance.verify_preserved_services(context,value,remote_runners=remote)
    else:
        assert maintenance.verify_preserved_services(context,value,remote_runners=remote)=={
            'production':'verified-active','serviceIntent':'verified'}


def test_archive_readback_rejects_lost_socket_enablement_or_unexpected_activation(record,monkeypatch):
    context,value,states=contour(record,monkeypatch,standard=False)
    states['example-app-server-control.socket']['UnitFileState']='enabled'
    with pytest.raises(ValueError,match='PRESERVED_ENABLEMENT_CHANGED'):
        maintenance.verify_preserved_services(context,value)
    states['example-app-server-control.socket'].update(UnitFileState='disabled',ActiveState='active')
    with pytest.raises(ValueError,match='PRESERVED_INACTIVE_SERVICE_CHANGED'):
        maintenance.verify_preserved_services(context,value)


def test_restarted_production_can_become_online_without_another_restart(record,monkeypatch):
    context,value,_=contour(record,monkeypatch,production=True)
    class Host:
        def __init__(self,*_):pass
        def registration(self,*_):return 7
    monkeypatch.setattr(managed_pool,'Host',Host)
    monkeypatch.setattr(maintenance,'command',lambda *_a,**_k:pytest.fail('readiness must not restart'))
    clock=[0];reads=[]
    def remote():
        reads.append(clock[0])
        return [{'id':7,'name':'production-runner','status':'online' if clock[0]>=2 else 'offline',
                 'labels':[{'name':'production-label'}]}]
    result=maintenance.wait_preserved_services(context,value,remote,timeout=3,
        now=lambda:clock[0],wait=lambda delay:clock.__setitem__(0,clock[0]+delay))
    assert result['production']=='verified-active' and reads==[0,1,2]


@pytest.mark.parametrize('configured,active,enabled',[(True,False,False),(True,True,False),
                                                    (True,True,True),(False,False,False)])
def test_actual_owner_proxy_role_and_archive_verifier_share_original_intent(record,monkeypatch,configured,active,enabled):
    """Real Ansible role/files/socket; only group qualification/systemd modeled.

    No host account or unit changes. The installed qualifier supplies real Unix
    identity/systemd proof; this couples the source role's lifecycle parameters
    to the same retained-intent verifier, including first provision.
    """
    if os.geteuid()!=0 or not shutil.which('ansible-playbook'):
        pytest.skip('root protected role/file/socket metadata and Ansible required')
    context,value,states=contour(record,monkeypatch,standard=False,
        proxy={'active':active,'enabled':enabled},proxy_configured=configured)
    intended=maintenance.desired_service_intent(value,context['config'])['example-owner-app-server-proxy.socket']
    root=record.parent/'role-proof';root.mkdir()
    role=root/'roles/relay_codex_runtime'
    source=Path(__file__).resolve().parents[1]/'ansible/roles/relay_codex_runtime'
    shutil.copytree(source,role)
    directory=root/'units';directory.mkdir()
    endpoint=root/'upstream.sock'
    listener=socket.socket(socket.AF_UNIX);listener.bind(str(endpoint));endpoint.chmod(0o600)
    state=root/'systemd.json';state.write_text(json.dumps({'active':active,'enabled':enabled}))
    recorder=root/'systemd.py'
    recorder.write_text('import json,sys\nfrom pathlib import Path\n'
        'path=Path(sys.argv[1]);value=json.loads(path.read_text())\n'
        'value["active"]=sys.argv[3] in ["started","restarted"]\n'
        'value["enabled"]=sys.argv[2].lower()=="true"\n'
        'path.write_text(json.dumps(value))\n')
    tasks_path=role/'tasks/owner-app-server-proxy.yml'
    tasks=yaml.safe_load(tasks_path.read_text())
    def adapt(rows):
        for task in rows:
            if task['name'].startswith('Check that the selected General Runner group'):
                task.pop('ansible.builtin.command');task['ansible.builtin.debug']={'msg':'qualified synthetic identity boundary'}
            if 'ansible.builtin.systemd' in task:
                spec=task.pop('ansible.builtin.systemd')
                task['ansible.builtin.command']={'argv':['/usr/bin/python3',str(recorder),str(state),
                    str(spec.get('enabled',False)),spec.get('state','stopped')]}
            if 'block' in task:adapt(task['block'])
    adapt(tasks)
    tasks_path.write_text(yaml.safe_dump(tasks,sort_keys=False).replace('/etc/systemd/system/',str(directory)+'/')
        .replace('/root/.codex/app-server-control/app-server-control.sock',str(endpoint)))
    play=root/'role.yml'
    play.write_text(yaml.safe_dump([{'hosts':'localhost','connection':'local','gather_facts':False,
        'vars':{'relay_namespace':'example','relay_general_runner_user':'qualified-fixture-general',
            'ansible_python_interpreter':'/usr/bin/python3',
            'relay_owner_app_server_proxy_socket':str(root/'public-proxy.sock'),
            'relay_owner_app_server_proxy_manage':True,
            'relay_owner_app_server_proxy_active_intent':intended['active'],
            'relay_owner_app_server_proxy_enabled_intent':intended['enabled']},
        'tasks':[{'ansible.builtin.include_role':{'name':'relay_codex_runtime','tasks_from':'owner-app-server-proxy'}}]}]))
    try:
        result=subprocess.run(['ansible-playbook','-i','localhost,',str(play)],capture_output=True,text=True,timeout=60,
            env={**os.environ,'ANSIBLE_ROLES_PATH':str(root/'roles'),'ANSIBLE_NOCOLOR':'1'})
        assert result.returncode==0,result.stdout+result.stderr
        observed=json.loads(state.read_text())
        assert observed==intended
        unit='example-owner-app-server-proxy.socket'
        states[unit].update(ActiveState='active' if observed['active'] else 'inactive',
            UnitFileState='enabled' if observed['enabled'] else 'disabled')
        assert maintenance.verify_preserved_services(context,value)['production']=='preserved-inactive'
    finally:listener.close()
