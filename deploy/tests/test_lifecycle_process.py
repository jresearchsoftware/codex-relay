"""One real quiet child stays observable without exposing private output."""
import io
import importlib.util
from contextlib import nullcontext
import os
from pathlib import Path
import subprocess
import signal
import sys
import threading
import time
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import lifecycle_process as children
import lifecycle
import owner_lifecycle as owner


def test_quiet_child_reports_elapsed_wait_before_it_completes(tmp_path, capsys):
    release = tmp_path / 'release'
    program = ('import pathlib,time,sys;print("private-child-output",flush=True);'
        'print("private-child-error",file=sys.stderr,flush=True);p=pathlib.Path(sys.argv[1]);'
        '\nwhile not p.exists(): time.sleep(.01)\n')
    results = []
    running = threading.Thread(target=lambda: results.append(children.run(
        [sys.executable, '-c', program, str(release)], phase='owner-apply',
        dependency='public-deployment-primitive', interval=.05)))
    running.start()
    seen = ''
    try:
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and 'state=waiting' not in seen:
            seen += capsys.readouterr().out
            time.sleep(.01)
        assert 'state=waiting;elapsed_seconds=' in seen and running.is_alive()
        assert 'private-child-' not in seen
    finally:
        release.touch()
        running.join(timeout=5)
    assert not running.is_alive()
    assert results[0].stdout == 'private-child-output\n'
    assert results[0].stderr == 'private-child-error\n'


def test_split_drain_line_is_forwarded_before_quiet_child_exits(tmp_path, capsys):
    release = tmp_path / 'release'
    line = ('POOL_DRAIN_PROGRESS phase=general-runner-drain nativeIdle=true busy=1 ready=1 runnerUnknown=0'
        ' elapsedSeconds=0 timeoutSeconds=1800 reason=waiting-for-runners')
    program = ('import sys,pathlib,time;sys.stderr.write(' + repr(line[:70]) + ');sys.stderr.flush();'
        'time.sleep(.05);sys.stderr.write(' + repr(line[70:] + '\nprivate-child-error\n')
        + ');sys.stderr.flush();p=pathlib.Path(sys.argv[1]);'
        '\nwhile not p.exists(): time.sleep(.01)\n')
    results = []
    running = threading.Thread(target=lambda: results.append(children.run(
        [sys.executable, '-c', program, str(release)], phase='owner-maintenance',
        dependency='general-runners', forward=owner.child_progress)))
    running.start()
    seen = ''
    try:
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and line not in seen:
            seen += capsys.readouterr().out
            time.sleep(.01)
        assert line in seen and running.is_alive()
        assert 'private-child-error' not in seen
    finally:
        release.touch()
        running.join(timeout=5)
    assert 'private-child-error' in results[0].stderr


def test_nonzero_keeps_bounded_original_channels_and_exit(capsys):
    program = 'import sys;sys.stdout.write("early-cause"+"a"*299979+"late-cause");sys.stderr.write("private-cause");sys.exit(7)'
    with pytest.raises(subprocess.CalledProcessError) as stopped:
        children.run([sys.executable, '-c', program], phase='owner-apply', dependency='public-deployment-primitive')
    assert stopped.value.returncode == 7
    assert stopped.value.stderr == 'private-cause'
    assert len(stopped.value.stdout) == children.CAPTURE_LIMIT + len(children.OMITTED)
    assert stopped.value.stdout.startswith('early-cause') and stopped.value.stdout.endswith('late-cause')
    assert stopped.value.capture_bytes == {'stdout': 300000, 'stderr': 13}
    public = capsys.readouterr().out
    assert 'private-cause' not in public and 'state=child-completed' not in public


