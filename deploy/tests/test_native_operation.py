"""An interrupted Native Apply preserves its original deployment identity."""
import copy
import hashlib
import json
import os
from pathlib import Path
import stat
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
        yield root / 'example-production-operation.json'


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


def desired(raw=' {"environment":{"namespace":"example"},"setting": "desired", "label": "тест"}\n',
            *, target='a' * 40, consumer=None):
    digest = hashlib.sha256(raw.encode()).hexdigest()
    return {'configRaw': raw, 'receipt': {'source': 'owner-file', 'product_sha': target,
            'config_sha256': digest, 'workflow_run_id': 101},
            'consumerRevision': consumer, 'requestedRevision': 'main'}


def begin_inputs(record, data=None, *, target='a' * 40):
    data = desired(target=target) if data is None else data
    return operation.begin(record, target, target,
        {'example.service': {'active': True, 'enabled': False}},
        config_digest=hashlib.sha256(data['configRaw'].encode()).hexdigest(),
        previous_config='{"setting":"previous"}\n', desired_inputs=data, owner_uid=OWNER_UID)


@pytest.mark.parametrize('consumer', [None, 'c' * 40])
def test_exact_desired_input_is_separate_from_same_sha_previous_config(record, consumer):
    data = desired(consumer=consumer)
    value = begin_inputs(record, data)
    snapshot = operation.inputs_path(record)
    frame = json.loads(snapshot.read_bytes())
    assert snapshot == record.with_name(record.name + '.inputs.json')
    assert stat.S_IMODE(snapshot.lstat().st_mode) == 0o600 and snapshot.lstat().st_uid == OWNER_UID
    assert frame == {'kind': 'native-deployment-inputs', 'schemaVersion': 1,
        'operationId': value['operationId'], 'target_head': value['target_head'],
        'configSha256': value['configSha256'], 'data': data}
    assert value['previousRevision'] == value['target_head'] == 'a' * 40
    assert value['previousConfig'] != data['configRaw']
    assert operation.read_inputs(record, value, owner_uid=OWNER_UID) == data
    # Neither schema v2 nor its established serialization gains a field.
    assert record.read_bytes() == (json.dumps(value, sort_keys=True, ensure_ascii=False) + '\n').encode()
    assert set(value) == {'schemaVersion', 'state', 'phase', 'target_head', 'operationId',
                         'configSha256', 'previousRevision', 'previousActive', 'previousConfig'}


def test_recovery_keeps_original_input_bytes_despite_fresh_transport_receipt(record):
    data = desired(consumer='c' * 40)
    value = begin_inputs(record, data)
    snapshot = operation.inputs_path(record)
    before = record.read_bytes(), snapshot.read_bytes(), operation.stamp(snapshot.lstat())
    fresh = copy.deepcopy(data)
    fresh['receipt'].update(workflow_run_id=731, action='recover')
    fresh['consumerRevision'] = 'e' * 40
    fresh['requestedRevision'] = 'a' * 40
    resumed = operation.begin(record, 'a' * 40, 'b' * 40, {}, config_digest=value['configSha256'],
        previous_config='{"different":"observation"}', desired_inputs=fresh,
        recover=value['operationId'], owner_uid=OWNER_UID)
    assert resumed == value
    assert (record.read_bytes(), snapshot.read_bytes(), operation.stamp(snapshot.lstat())) == before
    assert operation.read_inputs(record, resumed, owner_uid=OWNER_UID) == data


def test_old_pending_record_without_snapshot_stays_compatible_and_does_not_invent_input(record):
    data = desired()
    value = operation.begin(record, 'a' * 40, 'none', {}, config_digest=data['receipt']['config_sha256'],
                            owner_uid=OWNER_UID)
    assert operation.read_inputs(record, value, owner_uid=OWNER_UID) is None
    before = record.read_bytes()
    assert operation.begin(record, 'a' * 40, 'a' * 40, {}, config_digest=value['configSha256'],
        recover=value['operationId'], desired_inputs=data, owner_uid=OWNER_UID) == value
    assert record.read_bytes() == before and not operation.inputs_path(record).exists()
    operation.complete(record, value, owner_uid=OWNER_UID)
    assert not record.exists()


