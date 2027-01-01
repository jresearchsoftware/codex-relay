"""Opt-in persistent server configuration, native profile and systemd units."""
import copy
import importlib.util
import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest
import yaml
from ansible.parsing.dataloader import DataLoader
from ansible.template import Templar

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'deploy'))
import config
from test_managed_pool import inputs

TEMPLATES = ROOT / 'deploy/ansible/roles/relay_codex_runtime/templates'
SPEC = importlib.util.spec_from_file_location('app_server_requirements',
    ROOT / 'deploy/ansible/roles/relay_codex_runtime/files/relay-app-server-requirements.py')
REQUIREMENTS = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(REQUIREMENTS)


def variables(value):
    return {**yaml.safe_load((ROOT / 'deploy/ansible/group_vars/all.yml').read_text()),
            **config.compile_inputs(value)}


def render(name, values):
    return Templar(loader=DataLoader(), variables=values).template(
        (TEMPLATES / name).read_text(), convert_data=False)


def test_second_server_is_opt_in_and_keeps_existing_repository_bindings():
    value = inputs()
    before = copy.deepcopy(value['consumer'])
    assert config.compile_inputs(value)['relay_app_server_manage'] is False
    value['environment']['appServer'] = True
    target = {'socketPath': '/run/external-codex/control.sock', 'workspaceRoot': '/srv/task-checkouts',
              'projectRoot': '/srv/example/sample-project', 'teamWorkflow': 'coordinator-developer-v1'}
    value['consumer']['repositoryAppServerTargets'] = {value['consumer']['repository']: target}
    config.validate(value, ROOT)
    compiled = config.compile_inputs(value)
    assert compiled['relay_app_server_manage'] is True
    assert compiled['relay_repository_app_server_targets'] == {value['consumer']['repository']: target}
    assert {key: entry for key, entry in value['consumer'].items()
            if key not in ['repositoryAppServerTargets', 'projectRootRefreshRepositories']} == before
    assert value['consumer']['projectRootRefreshRepositories'] == []
    for invalid in [{}, 'true', 1, None]:
        value['environment']['appServer'] = invalid
        with pytest.raises(config.InvalidConfig, match='appServer'):
            config.validate(value, ROOT)


@pytest.mark.parametrize('namespace', ['example-relay', 'example-relay-test'])
def test_owner_proxy_uses_only_the_selected_privileged_binding(namespace):
    value = inputs(namespace=namespace)
    socket_path = f'/run/{namespace}-owner-app-server/control.sock'
    target = {'socketPath': '/run/example-standard/control.sock',
              'workspaceRoot': '/srv/standard/work', 'projectRoot': '/srv/standard/project',
              'codexHome': '/srv/standard/codex', 'teamWorkflow': 'coordinator-developer-v1'}
    privileged = {'socketPath': socket_path,
                  'workspaceRoot': '/srv/privileged/work', 'projectRoot': '/srv/privileged/project',
                  'codexHome': '/root/.codex', 'teamWorkflow': target['teamWorkflow']}
    value['consumer']['repositoryAppServerTargets'] = {
        value['consumer']['repository']: {**target, 'privileged': privileged}}
    with pytest.raises(config.InvalidConfig, match='ownerAppServerProxy.binding'):
        config.validate(value, ROOT)

    value['environment']['ownerAppServerProxy'] = True
    config.validate(value, ROOT)
    compiled = variables(value)
    assert compiled['relay_owner_app_server_proxy_configured']
    assert compiled['relay_owner_app_server_proxy_manage']
    assert not compiled['relay_app_server_manage']
    assert compiled['relay_owner_app_server_proxy_socket'] == socket_path
    listener = render('relay-owner-app-server-proxy.socket.j2', compiled)
    service = render('relay-owner-app-server-proxy.service.j2', compiled)
    assert 'ListenStream=' + socket_path in listener
    assert 'SocketGroup=' + value['environment']['generalRunner']['user'] in listener
    assert 'SocketMode=0660' in listener
    assert f'PartOf={namespace}-owner-app-server-proxy.socket' in service
    assert 'ExecStart=/lib/systemd/systemd-socket-proxyd /root/.codex/app-server-control/app-server-control.sock' in service

    privileged['socketPath'] = '/run/external-owner/control.sock'
    value['environment']['ownerAppServerProxy'] = False
    config.validate(value, ROOT)
    assert variables(value)['relay_owner_app_server_proxy_configured']
    assert not variables(value)['relay_owner_app_server_proxy_manage']
    entry = value['consumer']['repositoryAppServerTargets'][value['consumer']['repository']]
    entry['socketPath'] = socket_path
    with pytest.raises(config.InvalidConfig, match='ownerAppServerProxy.privileged-only'):
        config.validate(value, ROOT)


