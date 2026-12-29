"""Instance selection and the owning Apply composition (no host mutation)."""
import importlib.machinery
import importlib.util
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest
import yaml

ROOT = Path(__file__).parents[2]
sys.path.insert(0, str(ROOT / 'deploy'))
import config
import native_github_lifecycle as lifecycle
from native_github_lifecycle import Installation


@pytest.fixture
def dispatcher(monkeypatch):
    loader = importlib.machinery.SourceFileLoader('native_dispatcher', str(ROOT / 'deploy/native-github/relay-native-github'))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    files = {'/registry/default': 'prod\n'}
    for ns in ['prod', 'test-one', 'test-two', 'disabled']:
        binding = Installation({'namespace': ns, 'revision': 'a' * 40, 'source': str(ROOT),
            'enabled': ns != 'disabled'}, inspect_existing=False).binding()
        client = binding['client']
        files[client] = 'public runtime'
        files['/registry/instances/' + ns + '.json'] = json.dumps(binding)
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
        assert result == ['/usr/bin/node', '/opt/' + ns + '/releases/' + 'a' * 40 + '/reviewed-source/deploy/native-github/client.mjs',
                          '--broker-socket', '/run/' + ns + '-native-github-broker.sock',
                          '--client-state', '/opt/' + ns + '/native-github/client-state', *command]
    assert module.select(command, {}, Path('/registry'))[1].startswith('/opt/prod/releases/')
    assert module.select(command, {'RELAY_NATIVE_GITHUB_INSTANCE': 'test-one'}, Path('/registry'))[1].startswith('/opt/test-one/releases/')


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


def test_legacy_runtime_dispatch_uses_only_the_selected_command_local_socket(dispatcher):
    module, files = dispatcher
    path = '/registry/instances/prod.json'
    row = json.loads(files[path]);row.update(ownsLegacy=True, legacyRuntime=True,
        client='/opt/codex-relay-native-github/deploy/native-github/client.mjs',
        clientState='/opt/codex-relay-native-github/client-state', revision='legacy-runtime-content-verified')
    files[row['client']] = 'retained legacy runtime'
    files[path] = json.dumps(row)
    environment = {}
    assert module.select(['writer', 'example/shared', 'gh', 'api'], environment, Path('/registry')) == [
        '/usr/bin/node', row['client'], 'writer', 'example/shared', 'gh', 'api']
    assert environment == {'RELAY_NATIVE_GITHUB_SOCKET': row['socket']}
    with pytest.raises(ValueError, match='SOCKET_OVERRIDE_CONFLICT'):
        module.select([], {'RELAY_NATIVE_GITHUB_SOCKET': '/run/other'}, Path('/registry'))


@pytest.mark.parametrize('namespace', ['codex-relay', 'codex-relay-native-github', 'a' * 31])
def test_dispatcher_accepts_actual_producer_identity_for_overlapping_namespaces(dispatcher, namespace):
    module, files = dispatcher
    row = Installation({'namespace': namespace, 'revision': 'b' * 40, 'source': str(ROOT),
                        'enabled': True}, inspect_existing=False).binding()
    files['/registry/instances/' + namespace + '.json'] = json.dumps(row)
    files[row['client']] = 'public runtime'
    command = module.select(['--instance', namespace, 'writer', 'example/shared', 'gh', 'api'], {}, Path('/registry'))
    assert command[1] == row['client'] and command[3] == row['socket']


@pytest.mark.parametrize('field', ['socket', 'client', 'clientState', 'revision', 'ownsLegacy'])
def test_dispatcher_refuses_cross_namespace_or_invalid_resource_fields(dispatcher, field):
    module, files = dispatcher
    own = json.loads(files['/registry/instances/prod.json'])
    other = json.loads(files['/registry/instances/test-one.json'])
    own[field] = other[field] if field in ['socket', 'client', 'clientState'] else 'invalid'
    files['/registry/instances/prod.json'] = json.dumps(own)
    with pytest.raises(ValueError, match='INSTANCE_INVALID'):
        module.select(['writer', 'example/shared', 'gh', 'api'], {}, Path('/registry'))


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