@pytest.mark.parametrize('stdout,stderr,matched', [
    ([b'RELAY_', b'PROOF=PASS\n'], [], True),
    ([b'RELAY_PROOF=PASS'], [], True),
    ([b'prefix-RELAY_PROOF=PASS\n'], [], False),
    ([b'RELAY_PROOF=PASS-suffix\n'], [], False),
    ([b'RELAY_PROOF=PASS\r\n'], [], False),
    ([], [b'RELAY_PROOF=PASS\n'], False),
    ([b'x' * 9000, b'RELAY_PROOF=PASS\n'], [], False),
    ([b'x' * 9000, b'\nRELAY_PROOF=PASS\n'], [], True),
    ([b'RELAY_PROOF=FAIL\n'], [], False),
])
def test_exact_stdout_proof_recognition_is_independent_of_read_chunks_and_public_forwarding(
        monkeypatch, capsys, stdout, stderr, matched):
    class Stream(io.BytesIO):
        def __init__(self, chunks):
            super().__init__()
            self.chunks = iter(chunks)
        def read(self, _size):
            return next(self.chunks, b'')
    process = SimpleNamespace(returncode=0, poll=lambda: 0,
                              stdout=Stream(stdout), stderr=Stream(stderr))
    monkeypatch.setattr(children.subprocess, 'Popen', lambda *args, **kwargs: process)
    result = children.run(['fixed-child'], phase='owner-apply', dependency='public-deployment-primitive',
                          stdout_proofs=['RELAY_PROOF=PASS'])
    assert result.stdout_proofs == (frozenset(['RELAY_PROOF=PASS']) if matched else frozenset())
    assert result.capture_bytes == {'stdout': sum(map(len, stdout)), 'stderr': sum(map(len, stderr))}
    assert 'RELAY_PROOF=' not in capsys.readouterr().out


def test_timeout_retains_partial_channels_and_reaps_child(tmp_path):
    pid = tmp_path / 'child-pid'
    program = ('import os,sys,pathlib,time;pathlib.Path(sys.argv[1]).write_text(str(os.getpid()));'
        'print("partial-out",flush=True);print("partial-error",file=sys.stderr,flush=True);time.sleep(60)')
    with pytest.raises(subprocess.TimeoutExpired) as stopped:
        children.run([sys.executable, '-c', program, str(pid)], phase='owner-apply',
            dependency='public-deployment-primitive', timeout=.25)
    assert stopped.value.stdout == 'partial-out\n'
    assert stopped.value.stderr == 'partial-error\n'
    assert not Path('/proc/' + pid.read_text()).exists()


def test_cancellation_preserves_original_when_cleanup_also_fails(monkeypatch, capsys):
    class Child:
        pid = 12345
        stdout = io.BytesIO(b'original-output')
        stderr = io.BytesIO(b'original-error')
        def poll(self): return None
    monkeypatch.setattr(children.subprocess, 'Popen', lambda *args, **kwargs: Child())
    monkeypatch.setattr(children.os, 'killpg', lambda *args: (_ for _ in ()).throw(OSError('private-cleanup-failure')))
    monkeypatch.setattr(children.time, 'sleep', lambda *_: (_ for _ in ()).throw(KeyboardInterrupt('original-cancel')))
    with pytest.raises(KeyboardInterrupt, match='original-cancel') as stopped:
        children.run(['fixed-child'], phase='owner-apply', dependency='public-deployment-primitive')
    assert stopped.value.stdout == 'original-output' and stopped.value.stderr == 'original-error'
    public = capsys.readouterr().err
    assert 'child-cleanup-unproven' in public and 'private-cleanup-failure' not in public






def test_stdin_and_large_early_stderr_are_drained_together():
    program = ('import sys;sys.stderr.write("early-cause"+"x"*300000);sys.stderr.flush();'
        'data=sys.stdin.buffer.read();print(len(data));sys.exit(7)')
    with pytest.raises(subprocess.CalledProcessError) as stopped:
        children.run([sys.executable, '-c', program], input=b'x' * 1000000,
            phase='owner-preflight', dependency='workflow-projection', timeout=5)
    assert stopped.value.stdout == '1000000\n'
    assert stopped.value.stderr.startswith('early-cause')
    assert stopped.value.capture_bytes['stderr'] == 300011


