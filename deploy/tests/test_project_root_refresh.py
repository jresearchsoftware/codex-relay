"""Disposable Git roots exercise refresh under each target's own Unix identity."""
import json
import os
from pathlib import Path
import pwd
import subprocess
import sys
import tempfile

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import project_root_refresh as refresh


def git(cwd, *args):
    return subprocess.check_output(
        ['/usr/bin/git', '-C', str(cwd), '-c', f'safe.directory={cwd}', *args],
        text=True, stderr=subprocess.PIPE,
    ).strip()


@pytest.mark.skipif(sys.platform != 'linux' or os.geteuid() != 0,
                    reason='requires a disposable root and a non-root identity')
def test_two_roots_follow_remote_main_and_recover_one_dirty_root(monkeypatch):
    unprivileged = pwd.getpwnam('nobody')
    with tempfile.TemporaryDirectory(prefix='relay-test-project-roots-', dir='/run') as directory:
        root = Path(directory)
        root.chmod(0o755)
        source = root / 'source'
        source.mkdir(mode=0o755)
        git(source, 'init', '--initial-branch=main')
        git(source, 'config', 'user.name', 'Relay fixture')
        git(source, 'config', 'user.email', 'fixture@example.invalid')
        git(source, 'commit', '--allow-empty', '-m', 'Stale Project Root')
        stale = git(source, 'rev-parse', 'HEAD')
        remote = root / 'remote.git'
        git(root, 'clone', '--bare', str(source), str(remote))
        standard, privileged = root / 'standard', root / 'privileged'
        for target in [standard, privileged]:
            git(root, 'clone', str(remote), str(target))
        task = root / 'active-task'
        git(privileged, 'worktree', 'add', '-b', 'active-task', str(task))
        (task / 'ongoing').write_text('uncommitted work\n')
        for path in [standard, *standard.rglob('*')]:
            path.chmod(0o755 if path.is_dir() else 0o644)
            os.chown(path, unprivileged.pw_uid, unprivileged.pw_gid)
        for file in ['coordinator.toml', 'developer.toml']:
            agents = source / '.codex' / 'agents'
            agents.mkdir(parents=True, exist_ok=True)
            (agents / file).write_text('description = "role fixture"\n')
        git(source, 'add', '.codex')
        git(source, 'commit', '-m', 'Add native role definitions')
        git(source, 'commit', '--allow-empty', '-m', 'Another downstream merge')
        git(source, 'push', str(remote), 'main')
        standard_remote = root / 'standard-remote.git'
        git(root, 'clone', '--bare', str(remote), str(standard_remote))
        git(standard, 'remote', 'set-url', 'origin', str(standard_remote))
        for path in [standard_remote, *standard_remote.rglob('*')]:
            path.chmod(0o755 if path.is_dir() else 0o644)
            os.chown(path, unprivileged.pw_uid, unprivileged.pw_gid)
        newest = git(source, 'rev-parse', 'HEAD')
        local_edit = privileged / 'local-owner-note'
        local_edit.write_text('retain this edit\n')
        remote_url = 'https://github.com/example-org/sample-project.git'
        run_git = subprocess.run
        fetch_users = []

        def local_transport(args, **kwargs):
            if 'env' not in kwargs:
                return run_git(args, **kwargs)
            credentials = kwargs['env'].get('RELAY_REFRESH_AUTHORIZATION')
            assert all('fixture_token' not in arg for arg in args)
            if 'fetch' in args:
                assert remote_url in args
                assert kwargs['env'].pop('GIT_ALLOW_PROTOCOL') == 'https'
                assert credentials == 'Authorization: Basic eC1hY2Nlc3MtdG9rZW46Zml4dHVyZV90b2tlbg=='
                assert f'--config-env=http.{remote_url}.extraHeader=RELAY_REFRESH_AUTHORIZATION' in args
                assert f'http.{remote_url}.followRedirects=false' in args
                fetch_users.append(kwargs['user'])
                local_remote = standard_remote if kwargs['user'] == unprivileged.pw_uid else remote
                args = [str(local_remote) if arg == remote_url else arg for arg in args]
            else:
                assert credentials is None
            result = run_git(args, **kwargs)
            if args[-4:] == ['remote', 'get-url', '--all', 'origin']:
                result.stdout = remote_url
            return result

        monkeypatch.setattr(refresh.subprocess, 'run', local_transport)
        repository = 'example-org/sample-project'
        config = {'repository': repository, 'baseBranch': 'main', 'repositoryAppServerTargets': {
            repository: {'projectRoot': str(standard), 'privileged': {'projectRoot': str(privileged)}},
        }}
        assert refresh.refresh_registered_roots(config, repository, b'fixture_token') == {
            'standard': {'status': 'updated', 'revision': newest},
            'privileged': {'status': 'failed', 'code': 'PROJECT_ROOT_DIRTY'},
        }
        assert git(privileged, 'rev-parse', 'HEAD') == stale
        assert local_edit.read_text() == 'retain this edit\n'
        local_edit.unlink()
        assert refresh.refresh_registered_roots(config, repository, b'fixture_token') == {
            'standard': {'status': 'unchanged', 'revision': newest},
            'privileged': {'status': 'updated', 'revision': newest},
        }
        for target in [standard, privileged]:
            assert (target / '.codex' / 'agents' / 'developer.toml').exists()
        assert fetch_users == [unprivileged.pw_uid, unprivileged.pw_uid, 0]
        assert git(task, 'rev-parse', 'HEAD') == stale
        assert (task / 'ongoing').read_text() == 'uncommitted work\n'