def test_app_server_uses_a_distinct_bounded_namespaced_system_identity():
    for namespace in ['example-relay', 'a' * 31]:
        value = inputs(namespace=namespace)
        value['environment']['appServer'] = True
        config.validate(value, ROOT)
        compiled = config.compile_inputs(value)
        user = config.app_server_identity(namespace)
        assert len(user) <= 31 and compiled['relay_app_server_user'] == user
        assert compiled['relay_app_server_group'] == user
        assert user != value['consumer']['runtimeUser']
        assert user != value['environment']['generalRunner']['user']
        assert render('relay-app-server.service.j2', variables(value)).find('User=' + user) >= 0
        for surface in ('runtimeUser', 'reviewerUser', 'production', 'general'):
            alias = copy.deepcopy(value)
            if surface == 'runtimeUser': alias['consumer']['runtimeUser'] = user
            elif surface == 'reviewerUser': alias['environment']['reviewerUser'] = user
            elif surface == 'production':
                alias['environment']['runner'] = {'user':user,'name':'legacy-production',
                    'group':'legacy-production','scope':'organization','labels':['legacy']}
            else: alias['environment']['generalRunner']['user'] = user
            with pytest.raises(config.InvalidConfig, match='isolated-users'):
                config.validate(alias, ROOT)


def test_account_and_group_guards_reject_aliases_without_resetting_foreign_accounts():
    from ansible.playbook.conditional import Conditional
    tasks = yaml.safe_load((ROOT / 'deploy/ansible/roles/relay_codex_runtime/tasks/app-server.yml').read_text())
    guarded = {task['name']: task for task in tasks if 'ansible.builtin.assert' in task}
    account = guarded['Preserve existing identity ownership and reject runtime UID aliases']
    home = '/var/lib/example-relay/app-server/home'
    service = ['x', '501', '601', '', home, '/usr/sbin/nologin']
    values = {'relay_app_server_user': 'example-server', 'relay_app_server_home': home,
              'relay_app_server_existing_account': {'ansible_facts': {'getent_passwd': {'example-server': service}}},
              'relay_app_server_other_accounts': {'results': [
                  {'ansible_facts': {'getent_passwd': {'other': ['x', '502', '602', '', '/other', '/usr/sbin/nologin']}}}]}}

    def passes(task, context):
        conditional = Conditional(loader=DataLoader())
        conditional.when = task['ansible.builtin.assert']['that']
        context = {**context, **Templar(loader=DataLoader(), variables=context).template(task['vars'])}
        return conditional.evaluate_conditional(Templar(loader=DataLoader(), variables=context), context)

    assert passes(account, values)
    service[1] = '502'
    assert not passes(account, values)
    service[1], service[4] = '501', '/foreign-home'
    assert not passes(account, values)
    values['relay_app_server_existing_account']['ansible_facts']['getent_passwd']['example-server'] = None
    assert passes(account, values)

    group = guarded['Reject root or legacy group aliases for the dedicated App Server']
    groups = {'relay_app_server_group_ids': {'results': [
        {'ansible_facts': {'getent_group': {'server': ['x', '601', '']}}},
        {'ansible_facts': {'getent_group': {'legacy': ['x', '602', '']}}}]}}
    assert passes(group, groups)
    groups['relay_app_server_group_ids']['results'][1]['ansible_facts']['getent_group']['legacy'][1] = '601'
    assert not passes(group, groups)


