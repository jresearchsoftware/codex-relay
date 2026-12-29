"""First General creation is a retained disposition, never inferred on replay."""
import copy
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import config
import managed_pool as pool
import native_installation as installation
import native_operation as operation
import native_repair as repair
from test_native_operation import OWNER_UID, record, begin_inputs
from test_native_repair_operation import correction

ROOT=Path(__file__).resolve().parents[2]


@pytest.fixture
def first_pool(monkeypatch):
    value=config.loads((ROOT/'deploy/example.json').read_text(),ROOT)
    contract=pool.pool_contract(value)
    previous={member['service']:{'active':False,'enabled':False} for member in contract['members']}
    binding=SimpleNamespace(config=value,source=ROOT,original={'schemaVersion':'2','previousActive':previous},
                            pool_provision=None)
    selection={'state':None,'fault':None,'remote':[]}
    class Host:
        def service(self,*_):return {}
        def registration_metadata_present(self,*_):return selection['fault']=='local'
        def removal_stopped(self,*_):return selection['fault']!='process'
    host=Host()
    def plan(actual,template,**options):
        assert actual==contract and 'ExecStart=' in template and options['service_probe']==host.service
        if selection['fault']=='ownership':raise pool.PoolError('ownership conflict')
        return {'status':'PASS'}
    monkeypatch.setattr(pool,'installation_plan',plan)
    # This unit isolates the observer and owner-plan boundary. Protected helper
    # ancestry is proved separately by Binding and the installed qualifier;
    # an ordinary contributor's source checkout is not a root installation.
    import source_verification
    def selected_template(path,**options):
        assert path==ROOT/'deploy/ansible/roles/relay_runner/templates/relay-managed-pool.service.j2'
        assert options=={'boundary':ROOT}
        return path.read_bytes(),None
    monkeypatch.setattr(source_verification,'protected_read',selected_template)
    state=SimpleNamespace(read=lambda:selection['state'])
    github=SimpleNamespace(runners=lambda:selection['remote'])
    return binding,contract,state,host,github,selection


def test_positive_absence_records_exact_contract_before_first_creation(first_pool):
    binding,contract,state,host,github,_=first_pool
    repair.observe_pool_provision(binding,contract,state,host,github)
    assert binding.pool_provision=={'kind':'absent-general-pool-v1','binding':pool.binding(contract),
        'desiredCapacity':contract['desiredCapacity'],'ownerRepository':contract['repository']}


@pytest.mark.parametrize('fault',['local','remote','remote-beyond-capacity','process','ownership','original-active'])
def test_missing_pool_file_alone_never_authorizes_first_creation(first_pool,fault):
    binding,contract,state,host,github,selection=first_pool
    selection['fault']=fault
    if fault=='remote':selection['remote']=[{'name':contract['members'][0]['name']}]
    if fault=='remote-beyond-capacity':
        assert len(contract['members'])>contract['desiredCapacity']
        selection['remote']=[{'name':contract['members'][contract['desiredCapacity']]['name']}]
    if fault=='original-active':binding.original['previousActive'][contract['members'][0]['service']]['active']=True
    with pytest.raises((ValueError,pool.PoolError)):
        repair.observe_pool_provision(binding,contract,state,host,github)
    assert binding.pool_provision is None


@pytest.mark.parametrize('retained',[False,True])
def test_existing_or_interrupted_pool_never_recomputes_creation_origin(first_pool,retained):
    binding,contract,state,host,github,selection=first_pool
    if retained:
        binding.original['schemaVersion']='3'
    else:
        selection['state']={'members':{}}
    selection['fault']='ownership'
    repair.observe_pool_provision(binding,contract,state,host,github)
    assert binding.pool_provision is None


def test_atomic_record_retains_creation_disposition_across_further_correction(record):
    failed=begin_inputs(record)
    data=correction()
    proof={'kind':'absent-general-pool-v1','binding':{'synthetic':'unit-record-only'},
           'desiredCapacity':2,'ownerRepository':'example/project'}
    first=operation.begin_repair(record,failed['operationId'],data['receipt']['product_sha'],
        data['receipt']['config_sha256'],data,owner_uid=OWNER_UID,pool_provision=proof)
    before=json.loads(first['repair']['failedRecordRaw'])
    assert before==failed and first['repair']['poolProvision']==proof
    data=correction(target='c'*40)
    second=operation.begin_repair(record,first['operationId'],data['receipt']['product_sha'],
        data['receipt']['config_sha256'],data,owner_uid=OWNER_UID)
    assert second['repair']['poolProvision']==proof
    changed=copy.deepcopy(second)
    changed['repair']['poolProvision']['desiredCapacity']=3
    with pytest.raises(ValueError,match='POOL_PROVISION_CHANGED'):
        operation.validate(changed)
    operation.complete(record,second,owner_uid=OWNER_UID)
    assert operation.read(operation.repair_archive_path(record,second),owner_uid=OWNER_UID)==second


@pytest.mark.parametrize('change',['none','missing-recap','changed','unreachable','failed','rescued','ignored','two-hosts'])
def test_backend_skip_needs_complete_zero_change_owning_preview(change):
    recap='PLAY RECAP *********************************************************************\n'
    row='localhost : ok=204 changed=0 unreachable=0 failed=0 skipped=38 rescued=0 ignored=0\n'
    text=recap+row
    if change=='missing-recap':text=row
    elif change=='two-hosts':text+=row.replace('localhost','other')
    elif change!='none':text=text.replace(change+'=0',change+'=1')
    assert installation.converged_preview(text) is (change=='none')
