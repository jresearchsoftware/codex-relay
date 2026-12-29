#!/usr/bin/env python3
"""Run the deployment suites with private scratch and an explicit privilege profile."""

import argparse
from importlib.util import find_spec
import json
import multiprocessing
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time


ROOT = Path(__file__).resolve().parents[1]
SUITES = ('deploy/tests', 'deploy/ansible/tests')


def probe_ansible_multiprocessing():
    # Ansible creates multiprocessing queues even at one fork.
    multiprocessing.get_context('fork').Semaphore()


class CaseReport:
    def __init__(self, path=None, disposable=False):
        self.path = path
        self.cases = {}
        self.collection_issues = []
        self.disposable = disposable
        self.require_complete = False
        self.started = time.monotonic()
        self.fixtures = {}
        self.subprocesses = {}

    def pytest_configure(self, config):
        paths = [Path(arg.split('::')[0]).resolve() for arg in config.args]
        self.require_complete = (self.disposable and not config.getoption('collectonly')
                                 and all(any((ROOT / suite).is_relative_to(path) for path in paths)
                                         for suite in SUITES))

    def pytest_itemcollected(self, item):
        self.cases[item.nodeid] = {'selected': False, 'phases': {}}

    def pytest_collectreport(self, report):
        if report.skipped or report.failed:
            self.collection_issues.append({'nodeid': report.nodeid, 'outcome': report.outcome,
                                           'reason': str(report.longrepr)})

    def pytest_collection_finish(self, session):
        for item in session.items:
            self.cases[item.nodeid]['selected'] = True

    def pytest_runtest_logreport(self, report):
        phase = {'outcome': report.outcome, 'duration_seconds': report.duration}
        if isinstance(report.longrepr, tuple):
            phase['reason'] = report.longrepr[2]
        elif getattr(report.longrepr, 'reprcrash', None):
            phase['reason'] = report.longrepr.reprcrash.message
        if hasattr(report, 'wasxfail'):
            phase['xfail'] = report.wasxfail
        self.cases[report.nodeid]['phases'][report.when] = phase

    def pytest_sessionfinish(self, session, exitstatus):
        if self.require_complete:
            incomplete = [nodeid for nodeid, case in self.cases.items()
                          if not case['selected'] or set(case['phases']) != {'setup', 'call', 'teardown'}
                          or any(phase['outcome'] != 'passed' or 'xfail' in phase
                                 for phase in case['phases'].values())]
            if incomplete or self.collection_issues or not self.cases:
                session.exitstatus = session.exitstatus or 1
                reporter = session.config.pluginmanager.get_plugin('terminalreporter')
                reporter.write_sep('!', f'PRIVILEGED_TEST_INCOMPLETE: {len(incomplete)} incomplete '
                                   f'of {len(self.cases)} collected cases; '
                                   f'{len(self.collection_issues)} collection issues')
        if self.path:
            self.path.write_text(json.dumps({'exit_status': int(session.exitstatus), 'cases': self.cases,
                                            'collection_issues': self.collection_issues,
                                            'elapsed_seconds': time.monotonic() - self.started,
                                            'fixtures': self.fixtures,
                                            'subprocess_launches': self.subprocesses,
                                            'identity': {'uid': os.geteuid(), 'gid': os.getegid(),
                                                         'groups': os.getgroups()}},
                                            ensure_ascii=False, sort_keys=True) + '\n', encoding='utf-8')


