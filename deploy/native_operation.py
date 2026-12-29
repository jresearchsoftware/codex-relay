"""Native maintenance uses the existing deployment record and host mutex.

This record describes one installation mutation and the service intent it must
preserve. It contains no Task, execution, admission or publication state.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import tempfile
import uuid


MAX_RECORD_BYTES = 1048576
MAX_CONFIG_BYTES = 262144
MAX_REPAIR_BYTES = 4 * MAX_RECORD_BYTES


class NativeOperationError(ValueError):
    """A source-owned fixed predicate; never an arbitrary child message."""
    def __init__(self, code):
        if not isinstance(code, str) or not re.fullmatch('[A-Z_]{1,120}', code):
            code = 'PREDICATE_INVALID'
        self.code = 'NATIVE_OPERATION_' + code
        super().__init__(self.code)


def require(value, code):
    if not value:
        raise NativeOperationError(code)


def stamp(info):
    return tuple(getattr(info, 'st_' + field) for field in
                 ('dev', 'ino', 'mode', 'uid', 'gid', 'nlink', 'size', 'mtime_ns', 'ctime_ns'))


def protected(path, *, directory=False, owner_uid=0):
    path = Path(path)
    require(path.is_absolute() and str(path) == os.path.normpath(path), 'PATH_INVALID')
    for current in [path, *path.parents]:
        info = current.lstat()
        require(info.st_uid == owner_uid and not info.st_mode & 0o022
                and (stat.S_ISDIR(info.st_mode) if current != path or directory else
                     stat.S_ISREG(info.st_mode) and info.st_nlink == 1), 'PATH_UNSAFE')
    return path.lstat()


def read(path, *, owner_uid=0):
    path = Path(path)
    before = protected(path, owner_uid=owner_uid)
    require(stat.S_IMODE(before.st_mode) == 0o600 and before.st_size <= MAX_REPAIR_BYTES, 'RECORD_UNSAFE')
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, 'rb') as stream:
        require(stamp(os.fstat(stream.fileno())) == stamp(before), 'RECORD_CHANGED')
        raw = stream.read(MAX_REPAIR_BYTES + 1)
        require(stamp(os.fstat(stream.fileno())) == stamp(before), 'RECORD_CHANGED')
    require(stamp(path.lstat()) == stamp(before), 'RECORD_CHANGED')
    value = _decode_inputs(raw)
    validate(value)
    require(len(raw) <= (MAX_REPAIR_BYTES if value['schemaVersion'] == '3' else MAX_RECORD_BYTES),
            'RECORD_OVERSIZED')
    return value


def validate(value):
    fields = {
        'schemaVersion', 'state', 'phase', 'target_head', 'operationId', 'configSha256',
        'previousRevision', 'previousActive', 'previousConfig'}
    require(isinstance(value, dict) and (set(value) == fields or set(value) == fields | {'repair'}),
            'RECORD_INVALID')
    repairing = value.get('schemaVersion') == '3'
    require((repairing and set(value) == fields | {'repair'} and value['phase'] == 'repair'
             or not repairing and value['schemaVersion'] == '2' and set(value) == fields
                and value['phase'] == 'apply') and value['state'] == 'RECOVERY_REQUIRED'
            and re.fullmatch('[a-f0-9]{64}', value['configSha256'] or '')
            and re.fullmatch('[a-f0-9]{40}', value['target_head'] or '')
            and re.fullmatch(r'[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}', value['operationId'] or '')
            and (value['previousRevision'] == 'none'
                 or re.fullmatch('[a-f0-9]{40}', value['previousRevision'] or '')), 'RECORD_INVALID')
    services = value['previousActive']
    require(value['previousConfig'] is None or isinstance(value['previousConfig'], str)
            and 0 < len(value['previousConfig'].encode()) <= 262144
            and isinstance(json.loads(value['previousConfig']), dict), 'ORIGINAL_CONFIG_INVALID')
    require(isinstance(services, dict) and all(
        isinstance(unit, str) and re.fullmatch(r'[A-Za-z0-9_.@-]+[.](?:service|socket)', unit)
        and isinstance(state, dict) and set(state) == {'active', 'enabled'}
        and type(state['active']) is bool and type(state['enabled']) is bool
        for unit, state in services.items()), 'SERVICE_INTENT_INVALID')
    if repairing:
        repair = value['repair']
        repair_fields = {'kind', 'failedRecordRaw', 'failedInputsRaw', 'desiredInputs', 'poolOperation', 'authorization'}
        require(isinstance(repair, dict) and set(repair) in [repair_fields, repair_fields | {'poolProvision'}]
            and repair['kind'] == 'native-deployment-repair'
            and isinstance(repair['failedRecordRaw'], str)
            and isinstance(repair['failedInputsRaw'], str), 'REPAIR_INVALID')
        failed = validate(_decode_inputs(repair['failedRecordRaw']))
        provision = repair.get('poolProvision')
        require(provision is None or isinstance(provision, dict) and set(provision) == {
            'kind', 'binding', 'desiredCapacity', 'ownerRepository'}
            and provision['kind'] == 'absent-general-pool-v1' and isinstance(provision['binding'], dict)
            and type(provision['desiredCapacity']) is int and 1 <= provision['desiredCapacity'] <= 32
            and isinstance(provision['ownerRepository'], str), 'REPAIR_POOL_PROVISION_INVALID')
        require(failed['schemaVersion'] != '3' or provision == failed['repair'].get('poolProvision'),
                'REPAIR_POOL_PROVISION_CHANGED')
        require(failed['operationId'] != value['operationId']
                and all(value[key] == failed[key] for key in ['previousRevision', 'previousActive', 'previousConfig']),
                'REPAIR_ORIGINAL_INTENT_CHANGED')
        root = failed
        while root['schemaVersion'] == '3':
            root = _decode_inputs(root['repair']['failedRecordRaw'])
        frame = _validate_inputs_frame(_decode_inputs(repair['failedInputsRaw']))
        require(all(frame[key] == root[key] for key in ['operationId', 'target_head', 'configSha256'])
                and repair['poolOperation'] == root['operationId'], 'REPAIR_ORIGINAL_INPUTS_CHANGED')
        _validate_inputs(repair['desiredInputs'], value['target_head'], value['configSha256'])
        require(repair['authorization'] == {'failedOperation': failed['operationId'],
                'productRevision': value['target_head'], 'configSha256': value['configSha256']},
                'REPAIR_AUTHORIZATION_CHANGED')
    return value


def _atomic_bytes(path, raw, *, owner_uid):
    path = Path(path)
    protected(path.parent, directory=True, owner_uid=owner_uid)
    descriptor, temporary = tempfile.mkstemp(prefix='.' + path.name + '-', dir=path.parent)
    try:
        with os.fdopen(descriptor, 'wb') as stream:
            stream.write(raw)
            stream.flush()
            os.fchmod(stream.fileno(), 0o600)
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        descriptor = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def atomic(path, value, *, owner_uid=0):
    raw = (json.dumps(validate(value), sort_keys=True, ensure_ascii=False) + '\n').encode()
    require(len(raw) <= (MAX_REPAIR_BYTES if value['schemaVersion'] == '3' else MAX_RECORD_BYTES),
            'RECORD_OVERSIZED')
    _atomic_bytes(path, raw, owner_uid=owner_uid)


def inputs_path(record_path):
    """The one private input snapshot associated with the existing record."""
    path = Path(record_path)
    return path.with_name(path.name + '.inputs.json')


def _unique_inputs(pairs):
    value = {}
    for key, item in pairs:
        require(key not in value, 'INPUTS_INVALID')
        value[key] = item
    return value


def _decode_inputs(raw):
    def constant(_):
        require(False, 'INPUTS_INVALID')
    try:
        return json.loads(raw, object_pairs_hook=_unique_inputs, parse_constant=constant)
    except (ValueError, TypeError, UnicodeError, RecursionError):
        raise NativeOperationError('INPUTS_INVALID') from None


def _validate_inputs(data, target, digest):
    require(isinstance(data, dict) and set(data) == {
        'configRaw', 'receipt', 'consumerRevision', 'requestedRevision'}, 'INPUTS_INVALID')
    require(isinstance(data['configRaw'], str) and isinstance(data['receipt'], dict)
            and (data['consumerRevision'] is None or isinstance(data['consumerRevision'], str)
                 and re.fullmatch('[a-f0-9]{40}', data['consumerRevision']))
            and isinstance(data['requestedRevision'], str), 'INPUTS_INVALID')
    try:
        raw = data['configRaw'].encode()
        encoded = (json.dumps(data, ensure_ascii=False, allow_nan=False) + '\n').encode()
    except (ValueError, TypeError, UnicodeError, RecursionError):
        raise NativeOperationError('INPUTS_INVALID') from None
    require(0 < len(raw) <= MAX_CONFIG_BYTES and len(encoded) <= MAX_RECORD_BYTES,
            'INPUTS_OVERSIZED')
    require(isinstance(_decode_inputs(raw), dict) and _decode_inputs(encoded) == data, 'INPUTS_INVALID')
    require(hashlib.sha256(raw).hexdigest() == digest
            and data['receipt'].get('config_sha256') == digest
            and data['receipt'].get('product_sha') == target, 'INPUTS_BINDING_INVALID')
    return data


def _validate_inputs_frame(value):
    require(isinstance(value, dict) and set(value) == {
        'kind', 'schemaVersion', 'operationId', 'target_head', 'configSha256', 'data'}, 'INPUTS_INVALID')
    require(value['kind'] == 'native-deployment-inputs' and type(value['schemaVersion']) is int
            and value['schemaVersion'] == 1
            and isinstance(value['operationId'], str)
            and re.fullmatch(r'[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}', value['operationId'])
            and isinstance(value['target_head'], str) and re.fullmatch('[a-f0-9]{40}', value['target_head'])
            and isinstance(value['configSha256'], str) and re.fullmatch('[a-f0-9]{64}', value['configSha256']),
            'INPUTS_INVALID')
    _validate_inputs(value['data'], value['target_head'], value['configSha256'])
    return value


def _read_inputs_frame(path, *, owner_uid):
    path = Path(path)
    before = protected(path, owner_uid=owner_uid)
    require(stat.S_IMODE(before.st_mode) == 0o600 and before.st_size <= MAX_RECORD_BYTES, 'INPUTS_UNSAFE')
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, 'rb') as stream:
        require(stamp(os.fstat(stream.fileno())) == stamp(before), 'INPUTS_CHANGED')
        raw = stream.read(MAX_RECORD_BYTES + 1)
        require(stamp(os.fstat(stream.fileno())) == stamp(before), 'INPUTS_CHANGED')
    require(stamp(path.lstat()) == stamp(before), 'INPUTS_CHANGED')
    return _validate_inputs_frame(_decode_inputs(raw))


def read_inputs(record_path, operation, *, owner_uid=0):
    """Read exact original desired inputs, or None for a pre-snapshot record."""
    validate(operation)
    if operation['schemaVersion'] == '3':
        # A single atomic pending-record replacement publishes the correction.
        # The failed input inode remains untouched; no multi-file cutover exists.
        snapshot = inputs_path(record_path)
        require(_read_inputs_frame(snapshot, owner_uid=owner_uid) ==
                _decode_inputs(operation['repair']['failedInputsRaw'])
                and snapshot.read_bytes() == operation['repair']['failedInputsRaw'].encode(),
                'REPAIR_ORIGINAL_INPUTS_CHANGED')
        return operation['repair']['desiredInputs']
    path = inputs_path(record_path)
    protected(path.parent, directory=True, owner_uid=owner_uid)
    if not path.exists() and not path.is_symlink():
        return None
    value = _read_inputs_frame(path, owner_uid=owner_uid)
    require(all(value[key] == operation[key] for key in ['operationId', 'target_head', 'configSha256']),
            'INPUTS_BINDING_INVALID')
    return value['data']


def _atomic_inputs(record_path, operation, data, *, owner_uid):
    value = _validate_inputs_frame({'kind': 'native-deployment-inputs', 'schemaVersion': 1,
        **{key: operation[key] for key in ['operationId', 'target_head', 'configSha256']}, 'data': data})
    raw = (json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False) + '\n').encode()
    require(len(raw) <= MAX_RECORD_BYTES, 'INPUTS_OVERSIZED')
    _atomic_bytes(inputs_path(record_path), raw, owner_uid=owner_uid)


def _sync_directory(path):
    descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _require_orphan_installation(record_path, data):
    """Only this installation's non-authoritative input residue is reclaimable."""
    config = _decode_inputs(data['configRaw'])
    environment = config.get('environment')
    namespace = environment.get('namespace') if isinstance(environment, dict) else None
    require(isinstance(namespace, str) and re.fullmatch('[a-z][a-z0-9-]{0,30}', namespace)
            and namespace != 'root' and Path(record_path).name == namespace + '-production-operation.json',
            'INPUTS_ORPHAN_INSTALLATION_MISMATCH')


