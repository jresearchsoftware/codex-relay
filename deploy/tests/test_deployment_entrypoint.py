import json
import os
from pathlib import Path
import subprocess
import sys

import pytest


ENTRYPOINT = Path(__file__).resolve().parents[2] / 'scripts/test-deployment.py'
FULL_ARGS = ((), ('-vv',), ('-vv', '-o', 'console_output_style=count', 'deploy/tests', './deploy/ansible/tests'))


@pytest.fixture
def deployment(tmp_path):
    for tree, probe in (('deploy/tests', 'test_probe.py'), ('deploy/ansible/tests', 'test_ansible_probe.py')):
        suite = tmp_path / tree
        suite.mkdir(parents=True)
        (suite / probe).write_text(
            'import os\n'
            'from pathlib import Path\n'
            'Path(os.environ["TEST_COLLECTION"]).open("a").write(__file__ + "\\n")\n'
            'def test_proof_selection():\n'
            '    assert os.environ.get("RELAY_RUNNER_UPSTREAM_PROOF", "0") == os.environ["TEST_EXPECT_PROOF"]\n'
        )
    reviewer = tmp_path / 'reviewer'
    reviewer.touch(mode=0o700)
    harness = '''
from pathlib import Path
import errno
import os
import runpy
import shutil
import subprocess
import sys
from types import SimpleNamespace

import pytest

script = sys.argv.pop(1)
main = runpy.run_path(script)['main']
main.__globals__['ROOT'] = Path.cwd()
main.__globals__['find_spec'] = lambda name: True

def probe_ansible_multiprocessing():
    if os.environ['TEST_ANSIBLE_SEMAPHORE'] == '0':
        raise OSError(errno.EROFS, os.strerror(errno.EROFS))

main.__globals__['probe_ansible_multiprocessing'] = probe_ansible_multiprocessing
os.geteuid = lambda: 0
def which(name, *, path=None):
    unavailable = 'fixed-path-ansible' if name == 'ansible-playbook' and path is not None else name
    return None if unavailable == os.environ['TEST_MISSING_TOOL'] else name

shutil.which = which
statvfs = os.statvfs
access = os.access

def run_mount_options(path):
    if path == '/run':
        return SimpleNamespace(f_flag=os.ST_NOEXEC if os.environ['TEST_RUN_NOEXEC'] == '1' else 0)
    return statvfs(path)

os.statvfs = run_mount_options

def check_access(path, mode):
    if path == '/run':
        return True
    if path == '/tmp':
        return os.environ['TEST_WRITABLE_SYSTEMD_TMP'] == '1'
    return access(path, mode)

os.access = check_access
run = subprocess.run

def probe(command, **kwargs):
    match command[0]:
        case 'docker':
            with Path('docker-probes').open('a') as log:
                log.write(' '.join(command) + '\\n')
            return subprocess.CompletedProcess(command, int(os.environ['TEST_DOCKER_EXIT']), stdout=b'fixture')
        case 'unshare':
            return subprocess.CompletedProcess(command, 0)
        case 'node':
            return subprocess.CompletedProcess(command, 0, stdout='v22.20.0')
    return run(command, **kwargs)

subprocess.run = probe
pytest_main = pytest.main

class WorkerEnvironment:
    def pytest_sessionstart(self, session):
        Path('worker-proof').write_text(os.environ.get('RELAY_RUNNER_UPSTREAM_PROOF', '0'))

def observe(args, plugins):
    return pytest_main(args, plugins=[*plugins, WorkerEnvironment()])

pytest.main = observe
raise SystemExit(main())
'''

    def invoke(args, *, expect_proof, reviewer_available=True, docker_exit=0, run_noexec=False,
               missing_tool='', writable_systemd_tmp=True, ansible_semaphore=True, case_report=True):
        env = {**os.environ, 'PYTEST_DISABLE_PLUGIN_AUTOLOAD': '1',
               'TEST_COLLECTION': str(tmp_path / 'collection'), 'TEST_EXPECT_PROOF': str(int(expect_proof)),
               'TEST_DOCKER_EXIT': str(docker_exit),
               'TEST_RUN_NOEXEC': str(int(run_noexec)),
               'TEST_WRITABLE_SYSTEMD_TMP': str(int(writable_systemd_tmp)),
               'TEST_ANSIBLE_SEMAPHORE': str(int(ansible_semaphore)),
               'TEST_MISSING_TOOL': missing_tool,
               'RELAY_TEST_REVIEWER_BINARY': str(reviewer) if reviewer_available else ''}
        env.pop('RELAY_RUNNER_UPSTREAM_PROOF', None)
        return subprocess.run([sys.executable, '-c', harness, str(ENTRYPOINT), '--disposable',
                               *(['--case-report', str(tmp_path / 'case-report.json')] if case_report else []),
                               '--', *args],
                              cwd=tmp_path, env=env, text=True, capture_output=True, check=False)

    return invoke


