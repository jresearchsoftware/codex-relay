"""Receipt-only Standard fixtures; installed I/O and GitHub are modeled here."""
import hashlib
import json
from pathlib import Path
import stat
import subprocess
import sys
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'deploy'))
import owner_lifecycle as owner
from workflow_fixture import git_terminal
from test_lifecycle_summary import workflow_fixture

PRODUCT = 'a' * 40
CONFIG = 'c' * 40
UUID = '12345678-1234-1234-1234-123456789abc'
COMPLETION = f'RELAY_DEPLOYMENT_RESULT=PASS;phase=install;runtime=native;revision={PRODUCT};operation={UUID}'
CAPABILITY_READER = owner.git_target_capability


@pytest.mark.parametrize('fault', [None, 'missing', 'duplicate', 'malformed', 'child-failed'])
def test_internal_completion_is_bounded_and_never_forwarded(capsys, fault):
    lines = [COMPLETION]
    if fault == 'missing': lines = []
    elif fault == 'duplicate': lines *= 2
    elif fault == 'malformed': lines[0] += ';private=private-fixture-value'
    program = 'import sys\nprint(' + repr('\n'.join(lines)) + ')\nsys.exit(' + ('3' if fault == 'child-failed' else '0') + ')'
    if fault == 'child-failed':
        with pytest.raises(subprocess.CalledProcessError):
            owner.public_primitive([sys.executable, '-c', program])
    else:
        result = owner.public_primitive([sys.executable, '-c', program])
        assert result.native_completion == ({'revision': PRODUCT, 'operation_id': UUID} if fault is None else None)
    output = capsys.readouterr().out
    assert 'RELAY_DEPLOYMENT_RESULT=' not in output and 'RELAY_OWNER_LIFECYCLE_RESULT=' not in output
    assert 'private-fixture-value' not in output


def test_git_readback_requires_the_exact_installed_raw_configuration(tmp_path, monkeypatch):
    release = tmp_path / 'releases' / PRODUCT
    release.mkdir(parents=True)
    current = tmp_path / 'current'
    current.symlink_to(release)
    raw = b'{"same":"semantics"}\n'
    expected = json.loads(git_terminal().split('=', 1)[1])
    expected['config_sha256'] = hashlib.sha256(raw).hexdigest()
    manifest = {'runtime': 'native', 'commit': PRODUCT, 'installedRevision': PRODUCT,
        'resolvedRevision': PRODUCT, 'gitConfigReceipt': expected, 'deploymentConfigSha256': expected['config_sha256']}
    (release / 'artifact-manifest.json').write_text(json.dumps(manifest))
    (release / 'deployment-config.json').write_bytes(raw)
    original_lstat = Path.lstat
    monkeypatch.setattr(Path, 'lstat', lambda path: SimpleNamespace(st_mode=stat.S_IFLNK, st_uid=0)
                        if path == current else original_lstat(path))
    monkeypatch.setattr(owner, 'protected_parents', lambda path: None)
    monkeypatch.setattr(owner, 'read_protected', lambda path, *args, **kwargs: (path.read_bytes(), None))
    monkeypatch.setattr(owner, 'selected_config', lambda source, raw: (json.loads(raw), {}))
    assert owner.git_result(tmp_path, PRODUCT, expected, json.loads(raw)) == {
        'installed_product_sha': PRODUCT, 'installed_config_sha': CONFIG}
    # A same-SHA configuration-only Apply cannot attest different raw bytes,
    # even when those bytes parse identically and the manifest hash matches them.
    other = b'{ "same": "semantics" }\n'
    (release / 'deployment-config.json').write_bytes(other)
    manifest['deploymentConfigSha256'] = hashlib.sha256(other).hexdigest()
    (release / 'artifact-manifest.json').write_text(json.dumps(manifest))
    with pytest.raises(owner.LifecycleCheckError, match='git-pair-readback-mismatch'):
        owner.git_result(tmp_path, PRODUCT, expected, json.loads(raw))