def test_incomplete_input_cannot_be_replaced_by_zero_child_exit():
    program = 'import os,sys,time;os.close(0);print("private-input-refused",file=sys.stderr,flush=True);time.sleep(.1)'
    with pytest.raises(RuntimeError, match='^lifecycle-child-channel-unproven$') as stopped:
        children.run([sys.executable, '-c', program], input=b'x' * 1000000,
            phase='owner-preflight', dependency='workflow-projection', timeout=5)
    assert isinstance(stopped.value.__cause__, BrokenPipeError)
    assert stopped.value.stderr == 'private-input-refused\n'


def test_failed_progress_callback_does_not_stop_private_pipe_drain():
    def broken(_line):
        raise OSError('private-display-error')
    with pytest.raises(RuntimeError, match='^lifecycle-child-channel-unproven$') as stopped:
        children.run([sys.executable, '-c', 'import sys;sys.stdout.write("line\\n"*100000)'],
            phase='owner-apply', dependency='public-deployment-primitive', timeout=5, forward=broken)
    assert stopped.value.capture_bytes['stdout'] == 500000
    assert isinstance(stopped.value.__cause__, OSError)


def test_exited_parent_with_inherited_pipe_is_refused_and_its_group_cleaned(tmp_path, monkeypatch):
    # Keep real pipes, threads, signals and descendant cleanup. Only the test's
    # observation grace is shorter; a live inherited pipe must still be refused.
    class TestReader(threading.Thread):
        def join(self, timeout=None):
            return super().join(timeout=.1 if timeout == 5 else timeout)
    monkeypatch.setattr(children, 'threading', SimpleNamespace(Thread=TestReader, Event=threading.Event))
    pid = tmp_path / 'descendant-pid'
    ready = tmp_path / 'descendant-ready'
    child = ('import pathlib,signal,sys,time;signal.signal(signal.SIGTERM,signal.SIG_IGN);'
             'pathlib.Path(sys.argv[1]).touch();time.sleep(60)')
    parent = ('import subprocess,pathlib,sys,time;child=subprocess.Popen([sys.executable,"-c",sys.argv[2],sys.argv[3]]);'
        '\nwhile not pathlib.Path(sys.argv[3]).exists():time.sleep(.01)\n'
        'pathlib.Path(sys.argv[1]).write_text(str(child.pid))')
    signals = []
    killpg = os.killpg
    def signal_group(group, signum):
        signals.append(signum)
        return killpg(group, signum)
    monkeypatch.setattr(children.os, 'killpg', signal_group)
    with pytest.raises(RuntimeError, match='^lifecycle-child-channel-unproven$'):
        children.run([sys.executable, '-c', parent, str(pid), child, str(ready)],
            phase='owner-apply', dependency='public-deployment-primitive', timeout=5)
    assert ready.exists() and signals == [signal.SIGTERM, signal.SIGKILL]
    status = Path('/proc/' + pid.read_text() + '/stat')
    assert not status.exists() or status.read_text().split()[2] == 'Z'


@pytest.mark.parametrize('line', [
    'RELAY_DEPLOYMENT_PROGRESS=backend;dependency=private-secret;state=running',
    'RELAY_DEPLOYMENT_PROGRESS=private-secret;dependency=release-artifacts;state=waiting',
    'RELAY_DEPLOYMENT_WARNING=private-secret;inspect-before-retry',
    'RELAY_APPLY_TIMING=operation=01234567-89ab-cdef-0123-456789abcdef;phase=runner-drain;wall_ms=5;outcome=private-secret',
    'RELAY_ANSIBLE_FAILURE=phase=private-secret;evidence=protected-transport/relay-ansible-operation-abcdefgh;effect=unknown;next=inspect-original-operation-and-private-transport-evidence-before-retry',
    'RELAY_ANSIBLE_FAILURE=phase=target-operation;evidence=/private/path;effect=unknown;next=inspect-original-operation-and-private-transport-evidence-before-retry',
    'RELAY_LIFECYCLE_PROGRESS=private-secret;target=' + 'a' * 40])
