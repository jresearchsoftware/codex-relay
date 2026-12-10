"""Publish one protected consumer change while holding the existing Writer lock."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import selectors
import signal
import stat
import subprocess
import time
import uuid
import sys


class ConsumerPublicationError(ValueError):
    def __init__(self, code, controller_diagnostic=None):
        super().__init__(code)
        self.controller_diagnostic = controller_diagnostic


def require(condition, code, *, observation=None):
    if not condition:
        error = ConsumerPublicationError(code)
        if observation is not None:
            error.observation = observation
        raise error


def _stamp(info):
    return (info.st_dev, info.st_ino, info.st_mode, info.st_nlink, info.st_uid,
            info.st_gid, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def _protected(path, *, directory=False, owner_uid=0, boundary=Path('/')):
    path, boundary = Path(path), Path(boundary)
    require(path.is_absolute() and path == Path(os.path.normpath(path)) and path.is_relative_to(boundary),
            'CONSUMER_PUBLICATION_PATH_INVALID')
    at = path
    target_info = None
    while True:
        info = at.lstat()
        require(not stat.S_ISLNK(info.st_mode) and info.st_uid == owner_uid and not info.st_mode & 0o022,
                'CONSUMER_PUBLICATION_PATH_UNSAFE',
                observation={'check': 'consumer-publication.path-metadata',
                             'expected': {'symlink': False, 'uid': owner_uid, 'writeBits': 0},
                             'observed': {'symlink': stat.S_ISLNK(info.st_mode), 'uid': info.st_uid, 'writeBits': info.st_mode & 0o022}})
        if at == path:
            target_info = info
            require(stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode) and info.st_nlink == 1,
                    'CONSUMER_PUBLICATION_PATH_UNSAFE')
        else:
            require(stat.S_ISDIR(info.st_mode), 'CONSUMER_PUBLICATION_PATH_UNSAFE')
        if at == boundary:
            return target_info
        require(at.parent != at, 'CONSUMER_PUBLICATION_PATH_INVALID')
        at = at.parent


def _read(path, options, limit=128 * 1024):
    before = _protected(path, **options)
    require(before.st_size <= limit, 'CONSUMER_PUBLICATION_INPUT_TOO_LARGE')
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        require(_stamp(os.fstat(fd)) == _stamp(before), 'CONSUMER_PUBLICATION_INPUT_CHANGED')
        raw = os.read(fd, limit + 1)
        require(len(raw) == before.st_size and _stamp(os.fstat(fd)) == _stamp(before)
                and _stamp(Path(path).lstat()) == _stamp(before), 'CONSUMER_PUBLICATION_INPUT_CHANGED')
        return raw
    finally:
        os.close(fd)


def _atomic(path, raw, mode):
    path = Path(path)
    temporary = path.with_name('.' + path.name + '.tmp-' + str(uuid.uuid4()))
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, mode)
    try:
        with os.fdopen(fd, 'wb') as output:
            output.write(raw)
            output.flush()
            os.fchmod(output.fileno(), mode)
            os.fsync(output.fileno())
        os.replace(temporary, path)
        directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        if temporary.exists():
            temporary.unlink()


def _controller_trace(stderr):
    timing, errors = None, []
    fields = {'elapsedMs', 'originalCalls', 'originalMs', 'nativeCalls', 'nativeMs', 'compositeCalls', 'compositeMs'}
    for line in stderr.splitlines():
        if line.startswith(b'RELAY_TRANSITION_TIMING '):
            try:
                observed = json.loads(line[len(b'RELAY_TRANSITION_TIMING '):])
                if (isinstance(observed, dict) and observed.keys() == fields
                        and all(type(value) is int and 0 <= value <= 86400000 for value in observed.values())):
                    timing = observed
                    continue
            except (ValueError, TypeError):
                pass
        errors.append(line)
    return timing if len(stderr) <= 8192 else None, errors


def _diagnostic_reference(value, *, fallback=False):
    """Recognize only the fixed public host-recorder fields, never its cause."""
    code = lambda item: isinstance(item, str) and re.fullmatch(r'[A-Z][A-Z0-9_]{0,79}', item) is not None
    identity = lambda item: isinstance(item, str) and re.fullmatch(r'[A-Za-z0-9_-]{1,128}', item) is not None
    fields = {'status': lambda item: item in ('stored', 'unavailable', 'released') if fallback
              else item in ('stored', 'unavailable'), 'executionId': identity, 'code': code}
    if fallback:
        fields['slot'] = lambda item: type(item) is int and 0 <= item < 8
    else:
        fields.update({'storeCode': code, 'fallbackCode': code, 'originalCode': code,
            'mode': lambda item: item in ('normal', 'debug'),
            'originalEvidence': lambda item: item == 'observed_not_retained',
            'fallbackReference': lambda item: _diagnostic_reference(item, fallback=True)})
    if (not isinstance(value, dict) or not {'status', 'executionId'} <= value.keys()
            or not value.keys() <= fields.keys()
            or not all(fields[key](item) for key, item in value.items())):
        return False
    if not fallback:
        return ('mode' in value if value['status'] == 'stored' else {'code', 'storeCode'} <= value.keys())
    return True


def _controller_error_code(lines):
    # Timing is removed separately. The only other permitted preceding lines
    # are the recorder's independent safe fallback; arbitrary noise still
    # invalidates the complete envelope rather than becoming public evidence.
    def compact_json(raw):
        value = json.loads(raw)
        # Native JSON.stringify is compact. Roundtrip also rejects duplicate
        # keys, including inside diagnostic references, and trailing material.
        if json.dumps(value, separators=(',', ':'), ensure_ascii=True).encode() != raw:
            raise ValueError()
        return value
    try:
        if not lines:
            return None
        prefix = b'RELAY_DIAGNOSTIC_UNAVAILABLE '
        for line in lines[:-1]:
            if not line.startswith(prefix):
                return None
            reference = compact_json(line[len(prefix):])
            if not _diagnostic_reference(reference) or reference['status'] != 'unavailable':
                return None
        value = compact_json(lines[-1])
        if (not isinstance(value, dict) or set(value) not in ({'code'}, {'code', 'diagnosticStore'})
                or not isinstance(value['code'], str) or re.fullmatch(r'[A-Z][A-Z0-9_]{0,79}', value['code']) is None
                or 'diagnosticStore' in value and not _diagnostic_reference(value['diagnosticStore'])):
            return None
        return value['code']
    except (ValueError, TypeError):
        return None


def _execute(argv, env, *, timeout=None):
    # Only fixed action names and the CLI's complete bounded error envelope may
    # cross this boundary. Never publish command arguments or child output.
    action = 'consumer-digest' if argv[1:2] == ['--input-type=module'] else 'controller'
    if argv[2:3] in (['consumer-transition-check'], ['consumer-transition']):
        action = argv[2]
    if timeout is None:
        # Native evidence has its own 15-second request bounds. The publisher
        # must allow the same observation budget as preflight, including real
        # history; batching/reuse, rather than this ceiling, shortens the path.
        timeout = 180 if action != 'consumer-digest' else 60
    diagnostic = {'action': action, 'failure': 'execution_failed'}
    output = {'stdout': bytearray(), 'stderr': bytearray()}
    cause = None
    try:
        with subprocess.Popen(argv, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, start_new_session=True) as child:
            try:
                deadline = time.monotonic() + timeout
                with selectors.DefaultSelector() as streams:
                    streams.register(child.stdout, selectors.EVENT_READ, ('stdout', 4096))
                    streams.register(child.stderr, selectors.EVENT_READ, ('stderr', 8192))
                    while streams.get_map():
                        remaining = deadline - time.monotonic()
                        if remaining <= 0:
                            raise subprocess.TimeoutExpired(argv, timeout)
                        for key, _ in streams.select(remaining):
                            name, limit = key.data
                            chunk = os.read(key.fd, 4096)
                            if not chunk:
                                streams.unregister(key.fileobj)
                            else:
                                # Retain one overflow byte to reject truncated envelopes;
                                # continue draining both pipes without unbounded storage.
                                output[name].extend(chunk[:max(0, limit + 1 - len(output[name]))])
                child.wait(timeout=max(0, deadline - time.monotonic()))
            except BaseException as primary:
                # The original-reader subprocess must not survive cancellation
                # of its CLI parent or retain a lease/pipe after timeout.
                try:
                    try:
                        os.killpg(child.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    child.wait()
                except BaseException as secondary:
                    # Preserve the timeout/read failure when containment itself
                    # fails; its note remains on the protected causal record.
                    primary.add_note('Child containment failed: ' + type(secondary).__name__)
                raise
        stderr = bytes(output['stderr'])
        timing, errors = _controller_trace(stderr)
        if timing is not None and len(stderr) <= 8192:
            diagnostic['timing'] = timing
        if child.returncode != 0:
            diagnostic.update(failure='nonzero_exit', exit_code=child.returncode)
            if action in ('consumer-transition-check', 'consumer-transition') and len(stderr) <= 8192:
                code = _controller_error_code(errors)
                if code is not None:
                    diagnostic['code'] = code
            raise ConsumerPublicationError('CONSUMER_PUBLICATION_CONTROLLER_FAILED', diagnostic) from subprocess.CalledProcessError(
                child.returncode, 'fixed-consumer-publication-controller',
                output=bytes(output['stdout']), stderr=stderr)
        diagnostic['failure'] = 'invalid_stdout'
        if len(output['stdout']) > 4096:
            diagnostic['failure'] = 'output_too_large'
            raise ConsumerPublicationError('CONSUMER_PUBLICATION_CONTROLLER_FAILED', diagnostic)
        value = json.loads(output['stdout'])
        if not isinstance(value, dict):
            raise ValueError()
        if timing is not None:
            value['_transitionTiming'] = timing
        return value
    except ConsumerPublicationError:
        raise
    except subprocess.TimeoutExpired as error:
        error.output, error.stderr = bytes(output['stdout']), bytes(output['stderr'])
        cause = error
        diagnostic['failure'] = 'timeout'
        timing, _ = _controller_trace(bytes(output['stderr']))
        if timing is not None:
            diagnostic['timing'] = timing
    except (OSError, subprocess.SubprocessError, ValueError) as error:
        cause = error
    raise ConsumerPublicationError('CONSUMER_PUBLICATION_CONTROLLER_FAILED', diagnostic) from cause


def publish(source, config_root, desired, claim_root, repository, operation, revision, *,
            writer_lock_lease=None, controller_revision=None, owner_uid=0, boundary=Path('/'), execute=_execute,
            model_operation=None, previous_desired=None):
    """All path arguments originate in the trusted installer, never runner input.

    owner_uid/boundary/execute are fixture seams, unavailable on the command line.
    """
    require(os.geteuid() == owner_uid, 'CONSUMER_PUBLICATION_ROOT_REQUIRED')
    require(re.fullmatch(r'[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}', operation or '') is not None
            and re.fullmatch(r'[a-f0-9]{40}', revision or '') is not None
            and re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repository or '') is not None,
            'CONSUMER_PUBLICATION_BINDING_INVALID')
    source, config_root, desired, claim_root = map(Path, (source, config_root, desired, claim_root))
    options = {'owner_uid': owner_uid, 'boundary': Path(boundary)}
    for directory in (source, config_root, claim_root):
        _protected(directory, directory=True, **options)
    require(desired.parent == config_root and desired.name == '.consumer-' + operation + '.desired.json',
            'CONSUMER_PUBLICATION_DESIRED_PATH_INVALID')
    consumer = config_root / 'consumer.json'
    cli = source / 'controller/src/admission-cli.mjs'
    validator = source / 'consumer/consumer-config.mjs'
    for path in (cli, validator):
        _protected(path, **options)
    controller_revision = controller_revision or revision
    require(re.fullmatch(r'[a-f0-9]{40}', controller_revision) is not None
            and json.loads(_read(source / '.relay-source.json', options)).get('revision') == controller_revision,
            'CONSUMER_PUBLICATION_SOURCE_MISMATCH')
    desired_bytes = _read(desired, options)
    lock_path = claim_root / 'publication-v2.lock'
    lock_fd = os.open(lock_path, os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK
                      | (0 if writer_lock_lease else os.O_CREAT), 0o600)
    try:
        _protected(lock_path, **options)
        require(_stamp(os.fstat(lock_fd)) == _stamp(lock_path.lstat()), 'CONSUMER_PUBLICATION_LOCK_CHANGED')
        lease = None
        if writer_lock_lease:
            # Execute only verified exact-source bytes, without an import cache
            # write. The receipt alone never substitutes for its live flock.
            module_path = source / 'deploy/writer_lock_lease.py'
            module = {'__name__': 'relay_verified_writer_lock_lease', '__file__': str(module_path)}
            exec(compile(_read(module_path, options), str(module_path), 'exec'), module)
            try:
                lease = module['verify'](writer_lock_lease, lock_path, operation=operation,
                    target=controller_revision, owner_uid=owner_uid, boundary=boundary)
            except (OSError, ValueError, KeyError, TypeError):
                raise ConsumerPublicationError('CONSUMER_PUBLICATION_WRITER_LEASE_UNPROVEN') from None
        else:
            deadline = time.monotonic() + 180
            while True:
                try:
                    fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    require(time.monotonic() < deadline, 'CONSUMER_PUBLICATION_LOCK_TIMEOUT')
                    time.sleep(0.1)
        old_bytes = _read(consumer, options)
        backup = config_root / ('consumer-before-' + operation + '.json')
        env = {'PATH': '/usr/bin:/bin', 'LANG': 'C', 'LC_ALL': 'C',
               'RELAY_CONSUMER_CONFIG': str(consumer), 'RELAY_REPOSITORY': repository,
               'RELAY_TRANSITION_TRACE': '1', 'RELAY_CONSUMER_PUBLICATION_RECEIPT': '1'}

        if model_operation is not None:
            require(model_operation in ('preflight', 'publish', 'completed'), 'CONSUMER_PUBLICATION_BINDING_INVALID')
            require(writer_lock_lease is not None, 'CONSUMER_PUBLICATION_WRITER_LEASE_UNPROVEN')
            require(not (config_root / 'serial-pool-compat-v1.json').exists(),
                    'CONSUMER_PUBLICATION_MODEL_LEGACY_UNSUPPORTED')
            # The original operation backup is immutable. It authenticates an
            # interrupted rename/replay before checking the still-open gate.
            if model_operation == 'preflight':
                require(not os.path.lexists(backup), 'CONSUMER_PUBLICATION_BACKUP_CHANGED')
            baseline = backup if model_operation == 'completed' or backup.exists() else consumer
            baseline_bytes = _read(baseline, options)
            require(previous_desired is not None, 'CONSUMER_PUBLICATION_MODEL_PREVIOUS_REQUIRED')
            previous_desired = Path(previous_desired)
            require(previous_desired.parent == config_root
                    and previous_desired.name == '.consumer-' + operation + '.previous.json',
                    'CONSUMER_PUBLICATION_DESIRED_PATH_INVALID')
            previous_bytes = _read(previous_desired, options)
            program = """import {pathToFileURL} from 'node:url';
