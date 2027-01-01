"""A protected helper prepares the frozen target through the actual main entry.

Git seals, installed/partial readers, original operation and desired inputs are
real. Pool intake evidence is an explicitly modeled existing fence, not a job
reservation. The main-entry tests require the owned root/systemd Docker fixture
and mount only inside a child-private namespace. They perform read-only queries
for unique nonexistent units, never service actions, Apply or GitHub operations.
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
from types import SimpleNamespace
import uuid

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import native_operation as operation
import native_transition as transition
from native_maintenance import installed
from test_owner_native_recovery import REPO, git, seal


CHILD_VIEW = r'''
import os,subprocess,sys
from pathlib import Path
root,helper=map(Path,sys.argv[1:3])
for path in ['opt','var/lib']:
    subprocess.run(['/usr/bin/mount','--bind',str(root/path),'/'+path],check=True,capture_output=True)
os.execv('/usr/bin/python3',['/usr/bin/python3','-I',str(helper/'deploy/native_transition.py')])
'''


@pytest.fixture
def helper_contour(request):
    if os.geteuid() != 0:
        pytest.skip('root-owned protected helper/installation fixture')
    temporary = tempfile.TemporaryDirectory(prefix='relay-native-transition-helper-', dir='/run')
    request.addfinalizer(temporary.cleanup)
    root = Path(temporary.name)
    for path in ['opt', 'var/lib']:
        (root/path).mkdir(parents=True, mode=0o700)
    helper = root/'helper'
    helper.mkdir(mode=0o700)
    ignore = shutil.ignore_patterns('__pycache__', '.pytest_cache', '*.pyc')
    for name in ['deploy', 'consumer']:
        shutil.copytree(REPO/name, helper/name, ignore=ignore)
    git(helper, 'init', '--quiet', '--template=')
    git(helper, 'add', '.')
    git(helper, '-c', 'user.name=fixture', '-c', 'user.email=fixture@example.invalid',
        'commit', '--quiet', '-m', 'protected standalone Native recovery helper')
    helper_sha = git(helper, 'rev-parse', 'HEAD')
    namespace = 'native-hlp-'+uuid.uuid4().hex[:10]
    config = json.loads((REPO/'deploy/example.json').read_bytes())
    config['source'] = {'repository':'https://github.com/example/product.git', 'revision':'main'}
    config['environment']['namespace'] = namespace
    config['environment']['generalRunner']['name'] = namespace+'-gp'
    config['environment']['runner'] = {'user':'legacy-production','name':'legacy-production','scope':'organization','group':'legacy-production','labels':['legacy']}
    config['environment']['runner']['name'] = namespace+'-prod'
    for key in ['appServer', 'ownerAppServerProxy', 'nativeGithub']:
        config['environment'].pop(key, None)
    config['consumer'].pop('repositoryAppServerTargets', None)
    config['consumer']['paths'] = {key:value.replace('/codex-relay/', '/'+namespace+'/')
                                   for key,value in config['consumer']['paths'].items()}
    from config import loads
    previous = loads(json.dumps(config), helper)
    previous_raw = (json.dumps(previous, indent=2)+'\n').encode()
    config['consumer']['validationWorkflow'] = '.github/workflows/helper-recovery-validation.yml'
    desired = loads(json.dumps(config), helper)
    desired_raw = (json.dumps(desired, indent=2)+'\n').encode()
    assert previous_raw != desired_raw
    target_git = root/'target-git'
    (target_git/'deploy').mkdir(parents=True)
    # This frozen backend module must never become the helper implementation.
    (target_git/'deploy/native_transition.py').write_text(
        'raise SystemExit("FROZEN_TARGET_HELPER_MUST_NOT_EXECUTE")\n')
    selected = seal(target_git, root/'opt'/namespace, previous_raw, native=True)
    target = selected['revision']
    assert target != helper_sha
    unit = namespace+'-runner.service'
    selected['manifest']['nativeServices'] = {'productionRunner':unit}
    selected['manifestPath'].write_text(json.dumps(selected['manifest']))
    # Relative binding works in both relocated seam and child canonical mounts.
    (root/'opt'/namespace/'current').symlink_to(Path('releases')/target)
    before = installed(selected['source'])
    record_path = root/'var/lib'/(namespace+'-production-operation.json')
    digest = hashlib.sha256(desired_raw).hexdigest()
    inputs = {'configRaw':desired_raw.decode(), 'receipt':{
        'source':'owner-file', 'product_repository':'example/product',
        'product_sha':target, 'config_sha256':digest},
        'consumerRevision':None, 'requestedRevision':'main'}
    pending = operation.begin(record_path, target, target,
        {unit:{'active':False, 'enabled':False}}, config_digest=digest,
        previous_config=previous_raw.decode(), desired_inputs=inputs)
    # The source-owned publication split: desired leaf, original valid manifest.
    selected['snapshot'].write_bytes(desired_raw)
    with pytest.raises(ValueError, match='INSTALLED_IDENTITY_UNPROVEN'):
        installed(selected['source'])
    assert installed(selected['source'], recovery_operation=pending['operationId']) == before
    from managed_pool import pool_contract, State
    contract = pool_contract(desired)
    state_root = root/'var/lib/codex-relay-pools'/contract['name']
    state_root.mkdir(parents=True, mode=0o700)
    fence = {'maintenance':{'operation':pending['operationId'],
                             'nativeReservation':{'primary':{'jobId':101}}}}
    State(state_root).write(fence)
    payload = {'action':'prepare', 'config':desired, 'configSha256':digest,
        'revision':target, 'recover':pending['operationId'],
        'nativeServices':{'productionRunner':unit}, 'desiredInputs':inputs,
        'recoveryHelper':{'revision':helper_sha, 'operationId':pending['operationId']}}
    input_path = operation.inputs_path(record_path)
    original_bytes = record_path.read_bytes(), input_path.read_bytes()
    def unchanged():
        assert operation.read(record_path) == pending
        assert (record_path.read_bytes(), input_path.read_bytes()) == original_bytes
    return SimpleNamespace(root=root, helper=helper, helper_sha=helper_sha, selected=selected,
        target=target, before=before, record_path=record_path, inputs=inputs, pending=pending,
        payload=payload, state_root=state_root, fence=fence, unchanged=unchanged)


@pytest.mark.parametrize('fault', [None, 'helper-sha', 'activate', 'complete', 'uuid', 'raw', 'foreign-manifest', 'fence'])
def test_selected_helper_binds_original_target_input_and_fence_without_overwrite(helper_contour, fault):
    case = helper_contour
    payload = copy.deepcopy(case.payload)
    if fault == 'helper-sha':payload['recoveryHelper']['revision'] = 'f'*40
    elif fault in ['activate', 'complete']:payload['action'] = fault
    elif fault == 'uuid':
        payload['recoveryHelper']['operationId'] = payload['recover'] = str(uuid.uuid4())
    elif fault == 'raw':payload['desiredInputs']['configRaw'] += ' '
    elif fault == 'foreign-manifest':
        manifest = copy.deepcopy(case.selected['manifest'])
        manifest['gitConfigReceipt']['product_repository'] = 'foreign/product'
        case.selected['manifestPath'].write_text(json.dumps(manifest))
    elif fault == 'fence':
        from managed_pool import State
        fence = copy.deepcopy(case.fence);fence['maintenance']['operation'] = str(uuid.uuid4())
        State(case.state_root).write(fence)
    if fault:
        with pytest.raises(ValueError):
            transition.selected_source(payload, case.helper, filesystem_root=case.root)
    else:
        selected = transition.selected_source(payload, case.helper, filesystem_root=case.root)
        assert selected['source'] == case.selected['source']
        assert selected['revision'] == case.target != case.helper_sha
        assert selected == case.before  # Read previous context, not guessed health.
        assert case.selected['snapshot'].read_text() == case.inputs['configRaw']
        # A standalone helper is not an installed target; the old main guard
        # cannot accept it without the explicitly original-bound helper route.
        ordinary = {key:value for key,value in payload.items() if key != 'recoveryHelper'}
        with pytest.raises(ValueError):transition.selected_source(ordinary, case.helper, filesystem_root=case.root)
    case.unchanged()


@pytest.mark.parametrize('explicit_helper', [True, False])
@pytest.mark.skipif(os.geteuid() != 0 or not Path('/.dockerenv').exists(),
                    reason='actual main/mount regression requires the owned root Docker fixture')
def test_real_helper_main_prepares_original_same_sha_split_without_retargeting(helper_contour, explicit_helper):
    case = helper_contour
    payload = copy.deepcopy(case.payload)
    if not explicit_helper:payload.pop('recoveryHelper')
    before_namespace = os.readlink('/proc/self/ns/mnt')
    result = subprocess.run(['/usr/bin/unshare', '--mount', '--propagation', 'private', '--',
        '/usr/bin/python3', '-I', '-c', CHILD_VIEW, str(case.root), str(case.helper)],
        input=json.dumps(payload).encode(), capture_output=True, timeout=180,
        env={'PATH':'/usr/bin:/bin', 'LANG':'C.UTF-8', 'HOME':'/nonexistent',
             'GIT_CONFIG_NOSYSTEM':'1', 'GIT_CONFIG_GLOBAL':'/dev/null', 'PYTHONDONTWRITEBYTECODE':'1'})
    assert os.readlink('/proc/self/ns/mnt') == before_namespace
    if explicit_helper:
        assert result.returncode == 0, (result.stdout.decode(), result.stderr.decode())
        assert json.loads(result.stdout) == case.pending
    else:
        assert result.returncode != 0
        assert b'NATIVE_OPERATION_INSTALLED_SOURCE_INVALID' in result.stderr
        assert b'FROZEN_TARGET_HELPER_MUST_NOT_EXECUTE' not in result.stderr
    case.unchanged()
    assert case.selected['snapshot'].read_text() == case.inputs['configRaw']
    assert installed(case.selected['source'], recovery_operation=case.pending['operationId']) == case.before
