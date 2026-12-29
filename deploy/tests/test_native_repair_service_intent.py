"""Archived Repair evidence retains active/inactive App Server and runner intent."""
import copy
import hashlib
from pathlib import Path
import sys

import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import config
import managed_pool
import native_maintenance as maintenance
import native_operation as operation
from test_native_operation import OWNER_UID, record, desired


def contour(record,monkeypatch,*,production=False,standard=True):
    units={'example-runner.service':{'active':production,'enabled':False},
        'example-app-server.service':{'active':standard,'enabled':False},
        'example-app-server-control.socket':{'active':standard,'enabled':False}}
    original=desired()
    failed=operation.begin(record,'a'*40,'b'*40,units,
        config_digest=original['receipt']['config_sha256'],previous_config='{"previous":true}',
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
    context={'install':Path('/opt/example'),'revision':'c'*40,'config':{},
             'manifest':{'nativeServices':{'productionRunner':'example-runner.service'}}}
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
