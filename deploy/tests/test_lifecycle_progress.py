"""Live lifecycle evidence uses local child fixtures and never host authority."""
import importlib.util
import io
import os
from pathlib import Path
import subprocess
import sys
import threading
from types import SimpleNamespace
import shutil

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'deploy'))
import ansible_transport
from lifecycle import drain_progress

LINE = ('POOL_DRAIN_PROGRESS phase=general-runner-drain nativeIdle=true busy=1 ready=1 runnerUnknown=0'
        ' elapsedSeconds=2 timeoutSeconds=1800 reason=waiting-for-runners')


def test_native_channel_reports_verified_drain_before_helper_exits(tmp_path, capsys):
    release = tmp_path / 'release-child'
    script = ('import sys,time,pathlib;sys.stderr.write(' + repr(LINE[:55]) + ');sys.stderr.flush();'
              'sys.stderr.write(' + repr(LINE[55:] + '\nprivate-config-value\n') + ');sys.stderr.flush();'
              'p=pathlib.Path(sys.argv[1]);'
              '\nwhile not p.exists(): time.sleep(.01)\n')
    child = subprocess.Popen([sys.executable, '-c', script, str(release)], stderr=subprocess.PIPE)
    transport = ansible_transport.TargetProcess(None, None, [])
    spool = io.BytesIO()
    reader = threading.Thread(target=transport.read_channel, args=(child.stderr, spool, True))
    transport.reader_errors = []
    reader.start()
    try:
        import time
        deadline = time.monotonic() + 5
        seen = ''
        while time.monotonic() < deadline and LINE not in seen:
            seen += capsys.readouterr().out
            time.sleep(.01)
        assert LINE in seen and 'private-config-value' not in seen
        assert child.poll() is None
    finally:
        release.touch()
        child.wait(timeout=5)
        reader.join(timeout=5)
    assert not reader.is_alive() and not transport.reader_errors
    assert b'private-config-value' in spool.getvalue()


@pytest.mark.parametrize('line', [LINE + ';private=secret', LINE.replace('nativeIdle=true', 'nativeIdle=private-config-value'),
    LINE.replace('busy=1', 'busy=-1'), LINE.replace('runnerUnknown=0', 'runnerUnknown=unknown'),
    'PRIVATE_STDERR=private-config-value', 'x' * 9000 + LINE])
def test_unbounded_or_unverified_drain_text_stays_private(line, capsys):
    drain_progress(line)
    assert capsys.readouterr().out == ''


def test_backend_reports_component_and_failure_while_retaining_private_log(tmp_path, capsys):
    spec = importlib.util.spec_from_file_location('lifecycle_progress_deploy', ROOT / 'deploy/relay-deploy.py')
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    log_path = tmp_path / 'private-backend.log'
    program = ('import sys,time;print("TASK [relay_artifacts : Build reviewed artifacts] ******",flush=True);'
               'print("private-config-value",flush=True);time.sleep(.1);sys.exit(7)')
    with log_path.open('w') as log:
        assert cli.run_backend([sys.executable, '-c', program], ROOT, os.environ.copy(), log) == 7
    output = capsys.readouterr().out
    assert 'dependency=release-artifacts;state=running' in output
    assert 'state=failed;exit=7' in output
    assert 'state=completed' not in output and 'private-config-value' not in output
    assert 'private-config-value' in log_path.read_text()








def test_remote_progress_reader_refuses_aliases_without_returning_private_bytes(tmp_path):
    directory = tmp_path / ('relay-ansible-progress-' + 'a' * 32)
    directory.mkdir(mode=0o700)
    secret = tmp_path / 'private-fixture'
    secret.write_text('private-fixture-value')
    (directory / 'progress').symlink_to(secret)
    code = ansible_transport.DRAIN_PROGRESS_READ.replace("pathlib.Path('/run')", 'pathlib.Path(' + repr(str(tmp_path)) + ')')
    result = subprocess.run([sys.executable, '-I', '-c', code, str(directory)], text=True, capture_output=True)
    assert result.returncode != 0 and result.stdout == ''
    assert result.stderr == 'ANSIBLE_PROGRESS_CHANNEL_UNPROVEN\n'


def test_cancelled_transport_does_not_forward_or_restart_a_finished_progress_probe(capsys):
    process = ansible_transport.TargetProcess(None, None, [])
    process.progress_receipt = subprocess.CompletedProcess([], 0, LINE + '\n', '')
    progress_reader = threading.Thread(target=lambda: None)
    progress_reader.start()
    progress_reader.join()
    process.progress_reader = progress_reader
    process.cancelled = True
    process.poll_remote_progress()
    assert process.progress_reader is process.progress_receipt is None
    assert capsys.readouterr().out == ''


@pytest.mark.parametrize('result', [subprocess.CompletedProcess([], 1, '', 'private-transport-detail'),
    subprocess.CompletedProcess([], 0, 'private-malformed-channel-value\n', '')])