@pytest.mark.parametrize('token', [b'', b'bad token', b'injected\r\n', b'x' * 4097])
def test_refresh_rejects_malformed_workflow_token_before_fetch(token):
    repository = 'example-org/sample-project'
    config = {'repository': repository, 'baseBranch': 'main', 'repositoryAppServerTargets': {
        repository: {'projectRoot': '/standard', 'privileged': {'projectRoot': '/privileged'}},
    }}
    with pytest.raises(refresh.RefreshError, match='^PROJECT_ROOT_REFRESH_TOKEN_INVALID$'):
        refresh.refresh_registered_roots(config, repository, token)


def test_managed_ancestor_uses_the_bound_installed_snapshot(monkeypatch):
    release = Path('/opt/relay-test/releases') / ('a' * 40)
    user = pwd.getpwuid(os.getuid())
    consumer_path = Path('/etc/relay-test/consumer.json')

    def protected_snapshot(path, modes, *, group):
        assert path == release / 'deployment-config.json'
        assert modes == {0o600}
        assert group == 0
        return json.dumps({'environment': {
            'namespace': 'relay-test', 'generalRunner': {'user': user.pw_name},
        }}), None

    monkeypatch.setattr(refresh, 'read_protected', protected_snapshot)
    assert refresh.installed_managed_ancestor(consumer_path, release) == (
        Path('/var/lib/relay-test/app-server-work'), user.pw_uid)
    assert refresh.installed_managed_ancestor(Path('/etc/other/consumer.json'), release) is None


@pytest.mark.skipif(sys.platform != 'linux' or os.geteuid() != 0
                    or os.environ.get('RELAY_TEST_DISPOSABLE_PROJECT_ROOTS') != '1',
                    reason='requires an authorized disposable Linux runner for real NSS accounts')
