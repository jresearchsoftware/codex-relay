"""Bounded Native deployment progress and protected causal diagnostics."""
from contextvars import ContextVar
import json
import os
import re
import subprocess
import sys

_LOG_NAME = r'relay-[0-9a-f]{12}-[a-z-]{1,40}-[A-Za-z0-9_-]{6,32}[.]log'
_operation = ContextVar('native_deployment_observation', default=None)
DRAIN_FAILURE = 'MANAGED_POOL_MAINTENANCE_NATIVE_IDLE_TIMEOUT'


class LifecycleCheckError(ValueError):
    pass

def public_log_reference(path):
    """Expose a minted log identity without publishing its host location."""
    from pathlib import Path
    name = Path(path).name
    if re.fullmatch(_LOG_NAME, name):
        return 'protected-log/' + name
    return 'protected-deployment-log'

def report_failure(error, phase, *, private_log=None):
    """Retain bounded causal detail in an existing protected log or host journal.

    This function is also embedded in the private, frozen target helper source.
    Public output contains a safe reference and recorder failures independently;
    messages, paths, stacks and subprocess evidence stay in the host channel.
    """
    import errno
    import json
    import os
    import re
    import stat
    import subprocess
    import traceback
    previous = getattr(error, '_deployment_failure_evidence', None)
    if isinstance(previous, dict) and previous.get('status') in ['stored', 'submitted']:
        return previous
    def redact(value, partial=False):
        try:
            value = str(value)
        except Exception as failure:
            return '[message unavailable: ' + type(failure).__name__ + ']'
        for key, secret in os.environ.items():
            if re.search(r'TOKEN|SECRET|PASSWORD|PRIVATE_KEY|CREDENTIAL', key, re.I) and len(secret) >= 4:
                value = value.replace(secret, '[REDACTED]')
                if partial:
                    # A timeout or bounded capture may stop mid-credential.
                    # Linear overlap matching avoids quadratic scans for long
                    # environment credentials; never publish a surviving prefix.
                    def trim_suffix(text, word):
                        table = [0] * len(word)
                        matched = 0
                        for index in range(1, len(word)):
                            while matched and word[index] != word[matched]:
                                matched = table[matched - 1]
                            if word[index] == word[matched]:
                                matched += 1
                            table[index] = matched
                        matched = 0
                        for character in text[-len(word):]:
                            while matched and character != word[matched]:
                                matched = table[matched - 1]
                            if character == word[matched]:
                                matched += 1
                            if matched == len(word):
                                matched = table[matched - 1]
                        return text[:-matched] + '[REDACTED PARTIAL]' if matched >= 4 else text
                    separator = '\n[bounded child capture: middle omitted]\n'
                    pieces = value.split(separator)
                    for index, piece in enumerate(pieces):
                        piece = trim_suffix(piece, secret)
                        # A tail capture can also begin inside a credential.
                        reverse = trim_suffix(piece[::-1], secret[::-1])
                        pieces[index] = reverse[::-1].replace(']LAITRAP DETCADER[', '[REDACTED PARTIAL]')
                    value = separator.join(pieces)
        value = re.sub(r'(?s)-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|$)', '[REDACTED PRIVATE KEY]', value)
        value = re.sub(r'\b(?:github_pat_[A-Za-z0-9_]{8,}|gh[pousr]_[A-Za-z0-9]{8,}|sk-[A-Za-z0-9_-]{8,})', '[REDACTED]', value)
        value = re.sub(r'(?i)("(?:authorization|access[_-]?token|refresh[_-]?token|token|password|secret|api[_-]?key)"\s*:\s*)"(?:\\.|[^"\\])*(?:"|\\?$)', r'\1"[REDACTED]"', value)
        value = re.sub(r"(?i)((?:authorization|access[_-]?token|refresh[_-]?token|token|password|secret|api[_-]?key)[\"']?\s*[:=]\s*)'[^']*(?:'|$)", r"\1'[REDACTED]'", value)
        value = re.sub(r'(?i)((?:authorization|access[_-]?token|refresh[_-]?token|token|password|secret|api[_-]?key)[\"\x27]?\s*[:=]\s*[\"\x27]?)(?:(?:bearer|basic)\s+)?[^\s,\"\x27}]+', r'\1[REDACTED]', value)
        return value
    def bounded(value, limit):
        if len(value) <= limit:
            return value
        marker = '\n[diagnostic text: middle omitted]\n'
        head = (limit - len(marker)) // 2
        return value[:head] + marker + value[-(limit - len(marker) - head):]
    phase = phase if re.fullmatch(r'[A-Za-z0-9_-]{1,80}', phase) else 'deployment'
    causes, seen, current = [], set(), error
    while isinstance(current, BaseException) and id(current) not in seen and len(causes) < 4:
        seen.add(id(current))
        message = redact(current)
        row = {'type': type(current).__name__, 'message': bounded(message, 4096), 'messageTruncated': len(message) > 4096}
        if isinstance(current, OSError) and current.errno in errno.errorcode:
            row['errno'] = errno.errorcode[current.errno]
        if isinstance(current, subprocess.CalledProcessError):
            row['exit'] = current.returncode
            if isinstance(current.returncode, int) and current.returncode < 0:
                row['signal'] = -current.returncode
        if (isinstance(current, (subprocess.CalledProcessError, subprocess.TimeoutExpired))
                or isinstance(getattr(current, 'capture_bytes', None), dict)):
            for channel in ['stdout', 'stderr']:
                captured = getattr(current, channel, None)
                row[channel + 'Availability'] = 'available' if captured is not None else 'unavailable'
                if captured is not None:
                    captured_bytes = len(captured if isinstance(captured, bytes) else str(captured).encode('utf-8'))
                    row[channel + 'Bytes'] = getattr(current, 'capture_bytes', {}).get(channel, captured_bytes)
                    row[channel + 'Truncated'] = (row[channel + 'Bytes'] > captured_bytes
                        or (b'[bounded child capture: middle omitted]' in captured if isinstance(captured, bytes)
                            else '[bounded child capture: middle omitted]' in str(captured)))
            if getattr(current, 'stderr', None):
                stderr = redact(current.stderr.decode('utf-8', errors='replace') if isinstance(current.stderr, bytes) else current.stderr, partial=isinstance(current, subprocess.TimeoutExpired) or row.get('stderrTruncated', False))
                row['stderr'], row['stderrTruncated'] = bounded(stderr, 8192), len(stderr) > 8192 or row.get('stderrTruncated', False)
                if '[REDACTED' in stderr:
                    row['stderrAvailability'] = 'redacted'
            if getattr(current, 'stdout', None):
                stdout = redact(current.stdout.decode('utf-8', errors='replace') if isinstance(current.stdout, bytes) else current.stdout, partial=isinstance(current, subprocess.TimeoutExpired) or row.get('stdoutTruncated', False))
                row['stdout'], row['stdoutTruncated'] = bounded(stdout, 8192), len(stdout) > 8192 or row.get('stdoutTruncated', False)
                if '[REDACTED' in stdout:
                    row['stdoutAvailability'] = 'redacted'
        if isinstance(current, subprocess.TimeoutExpired):
            row['timeoutSeconds'] = current.timeout
        if hasattr(current, 'observation'):
            try:
                observation = redact(json.dumps(current.observation, ensure_ascii=True, sort_keys=True))
                row['observation'] = json.loads(observation) if len(observation) <= 8192 else {'status': 'bounded-omitted'}
            except Exception:
                row['observation'] = {'status': 'unavailable'}
        causes.append(row)
        current = current.__cause__ or current.__context__
    try:
        stack = redact(''.join(traceback.format_exception(error)))
    except Exception as failure:
        stack = '[stack unavailable: ' + type(failure).__name__ + ']'
    record = {'version': 1, 'phase': phase, 'causes': causes,
              'stack': bounded(stack, 32768), 'stackTruncated': len(stack) > 32768}
    correlation = {key: os.environ[name] for key, name in [('runId', 'GITHUB_RUN_ID'),
                   ('runAttempt', 'GITHUB_RUN_ATTEMPT')]
                   if re.fullmatch(r'[1-9][0-9]{0,19}', os.environ.get(name, ''))}
    if correlation:
        record['correlation'] = correlation
    if private_log is not None:
        record['protectedLog'] = str(private_log)
    payload = json.dumps(record, ensure_ascii=True, separators=(',', ':'))
    result = {'phase': phase, 'status': 'unavailable', 'reason': 'NO_CONFIGURED_HOST_STORE'}
    recorder = None
    root = os.geteuid() == 0 and os.getuid() == 0
    if private_log is not None:
        try:
            fd = os.open(private_log, os.O_WRONLY | os.O_APPEND | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(fd, 'w') as stream:
                info = os.fstat(stream.fileno())
                if not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or (root and info.st_gid != 0) or stat.S_IMODE(info.st_mode) not in ({0o600, 0o640} if root else {0o600}) or info.st_nlink != 1:
                    raise ValueError('protected-log-unproven')
                stream.write('RELAY_DEPLOYMENT_CAUSAL_EVIDENCE=' + payload + '\n')
                stream.flush()
                os.fsync(stream.fileno())
            result = {'phase': phase, 'status': 'stored', 'destination': 'existing-protected-deployment-log'}
        except Exception as failure:
            recorder = {'type': type(failure).__name__}
            if isinstance(failure, OSError) and failure.errno in errno.errorcode:
                recorder['errno'] = errno.errorcode[failure.errno]
            record['recorderFailure'] = {**recorder, 'message': redact(failure)[:4096]}
            payload = json.dumps(record, ensure_ascii=True, separators=(',', ':'))
    if result['status'] != 'stored' and root:
        try:
            journal = os.stat('/run/systemd/journal/socket', follow_symlinks=False)
            if not stat.S_ISSOCK(journal.st_mode) or journal.st_uid != 0:
                raise ValueError('host-journal-unproven')
            written = subprocess.run(['/usr/bin/logger', '--journald'],
                input='SYSLOG_IDENTIFIER=codex-relay-deployment\nPRIORITY=3\nMESSAGE=' + payload + '\n',
                text=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=5, check=False)
            if written.returncode:
                raise subprocess.CalledProcessError(written.returncode, '/usr/bin/logger --journald', stderr=written.stderr)
            result = {'phase': phase, 'status': 'submitted', 'destination': 'existing-host-journal',
                      'identifier': 'codex-relay-deployment', 'readback': 'not-performed'}
        except Exception as failure:
            result['reason'] = 'HOST_JOURNAL_UNAVAILABLE'
            recorder = {'type': type(failure).__name__, **({'previous': recorder} if recorder else {})}
            if isinstance(failure, OSError) and failure.errno in errno.errorcode:
                recorder['errno'] = errno.errorcode[failure.errno]
            if isinstance(failure, subprocess.CalledProcessError):
                recorder['exit'] = failure.returncode
                recorder['messageAvailability'] = 'redacted'
    if result['status'] not in ['stored', 'submitted']:
        # Pre-install/owner controllers may have no root journal. Reuse the
        # deployment's private temporary-log mechanism, with no service/config
        # prerequisite and no public host path. Keep the original record bounded.
        try:
            import tempfile
            prefix = 'relay-' + os.urandom(6).hex() + '-causal-'
            descriptor, fallback_path = tempfile.mkstemp(prefix=prefix, suffix='.log')
            with os.fdopen(descriptor, 'w') as stream:
                os.fchmod(stream.fileno(), 0o600)
                if recorder:
                    record['recorderFailure'] = recorder
                stream.write('RELAY_DEPLOYMENT_CAUSAL_EVIDENCE=' + json.dumps(record, ensure_ascii=True, separators=(',', ':')) + '\n')
                stream.flush()
                os.fsync(stream.fileno())
            result = {'phase': phase, 'status': 'stored', 'destination': 'existing-private-deployment-log',
                      'reference': 'protected-log/' + os.path.basename(fallback_path)}
        except Exception as failure:
            result['reason'] = 'PRIVATE_LOG_FALLBACK_UNAVAILABLE'
            recorder = {'type': type(failure).__name__, **({'previous': recorder} if recorder else {})}
            if isinstance(failure, OSError) and failure.errno in errno.errorcode:
                recorder['errno'] = errno.errorcode[failure.errno]
    if recorder:
        result['recorderFailure'] = recorder
    summary = 'RELAY_DEPLOYMENT_FAILURE_EVIDENCE=' + json.dumps(result, sort_keys=True) + '\n'
    try:
        __import__('sys').stderr.write(summary)
        __import__('sys').stderr.flush()
    except Exception:
        # Independent descriptor fallback: a failed stream must not replace the
        # original operation error. Host/descriptor failure can defeat both.
        try:
            os.write(2, summary.encode('ascii'))
        except OSError:
            pass
    try:
        error._deployment_failure_evidence = result
    except (AttributeError, TypeError):
        pass  # Optional duplicate-report suppression owns no operation evidence.
    return result

def failure_reporting_source():
    """Freeze the same stdlib-only reporter into existing private target calls."""
    import inspect
    return inspect.getsource(report_failure) + '\n'

def require(condition, code):
    if not condition:
        raise LifecycleCheckError(code)

POOL_DRAIN_PROGRESS_PATTERN = (
    r'POOL_DRAIN_PROGRESS phase=general-runner-(?:preflight|intake|drain)'
    r' nativeIdle=(?:true|false|UNAVAILABLE)'
    r' busy=(?:[0-9]{1,2}|UNAVAILABLE) ready=(?:[0-9]{1,2}|UNAVAILABLE) runnerUnknown=[0-9]{1,2}'
    r' elapsedSeconds=[0-9]{1,5} timeoutSeconds=[0-9]{1,5}'
    r' reason=(?:observing|waiting-for-native-work|waiting-for-runners|native-observation-unavailable|inventory-unavailable|drained)')
DRAIN_PROGRESS_PATTERN = POOL_DRAIN_PROGRESS_PATTERN


def drain_progress(line):
    """Forward only bounded, nonsecret admission and pool progress.

    stdout remains the single JSON capability result. Arbitrary stderr, task
    descriptions, configuration and backend output stay in their private channel.
    """
    if len(line) <= 4096 and re.fullmatch(DRAIN_PROGRESS_PATTERN, line):
        print(line, flush=True)
        return True
    return False

def drain_observation(value, repository):
    """Project the bounded facts that the owner of the selected target may see."""
    import re
    if not isinstance(value, dict):
        return {}
    bounds = {'elapsedSeconds': 1_000_000, 'busyRunners': 32, 'restoredRunners': 32}
    result = {key: value[key] for key, limit in bounds.items()
              if type(value.get(key)) is int and 0 <= value[key] <= limit}
    if type(value.get('nativeIdle')) is bool:
        result['nativeIdle'] = value['nativeIdle']

    return result

def drain_observation_source():
    """Use the same bounded projection in the existing isolated pool helper."""
    import inspect
    return f'DRAIN_FAILURE = {DRAIN_FAILURE!r}\n' + inspect.getsource(drain_observation) + '\n'


def start_failure_observation(operation, phase=None, run=None):
    return _operation.set({'operation': operation, 'phase': phase, 'run': run, 'boundary': 'inputs',
                           'effect': 'not-entered', 'backend_attempts': 0})


def stop_failure_observation(token):
    _operation.reset(token)


def observe_failure_state(**observed):
    state = _operation.get()
    if state is not None:
        state.update(observed)


def observe_deployment_phase(phase):
    observe_failure_state(phase=phase, backend=None, backend_exit=None)


def observe_backend_start():
    state = _operation.get()
    if state is not None:
        observe_failure_state(boundary='backend-started', backend_attempts=state['backend_attempts'] + 1,
                              backend='ansible-playbook', backend_exit=None)


def observe_target_mutation():
    observe_failure_state(effect='possible')


def deployment_failure(error, evidence=None):
    from config import InvalidConfig
    from native_operation import NativeOperationError
    code = error.code if isinstance(error, NativeOperationError) else type(error).__name__
    if isinstance(error, InvalidConfig):
        match = re.match(r'^INVALID_DEPLOYMENT_CONFIG:((?:workflow|deployment|projection|consumer|resolved|explicit|clean)-[a-z-]{1,90})(?=[:;]|$)', str(error))
        if match:
            code = match[1]
            if code in ['workflow-file-unavailable', 'workflow-regular-file']:
                code += ':inspect-file-type-and-access'
    state = _operation.get() or {}
    reference = state.get('log') or (evidence or {}).get('reference') or 'the original protected deployment log'
    if not isinstance(reference, str) or not re.fullmatch(r'[A-Za-z0-9_./-]{1,160}', reference):
        reference = 'the original protected deployment log'
    phase = state.get('phase')
    phase = phase if isinstance(phase, str) and re.fullmatch('[a-z-]{1,40}', phase) else 'operation'
    actor = 'Native owner lifecycle' if state.get('operation') == 'owner' else 'Native deployment'
    run = state.get('run') or os.environ.get('GITHUB_RUN_ID', '')
    correlation = ' (Actions run ' + str(run) + ')' if re.fullmatch('[1-9][0-9]{0,19}', str(run)) else ''
    sentences = [actor + ' ' + phase + ' failed' + correlation + ' (' + code + ').']
    current, seen = error, set()
    while isinstance(current, BaseException) and id(current) not in seen and len(seen) < 5:
        seen.add(id(current))
        row = getattr(current, 'observation', None)
        if isinstance(row, dict) and row.get('method') in ['GET', 'POST', 'DELETE'] and row.get('endpoint') in [
                'Actions runs', 'Git refs or objects', 'repository contents', 'App installation', 'repositories']:
            reason = {'timeout': 'timed out', 'network': 'failed at the network boundary',
                      'rate-limit': 'was rate-limited', 'invalid-response': 'returned an invalid response',
                      'http': 'failed'}.get(row.get('reason'), 'failed')
            status = row.get('status')
            http = ' (HTTP ' + str(status) + ')' if type(status) is int and 100 <= status <= 599 else ''
            attempts = row.get('attempts')
            stopped = {'attempt-limit': 'the read attempt limit was reached',
                       'deadline': 'the deadline left no time to retry',
                       'provider-delay': 'the provider-directed wait exceeded the read budget',
                       'non-transient': 'the failure did not qualify for retry',
                       'mutation': 'the mutation result must be reconciled before retry'}.get(row.get('stopped'))
            if type(attempts) is int and 1 <= attempts <= 3 and stopped:
                sentences.append('GitHub ' + row['method'] + ' (' + row['endpoint'] + ') ' + reason + http
                    + '. ' + str(attempts) + ' request attempt(s); recovery stopped because ' + stopped + '.')
                action = ('Check the GitHub rate-limit reset for the configured reader.' if row.get('reason') == 'rate-limit'
                    else 'Verify the configured read credential and selected repository binding.' if status in [401,403,404]
                    else 'Verify that the host can read the selected GitHub repository.')
                sentences.append(action)
                break
        import errno
        if isinstance(current, OSError) and current.errno in errno.errorcode:
            sentences.append('The operating system reported ' + errno.errorcode[current.errno] + '.')
            break
        if isinstance(current, subprocess.CalledProcessError) and type(current.returncode) is int:
            sentences.append('A deployment dependency exited with code ' + str(current.returncode) + '.')
            break
        if isinstance(current, subprocess.TimeoutExpired):
            sentences.append('A deployment dependency exceeded its deadline.')
            break
        current = current.__cause__ or current.__context__
    if state.get('backend') in ['ansible-playbook','release-artifacts','native-runtime',
            'codex-package-and-runtime','native-github','production-runner-package'] and type(state.get('backend_exit')) is int:
        sentences.append('Ansible exited with code ' + str(state['backend_exit']) + ' while reporting ' + state['backend'] + '.')
    attempts = state.get('backend_attempts')
    if type(attempts) is int and 0 < attempts < 100:
        sentences.append(str(attempts) + ' backend invocation(s) started in this command.')
    if state.get('effect') == 'not-entered':
        sentences.append('This invocation did not enter a target installation or activation mutation.')
    else:
        sentences.append('The target may have changed; reconcile the original operation before another mutation.')
    for field, label in [('installed', 'Last observed installed product'), ('requested', 'Selected product')]:
        value = state.get(field)
        if isinstance(value, str) and re.fullmatch('[a-f0-9]{40}', value):
            sentences.append(label + ': ' + value + '.')
    if state.get('active_effect') == 'not-entered':
        sentences.append('This invocation did not enter active-installation changes; protected release/cache staging may remain. '
                         'Correct the reported preflight prerequisite before repeating the same authorized operation.')
    if state.get('repair') is True:
        sentences.append('Preserve the failed and correction evidence; continue only the exact authorized Repair. '
                         'After pending is cleared, use the exact correction UUID for readback, not a new Apply.')
    sentences.append('The installed product is unverified. Runtime activation is unverified.')
    if (evidence or {}).get('status') not in ['stored','submitted']:
        sentences.append('Protected evidence retention could not be verified.')
    sentences.append('Inspect the original deployment operation and ' + reference + ' before recovery.')
    return ' '.join(sentences)



def print_terminal_failure(error, phase, recorder, *, owner_summary=False):
    try:
        evidence = recorder(error, phase)
    except Exception:
        evidence = {'status': 'unavailable'}
    message = deployment_failure(error, evidence)
    print(message, file=sys.stderr, flush=True)
    if owner_summary:
        print('RELAY_OWNER_LIFECYCLE_REPORT=' + json.dumps(message, ensure_ascii=True), flush=True)
