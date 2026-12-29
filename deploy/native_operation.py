"""Native maintenance uses the existing deployment record and host mutex.

This record describes one installation mutation and the service intent it must
preserve. It contains no Task, execution, admission or publication state.
"""
import json
import os
from pathlib import Path
import re
import stat
import tempfile
import uuid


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
    require(stat.S_IMODE(before.st_mode) == 0o600 and before.st_size <= 1048576, 'RECORD_UNSAFE')
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, 'rb') as stream:
        require(stamp(os.fstat(stream.fileno())) == stamp(before), 'RECORD_CHANGED')
        raw = stream.read(1048577)
        require(stamp(os.fstat(stream.fileno())) == stamp(before), 'RECORD_CHANGED')
    require(stamp(path.lstat()) == stamp(before), 'RECORD_CHANGED')
    value = json.loads(raw)
    validate(value)
    return value


def validate(value):
    require(isinstance(value, dict) and set(value) == {
        'schemaVersion', 'state', 'phase', 'target_head', 'operationId', 'configSha256',
        'previousRevision', 'previousActive', 'previousConfig'},
        'RECORD_INVALID')
    require(value['schemaVersion'] == '2' and value['state'] == 'RECOVERY_REQUIRED'
            and value['phase'] == 'apply'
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
    return value


def atomic(path, value, *, owner_uid=0):
    path = Path(path)
    protected(path.parent, directory=True, owner_uid=owner_uid)
    raw = (json.dumps(validate(value), sort_keys=True, ensure_ascii=False) + '\n').encode()
    require(len(raw) <= 1048576, 'RECORD_OVERSIZED')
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


def begin(path, target, previous, services, *, config_digest, previous_config=None, recover=None, owner_uid=0):
    """The caller holds the existing host deployment mutex throughout Apply."""
    path = Path(path)
    if path.exists() or path.is_symlink():
        retained = read(path, owner_uid=owner_uid)
        require(recover is not None and retained['operationId'] == recover
                and retained['target_head'] == target and retained['configSha256'] == config_digest,
                'PENDING_INSPECT_BEFORE_RECOVERY')
        # A retry cannot replace the original activity snapshot with post-crash
        # observations. The same record owns its recovery until final proof.
        return retained
    require(recover is None, 'RECOVERY_RECORD_MISSING')
    value = validate({'schemaVersion': '2', 'state': 'RECOVERY_REQUIRED', 'phase': 'apply',
                      'target_head': target, 'operationId': str(uuid.uuid4()),
                      'configSha256': config_digest, 'previousConfig': previous_config,
                      'previousRevision': previous, 'previousActive': services})
    atomic(path, value, owner_uid=owner_uid)
    return read(path, owner_uid=owner_uid)


def complete(path, expected, *, owner_uid=0):
    """Call only after exact installed identity and surviving service proof."""
    path = Path(path)
    require(read(path, owner_uid=owner_uid) == expected, 'RECORD_CHANGED')
    path.unlink()
    descriptor = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