def test_remote_progress_failures_report_a_bounded_warning_once(result, monkeypatch, capsys):
    process = ansible_transport.TargetProcess(None, None, [])
    process.remote_progress = '/run/relay-ansible-progress-' + 'b' * 32
    monkeypatch.setattr(ansible_transport, 'run_target', lambda *args, **kwargs: result)
    process.observe_remote_progress(1)
    process.observe_remote_progress(1)
    output = capsys.readouterr().out
    assert output == 'RELAY_LIFECYCLE_WARNING=remote-drain-progress-unproven;inspect-protected-transport-evidence\n'
    assert process.process is None
















def test_progress_dedup_history_is_bounded_and_preserves_the_recent_batch(capsys):
    process = ansible_transport.TargetProcess(None, None, [])
    for elapsed in range(2100):
        process.forward_progress(LINE.replace('elapsedSeconds=2', f'elapsedSeconds={elapsed}'))
    capsys.readouterr()
    process.forward_progress(LINE.replace('elapsedSeconds=2', 'elapsedSeconds=2099'))
    assert capsys.readouterr().out == ''
    assert len(process.forwarded_progress) <= 2048


def test_remote_progress_overflow_is_explicit_and_keeps_latest_observations(tmp_path):
    import json, time
    from lifecycle import DRAIN_PROGRESS_PATTERN
    directory = tmp_path / ('relay-ansible-progress-' + 'b' * 32)
    marker = tmp_path / 'release-overflow-child'
    code = ('import sys,time,pathlib;'
            '\nfor elapsed in range(700): print(' + repr(LINE)
            + '.replace("elapsedSeconds=2",f"elapsedSeconds={elapsed}"),file=sys.stderr,flush=True)'
            '\np=pathlib.Path(sys.argv[1])'
            '\nwhile not p.exists(): time.sleep(.01)\n')
    wrapper = ansible_transport.DRAIN_PROGRESS_WRAPPER.replace("pathlib.Path('/run')", 'pathlib.Path(' + repr(str(tmp_path)) + ')')
    with (tmp_path / 'private-overflow-stderr').open('w+') as private:
        process = subprocess.Popen([sys.executable, '-I', '-c', wrapper, str(directory), DRAIN_PROGRESS_PATTERN],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=private, text=True)
        try:
            process.stdin.write(json.dumps({'argv': [sys.executable, '-c', code, str(marker)], 'input': ''}))
            process.stdin.close()
            deadline = time.monotonic() + 5
            expected = LINE.replace('elapsedSeconds=2', 'elapsedSeconds=699')
            raw = ''
            while time.monotonic() < deadline:
                if (directory / 'progress').exists():
                    raw = (directory / 'progress').read_text()
                    if raw.endswith(expected + '\n'): break
                time.sleep(.01)
            assert process.poll() is None and raw.endswith(expected + '\n')
            assert raw.startswith('ANSIBLE_PROGRESS_CHANNEL_TRUNCATED\n')
            assert len(raw.encode()) <= 65536
            assert LINE.replace('elapsedSeconds=2', 'elapsedSeconds=0') + '\n' not in raw
        finally:
            marker.touch()
            process.wait(timeout=5)
        private.seek(0)
        assert private.read().count('ANSIBLE_PROGRESS_CHANNEL_TRUNCATED') == 1
    assert not directory.exists()










def test_deployment_unexpected_exception_retains_cause_without_public_path(monkeypatch, capsys):
    spec = importlib.util.spec_from_file_location('deployment_unexpected', ROOT / 'deploy/relay-deploy.py')
    cli = importlib.util.module_from_spec(spec); spec.loader.exec_module(cli)
    monkeypatch.setattr(cli, 'arguments', lambda: object())
    def fail(_args):
        raise AssertionError('private unexpected native cause /private/host/path')
    monkeypatch.setattr(cli, 'run', fail)
    captured = []
    monkeypatch.setattr(cli, 'report_failure', lambda error, phase: captured.append((error, phase)))
    assert cli.main() == 1
    assert isinstance(captured[0][0], AssertionError) and captured[0][1] == 'native-deployment'
    public = capsys.readouterr().err
    assert '(AssertionError)' in public and 'private unexpected native cause' not in public and '/private/host/path' not in public


@pytest.mark.parametrize('code', ['inventory-blocked:private-observation', 'workflow-file-unavailable:/private/host/path;inspect-file-type-and-access', 'environment.repository'])
def test_deployment_domain_failure_keeps_safe_check_identity_and_protects_details(monkeypatch, capsys, code):
    spec = importlib.util.spec_from_file_location('deployment_domain', ROOT / 'deploy/relay-deploy.py')
    cli = importlib.util.module_from_spec(spec); spec.loader.exec_module(cli)
    monkeypatch.setattr(cli, 'arguments', lambda: object())
    def fail(_args):
        raise __import__('config').InvalidConfig('INVALID_DEPLOYMENT_CONFIG:' + code)
    monkeypatch.setattr(cli, 'run', fail)
    captured = []
    monkeypatch.setattr(cli, 'report_failure', lambda error, phase: captured.append(error))
    assert cli.main() == 1
    text = capsys.readouterr().err
    assert ('workflow-file-unavailable' if code.startswith('workflow-file') else 'InvalidConfig') in text
    assert 'private-observation' not in text and '/private/' not in text
    assert code in str(captured[0])