def begin(path, target, previous, services, *, config_digest, previous_config=None, recover=None,
          desired_inputs=None, owner_uid=0, repair=False):
    """The caller holds the existing host deployment mutex throughout Apply."""
    path = Path(path)
    if path.exists() or path.is_symlink():
        retained = read(path, owner_uid=owner_uid)
        require((retained['schemaVersion'] == '3') == repair, 'REPAIR_EXPLICIT_CONTINUATION_REQUIRED')
        require(recover is not None and retained['operationId'] == recover
                and retained['target_head'] == target and retained['configSha256'] == config_digest,
                'PENDING_INSPECT_BEFORE_RECOVERY')
        if desired_inputs is not None:
            _validate_inputs(desired_inputs, target, config_digest)
        read_inputs(path, retained, owner_uid=owner_uid)
        # A retry cannot replace the original activity snapshot with post-crash
        # observations. The same record owns its recovery until final proof.
        return retained
    require(recover is None, 'RECOVERY_RECORD_MISSING')
    require(not repair, 'REPAIR_PENDING_RECORD_REQUIRED')
    snapshot = inputs_path(path)
    orphan = None
    if snapshot.exists() or snapshot.is_symlink():
        orphan = _read_inputs_frame(snapshot, owner_uid=owner_uid)
        _require_orphan_installation(path, orphan['data'])
        orphan_stamp = stamp(snapshot.lstat())
    value = validate({'schemaVersion': '2', 'state': 'RECOVERY_REQUIRED', 'phase': 'apply',
                      'target_head': target, 'operationId': str(uuid.uuid4()),
                      'configSha256': config_digest, 'previousConfig': previous_config,
                      'previousRevision': previous, 'previousActive': services})
    if desired_inputs is not None:
        _validate_inputs(desired_inputs, target, config_digest)
        if orphan is not None:
            _require_orphan_installation(path, desired_inputs)
    # The caller still holds the deployment mutex. A valid same-installation
    # input without its record precedes all product effects or follows verified
    # completion. Reclaim that residue, never adopt its old UUID as authority.
    require(not path.exists() and not path.is_symlink(), 'RECORD_CHANGED')
    if orphan is not None:
        require(_read_inputs_frame(snapshot, owner_uid=owner_uid) == orphan
                and stamp(snapshot.lstat()) == orphan_stamp, 'INPUTS_CHANGED')
    else:
        require(not snapshot.exists() and not snapshot.is_symlink(), 'INPUTS_CHANGED')
    require(not path.exists() and not path.is_symlink(), 'RECORD_CHANGED')
    if desired_inputs is not None:
        _atomic_inputs(path, value, desired_inputs, owner_uid=owner_uid)
    elif orphan is not None:
        snapshot.unlink()
        _sync_directory(path.parent)
    atomic(path, value, owner_uid=owner_uid)
    return read(path, owner_uid=owner_uid)