const m=await import(pathToFileURL(process.argv[1]));
const previous=m.loadConsumer(process.argv[2]), desired=m.loadConsumer(process.argv[3]);
const expected=m.loadConsumer(process.argv[4]);
const prepared=m.prepareModelConsumer(previous,desired), executionDigest=m.consumerDigest(previous);
if(!m.verifyModelConsumer(previous,expected,executionDigest))throw Error('MODEL_PREVIOUS_MISMATCH');
console.log(JSON.stringify({anchor:prepared.defaultProfile.executionDigestModel,executionDigest}));"""
            proof = execute(['/usr/bin/node', '--input-type=module', '-e', program, str(validator),
                             str(baseline), str(desired), str(previous_desired)], env)
            anchor, execution_digest = proof.get('anchor'), proof.get('executionDigest')
            require(isinstance(anchor, str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,127}', anchor)
                    and isinstance(execution_digest, str) and re.fullmatch(r'[a-f0-9]{64}', execution_digest),
                    'CONSUMER_PUBLICATION_MODEL_PROOF_INVALID')
            requested = json.loads(desired_bytes)
            require('executionDigestModel' not in requested['defaultProfile'],
                    'CONSUMER_PUBLICATION_MODEL_ANCHOR_EXTERNAL')
            prepared = json.loads(baseline_bytes)
            prepared['defaultProfile']['cliModelId'] = requested['defaultProfile']['cliModelId']
            prepared['defaultProfile']['executionDigestModel'] = anchor
            prepared_bytes = (json.dumps(prepared, ensure_ascii=False, separators=(',', ':')) + '\n').encode()
            if model_operation == 'completed':
                require(old_bytes == prepared_bytes, 'CONSUMER_PUBLICATION_MODEL_READBACK_CHANGED')
            else:
                require(old_bytes in (baseline_bytes, prepared_bytes), 'CONSUMER_PUBLICATION_MODEL_CURRENT_CHANGED')
            require(lease['consumerDigest'] == execution_digest, 'CONSUMER_PUBLICATION_WRITER_LEASE_DIGEST_CHANGED')
            gate_path = claim_root / 'admission-v1.json'
            gate_bytes = _read(gate_path, options, limit=4096)
            # Validate the actual gate with its owning parser without inspecting
            # unrelated attempts: this transition changes no execution binding.
            gate_program = """import {pathToFileURL} from 'node:url';
