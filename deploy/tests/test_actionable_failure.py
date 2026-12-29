"""Fault injection through the owner/CLI entrypoints without an installed host."""
import errno
import importlib.util
import json
import hashlib
import os
import tempfile
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'deploy'))
import git_intent
import lifecycle
import owner_lifecycle
import repository_source

REVISION = 'a' * 40
SECRET = 'opaque-private-fixture-value'


def stable_metadata(path, *, follow=True):
    info = path.stat() if follow else path.lstat()
    return tuple(getattr(info, 'st_' + field) for field in
        ('dev', 'ino', 'mode', 'uid', 'gid', 'nlink', 'size', 'mtime_ns', 'ctime_ns'))


class NativeResponses:
    def __init__(self, monkeypatch, responses):
        self.responses = iter(responses)
        self.calls = []
        self.waits = []
        self.closed = 0
        monkeypatch.setattr(git_intent.http.client, 'HTTPSConnection', lambda host, **_: self)
        monkeypatch.setattr(git_intent.time, 'sleep', self.waits.append)
        monkeypatch.setattr(git_intent.random, 'uniform', lambda *_: .25)

    def request(self, method, _url, **_kwargs):
        self.calls.append(method)

    def getresponse(self):
        item = next(self.responses)
        if isinstance(item, BaseException):
            raise item
        status, headers, body = item
        return SimpleNamespace(status=status, getheader=headers.get, read=lambda limit: body[:limit])

    def close(self):
        self.closed += 1


def owner_apply(monkeypatch, operation):
    def run(_request):
        lifecycle.observe_failure_state(phase='apply', requested=REVISION, run='281')
        operation()
    monkeypatch.setattr(owner_lifecycle, 'run', run)
    monkeypatch.setattr(owner_lifecycle, 'report_failure', lambda *_: {'status': 'unavailable'})
    return owner_lifecycle.main(['fixture'])


def test_owner_apply_read_recovery_keeps_original_invocation(monkeypatch, capsys):
    good = json.dumps({'ref': 'refs/heads/main', 'object': {'type': 'commit', 'sha': REVISION}}).encode()
    transport = NativeResponses(monkeypatch, [(504, {}, SECRET.encode()), (200, {}, good)])
    applies = []
    def operation():
        assert owner_lifecycle.public_main('example/repository') == REVISION
        applies.append(REVISION)
    assert owner_apply(monkeypatch, operation) == 0
    assert applies == [REVISION]
    assert transport.calls == ['GET', 'GET']
    assert transport.waits == [.25]
    assert capsys.readouterr().err == ''


@pytest.mark.parametrize('response, count, first, stopped, next_action', [
    ((504, {}, SECRET.encode()), 3, 'HTTP 504', 'read attempt limit', 'host can read the selected GitHub repository'),
    (TimeoutError(SECRET), 3, 'timed out', 'read attempt limit', 'host can read the selected GitHub repository'),
    ((403, {}, SECRET.encode()), 1, 'HTTP 403', 'did not qualify for retry', 'configured read credential'),
    ((429, {'Retry-After': '120'}, SECRET.encode()), 1, 'HTTP 429', 'provider-directed wait exceeded', 'GitHub rate-limit reset'),
])
def test_owner_apply_final_text_preserves_ordinary_http_cause(monkeypatch, capsys, response, count, first, stopped, next_action):
    transport = NativeResponses(monkeypatch, [response] * count)
    assert owner_apply(monkeypatch, lambda: owner_lifecycle.public_main('example/repository')) == 1
    public = capsys.readouterr().err
    assert 'Native owner lifecycle apply failed (Actions run 281)' in public
    assert 'GitHub GET (Git refs or objects)' in public and first in public
    assert f'{count} request attempt' in public and stopped in public
    assert 'did not enter a target installation or activation mutation' in public
    assert 'Protected evidence retention could not be verified' in public
    assert next_action in public and SECRET not in public
    assert transport.calls == ['GET'] * count and transport.closed == count
    assert len(transport.waits) == count - 1