@pytest.mark.parametrize('existing', [False, True], ids=['fresh', 'existing'])
def test_installer_owned_standard_project_root(monkeypatch, existing):
    import grp
    import uuid

    import yaml

    suffix = uuid.uuid4().hex[:10]
    server, dispatch, work_group = (f'rr-{kind}-{suffix}' for kind in ('as', 'dispatch', 'work'))
    role = Path(__file__).resolve().parents[1] / 'ansible/roles/relay_codex_runtime/tasks/app-server.yml'
    tasks = yaml.safe_load(role.read_text())
    selected = {
        'Create the dedicated App Server primary group',
        'Create the dedicated non-login App Server identity',
        'Reconcile private App Server state and the bounded shared checkout namespaces',
    }
    reconciliation = [task for task in tasks if task['name'] in selected]
    assert len(reconciliation) == len(selected)
    with tempfile.TemporaryDirectory(prefix='relay-test-project-roots-', dir='/var/lib') as directory:
        root = Path(directory)
        root.chmod(0o755)
        managed = root / 'app-server-work'
        release = root / 'releases' / ('a' * 40)
        release.mkdir(parents=True)
        snapshot = release / 'deployment-config.json'
        snapshot.write_text(json.dumps({'environment': {
            'namespace': root.name, 'generalRunner': {'user': dispatch},
        }}))
        snapshot.chmod(0o600)
        checkouts = managed / 'checkouts'
        projects = managed / 'projects'
        standard, privileged = projects / 'sample', root / 'privileged'
        play = root / 'reconcile.yml'
        variables = {
            'relay_app_server_user': server,
            'relay_app_server_group': server,
            'relay_app_server_home': str(root / 'state/home'),
            'relay_app_server_state_root': str(root / 'state'),
            'relay_app_server_codex_home': str(root / 'codex-home'),
            'relay_app_server_control_root': str(root / 'control'),
            'relay_app_server_work_root': str(managed),
            'relay_app_server_workspace_root': str(checkouts),
            'relay_app_server_config_root': str(root / 'config'),
            'relay_app_server_alternatives_root': str(root / 'alternatives'),
            'relay_app_server_identity_materialized': True,
            'relay_dispatch_user': dispatch,
            'relay_general_runner_user': dispatch,
            'relay_codex_work_group': work_group,
            'ansible_python_interpreter': sys.executable,
        }
        play.write_text(yaml.safe_dump([{'hosts': 'localhost', 'connection': 'local',
                                        'gather_facts': False, 'vars': variables,
                                        'tasks': reconciliation}]))

        def reconcile():
            subprocess.run([sys.executable, '-m', 'ansible.cli.playbook', '-i', 'localhost,', str(play)],
                           check=True, timeout=120)

        try:
            subprocess.run(['/usr/sbin/groupadd', '--system', work_group], check=True)
            subprocess.run(['/usr/sbin/useradd', '--system', '--user-group', dispatch], check=True)
            if existing:
                # Model an installation with the same established account and
                # managed path before the normal installer tasks run again.
                subprocess.run(['/usr/sbin/useradd', '--system', '--user-group', '--groups', work_group,
                                '--home-dir', variables['relay_app_server_home'],
                                '--shell', '/usr/sbin/nologin', server], check=True)
                managed.mkdir(mode=0o750)
                os.chown(managed, pwd.getpwnam(dispatch).pw_uid, pwd.getpwnam(server).pw_gid)
            reconcile()
            server_account, dispatch_account = pwd.getpwnam(server), pwd.getpwnam(dispatch)
            group_id = grp.getgrnam(work_group).gr_gid
            assert managed.stat().st_uid == dispatch_account.pw_uid
            assert group_id in os.getgrouplist(server, server_account.pw_gid)
            projects.mkdir(mode=0o750)
            os.chown(projects, 0, group_id)
            source = root / 'source'
            git(root, 'init', '--initial-branch=main', str(source))
            git(source, '-c', 'user.name=Relay fixture', '-c', 'user.email=fixture@example.invalid',
                'commit', '--allow-empty', '-m', 'Initial revision')
            before = git(source, 'rev-parse', 'HEAD')
            repository = 'example-org/sample-project'
            remote = f'https://github.com/{repository}.git'
            remotes = {}
            for target, uid, gid in [(standard, server_account.pw_uid, server_account.pw_gid), (privileged, 0, 0)]:
                bare = root / f'remote-{uid}.git'
                git(root, 'clone', '--bare', str(source), str(bare))
                git(root, 'clone', str(bare), str(target))
                git(target, 'remote', 'set-url', 'origin', remote)
                remotes[uid] = bare
                for path in [target, *target.rglob('*'), bare, *bare.rglob('*')]:
                    os.chown(path, uid, gid)
            attempt = checkouts / 'active-attempt'
            subprocess.run(['/usr/bin/mkdir', str(attempt)], user=dispatch_account.pw_uid,
                           group=dispatch_account.pw_gid, extra_groups=[], check=True)
            (attempt / 'existing-data').write_text('keep\n')

            run = subprocess.run
            def local_fetch(args, **kwargs):
                if 'fetch' in args:
                    kwargs['env'].pop('GIT_ALLOW_PROTOCOL')
                    args = [str(remotes[kwargs['user']]) if arg == remote else arg for arg in args]
                return run(args, **kwargs)

            monkeypatch.setattr(refresh.subprocess, 'run', local_fetch)
            config = {'repository': repository, 'baseBranch': 'main', 'repositoryAppServerTargets': {
                repository: {'projectRoot': str(standard), 'privileged': {'projectRoot': str(privileged)}},
            }}
            consumer_path = Path('/etc') / root.name / 'consumer.json'
            binding = refresh.installed_managed_ancestor(consumer_path, release)
            assert binding == (managed, dispatch_account.pw_uid)
            assert refresh.installed_managed_ancestor(Path('/etc/other/consumer.json'), release) is None

            def refresh_pair(ancestor=binding):
                return refresh.refresh_registered_roots(config, repository, b'fixture_token',
                                                        managed_ancestor=ancestor)

            assert refresh_pair(None)['standard'] == {'status': 'failed', 'code': 'PROJECT_ROOT_UNSAFE'}
            with monkeypatch.context() as missing_groups:
                missing_groups.setattr(refresh.os, 'getgrouplist', lambda user, gid: [gid])
                assert refresh_pair()['standard'] == {'status': 'failed', 'code': 'PROJECT_ROOT_GIT_REV_PARSE_FAILED'}
            assert git(standard, 'rev-parse', 'HEAD') == before

            def advance():
                git(source, '-c', 'user.name=Relay fixture', '-c', 'user.email=fixture@example.invalid',
                    'commit', '--allow-empty', '-m', 'Advance main')
                for uid, bare in remotes.items():
                    account = pwd.getpwuid(uid)
                    run(['/usr/bin/git', '-C', str(source), '-c', f'safe.directory={source}',
                         'push', str(bare), 'main'], user=uid, group=account.pw_gid, extra_groups=[], check=True)
                return git(source, 'rev-parse', 'HEAD')

            after = advance()
            # Give an unrelated local identity traversal and write access to
            # projects, while keeping the installer-owned ancestor non-writable.
            managed.chmod(0o751)
            projects.chmod(0o753)
            outsider = pwd.getpwnam('nobody')
            for mode in ('-w', '-x'):
                run(['/usr/bin/test', mode, str(projects)], user=outsider.pw_uid,
                    group=outsider.pw_gid, extra_groups=[], check=True)
            assert refresh_pair() == {'standard': {'status': 'failed', 'code': 'PROJECT_ROOT_UNSAFE'},
                                      'privileged': {'status': 'updated', 'revision': after}}
            projects.chmod(0o750)
            assert refresh_pair() == {'standard': {'status': 'updated', 'revision': after},
                                      'privileged': {'status': 'unchanged', 'revision': after}}
            reconcile()
            after = advance()
            assert refresh_pair() == dict.fromkeys(('standard', 'privileged'),
                                                   {'status': 'updated', 'revision': after})
            assert refresh_pair() == dict.fromkeys(('standard', 'privileged'),
                                                   {'status': 'unchanged', 'revision': after})
            assert (attempt / 'existing-data').read_text() == 'keep\n'
            run(['/usr/bin/test', '-w', str(checkouts)], user=dispatch_account.pw_uid,
                group=dispatch_account.pw_gid, extra_groups=[], check=True)
        finally:
            for name in (server, dispatch):
                if any(account.pw_name == name for account in pwd.getpwall()):
                    subprocess.run(['/usr/sbin/userdel', name], check=True)
            for name in (server, dispatch, work_group):
                if any(group.gr_name == name for group in grp.getgrall()):
                    subprocess.run(['/usr/sbin/groupdel', name], check=True)