def test_snapshot_is_file_and_directory_durable_before_the_record(record, monkeypatch):
    events = []
    real_sync, real_replace = os.fsync, os.replace
    def sync(descriptor):
        events.append(('fsync', 'directory' if stat.S_ISDIR(os.fstat(descriptor).st_mode) else 'file'))
        return real_sync(descriptor)
    def replace(source, destination):
        events.append(('replace', Path(destination).name))
        return real_replace(source, destination)
    monkeypatch.setattr(os, 'fsync', sync)
    monkeypatch.setattr(os, 'replace', replace)
    begin_inputs(record)
    assert events == [('fsync', 'file'), ('replace', operation.inputs_path(record).name),
        ('fsync', 'directory'), ('fsync', 'file'), ('replace', record.name), ('fsync', 'directory')]


def test_interruption_after_input_commit_retries_with_new_uuid_without_adopting_orphan(record, monkeypatch):
    data = desired()
    atomic = operation.atomic
    def interrupt(path, value, **kwargs):
        assert not record.exists()
        assert operation.read_inputs(record, value, owner_uid=OWNER_UID) == data
        raise InterruptedError('modeled crash after durable inputs, before record commit')
    monkeypatch.setattr(operation, 'atomic', interrupt)
    with pytest.raises(InterruptedError):
        begin_inputs(record, data)
    snapshot = operation.inputs_path(record)
    orphan = json.loads(snapshot.read_bytes())
    assert not record.exists() and stat.S_IMODE(snapshot.stat().st_mode) == 0o600
    monkeypatch.setattr(operation, 'atomic', atomic)
    value = begin_inputs(record, data)
    assert value['operationId'] != orphan['operationId']
    assert operation.read_inputs(record, value, owner_uid=OWNER_UID) == data


def test_failed_input_commit_cannot_create_a_pending_operation(record, monkeypatch):
    replace = os.replace
    def interrupt(source, destination):
        if Path(destination) == operation.inputs_path(record):
            raise InterruptedError('modeled input rename failure')
        return replace(source, destination)
    monkeypatch.setattr(os, 'replace', interrupt)
    with pytest.raises(InterruptedError):
        begin_inputs(record)
    assert not record.exists() and not operation.inputs_path(record).exists()
    assert list(record.parent.iterdir()) == []


def test_completed_operation_orphan_is_reclaimed_for_a_new_pair_and_uuid(record, monkeypatch):
    value = begin_inputs(record)
    sync_directory = operation._sync_directory
    def interrupt(path):
        sync_directory(path)
        assert not record.exists()
        raise InterruptedError('modeled crash after durable completion, before input cleanup')
    monkeypatch.setattr(operation, '_sync_directory', interrupt)
    with pytest.raises(InterruptedError):
        operation.complete(record, value, owner_uid=OWNER_UID)
    assert not record.exists()
    assert operation.read_inputs(record, value, owner_uid=OWNER_UID) == desired()
    monkeypatch.setattr(operation, '_sync_directory', sync_directory)
    data = desired('{"environment":{"namespace":"example"},"setting":"next configuration"}\n', target='b' * 40)
    following = begin_inputs(record, data, target='b' * 40)
    assert following['operationId'] != value['operationId']
    assert operation.read_inputs(record, following, owner_uid=OWNER_UID) == data


def test_valid_orphan_can_be_reclaimed_by_a_caller_without_optional_input(record):
    first = begin_inputs(record)
    record.unlink()  # Modeled pre-record or verified-completion crash residue.
    following = operation.begin(record, 'b' * 40, 'a' * 40, {}, config_digest='d' * 64, owner_uid=OWNER_UID)
    assert following['operationId'] != first['operationId']
    assert operation.read_inputs(record, following, owner_uid=OWNER_UID) is None


