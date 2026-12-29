"""Ansible transport of nonsecret pool requests and bounded target-local receipts."""
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from types import SimpleNamespace

from managed_pool import require
from ansible_transport import TargetProcess
from lifecycle import DRAIN_FAILURE, drain_observation, drain_observation_source, failure_reporting_source


OWNER_POOL_SOURCES = ['managed_pool', 'source_verification', 'pool_eligibility', 'config', 'pool_authorization']
OWNER_POOL_INPUT_BYTES = 262144
OWNER_POOL_OUTPUT_BYTES = 16384
OWNER_POOL_PROGRESS_INPUT_BYTES = 2 * OWNER_POOL_INPUT_BYTES + 32768


OWNER_POOL_SCRIPT = failure_reporting_source() + drain_observation_source() + r'''import json, os, re, sys, types
try:
    raw = sys.stdin.buffer.read(262145)
    if len(raw) > 262144 or os.geteuid() != 0:
        raise ValueError()
    payload = json.loads(raw)
    for name in ['managed_pool', 'source_verification', 'pool_eligibility', 'config', 'pool_authorization']:
        module = types.ModuleType(name)
        module.__file__ = '/owner-source/' + name + '.py'
        sys.modules[name] = module
        exec(compile(payload['sources'][name], module.__file__, 'exec'), module.__dict__)
    pool = sys.modules['managed_pool']
    action = payload['action']
    pool.require(action in ['preflight', 'reconcile', 'pause', 'drain', 'restart', 'resume'], 'ACTION_UNSUPPORTED')
    contract = payload['contract']
    pool.require(pool.pool_contract(payload['config']) == contract, 'TOKEN_BINDING_INVALID')

    def progress(line):
        print(line, file=sys.stderr, flush=True)

    def host():
        return pool.Host(contract, payload['maintenanceReader']) if 'maintenanceReader' in payload else pool.Host(contract)
    if action == 'preflight' and payload.get('checkNativeIdle') is True:
        from pathlib import Path
        root = Path('/var/lib/codex-relay-pools') / contract['name']
        try:
            state_store = pool.State(root)
        except FileNotFoundError:
            pass  # The ordinary preflight owns fresh pool verification.
        else:
            pool.maintenance_native_preflight(contract, state_store, host(), progress=progress)
    auth = sys.modules['pool_authorization'].installation_authorization(payload['config'])
    pool.require(all(auth[key] == contract[key] for key in ['organization', 'appId', 'installationId']),
                 'TOKEN_BINDING_INVALID')
    github = pool.GitHub(auth['installationToken'], contract['organization'])
    if action in ['pause', 'drain', 'restart', 'resume']:
        import fcntl, stat
        from pathlib import Path
        operation = payload['operation']
        pool.require(re.fullmatch(r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}', operation), 'MAINTENANCE_OPERATION_INVALID')
        root = Path('/var/lib/codex-relay-pools') / contract['name']
        pool.protected_parents(root)
        fd = os.open(root / 'pool.lock', os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK)
        try:
            info = os.fstat(fd)
            pool.require(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and info.st_nlink == 1
                         and stat.S_IMODE(info.st_mode) == 0o600, 'LOCK_UNSAFE')
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)

            report = pool.maintenance(contract, pool.State(root), github, host(),
                operation=operation, action=action, owner_pid=payload['ownerPid'], progress=progress)
            print('MANAGED_POOL_MAINTENANCE=' + json.dumps(report, sort_keys=True))
        finally:
            os.close(fd)
        sys.exit(0)
    if action == 'reconcile':
        import hashlib, subprocess
        pool.require(re.fullmatch('[0-9a-f]{40}', payload['revision']), 'EXACT_REVISION_REQUIRED')
        helper = '/opt/' + payload['config']['environment']['namespace'] + '/relay-managed-pool'
        digest = payload.get('deploymentConfigSha256')
        pool.require(isinstance(digest, str) and re.fullmatch('[a-f0-9]{64}', digest), 'TARGET_CONFIG_BINDING_UNPROVEN')
        auth['deploymentConfigSha256'] = digest
        result = subprocess.run([helper, payload['revision']], input=json.dumps(auth),
            text=True, capture_output=True, check=False)
        if result.returncode:
            codes = re.findall(r'^MANAGED_POOL_[A-Z_]{1,100}$', result.stderr, re.MULTILINE)
            try:
                pool.require(False, codes[-1].removeprefix('MANAGED_POOL_') if codes else
                             'RECONCILIATION_UNPROVEN_INSPECT_BEFORE_RETRY')
            except Exception as error:
                raise error from subprocess.CalledProcessError(result.returncode, 'managed-pool-reconcile',
                    output=result.stdout, stderr=result.stderr)
        pool.require(len(result.stdout.encode()) <= 16384 and
                     result.stdout.startswith('MANAGED_POOL_RESULT='), 'RESULT_UNPROVEN_INSPECT_BEFORE_RETRY')
        public = json.loads(result.stdout.removeprefix('MANAGED_POOL_RESULT='))
        ids = {member['id'] for member in contract['members']}
        pool.require(isinstance(public, dict) and set(public) == {'capacity', 'ready', 'draining', 'retired'}
            and type(public['capacity']) is int and public['capacity'] == contract['desiredCapacity']
            and all(isinstance(public[key], list) and len(public[key]) <= 32
                    and all(isinstance(member, str) and member in ids for member in public[key])
                    for key in ['ready', 'draining', 'retired']), 'RESULT_UNPROVEN_INSPECT_BEFORE_RETRY')
        print('MANAGED_POOL_RESULT=' + json.dumps(public, sort_keys=True))
        sys.exit(0)
    pool.require(payload['action'] == 'preflight', 'ACTION_UNSUPPORTED')
    github.qualify(contract, maintenance_reader=payload.get('maintenanceReader'))
    from pathlib import Path
    if pool.read_optional_state(Path('/var/lib/codex-relay-pools') / contract['name']) is None:
        pool.require_absent_remote_members(contract, github.runners())
    print('MANAGED_POOL_PREFLIGHT=PASS')
except Exception as error:
    report_failure(error, 'managed-pool-owner-transport')
    # Fixed public error codes only. Never print payload, config or credentials.
    import re
    code = str(error)
    if code == DRAIN_FAILURE and payload.get('action') == 'drain':
        observation = drain_observation(getattr(error, 'observation', None), contract['repository'])
        print('MANAGED_POOL_DRAIN_OBSERVATION=' + json.dumps(
            {'operation': operation, 'observation': observation}, sort_keys=True), file=sys.stderr)
    print(code if re.fullmatch('MANAGED_POOL_[A-Z_]{1,100}', code) else
          'MANAGED_POOL_PREFLIGHT_UNPROVEN_INSPECT_BEFORE_RETRY', file=sys.stderr)
    sys.exit(1)
'''