def test_provider_retry_after_and_primary_reset_are_honored(monkeypatch):
    now = 1000
    monkeypatch.setattr(git_intent.time, 'time', lambda: now)
    transport = NativeResponses(monkeypatch, [
        (403, {'Retry-After': '1', 'X-RateLimit-Remaining': '0', 'X-RateLimit-Reset': '1003'}, b'{}'),
        (200, {}, b'{}')
    ])
    assert git_intent.github_api('/repos/example/repository') == {}
    assert transport.calls == ['GET', 'GET']
    assert transport.waits == [3.25]


def test_source_token_write_is_not_repeated_after_lost_response(monkeypatch):
    transport = NativeResponses(monkeypatch, [(504, {'Retry-After': '2'}, SECRET.encode())])
    with pytest.raises(repository_source.APIError) as caught:
        repository_source.github_api('POST', '/app/installations/1/access_tokens')
    assert caught.value.status == 504
    assert caught.value.__cause__.observation['stopped'] == 'mutation'
    assert transport.calls == ['POST'] and transport.waits == []


def deployment_cli():
    definition = importlib.util.spec_from_file_location('relay_actionable_cli', ROOT / 'deploy/relay-deploy.py')
    cli = importlib.util.module_from_spec(definition)
    definition.loader.exec_module(cli)
    return cli


def test_failed_backend_reports_exit_and_unverified_native_state_at_real_cli_boundary(monkeypatch, tmp_path, capsys):
    cli = deployment_cli()
    log_path = tmp_path / 'relay-aaaaaaaaaaaa-apply-fixture.log'
    monkeypatch.setattr(cli, 'arguments', lambda: SimpleNamespace(phase='apply'))
    monkeypatch.setattr(cli, 'report_failure', lambda *_args, **_kwargs: {'status': 'unavailable'})
    calls = []
    def run(args):
        calls.append('apply')
        lifecycle.observe_failure_state(phase=args.phase, requested=REVISION,
            log=lifecycle.public_log_reference(log_path))
        with log_path.open('w') as log:
            log_path.chmod(0o600)
            code = cli.run_backend([sys.executable, '-c',
                f'import sys; print("TASK [relay_runtime : private message] ***"); print("{SECRET}"); sys.exit(7)'],
                tmp_path, None, log)
        assert code == 7
        raise RuntimeError('BACKEND_FAILED')
    monkeypatch.setattr(cli, 'run', run)
    assert cli.main() == 1
    output = capsys.readouterr()
    assert 'Native deployment apply failed' in output.err
    assert 'Ansible exited with code 7 while reporting native-runtime' in output.err
    assert '1 backend invocation(s) started' in output.err
    assert 'The installed product is unverified. Runtime activation is unverified.' in output.err
    assert 'The target may have changed' in output.err
    assert 'protected-log/relay-aaaaaaaaaaaa-apply-fixture.log' in output.err
    assert 'before recovery' in output.err
    assert SECRET in log_path.read_text() and SECRET not in output.err + output.out
    assert str(tmp_path) not in output.err and calls == ['apply']


@pytest.mark.parametrize('mutated', [False, True])
def test_real_native_dependency_failure_keeps_effect_boundary_and_private_output(monkeypatch, capsys, mutated):
    def operation():
        if mutated:
            lifecycle.observe_target_mutation()
        owner_lifecycle.public_primitive([sys.executable, '-c',
            f'import sys; print("{SECRET}"); print("{SECRET}",file=sys.stderr); sys.exit(17)'])
    assert owner_apply(monkeypatch, operation) == 1
    output = capsys.readouterr()
    assert 'A deployment dependency exited with code 17.' in output.err
    # Once the actual mutating child starts, the outer lifecycle cannot infer
    # no effects from missing streamed observations (or its own ContextVar).
    assert 'The target may have changed' in output.err
    assert 'did not enter a target installation or activation mutation' not in output.err
    assert 'installed product is unverified' in output.err and 'Runtime activation is unverified' in output.err
    assert SECRET not in output.out + output.err
    assert json.loads(output.out.split('RELAY_OWNER_LIFECYCLE_REPORT=')[1]) in output.err


