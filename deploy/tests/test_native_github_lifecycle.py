"""Instance selection and the owning Apply composition (no host mutation)."""
import importlib.machinery
import importlib.util
import json
from pathlib import Path
import sys

import pytest
import yaml

ROOT = Path(__file__).parents[2]
sys.path.insert(0, str(ROOT / 'deploy'))
import config
from native_github_lifecycle import Installation


@pytest.fixture
def dispatcher(monkeypatch):
    loader = importlib.machinery.SourceFileLoader('native_dispatcher', str(ROOT / 'deploy/native-github/relay-native-github'))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    files = {'/registry/default': 'prod\n'}
    for ns in ['prod', 'test-one', 'test-two', 'disabled']:
        client = '/opt/' + ns + '/client.mjs'
        files[client] = 'public runtime'
        files['/registry/instances/' + ns + '.json'] = json.dumps({
            'schemaVersion': 1, 'instance': ns, 'enabled': ns != 'disabled',
            'client': client, 'socket': '/run/' + ns + '.sock', 'clientState': '/opt/' + ns + '/state'})
    def read(path):
        try:
            return files[str(path)]
        except KeyError:
            raise FileNotFoundError(path)
    monkeypatch.setattr(module, 'read', read)
    return module, files


@pytest.mark.parametrize('identity', ['writer', 'reviewer'])
@pytest.mark.parametrize('tool,args', [('gh', ['api', 'repos/example/shared']), ('git', ['ls-remote', 'https://github.com/example/shared.git'])])
def test_same_repository_and_identity_are_routed_only_by_explicit_instance(dispatcher, identity, tool, args):
    module, _ = dispatcher
    command = [identity, 'example/shared', tool, *args]
    for ns in ['prod', 'test-one', 'test-two']:
        result = module.select(['--instance', ns, *command], {'RELAY_NATIVE_GITHUB_INSTANCE': 'prod'}, Path('/registry'))
        assert result == ['/usr/bin/node', '/opt/' + ns + '/client.mjs', '--broker-socket', '/run/' + ns + '.sock',
                          '--client-state', '/opt/' + ns + '/state', *command]
    assert module.select(command, {}, Path('/registry'))[1] == '/opt/prod/client.mjs'
    assert module.select(command, {'RELAY_NATIVE_GITHUB_INSTANCE': 'test-one'}, Path('/registry'))[1] == '/opt/test-one/client.mjs'


@pytest.mark.parametrize('ns,code', [('unknown', 'UNKNOWN'), ('disabled', 'DISABLED'), ('../prod', 'INVALID'), ('', 'INVALID')])
def test_selected_instance_never_falls_back_to_available_prod(dispatcher, ns, code):
    module, _ = dispatcher
    with pytest.raises(ValueError, match='NATIVE_GITHUB_INSTANCE_' + code):
        module.select(['--instance', ns, 'writer', 'example/shared', 'git', 'version'], {}, Path('/registry'))


def test_socket_override_is_visible_conflict_even_with_explicit_selection(dispatcher):
    module, _ = dispatcher
    with pytest.raises(ValueError, match='SOCKET_OVERRIDE_CONFLICT'):
        module.select(['--instance', 'test-one'], {'RELAY_NATIVE_GITHUB_SOCKET': '/run/prod.sock'}, Path('/registry'))


def test_no_default_is_actionable_without_discovering_other_sockets(dispatcher):
    module, files = dispatcher
    del files['/registry/default']
    with pytest.raises(ValueError, match='INSTANCE_REQUIRED'):
        module.select([], {}, Path('/registry'))


def test_schema_exposes_only_owner_choices_and_preserves_existing_defaults():
    desired = json.loads((ROOT / 'deploy/example.json').read_text())
    config.validate(desired, ROOT)
    assert config.compile_inputs(desired)['relay_native_github_enabled'] is False
    desired['environment']['nativeGithub'] = {'enabled': True, 'default': True, 'adoptLegacy': True, 'users': ['root']}
    config.validate(desired, ROOT)
    values = config.compile_inputs(desired)
    assert all(values[key] for key in ['relay_native_github_enabled', 'relay_native_github_default', 'relay_native_github_adopt_legacy'])
    desired['environment']['nativeGithub'] = {'enabled': False, 'default': True, 'adoptLegacy': True}
    config.validate(desired, ROOT)
    for bad in [{'socket': '/run/other.sock'}, {'enabled': 'yes'}, {'users': ['bad\nname']}]:
        desired['environment']['nativeGithub'] = bad
        with pytest.raises(ValueError):
            config.validate(desired, ROOT)


def test_runtime_layout_owns_only_one_namespace_and_keeps_shared_dispatch_stable():
    layouts = [Installation({'namespace': ns, 'revision': 'a' * 40, 'source': str(ROOT), 'enabled': False},
                            inspect_existing=False) for ns in ['prod', 'test-one', 'test-two']]
    paths = [set(instance.desired_files()) for instance in layouts]
    assert not (paths[0] & paths[1] or paths[1] & paths[2] or paths[0] & paths[2])
    assert len({instance.launcher for instance in layouts}) == 1
    assert len({instance.group for instance in layouts}) == 3
    assert all(not instance.binding()['enabled'] for instance in layouts)
    assert all(instance.config not in instance.desired_files() for instance in layouts)


def test_fresh_check_reports_unmaterialized_runtime_without_provisioning(tmp_path):
    instance = Installation({'namespace': 'test-one', 'revision': 'a' * 40, 'source': str(tmp_path / 'absent')},
                            root=tmp_path, inspect_existing=False)
    assert instance.reconcile(check=True) == {'changed': True, 'instance': 'test-one', 'planned': True,
                                              'runtimeMaterialized': False}
    assert not list(tmp_path.iterdir())


def test_site_provisions_native_and_all_accounts_before_final_standard_consistency():
    plays = yaml.safe_load((ROOT / 'deploy/ansible/site.yml').read_text())
    apply = next(play for play in plays if 'Install namespaced' in play['name'])
    roles = [role['role'] for role in apply['roles']]
    assert roles.index('relay_codex_runtime') < roles.index('relay_native_github') < roles.index('relay_controller')
    pre = apply['pre_tasks']
    idle = next(i for i, task in enumerate(pre) if task.get('ansible.builtin.include_tasks') == 'tasks/upgrade-native-idle.yml')
    snapshot = next(i for i, task in enumerate(pre) if task.get('ansible.builtin.include_tasks') == 'tasks/upgrade-lifecycle-snapshot.yml')
    assert snapshot < idle < next(i for i, task in enumerate(pre) if 'Begin or retain' in task.get('name', ''))
    post = apply['post_tasks']
    activate = next(i for i, task in enumerate(post) if task.get('ansible.builtin.include_tasks') == 'tasks/upgrade-lifecycle-activate.yml')
    assert activate > next(i for i, task in enumerate(post) if task.get('ansible.builtin.include_tasks') == 'tasks/managed-pool.yml')
    body = (ROOT / 'deploy/ansible/tasks/upgrade-lifecycle-activate.yml').read_text()
    assert 'upgrade-app-server.yml' in body and 'relay_app_server_manage' in body
    assert 'relay_codex_install_needed' not in body and '.changed' not in body