def test_managed_full_access_keeps_dedicated_service_mounts_and_identity():
    value = inputs(namespace='example-relay')
    profile = tomllib.loads(render('relay-app-server-requirements.toml.j2', variables(value)))
    assert profile == {
        'default_permissions': ':danger-full-access',
        'allowed_permission_profiles': {':danger-full-access': True},
    }
    service = render('relay-app-server.service.j2', variables(value))
    assert 'User=' + config.app_server_identity(value['environment']['namespace']) in service
    assert 'Environment=HOME=/var/lib/example-relay/app-server/home' in service
    assert 'Environment=CODEX_HOME=/var/lib/example-relay/app-server/codex-home' in service
    assert 'app-server --listen unix:// --remote-control --config default_permissions=:danger-full-access\n' in service
    assert 'PrivateTmp=true' in service
    assert 'InaccessiblePaths=-/var/lib/example-relay/codex' in service
    assert 'TemporaryFileSystem=/etc:ro' in service
    assert '/etc/ssl/certs' in service and '/etc/resolv.conf' in service
    assert 'BindReadOnlyPaths=/etc/example-relay/app-server/alternatives:/etc/alternatives' in service
    assert '/usr/bin/cc:/etc/alternatives/cc' not in service
    assert 'BindReadOnlyPaths=/etc\n' not in service
    assert 'PrivateNetwork' not in service


def test_install_manages_the_codex_home_directory_without_writing_native_config():
    tasks = yaml.safe_load((ROOT / 'deploy/ansible/roles/relay_codex_runtime/tasks/app-server.yml').read_text())
    home_tasks = [task for task in tasks if 'ansible.builtin.stat' not in task
                  and '{{ relay_app_server_codex_home }}' in yaml.safe_dump(task)]
    assert [task['name'] for task in home_tasks] == [
        'Reconcile private App Server state and the bounded shared checkout namespaces']


def test_checkout_traversal_keeps_legacy_cli_uid_out_without_runner_group_changes():
    value = inputs(namespace='example-relay')
    values = variables(value)
    tasks = yaml.safe_load((ROOT / 'deploy/ansible/roles/relay_codex_runtime/tasks/app-server.yml').read_text())
    task = next(task for task in tasks if task['name'] ==
                'Reconcile private App Server state and the bounded shared checkout namespaces')
    paths = {entry['path']: entry for entry in Templar(loader=DataLoader(), variables=values).template(task['loop'])}
    outer = paths['/var/lib/example-relay/app-server-work']
    inner = paths['/var/lib/example-relay/app-server-work/checkouts']
    assert outer == {'path': outer['path'], 'owner': value['environment']['generalRunner']['user'],
                     'group': config.app_server_identity('example-relay'), 'mode': '0750'}
    assert inner == {'path': inner['path'], 'owner': outer['owner'],
                     'group': value['environment']['codexWorkGroup'], 'mode': '2750'}
    managed_users = [task['ansible.builtin.user']['name'] for task in tasks if 'ansible.builtin.user' in task]
    assert managed_users == ['{{ relay_app_server_user }}']


def test_managed_requirements_compose_without_loosening_host_restrictions():
    addition = render('relay-app-server-requirements.toml.j2', variables(inputs(namespace='example-relay')))
    fresh = tomllib.loads(REQUIREMENTS.compose('', addition))
    assert fresh == tomllib.loads(addition)
    existing = '''allowed_approval_policies = ["never"]
allowed_sandbox_modes = ["danger-full-access", "read-only"]
[allowed_permission_profiles]
":danger-full-access" = true
corporate = true
[features]
required_integration = false
[permissions.filesystem]
deny_read = []
[permissions.corporate.network]
enabled = false
[mcp_servers.corporate]
identity = { command = "existing-command" }
'''
    previous = tomllib.loads(existing)
    rendered = REQUIREMENTS.compose(existing, addition)
    assert tomllib.loads(rendered) == {**previous, 'default_permissions': ':danger-full-access'}
    assert REQUIREMENTS.compose(rendered, addition) == rendered
    for malformed in ['deny_read = "invalid"', 'deny_read = [1]']:
        with pytest.raises(ValueError, match='APP_SERVER_REQUIREMENTS_INVALID'):
            REQUIREMENTS.compose('[permissions.filesystem]\n' + malformed + '\n', addition)
    for restrictive in ['default_permissions = "corporate"\n',
                        'allowed_sandbox_modes = ["read-only"]\n',
                        '[permissions.filesystem]\ndeny_read = ["/private/admin"]\n',
                        '[allowed_permission_profiles]\ncorporate = true\n',
                        '[allowed_permission_profiles]\n":danger-full-access" = false\n']:
        with pytest.raises(ValueError, match='APP_SERVER_REQUIREMENTS_HOST_POLICY_CONFLICT'):
            REQUIREMENTS.compose(restrictive, addition)