@pytest.mark.parametrize('enabled', [False, True])
def test_duplicate_legacy_selection_refuses_before_any_effect(tmp_path, monkeypatch, enabled):
    # Private-path metadata stands in for protected root parents; no host
    # group/service/process boundary may be reached by this request.
    monkeypatch.setattr(lifecycle, 'safe_parents', lambda path: None)
    monkeypatch.setattr(lifecycle, 'protected', lambda path, directory=False: path.lstat())
    registry = tmp_path / 'etc/codex-relay-native-github.d/instances'
    registry.mkdir(parents=True)
    owner = registry / 'prod.json'
    owner.write_text(json.dumps({'schemaVersion': 1, 'instance': 'prod', 'ownsLegacy': True,
        'enabled': True, 'socket': '/run/codex-relay-native-github.sock'}))
    before = owner.read_bytes()
    def forbidden(*args, **kwargs):
        raise AssertionError('Duplicate adoption crossed the host-effect boundary')
    monkeypatch.setattr(lifecycle.subprocess, 'run', forbidden)
    monkeypatch.setattr(lifecycle.grp, 'getgrnam', forbidden)
    with pytest.raises(ValueError, match='NATIVE_GITHUB_LEGACY_OWNERSHIP_CONFLICT'):
        Installation({'namespace': 'neighbor', 'revision': 'a' * 40, 'source': str(ROOT),
                      'enabled': enabled, 'adoptLegacy': True}, root=tmp_path).reconcile()
    assert owner.read_bytes() == before and list(registry.iterdir()) == [owner]


def test_interrupted_first_adoption_reserves_owner_before_service_effects(tmp_path, monkeypatch):
    monkeypatch.setattr(lifecycle, 'safe_parents', lambda path: None)
    monkeypatch.setattr(lifecycle, 'protected', lambda path, directory=False: path.lstat())
    monkeypatch.setattr(Installation, 'verify_legacy_runtime', lambda self: None)
    monkeypatch.setattr(lifecycle.grp, 'getgrnam', lambda _: SimpleNamespace(gr_gid=733, gr_mem=[]))
    monkeypatch.setattr(lifecycle.pwd, 'getpwall', lambda: [SimpleNamespace(pw_name='caller', pw_gid=733)])
    launcher = tmp_path / 'usr/local/bin/relay-native-github'
    launcher.parent.mkdir(parents=True)
    launcher.write_bytes(lifecycle.LEGACY_LAUNCHER)
    config_path = tmp_path / 'etc/codex-relay-native-github.json'
    config_path.parent.mkdir(parents=True)
    config_path.write_text('{}')
    config_path.chmod(0o600)
    for suffix in ['socket', 'service']:
        path = tmp_path / ('etc/systemd/system/codex-relay-native-github.' + suffix)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes((ROOT / ('deploy/native-github/codex-relay-native-github.' + suffix)).read_bytes())
    (tmp_path / 'var/lib/codex-relay-native-github').mkdir(parents=True)
    payload = {'namespace': 'prod', 'revision': 'a' * 40, 'source': str(ROOT),
               'enabled': True, 'adoptLegacy': True, 'users': ['caller'], 'apps': {}}
    instance = Installation(payload, root=tmp_path)
    def interrupted(*args):
        assert json.loads(instance.descriptor.read_bytes())['ownsLegacy'] is True
        raise OSError('fixture service interruption')
    monkeypatch.setattr(lifecycle, 'systemctl', interrupted)
    with pytest.raises(ValueError, match='LEGACY_MEMBERSHIP_SELECTION_REQUIRED'):
        Installation({**payload, 'users': []}, root=tmp_path).reconcile()
    assert not instance.descriptor.exists()
    with pytest.raises(OSError, match='fixture service interruption'):
        instance.reconcile()
    with pytest.raises(ValueError, match='LEGACY_OWNERSHIP_CONFLICT'):
        Installation({**payload, 'namespace': 'neighbor', 'enabled': False}, root=tmp_path)
    retry = Installation(payload, root=tmp_path)
    assert retry.reconcile(check=True)['changed'] and retry.legacy