def test_terminal_recorder_exception_does_not_replace_the_primary_os_cause(monkeypatch, capsys):
    def fail(_request):
        raise PermissionError(errno.EACCES, SECRET)
    def unavailable(*_args):
        raise OSError(errno.ENOSPC, 'secondary private failure')
    monkeypatch.setattr(owner_lifecycle, 'run', fail)
    monkeypatch.setattr(owner_lifecycle, 'report_failure', unavailable)
    assert owner_lifecycle.main(['fixture']) == 1
    public = capsys.readouterr().err
    assert 'EACCES' in public and 'Protected evidence retention could not be verified' in public
    assert SECRET not in public and 'secondary private' not in public


@pytest.mark.parametrize('private', [SECRET, 'OPAQUE_PRIVATE_FIXTURE_VALUE'])
def test_unknown_exception_messages_are_not_public_predicate_codes(monkeypatch, capsys, private):
    def fail(_request):
        raise RuntimeError(private)
    monkeypatch.setattr(owner_lifecycle, 'run', fail)
    monkeypatch.setattr(owner_lifecycle, 'report_failure', lambda *_: {'status': 'unavailable'})
    assert owner_lifecycle.main(['fixture']) == 1
    output = capsys.readouterr()
    assert private not in output.out + output.err
    assert 'RuntimeError' in output.err


@pytest.mark.parametrize('forged', [
    {'method': SECRET, 'endpoint': 'Git refs or objects', 'status': 403, 'attempts': 1, 'stopped': 'non-transient'},
    {'method': 'GET', 'endpoint': SECRET, 'status': 403, 'attempts': 1, 'stopped': 'non-transient'},
    {'method': 'GET', 'endpoint': 'Git refs or objects', 'status': SECRET, 'attempts': SECRET, 'stopped': SECRET},
])
def test_public_http_observation_ignores_unbounded_provider_fields(monkeypatch, capsys, forged):
    def operation():
        error = RuntimeError('provider detail [' + SECRET + ']')
        error.observation = {**forged, 'private': SECRET}
        raise error
    assert owner_apply(monkeypatch, operation) == 1
    output = capsys.readouterr()
    assert SECRET not in output.out + output.err
    assert 'GitHub GET' not in output.err


@pytest.mark.parametrize('known', ['correct', 'foreign-revision', 'unavailable'])
def test_native_diagnose_reads_only_bound_installed_identity(monkeypatch, capsys, tmp_path, known):
    import native_maintenance
    source = tmp_path / 'fixture/releases' / REVISION / 'reviewed-source'
    reads = []
    def inspect(path):
        reads.append(path)
        if known == 'unavailable':
            raise PermissionError(errno.EACCES, SECRET)
        return {'revision': REVISION if known == 'correct' else 'b' * 40,
                'private': SECRET, 'config': {'token': SECRET}}
    monkeypatch.setattr(owner_lifecycle, 'ROOT', source)
    monkeypatch.setattr(owner_lifecycle.os, 'geteuid', lambda: 0)
    monkeypatch.setattr(native_maintenance, 'installed', inspect)
    monkeypatch.setattr(owner_lifecycle, 'report_failure', lambda *_: {'status': 'unavailable'})
    monkeypatch.setattr(owner_lifecycle.git_intent, 'read_token', lambda *_: pytest.fail('must not read the Git token'))
    monkeypatch.setattr(owner_lifecycle, 'run_child', lambda *_a, **_k: pytest.fail('read-only diagnosis must not start a child'))
    assert owner_lifecycle.main(['diagnose:' + REVISION]) == (0 if known == 'correct' else 1)
    output = capsys.readouterr()
    assert reads == [source] and SECRET not in output.out + output.err
    assert not (tmp_path / 'fixture').exists()
    if known == 'correct':
        assert json.loads(output.out.removeprefix('RELAY_NATIVE_DIAGNOSIS=')) == {'runtime': 'native', 'revision': REVISION}
        assert output.err == ''
    else:
        assert 'RELAY_NATIVE_DIAGNOSIS=' not in output.out
        assert 'RELAY_OWNER_LIFECYCLE_BLOCKED=' in output.err