def test_progress_forwarder_rejects_unowned_identifiers(line, capsys):
    owner.child_progress(line)
    assert capsys.readouterr().out == ''




def test_owner_sigterm_preserves_interruption_and_stops_its_child_group(tmp_path):
    pid = tmp_path / 'child-pid'
    child = ('import os,pathlib,sys,time;pathlib.Path(sys.argv[1]).write_text(str(os.getpid()));'
        'print("private-child-cause",file=sys.stderr,flush=True);time.sleep(60)')
    program = ('import sys;sys.path.insert(0,sys.argv[1]);import owner_lifecycle as owner;'
        'owner.run=lambda request:owner.public_primitive([sys.executable,"-c",sys.argv[3],sys.argv[2]]);'
        'sys.exit(owner.main(["fixture"]))')
    process = subprocess.Popen([sys.executable, '-c', program, str(Path(owner.__file__).parent), str(pid), child],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        deadline = time.monotonic() + 5
        while not pid.exists() and time.monotonic() < deadline:
            time.sleep(.01)
        assert pid.exists()
        os.kill(process.pid, signal.SIGTERM)
        stdout, stderr = process.communicate(timeout=10)
        assert process.returncode == 1
        assert 'RELAY_OWNER_LIFECYCLE_BLOCKED=' in stderr
        assert 'private-child-cause' not in stdout + stderr
        status = Path('/proc/' + pid.read_text() + '/stat')
        assert not status.exists() or status.read_text().split()[2] == 'Z'
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=5)




def test_reader_startup_failure_still_stops_launched_child(monkeypatch):
    spawned = []
    real_spawn = subprocess.Popen
    def spawn(*args, **options):
        process = real_spawn(*args, **options)
        spawned.append(process)
        return process
    def fail_start(_thread):
        raise OSError('original-reader-start-failed')
    monkeypatch.setattr(children.subprocess, 'Popen', spawn)
    monkeypatch.setattr(children.threading.Thread, 'start', fail_start)
    with pytest.raises(OSError, match='original-reader-start-failed'):
        children.run([sys.executable, '-c', 'import time;time.sleep(60)'],
            phase='owner-apply', dependency='public-deployment-primitive')
    assert spawned[0].poll() is not None










def test_source_tree_semantic_reader_does_not_apply_diagnostic_capture_limit(monkeypatch):
    listing = '100644 blob ' + 'a' * 40 + '\tpath\n'
    expected = listing * 6000
    assert len(expected) > children.CAPTURE_LIMIT
    def read(argv, **options):
        assert 'ls-tree' in argv and options['check'] and options['capture_output']
        return subprocess.CompletedProcess(argv, 0, expected, '')
    monkeypatch.setattr(owner.subprocess, 'run', read)
    assert owner.git('/synthetic-source', 'ls-tree', '-r', 'a' * 40) == expected.strip()