@pytest.fixture
def materialized_check(tmp_path, monkeypatch):
    monkeypatch.setattr(lifecycle, 'safe_parents', lambda path: None)
    monkeypatch.setattr(lifecycle, 'protected', lambda path, directory=False: path.lstat())
    def fixture(enabled=True, default=True, namespace='fixture'):
        p = {'namespace': namespace, 'revision': 'a' * 40, 'source': str(ROOT), 'enabled': enabled,
             'default': default, 'users': ['caller'], 'apps': {}}
        instance = Installation(p, root=tmp_path)
        for path, (content, mode) in instance.desired_files().items():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
            path.chmod(mode)
        instance.launcher.parent.mkdir(parents=True, exist_ok=True)
        instance.launcher.write_bytes((ROOT / 'deploy/native-github/relay-native-github').read_bytes())
        instance.launcher.chmod(0o755)
        if default:
            (instance.registry / 'default').write_text(namespace + '\n')
        state = {'socket': b'active\n' if enabled else b'inactive\n',
                 'pid': b'424242\n' if enabled else b'0\n', 'revision': 'a' * 40,
                 'members': ['caller'] if enabled else [], 'observations': [], 'probes': []}
        def systemctl(*args):
            state['observations'].append(args)
            return SimpleNamespace(stdout=state['socket'] if 'ActiveState' in args else state['pid'])
        monkeypatch.setattr(lifecycle, 'systemctl', systemctl)
        monkeypatch.setattr(lifecycle.grp, 'getgrnam', lambda _: SimpleNamespace(gr_gid=733, gr_mem=state['members']))
        monkeypatch.setattr(instance, 'probe', lambda: state['probes'].append('probe'))
        read = Path.read_bytes
        def process_bytes(path):
            if str(path) == '/proc/424242/environ':
                return ('RELAY_NATIVE_GITHUB_REVISION=' + state['revision']).encode() + b'\0'
            if str(path) == '/proc/424242/cmdline':
                return b'\0'.join([b'/usr/bin/node', str(instance.runtime / 'deploy/native-github/broker.mjs').encode(),
                                   str(instance.config).encode(), b''])
            return read(path)
        monkeypatch.setattr(Path, 'read_bytes', process_bytes)
        return instance, state
    return fixture


NAMESPACES = ['codex-relay', 'codex-relay-native-github', 'fixture-prod', 'a' * 31]


@pytest.mark.parametrize('namespace', NAMESPACES)
@pytest.mark.parametrize('enabled', [False, True])
def test_supported_namespace_fresh_reopen_and_check_keep_own_resource_identity(materialized_check, monkeypatch, namespace, enabled):
    instance, state = materialized_check(namespace=namespace, enabled=enabled)
    reopened = Installation(instance.p, root=instance.root)
    monkeypatch.setattr(reopened, 'probe', lambda: state['probes'].append('probe'))
    assert reopened.binding() == instance.binding() and not reopened.references_legacy(reopened.binding())
    assert reopened.reconcile(check=True)['changed'] is False
    assert reopened.socket != '/run/codex-relay-native-github.sock'
    assert reopened.group != 'codex-relay-native-github'
    assert reopened.state != reopened.path('/var/lib/codex-relay-native-github')
    assert reopened.registry != reopened.path('/etc/' + namespace)
    assert not set(reopened.units()).intersection({reopened.path('/etc/systemd/system/codex-relay-native-github.' + suffix)
                                                  for suffix in ['service', 'socket']})


@pytest.mark.parametrize('kind,diagnostic', [('socket', 'INSTANCE_LAYOUT_CONFLICT'),
    ('client', 'LEGACY_OWNERSHIP_CONFLICT'), ('clientState', 'INSTANCE_LAYOUT_CONFLICT')])
