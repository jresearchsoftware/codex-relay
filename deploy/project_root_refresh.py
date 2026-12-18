"""Fast-forward registered Project Roots using their existing Unix identities."""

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


def refresh_project_root(root, branch, remote, *, privileged):
    root = Path(root)
    check(root.is_absolute() and root.resolve() == root and root.is_dir(), 'PROJECT_ROOT_UNAVAILABLE')
    owner = root.stat()
    check((owner.st_uid == 0) == privileged, 'PROJECT_ROOT_OWNER_MISMATCH')
    for path in [root, *root.parents]:
        entry = path.stat()
        check(entry.st_uid in (0, owner.st_uid) and not entry.st_mode & 0o022, 'PROJECT_ROOT_UNSAFE')
    metadata = root / '.git'
    entry = metadata.lstat()
    check(stat.S_ISDIR(entry.st_mode) and entry.st_uid == owner.st_uid and not entry.st_mode & 0o022,
          'PROJECT_ROOT_METADATA_UNSAFE')
    user = pwd.getpwuid(owner.st_uid)

    def git(*args, expected=(0,)):
        result = subprocess.run(
            ['/usr/bin/git', '-C', str(root), '-c', 'core.hooksPath=/dev/null', '-c', 'core.fsmonitor=false',
             '-c', 'submodule.recurse=false', '-c', 'maintenance.auto=false', '-c', 'gc.auto=0', *args],
            env={'PATH': '/usr/bin:/bin', 'HOME': user.pw_dir, 'GIT_TERMINAL_PROMPT': '0',
                 'GIT_NO_REPLACE_OBJECTS': '1', 'LC_ALL': 'C'},
            user=user.pw_uid, group=user.pw_gid, extra_groups=[], stdin=subprocess.DEVNULL,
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
        git('fetch', '--no-tags', '--no-write-fetch-head', '--no-recurse-submodules', 'origin',
            f'refs/heads/{branch}:refs/remotes/origin/{branch}')
        current = git('rev-parse', f'refs/remotes/origin/{branch}')
        verify()
        check(git('rev-parse', 'HEAD') == previous, 'PROJECT_ROOT_HEAD_CHANGED')
        git('merge-base', '--is-ancestor', previous, current)
        git('merge', '--ff-only', '--no-autostash', '--no-overwrite-ignore', current)
        check(git('rev-parse', 'HEAD') == current, 'PROJECT_ROOT_HEAD_CHANGED')
        return {'status': 'unchanged' if previous == current else 'updated', 'revision': current}
    finally:
        os.close(fd)


def refresh_registered_roots(config, repository):
    targets = config.get('repositoryAppServerTargets', {}).get(repository, {})
    branch = config.get('baseBranch')
    repositories = config.get('repositories', [config.get('repository')])
    check(repository in repositories and branch == 'main', 'PROJECT_ROOT_REPOSITORY_NOT_CONFIGURED')
    privileged = targets.get('privileged', {})
    check(targets.get('projectRoot') and privileged.get('projectRoot'), 'PROJECT_ROOT_PAIR_NOT_CONFIGURED')
    remote = f'https://github.com/{repository}.git'
    results = {}
    for environment, target in [('standard', targets), ('privileged', privileged)]:
        root = target.get('projectRoot')
        try:
            results[environment] = refresh_project_root(root, branch, remote, privileged=environment == 'privileged')
        except RefreshError as error:
            results[environment] = {'status': 'failed', 'code': str(error)}
        except BlockingIOError:
            results[environment] = {'status': 'failed', 'code': 'PROJECT_ROOT_REFRESH_ACTIVE'}
        except (OSError, KeyError, subprocess.SubprocessError):
            results[environment] = {'status': 'failed', 'code': 'PROJECT_ROOT_UNAVAILABLE'}
    return results


def main():
    if os.geteuid() != 0 or len(sys.argv) != 3 or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9_.-]+', sys.argv[2]):
        raise SystemExit('PROJECT_ROOT_REFRESH_ARGUMENTS_INVALID')
    try:
        config = json.loads(read_protected(Path(sys.argv[1]), {0o640, 0o600})[0])
        results = refresh_registered_roots(config, sys.argv[2])
    except RefreshError as error:
        raise SystemExit(str(error)) from None
    except (ValueError, OSError):
        raise SystemExit('PROJECT_ROOT_REFRESH_CONFIGURATION_UNAVAILABLE') from None
    print(json.dumps(results, sort_keys=True))
    return any(result['status'] == 'failed' for result in results.values())


if __name__ == '__main__':
    sys.exit(main())
