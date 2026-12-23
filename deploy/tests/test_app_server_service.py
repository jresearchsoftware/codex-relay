"""Opt-in persistent server configuration, native profile and systemd units."""
import copy
import importlib.util
import json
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
            if key != 'repositoryAppServerTargets'} == before
    for invalid in [{}, 'true', 1, None]:
        value['environment']['appServer'] = invalid
        with pytest.raises(config.InvalidConfig, match='environment.appServer'):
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
        value['environment']['serviceUser'] = user
        with pytest.raises(config.InvalidConfig, match='appServer.isolated-identities'):
            config.validate(value, ROOT)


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


def test_native_profile_grants_normal_development_without_private_home_or_host_etc():
    value = inputs(namespace='example-relay')
    profile = tomllib.loads(render('relay-app-server-requirements.toml.j2', variables(value)))
    assert profile['default_permissions'] == 'relay-developer'
    assert profile['allowed_permission_profiles'] == {'relay-developer': True}
    permissions = profile['permissions']['relay-developer']
    assert permissions['filesystem'] == {
        ':minimal': 'read',
        '/var/lib/example-relay/toolchains/rust-1.90.0-x86_64-unknown-linux-gnu': 'read',
        '/opt/example-relay/codex-runtime/package-home/packages': 'read',
        ':workspace_roots': {'.': 'write', '.git': 'write', '.agents': 'write',
                             '.codex': 'write', '.aws': 'write'}}
    assert permissions['network'] == {'enabled': True}
    denied = profile['permissions']['filesystem']['deny_read']
    from fnmatch import fnmatchcase

    def denies(path):
        return any(fnmatchcase(path, pattern) or path.startswith(pattern.rstrip('/') + '/')
                   for pattern in denied)

    home = '/var/lib/example-relay/app-server/codex-home'
    for private in [home + '/auth.json', home + '/.auth-replacement',
                    home + '/.credentials.json', home + '/secrets/local.age',
                    home + '/config.toml', home + '/sessions/private.jsonl',
                    home + '/archived_sessions/private.jsonl', home + '/history.jsonl',
                    home + '/session_index.jsonl', home + '/log/codex-tui.log',
                    home + '/state_5.sqlite-wal', home + '/logs_2.sqlite-shm',
                    home + '/memories_1.sqlite', home + '/memories_v2_1.sqlite-wal',
                    home + '/app-server-control/app-server-control.sock',
                    '/var/lib/example-relay/app-server/home/.netrc',
                    '/run/example-relay-app-server/control.sock',
                    '/tmp/codex-daemon-1000/control', '/etc/codex/managed_config.toml']:
        assert denies(private), private
    for slot in config.compile_inputs(value)['relay_execution_slots']:
        assert denies(slot['paths']['workRoot'] + '/run-1/private-source.py')
    for shared in [home + '/memories/MEMORY.md', home + '/memories_v2/MEMORY.md',
                   '/var/lib/example-relay/app-server-work/checkouts/run-1/source.py',
                   '/usr/bin/python3']:
        assert not denies(shared), shared
    assert 'mcp_servers' not in profile
    service = render('relay-app-server.service.j2', variables(value))
    assert 'User=' + config.app_server_identity(value['environment']['namespace']) in service
    assert 'Environment=HOME=/var/lib/example-relay/app-server/home' in service
    assert 'Environment=CODEX_HOME=/var/lib/example-relay/app-server/codex-home' in service
    assert 'app-server --listen unix:// --remote-control --config default_permissions=relay-developer\n' in service
    assert 'TemporaryFileSystem=/etc:ro' in service
    assert '/etc/ssl/certs' in service and '/etc/resolv.conf' in service
    assert 'BindReadOnlyPaths=/etc/example-relay/app-server/alternatives:/etc/alternatives' in service
    assert '/usr/bin/cc:/etc/alternatives/cc' not in service
    assert 'BindReadOnlyPaths=/etc\n' not in service
    assert 'PrivateNetwork' not in service


def test_shared_git_grants_follow_only_the_managed_standard_socket(tmp_path):
    values = variables(inputs(namespace='example-relay'))
    socket = render('relay-app-server-control.socket.j2', values)
    control = socket.split('ListenStream=', 1)[1].splitlines()[0]
    projects = []
    for index in range(5):
        project = tmp_path / f'project {index}'
        subprocess.run(['git', 'init', '--quiet', str(project)], check=True)
        projects.append(str(project))
    values['relay_repository_app_server_targets'] = {
        f'example-org/repo-{index}': {
            'socketPath': control, 'projectRoot': root,
            'privileged': {'socketPath': '/run/private/socket', 'projectRoot': str(tmp_path / 'privileged')},
        } for index, root in enumerate(projects)
    } | {
        'example-org/external': {
            'socketPath': '/run/external/socket', 'projectRoot': str(tmp_path / 'external'),
        },
        'example-org/legacy': {'socketPath': control},
    }
    task_path = TEMPLATES.parent / 'tasks/app-server.yml'
    task = next(item for item in yaml.safe_load(task_path.read_text())
                if item['name'] == 'Compose service-local native requirements while retaining host policy')
    templar = Templar(loader=DataLoader(), variables=values)
    roots = templar.template(task['vars']['standard_project_roots'])
    assert roots == projects
    with templar.set_temporary_context(available_variables={**values, 'standard_project_roots': roots}):
        assert json.loads(templar.template(task['ansible.builtin.command']['argv'][-1], convert_data=False)) == projects

    addition = render('relay-app-server-requirements.toml.j2', values)
    host = '[permissions.filesystem]\ndeny_read = ["/private/admin"]\n'
    old = tomllib.loads(REQUIREMENTS.compose(host, addition))
    updated = tomllib.loads(REQUIREMENTS.compose(host, addition, project_roots=roots))
    assert updated['permissions']['filesystem'] == old['permissions']['filesystem']
    original = old['permissions']['relay-developer']['filesystem']
    assert updated['permissions']['relay-developer']['filesystem'] == {
        **original,
        **{f'{root}/.git{suffix}': access for root in projects for suffix, access in [
            ('', 'read'), ('/objects', 'write'), ('/refs', 'write'),
            ('/logs/refs', 'write'), ('/worktrees', 'write'),
        ]},
    }
    removed = tomllib.loads(REQUIREMENTS.compose(host, addition, project_roots=roots[:-1]))
    assert f'{projects[-1]}/.git' not in removed['permissions']['relay-developer']['filesystem']