def test_invalid_descriptor_does_not_acquire_another_resource(materialized_check, kind, diagnostic):
    instance, _state = materialized_check()
    row = json.loads(instance.descriptor.read_bytes())
    row[kind] = {'socket': '/run/codex-relay-native-github.sock',
                 'client': str(instance.legacy_runtime() / lifecycle.FILES[0]),
                 'clientState': '/opt/another/native-github/client-state'}[kind]
    instance.descriptor.write_text(json.dumps(row))
    before = instance.descriptor.read_bytes()
    with pytest.raises(ValueError, match=diagnostic):
        Installation(instance.p, root=instance.root)
    assert instance.descriptor.read_bytes() == before


@pytest.mark.parametrize('namespace', NAMESPACES)
def test_legacy_rollback_uses_same_owned_units_state_and_socket(materialized_check, monkeypatch, namespace):
    instance, _state = materialized_check(namespace=namespace)
    row = json.loads(instance.descriptor.read_bytes()); row['ownsLegacy'] = True
    instance.descriptor.write_text(json.dumps(row))
    payload = {**instance.p, 'adoptLegacy': True}
    owner = Installation(payload, root=instance.root)
    monkeypatch.setattr(Installation, 'verify_legacy_runtime', lambda self: None)
    monkeypatch.setattr(owner, 'recover', lambda: True)
    calls = []
    monkeypatch.setattr(lifecycle, 'systemctl', lambda *args: calls.append(args) or SimpleNamespace(stdout=b'0\n'))
    observed = []
    monkeypatch.setattr(owner, 'verify_process', lambda runtime, revision: observed.append((runtime, revision)))
    legacy_config = owner.path('/etc/codex-relay-native-github.json')
    legacy_config.parent.mkdir(parents=True, exist_ok=True);legacy_config.write_text('{}')
    legacy_config.chmod(0o600)
    backup = owner.path('/etc/' + namespace + '/native-github/legacy');backup.mkdir(parents=True)
    original = {}
    for suffix in ['socket', 'service']:
        path = owner.path('/etc/systemd/system/codex-relay-native-github.' + suffix)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes((ROOT / ('deploy/native-github/codex-relay-native-github.' + suffix)).read_bytes())
        (backup / path.name).write_bytes(path.read_bytes());original[path] = path.read_bytes()
    assert owner.rollback_legacy()['legacyRollback']
    rolled = Installation(payload, root=instance.root)
    assert (rolled.unit, rolled.socket, rolled.state, rolled.group) == (instance.unit, instance.socket, instance.state, instance.group)
    assert observed == [(owner.legacy_runtime(), 'legacy-runtime-content-verified')]
    assert ('enable', '--now', owner.unit + '.socket') in calls
    assert ('enable', '--now', 'codex-relay-native-github.socket') not in calls
    assert all(path.read_bytes() == content for path, content in original.items())
    assert rolled.reconcile(check=True)['changed'] is True


@pytest.mark.parametrize('namespace', NAMESPACES)
def test_ordinary_remove_preserves_keys_state_and_allows_own_reinstall_plan(materialized_check, monkeypatch, namespace):
    instance, _state = materialized_check(namespace=namespace)
    monkeypatch.setattr(instance, 'recover', lambda: True)
    monkeypatch.setattr(lifecycle, 'systemctl', lambda *args: SimpleNamespace(stdout=b'0\n'))
    instance.state.mkdir(parents=True)
    sentinel = instance.state / 'unrelated';sentinel.write_text('preserved')
    key = instance.path('/etc/' + namespace + '/keys/owner.pem');key.parent.mkdir(parents=True);key.write_text('synthetic-placeholder')
    assert instance.remove()['removed']
    assert not instance.config.exists() and not instance.descriptor.exists()
    assert key.read_text() == 'synthetic-placeholder' and sentinel.read_text() == 'preserved'
    assert Installation(instance.p, root=instance.root).reconcile(check=True)['changed']