@pytest.mark.parametrize('with_inputs', [True, False])
def test_fully_valid_foreign_installation_orphan_cannot_be_replaced_or_cleaned(record, with_inputs):
    """A different installation's real valid frame has no authority at this path."""
    foreign_record = record.with_name('other-production-operation.json')
    foreign_data = desired('{"environment":{"namespace":"other"},"setting":"foreign"}\n', target='b' * 40)
    foreign_value = begin_inputs(foreign_record, foreign_data, target='b' * 40)
    assert operation.read_inputs(foreign_record, foreign_value, owner_uid=OWNER_UID) == foreign_data
    foreign_snapshot = operation.inputs_path(foreign_record)
    snapshot = operation.inputs_path(record)
    snapshot.write_bytes(foreign_snapshot.read_bytes()); snapshot.chmod(0o600)
    before = snapshot.read_bytes(), operation.stamp(snapshot.lstat())
    foreign_before = foreign_record.read_bytes(), foreign_snapshot.read_bytes()
    assert not record.exists() and snapshot.lstat().st_uid == OWNER_UID
    with pytest.raises(operation.NativeOperationError, match='INPUTS_ORPHAN_INSTALLATION_MISMATCH'):
        if with_inputs:begin_inputs(record)
        else:operation.begin(record, 'a' * 40, 'none', {}, config_digest='d' * 64, owner_uid=OWNER_UID)
    assert not record.exists()
    assert (snapshot.read_bytes(), operation.stamp(snapshot.lstat())) == before
    assert (foreign_record.read_bytes(), foreign_snapshot.read_bytes()) == foreign_before


def test_own_orphan_cannot_be_replaced_by_another_namespace_desired_input(record):
    begin_inputs(record)
    record.unlink()
    snapshot = operation.inputs_path(record)
    before = snapshot.read_bytes(), operation.stamp(snapshot.lstat())
    foreign_data = desired('{"environment":{"namespace":"other"},"setting":"new"}\n', target='b' * 40)
    with pytest.raises(operation.NativeOperationError, match='INPUTS_ORPHAN_INSTALLATION_MISMATCH'):
        begin_inputs(record, foreign_data, target='b' * 40)
    assert not record.exists() and (snapshot.read_bytes(), operation.stamp(snapshot.lstat())) == before


@pytest.mark.parametrize('basename', ['production-operation.json', 'example-other-operation.json',
                                     'example-production-operation.json.backup'])
def test_orphan_reclamation_requires_exact_canonical_record_basename(record, basename):
    begin_inputs(record)
    record.unlink()
    alias = record.with_name(basename)
    snapshot = operation.inputs_path(alias)
    original_snapshot = operation.inputs_path(record)
    snapshot.write_bytes(original_snapshot.read_bytes()); snapshot.chmod(0o600)
    before = snapshot.read_bytes(), original_snapshot.read_bytes()
    with pytest.raises(operation.NativeOperationError, match='INPUTS_ORPHAN_INSTALLATION_MISMATCH'):
        begin_inputs(alias)
    assert not alias.exists() and not record.exists()
    assert (snapshot.read_bytes(), original_snapshot.read_bytes()) == before


@pytest.mark.parametrize('environment', [None, {}, {'namespace': None}, {'namespace': '../example'},
                                        {'namespace': 'root'}, {'namespace': 'Example'}])
def test_orphan_without_a_valid_bound_namespace_cannot_be_reclaimed(record, environment):
    data = desired(json.dumps({'environment': environment, 'setting': 'unbound'}))
    begin_inputs(record, data)
    record.unlink()
    snapshot = operation.inputs_path(record)
    before = snapshot.read_bytes()
    with pytest.raises(operation.NativeOperationError, match='INPUTS_ORPHAN_INSTALLATION_MISMATCH'):
        begin_inputs(record)
    assert not record.exists() and snapshot.read_bytes() == before


