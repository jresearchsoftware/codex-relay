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


@pytest.mark.parametrize('fault', [None, 'writer', 'reviewer', 'wrong-repository', 'case-variant'])
def test_repair_qualifies_each_app_through_the_installed_client_and_requires_retirement(monkeypatch, fault):
    apps={'writer':{'repositories':['example/one','example/two']},
          'reviewer':{'repositories':['example/one']}}
    selected=Installation({'namespace':'repair-test','revision':'a'*40,'source':str(ROOT),
                           'enabled':True,'apps':apps},inspect_existing=False)
    calls=[]
    def run(argv,**kwargs):
        calls.append(argv)
        assert argv[:3]==[str(selected.launcher),'--instance','repair-test']
        role,repository=argv[3:5]
        assert argv[5:]==['gh','api','--method','GET','repos/'+repository,'--jq','.full_name']
        assert kwargs['env']=={'PATH':'/usr/bin:/bin','HOME':'/nonexistent','LANG':'C.UTF-8'}
        return SimpleNamespace(returncode=1 if fault==role else 0,
            stdout=(b'example/other' if fault=='wrong-repository' else repository.upper().encode()
                    if fault=='case-variant' else repository.encode())+b'\n',
            stderr=b'NATIVE_GITHUB_REVOCATION_PENDING\n' if fault==role else b'')
    monkeypatch.setattr(lifecycle.subprocess,'run',run)
    if fault in ['writer','reviewer','wrong-repository']:
        with pytest.raises(ValueError):selected.verify_access()
    else:
        assert selected.verify_access()=={'writer':'verified','reviewer':'verified'}
        assert [(row[3],row[4]) for row in calls]==[
            ('writer','example/one'),('writer','example/two'),('reviewer','example/one')]


def test_disabled_broker_makes_no_functional_app_access_claim(monkeypatch):
    selected=Installation({'namespace':'repair-test','revision':'a'*40,'source':str(ROOT),
                           'enabled':False},inspect_existing=False)
    monkeypatch.setattr(lifecycle.subprocess,'run',lambda *_a,**_k:pytest.fail('disabled Broker must not issue tokens'))
    assert selected.verify_access()=={'writer':'disabled','reviewer':'disabled'}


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
        for path in instance.public_directories():
            path.mkdir(parents=True, exist_ok=True, mode=0o755)
            path.chmod(0o755)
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
    rolled.state.mkdir(parents=True, exist_ok=True)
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
    components = ['base', 'runtime', 'cli', 'broker', 'runner']
    assert all(role['when'] == "relay_native_phase == 'apply' and '" + component + "' in relay_native_components"
               for role, component in zip(apply['roles'][1:], components))
    defaults = yaml.safe_load((ROOT / 'deploy/ansible/group_vars/all.yml').read_text())
    assert set(defaults['relay_native_components']) == {*components, 'owner'}
    post = apply['post_tasks']
    pool = next(i for i, task in enumerate(post) if task.get('ansible.builtin.include_tasks') == 'tasks/managed-pool.yml')
    selected = next(i for i, task in enumerate(post) if task.get('ansible.builtin.file', {}).get('dest') == '{{ relay_install_root }}/current')
    owner = next(i for i, task in enumerate(post) if task.get('ansible.builtin.include_role', {}).get('tasks_from') == 'production-local-apply.yml')
    assert pool < owner < selected
    assert all(task['when'] == "relay_native_phase == 'apply'" or "relay_native_phase == 'apply'" in task['when'] for task in post)
    # Actual engine ordering and refusal are exercised in test_pool_preflight;
    # first-provision continuation has its own verified no-backend path. Text
    # position cannot establish control-flow ordering across those branches.


@pytest.mark.parametrize('directory_index',range(4))
def test_read_only_check_plans_public_mode_repair_without_chmod(materialized_check,directory_index):
    import stat
    instance,_=materialized_check()
    directory=instance.public_directories()[directory_index]
    directory.chmod(0o700)
    before=directory.stat()
    assert instance.reconcile(check=True)['changed'] is True
    assert stat.S_IMODE(directory.stat().st_mode)==0o700
    assert directory.stat().st_ino==before.st_ino


@pytest.mark.parametrize('fault',['symlink','writable','foreign-owner','arbitrary-path'])
def test_public_directory_normalization_retains_protected_path_guards(tmp_path,monkeypatch,fault):
    import os
    if os.geteuid()!=0:pytest.skip('real root directory ownership guard')
    import tempfile
    with tempfile.TemporaryDirectory(prefix='relay-native-public-guard-',dir='/run') as name:
        root=Path(name);(root/'etc').mkdir()
        instance=Installation({'namespace':'fixture','revision':'a'*40,'source':str(ROOT)},root=root)
        directory=instance.registry
        if fault=='arbitrary-path':
            directory=root/'etc/foreign';directory.mkdir(mode=0o700)
        elif fault=='symlink':
            original=root/'etc/original';original.mkdir(mode=0o700);directory.symlink_to(original)
        else:
            directory.mkdir(mode=0o700)
            if fault=='writable':directory.chmod(0o770)
            else:os.chown(directory,65534,65534)
        before=directory.lstat()
        with pytest.raises(ValueError):instance.normalize_public_directory(directory)
        after=directory.lstat()
        assert (after.st_ino,after.st_uid,after.st_gid,after.st_mode)==(before.st_ino,before.st_uid,before.st_gid,before.st_mode)


