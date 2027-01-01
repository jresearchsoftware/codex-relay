"""Administrative authorization, accepted source and exact interrupted inputs.

Protected Git/source/current/record/inodes are real. Only GitHub accepted-main
responses are modeled; these cases make no installation or service claim.
"""
import copy
import hashlib
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import native_operation as operation
import native_repair as repair
from config import loads
from test_native_transition_helper import helper_contour


@pytest.fixture
def repair_contour(helper_contour):
    """A current failed operation owns no dedicated Production service."""
    case = helper_contour
    case.pending['previousActive'] = {}
    operation.atomic(case.record_path, case.pending)
    case.selected['manifest']['nativeServices'] = {}
    case.selected['manifestPath'].write_text(json.dumps(case.selected['manifest']))
    from native_maintenance import installed
    case.before = installed(case.selected['source'], recovery_operation=case.pending['operationId'])
    before = case.record_path.read_bytes(), operation.inputs_path(case.record_path).read_bytes()
    def unchanged():
        assert operation.read(case.record_path) == case.pending
        assert (case.record_path.read_bytes(), operation.inputs_path(case.record_path).read_bytes()) == before
    case.unchanged = unchanged
    return case


def arguments(case, raw):
    path = case.root / 'corrected.json'
    path.write_bytes(raw);path.chmod(0o600)
    return SimpleNamespace(connection='local', authorize_repair=True, local_reconcile=False,
        authorize_install_recovery=False, authorize_lifecycle_recovery=False,
        native_reservation_attempt=None, consumer_root=None, consumer_revision=None,
        workflow_consumer_revision=None, repair_failed_operation=case.pending['operationId'],
        repair_target=case.helper_sha, repair_config_sha256=hashlib.sha256(raw).hexdigest(),
        expected_installed_head=case.target, repair_operation=None, config=path)


def model_main(case, accepted=True):
    def api(path, token):
        assert token is None
        if path.endswith('/git/ref/heads/main'):
            return {'ref':'refs/heads/main','object':{'type':'commit','sha':case.helper_sha if accepted else 'f'*40}}
        assert '/compare/' in path and '?per_page=1&page=2' in path
        return {'status':'diverged','behind_by':1,'base_commit':{'sha':case.helper_sha},
                'merge_base_commit':{'sha':'e'*40}}
    return api


def bind(case, args=None, raw=None, accepted=True):
    raw = raw or case.inputs['configRaw'].encode()
    args = args or arguments(case, raw)
    config = loads(raw.decode(), case.helper)
    receipt = {'source':'owner-file','product_repository':'example/product',
        'product_sha':case.helper_sha,'config_sha256':hashlib.sha256(raw).hexdigest()}
    return repair.Binding(args, case.helper, {'revision':case.helper_sha}, raw, config, receipt,
        filesystem_root=case.root, api=model_main(case, accepted))


def test_root_correction_keeps_original_pair_until_explicit_atomic_activation(repair_contour):
    case = repair_contour
    binding = bind(case)
    case.unchanged()
    data = {**case.inputs, 'receipt':binding.receipt}
    corrected = binding.activate(data)
    assert corrected['schemaVersion']=='3' and corrected['target_head']==case.helper_sha
    assert corrected['repair']['poolOperation']==case.pending['operationId']
    assert json.loads(corrected['repair']['failedRecordRaw'])==case.pending
    assert operation.read_inputs(case.record_path,corrected)==data
    binding.unchanged()
    resumed = bind(case)
    assert resumed.value==corrected and resumed.activate(data)==corrected


@pytest.mark.parametrize('fault',['authority','target','raw-digest','failed-uuid','ssh','inside-workflow','unaccepted'])
def test_no_unauthorized_substitution_or_source_acceptance_inference(repair_contour,fault):
    case=repair_contour
    args=arguments(case,case.inputs['configRaw'].encode())
    if fault=='authority':args.authorize_repair=False
    elif fault=='target':args.repair_target='e'*40
    elif fault=='raw-digest':args.repair_config_sha256='e'*64
    elif fault=='failed-uuid':args.repair_failed_operation='00000000-0000-4000-8000-000000000000'
    elif fault=='ssh':args.connection='ssh'
    elif fault=='inside-workflow':args.native_reservation_attempt=2
    with pytest.raises(ValueError):bind(case,args,accepted=fault!='unaccepted')
    case.unchanged()