def _owner_payload(config, action, revision=None, operation=None, owner_pid=None, *, check_native_idle=False,
                   maintenance_reader=None):
    from managed_pool import pool_contract
    contract = pool_contract(config)
    source_root = Path(__file__).parent
    payload = {'sources': {name: (source_root / (name + '.py')).read_text(encoding='utf-8')
                          for name in OWNER_POOL_SOURCES},
               'contract': contract, 'config': config, 'action': action, 'revision': revision}
    if operation is not None:
        payload.update(operation=operation, ownerPid=owner_pid)
    if check_native_idle:
        payload['checkNativeIdle'] = True
    if maintenance_reader is not None:
        payload['maintenanceReader'] = maintenance_reader
    require(len(json.dumps(payload).encode()) <= OWNER_POOL_INPUT_BYTES - 8192, 'OWNER_PREFLIGHT_INPUT_SIZE')
    pending = json.dumps(payload)
    require(len(pending.encode()) <= OWNER_POOL_INPUT_BYTES, 'OWNER_PREFLIGHT_INPUT_SIZE')
    return pending, None


def _owner_transport(target, key, pending, guard, *, local, extra_guard, progress=False):
    """One bounded stdin exchange under the existing owner deployment guards."""
    command = ['/usr/bin/python3', '-I', '-c', OWNER_POOL_SCRIPT]
    require(local or guard is not None and guard.poll() is None, 'HOST_GUARD_LOST')
    process = TargetProcess(target, key, command, local=local,
                            **({'progress': True, 'progress_input_limit': OWNER_POOL_PROGRESS_INPUT_BYTES}
                               if progress else {}))
    pending_request = pending
    try:
        while True:
            require(local or guard.poll() is None, 'HOST_GUARD_LOST_INSPECT_BEFORE_RETRY')
            require(extra_guard is None or extra_guard.poll() is None, 'POOL_GUARD_LOST_INSPECT_BEFORE_RETRY')
            try:
                output, errors = process.communicate(input=pending, timeout=1)
                break
            except subprocess.TimeoutExpired:
                pending = None
        if process.returncode:
            codes = re.findall(r'^MANAGED_POOL_[A-Z_]{1,100}$', errors, re.MULTILINE)
            try:
                require(False, codes[-1].removeprefix('MANAGED_POOL_') if codes else 'OWNER_PREFLIGHT_UNPROVEN')
            except Exception as error:
                if str(error) == DRAIN_FAILURE:
                    request = json.loads(pending_request)
                    diagnostic = errors.rstrip()
                    if progress:
                        diagnostic = diagnostic.removesuffix('\nANSIBLE_PROGRESS_CHANNEL_CLEANUP_UNPROVEN')
                    before, _, terminal = diagnostic.rpartition('\n')
                    receipt = before.rsplit('\n', 1)[-1]
                    marker = 'MANAGED_POOL_DRAIN_OBSERVATION='
                    if (request['action'] == 'drain' and terminal == DRAIN_FAILURE
                            and len(receipt) <= 4096 and receipt.startswith(marker)):
                        try:
                            row = json.loads(receipt[len(marker):])
                        except (ValueError, RecursionError):
                            row = None
                        if isinstance(row, dict) and row.get('operation') == request['operation']:
                            error.observation = drain_observation(row.get('observation'), request['contract']['repository'])
                raise error from subprocess.CalledProcessError(process.returncode, 'owner-pool-target',
                    output=output, stderr=errors)
        require(len(output.encode()) <= OWNER_POOL_OUTPUT_BYTES, 'OWNER_POOL_RESULT_SIZE_UNPROVEN')
        return output
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def preflight_pool(target, key, config, guard=None, *, local=False, extra_guard=None, check_native_idle=False,
                   maintenance_reader=None, repair_binding=None):
    """Read-only root preflight, including before an installed pool helper."""
    require(local or guard is not None and guard.poll() is None, 'HOST_GUARD_LOST')
    require(extra_guard is None or extra_guard.poll() is None, 'POOL_GUARD_LOST')
    if isinstance(maintenance_reader, dict) and 'recoveryOperation' in maintenance_reader:
        # Explicit root recovery already runs locally under both deployment
        # locks. Use its reviewed implementation and bound original operation;
        # the ordinary five-module remote transport has no recovery authority
        # or dependencies and must retain its strict installed reader.
        require(os.geteuid() == 0 and (target or {}).get('connection') == 'local'
                and guard is not None and extra_guard is not None,
                'RECOVERY_PREFLIGHT_LOCAL_GUARDS_REQUIRED')
        import managed_pool as pool
        from pool_authorization import installation_authorization
        contract = pool.pool_contract(config)
        pool.maintenance_reader_source(contract, maintenance_reader)
        state_root = Path('/var/lib/codex-relay-pools') / contract['name']
        state = SimpleNamespace(read=lambda: pool.read_optional_state(state_root))
        intent = (state.read() or {}).get('maintenance')
        if repair_binding is not None:
            repair_binding.unchanged()
            require(intent is None or isinstance(intent, dict)
                and intent.get('operation') == repair_binding.pool_operation,
                'REPAIR_PREFLIGHT_FENCE_CHANGED')
        else:
            require(isinstance(intent, dict)
                    and intent.get('operation') == maintenance_reader['recoveryOperation']
                    and isinstance(intent.get('nativeReservation'), dict),
                    'RECOVERY_PREFLIGHT_FENCED_INTENT_REQUIRED')
        if repair_binding is not None and state.read() is None:
            # A failed fresh Apply may precede the General Unix identity. The
            # existing read-only ownership planner represents absent resources;
            # these observers do not configure or impersonate a missing user.
            host = object.__new__(pool.Host)
            host.contract, host.maintenance_reader = contract, maintenance_reader
        else:
            host = pool.Host(contract, maintenance_reader)
        pool.maintenance_native_preflight(contract, state, host)
        auth = installation_authorization(config)
        require(all(auth.get(field) == contract[field] for field in ['organization', 'appId', 'installationId']),
                'TOKEN_BINDING_INVALID')
        github = pool.GitHub(auth['installationToken'], contract['organization'])
        github.qualify(contract, maintenance_reader=maintenance_reader)
        if repair_binding is not None:
            from native_repair import observe_pool_provision
            observe_pool_provision(repair_binding, contract, state, host, github)
        return 'MANAGED_POOL_PREFLIGHT=PASS'
    pending, _ = _owner_payload(config, 'preflight', check_native_idle=check_native_idle,
                                maintenance_reader=maintenance_reader)
    output = _owner_transport(target, key, pending, guard, local=local, extra_guard=extra_guard,
                              progress=check_native_idle)
    require(output == 'MANAGED_POOL_PREFLIGHT=PASS\n', 'OWNER_PREFLIGHT_RESULT_UNPROVEN')
    return 'MANAGED_POOL_PREFLIGHT=PASS'


