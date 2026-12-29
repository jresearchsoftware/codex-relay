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


@pytest.mark.parametrize('fault', ['', 'missing-report', 'malformed-report', 'missing-node',
                                   'duplicate-node', 'deselected', 'failed-phase', 'command-failure'])
def test_complete_supervisor_reconciles_both_reports_with_collection(tmp_path, monkeypatch, fault):
    """Modeled entrypoint output exercises the actual supervisor/report join."""
    script = tmp_path / 'scripts/test-deployment.py'
    script.parent.mkdir()
    script.write_text('''import json,os,pathlib,sys
args=sys.argv[1:]; path=pathlib.Path(args[args.index('--case-report')+1])
collection='--collect-only' in args
fault=os.environ['PROFILE_FIXTURE_FAULT']
first='deploy/tests/test_probe.py::test_case'
second='deploy/ansible/tests/test_probe.py::test_case'
nodes=[first,second] if collection else [first] if 'deploy/tests' in args else [second]
if not collection and second in nodes:
 if fault=='command-failure':sys.exit(7)
 if fault=='missing-report':sys.exit(0)
 if fault=='malformed-report':path.write_text('{');sys.exit(0)
 if fault=='missing-node':nodes=[]
 if fault=='duplicate-node':nodes=[first]
phases={p:{'outcome':'passed','duration_seconds':0} for p in ['setup','call','teardown']}
if not collection and fault=='failed-phase':phases['call']['outcome']='failed'
cases={n:{'selected':fault!='deselected' or collection,'phases':{} if collection else phases} for n in nodes}
path.write_text(json.dumps({'exit_status':0,'collection_issues':[],'cases':cases}))
''')
    monkeypatch.setattr(API['execute'].__globals__['os'], 'geteuid', lambda: 1000)
    monkeypatch.setitem(API['execute'].__globals__, 'ROOT', tmp_path)
    monkeypatch.setenv('PROFILE_FIXTURE_FAULT', fault)
    if not fault:
        reports, summary = API['execute'](tmp_path / 'output', 'parallel')
        assert len(reports) == 2 and summary['cases'] == 2
    else:
        with pytest.raises((ValueError, RuntimeError, FileNotFoundError)):
            API['execute'](tmp_path / 'output', 'parallel')