@pytest.mark.parametrize('fault',['namespace','owner','pool','credential','endpoint'])
def test_correction_cannot_silently_change_existing_authority_or_resources(repair_contour,fault):
    case=repair_contour
    data=json.loads(case.inputs['configRaw'])
    if fault=='namespace':data['environment']['namespace']='other'
    elif fault=='owner':data['consumer']['owner']='another-owner'
    elif fault=='pool':data['environment']['generalRunner']['group']='another-group'
    elif fault=='credential':data['environment']['codexCredential']={'sourceTokenFile':'/run/another-token'}
    else:data['target']['host']='192.0.2.99'
    raw=json.dumps(data).encode()
    with pytest.raises(ValueError):bind(case,raw=raw)
    case.unchanged()


def test_interrupted_repair_input_drift_is_refused_without_new_uuid(repair_contour):
    case=repair_contour
    binding=bind(case)
    corrected=binding.activate({**case.inputs,'receipt':binding.receipt})
    before=case.record_path.read_bytes(),operation.inputs_path(case.record_path).read_bytes()
    with pytest.raises(ValueError,match='CHANGED'):
        bind(case,raw=case.inputs['configRaw'].encode()+b' ')
    assert (case.record_path.read_bytes(),operation.inputs_path(case.record_path).read_bytes())==before
    assert operation.read(case.record_path)==corrected


def test_internally_consistent_but_unrelated_installed_configuration_holds_repair(repair_contour):
    case=repair_contour
    foreign=json.loads(case.inputs['configRaw'])
    foreign['consumer']['validationWorkflow']='.github/workflows/unrelated-change.yml'
    raw=(json.dumps(foreign)+'\n').encode()
    case.selected['snapshot'].write_bytes(raw)
    manifest=copy.deepcopy(case.selected['manifest'])
    manifest['deploymentConfigSha256']=hashlib.sha256(raw).hexdigest()
    manifest['gitConfigReceipt']['config_sha256']=manifest['deploymentConfigSha256']
    case.selected['manifestPath'].write_text(json.dumps(manifest))
    with pytest.raises(ValueError,match='REPAIR_INSTALLED_STATE_UNPROVEN'):bind(case)
    case.unchanged()


def test_archive_readback_requires_exact_child_uuid_and_no_competing_pending(repair_contour):
    case=repair_contour
    binding=bind(case)
    corrected=binding.activate({**case.inputs,'receipt':binding.receipt})
    # This unit case tests archival identity only. Full installed verification
    # remains verify_result's obligation and is exercised by the qualifier.
    operation.complete(case.record_path,corrected)
    with pytest.raises(ValueError,match='EXACT_COMPLETION_REQUIRED'):bind(case)
    args=arguments(case,case.inputs['configRaw'].encode())
    args.repair_operation=corrected['operationId']
    # Current is intentionally still the failed target, so archive alone cannot
    # justify success or the full readback-only entrypoint.
    with pytest.raises(ValueError):bind(case,args)


def test_retained_first_pool_disposition_must_match_exact_configured_contract(repair_contour):
    case=repair_contour
    binding=bind(case)
    binding.pool_provision=repair.pool_provision(binding.config)
    value=binding.activate({**case.inputs,'receipt':binding.receipt})
    assert bind(case).pool_provision==binding.pool_provision
    changed=copy.deepcopy(value)
    changed['repair']['poolProvision']['desiredCapacity']+=1
    operation.atomic(case.record_path,changed)
    with pytest.raises(ValueError,match='REPAIR_POOL_PROVISION_CHANGED'):bind(case)


def test_legacy_owned_operation_refuses_new_no_dedicated_correction_before_mutation(helper_contour):
    case = helper_contour
    with pytest.raises(ValueError, match='REPAIR_LEGACY_PRODUCTION_REQUIRES_FROZEN_INSTALLER'):
        bind(case)
    case.unchanged()
