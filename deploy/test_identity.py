"""Test-only real identities; never change accounts or checkout permissions."""
import grp
import os
from pathlib import Path
import pwd
import re
import tempfile
from types import SimpleNamespace

import pytest


@pytest.fixture
def ordinary_tmp_path(tmp_path):
    if os.geteuid():
        yield tmp_path
    else:
        # A root suite's private TMPDIR and /root checkout stay inaccessible.
        with tempfile.TemporaryDirectory(prefix='relay-ordinary-', dir='/tmp') as directory:
            yield Path(directory)


def ordinary_identity():
    """Select a nonroot UID; preserve an ordinary caller's actual GID."""
    account = pwd.getpwuid(os.geteuid()) if os.geteuid() else pwd.getpwnam('nobody')
    gid = os.getegid() if os.geteuid() else account.pw_gid
    assert account.pw_uid > 0, 'an actual unprivileged test identity is required'
    return SimpleNamespace(pw_uid=account.pw_uid, pw_gid=gid, pw_name=account.pw_name)


def process_identity(account):
    """subprocess applies groups before dropping GID/UID, or reports failure."""
    if os.geteuid():
        assert (os.geteuid(), os.getegid()) == (account.pw_uid, account.pw_gid)
        return {}
    return {'user': account.pw_uid, 'group': account.pw_gid, 'extra_groups': []}


def unprivileged_environment(account, directory):
    """Keep ambient root credentials out of newly unprivileged children."""
    if os.geteuid():
        return None  # The ordinary caller keeps its existing environment.
    return {'PATH': os.environ.get('PATH', '/usr/bin:/bin'),
            'LANG': 'C.UTF-8', 'LC_ALL': 'C.UTF-8',
            'USER': account.pw_name, 'LOGNAME': account.pw_name,
            'HOME': str(directory), 'TMPDIR': str(directory), 'PYTHONDONTWRITEBYTECODE': '1'}


def own_fixture(path, account):
    """Transfer only a freshly created fixture, preserving deliberate bad modes."""
    if os.geteuid():
        return
    path = Path(path)
    for directory, directories, files in os.walk(path, followlinks=False):
        for name in [*directories, *files]:
            os.chown(Path(directory) / name, account.pw_uid, account.pw_gid, follow_symlinks=False)
    os.chown(path, account.pw_uid, account.pw_gid)


def launch_group():
    """A real primary GID accepted by deployment's identity syntax."""
    groups = [grp.getgrgid(os.getgid())] if os.geteuid() else grp.getgrall()
    for group in groups:
        if group.gr_gid > 0 and re.fullmatch(r'[a-z][a-z0-9-]{0,30}', group.gr_name):
            return group
    if os.geteuid():
        pytest.skip('current primary group cannot exercise the launcher boundary; '
                    'selecting a compatible nonzero primary GID requires privilege')
    raise AssertionError('a real nonzero primary group with deployment identity syntax is required')