@pytest.mark.parametrize('args', FULL_ARGS)
@pytest.mark.parametrize('prerequisite', ('ready', 'reviewer-missing', 'docker-unreachable'))
def test_full_scope_preserves_preflight_and_upstream_proof(deployment, tmp_path, args, prerequisite):
    result = deployment(args, expect_proof=True, reviewer_available=prerequisite != 'reviewer-missing',
                        docker_exit=int(prerequisite == 'docker-unreachable'))
    collection = tmp_path / 'collection'
    docker_probes = tmp_path / 'docker-probes'
    if prerequisite == 'reviewer-missing':
        assert result.returncode == 2, result.stdout + result.stderr
        assert 'set RELAY_TEST_REVIEWER_BINARY' in result.stdout + result.stderr
        assert not docker_probes.exists()
        assert not collection.exists()
        return

    assert docker_probes.read_text().splitlines() == ['docker info --format {{.ServerVersion}}']
    if prerequisite == 'docker-unreachable':
        assert result.returncode == 2, result.stdout + result.stderr
        assert 'requires a reachable disposable Docker daemon' in result.stdout + result.stderr
        assert not collection.exists()
        return

    assert result.returncode == 0, result.stdout + result.stderr
    assert '2 passed' in result.stdout
    assert (tmp_path / 'worker-proof').read_text() == '1'
    assert set(collection.read_text().splitlines()) == {
        str(tmp_path / 'deploy/tests/test_probe.py'), str(tmp_path / 'deploy/ansible/tests/test_ansible_probe.py'),
    }


def test_focused_scope_does_not_require_full_prerequisites_and_propagates_failure(deployment, tmp_path):
    args = ('-vv', 'deploy/tests/test_probe.py::test_proof_selection')
    result = deployment(args, expect_proof=False, reviewer_available=False, docker_exit=1)
    assert result.returncode == 0, result.stdout + result.stderr
    assert '1 passed' in result.stdout
    assert not (tmp_path / 'docker-probes').exists()

    result = deployment(args, expect_proof=True, reviewer_available=False, docker_exit=1, ansible_semaphore=False)
    assert result.returncode == 1, result.stdout + result.stderr
    assert '1 failed' in result.stdout
    report = json.loads((tmp_path / 'case-report.json').read_text())
    assert report['exit_status'] == 1
    assert set(report['cases']) == {args[1]}
    phases = report['cases'][args[1]]['phases']
    assert phases['setup']['outcome'] == phases['teardown']['outcome'] == 'passed'
    assert phases['call']['outcome'] == 'failed'
    assert 'AssertionError' in phases['call']['reason']


def test_full_scope_rejects_noexec_run_before_collection(deployment, tmp_path):
    result = deployment((), expect_proof=False, run_noexec=True)
    assert result.returncode == 2, result.stdout + result.stderr
    assert 'requires writable executable /run scratch' in result.stderr
    assert not (tmp_path / 'collection').exists()
    assert not (tmp_path / 'docker-probes').exists()


def test_full_scope_rejects_missing_signed_apt_tool_before_collection(deployment, tmp_path):
    result = deployment((), expect_proof=False, missing_tool='gpg')
    assert result.returncode == 2, result.stdout + result.stderr
    assert 'requires signed APT fixture tools; missing gpg' in result.stderr
    assert not (tmp_path / 'collection').exists()
    assert not (tmp_path / 'docker-probes').exists()


