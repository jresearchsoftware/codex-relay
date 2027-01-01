"""Role selection and public caller behavior; live effects have installed proof."""
import copy
import json
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'deploy'))
import native_apply_plan as planning
import config as configuration
from test_apply_result import helper_fixture, PRODUCT, CONFIG, UUID
import owner_lifecycle as owner
from test_git_install_projection import git_config
import workflow_projection


@pytest.fixture
def pair(tmp_path):
    value = json.loads((ROOT / 'deploy/example.json').read_text())
    old, new = tmp_path / 'old', tmp_path / 'new'
    old.mkdir();new.mkdir()
    return ({'source': old, 'revision': 'a' * 40, 'config': value,
             'manifest': {'runtime': 'native'}},
            {'source': new, 'revision': 'b' * 40, 'config': copy.deepcopy(value),
             'manifest': {'runtime': 'native'}})


def write(context, path, text):
    target = context['source'] / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text)
    return target


def test_new_product_identity_without_changed_behavior_retains_loaded_components(pair):
    old, new = pair
    write(old, 'docs/qualification/report.md', 'before')
    write(new, 'docs/qualification/report.md', 'after')
    write(old, '.relay-source.json', '{"revision":"old"}')
    write(new, '.relay-source.json', '{"revision":"new"}')
    plan = planning.select(old, new)
    assert plan == {'kind': 'provenance', 'components': [], 'idleRequired': False,
                    'brokerRevision': old['revision']}
    old['manifest']['nativeComponentRevisions'] = {'broker': 'c' * 40}
    assert planning.select(old, new)['brokerRevision'] == 'c' * 40


def test_runtime_helper_update_does_not_service_runners_or_reload_either_app_server(pair):
    old, new = pair
    write(old, 'deploy/ansible/roles/relay_runtime/templates/relay-codex-smoke.j2', 'old')
    write(new, 'deploy/ansible/roles/relay_runtime/templates/relay-codex-smoke.j2', 'new')
    plan = planning.select(old, new)
    assert plan['components'] == ['runtime'] and not plan['idleRequired']


def test_owner_entrypoint_installation_is_independent_of_runner_maintenance(pair):
    old, new = pair
    path = 'deploy/ansible/roles/relay_runner/tasks/owner-lifecycle.yml'
    write(old, path, 'old')
    write(new, path, 'new')
    plan = planning.select(old, new)
    assert plan['components'] == ['owner'] and not plan['idleRequired']


def test_bounded_consumer_project_setting_has_its_actual_owner(pair):
    old, new = pair
    repository = old['config']['consumer']['repository']
    target = {'socketPath': '/run/example/control.sock', 'codexHome': '/example/home',
              'workspaceRoot': '/example/workspaces', 'projectRoot': '/example/old'}
    old['config']['consumer']['repositoryAppServerTargets'] = {repository: target}
    new['config']['consumer']['repositoryAppServerTargets'] = {repository: {**target, 'projectRoot': '/example/new'}}
    plan = planning.select(old, new)
    assert plan['kind'] == 'configuration' and plan['components'] == ['consumer']
    assert not plan['idleRequired'] and plan['brokerRevision'] == old['revision']
    assert configuration.compile_inputs(old['config'])['relay_native_consumer'] != (
        configuration.compile_inputs(new['config'])['relay_native_consumer'])


def test_refresh_opt_in_installs_its_own_boundary_without_general_runner_maintenance(pair):
    from test_isolated_project_root_refresh import configured
    old, new = pair
    new['config'] = configured()
    old['config'] = copy.deepcopy(new['config'])
    old['config']['consumer'].pop('projectRootRefreshRepositories')
    old['config']['environment'].pop('projectRootRefreshRunner')
    plan = planning.select(old, new)
    assert plan['components'] == ['owner', 'consumer']
    assert not plan['idleRequired'] and plan['kind'] == 'configuration'


@pytest.mark.parametrize('path', [
    'deploy/ansible/roles/relay_runner/templates/relay-managed-pool.service.j2',
    'deploy/ansible/tasks/managed-pool-member.yml', 'deploy/managed_pool.py'])
