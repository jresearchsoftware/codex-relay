"""Fast-forward registered Project Roots using their existing Unix identities."""

import base64
import fcntl
import json
import os
from pathlib import Path
import pwd
import re
import stat
import subprocess
import sys

from installed_config import read_protected


class RefreshError(ValueError):
    pass


def check(condition, code):
    if not condition:
        raise RefreshError(code)


def refresh_project_root(root, branch, remote, *, privileged, token, managed_ancestor=None):
    root = Path(root)
    check(root.is_absolute() and root.resolve() == root and root.is_dir(), 'PROJECT_ROOT_UNAVAILABLE')
    owner = root.stat()
    check((owner.st_uid == 0) == privileged, 'PROJECT_ROOT_OWNER_MISMATCH')
    for path in [*reversed(root.parents), root]:
        entry = path.lstat()
        # The trusted installer assigns this one standard ancestor to dispatch.
        allowed_owner = entry.st_uid in (0, owner.st_uid) or (
            not privileged and path != root and managed_ancestor == (path, entry.st_uid))
        check(stat.S_ISDIR(entry.st_mode) and allowed_owner and not entry.st_mode & 0o022, 'PROJECT_ROOT_UNSAFE')
    metadata = root / '.git'
    entry = metadata.lstat()
    check(stat.S_ISDIR(entry.st_mode) and entry.st_uid == owner.st_uid and not entry.st_mode & 0o022,
          'PROJECT_ROOT_METADATA_UNSAFE')
    user = pwd.getpwuid(owner.st_uid)
    supplementary_groups = [] if privileged else [
        gid for gid in os.getgrouplist(user.pw_name, user.pw_gid) if gid != user.pw_gid]

    def git(*args, expected=(0,), fetch=False):
        env = {'PATH': '/usr/bin:/bin', 'HOME': user.pw_dir, 'GIT_TERMINAL_PROMPT': '0',
               'GIT_NO_REPLACE_OBJECTS': '1', 'LC_ALL': 'C'}
        options = []
        if fetch:
            header = f'http.{remote}.extraHeader'
            options = ['-c', f'{header}=', f'--config-env={header}=RELAY_REFRESH_AUTHORIZATION',
                       '-c', f'http.{remote}.followRedirects=false',
                       '-c', f'http.{remote}.sslVerify=true', '-c', 'credential.helper=',
                       '-c', f'credential.{remote}.helper=']
            encoded = base64.b64encode(b'x-access-token:' + token).decode('ascii')
            # Git reads the header value from the fetch environment, including
            # when it invokes its HTTPS transport.
            env.update(GIT_ALLOW_PROTOCOL='https', GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL='/dev/null',
                       RELAY_REFRESH_AUTHORIZATION='Authorization: Basic ' + encoded)
        result = subprocess.run(
            ['/usr/bin/git', '-C', str(root), '-c', 'core.hooksPath=/dev/null', '-c', 'core.fsmonitor=false',
             '-c', 'submodule.recurse=false', '-c', 'maintenance.auto=false', '-c', 'gc.auto=0',
             *options, *args],
            env=env,
            user=user.pw_uid, group=user.pw_gid, extra_groups=supplementary_groups, stdin=subprocess.DEVNULL,
            capture_output=True, text=True, timeout=120)
        check(result.returncode in expected, 'PROJECT_ROOT_GIT_' + args[0].upper().replace('-', '_') + '_FAILED')
        return result.stdout.strip()

    def verify():
        check(git('rev-parse', '--show-toplevel') == str(root), 'PROJECT_ROOT_WORKTREE_MISMATCH')
        check(git('remote', 'get-url', '--all', 'origin') in {remote, remote.removesuffix('.git')},
              'PROJECT_ROOT_REMOTE_MISMATCH')
        check(git('symbolic-ref', '--quiet', 'HEAD', expected=(0, 1)) == f'refs/heads/{branch}',
              'PROJECT_ROOT_WRONG_BRANCH')
        check(not git('status', '--porcelain=v1', '--untracked-files=all'), 'PROJECT_ROOT_DIRTY')
        state_files = ('MERGE_HEAD', 'CHERRY_PICK_HEAD', 'REVERT_HEAD', 'rebase-merge', 'rebase-apply', 'sequencer')
        check(not any((metadata / name).exists() for name in state_files), 'PROJECT_ROOT_OPERATION_ACTIVE')

    fd = os.open(metadata, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        verify()
        previous = git('rev-parse', 'HEAD')
        git('fetch', '--no-tags', '--no-write-fetch-head', '--no-recurse-submodules', '--refmap=',
            remote, f'refs/heads/{branch}:refs/remotes/origin/{branch}', fetch=True)
        current = git('rev-parse', f'refs/remotes/origin/{branch}')
        verify()
        check(git('rev-parse', 'HEAD') == previous, 'PROJECT_ROOT_HEAD_CHANGED')
        git('merge-base', '--is-ancestor', previous, current)
        git('merge', '--ff-only', '--no-autostash', '--no-overwrite-ignore', current)
        check(git('rev-parse', 'HEAD') == current, 'PROJECT_ROOT_HEAD_CHANGED')
        return {'status': 'unchanged' if previous == current else 'updated', 'revision': current}
    finally:
        os.close(fd)


def refresh_registered_roots(config, repository, token, *, managed_ancestor=None):
    targets = config.get('repositoryAppServerTargets', {}).get(repository, {})
    branch = config.get('baseBranch')
    repositories = config.get('repositories', [config.get('repository')])
    check(repository in repositories and branch == 'main', 'PROJECT_ROOT_REPOSITORY_NOT_CONFIGURED')
    privileged = targets.get('privileged', {})
    check(targets.get('projectRoot') and privileged.get('projectRoot'), 'PROJECT_ROOT_PAIR_NOT_CONFIGURED')
    check(re.fullmatch(rb'[!-~]{1,4096}', token), 'PROJECT_ROOT_REFRESH_TOKEN_INVALID')
    remote = f'https://github.com/{repository}.git'
    results = {}
    for environment, target in [('standard', targets), ('privileged', privileged)]:
        root = target.get('projectRoot')
        try:
            results[environment] = refresh_project_root(
                root, branch, remote, privileged=environment == 'privileged', token=token,
                managed_ancestor=managed_ancestor)
        except RefreshError as error:
            results[environment] = {'status': 'failed', 'code': str(error)}
        except BlockingIOError:
            results[environment] = {'status': 'failed', 'code': 'PROJECT_ROOT_REFRESH_ACTIVE'}
        except (OSError, KeyError, subprocess.SubprocessError):
            results[environment] = {'status': 'failed', 'code': 'PROJECT_ROOT_UNAVAILABLE'}
    return results


def installed_managed_ancestor(consumer_path, release):
    # These are the inputs used by config.compile_inputs and app-server.yml
    # to install the standard App Server work directory.
    try:
        raw, _ = read_protected(release / 'deployment-config.json', {0o600}, group=0)
        environment = json.loads(raw)['environment']
        namespace = environment['namespace']
        if consumer_path != Path('/etc') / namespace / 'consumer.json' or namespace != release.parent.parent.name:
            return None
        dispatch = pwd.getpwnam(environment['generalRunner']['user'])
        return Path('/var/lib') / namespace / 'app-server-work', dispatch.pw_uid
    except (OSError, ValueError, KeyError, TypeError):
        # Without a protected binding, retain the root/checkout-owner checks.
        return None


def main():
    if os.geteuid() != 0 or len(sys.argv) != 3 or not re.fullmatch(
            r'[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9_.-]+', sys.argv[2]):
        raise SystemExit('PROJECT_ROOT_REFRESH_ARGUMENTS_INVALID')
    try:
        consumer_path = Path(sys.argv[1])
        config = json.loads(read_protected(consumer_path, {0o644, 0o640, 0o600}, group=0)[0])
        token = sys.stdin.buffer.readline(4098)
        check(token.endswith(b'\n'), 'PROJECT_ROOT_REFRESH_TOKEN_INVALID')
        managed_ancestor = installed_managed_ancestor(consumer_path, Path(__file__).resolve().parents[2])
        results = refresh_registered_roots(config, sys.argv[2], token[:-1], managed_ancestor=managed_ancestor)
    except RefreshError as error:
        raise SystemExit(str(error)) from None
    except (ValueError, OSError):
        raise SystemExit('PROJECT_ROOT_REFRESH_CONFIGURATION_UNAVAILABLE') from None
    print(json.dumps(results, sort_keys=True))
    return any(result['status'] == 'failed' for result in results.values())


if __name__ == '__main__':
    sys.exit(main())
