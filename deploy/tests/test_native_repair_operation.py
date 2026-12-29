"""Repair atomically links a new correction to retained failed-operation proof."""
import copy
import hashlib
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import native_operation as operation
from test_native_operation import OWNER_UID, record, desired, begin_inputs


def correction(target='b' * 40, raw=None):
    return desired(raw or '{"environment":{"namespace":"example"},"setting":"corrected"}\n', target=target)


def repair(record, failed, data=None):
    data = correction() if data is None else data
    return operation.begin_repair(record, failed['operationId'], data['receipt']['product_sha'],
        hashlib.sha256(data['configRaw'].encode()).hexdigest(), data, owner_uid=OWNER_UID)


@pytest.mark.parametrize('kind', ['product', 'configuration', 'both'])
def test_distinct_correction_preserves_exact_failed_evidence_and_intent(record, kind):
    failed = begin_inputs(record)
    before = record.read_bytes(), operation.inputs_path(record).read_bytes()
    data = correction(target='a' * 40 if kind == 'configuration' else 'b' * 40,
        raw=desired()['configRaw'] if kind == 'product' else None)
    corrected = repair(record, failed, data)
    assert corrected['schemaVersion'] == '3' and corrected['phase'] == 'repair'
    assert corrected['operationId'] != failed['operationId']
    assert corrected['repair']['failedRecordRaw'].encode() == before[0]
    assert corrected['repair']['failedInputsRaw'].encode() == before[1]
    assert operation.inputs_path(record).read_bytes() == before[1]
    assert corrected['repair']['poolOperation'] == failed['operationId']
    assert all(corrected[key] == failed[key] for key in ['previousRevision', 'previousActive', 'previousConfig'])
    assert operation.read_inputs(record, corrected, owner_uid=OWNER_UID) == data
    with pytest.raises(ValueError, match='REPAIR_EXPLICIT_CONTINUATION_REQUIRED'):
        operation.begin(record, corrected['target_head'], 'none', {},
            config_digest=corrected['configSha256'], recover=corrected['operationId'], owner_uid=OWNER_UID)
    assert operation.begin(record, corrected['target_head'], 'none', {}, repair=True,
        config_digest=corrected['configSha256'], recover=corrected['operationId'], owner_uid=OWNER_UID) == corrected


@pytest.mark.parametrize('fault', ['stale-uuid', 'unchanged', 'invalid-receipt', 'original-snapshot', 'original-record'])
def test_refused_correction_never_changes_original_evidence(record, fault):
    failed = begin_inputs(record)
    data = correction()
    if fault == 'stale-uuid':failed = {**failed, 'operationId': '00000000-0000-4000-8000-000000000000'}
    elif fault == 'unchanged':data = desired()
    elif fault == 'invalid-receipt':data['receipt']['config_sha256'] = 'f' * 64
    elif fault == 'original-snapshot':
        operation.inputs_path(record).write_text('{"malformed":"retained evidence"}')
    else:record.write_text('{"malformed":"retained evidence"}')
    before = record.read_bytes(), operation.inputs_path(record).read_bytes()
    with pytest.raises(ValueError):repair(record, failed, data)
    assert (record.read_bytes(), operation.inputs_path(record).read_bytes()) == before


def test_correction_has_one_atomic_commit_without_an_input_replacement_window(record, monkeypatch):
    failed = begin_inputs(record)
    before = record.read_bytes(), operation.inputs_path(record).read_bytes()
    replace = operation.os.replace
    def interrupt(source, destination):
        assert destination == record
        assert (record.read_bytes(), operation.inputs_path(record).read_bytes()) == before
        raise InterruptedError('modeled interruption before atomic correction commit')
    monkeypatch.setattr(operation.os, 'replace', interrupt)
    with pytest.raises(InterruptedError):repair(record, failed)
    assert (record.read_bytes(), operation.inputs_path(record).read_bytes()) == before
    monkeypatch.setattr(operation.os, 'replace', replace)
    corrected = repair(record, failed)
    assert operation.read_inputs(record, corrected, owner_uid=OWNER_UID) == correction()


@pytest.mark.parametrize('fault', ['authorization', 'pool', 'intent', 'raw-record', 'raw-input', 'corrected-input'])
def test_repair_envelope_cannot_forge_link_inputs_or_original_intent(record, fault):
    failed = begin_inputs(record)
    corrected = repair(record, failed)
    changed = copy.deepcopy(corrected)
    if fault == 'authorization':changed['repair']['authorization']['failedOperation'] = corrected['operationId']
    elif fault == 'pool':changed['repair']['poolOperation'] = corrected['operationId']
    elif fault == 'intent':changed['previousActive'] = {}
    elif fault == 'raw-record':changed['repair']['failedRecordRaw'] = '{"schemaVersion":"3",' + changed['repair']['failedRecordRaw'][1:]
    elif fault == 'raw-input':changed['repair']['failedInputsRaw'] = changed['repair']['failedInputsRaw'].replace('desired', 'forged')
    else:changed['repair']['desiredInputs']['configRaw'] += ' '
    before = record.read_bytes()
    with pytest.raises(ValueError):operation.atomic(record, changed, owner_uid=OWNER_UID)
    assert record.read_bytes() == before


def test_original_snapshot_cannot_drift_during_interrupted_correction(record):
    failed = begin_inputs(record)
    corrected = repair(record, failed)
    snapshot = operation.inputs_path(record)
    snapshot.write_bytes(snapshot.read_bytes() + b' ')
    # Whitespace is retained evidence too, though JSON semantics are identical.
    with pytest.raises(ValueError, match='REPAIR_ORIGINAL_INPUTS_CHANGED'):
        operation.read_inputs(record, corrected, owner_uid=OWNER_UID)


def test_verified_correction_archives_linked_evidence_before_pending_is_removed(record, monkeypatch):
    failed = begin_inputs(record)
    corrected = repair(record, failed)
    archive = operation.repair_archive_path(record, corrected)
    unlink = operation.Path.unlink
    def interrupt(path, *args, **kwargs):
        if path == record:
            assert operation.read(archive, owner_uid=OWNER_UID) == corrected
            raise InterruptedError('modeled crash after durable completion archive')
        return unlink(path, *args, **kwargs)
    monkeypatch.setattr(operation.Path, 'unlink', interrupt)
    with pytest.raises(InterruptedError):operation.complete(record, corrected, owner_uid=OWNER_UID)
    assert operation.read(record, owner_uid=OWNER_UID) == corrected
    monkeypatch.setattr(operation.Path, 'unlink', unlink)
    operation.complete(record, corrected, owner_uid=OWNER_UID)
    assert not record.exists() and not operation.inputs_path(record).exists()
    preserved = operation.read(archive, owner_uid=OWNER_UID)
    assert preserved == corrected
    assert json.loads(preserved['repair']['failedRecordRaw']) == failed
    assert preserved['repair']['authorization']['failedOperation'] == failed['operationId']


def test_a_further_explicit_correction_keeps_original_pool_fence_and_all_failed_evidence(record):
    failed = begin_inputs(record)
    first = repair(record, failed)
    second = repair(record, first, correction(target='c' * 40))
    assert len({failed['operationId'], first['operationId'], second['operationId']}) == 3
    assert second['repair']['poolOperation'] == failed['operationId']
    assert json.loads(second['repair']['failedRecordRaw']) == first
    assert operation.read_inputs(record, second, owner_uid=OWNER_UID) == correction(target='c' * 40)