@pytest.mark.parametrize('alias', ['project', '.git', 'objects', 'refs', 'logs', 'worktrees'])
def test_shared_git_grants_reject_aliases_to_unconfigured_metadata(tmp_path, alias):
    project = tmp_path / 'project'
    outside = tmp_path / 'outside'
    for path in (project, outside):
        subprocess.run(['git', 'init', '--quiet', str(path)], check=True)
    if alias == 'project':
        path, target = project, outside
    elif alias == '.git':
        path, target = project / '.git', outside / '.git'
    else:
        path, target = project / '.git' / alias, outside / '.git' / alias
    if path.exists():
        shutil.rmtree(path)
    path.symlink_to(target, target_is_directory=True)
    with pytest.raises(ValueError, match='APP_SERVER_PROJECT_GIT_DIRECTORY_UNSAFE'):
        REQUIREMENTS.project_metadata_permissions([str(project)])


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
[allowed_permission_profiles]
relay-developer = true
corporate = true
[features]
required_integration = false
[permissions.filesystem]
deny_read = ["/private/admin", "/var/lib/example-relay/app-server/codex-home/auth.json"]
[permissions.corporate.network]
enabled = false
[mcp_servers.corporate]
identity = { command = "existing-command" }
'''
    previous = tomllib.loads(existing)
    composed = tomllib.loads(REQUIREMENTS.compose(existing, addition))
    assert composed['allowed_approval_policies'] == previous['allowed_approval_policies']
    assert composed['allowed_permission_profiles'] == previous['allowed_permission_profiles']
    assert composed['features'] == previous['features']
    assert composed['permissions']['corporate'] == previous['permissions']['corporate']
    inherited_denials = previous['permissions']['filesystem']['deny_read']
    combined_denials = composed['permissions']['filesystem']['deny_read']
    assert combined_denials[:len(inherited_denials)] == inherited_denials
    assert set(combined_denials) == set(inherited_denials) | set(fresh['permissions']['filesystem']['deny_read'])
    assert combined_denials.count('/var/lib/example-relay/app-server/codex-home/auth.json') == 1
    assert composed['permissions']['relay-developer'] == fresh['permissions']['relay-developer']
    assert composed['mcp_servers'] == previous['mcp_servers']
    # Composition is stable and preserves every retained clause on another install.
    rendered = REQUIREMENTS.compose(existing, addition)
    assert REQUIREMENTS.compose(rendered, addition) == rendered
    conflicting = '[permissions.relay-developer.network]\nenabled = false\n'
    with pytest.raises(ValueError, match='APP_SERVER_REQUIREMENTS_PROFILE_CONFLICT'):
        REQUIREMENTS.compose(conflicting, addition)
    for malformed in ['deny_read = "invalid"', 'deny_read = [1]']:
        with pytest.raises(ValueError, match='APP_SERVER_REQUIREMENTS_INVALID'):
            REQUIREMENTS.compose('[permissions.filesystem]\n' + malformed + '\n', addition)
    for restrictive in ['default_permissions = "corporate"\n',
                        '[allowed_permission_profiles]\ncorporate = true\n',
                        '[allowed_permission_profiles]\nrelay-developer = false\n']:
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
    assert REQUIREMENTS.install(host, destination, addition) is True
    assert destination.stat().st_uid == 0
    assert destination.stat().st_mode & 0o777 == 0o644
    host_policy = tomllib.loads(original)
    installed = tomllib.loads(destination.read_text())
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
    host.chmod(0o666)
    with pytest.raises(ValueError, match='APP_SERVER_HOST_REQUIREMENTS_UNSAFE'):
        REQUIREMENTS.install(host, destination, addition)
    assert destination.read_bytes() == expected


def test_rendered_native_daemon_proxy_units_are_accepted_by_systemd(tmp_path):
    if not shutil.which('systemd-analyze'):
        pytest.skip('systemd-analyze unavailable')
    if not Path('/tmp').is_dir():
        pytest.skip('native systemd analyzer requires /tmp for offline manager scratch')
    value = inputs(namespace='example-relay')
    values = variables(value)
    # Verification does not execute the command or require a host installation.
    values['relay_codex_binary_path'] = '/usr/bin/true'
    units = [
        ('relay-app-server.service.j2', 'example-relay-app-server.service'),
        ('relay-app-server-control.service.j2', 'example-relay-app-server-control.service'),
        ('relay-app-server-control.socket.j2', 'example-relay-app-server-control.socket')]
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
