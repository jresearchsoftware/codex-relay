"""Recover a single default-model publication under the existing host mutex."""
from contextlib import contextmanager
import copy
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import uuid

from bounded_recovery import decode, protect, read, sync_dir
from intent_install import pair_digest
from source_upgrade import stage_helper


def require(condition):
    if not condition:
        raise ValueError('MODEL_TRANSITION_BINDING_UNPROVEN')


def canonical(value):
    return (json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False) + '\n').encode()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def previous_config(config, model):
    previous = copy.deepcopy(config)
    previous['consumer']['defaultProfile']['cliModelId'] = model
    return previous


def git_pair(receipt, revision):
    return (isinstance(receipt, dict) and receipt.get('product_sha') == revision
            and all(isinstance(receipt.get(k), str) and re.fullmatch(pattern, receipt[k])
                    for k, pattern in [('config_sha', '[0-9a-f]{40}'), ('config_blob_sha', '[0-9a-f]{40}'),
                                       ('config_sha256', '[0-9a-f]{64}')])
            and all(type(receipt.get(k)) is int and receipt[k] > 0
                    for k in ('product_repository_id', 'config_repository_id'))
            and all(receipt.get(k) for k in ('product_repository', 'config_repository', 'config_path', 'source_policy')))


def desired_manifest(old, receipt, snapshot, operation_id):
    result = copy.deepcopy(old)
    result['deploymentConfigSha256'] = digest(snapshot)
    result['gitConfigReceipt'] = receipt
    result['defaultModelTransition'] = {'operationId': operation_id, 'pairSha256': pair_digest(receipt)}
    if 'installationState' in old:
        require(isinstance(old['installationState'], dict) and type(old['installationState'].get('schemaVersion')) is int
                and old['installationState'] == {'schemaVersion': 1, 'stage': 'ready',
                                             'pairSha256': pair_digest(old['gitConfigReceipt'])})
        result['installationState']['pairSha256'] = pair_digest(receipt)
    return result