@pytest.fixture
def helper_fixture(tmp_path, monkeypatch):
    receipt = json.loads(git_terminal().split('=', 1)[1])
    raw = b'{"fixture":true}'
    receipt['config_sha256'] = hashlib.sha256(raw).hexdigest()
    binding = {'repository': 'example/private', 'configPath': 'prod/relay.json',
               'owner': 'owner', 'productRepository': 'example/relay'}
    desired = {'consumer': {'owner': 'owner'}, 'environment': {'localApply': {
        'source': 'git', 'repository': 'example/private', 'configPath': 'prod/relay.json'}}}
    calls = []
    monkeypatch.setattr(owner.os, 'geteuid', lambda: 0)
    monkeypatch.setattr(owner, 'git_anchor', lambda *args: (tmp_path, binding, {}))
    monkeypatch.setattr(owner.git_intent, 'resolve_pair', lambda *args: {
        'receipt': receipt, 'config_bytes': raw, 'workflow_run_attempt': 2})
    monkeypatch.setattr(owner, 'protected_parents', lambda path: None)
    # Keep every temporary file inside this fixture, including protected staging.
    original_temporary = owner.tempfile.TemporaryDirectory
    monkeypatch.setattr(owner.tempfile, 'TemporaryDirectory', lambda **kwargs: original_temporary(dir=tmp_path))
    monkeypatch.setattr(owner, 'acquire_source', lambda *args: tmp_path)
    monkeypatch.setattr(owner, 'git_target_capability', lambda path: {
        'native-infrastructure-v1', 'native-installation-result-v1'})
    monkeypatch.setattr(owner, 'selected_config', lambda *args: (desired, {'relay_install_root': str(tmp_path)}))
    def primitive(*args, **kwargs):
        calls.append('installer')
        return SimpleNamespace(native_completion={'revision': PRODUCT, 'operation_id': UUID})
    monkeypatch.setattr(owner, 'public_primitive', primitive)
    def readback(*args):
        calls.append('readback')
        return {'installed_product_sha': PRODUCT, 'installed_config_sha': CONFIG}
    monkeypatch.setattr(owner, 'git_result', readback)
    return receipt, calls


def test_fixed_helper_emits_one_receipt_only_after_completion_and_readback(helper_fixture, capsys):
    _, calls = helper_fixture
    owner.run_git(f'git-result-v1:apply:{PRODUCT}:{CONFIG}:123:2', 'synthetic-token')
    lines = capsys.readouterr().out.splitlines()
    assert calls == ['installer', 'readback'] and len(lines) == 1
    value = json.loads(lines[0].split('=', 1)[1])
    assert value['status'] == 'VERIFIED' and value['operation_id'] == UUID
    assert value['workflow_run_id'] == 123 and value['workflow_run_attempt'] == 2
    assert value['installed_product_sha'] == value['product_sha'] == PRODUCT
    assert value['installed_config_sha'] == value['config_sha'] == CONFIG


def test_ordinary_git_recover_refuses_a_repair_before_fresh_transport_or_source_selection(helper_fixture, monkeypatch):
    import native_operation
    monkeypatch.setattr(native_operation,'read',lambda *_a,**_k:{'schemaVersion':'3'})
    monkeypatch.setattr(owner.git_intent,'resolve_pair',lambda *_a,**_k:pytest.fail('Repair must not become ordinary Recover'))
    monkeypatch.setattr(owner,'acquire_source',lambda *_a,**_k:pytest.fail('refuse before source selection'))
    with pytest.raises(owner.LifecycleCheckError,match='native-repair-explicit-continuation-required'):
        owner.run_git(f'git-result-v1:recover:{PRODUCT}:{CONFIG}:123:2','synthetic-token')


@pytest.mark.parametrize('workflow_fixture', ['git'], indirect=True)
def test_generated_workflow_accepts_the_fixed_helpers_actual_receipt(helper_fixture, workflow_fixture, capsys):
    owner.run_git(f'git-result-v1:apply:{PRODUCT}:{CONFIG}:123:2', 'synthetic-token')
    run, _ = workflow_fixture
    result, summary = run(capsys.readouterr().out.splitlines())
    assert result.returncode == 0, result.stderr
    assert '| Lifecycle outcome | VERIFIED |' in summary


@pytest.mark.parametrize('workflow_fixture', ['git'], indirect=True)
def test_unchanged_caller_can_apply_a_target_with_cosmetic_template_changes(
        helper_fixture, workflow_fixture, tmp_path, monkeypatch, capsys):
    deploy = tmp_path / 'deploy'
    deploy.mkdir()
    (deploy / 'installation-contract.json').write_bytes((ROOT / 'deploy/installation-contract.json').read_bytes())
    (deploy / 'workflows').mkdir()
    (deploy / 'workflows/deployment.yml.in').write_bytes(
        (ROOT / 'deploy/workflows/deployment.yml.in').read_bytes() + b'\n# compatible cosmetic target change\n')
    monkeypatch.setattr(owner, 'git_target_capability', CAPABILITY_READER)
    def forbidden(*args): raise AssertionError('compatible Apply must not require target workflow byte equality')
    monkeypatch.setattr(owner.git_intent, 'verify_workflow_blob', forbidden)
    owner.run_git(f'git-result-v1:apply:{PRODUCT}:{CONFIG}:123:2', 'synthetic-token')
    run, _ = workflow_fixture
    result, summary = run(capsys.readouterr().out.splitlines())
    assert result.returncode == 0, result.stderr
    assert '| Lifecycle outcome | VERIFIED |' in summary


