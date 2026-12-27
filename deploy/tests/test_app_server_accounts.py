"""Lifetime NSS sources are private to the installation and have no size cap."""
import importlib.util
import os
from pathlib import Path
import tempfile

import pytest

FILE = Path(__file__).parents[1] / 'ansible/roles/relay_codex_runtime/files/relay-app-server-accounts.py'
SPEC = importlib.util.spec_from_file_location('account_view', FILE)
view = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(view)


def test_live_owner_never_mutates_or_creates_its_pinned_source(tmp_path):
    missing = tmp_path / 'absent'
    assert view.refresh(missing, source=tmp_path, in_use=True) is False
    assert not missing.exists()


@pytest.mark.skipif(os.geteuid() != 0, reason='protected root-owned snapshot parents require disposable root TEST')
def test_root_snapshot_lifetime_permissions_and_large_nss():
    with tempfile.TemporaryDirectory(prefix='relay-accounts-', dir='/run') as directory:
        root = Path(directory)
        source, target = root / 'source', root / 'snapshot'
        source.mkdir(mode=0o700)
        target.mkdir(mode=0o700)
        (source / 'passwd').write_text('fixture:x:1001:1001::/:/usr/sbin/nologin\n')
        data = ''.join(f'fixture{i}:x:{10000+i}:\n' for i in range(60000))
        assert len(data) > 1024 * 1024
        (source / 'group').write_text(data)
        (source / 'passwd').chmod(0o640)
        (source / 'group').chmod(0o644)
        assert view.refresh(target, source=source)
        before = (target / 'group').stat()
        assert (target / 'group').read_text() == data
        assert (target / 'passwd').stat().st_mode & 0o777 == 0o640
        assert view.refresh(target, source=source) is False
        replacement = source / 'new-group'
        replacement.write_text(data + 'neighbor:x:999999:\n')
        replacement.replace(source / 'group')
        assert view.refresh(target, source=source, in_use=True) is False
        assert (target / 'group').stat().st_ino == before.st_ino
        assert (target / 'group').stat().st_nlink == 1
        assert view.refresh(target, source=source)
        assert (target / 'group').read_bytes() == (source / 'group').read_bytes()
        assert (target / 'group').stat().st_nlink == 1
        (target / 'passwd').unlink()
        (target / 'passwd').symlink_to(source / 'passwd')
        with pytest.raises(ValueError):
            view.refresh(target, source=source)