@pytest.mark.parametrize('scenario',['standalone','legacy-adoption','existing-0700'])
def test_restrictive_umask_public_metadata_reaches_actual_client_as_ordinary_uid(scenario):
    """Real private-root DAC/dispatcher/client; service effects are modeled.

    Read-only system binaries/libraries are mounted in a private namespace. The
    legacy artifact uses synthetic content seals, not historical-release proof.
    No host accounts/groups, sockets, services, credentials or APIs are changed.
    """
    import os
    import shutil
    import stat
    import subprocess
    import tempfile
    import textwrap
    if os.geteuid()!=0 or not shutil.which('unshare') or not shutil.which('node'):
        pytest.skip('root private mount namespace and Node required')
    if subprocess.run(['unshare','--mount','--propagation','private','true'],capture_output=True).returncode:
        pytest.skip('private mount namespaces unavailable')
    with tempfile.TemporaryDirectory(prefix='relay-native-public-client-',dir='/run') as name:
        fs=Path(name)/'fs';fs.mkdir(mode=0o755)
        # Supported images can expose /usr/bin/node as an alias into
        # /usr/local/bin. Mirror only that resolved public executable; the
        # lifecycle still needs its own writable /usr/local/bin dispatcher.
        readonly_roots=[Path(path) for path in ['/usr/bin','/usr/lib','/usr/share','/lib','/lib64']]
        resolved_node=Path('/usr/bin/node').resolve(strict=True)
        node_info=resolved_node.stat()
        assert stat.S_ISREG(node_info.st_mode) and node_info.st_uid==0 and not node_info.st_mode&0o022 and node_info.st_mode&0o111
        extra_node='' if any(resolved_node.is_relative_to(path) for path in readonly_roots) else str(resolved_node)
        if extra_node:
            target=fs/resolved_node.relative_to('/')
            target.parent.mkdir(parents=True,exist_ok=True)
            target.touch()
        namespace='public-client-fixture';revision='a'*40
        runtime=fs/'opt'/namespace/'releases'/revision/'reviewed-source'
        for path in ['usr/bin','usr/lib','usr/share','lib','lib64','usr/local/bin','etc/systemd/system',
                     'var/lib','run','test']:(fs/path).mkdir(parents=True,exist_ok=True)
        for relative in lifecycle.FILES+['deploy/native-github/relay-native-github',
                'deploy/native-github/codex-relay-native-github.socket','deploy/native-github/codex-relay-native-github.service']:
            target=runtime/relative;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/relative,target);target.chmod(0o644)
        shutil.copyfile(ROOT/'deploy/native_github_lifecycle.py',fs/'test/native_github_lifecycle.py')
        import hashlib
        group='relay-ngh-'+hashlib.sha256(namespace.encode()).hexdigest()[:12]
        (fs/'etc/passwd').write_text('root:x:0:0:root:/root:/bin/false\nnobody:x:65534:65534:nobody:/nonexistent:/bin/false\n')
        (fs/'etc/group').write_text('root:x:0:\nnogroup:x:65534:\n'+group+':x:733:nobody\ncodex-relay-native-github:x:734:nobody\n')
        (fs/'etc/nsswitch.conf').write_text('passwd: files\ngroup: files\n')
        script=textwrap.dedent('''
            import hashlib,json,os,shutil,stat,subprocess,sys
            from pathlib import Path
            from types import SimpleNamespace
            sys.dont_write_bytecode=True
            sys.path.insert(0,'/test')
            import native_github_lifecycle as lifecycle
            ns='public-client-fixture';runtime=Path('/opt')/ns/'releases'/('a'*40)/'reviewed-source'
            scenario=sys.argv[1]
            source=runtime/'deploy/native-github'
            lifecycle.systemctl=lambda *args:SimpleNamespace(stdout=b'active\\n' if 'ActiveState' in args else b'0\\n')
            lifecycle.Installation.verify_process=lambda self,path,revision:None
            if scenario=='legacy-adoption':
                legacy=Path('/opt/codex-relay-native-github')
                expected={}
                for name in lifecycle.LEGACY_FILES:
                    target=legacy/name;target.parent.mkdir(parents=True,exist_ok=True)
                    original=runtime/('deploy/native-github/github-app-auth.mjs' if name.startswith('controller/') else name)
                    shutil.copyfile(original,target);target.chmod(0o644)
                    expected[name]=hashlib.sha256(target.read_bytes()).hexdigest()
                lifecycle.LEGACY_FILES=expected
                Path('/usr/local/bin/relay-native-github').write_bytes(lifecycle.LEGACY_LAUNCHER)
                Path('/usr/local/bin/relay-native-github').chmod(0o755)
                config=Path('/etc/codex-relay-native-github.json');config.write_text('{}');config.chmod(0o600)
                Path('/var/lib/codex-relay-native-github').mkdir(mode=0o700)
                for suffix in ['socket','service']:
                    shutil.copyfile(source/('codex-relay-native-github.'+suffix),Path('/etc/systemd/system')/('codex-relay-native-github.'+suffix))
            payload={'namespace':ns,'revision':'a'*40,'source':str(runtime),'enabled':True,
                     'default':True,'users':['nobody'],'apps':{},'adoptLegacy':scenario=='legacy-adoption'}
            previous=os.umask(0o077)
            try:
                instance=lifecycle.Installation(payload)
                assert instance.reconcile()['changed']
                assert all(stat.S_IMODE(path.stat().st_mode)==0o755 for path in instance.public_directories())
                assert not instance.reconcile()['changed']
                # Preserve a neighboring selection, a public directory's private
                # child and all secret settings/revocation files during repair.
                neighbor=instance.registry/'instances/neighbor.json'
                neighbor.write_text(json.dumps({'schemaVersion':1,'instance':'neighbor','ownsLegacy':False}));neighbor.chmod(0o644)
                default=instance.registry/'default';default.write_text('neighbor\\n');default.chmod(0o644)
                child=instance.public_directories()[-1]/'private-child';child.write_text('private-child');child.chmod(0o600)
                secret=instance.state/'retained-state';secret.write_text('private-state');secret.chmod(0o600)
                private_paths=[neighbor,default,child,secret,instance.config,instance.state,instance.config.parent]
                before={str(p):(p.stat().st_ino,p.stat().st_mode,p.stat().st_uid,p.stat().st_gid,
                        p.read_bytes() if p.is_file() else None) for p in private_paths}
                inodes={str(p):p.stat().st_ino for p in instance.public_directories()}
                if scenario=='existing-0700':
                    for p in instance.public_directories():p.chmod(0o700)
                else:
                    instance.registry.chmod(0o700);instance.public_directories()[-1].parent.chmod(0o700)
                repair={**payload,'default':False}
                repeated=lifecycle.Installation(repair)
                assert repeated.reconcile(check=True)['changed']
                assert repeated.reconcile()['changed']
                assert not repeated.reconcile()['changed']
                assert all(stat.S_IMODE(p.stat().st_mode)==0o755 and p.stat().st_ino==inodes[str(p)] for p in repeated.public_directories())
                assert {str(p):(p.stat().st_ino,p.stat().st_mode,p.stat().st_uid,p.stat().st_gid,
                        p.read_bytes() if p.is_file() else None) for p in private_paths}==before
                assert stat.S_IMODE(instance.config.stat().st_mode)==0o600
                assert stat.S_IMODE(instance.state.stat().st_mode)==0o700
                assert os.umask(0o077)==0o077
                def ordinary():
                    os.setgroups([733]);os.setgid(65534);os.setuid(65534)
                command=['/usr/bin/python3','-I','/usr/local/bin/relay-native-github','--instance',ns,'invalid-identity']
                result=subprocess.run(command,capture_output=True,text=True,preexec_fn=ordinary,
                    env={'HOME':'/nonexistent','PATH':'/usr/bin:/bin'})
                assert result.returncode==1 and result.stderr=='NATIVE_GITHUB_IDENTITY_REQUIRED\\n',result.stderr
                denied=subprocess.run(['/usr/bin/python3','-I','-c',
                    'from pathlib import Path;Path('+repr(str(instance.config))+').read_bytes()'],
                    capture_output=True,text=True,preexec_fn=ordinary)
                assert denied.returncode!=0 and 'PermissionError' in denied.stderr
                print(json.dumps({'scenario':scenario,'ordinaryUid':65534,'client':'NATIVE_GITHUB_IDENTITY_REQUIRED','umask':'077'}))
            finally:os.umask(previous)
        ''')
        (fs/'test/run.py').write_text(script)
        for path in [fs,*fs.rglob('*')]:
            if path.is_dir():path.chmod(0o755)
            elif not path.is_symlink():path.chmod(0o644)
        command=['unshare','--mount','--propagation','private','/bin/bash','-ec',
            'for item in /usr/bin /usr/lib /usr/share /lib /lib64; do mount --bind "$item" "$1$item"; mount -o remount,bind,ro "$1$item"; done\n'
            'if [[ -n "$3" ]]; then mount --bind "$3" "$1$3"; mount -o remount,bind,ro "$1$3"; fi\n'
            'exec /usr/sbin/chroot "$1" /usr/bin/python3 -I /test/run.py "$2"',
            'native-public-fixture',str(fs),scenario,extra_node]
        result=subprocess.run(command,capture_output=True,text=True,timeout=45)
        assert result.returncode==0,result.stdout+result.stderr
        assert json.loads(result.stdout)['ordinaryUid']==65534
