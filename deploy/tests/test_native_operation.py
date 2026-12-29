"""An interrupted Native Apply preserves its original deployment identity."""
import json
import os
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).parents[1]))
import native_operation as operation

OWNER_UID = os.geteuid()


@pytest.fixture
def record(monkeypatch):
    """Use real fixture inodes; model only external ancestors for non-root.

    The runtime requires every ancestor, including /, to have owner_uid. An
    ordinary CI user cannot own /. Its test namespace therefore supplies
    protected metadata only for ancestors outside the private fixture. All
    fixture directories/files, modes, owners, links and descriptor reads remain
    real. Root qualification uses the actual protected /run path without a model.
    """
    import tempfile
    with tempfile.TemporaryDirectory(prefix='relay-native-operation-', dir='/run' if OWNER_UID == 0 else None) as name:
        root = Path(name)
        if OWNER_UID != 0:
            external_ancestors = set(root.parents)

            class FixturePath(type(root)):
                def lstat(self):
                    info = super().lstat()
                    if self in external_ancestors:
                        fields = list(info)
                        fields[0] &= ~0o022
                        fields[4] = OWNER_UID
                        return os.stat_result(fields)
                    return info

            monkeypatch.setattr(operation, 'Path', FixturePath)
        yield root / 'production-operation.json'


def test_interrupted_apply_retains_original_identity_and_service_intent(record):
    state = {'example.service': {'active': True, 'enabled': False}}
    first = operation.begin(record, 'a' * 40, 'b' * 40, state, config_digest='d' * 64, owner_uid=OWNER_UID)
    assert operation.read(record, owner_uid=OWNER_UID) == first
    with pytest.raises(ValueError, match='PENDING_INSPECT_BEFORE_RECOVERY'):
        operation.begin(record, 'a' * 40, 'b' * 40, state, config_digest='d' * 64, owner_uid=OWNER_UID)
    resumed = operation.begin(record, 'a' * 40, 'a' * 40, {}, config_digest='d' * 64,
                              recover=first['operationId'], owner_uid=OWNER_UID)
    assert resumed == first
    for target, digest, recovery in [('c' * 40, 'd' * 64, first['operationId']),
                                     ('a' * 40, 'e' * 64, first['operationId']),
                                     ('a' * 40, 'd' * 64, '00000000-0000-4000-8000-000000000000')]:
        with pytest.raises(ValueError, match='PENDING_INSPECT_BEFORE_RECOVERY'):
            operation.begin(record, target, 'b' * 40, {}, config_digest=digest,
                            recover=recovery, owner_uid=OWNER_UID)
        assert operation.read(record, owner_uid=OWNER_UID) == first
    operation.complete(record, first, owner_uid=OWNER_UID)
    assert not record.exists()


@pytest.mark.parametrize('fault', ['symlink', 'hardlink', 'writable', 'malformed', 'legacy-operation'])
def test_unknown_or_unsafe_operation_cannot_be_overwritten(record, fault):
    value = operation.begin(record, 'a' * 40, 'b' * 40, {}, config_digest='d' * 64, owner_uid=OWNER_UID)
    if fault == 'symlink':
        actual = record.with_name('actual')
        record.rename(actual)
        record.symlink_to(actual)
    elif fault == 'hardlink':
        os.link(record, record.with_name('alias'))
    elif fault == 'writable':
        record.chmod(0o666)
    elif fault == 'malformed':
        record.write_text('{')
    else:
        record.write_text(json.dumps({'schemaVersion': '1', 'state': 'RECOVERY_REQUIRED',
                                     'phase': 'apply', 'target_head': 'a' * 40}))
    before = record.read_bytes()
    with pytest.raises((ValueError, OSError)):
        operation.begin(record, 'a' * 40, 'b' * 40, {}, config_digest='d' * 64,
                        recover=value['operationId'], owner_uid=OWNER_UID)
    assert record.read_bytes() == before


def test_actual_record_owner_is_checked_even_in_the_nonroot_namespace(record):
    value = operation.begin(record, 'a' * 40, 'none', {}, config_digest='d' * 64, owner_uid=OWNER_UID)
    assert record.lstat().st_uid == OWNER_UID
    before = record.read_bytes()
    with pytest.raises(ValueError, match='PATH_UNSAFE'):
        operation.read(record, owner_uid=OWNER_UID + 1)
    with pytest.raises(ValueError, match='PATH_UNSAFE'):
        operation.complete(record, value, owner_uid=OWNER_UID + 1)
    assert record.read_bytes() == before


@pytest.mark.parametrize('fault', ['writable', 'symlink'])
def test_real_unsafe_fixture_ancestor_cannot_be_hidden_by_the_namespace_model(record, fault):
    directory = record.parent / 'protected'
    directory.mkdir(mode=0o700)
    nested = directory / record.name
    value = operation.begin(nested, 'a' * 40, 'none', {}, config_digest='d' * 64, owner_uid=OWNER_UID)
    if fault == 'writable':
        directory.chmod(0o770)
    else:
        actual = directory.with_name('original')
        directory.rename(actual)
        directory.symlink_to(actual)
    before = nested.read_bytes()
    with pytest.raises(ValueError, match='PATH_UNSAFE'):
        operation.read(nested, owner_uid=OWNER_UID)
    with pytest.raises(ValueError, match='PATH_UNSAFE'):
        operation.begin(nested, 'a' * 40, 'none', {}, config_digest='d' * 64,
                        recover=value['operationId'], owner_uid=OWNER_UID)
    assert nested.read_bytes() == before


def test_completion_is_bound_to_the_exact_original_record(record):
    value = operation.begin(record, 'a' * 40, 'none', {}, config_digest='d' * 64, owner_uid=OWNER_UID)
    changed = {**value, 'previousRevision': 'b' * 40}
    with pytest.raises(ValueError, match='RECORD_CHANGED'):
        operation.complete(record, changed, owner_uid=OWNER_UID)
    assert operation.read(record, owner_uid=OWNER_UID) == value


def test_no_synthetic_recovery_or_execution_fields_are_accepted(record):
    with pytest.raises(ValueError, match='RECOVERY_RECORD_MISSING'):
        operation.begin(record, 'a' * 40, 'none', {}, config_digest='d' * 64, recover='c' * 36, owner_uid=OWNER_UID)
    value = operation.begin(record, 'a' * 40, 'none', {}, config_digest='d' * 64, owner_uid=OWNER_UID)
    with pytest.raises(ValueError, match='RECORD_INVALID'):
        operation.atomic(record, {**value, 'task': 414}, owner_uid=OWNER_UID)
