"""Selector policy; permission and launcher cases exercise the real OS separately."""
from pathlib import Path
import os
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import test_identity as identity
from test_identity import ordinary_tmp_path
import test_writer_repositories as repository_cases


def test_ordinary_identity_preserves_actual_gid_zero(monkeypatch):
    with monkeypatch.context() as patch:
        patch.setattr(identity.os, 'geteuid', lambda: 65534)
        patch.setattr(identity.os, 'getegid', lambda: 0)
        patch.setattr(identity.pwd, 'getpwuid', lambda uid: SimpleNamespace(
            pw_uid=uid, pw_gid=1234, pw_name='ordinary'))
        account = identity.ordinary_identity()
    assert vars(account) == {'pw_uid': 65534, 'pw_gid': 0, 'pw_name': 'ordinary'}


def test_root_child_environment_excludes_ambient_values_and_keeps_ordinary_environment(monkeypatch):
    with monkeypatch.context() as patch:
        patch.setenv('ROOT_ONLY_SENTINEL', 'synthetic-parent-value')
        patch.setattr(identity.os, 'geteuid', lambda: 0)
        env = identity.unprivileged_environment(SimpleNamespace(pw_name='ordinary'), '/fixture')
        assert 'ROOT_ONLY_SENTINEL' not in env
        assert env['USER'] == env['LOGNAME'] == 'ordinary'
        assert env['HOME'] == env['TMPDIR'] == '/fixture'
        patch.setattr(identity.os, 'geteuid', lambda: 65534)
        assert identity.unprivileged_environment(SimpleNamespace(pw_name='ordinary'), '/fixture') is None


@pytest.mark.parametrize('gid,name', [(0, 'root'), (1234, 'ordinary_group')])
def test_ordinary_launcher_reports_unavailable_group_transition(monkeypatch, gid, name):
    with monkeypatch.context() as patch:
        patch.setattr(identity.os, 'geteuid', lambda: 65534)
        patch.setattr(identity.os, 'getgid', lambda: gid)
        patch.setattr(identity.grp, 'getgrgid', lambda value: SimpleNamespace(gr_gid=value, gr_name=name))
        patch.setattr(identity.grp, 'getgrall', lambda: pytest.fail('ordinary caller cannot select another GID'))
        with pytest.raises(pytest.skip.Exception, match='requires privilege'):
            identity.launch_group()


def test_root_can_select_group_despite_incompatible_nonzero_primary_gid(monkeypatch):
    chosen = SimpleNamespace(gr_gid=2345, gr_name='eligible-group')
    with monkeypatch.context() as patch:
        patch.setattr(identity.os, 'geteuid', lambda: 0)
        patch.setattr(identity.os, 'getgid', lambda: 1234)
        patch.setattr(identity.grp, 'getgrgid', lambda value: SimpleNamespace(gr_gid=value, gr_name='bad_group'))
        patch.setattr(identity.grp, 'getgrall', lambda: [chosen])
        assert identity.launch_group() is chosen


def test_root_missing_eligible_group_is_a_failure(monkeypatch):
    with monkeypatch.context() as patch:
        patch.setattr(identity.os, 'geteuid', lambda: 0)
        patch.setattr(identity.grp, 'getgrall', lambda: [SimpleNamespace(gr_gid=0, gr_name='root')])
        with pytest.raises(AssertionError, match='real nonzero primary group'):
            identity.launch_group()


@pytest.mark.skipif(sys.platform != 'linux' or os.geteuid() != 0,
                    reason='requires native root to select a different real child UID and primary GID')
def test_root_repository_fixture_chooses_nonzero_child_group(monkeypatch, ordinary_tmp_path):
    account = identity.ordinary_identity()
    account.pw_gid = 0  # Fixture input; the child must receive a real compatible GID.
    with monkeypatch.context() as patch:
        patch.setattr(repository_cases, 'ordinary_identity', lambda: account)
        repository_cases.test_installed_launcher_binds_actual_user_to_repository_before_credential_access(
            ordinary_tmp_path)
    assert account.pw_gid > 0
