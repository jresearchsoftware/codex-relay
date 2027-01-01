"""Bind an explicit root install-recovery preparation to its original pair.

This selects no new product/configuration and grants no workflow reservation.
The existing installer may repair runtime under the released reservation's
fence, restore the pool, and return before completing the deployment operation.
"""
import copy
import hashlib
import json
import os
from pathlib import Path
import re
import stat

from config import compile_inputs, loads
from native_operation import read, protected, require


def desired_pair(record_path, operation, target):
    """Original desired input is independent of a same-SHA installed snapshot."""
    from native_operation import read_inputs
    data = read_inputs(record_path, operation)
    if data is None:
        data = {'configRaw': target['configRaw'],
                'receipt': target['manifest'].get('gitConfigReceipt'),
                'consumerRevision': target['manifest'].get('consumerRevision'),
                'requestedRevision': target['manifest'].get('requestedRevision', operation['target_head'])}
    require(hashlib.sha256(data['configRaw'].encode()).hexdigest() == operation['configSha256'],
            'RESERVATION_RECOVERY_INPUTS_MISSING_OR_CHANGED')
    return data


def protect_helper(root):
    """The root recovery route never trusts model-owned Git administration."""
    protected(root, directory=True)
    metadata = Path(root) / '.git'
    protected(metadata, directory=True)
    for path in metadata.rglob('*'):
        info = path.lstat()
        require(info.st_uid == 0 and not info.st_mode & 0o022
                and (stat.S_ISDIR(info.st_mode)
                     or stat.S_ISREG(info.st_mode) and info.st_nlink == 1),
                'RESERVATION_RECOVERY_HELPER_UNSAFE')


def bind(args, helper_root, *, filesystem_root=Path('/')):
    from native_maintenance import installed
    from installed_config import read_protected
    from managed_pool import pool_contract, State
    require(os.geteuid() == 0 and args.connection == 'local'
            and args.authorize_install_recovery and not args.local_reconcile
            and args.native_reservation_attempt is None
            and args.git_config_receipt is None
            and getattr(args, 'git_intent', None) is None
            and getattr(args, 'consumer_root', None) is None
            and getattr(args, 'consumer_revision', None) is None
            and getattr(args, 'workflow_consumer_revision', None) is None
            and getattr(args, 'repository', None) is None
            and not getattr(args, 'authorize_lifecycle_recovery', False)
            and re.fullmatch(r'[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}',
                             args.install_recovery_operation or ''), 'RESERVATION_RECOVERY_AUTHORITY_REQUIRED')
    protected(helper_root, directory=True)
    raw, _ = read_protected(args.config, {0o600}, group=0)
    config = loads(raw.decode(), helper_root)
    install = filesystem_root / Path(compile_inputs(config)['relay_install_root']).relative_to('/')
    path = filesystem_root / 'var/lib' / (install.name + '-production-operation.json')
    operation = read(path)
    require(operation['schemaVersion'] == '2', 'REPAIR_EXPLICIT_CONTINUATION_REQUIRED')
    before = path.read_bytes()
    require(operation['operationId'] == args.install_recovery_operation
            and operation['target_head'] == args.install_recovery_target,
            'RESERVATION_RECOVERY_PAIR_CHANGED')
    target = installed(install / 'releases' / operation['target_head'] / 'reviewed-source',
                       current_required=False, recovery_operation=operation['operationId'])
    # This is the one in-process helper/target composition. Imports and the
    # installer remain helper-owned even after selecting the retained source;
    # the retired dedicated compiler/service contract cannot be mixed into it.
    legacy_units = {'relay-runner.service', install.name + '-runner.service'}
    require(not target['manifest'].get('nativeServices', {}).get('productionRunner')
            and not legacy_units.intersection(operation['previousActive']),
            'RESERVATION_RECOVERY_LEGACY_PRODUCTION_REQUIRES_FROZEN_HELPER')
    current = installed(install / 'current/reviewed-source', recovery_operation=operation['operationId'])
    desired = desired_pair(path, operation, target)
    raw = desired['configRaw'].encode()
    config = loads(raw.decode(), helper_root)
    require(target['manifest'].get('runtime') == 'native'
            and target['install'] == current['install'] == install
            and current['revision'] in [operation['previousRevision'], operation['target_head']]
            and args.expected_installed_head == current['revision']
            and args.resolved_revision in [None, operation['target_head']]
            and args.config == target['release'] / 'deployment-config.json'
            and Path(compile_inputs(config)['relay_install_root']).name == install.name
            and (current['revision'] == operation['target_head'] and current['configRaw'].encode() == raw
                 or current['revision'] == operation['previousRevision']
                    and current['configRaw'] == operation['previousConfig']),
            'RESERVATION_RECOVERY_INSTALLED_BINDING_CHANGED')
    contract = pool_contract(config)
    state = State(filesystem_root / 'var/lib/codex-relay-pools' / contract['name']).read()
    require(isinstance(state, dict) and isinstance(state.get('maintenance'), dict)
            and state['maintenance'].get('operation') == operation['operationId']
            and isinstance(state['maintenance'].get('nativeReservation'), dict),
            'RESERVATION_RECOVERY_FENCED_INTENT_REQUIRED')
    receipt = desired['receipt']
    if config['environment']['localApply'].get('source') == 'git':
        from git_source_locator import operation_receipt
        receipt = operation_receipt(config, operation['target_head'], receipt, raw)
    else:
        from intent_install import source_repository
        require(isinstance(receipt, dict) and receipt.get('source') == 'owner-file'
                and receipt.get('product_sha') == operation['target_head']
                and receipt.get('product_repository') == source_repository(config)
                and receipt.get('config_sha256') == operation['configSha256'],
                'RESERVATION_RECOVERY_RECEIPT_CHANGED')
    def unchanged():
        checked = installed(target['source'], current_required=False, recovery_operation=operation['operationId'])
        active = installed(install / 'current/reviewed-source', recovery_operation=operation['operationId'])
        require(read(path) == operation and path.read_bytes() == before
                and active['revision'] in [operation['previousRevision'], operation['target_head']]
                and (active['revision'] == operation['target_head'] and active['configRaw'].encode() == raw
                     or active['revision'] == operation['previousRevision']
                        and active['configRaw'] == operation['previousConfig'])
                and all(checked[key] == target[key] for key in ['install', 'release', 'source', 'revision'])
                and checked['manifest']['gitTree'] == target['manifest']['gitTree']
                and desired_pair(path, operation, target) == desired
                and (checked['configRaw'] == target['configRaw'] and checked['manifest'] == target['manifest']
                     or checked['configRaw'].encode() == raw
                        and checked['manifest'].get('gitConfigReceipt') == receipt),
                'RESERVATION_RECOVERY_ORIGINAL_CHANGED')
    selected = copy.copy(args)
    selected.phase = 'install'
    selected.resolved_revision = operation['target_head']
    return selected, {**target, 'recoveryInputs': desired}, receipt, unchanged