def test_owner_sigterm_allows_native_cli_to_reap_a_stopped_separate_backend(tmp_path):
    """Use the real nested signal handlers and backend cleanup deadlines."""
    import json
    ready = tmp_path / 'backend.json'
    descendant_ready = tmp_path / 'descendant-ready'
    backend = tmp_path / 'backend.py'
    backend.write_text('''import json,os,pathlib,signal,subprocess,sys,time
ready=pathlib.Path(sys.argv[1]);descendant_ready=pathlib.Path(sys.argv[2])
program='import pathlib,signal,sys,time;signal.signal(signal.SIGTERM,signal.SIG_IGN);pathlib.Path(sys.argv[1]).touch();time.sleep(120)'
child=subprocess.Popen([sys.executable,'-c',program,str(descendant_ready)])
while not descendant_ready.exists():time.sleep(.01)
ready.write_text(json.dumps({'pid':os.getpid(),'ppid':os.getppid(),'pgid':os.getpgrp(),'descendant':child.pid}))
os.kill(os.getpid(),signal.SIGSTOP)
''')
    native_cli = '''import importlib.util,sys
from pathlib import Path
sys.path.insert(0,sys.argv[1])
spec=importlib.util.spec_from_file_location('native_cli',Path(sys.argv[1])/'relay-deploy.py')
cli=importlib.util.module_from_spec(spec);spec.loader.exec_module(cli)
cli.arguments=lambda:None
# Test-only backend grace. The backend remains actually stopped and its child
# ignores SIGTERM, so the real cleanup must escalate and reap both processes.
wait=cli.subprocess.Popen.wait
def test_wait(self,timeout=None):return wait(self,timeout=.1 if timeout==10 else timeout)
cli.subprocess.Popen.wait=test_wait
log=open(sys.argv[5],'w+')
cli.run=lambda _:cli.run_backend([sys.executable,sys.argv[2],sys.argv[3],sys.argv[4]],None,None,log)
sys.exit(cli.main())
'''
    program = '''import sys
sys.path.insert(0,sys.argv[1]);import owner_lifecycle as owner
owner.run=lambda _:owner.public_primitive([sys.executable,'-c',sys.argv[2],*sys.argv[1:2],*sys.argv[3:]])
sys.exit(owner.main(['fixture']))
'''
    process = subprocess.Popen([sys.executable, '-c', program, str(Path(owner.__file__).parent), native_cli,
        str(backend), str(ready), str(descendant_ready), str(tmp_path / 'private-backend.log')],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    observed = None
    try:
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            if ready.exists():
                observed = json.loads(ready.read_text())
                state = Path('/proc', str(observed['pid']), 'stat').read_text().rsplit(')', 1)[1].split()[0]
                if state == 'T':
                    break
            time.sleep(.01)
        else:
            pytest.fail('actual separate backend did not enter the injected stopped state')
        assert observed['pgid'] == observed['pid'] and observed['ppid'] != process.pid
        assert os.getpgid(observed['descendant']) == observed['pgid']
        # Never resume the backend: Native cleanup must escalate and reap it.
        os.kill(process.pid, signal.SIGTERM)
        stdout, stderr = process.communicate(timeout=35)
        assert process.returncode == 1 and 'RELAY_OWNER_LIFECYCLE_BLOCKED=' in stderr
        assert 'cleanup-unproven' not in stdout + stderr
        assert not Path('/proc', str(observed['pid'])).exists()
        status = Path('/proc', str(observed['descendant']), 'stat')
        assert not status.exists() or status.read_text().rsplit(')', 1)[1].split()[0] == 'Z'
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=5)
        if observed is not None:
            try:
                os.killpg(observed['pgid'], signal.SIGKILL)
            except ProcessLookupError:
                pass


def test_process_cleanup_production_defaults_remain_separate_from_test_graces():
    import ast
    import inspect
    assert inspect.signature(children.run).parameters['cleanup_timeout'].default == 5
    source = ast.parse(inspect.getsource(children.run))
    joins = [node for node in ast.walk(source) if isinstance(node, ast.Call)
             and isinstance(node.func, ast.Attribute) and node.func.attr == 'join']
    assert sum(any(keyword.arg == 'timeout' and isinstance(keyword.value, ast.Constant)
                   and keyword.value.value == 5 for keyword in node.keywords) for node in joins) == 3
    native = ast.parse((Path(owner.__file__).parent / 'relay-deploy.py').read_text())
    backend = next(node for node in native.body if isinstance(node, ast.FunctionDef) and node.name == 'run_backend')
    waits = [keyword.value.value for node in ast.walk(backend) if isinstance(node, ast.Call)
             and isinstance(node.func, ast.Attribute) and node.func.attr == 'wait'
             for keyword in node.keywords if keyword.arg == 'timeout' and isinstance(keyword.value, ast.Constant)]
    assert waits == [1, 10, 10]
