"""Disposable Git roots exercise refresh under each target's own Unix identity."""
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