class DeploymentPreflight:
    def __init__(self, disposable):
        self.disposable = disposable

    def pytest_configure(self, config):
        import pytest

        # Use pytest's parsed collection roots, excluding individual node IDs.
        # Reporting options and their operands cannot change the path scope.
        if config.getoption('collectonly'):
            return
        paths = [Path(arg).resolve() for arg in config.args if '::' not in arg]
        whole_suites = [suite for suite in SUITES if any((ROOT / suite).is_relative_to(path) for path in paths)]
        if not whole_suites:
            return

        missing = []
        try:
            probe_ansible_multiprocessing()
        except OSError as error:
            missing.append(f'Ansible multiprocessing requires POSIX semaphores in /dev/shm ({error})')
        # Installed recovery helpers deliberately drop the caller's PATH.
        if self.disposable:
            if not shutil.which('ansible-playbook', path='/usr/bin'):
                missing.append('installed root bridge fixtures require /usr/bin/ansible-playbook')
        elif not shutil.which('ansible-playbook', path='/usr/local/bin:/usr/bin:/bin'):
            missing.append('installed recovery fixtures require ansible-playbook on /usr/local/bin:/usr/bin:/bin')
        if not shutil.which('systemd-analyze') or not os.access('/tmp', os.W_OK | os.X_OK):
            missing.append('offline systemd coverage requires systemd-analyze and writable /tmp')
        if missing:
            pytest.exit('deployment suite prerequisites unavailable: ' + '; '.join(missing)
                        + '. Use a capable Linux executor, or select individual files or cases '
                          'for focused checks. See CONTRIBUTING.md#local-validation.', returncode=2)
        if not self.disposable or len(whole_suites) != len(SUITES):
            return

        if not os.access('/run', os.W_OK | os.X_OK) or os.statvfs('/run').f_flag & os.ST_NOEXEC:
            pytest.exit('full disposable deployment qualification requires writable executable /run scratch; '
                        'see deploy/README.md#qualification', returncode=2)
        apt_tools = [name for name in ('apt-get', 'dpkg-deb', 'gpg', 'gpg-agent', 'gpgconf') if not shutil.which(name)]
        if apt_tools:
            pytest.exit('full disposable deployment qualification requires signed APT fixture tools; missing '
                        + ', '.join(apt_tools), returncode=2)
        # Set the proof before plugins can start workers that inherit the environment.
        os.environ['RELAY_RUNNER_UPSTREAM_PROOF'] = '1'


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument(
        '--disposable', action='store_true',
        help='use the current root UID on an already authorized, isolated disposable Linux host',
    )
    parser.add_argument('--case-report', type=lambda path: Path(path).resolve(),
                        help='write collected IDs, selected cases and per-phase results/timings to a JSON file')
    args, pytest_args = parser.parse_known_args()
    if pytest_args[:1] == ['--']:
        pytest_args = pytest_args[1:]
    if sys.platform != 'linux' or sys.version_info < (3, 11):
        parser.error('deployment tests require native Linux and Python 3.11 or newer')
    if args.disposable != (os.geteuid() == 0):
        parser.error('use an ordinary UID for standard checks or --disposable as root on isolated TEST')
    modules = [name for name in ('pytest', 'yaml', 'jinja2', 'ansible') if find_spec(name) is None]
    commands = [name for name in ('ansible-playbook', 'bash', 'git', 'node', 'openssl') if not shutil.which(name)]
    if modules or commands:
        parser.error('missing dependencies: ' + ', '.join(modules + commands) + '; see CONTRIBUTING.md')
    node = subprocess.run(['node', '--version'], capture_output=True, text=True, check=False)
    major = node.stdout.partition('.')[0].removeprefix('v')
    if node.returncode or not major.isdecimal() or int(major) < 22:
        parser.error('deployment tests require Node.js 22 or newer')
    if args.disposable:
        if not shutil.which('unshare') or subprocess.run(
            ['unshare', '--mount', '--pid', '--net', '--fork', '--propagation', 'private', 'true'],
            capture_output=True, check=False,
        ).returncode:
            parser.error('disposable qualification requires private mount, PID and network namespaces')
    else:
        print('Standard deployment tests use an ordinary UID. See CONTRIBUTING.md for complementary TEST coverage.',
              flush=True)
    os.umask(0o022)
    try:
        scratch = tempfile.TemporaryDirectory(prefix='relay-test-', dir=os.environ.get('TMPDIR'))
    except OSError as error:
        parser.error(f'cannot create private test scratch: {error}; set TMPDIR to a writable directory')
    with scratch as directory:
        root = Path(directory).resolve()
        root.chmod(0o700)  # Clear inherited setgid before creating the fixtures.
        os.environ.update(TMPDIR=str(root), ANSIBLE_LOCAL_TEMP=str(root / 'ansible-local'),
                          ANSIBLE_REMOTE_TEMP=str(root / 'ansible-remote'), PYTHONDONTWRITEBYTECODE='1')
        os.environ.pop('PYTEST_ADDOPTS', None)
        if args.disposable:
            os.environ.update(RELAY_TEST_DISPOSABLE='1', RELAY_TEST_DISPOSABLE_PROJECT_ROOTS='1')
        else:
            os.environ.pop('RELAY_TEST_DISPOSABLE', None)
            os.environ.pop('RELAY_TEST_DISPOSABLE_PROJECT_ROOTS', None)
        sys.dont_write_bytecode = True
        tempfile.tempdir = str(root)
        os.chdir(ROOT)

        import pytest

        report = CaseReport(args.case_report, args.disposable)
        plugins = [DeploymentPreflight(args.disposable), report]
        if args.case_report:
            def launches(event, arguments):
                if event == 'subprocess.Popen':
                    executable = os.fsdecode(arguments[0]) if isinstance(arguments[0], (bytes, str)) else ''
                    name = Path(executable).name
                    category = (name if name in {'ansible-playbook', 'node', 'git', 'bash'} else
                                'python' if name.startswith('python') else 'other')
                    report.subprocesses[category] = report.subprocesses.get(category, 0) + 1
            sys.addaudithook(launches)
            class FixtureTimings:
                @pytest.hookimpl(wrapper=True)
                def pytest_fixture_setup(self, fixturedef, request):
                    started = time.monotonic()
                    try:
                        return (yield)
                    finally:
                        timing = report.fixtures.setdefault(fixturedef.argname, {'count': 0, 'seconds': 0})
                        timing['count'] += 1
                        timing['seconds'] += time.monotonic() - started
            plugins.append(FixtureTimings())
        return pytest.main(
            ['-q', '-rs', '-o', 'xfail_strict=true', '-o', f'cache_dir={root / "pytest-cache"}',
             '-o', f'testpaths={" ".join(SUITES)}', *pytest_args],
            plugins=plugins,
        )


if __name__ == '__main__':
    raise SystemExit(main())