@pytest.mark.parametrize('mcp_policy', [
    '',
    '[mcp_servers]\n',
    '[mcp_servers.public_docs]\nidentity = { url = "https://docs.example.invalid/mcp" }\n'
    '[mcp_servers.corporate]\nidentity = { command = "existing-command" }\n',
], ids=['absent', 'empty', 'restricted'])
def test_requirements_install_is_idempotent_and_preserves_host_bytes(tmp_path, mcp_policy):
    if os.geteuid() != 0:
        pytest.skip('root-owned native requirements installation')
    host = tmp_path / 'host-requirements.toml'
    original = 'allowed_approval_policies = ["never"]\n' + mcp_policy
    host.write_text(original)
    host.chmod(0o644)
    protected = tmp_path / 'service'
    protected.mkdir(mode=0o700)
    destination = protected / 'requirements.toml'
    addition = render('relay-app-server-requirements.toml.j2', variables(inputs()))
    destination.write_text('default_permissions = "relay-developer"\n[permissions.filesystem]\ndeny_read = ["/old"]\n')
    assert REQUIREMENTS.install(host, destination, addition) is True
    assert destination.stat().st_uid == 0
    assert destination.stat().st_mode & 0o777 == 0o644
    host_policy = tomllib.loads(original)
    installed = tomllib.loads(destination.read_text())
    assert installed['default_permissions'] == ':danger-full-access'
    assert 'permissions' not in installed
    assert ('mcp_servers' in installed) == ('mcp_servers' in host_policy)
    assert installed.get('mcp_servers') == host_policy.get('mcp_servers')
    expected = destination.read_bytes()
    assert REQUIREMENTS.install(host, destination, addition) is False
    assert host.read_text() == original
    destination.chmod(0o640)
    before = destination.stat()
    assert REQUIREMENTS.install(host, destination, addition, check=True) is True
    observed = destination.stat()
    for field in ['st_ino', 'st_mode', 'st_uid', 'st_gid', 'st_size', 'st_mtime_ns', 'st_ctime_ns']:
        assert getattr(observed, field) == getattr(before, field)
    assert REQUIREMENTS.install(host, destination, addition) is True
    assert destination.stat().st_mode & 0o777 == 0o644
    assert REQUIREMENTS.install(host, destination, addition, check=True) is False
    absent = tmp_path / 'uncreated' / 'requirements.toml'
    assert REQUIREMENTS.install(host, absent, addition, check=True) is True
    assert not absent.parent.exists()
    host.write_text('allowed_sandbox_modes = ["read-only"]\n')
    with pytest.raises(ValueError, match='APP_SERVER_REQUIREMENTS_HOST_POLICY_CONFLICT'):
        REQUIREMENTS.install(host, destination, addition)
    assert destination.read_bytes() == expected
    host.chmod(0o666)
    with pytest.raises(ValueError, match='APP_SERVER_HOST_REQUIREMENTS_UNSAFE'):
        REQUIREMENTS.install(host, destination, addition)
    assert destination.read_bytes() == expected