@pytest.mark.parametrize('fault', ['old-caller', 'stale-attempt', 'old-target', 'missing-completion', 'wrong-completion', 'readback'])
def test_fixed_helper_refuses_incompatible_or_unverified_result(helper_fixture, monkeypatch, capsys, fault):
    _, calls = helper_fixture
    request = f'git-result-v1:apply:{PRODUCT}:{CONFIG}:123:2'
    if fault == 'old-caller': request = request.replace('git-result-v1:', 'git:')
    elif fault == 'stale-attempt': request = request.removesuffix(':2') + ':1'
    elif fault == 'old-target':
        monkeypatch.setattr(owner, 'git_target_capability', lambda path: {'native-infrastructure-v1'})
    elif fault in ['missing-completion', 'wrong-completion']:
        monkeypatch.setattr(owner, 'public_primitive', lambda *args, **kwargs: SimpleNamespace(native_completion=(
            None if fault == 'missing-completion' else {'revision': 'b' * 40, 'operation_id': UUID})))
    elif fault == 'readback':
        def fail(*args): raise owner.LifecycleCheckError('git-pair-readback-mismatch')
        monkeypatch.setattr(owner, 'git_result', fail)
    with pytest.raises(owner.LifecycleCheckError): owner.run_git(request, 'synthetic-token')
    assert 'RELAY_OWNER_LIFECYCLE_RESULT=' not in capsys.readouterr().out
    if fault in ['old-caller', 'stale-attempt', 'old-target']: assert calls == []


@pytest.mark.parametrize('workflow_fixture', ['git'], indirect=True)
@pytest.mark.parametrize('wrong_operation', [False, True])
def test_recover_receipt_retains_original_pair_and_uuid_with_fresh_transport(
        helper_fixture, workflow_fixture, tmp_path, monkeypatch, capsys, wrong_operation):
    import native_operation
    import native_maintenance
    import native_reservation_recovery
    import git_source_locator
    receipt, _ = helper_fixture
    raw = b'{"fixture":true}'
    original = {key: receipt[key] for key in ['product_repository','product_sha','config_repository',
        'config_path','config_sha','config_blob_sha','config_sha256','source_policy']}
    original.update(workflow_run_id=17, action='apply')
    receipt.update(action='recover', source_policy='accepted-ancestor')
    record = {'schemaVersion':'2', 'target_head': PRODUCT, 'previousRevision': 'b' * 40,
              'configSha256': hashlib.sha256(raw).hexdigest(), 'operationId': UUID}
    retained = {'manifest': {'runtime': 'native'}, 'install': tmp_path, 'source': tmp_path}
    inputs = {'configRaw': raw.decode(), 'receipt': original}
    monkeypatch.setattr(native_operation, 'read', lambda *args: record)
    monkeypatch.setattr(native_maintenance, 'installed', lambda *args, **kwargs: retained)
    monkeypatch.setattr(native_reservation_recovery, 'desired_pair', lambda *args: inputs)
    monkeypatch.setattr(git_source_locator, 'operation_receipt', lambda *args: original)
    if wrong_operation:
        monkeypatch.setattr(owner, 'public_primitive', lambda *args, **kwargs: SimpleNamespace(native_completion={
            'revision': PRODUCT, 'operation_id': 'aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa'}))
        with pytest.raises(owner.LifecycleCheckError, match='native-installation-completion-unproven'):
            owner.run_git(f'git-result-v1:recover:{PRODUCT}:{CONFIG}:123:2', 'synthetic-token')
        assert 'RELAY_OWNER_LIFECYCLE_RESULT=' not in capsys.readouterr().out
    else:
        owner.run_git(f'git-result-v1:recover:{PRODUCT}:{CONFIG}:123:2', 'synthetic-token')
        lines = capsys.readouterr().out.splitlines()
        value = json.loads(lines[0].split('=', 1)[1])
        assert value['operation_id'] == UUID and value['source_policy'] == original['source_policy'] == 'accepted-main'
        assert value['workflow_run_id'] == 123 and value['workflow_run_attempt'] == 2 and value['action'] == 'recover'
        assert value['product_sha'] == original['product_sha'] and value['config_sha256'] == original['config_sha256']
        run, _ = workflow_fixture
        result, summary = run(lines, action='recover')
        assert result.returncode == 0, result.stderr
        assert '| Lifecycle outcome | VERIFIED |' in summary
    assert inputs['receipt'] is original and original['workflow_run_id'] == 17 and original['action'] == 'apply'