@pytest.mark.parametrize('enabled', [False, True])
def test_materialized_read_only_check_verifies_live_state_without_mutation(materialized_check, enabled):
    instance, state = materialized_check(enabled=enabled)
    before = {path: path.read_bytes() for path in instance.desired_files()}
    assert instance.reconcile(check=True) == {'changed': False, 'instance': 'fixture', 'planned': True}
    assert len(state['observations']) >= 2 and len(state['probes']) == int(enabled)
    assert {path: path.read_bytes() for path in before} == before


@pytest.mark.parametrize('drift', ['default', 'listener', 'revision', 'membership', 'stopped'])
def test_enabled_read_only_check_reports_drift_without_repair(materialized_check, drift):
    instance, state = materialized_check()
    if drift == 'default':
        (instance.registry / 'default').unlink()
    elif drift == 'listener':
        state['socket'] = b'inactive\n'
    elif drift == 'revision':
        state['revision'] = 'b' * 40
    elif drift == 'membership':
        state['members'] = []
    else:
        state['pid'] = b'0\n'
    assert instance.reconcile(check=True)['changed'] is True
    if drift == 'default':
        assert not (instance.registry / 'default').exists()
    if drift == 'stopped':
        assert not state['probes']
    assert all(call[0] == 'show' for call in state['observations'])


@pytest.mark.parametrize('drift', ['listener', 'process', 'membership'])
def test_disabled_read_only_check_reports_live_drift(materialized_check, drift):
    instance, state = materialized_check(enabled=False)
    state[{'listener': 'socket', 'process': 'pid', 'membership': 'members'}[drift]] = {
        'listener': b'active\n', 'process': b'424242\n', 'membership': ['caller']}[drift]
    assert instance.reconcile(check=True)['changed'] is True and not state['probes']


@pytest.mark.parametrize('selected,changed', [('fixture', True), ('other', False)])
def test_read_only_default_demotion_does_not_take_a_neighbors_selection(materialized_check, selected, changed):
    instance, _state = materialized_check(default=False)
    path = instance.registry / 'default'
    path.write_text(selected + '\n')
    assert instance.reconcile(check=True)['changed'] is changed
    assert path.read_text() == selected + '\n'


def test_site_stages_source_before_native_accounts_and_selects_current_after_full_runtime():
    plays = yaml.safe_load((ROOT / 'deploy/ansible/site.yml').read_text())
    apply, = plays
    roles = [role['role'] for role in apply['roles']]
    assert roles == ['relay_artifacts', 'relay_base', 'relay_runtime', 'relay_codex_runtime',
                     'relay_native_github', 'relay_runner']
    assert 'when' not in apply['roles'][0]
    assert all(role['when'] == "relay_native_phase == 'apply'" for role in apply['roles'][1:])
    post = apply['post_tasks']
    pool = next(i for i, task in enumerate(post) if task.get('ansible.builtin.include_tasks') == 'tasks/managed-pool.yml')
    selected = next(i for i, task in enumerate(post) if task.get('ansible.builtin.file', {}).get('dest') == '{{ relay_install_root }}/current')
    owner = next(i for i, task in enumerate(post) if task.get('ansible.builtin.include_role', {}).get('tasks_from') == 'production-local-apply.yml')
    assert pool < owner < selected
    assert all(task['when'] == "relay_native_phase == 'apply'" or "relay_native_phase == 'apply'" in task['when'] for task in post)
    # Native transition owns live endpoint observation/activation after these
    # roles have materialized the final broker/account/service inputs.
    engine = (ROOT / 'deploy/native_installation.py').read_text()
    assert engine.index("backend('stage')") < engine.index("print(preflight_pool") < engine.index("'action': 'prepare'")
    assert engine.index("'action': 'prepare'") < engine.index("backend('apply')") < engine.index("'action': 'activate'") < engine.index("'action': 'complete'")