def test_runner_resource_changes_select_separate_administrative_maintenance(pair, path):
    old, new = pair
    write(old, path, 'old')
    write(new, path, 'new')
    plan = planning.select(old, new)
    assert plan['kind'] == 'runner-maintenance' and 'runner' in plan['components']


def test_unknown_service_input_keeps_the_complete_installation_path(pair):
    old, new = pair
    write(new, 'deploy/new-common-module.py', 'new')
    plan = planning.select(old, new)
    assert plan['components'] == planning.COMPONENTS and plan['idleRequired']


@pytest.mark.parametrize('path', ['deploy/ansible/group_vars/all.yml',
                                'deploy/ansible/tasks/managed-pool-member.yml'])
def test_shared_runner_inputs_cannot_skip_runner_rendering_or_maintenance(pair, path):
    old, new = pair
    write(old, path, 'relay_runner_exec_start: "{{ relay_runner_root }}/run.sh"\n')
    write(new, path, 'relay_runner_exec_start: "{{ relay_runner_root }}/run.sh --changed"\n')
    plan = planning.select(old, new)
    assert plan['kind'] == 'runner-maintenance' and 'runner' in plan['components']


def test_broker_code_change_advances_its_own_loaded_source(pair):
    old, new = pair
    write(old, 'deploy/native-github/broker.mjs', 'old')
    write(new, 'deploy/native-github/broker.mjs', 'new')
    plan = planning.select(old, new)
    assert plan['components'] == ['broker'] and plan['brokerRevision'] == new['revision']


def test_projected_apply_uses_primary_without_holders_and_retains_original_recover():
    config = git_config()
    config['environment']['localApply']['poolReservation'] = 'same-run-v1'
    config['consumer']['generalRunnerPool']['desiredCapacity'] = 2
    text = workflow_projection.render_deployment(config, PRODUCT, ROOT)[workflow_projection.PRODUCTION].decode()
    assert "'git-available-v1' : 'git-result-v1'" in text
    assert 'native-available-apply-v1' in text
    reserve = text.split('  reserve:', 1)[1]
    assert "inputs.action == 'recover'" in reserve
    assert "inputs.action == 'apply'" not in reserve
    assert 'RELAY_EXECUTION_SLOT !== \'primary\'' in text
    assert 'RELAY_AVAILABLE_APPLY_HELPER_UPGRADE_REQUIRED' in text


def test_available_helper_keeps_receipt_v1_and_does_not_request_reserved_maintenance(
        helper_fixture, monkeypatch, capsys):
    _, calls = helper_fixture
    monkeypatch.setattr(owner, 'git_target_capability', lambda _: {
        'native-infrastructure-v1', 'native-installation-result-v1', 'native-available-apply-v1'})
    def primitive(argv, **kwargs):
        assert '--ordinary-apply' in argv and '--native-ordinary-attempt' in argv
        assert '--native-reservation-attempt' not in argv
        assert kwargs['input'] == b'synthetic-token\n'
        from types import SimpleNamespace
        calls.append('installer')
        return SimpleNamespace(native_completion={'revision': PRODUCT, 'operation_id': UUID})
    monkeypatch.setattr(owner, 'public_primitive', primitive)
    owner.run_git(f'git-available-v1:apply:{PRODUCT}:{CONFIG}:123:2', 'synthetic-token')
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 1 and calls == ['installer', 'readback']
    receipt = json.loads(lines[0].split('=', 1)[1])
    assert len(receipt) == 17 and receipt['operation_id'] == UUID
    assert receipt['workflow_run_attempt'] == 2 and receipt['status'] == 'VERIFIED'


def test_new_ordinary_caller_refuses_a_target_without_the_capability(helper_fixture):
    _, calls = helper_fixture
    with pytest.raises(owner.LifecycleCheckError, match='native-ordinary-target-unsupported'):
        owner.run_git(f'git-available-v1:apply:{PRODUCT}:{CONFIG}:123:2', 'synthetic-token')
    assert calls == []


def test_ordinary_prefix_cannot_continue_a_pending_or_repair_operation(helper_fixture):
    with pytest.raises(owner.LifecycleCheckError, match='native-ordinary-apply-only'):
        owner.run_git(f'git-available-v1:recover:{PRODUCT}:{CONFIG}:123:2', 'synthetic-token')