def test_full_scope_rejects_ansible_available_only_through_the_callers_path(deployment, tmp_path):
    result = deployment((), expect_proof=False, missing_tool='fixed-path-ansible')
    assert result.returncode == 2, result.stdout + result.stderr
    assert 'installed root bridge fixtures require /usr/bin/ansible-playbook' in result.stderr
    assert not (tmp_path / 'collection').exists()
    assert not (tmp_path / 'docker-probes').exists()


def test_collection_only_reports_both_trees_without_running_full_preflight(deployment, tmp_path):
    result = deployment(('--collect-only', 'deploy/tests', 'deploy/ansible/tests'), expect_proof=False,
                        reviewer_available=False, docker_exit=1, ansible_semaphore=False)
    assert result.returncode == 0, result.stdout + result.stderr
    assert '2 tests collected' in result.stdout
    assert not (tmp_path / 'docker-probes').exists()
    report = json.loads((tmp_path / 'case-report.json').read_text())
    assert report['exit_status'] == 0
    assert set(report['cases']) == {
        'deploy/tests/test_probe.py::test_proof_selection',
        'deploy/ansible/tests/test_ansible_probe.py::test_proof_selection',
    }
    assert all(case == {'selected': True, 'phases': {}} for case in report['cases'].values())


def test_full_scope_rejects_missing_ansible_semaphore_before_collection(deployment, tmp_path):
    result = deployment((), expect_proof=False, ansible_semaphore=False)
    assert result.returncode == 2, result.stdout + result.stderr
    assert 'Ansible multiprocessing requires POSIX semaphores in /dev/shm' in result.stderr
    assert not (tmp_path / 'collection').exists()
    assert not (tmp_path / 'docker-probes').exists()


def test_disposable_scope_rejects_missing_offline_systemd_before_collection(deployment, tmp_path):
    result = deployment((), expect_proof=False, writable_systemd_tmp=False)
    assert result.returncode == 2, result.stdout + result.stderr
    assert 'offline systemd coverage requires systemd-analyze and writable /tmp' in result.stderr
    assert not (tmp_path / 'collection').exists()
    assert not (tmp_path / 'docker-probes').exists()


@pytest.mark.parametrize('outcome', ['skip', 'xfail', 'deselected', 'collection-skip'])
def test_full_privileged_inventory_refuses_incomplete_success(deployment, tmp_path, outcome):
    probe = tmp_path / 'deploy/tests/test_probe.py'
    if outcome == 'deselected':
        args = ('-k', 'ansible')
    elif outcome == 'collection-skip':
        probe.write_text('import pytest\npytest.skip("fixture unavailable", allow_module_level=True)\n')
        args = ()
    else:
        probe.write_text('import pytest\ndef test_unavailable():\n    pytest.' + outcome + '("fixture unavailable")\n')
        args = ()
    result = deployment(args, expect_proof=True)
    assert result.returncode == 1, result.stdout + result.stderr
    assert 'PRIVILEGED_TEST_INCOMPLETE' in result.stdout
    report = json.loads((tmp_path / 'case-report.json').read_text())
    assert report['exit_status'] == 1
    assert len(report['cases']) == (1 if outcome == 'collection-skip' else 2)
    if outcome == 'deselected':
        assert any(not case['selected'] and not case['phases'] for case in report['cases'].values())
    elif outcome == 'collection-skip':
        assert report['collection_issues'][0]['outcome'] == 'skipped'
    else:
        assert any(case['phases'].get('call', {}).get('outcome') == 'skipped'
                   for case in report['cases'].values())


def test_full_privileged_inventory_guard_does_not_depend_on_case_report(deployment, tmp_path):
    probe = tmp_path / 'deploy/tests/test_probe.py'
    probe.write_text('import pytest\ndef test_unavailable():\n    pytest.skip("fixture unavailable")\n')
    result = deployment((), expect_proof=True, case_report=False)
    assert result.returncode == 1, result.stdout + result.stderr
    assert 'PRIVILEGED_TEST_INCOMPLETE' in result.stdout
    assert not (tmp_path / 'case-report.json').exists()