const {createAdmissionControl}=await import(pathToFileURL(process.argv[1]));
const gate=await createAdmissionControl({root:process.argv[2],consumerDigest:process.argv[3]}).read();
console.log(JSON.stringify(gate));"""
            gate = execute(['/usr/bin/node', '--input-type=module', '-e', gate_program,
                            str(source / 'controller/src/admission-control.mjs'), str(claim_root), execution_digest], env)
            require(gate.get('phase') == 'open' and gate.get('consumerDigest') == execution_digest,
                    'CONSUMER_PUBLICATION_MODEL_GATE_NOT_OPEN')
            require(_read(desired, options) == desired_bytes
                    and _read(previous_desired, options) == previous_bytes
                    and _read(baseline, options) == baseline_bytes
                    and _read(consumer, options) == old_bytes
                    and _read(gate_path, options, limit=4096) == gate_bytes,
                    'CONSUMER_PUBLICATION_INPUT_CHANGED')
            # Recheck the live kernel lease at the actual mutation boundary.
            module['verify'](writer_lock_lease, lock_path, operation=operation,
                target=controller_revision, consumer_digest=execution_digest, owner_uid=owner_uid, boundary=boundary)
            if model_operation == 'publish':
                if not backup.exists():
                    _atomic(backup, baseline_bytes, 0o600)
                if old_bytes != prepared_bytes:
                    _atomic(consumer, prepared_bytes, 0o644)
                require(_read(consumer, options) == prepared_bytes
                        and _read(backup, options) == baseline_bytes
                        and _read(gate_path, options, limit=4096) == gate_bytes,
                        'CONSUMER_PUBLICATION_MODEL_READBACK_CHANGED')
                module['verify'](writer_lock_lease, lock_path, operation=operation,
                    target=controller_revision, consumer_digest=execution_digest, owner_uid=owner_uid, boundary=boundary)
            return {'status': 'PUBLISHED' if model_operation == 'publish' else 'VERIFIED', 'operationId': operation,
                    'target': revision, 'consumerDigest': execution_digest, 'scope': 'default-model-only'}

        def digest(path):
            # The product's actual validator owns normalization and digest rules.
            program = "import {pathToFileURL} from 'node:url'; const m=await import(pathToFileURL(process.argv[1])); console.log(JSON.stringify({digest:m.consumerDigest(m.loadConsumer(process.argv[2]))}));"
            value = execute(['/usr/bin/node', '--input-type=module', '-e', program, str(validator), str(path)], env).get('digest')
            require(isinstance(value, str) and re.fullmatch(r'[a-f0-9]{64}', value) is not None,
                    'CONSUMER_PUBLICATION_DIGEST_INVALID')
            return value

        desired_digest = digest(desired)
        require(_read(desired, options) == desired_bytes, 'CONSUMER_PUBLICATION_INPUT_CHANGED')
        current_digest = digest(consumer)
        receipt_path = config_root / 'serial-pool-compat-v1.json'
        pending_transition = False
        leased_recovery_pair = False
        if backup.exists():
            _read(backup, options)
            backup_digest = digest(backup)
            if backup_digest != current_digest:
                gate_name = 'admission-pool-v1.json' if receipt_path.exists() else 'admission-v1.json'
                gate = json.loads(_read(claim_root / gate_name, options, limit=4096))
                require(gate.get('operationId') == operation and gate.get('target') == revision
                        and gate.get('phase') in ('drained', 'applying'),
                        'CONSUMER_PUBLICATION_BACKUP_OPERATION_MISMATCH')
                require(gate.get('consumerDigest') in (backup_digest, current_digest),
                        'CONSUMER_PUBLICATION_BACKUP_CHANGED')
                pending_transition = gate['consumerDigest'] == backup_digest
                # A same-operation retry may follow the durable config rename
                # while this holder still owns the original consumer binding.
                # Only the protected backup plus the applying gate authenticate
                # that pair; an arbitrary current-digest change is not enough.
                leased_recovery_pair = (lease is not None and current_digest == desired_digest
                    and backup_digest == lease['consumerDigest'] and gate.get('phase') == 'applying')
        require(lease is None or lease['consumerDigest'] == current_digest or leased_recovery_pair,
                'CONSUMER_PUBLICATION_WRITER_LEASE_DIGEST_CHANGED')
        if desired_digest == current_digest and not pending_transition:
            # Code-only upgrades retain the original consumer binding, including
            # outstanding manual handoffs. They need no new config-change drain.
            snapshot = config_root / 'serial-pool-target-consumer-v1.json'
            if receipt_path.exists() and snapshot.exists():
                receipt = json.loads(_read(receipt_path, options))
                _read(snapshot, options)
                require(digest(snapshot) == receipt.get('target', {}).get('consumerDigest'),
                        'CONSUMER_PUBLICATION_SERIAL_TARGET_CHANGED')
            # Desired capacity is deliberately outside the admission digest.
            # Publish that change under this operation without rebinding claims.
            current_pool = json.loads(old_bytes).get('generalRunnerPool', {})
            desired_pool = json.loads(desired_bytes).get('generalRunnerPool', {})
            if current_pool.get('desiredCapacity') != desired_pool.get('desiredCapacity'):
                gate_name = 'admission-pool-v1.json' if receipt_path.exists() else 'admission-v1.json'
                gate = json.loads(_read(claim_root / gate_name, options, limit=4096))
                require(gate.get('operationId') == operation and gate.get('target') == revision
                        and gate.get('phase') in ('drained', 'applying') and gate.get('consumerDigest') == current_digest,
                        'CONSUMER_PUBLICATION_CAPACITY_OPERATION_UNPROVEN')
                require(_read(consumer, options) == old_bytes, 'CONSUMER_PUBLICATION_INPUT_CHANGED')
                _atomic(consumer, desired_bytes, 0o644)
                require(_read(consumer, options) == desired_bytes, 'CONSUMER_PUBLICATION_INPUT_CHANGED')
                return {'status': 'PUBLISHED', 'operationId': operation, 'target': revision, 'consumerDigest': current_digest}
            return {'status': 'UNCHANGED', 'operationId': operation, 'target': revision, 'consumerDigest': current_digest}

        if old_bytes == desired_bytes and backup.exists():
            _read(backup, options)
            previous_digest = digest(backup)
        else:
            checked = execute(['/usr/bin/node', str(cli), 'consumer-transition-check', '--operation', operation,
                               '--revision', revision], env)
            previous_digest = checked.get('previousDigest')
            require(checked.get('operationId') == operation and checked.get('target') == revision
                    and isinstance(previous_digest, str) and re.fullmatch(r'[a-f0-9]{64}', previous_digest) is not None,
                    'CONSUMER_PUBLICATION_PRECHECK_INVALID')
            if old_bytes == desired_bytes:
                return {'status': 'UNCHANGED', 'operationId': operation, 'target': revision, 'consumerDigest': previous_digest}
            if backup.exists():
                require(_read(backup, options) == old_bytes, 'CONSUMER_PUBLICATION_BACKUP_CHANGED')
            else:
                _atomic(backup, old_bytes, 0o600)

        if receipt_path.exists():
            receipt = json.loads(_read(receipt_path, options))
            target_digest = receipt.get('target', {}).get('consumerDigest')
            require(isinstance(target_digest, str) and re.fullmatch(r'[a-f0-9]{64}', target_digest) is not None,
                    'CONSUMER_PUBLICATION_SERIAL_RECEIPT_INVALID')
            snapshot = config_root / 'serial-pool-target-consumer-v1.json'
            if snapshot.exists():
                _read(snapshot, options)
                require(digest(snapshot) == target_digest, 'CONSUMER_PUBLICATION_SERIAL_TARGET_CHANGED')
            else:
                require(previous_digest == target_digest, 'CONSUMER_PUBLICATION_SERIAL_TARGET_UNAVAILABLE')
                _atomic(snapshot, _read(backup, options), 0o644)
                require(digest(snapshot) == target_digest, 'CONSUMER_PUBLICATION_SERIAL_TARGET_CHANGED')
        # The same lock excludes both manual and automatic admissions until the
        # new gate is durable. Never roll back a config after an uncertain effect.
        if old_bytes != desired_bytes:
            require(_read(consumer, options) == old_bytes, 'CONSUMER_PUBLICATION_INPUT_CHANGED')
            _atomic(consumer, desired_bytes, 0o644)
        try:
            result = execute(['/usr/bin/node', str(cli), 'consumer-transition', '--operation', operation,
                              '--previous-digest', previous_digest, '--revision', revision], env)
            # The native validator already bound desired_bytes to desired_digest.
            # Read back the protected file, including fields excluded from that
            # digest, while the same Writer lock still covers the transition.
            require(result.get('operationId') == operation and result.get('target') == revision
                    and result.get('phase') in ('drained', 'applying')
                    and result.get('consumerDigest') == desired_digest
                    and _read(consumer, options) == desired_bytes, 'CONSUMER_PUBLICATION_TRANSITION_UNPROVEN')
        except (ConsumerPublicationError, OSError) as error:
            raise ConsumerPublicationError('CONSUMER_PUBLICATION_TRANSITION_REQUIRES_RECOVERY',
                                           getattr(error, 'controller_diagnostic', None)) from None
        return {'status': 'PUBLISHED', 'operationId': operation, 'target': revision, 'consumerDigest': result['consumerDigest'],
                **({'controllerTiming': result['_transitionTiming']} if '_transitionTiming' in result else {})}
    finally:
        os.close(lock_fd)


def main():
    parser = argparse.ArgumentParser()
    for name in ('source', 'config-root', 'desired', 'claim-root', 'repository', 'operation', 'revision'):
        parser.add_argument('--' + name, required=True)
    parser.add_argument('--writer-lock-lease', default=os.environ.get('RELAY_WRITER_LOCK_LEASE'))
    parser.add_argument('--controller-revision')
    args = vars(parser.parse_args())
    try:
        print(json.dumps(publish(**args)))
    except Exception as error:
        try:
            # Both Ansible and same-operation recovery invoke this script from
            # the protected complete reviewed source tree, never a loose copy.
            import importlib.util
            sys.dont_write_bytecode = True
            spec = importlib.util.spec_from_file_location('relay_publication_failure_reporter',
                Path(__file__).resolve().parents[2] / 'lifecycle.py')
            reporter = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(reporter)
            reporter.report_failure(error, 'consumer-publication')
        except Exception as recorder:
            # Reporter acquisition cannot replace the original publication
            # classification or contaminate the sole stdout JSON envelope.
            summary = 'RELAY_DEPLOYMENT_FAILURE_EVIDENCE=' + json.dumps({
                'phase': 'consumer-publication', 'status': 'unavailable',
                'reason': 'HOST_REPORTER_UNAVAILABLE', 'recorderFailure': {'type': type(recorder).__name__}}) + '\n'
            try:
                sys.stderr.write(summary)
                sys.stderr.flush()
            except Exception:
                try:
                    os.write(2, summary.encode('ascii'))
                except OSError:
                    pass
        code = str(error) if isinstance(error, ConsumerPublicationError) else 'CONSUMER_PUBLICATION_FAILED'
        result = {'error_code': code}
        if isinstance(error, ConsumerPublicationError) and error.controller_diagnostic is not None:
            result['controller_diagnostic'] = error.controller_diagnostic
        print(json.dumps(result))
        raise SystemExit(1) from None


if __name__ == '__main__':
    main()
