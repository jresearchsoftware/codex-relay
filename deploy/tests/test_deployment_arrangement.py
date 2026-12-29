"""The ordinary two-process supervisor owns both direct children and outcomes."""
import json
import os
from pathlib import Path
import runpy
import signal
import subprocess
import sys
import time

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / 'scripts/run-deployment-ci.py'
API = runpy.run_path(str(SCRIPT))


@pytest.mark.parametrize('codes', [(0, 0), (1, 0), (0, 2), (-15, 0)])
def test_both_real_process_exit_codes_are_observed(codes, tmp_path):
    commands = [[sys.executable, '-c', 'import sys;sys.exit(int(sys.argv[1]))', str(code)] for code in codes]
    if codes == (0, 0): API['run_processes'](commands)
    else:
        with pytest.raises(RuntimeError, match='deployment process exits'):
            API['run_processes'](commands)


def test_partial_launch_failure_interrupts_and_waits_for_the_launched_child(tmp_path):
    pid = tmp_path / 'pid'
    program = 'import os,pathlib,time;pathlib.Path(' + repr(str(pid)) + ').write_text(str(os.getpid()));time.sleep(60)'
    processes = []
    popen = subprocess.Popen
    def launch(command, **options):
        if processes:
            raise OSError('fixture-second-launch-failed')
        process = popen(command, **options)
        processes.append(process)
        return process
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(API['run_processes'].__globals__['subprocess'], 'Popen', launch)
        with pytest.raises(OSError, match='fixture-second-launch-failed'):
            API['run_processes']([[sys.executable, '-c', program], ['not-launched']])
    assert processes[0].poll() is not None


def test_sigterm_interrupts_and_waits_for_both_real_children(tmp_path):
    paths = [tmp_path / f'child-{i}' for i in range(2)]
    child = '''import os,pathlib,signal,sys,time
p=pathlib.Path(sys.argv[1])
def stop(*_):p.with_suffix('.stopped').touch();sys.exit(130)
signal.signal(signal.SIGINT,stop)
p.write_text(str(os.getpid()))
while True:time.sleep(.01)
'''
    supervisor = '''import json,runpy,signal,sys
api=runpy.run_path(sys.argv[1])
def stop(*_):raise KeyboardInterrupt
signal.signal(signal.SIGTERM,stop)
api['run_processes'](json.loads(sys.argv[2]))
'''
    commands = [[sys.executable, '-c', child, str(path)] for path in paths]
    process = subprocess.Popen([sys.executable, '-c', supervisor, str(SCRIPT), json.dumps(commands)],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        deadline = time.monotonic() + 5
        while not all(path.exists() for path in paths) and time.monotonic() < deadline:
            time.sleep(.01)
        assert all(path.exists() for path in paths)
        process.send_signal(signal.SIGTERM)
        assert process.wait(timeout=5) != 0
        assert all(path.with_suffix('.stopped').exists() for path in paths)
        assert all(not Path('/proc', path.read_text()).exists() for path in paths)
    finally:
        if process.poll() is None:
            process.kill(); process.wait()
        for path in paths:
            if path.exists():
                try: os.kill(int(path.read_text()), signal.SIGKILL)
                except ProcessLookupError: pass


def test_parallel_entrypoint_cannot_claim_full_privileged_qualification(tmp_path, monkeypatch):
    monkeypatch.setattr(API['execute'].__globals__['os'], 'geteuid', lambda: 0)
    with pytest.raises(ValueError, match='unchanged single full --disposable'):
        API['execute'](tmp_path, 'parallel')