def test_rendered_native_daemon_proxy_units_are_accepted_by_systemd(tmp_path):
    if not shutil.which('systemd-analyze'):
        pytest.skip('systemd-analyze unavailable')
    if not os.access('/tmp', os.W_OK | os.X_OK):
        pytest.skip('native systemd analyzer requires writable /tmp for offline manager scratch')
    value = inputs(namespace='example-relay')
    values = variables(value)
    # Verification does not execute the command or require a host installation.
    values['relay_codex_binary_path'] = '/usr/bin/true'
    units = [
        ('relay-app-server.service.j2', 'example-relay-app-server.service'),
        ('relay-app-server-control.service.j2', 'example-relay-app-server-control.service'),
        ('relay-app-server-control.socket.j2', 'example-relay-app-server-control.socket'),
        ('relay-app-server-accounts.service.j2', 'example-relay-app-server-accounts.service')]
    paths = []
    for source, name in units:
        path = tmp_path / name
        path.write_text(render(source, values))
        paths.append(str(path))
    result = subprocess.run(['systemd-analyze', 'verify', *paths], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
    proxy = Path(paths[1]).read_text()
    assert 'JoinsNamespaceOf=example-relay-app-server.service' in proxy
    assert 'PrivateTmp=true' in proxy
    assert 'systemd-socket-proxyd /var/lib/example-relay/app-server/codex-home/app-server-control/app-server-control.sock' in proxy
    listener = Path(paths[2]).read_text()
    assert 'ListenStream=/run/example-relay-app-server/control.sock' in listener
    assert 'SocketUser=root' in listener and 'SocketMode=0660' in listener
    assert 'SocketGroup=' + value['environment']['generalRunner']['user'] in listener


def test_public_alias_projection_preserves_selected_compiler_prefix(tmp_path):
    if os.geteuid() != 0 or not shutil.which('ansible-playbook'):
        pytest.skip('root-owned public alias projection through Ansible')
    tasks = yaml.safe_load((ROOT / 'deploy/ansible/roles/relay_codex_runtime/tasks/app-server.yml').read_text())
    selected = [copy.deepcopy(task) for task in tasks if task['name'] in [
        'Resolve only the public Debian development command selections',
        'Project only selected public development aliases as real symlinks']]
    assert len(selected) == 2
    for task in selected:
        task.pop('when', None)
    projection = tmp_path / 'alternatives'
    projection.mkdir()
    play = tmp_path / 'public-aliases.yml'
    play.write_text(yaml.safe_dump([{'hosts': 'localhost', 'gather_facts': False,
        'vars': {'relay_app_server_alternatives_root': str(projection)}, 'tasks': selected}]))
    completed = subprocess.run(['ansible-playbook', '-i', 'localhost,', '-c', 'local', str(play)],
                               capture_output=True, text=True, timeout=30)
    assert completed.returncode == 0, completed.stdout + completed.stderr
    expected = {}
    for name in ['cc', 'c++', 'awk']:
        original = Path('/usr/bin') / name
        if original.exists() and str(original.resolve()).startswith('/usr/'):
            expected[name] = original.resolve()
    assert set(path.name for path in projection.iterdir()) == set(expected)
    for name, target in expected.items():
        assert (projection / name).is_symlink()
        assert (projection / name).readlink() == target
    if 'cc' in expected:
        # GCC locates liblto_plugin.so relative to its real compiler prefix.
        # A regular file bind at /etc/alternatives/cc loses that prefix.
        environment = {'PATH': '/usr/bin:/bin', 'HOME': str(tmp_path), 'TMPDIR': str(tmp_path),
                       'LANG': 'C.UTF-8'}
        ordinary = subprocess.check_output(['/usr/bin/cc', '-print-file-name=liblto_plugin.so'],
                                           text=True, env=environment).strip()
        projected = subprocess.check_output([str(projection / 'cc'), '-print-file-name=liblto_plugin.so'],
                                            text=True, env=environment).strip()
        assert projected == ordinary
        source = tmp_path / 'main.c'
        source.write_text('int main(void) { return 0; }\n')
        subprocess.run([str(projection / 'cc'), str(source), '-o', str(tmp_path / 'program')],
                       check=True, capture_output=True, env=environment)