def begin_repair(path, failed_operation, target, config_digest, desired_inputs, *, owner_uid=0, pool_provision=None):
    """Caller holds host/pool locks and has verified explicit owner authority.

    Preserve the failed record's exact bytes, protected original snapshot and
    original service intent. The corrected target receives its own UUID. All
    actual-state, accepted-source, compatibility and pool checks precede this.
    """
    path = Path(path)
    failed = read(path, owner_uid=owner_uid)
    before = path.read_bytes()
    require(failed['operationId'] == failed_operation, 'REPAIR_FAILED_OPERATION_CHANGED')
    original = _read_inputs_frame(inputs_path(path), owner_uid=owner_uid)
    raw_inputs = inputs_path(path).read_text()
    read_inputs(path, failed, owner_uid=owner_uid)
    _validate_inputs(desired_inputs, target, config_digest)
    require(target != failed['target_head'] or config_digest != failed['configSha256'],
            'REPAIR_CORRECTION_REQUIRED')
    pool_operation = failed.get('repair', {}).get('poolOperation', failed['operationId'])
    if failed['schemaVersion'] == '3':
        require(pool_provision in [None, failed['repair'].get('poolProvision')], 'REPAIR_POOL_PROVISION_CHANGED')
        pool_provision = failed['repair'].get('poolProvision')
    value = {**failed, 'schemaVersion': '3', 'phase': 'repair', 'operationId': str(uuid.uuid4()),
        'target_head': target, 'configSha256': config_digest,
        'repair': {'kind': 'native-deployment-repair', 'failedRecordRaw': before.decode(),
            'failedInputsRaw': raw_inputs, 'desiredInputs': desired_inputs, 'poolOperation': pool_operation,
            **({'poolProvision': pool_provision} if pool_provision is not None else {}),
            'authorization': {'failedOperation': failed_operation, 'productRevision': target,
                              'configSha256': config_digest}}}
    validate(value)
    require(read(path, owner_uid=owner_uid) == failed and path.read_bytes() == before
            and _read_inputs_frame(inputs_path(path), owner_uid=owner_uid) == original
            and inputs_path(path).read_text() == raw_inputs, 'REPAIR_ORIGINAL_CHANGED')
    atomic(path, value, owner_uid=owner_uid)
    return read(path, owner_uid=owner_uid)


