"""An interrupted Native Apply preserves its original deployment identity."""
import json
import os
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).parents[1]))
import native_operation as operation


@pytest.fixture
def record():
    # Native deployment records require protected ancestors; /run also works
    # for an ordinary caller's private owned fixture through owner_uid.
    import tempfile
    with tempfile.TemporaryDirectory(prefix='relay-native-operation-', dir='/run' if os.getuid() == 0 else None) as root:
        yield Path(root) / 'production-operation.json'


def test_interrupted_apply_retains_original_identity_and_service_intent(record):
    state = {'example.service': {'active': True, 'enabled': False}}
    first = operation.begin(record, 'a' * 40, 'b' * 40, state, config_digest='d' * 64)
    assert operation.read(record) == first
    with pytest.raises(ValueError, match='PENDING_INSPECT_BEFORE_RECOVERY'):
        operation.begin(record, 'a' * 40, 'b' * 40, state, config_digest='d' * 64)
    resumed = operation.begin(record, 'a' * 40, 'a' * 40, {}, config_digest='d' * 64, recover=first['operationId'])
    assert resumed == first
    with pytest.raises(ValueError, match='PENDING_INSPECT_BEFORE_RECOVERY'):
        operation.begin(record, 'c' * 40, 'b' * 40, {}, config_digest='d' * 64, recover=first['operationId'])
    operation.complete(record, first)
    assert not record.exists()


@pytest.mark.parametrize('fault', ['symlink', 'hardlink', 'writable', 'malformed', 'legacy-operation'])
def test_unknown_or_unsafe_operation_cannot_be_overwritten(record, fault):
    value = operation.begin(record, 'a' * 40, 'b' * 40, {}, config_digest='d' * 64)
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
        operation.begin(record, 'a' * 40, 'b' * 40, {}, config_digest='d' * 64, recover=value['operationId'])
    assert record.read_bytes() == before


def test_completion_is_bound_to_the_exact_original_record(record):
    value = operation.begin(record, 'a' * 40, 'none', {}, config_digest='d' * 64)
    changed = {**value, 'previousRevision': 'b' * 40}
    with pytest.raises(ValueError, match='RECORD_CHANGED'):
        operation.complete(record, changed)
    assert operation.read(record) == value


def test_no_synthetic_recovery_or_execution_fields_are_accepted(record):
    with pytest.raises(ValueError, match='RECOVERY_RECORD_MISSING'):
        operation.begin(record, 'a' * 40, 'none', {}, config_digest='d' * 64, recover='c' * 36)
    value = operation.begin(record, 'a' * 40, 'none', {}, config_digest='d' * 64)
    with pytest.raises(ValueError, match='RECORD_INVALID'):
        operation.atomic(record, {**value, 'task': 414})