@contextmanager
def operation_lock(path, root):
    info = protect(path, root, 0)
    with path.open('rb') as mutex:
        require(os.path.samestat(info, os.fstat(mutex.fileno())))
        fcntl.flock(mutex, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield mutex.fileno()


def held(path, fd, root):
    require(os.path.samestat(os.fstat(fd), protect(path, root, 0)))
    evidence = Path('/proc/self/fdinfo', str(fd)).read_text().splitlines()
    require(any(row.split()[2:6] == ['FLOCK', 'ADVISORY', 'WRITE', str(os.getpid())]
                for row in evidence if row.startswith('lock:')))


def try_transition(config, revision, receipt, source_root, guard, *, root=Path('/')):
    namespace = config['environment']['namespace']
    require(re.fullmatch('[a-z][a-z0-9-]{0,30}', namespace) and re.fullmatch('[0-9a-f]{40}', revision))
    state = root / 'var/lib'
    operation = state / (namespace + '-production-operation.json')
    # The protected full backend also serializes its record under this mutex.
    # An uninstalled or older host has no component transition to attempt.
    lock_path = root / 'run' / namespace / 'production-operation.lock'
    if not os.path.lexists(lock_path):
        if os.path.lexists(operation):
            require(decode(read(operation, root, 0)).get('phase') != 'default-model')
        return None
    with operation_lock(lock_path, root) as mutex:
        def locked():
            held(lock_path, mutex, root)
            held(state / (namespace + '-deployment.lock'), guard, root)
        return _under_locks(config, revision, receipt, source_root, root, operation, locked)


def _under_locks(config, revision, receipt, source_root, root, operation, locked):
    from model_consumer import apply_model_consumer, verify_installed_model_route

    namespace = config['environment']['namespace']
    install = root / 'opt' / namespace
    current = install / 'current'
    release = install / 'releases' / revision
    manifest_path = release / 'artifact-manifest.json'
    snapshot_path = release / 'deployment-config.json'

    def secure(path, modes):
        raw = read(path, root, 0, limit=262144)
        require(stat.S_IMODE(path.stat().st_mode) in modes)
        return raw

    locked()
    record = None
    if os.path.lexists(operation):
        record = decode(secure(operation, {0o600}))
        require(isinstance(record, dict))
        if record.get('phase') != 'default-model':
            require(not any(k in record for k in ('modelBefore', 'manifestBefore', 'manifestAfter')))
            return None  # The existing full operation and recovery classifier own this record.
    if not git_pair(receipt, revision) or receipt.get('action') != 'apply':
        require(record is None)
        return None
    if (not current.is_symlink() or os.readlink(current) != str(release)
            or any(os.path.lexists(operation.parent / name) for name in
                   (namespace + '-clean-reinstall.json', namespace + '-clean-reinstall.json.next'))
            or os.path.lexists(root / 'etc' / namespace / 'serial-pool-compat-v1.json')):
        require(record is None)
        return None
    protect(current.parent, root, 0, directory=True)
    require(current.lstat().st_uid == 0)
    manifest_raw = secure(manifest_path, {0o600, 0o640})
    manifest = decode(manifest_raw)
    if record is None and (not git_pair(manifest.get('gitConfigReceipt'), revision)
                           or manifest.get('installationState', {}).get('stage') == 'fresh-incomplete'):
        return None
    snapshot = secure(snapshot_path, {0o600})
    source = decode(secure(release / 'reviewed-source/.relay-source.json', {0o600, 0o640, 0o644}))
    require(source.get('revision') == revision and re.fullmatch('[0-9a-f]{40}', source.get('tree', ''))
            and source['tree'] == manifest.get('gitTree')
            and all(manifest.get(k) == revision for k in ('commit', 'installedRevision', 'resolvedRevision')))
    desired = canonical(config)
    write = stage_helper(source_root).atomic
    if record is None:
        # A split is never a new full reconciliation nomination. Only the
        # original operation can authenticate either intermediate generation.
        require(manifest.get('deploymentConfigSha256') == digest(snapshot))
        completed = manifest.get('defaultModelTransition')
        if (isinstance(completed, dict) and completed.get('pairSha256') == pair_digest(receipt)
                and snapshot == desired and manifest.get('deploymentConfigSha256') == digest(desired)
                and pair_digest(manifest.get('gitConfigReceipt', {})) == pair_digest(receipt)):
            verify_installed_model_route(config, revision, source_root, release, root=root)
            require(set(completed) == {'operationId', 'pairSha256'}
                    and manifest['gitConfigReceipt'].get('source_policy') == receipt['source_policy'])
            original_id = completed.get('operationId')
            require(isinstance(original_id, str) and str(uuid.UUID(original_id)) == original_id)
            backup = root / 'etc' / namespace / ('consumer-before-' + original_id + '.json')
            old_model = decode(secure(backup, {0o600}))['defaultProfile']['cliModelId']
            require(old_model != config['consumer']['defaultProfile']['cliModelId']
                    and apply_model_consumer(config, previous_config(config, old_model), revision,
                                             original_id, source_root, verify_only=True))
            return manifest['gitConfigReceipt']
        previous = decode(snapshot)
        model = previous.get('consumer', {}).get('defaultProfile', {}).get('cliModelId')
        if (not isinstance(model, str) or previous == config or previous_config(config, model) != previous
                or canonical(previous) != snapshot):
            return None
        old_pair = manifest.get('gitConfigReceipt')
        if (any(old_pair[k] != receipt[k] for k in ('product_repository', 'product_repository_id',
                       'config_repository', 'config_repository_id', 'config_path', 'source_policy'))
                or old_pair['config_sha'] == receipt['config_sha']):
            return None
        try:
            verify_installed_model_route(config, revision, source_root, release, root=root)
        except ModuleNotFoundError as error:
            # Some owner interpreters use a separately installed Ansible. Its
            # renderer is optional until the component operation is reserved.
            if error.name not in ('yaml', 'jinja2'):
                raise
            return None
        op = str(uuid.uuid4())
        next_manifest = desired_manifest(manifest, receipt, desired, op)
        if not apply_model_consumer(config, previous, revision, op, source_root, verify_only=True):
            return None
        record = {'schemaVersion': '1', 'phase': 'default-model', 'operationId': op,
                  'state': 'RECOVERY_REQUIRED', 'target_head': revision, 'modelBefore': model,
                  'snapshotBefore': digest(snapshot), 'manifestBefore': digest(manifest_raw),
                  'manifestAfter': digest(canonical(next_manifest)), 'receipt': receipt}
        locked()
        require(not os.path.lexists(operation) and secure(snapshot_path, {0o600}) == snapshot
                and secure(manifest_path, {0o600, 0o640}) == manifest_raw)
        write(operation, canonical(record), 0o600)
    else:
        verify_installed_model_route(config, revision, source_root, release, root=root)
    # After reservation a failure always belongs to this exact operation.
    require(record.keys() == {'schemaVersion', 'phase', 'operationId', 'state', 'target_head',
                              'modelBefore', 'snapshotBefore', 'manifestBefore', 'manifestAfter', 'receipt'}
            and record['schemaVersion'] == '1' and record['state'] == 'RECOVERY_REQUIRED'
            and record['target_head'] == revision and str(uuid.UUID(record['operationId'])) == record['operationId']
            and git_pair(record['receipt'], revision)
            and pair_digest(record['receipt']) == pair_digest(receipt)
            and record['receipt']['source_policy'] == receipt['source_policy'])
    previous = previous_config(config, record['modelBefore'])
    require(digest(canonical(previous)) == record['snapshotBefore'] and previous != config
            and snapshot in (canonical(previous), desired))
    if digest(manifest_raw) == record['manifestBefore']:
        require(manifest.get('deploymentConfigSha256') == record['snapshotBefore'])
        after = canonical(desired_manifest(manifest, record['receipt'], desired, record['operationId']))
    else:
        require(snapshot == desired)
        after = manifest_raw
    require(digest(after) == record['manifestAfter'])

    def original():
        locked()
        require(secure(operation, {0o600}) == canonical(record) and os.readlink(current) == str(release))

    original()
    require(apply_model_consumer(config, previous, revision, record['operationId'], source_root))
    if snapshot != desired:
        original()
        require(secure(snapshot_path, {0o600}) == snapshot)
        write(snapshot_path, desired, 0o600)
    if manifest_raw != after:
        original()
        require(secure(snapshot_path, {0o600}) == desired and secure(manifest_path, {0o600, 0o640}) == manifest_raw)
        write(manifest_path, after, stat.S_IMODE(manifest_path.stat().st_mode))
    original()
    require(secure(snapshot_path, {0o600}) == desired and secure(manifest_path, {0o600, 0o640}) == after)
    operation.unlink()
    sync_dir(operation.parent)
    return record['receipt']