def test_orphan_replacement_rechecks_that_no_operation_was_created(record, monkeypatch):
    old = begin_inputs(record)
    record.unlink()
    snapshot = operation.inputs_path(record)
    before = snapshot.read_bytes()
    uuid4 = operation.uuid.uuid4
    def appeared():
        operation.atomic(record, old, owner_uid=OWNER_UID)
        return uuid4()
    monkeypatch.setattr(operation.uuid, 'uuid4', appeared)
    with pytest.raises(operation.NativeOperationError, match='RECORD_CHANGED'):
        begin_inputs(record)
    assert snapshot.read_bytes() == before and operation.read(record, owner_uid=OWNER_UID) == old


@pytest.mark.parametrize('fault', ['operation', 'target', 'digest', 'raw', 'receipt-digest', 'receipt-target',
    'foreign-kind', 'foreign-schema', 'extra-frame', 'extra-data', 'malformed', 'duplicate', 'oversized'])
def test_tampered_snapshot_cannot_be_read_recovered_or_cleaned(record, fault):
    value = begin_inputs(record)
    snapshot = operation.inputs_path(record)
    frame = json.loads(snapshot.read_bytes())
    if fault == 'operation': frame['operationId'] = '00000000-0000-4000-8000-000000000000'
    elif fault == 'target': frame['target_head'] = 'b' * 40
    elif fault == 'digest': frame['configSha256'] = 'f' * 64
    elif fault == 'raw': frame['data']['configRaw'] += ' '
    elif fault == 'receipt-digest': frame['data']['receipt']['config_sha256'] = 'f' * 64
    elif fault == 'receipt-target': frame['data']['receipt']['product_sha'] = 'b' * 40
    elif fault == 'foreign-kind': frame['kind'] = 'other-operation'
    elif fault == 'foreign-schema': frame['schemaVersion'] = 2
    elif fault == 'extra-frame': frame['task'] = 414
    elif fault == 'extra-data': frame['data']['token'] = 'private-fixture-marker'
    if fault == 'malformed': snapshot.write_bytes(b'{private-fixture-marker')
    elif fault == 'duplicate':
        snapshot.write_text('{"kind":"foreign",' + json.dumps(frame)[1:])
    elif fault == 'oversized': snapshot.write_bytes(b' ' * (operation.MAX_RECORD_BYTES + 1))
    else: snapshot.write_text(json.dumps(frame))
    before = snapshot.read_bytes(), record.read_bytes()
    for action in [lambda: operation.read_inputs(record, value, owner_uid=OWNER_UID),
                   lambda: operation.begin(record, 'a' * 40, 'b' * 40, {}, config_digest=value['configSha256'],
                       recover=value['operationId'], owner_uid=OWNER_UID),
                   lambda: operation.complete(record, value, owner_uid=OWNER_UID)]:
        with pytest.raises(operation.NativeOperationError) as error:
            action()
        assert 'private-fixture-marker' not in str(error.value)
        assert (snapshot.read_bytes(), record.read_bytes()) == before


@pytest.mark.parametrize('fault', ['kind', 'raw-binding', 'malformed', 'symlink', 'hardlink', 'public'])
def test_orphan_must_be_valid_native_input_before_reclamation(record, fault):
    begin_inputs(record)
    record.unlink()
    snapshot = operation.inputs_path(record)
    if fault in ['kind', 'raw-binding']:
        frame = json.loads(snapshot.read_bytes())
        if fault == 'kind':frame['kind'] = 'foreign'
        else:frame['data']['configRaw'] += ' '
        snapshot.write_text(json.dumps(frame))
    elif fault == 'malformed': snapshot.write_text('{')
    elif fault == 'symlink':
        original = snapshot.with_name('original-inputs')
        snapshot.rename(original);snapshot.symlink_to(original)
    elif fault == 'hardlink':os.link(snapshot, snapshot.with_name('alias'))
    else:snapshot.chmod(0o644)
    before = snapshot.read_bytes()
    with pytest.raises(operation.NativeOperationError):
        begin_inputs(record)
    assert not record.exists() and snapshot.read_bytes() == before