def test_actual_causal_recorder_reuses_private_log_and_redacts_new_evidence(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv('GITHUB_TOKEN', SECRET)
    log = tmp_path / 'relay-aaaaaaaaaaaa-apply-abcdef.log'
    original = 'Original private output ' + SECRET + '\n'
    log.write_text(original);log.chmod(0o600)
    before = log.stat()
    error = subprocess.CalledProcessError(7, ['fixed'], output=SECRET, stderr=SECRET)
    result = lifecycle.report_failure(error, 'native-deployment', private_log=log)
    assert result['status'] == 'stored'
    raw = log.read_text()
    assert raw.startswith(original)
    record = json.loads(raw.split('RELAY_DEPLOYMENT_CAUSAL_EVIDENCE=', 1)[1])
    assert record['causes'][0]['exit'] == 7 and record['protectedLog'] == str(log)
    assert SECRET not in json.dumps(record) and '[REDACTED]' in json.dumps(record)
    assert (log.stat().st_ino, log.stat().st_mode) == (before.st_ino, before.st_mode)
    assert lifecycle.report_failure(error, 'native-deployment', private_log=log) == result
    assert log.read_text() == raw
    public = capsys.readouterr()
    assert SECRET not in public.out + public.err and str(tmp_path) not in public.out + public.err


@pytest.mark.parametrize('unsafe', ['symlink', 'hardlink', 'world-writable'])
def test_causal_recorder_refuses_unsafe_log_and_keeps_original_before_private_fallback(monkeypatch, tmp_path, capsys, unsafe):
    import tempfile
    original = tmp_path / 'original'
    original.write_text('Unrelated private source');original.chmod(0o600)
    log = tmp_path / 'relay-aaaaaaaaaaaa-apply-abcdef.log'
    if unsafe == 'symlink': log.symlink_to(original)
    elif unsafe == 'hardlink': log.hardlink_to(original)
    else: log.write_text('Private log');log.chmod(0o666)
    raw = original.read_bytes()
    before = stable_metadata(original)
    log_raw = log.read_bytes()
    log_before = stable_metadata(log, follow=False)
    def no_host_store(*_args, **_kwargs):
        raise FileNotFoundError(errno.ENOENT, 'fixture journal unavailable')
    monkeypatch.setattr(lifecycle.subprocess, 'run', no_host_store)
    create = tempfile.mkstemp
    monkeypatch.setattr(tempfile, 'mkstemp', lambda **kwargs: create(**{**kwargs, 'dir': tmp_path}))
    result = lifecycle.report_failure(PermissionError(errno.EACCES, SECRET), 'native-deployment', private_log=log)
    assert result['status'] == 'stored' and result['destination'] == 'existing-private-deployment-log'
    assert original.read_bytes() == raw and stable_metadata(original) == before
    assert log.read_bytes() == log_raw and stable_metadata(log, follow=False) == log_before
    fallback = tmp_path / Path(result['reference']).name
    assert fallback.is_file() and fallback.stat().st_mode & 0o777 == 0o600
    record = json.loads(fallback.read_text().split('RELAY_DEPLOYMENT_CAUSAL_EVIDENCE=', 1)[1])
    failures = []
    retained = record['recorderFailure']
    while isinstance(retained, dict):
        failures.append(retained['type'])
        retained = retained.get('previous')
    assert any(kind in ['OSError', 'ValueError'] for kind in failures)
    assert record['causes'][0]['errno'] == 'EACCES'
    public = capsys.readouterr()
    assert SECRET not in public.out + public.err and str(tmp_path) not in public.out + public.err


def test_successive_actual_backend_calls_retire_previous_dependency_and_exit(tmp_path, capsys):
    cli = deployment_cli()
    observation = lifecycle.start_failure_observation('deployment', phase='install')
    try:
        with (tmp_path / 'backend.log').open('w') as log:
            for role, code in [('relay_artifacts', 0), (SECRET, 7)]:
                assert cli.run_backend([sys.executable, '-c',
                    f'import sys; print("TASK [{role} : private message] ***"); sys.exit({code})'],
                    tmp_path, None, log) == code
        text = lifecycle.deployment_failure(RuntimeError('unknown private [' + SECRET + ']'))
        assert 'Ansible exited with code 7 while reporting ansible-playbook' in text
        assert 'Ansible exited with code 0' not in text and 'release-artifacts' not in text
        assert '2 backend invocation(s) started' in text and 'The target may have changed' in text
        assert SECRET not in text
    finally:
        lifecycle.stop_failure_observation(observation)
    assert SECRET not in capsys.readouterr().out


@pytest.fixture
def native_diagnostic(monkeypatch):
    import native_maintenance
    if os.name != 'posix' or os.geteuid() != 0:
        pytest.skip('actual root-owned Native diagnostic log qualification')
    with tempfile.TemporaryDirectory(prefix='relay-native-diagnostic-', dir='/run') as directory:
        root = Path(directory)
        install = root / 'opt/fixture-relay'
        source = install / 'releases' / REVISION / 'reviewed-source'
        logs = root / 'logs'
        parent = logs / install.name / 'owner-lifecycle-logs'
        parent.mkdir(parents=True, mode=0o700)
        reads = []
        def inspect(path):
            reads.append(path)
            assert path == source
            return {'revision': REVISION, 'install': install, 'private': SECRET}
        monkeypatch.setattr(owner_lifecycle, 'ROOT', source)
        monkeypatch.setattr(owner_lifecycle, 'DIAGNOSTIC_LOG_ROOT', logs)
        monkeypatch.setattr(native_maintenance, 'installed', inspect)
        monkeypatch.setattr(owner_lifecycle, 'report_failure', lambda *_: {'status': 'unavailable'})
        monkeypatch.setattr(owner_lifecycle.git_intent, 'read_token', lambda *_: pytest.fail('must not read the Git token'))
        monkeypatch.setattr(owner_lifecycle, 'run_child', lambda *_a, **_k: pytest.fail('diagnose must not start a child'))
        yield root, parent, reads


@pytest.mark.parametrize('mode', [0o600, 0o640])
def test_native_owner_diagnose_returns_only_fixed_log_metadata(native_diagnostic, capsys, mode):
    root, parent, reads = native_diagnostic
    name = 'relay-aaaaaaaaaaaa-native-abcdef.log'
    log = parent / name
    raw = (SECRET + '\npassword=private\n').encode() + b'\x00\xff\n'
    log.write_bytes(raw);log.chmod(mode)
    before = log.stat()
    assert owner_lifecycle.main(['diagnose:' + REVISION + ':' + name]) == 0
    output = capsys.readouterr()
    assert output.err == '' and SECRET not in output.out and str(root) not in output.out
    receipt = json.loads(output.out.removeprefix('RELAY_NATIVE_DIAGNOSIS='))
    assert receipt == {'revision': REVISION, 'runtime': 'native', 'log': {
        'name': name, 'bytes': len(raw), 'lines': raw.count(b'\n'), 'sha256': hashlib.sha256(raw).hexdigest(),
        'content': 'retained-in-protected-host-log'}}
    assert len(reads) == 1 and log.read_bytes() == raw
    after = log.stat()
    assert (after.st_ino, after.st_mode, after.st_mtime_ns, after.st_ctime_ns) == (
        before.st_ino, before.st_mode, before.st_mtime_ns, before.st_ctime_ns)


@pytest.mark.parametrize('unsafe', ['missing', 'symlink', 'hardlink', 'writable', 'public', 'directory', 'oversize', 'foreign-namespace'])
def test_native_owner_diagnose_refuses_unproven_log_without_raw_disclosure(native_diagnostic, capsys, unsafe):
    root, parent, reads = native_diagnostic
    name = 'relay-aaaaaaaaaaaa-native-abcdef.log'
    log = parent / name
    retained = root / 'unrelated'
    retained.write_text(SECRET);retained.chmod(0o600)
    if unsafe == 'symlink': log.symlink_to(retained)
    elif unsafe == 'hardlink': log.hardlink_to(retained)
    elif unsafe == 'directory': log.mkdir()
    elif unsafe == 'foreign-namespace':
        foreign = root / 'logs/other/owner-lifecycle' / name
        foreign.parent.mkdir(parents=True);foreign.write_text(SECRET);foreign.chmod(0o600)
    elif unsafe != 'missing':
        log.write_text(SECRET);log.chmod(0o600)
        if unsafe == 'writable': log.chmod(0o660)
        elif unsafe == 'public': log.chmod(0o644)
        else:
            with log.open('r+b') as stream: stream.truncate(64 * 1024 * 1024 + 1)
    before = stable_metadata(retained)
    assert owner_lifecycle.main(['diagnose:' + REVISION + ':' + name]) == 1
    output = capsys.readouterr()
    assert 'RELAY_NATIVE_DIAGNOSIS=' not in output.out
    assert SECRET not in output.out + output.err and str(root) not in output.out + output.err
    assert 'RELAY_OWNER_LIFECYCLE_BLOCKED=' in output.err and len(reads) == 1
    assert retained.read_text() == SECRET and stable_metadata(retained) == before


@pytest.mark.parametrize('suffix', ['../private.log', '/etc/shadow', 'relay-aaaaaaaaaaaa-native-short.log',
                                    'relay-aaaaaaaaaaaa-native-abcdef.log:extra', 'relay-aaaaaaaaaaaa-native-abcdef.log/child'])
def test_native_owner_diagnose_rejects_bad_names_before_installed_read(native_diagnostic, capsys, suffix):
    _, _, reads = native_diagnostic
    assert owner_lifecycle.main(['diagnose:' + REVISION + ':' + suffix]) == 1
    output = capsys.readouterr()
    assert reads == [] and 'RELAY_NATIVE_DIAGNOSIS=' not in output.out
    assert suffix not in output.out + output.err


def test_native_owner_diagnose_has_no_extra_argument_surface(native_diagnostic, capsys):
    _, _, reads = native_diagnostic
    assert owner_lifecycle.main(['diagnose:' + REVISION, '--log', '/etc/shadow']) == 1
    output = capsys.readouterr()
    assert reads == [] and '/etc/shadow' not in output.out + output.err


def test_native_owner_diagnose_rejects_actual_log_change_during_read(native_diagnostic, monkeypatch, capsys):
    _, parent, _ = native_diagnostic
    name = 'relay-aaaaaaaaaaaa-native-abcdef.log'
    log = parent / name
    log.write_text(SECRET);log.chmod(0o600)
    actual = owner_lifecycle.os.fstat
    calls = []
    def changed(descriptor):
        calls.append(descriptor)
        if len(calls) == 2:
            with log.open('ab') as stream: stream.write(b'changed')
        return actual(descriptor)
    monkeypatch.setattr(owner_lifecycle.os, 'fstat', changed)
    assert owner_lifecycle.main(['diagnose:' + REVISION + ':' + name]) == 1
    output = capsys.readouterr()
    assert len(calls) == 2 and 'RELAY_NATIVE_DIAGNOSIS=' not in output.out
    assert SECRET not in output.out + output.err

@pytest.mark.parametrize('failed',[False,True])
def test_native_owner_restores_caller_umask_after_success_and_failure(monkeypatch, failed):
    import os
    previous=os.umask(0o022)
    try:
        def operation(_request):
            assert os.umask(0o077)==0o077
            if failed:raise RuntimeError('private-fixture-value')
        monkeypatch.setattr(owner_lifecycle,'run',operation)
        monkeypatch.setattr(owner_lifecycle,'report_failure',lambda *_:{'status':'unavailable'})
        assert owner_lifecycle.main(['fixture'])==int(failed)
        assert os.umask(0o022)==0o022
    finally:os.umask(previous)