def repair_archive_path(path, value):
    return Path(path).with_name(Path(path).name + '.repair-' + value['operationId'] + '.json')


def lineage(value):
    """Validated correction first, then its failed ancestors; no guessed state."""
    validate(value)
    result = [value]
    while result[-1]['schemaVersion'] == '3':
        result.append(_decode_inputs(result[-1]['repair']['failedRecordRaw']))
    return result


def settlement_operation(value):
    """Historical quiesce and the pool fence keep their original UUID."""
    return lineage(value)[-1]['operationId']


def configuration_evidence(path, value, *, owner_uid=0):
    """Exact known pairs for the narrowly authorized partial-write reader."""
    records = lineage(value)
    result = [(value['previousRevision'], value['previousConfig'])]
    for item in records:
        if item['schemaVersion'] == '3':
            data = item['repair']['desiredInputs']
        elif value['schemaVersion'] == '3':
            data = _decode_inputs(value['repair']['failedInputsRaw'])['data']
        else:
            data = read_inputs(path, item, owner_uid=owner_uid)
        if data is not None:
            result.append((item['target_head'], data['configRaw']))
    return [(target, raw) for target, raw in result if raw is not None]


def complete(path, expected, *, owner_uid=0):
    """Call only after exact installed identity and surviving service proof."""
    path = Path(path)
    require(read(path, owner_uid=owner_uid) == expected, 'RECORD_CHANGED')
    inputs = read_inputs(path, expected, owner_uid=owner_uid)
    if expected['schemaVersion'] == '3':
        archive = repair_archive_path(path, expected)
        # This is immutable installation evidence, not success for the failed
        # UUID. Archive before clearing pending; a crash is safely repeatable.
        if os.path.lexists(archive):
            require(read(archive, owner_uid=owner_uid) == expected, 'REPAIR_ARCHIVE_CHANGED')
        else:
            atomic(archive, expected, owner_uid=owner_uid)
        require(read(path, owner_uid=owner_uid) == expected, 'RECORD_CHANGED')
    path.unlink()
    _sync_directory(path.parent)
    if inputs is not None:
        # A crash here leaves non-authoritative protected residue. A subsequent
        # begin can reclaim only a fully valid snapshot with no pending record.
        read_inputs(path, expected, owner_uid=owner_uid)
        inputs_path(path).unlink()
        _sync_directory(path.parent)