def reconcile_pool(target, key, config, revision, guard=None, *, config_digest, local=False, extra_guard=None):
    """Sign and invoke the installed reconciliation helper entirely on the target."""
    require(re.fullmatch('[0-9a-f]{40}', revision), 'EXACT_REVISION_REQUIRED')
    pending, _ = _owner_payload(config, 'reconcile', revision)
    payload = json.loads(pending)
    require(isinstance(config_digest, str) and re.fullmatch('[a-f0-9]{64}', config_digest), 'TARGET_CONFIG_BINDING_UNPROVEN')
    payload['deploymentConfigSha256'] = config_digest
    pending = json.dumps(payload)
    output = _owner_transport(target, key, pending, guard, local=local, extra_guard=extra_guard)
    require(output.startswith('MANAGED_POOL_RESULT=') and len(output) <= 16384,
            'RESULT_UNPROVEN_INSPECT_BEFORE_RETRY')
    result = json.loads(output.removeprefix('MANAGED_POOL_RESULT='))
    require(result.get('capacity') == config['consumer']['generalRunnerPool']['desiredCapacity'],
            'RESULT_CAPACITY_UNPROVEN')
    return output.strip()


def maintain_pool(target, key, config, operation, action, guard=None, *, local=False, extra_guard=None,
                  maintenance_reader=None):
    """Run the exact owner Apply's maintenance under the existing host/pool locks."""
    require(action in {'pause', 'drain', 'restart', 'resume'}, 'ACTION_UNSUPPORTED')
    owner_pid = os.getpid() if local or (target or {}).get('connection') == 'local' else None
    pending, _ = _owner_payload(config, action, operation=operation, owner_pid=owner_pid,
                                maintenance_reader=maintenance_reader)
    output = _owner_transport(target, key, pending, guard, local=local, extra_guard=extra_guard,
                              progress=action in ('pause', 'drain'))
    marker = 'MANAGED_POOL_MAINTENANCE='
    require(output.startswith(marker), 'MAINTENANCE_RESULT_UNPROVEN')
    result = json.loads(output.removeprefix(marker))
    require(result.get('operation') == operation and result.get('action') == action,
            'MAINTENANCE_RESULT_UNPROVEN')
    return result