@pytest.mark.parametrize('fault', ['symlink', 'hardlink', 'public', 'writable', 'directory'])
def test_snapshot_inode_and_private_mode_are_required(record, fault):
    value = begin_inputs(record)
    snapshot = operation.inputs_path(record)
    before = record.read_bytes()
    if fault == 'symlink':
        original = snapshot.with_name('original-inputs')
        snapshot.rename(original);snapshot.symlink_to(original)
    elif fault == 'hardlink':os.link(snapshot, snapshot.with_name('alias'))
    elif fault == 'public':snapshot.chmod(0o644)
    elif fault == 'writable':snapshot.chmod(0o660)
    else:snapshot.unlink();snapshot.mkdir()
    with pytest.raises(operation.NativeOperationError):
        operation.read_inputs(record, value, owner_uid=OWNER_UID)
    with pytest.raises(operation.NativeOperationError):
        operation.complete(record, value, owner_uid=OWNER_UID)
    assert record.read_bytes() == before


def test_snapshot_wrong_real_owner_is_rejected(record):
    if OWNER_UID != 0:pytest.skip('changing actual file ownership requires root')
    value = begin_inputs(record)
    snapshot = operation.inputs_path(record)
    os.chown(snapshot, 65534, 65534)
    assert snapshot.stat().st_uid == 65534
    with pytest.raises(operation.NativeOperationError, match='PATH_UNSAFE'):
        operation.read_inputs(record, value, owner_uid=OWNER_UID)
    assert record.exists() and snapshot.exists()


@pytest.mark.parametrize('fault', ['writable', 'symlink'])
def test_snapshot_reader_checks_real_protected_ancestors(record, fault):
    parent = record.parent / 'protected'
    parent.mkdir(mode=0o700)
    record = parent / record.name
    value = begin_inputs(record)
    if fault == 'writable':parent.chmod(0o770)
    else:
        original = parent.with_name('original')
        parent.rename(original);parent.symlink_to(original)
    with pytest.raises(operation.NativeOperationError, match='PATH_UNSAFE'):
        operation.read_inputs(record, value, owner_uid=OWNER_UID)


@pytest.mark.parametrize('fault', ['unknown', 'raw-not-json', 'raw-not-object', 'consumer', 'receipt',
    'requested', 'nan', 'oversized'])
def test_invalid_desired_input_never_creates_record_or_snapshot(record, fault):
    data = desired()
    if fault == 'unknown':data['task'] = 414
    elif fault == 'raw-not-json':data['configRaw'] = '{private-fixture-marker'
    elif fault == 'raw-not-object':data['configRaw'] = '[]'
    elif fault == 'consumer':data['consumerRevision'] = 'main'
    elif fault == 'receipt':data['receipt']['product_sha'] = 'b' * 40
    elif fault == 'requested':data['requestedRevision'] = None
    elif fault == 'nan':data['receipt']['invalid'] = float('nan')
    else:data['configRaw'] = '{"large":"' + 'x' * operation.MAX_CONFIG_BYTES + '"}'
    with pytest.raises(operation.NativeOperationError) as error:
        begin_inputs(record, data)
    assert 'private-fixture-marker' not in str(error.value)
    assert not record.exists() and not operation.inputs_path(record).exists()


def test_completion_removes_only_the_matching_record_and_its_private_input(record):
    first = begin_inputs(record)
    other = record.with_name('other-production-operation.json')
    other_data = desired('{"environment":{"namespace":"other"},"setting":"other"}', target='b' * 40)
    second = begin_inputs(other, other_data, target='b' * 40)
    before = other.read_bytes(), operation.inputs_path(other).read_bytes()
    operation.complete(record, first, owner_uid=OWNER_UID)
    assert not record.exists() and not operation.inputs_path(record).exists()
    assert (other.read_bytes(), operation.inputs_path(other).read_bytes()) == before
    assert operation.read_inputs(other, second, owner_uid=OWNER_UID) == other_data