def maintain_reserved_pool(config, operation, action, guard, pool_guard, source_root, workflow_run, token,
                           *, maintenance_reader=None, released=False):
    """Preserve exact active listeners in a protected, reviewed local Apply."""
    import fcntl
    import pwd
    import stat

    import managed_pool as pool
    from pool_authorization import installation_authorization
    from runner_reservation import verify_runner_reservation, verify_released_reservation
    from source_verification import protected_read, require_unchanged_pool_plan

    require(os.geteuid() == 0 and guard is not None and guard.poll() is None
            and pool_guard is not None and pool_guard.poll() is None, 'OWNER_LOCAL_GUARD_UNPROVEN')
    contract = pool.pool_contract(config)
    host = pool.Host(contract, maintenance_reader)
    root = Path('/var/lib/codex-relay-pools') / contract['name']
    state_store = pool.State(root)
    template_path = Path(source_root) / 'deploy/ansible/roles/relay_runner/templates/relay-managed-pool.service.j2'
    template = protected_read(template_path, boundary=Path(source_root))[0].decode()
    desired = {member['id'] for member in contract['members'][:contract['desiredCapacity']]}
    uid = pwd.getpwnam(contract['runnerUser']).pw_uid
    auth = installation_authorization(config)
    require(all(auth.get(key) == contract[key] for key in ('organization', 'appId', 'installationId')),
            'TOKEN_BINDING_INVALID')
    github = pool.GitHub(auth['installationToken'], contract['organization'])

    def reservation(members, snapshots, group_id):
        require(guard.poll() is None and pool_guard.poll() is None, 'OWNER_LOCAL_GUARD_UNPROVEN')
        require(set(snapshots) == desired and all(saved['active'] for saved in snapshots.values()),
                'MAINTENANCE_NATIVE_RESERVATION_CAPACITY_UNPROVEN')
        holders = {}
        for slot, saved in snapshots.items():
            member = members[slot]
            current = host.owner_transport(member, os.getpid())
            require(current == saved['ownerTransport'] and (current is not None) == (slot == 'primary'),
                    'MAINTENANCE_NATIVE_RESERVATION_OWNER_UNPROVEN')
            holders[slot] = {'runnerId': saved['runnerId'], 'runnerName': member['name'],
                             'runnerGroupId': group_id, 'runnerLabel': member['label'],
                             'service': member['service'], 'runnerRoot': member['root'], 'runnerUid': uid,
                             'ownerTransport': current}
        # A holder can start while the coordinator is still queued. Require
        # the full coordinator job budget at the moment of first acquisition.
        return verify_runner_reservation(token=token, workflow_run=workflow_run, holders=holders,
                                         min_hold_seconds=7200 if action == 'pause' else 0)

    def released_evidence(members, snapshots, proof):
        require(released and workflow_run is None and token is None,
                'MAINTENANCE_RELEASED_RESERVATION_AUTHORITY_UNPROVEN')
        require(guard.poll() is None and pool_guard.poll() is None,
                'OWNER_LOCAL_GUARD_UNPROVEN')
        require(all(host.owner_transport(member, os.getpid()) is None
                    for member in members.values()), 'MAINTENANCE_RECOVERY_INSIDE_RUNNER')
        verify_released_reservation(members, snapshots, proof)
        for slot in snapshots:
            require(host.verify_idle_listener(members[slot]), 'MAINTENANCE_RECOVERY_LOCAL_IDLE_UNPROVEN')
        remote = github.runners()
        for slot, saved in snapshots.items():
            matches = [item for item in remote if item.get('id') == saved['runnerId']]
            require(len(matches) == 1 and matches[0].get('name') == members[slot]['name']
                    and matches[0].get('busy') is False, 'MAINTENANCE_RECOVERY_RUNNER_BUSY')

    fd = os.open(root / 'pool.lock', os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        info = os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and info.st_nlink == 1
                and stat.S_IMODE(info.st_mode) == 0o600, 'LOCK_UNSAFE')
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if action in ('pause', 'restart'):
            require_unchanged_pool_plan(pool.installation_plan(contract, template))
        if released:
            require(action in ['pause', 'drain', 'verify', 'recover-reservation'], 'MAINTENANCE_ACTION_INVALID')
            if action == 'recover-reservation':
                return pool.maintenance(contract, state_store, github, host, operation=operation, action=action,
                                        check_released=released_evidence,
                                        progress=lambda line: print(line, flush=True))
        return pool.maintenance(contract, state_store, github, host, operation=operation, action=action,
                                owner_pid=os.getpid(), reservation=None if released else reservation,
                                released_reservation=released_evidence if released else None,
                                progress=lambda line: print(line, flush=True))
    finally:
        os.close(fd)
