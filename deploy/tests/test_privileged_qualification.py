"""Supervisor fault tests; complete suite assertions remain in their owning drivers."""
import importlib.util
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

import pytest


SCRIPT = Path(__file__).resolve().parents[2] / 'scripts/run-privileged-qualification.py'
spec = importlib.util.spec_from_file_location('privileged_qualification', SCRIPT)
qualification = importlib.util.module_from_spec(spec)
spec.loader.exec_module(qualification)


class ModelDocker:
    """Private process groups stand in for containers; never invokes Docker."""
    fault = ''

    def __init__(self, source, output, image, base, cpus, memory):
        self.output, self.source, self.base = output, source, base
        self.image, self.run_id = image, 'model-run'
        self.owned, self.processes, self.logs, self.warnings = {}, {}, [], []

    def event(self, *value):
        with (self.output / 'events.jsonl').open('a') as log:
            log.write(json.dumps(value) + '\n')

    def prepare(self, scope, bundle, head):
        self.owned[scope] = {'id': 'owned-' + scope}
        self.event('create', scope)
        if self.fault == 'create' and scope == 'single':
            raise RuntimeError('lost creation acknowledgement')

    def launch(self, scope):
        self.event('launch', scope)
        primary = self.output / ('model-' + scope)
        primary.mkdir()
        result = {'status': 'passed', 'scope': scope, 'run_id': self.run_id,
                  'source': qualification.identity(self.source), 'commands':
                  [{'name': name, 'argv': argv, 'exit': 0} for name, argv in qualification.commands(
                      scope, qualification.CONTAINER_SOURCE, qualification.CHILD_OUTPUT, self.base)], 'artifacts': {}}
        for name in qualification.REQUIRED[scope]:
            path = primary / (name + '.json')
            qualification.save(path, {'model': True})
            result['artifacts'][name] = {'file': path.name, 'sha256': qualification.digest(path)}
        qualification.save(primary / 'result.json', result)
        if scope == 'source':
            if self.fault == 'missing':
                (primary / 'result.json').unlink()
            elif self.fault == 'malformed':
                (primary / 'result.json').write_text('{')
            elif self.fault in {'stale', 'commands', 'argv'}:
                if self.fault == 'stale':
                    result['run_id'] = 'another-run'
                elif self.fault == 'commands':
                    result['commands'].pop()
                else:
                    result['commands'][0]['argv'] = ['true']
                qualification.save(primary / 'result.json', result)
            elif self.fault == 'artifact':
                (primary / 'cases.json').write_text('{}')
        delay = 30 if self.fault in {'signal', 'interrupt', 'launch'} else .08
        code = 7 if self.fault == 'nonzero' and scope == 'source' else 0
        if self.fault == 'nonzero' and scope == 'single':
            delay = 30
        program = '''import json, os, signal, subprocess, sys, time
from pathlib import Path
descendant = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])
def stop(*unused):
    descendant.terminate()
    descendant.wait()
    sys.exit(0)
signal.signal(signal.SIGTERM, stop)
Path(sys.argv[1]).write_text(json.dumps([os.getpid(), descendant.pid]))
time.sleep(float(sys.argv[2]))
stop()
'''
        # Exit 7 after reaping the real descendant, rather than abandoning a zombie.
        if code:
            program = program.replace('sys.exit(0)', 'sys.exit(7)')
        process = subprocess.Popen([sys.executable, '-c', program,
                                    str(self.output / (scope + '-pids.json')), str(delay)], start_new_session=True)
        self.processes[scope] = process
        deadline = time.monotonic() + 5
        while not (self.output / (scope + '-pids.json')).exists():
            if time.monotonic() > deadline:
                raise RuntimeError('model process did not start')
            time.sleep(.005)
        if self.fault == 'launch' and scope == 'source':
            raise RuntimeError('launch failed after client started')
        if self.fault == 'interrupt' and scope == 'source':
            raise KeyboardInterrupt
        return process

    def call(self, args):
        scope = args[1].split(':')[0].removeprefix('owned-')
        self.event('export', scope)
        if self.fault == 'export' and scope == 'source':
            raise RuntimeError('export failed')
        import shutil
        shutil.copytree(self.output / ('model-' + scope), args[2], dirs_exist_ok=True)

    collect = qualification.Docker.collect

    def partial(self, scope, include_child=True):
        self.event('partial', scope)
        return {'errors': ['private log copy failed'] if self.fault == 'diagnostic' and scope == 'single' else []}

    def stop(self):
        self.event('stop')
        if self.fault == 'cleanup-signal':
            os.kill(os.getpid(), signal.SIGTERM)
        for process in self.processes.values():
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGTERM)
        return []

    def remove(self, retain=()):
        for scope in self.owned:
            if scope not in retain:
                self.event('remove', 'owned-' + scope)
        return ['unconfirmed removal'] if self.fault == 'cleanup' or retain else []


@pytest.fixture
def source(tmp_path):
    root = tmp_path / 'repo'
    root.mkdir()
    subprocess.run(['git', 'init', '-q', str(root)], check=True)
    (root / 'input').write_text('qualification input')
    subprocess.run(['git', '-C', str(root), 'add', '.'], check=True)
    subprocess.run(['git', '-C', str(root), '-c', 'user.name=Qualification',
                    '-c', 'user.email=qualification@example.invalid', 'commit', '-qm', 'input'], check=True)
    return root


def run_model(monkeypatch, source, output, mode='overlap', fault=''):
    monkeypatch.setattr(ModelDocker, 'fault', fault)
    monkeypatch.setattr(qualification, 'Docker', ModelDocker)
    status = qualification.execute(source, output, 'immutable-model-image',
                                   qualification.identity(source)['revision'], mode)
    return status, json.loads((output / 'result.json').read_text())


def assert_reaped(output):
    for path in output.glob('*-pids.json'):
        for pid in json.loads(path.read_text()):
            with pytest.raises(ProcessLookupError):
                os.kill(pid, 0)


@pytest.mark.parametrize('mode', ['serial', 'overlap'])
def test_complete_scopes_fixed_schedule_and_own_cleanup(monkeypatch, source, tmp_path, mode):
    output = tmp_path / 'proof'
    code, report = run_model(monkeypatch, source, output, mode)
    assert code == 0 and report['status'] == 'passed'
    assert set(report['scopes']) == set(qualification.SCOPES)
    assert all(row['exit'] == 0 and row['result']['status'] == 'passed' for row in report['scopes'].values())
    events = [json.loads(row) for row in (output / 'events.jsonl').read_text().splitlines()]
    assert [row[1] for row in events if row[0] == 'launch'] == (
        ['source', 'single', 'upgrade'] if mode == 'serial' else ['single', 'source', 'upgrade'])
    scopes = report['scopes']
    assert scopes['upgrade']['started_at'] > scopes['source']['started_at']
    assert [row[1] for row in events if row[0] == 'remove'] == ['owned-' + scope for scope in qualification.SCOPES]
    assert events.index(['stop']) < events.index(['export', 'source']) < events.index(['remove', 'owned-source'])
    assert report['elapsed_seconds'] >= sum(report['phases_seconds'].values()) - .01
    assert_reaped(output)


@pytest.mark.parametrize('fault', ['nonzero', 'create', 'launch', 'interrupt', 'missing', 'malformed',
                                 'stale', 'commands', 'argv', 'artifact', 'export', 'cleanup', 'cleanup-signal', 'diagnostic'])
def test_failure_never_becomes_pass_and_reaps_all_clients(monkeypatch, source, tmp_path, fault):
    output = tmp_path / 'proof'
    code, report = run_model(monkeypatch, source, output, fault=fault)
    assert code == 1 and report['status'] == 'failed'
    assert report['errors'] or report['cleanup_errors']
    assert report['elapsed_seconds'] < 10
    assert_reaped(output)
    removed = [json.loads(row)[1] for row in (output / 'events.jsonl').read_text().splitlines()
               if json.loads(row)[0] == 'remove']
    assert set(removed) == {'owned-' + scope for scope in report['containers']
                            if scope not in report['retained_containers']}
    assert set(report['retained_containers']) == ({'single'} if fault == 'diagnostic' else set())
    if fault in {'nonzero', 'launch', 'interrupt'}:
        assert report['scopes']['upgrade']['state'] == 'not-started'
        assert report['scopes']['single']['state'] == 'cancelled'
    if fault in {'launch', 'interrupt'}:
        assert report['scopes']['source']['state'] == 'cancelled'


def test_outer_sigterm_stops_descendants_and_retains_partial_report(source, tmp_path):
    output = tmp_path / 'proof'
    program = '''import runpy, sys
from pathlib import Path
tests = runpy.run_path(sys.argv[1])
module, engine = tests['qualification'], tests['ModelDocker']
engine.fault = 'signal'
module.Docker = engine
source, output = Path(sys.argv[2]), Path(sys.argv[3])
sys.exit(module.execute(source, output, 'image', module.identity(source)['revision'], 'overlap'))
'''
    process = subprocess.Popen([sys.executable, '-c', program, __file__, str(source), str(output)])
    try:
        deadline = time.monotonic() + 10
        while not (output / 'source-pids.json').exists():
            assert process.poll() is None
            assert time.monotonic() < deadline
            time.sleep(.01)
        process.send_signal(signal.SIGTERM)
        assert process.wait(timeout=10) == 1
        report = json.loads((output / 'result.json').read_text())
        assert report['status'] == 'failed' and report['scopes']['upgrade']['state'] == 'not-started'
        assert all(row['state'] == 'cancelled' for name, row in report['scopes'].items() if name != 'upgrade')
        assert not report['cleanup_errors']
        assert_reaped(output)
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()


def test_lost_create_ack_reconciles_exact_label_without_foreign_removal(tmp_path):
    engine = object.__new__(qualification.Docker)
    engine.run_id, engine.owned, engine.uncertain = 'owner', {}, {'source': 'exact-created-name'}
    engine.warnings = []
    calls = []
    value = {'Name': '/exact-created-name', 'Config': {'Labels': {qualification.LABEL: 'owner'}},
             'Id': 'owned-id', 'Image': 'image', 'HostConfig': {}, 'State': {'Running': False}}
    engine.inspect = lambda name: None if calls and calls[-1][0] == 'rm' else value
    engine.call = lambda args, **kwargs: calls.append(args)
    assert engine.stop() == []
    assert engine.remove() == []
    assert calls == [['stop', '--timeout', '10', 'owned-id'], ['rm', '--force', '--volumes', 'owned-id']]
    calls.clear()
    engine.owned.clear()
    engine.uncertain = {'source': 'exact-created-name'}
    value['Config']['Labels'][qualification.LABEL] = 'foreign'
    assert engine.stop() == ['reconcile source: container ownership mismatch']
    assert engine.remove() == [] and calls == []
    engine.inspect = lambda name: None
    assert engine.stop() == ['reconcile source: uncertain creation not reconciled: exact-created-name']
    assert engine.uncertain == {'source': 'exact-created-name'}
    assert engine.remove() == [] and calls == []


def test_host_uses_docker_capability_and_child_requires_root(monkeypatch, tmp_path):
    monkeypatch.setattr(qualification.os, 'geteuid', lambda: 1000)
    monkeypatch.setattr(qualification, 'execute', lambda *args: 0)
    monkeypatch.setattr(sys, 'argv', [str(SCRIPT), '--disposable-test', '--image', 'image-id',
                                    '--base', '1' * 40, '--output', str(tmp_path / 'proof')])
    assert qualification.main() == 0
    with pytest.raises(ValueError, match='disposable root container'):
        qualification.child('source', tmp_path / 'child', '1' * 40, 'run')


def test_child_preserves_ordinary_command_umask_and_private_evidence(monkeypatch, tmp_path):
    root, output = tmp_path / 'fixture', tmp_path / 'evidence'
    root.mkdir()
    monkeypatch.setattr(qualification, 'ROOT', root)
    monkeypatch.setattr(qualification.os, 'geteuid', lambda: 0)
    exists = Path.exists
    monkeypatch.setattr(Path, 'exists', lambda path: str(path) == '/.dockerenv' or exists(path))
    monkeypatch.setattr(qualification, 'identity', lambda source: {'revision': '1' * 40})
    monkeypatch.setattr(qualification.subprocess, 'check_output', lambda *args, **kwargs: 'modeled tool')
    monkeypatch.setattr(qualification.runpy, 'run_path', lambda path: {
        'summarize': lambda reports: {'cases': 1, 'outcomes': {'passed': 1}}})
    program = "from pathlib import Path; Path('public').mkdir(mode=0o755); Path('public/archive').write_bytes(b'archive'); Path(%r).write_text('{}')" % str(output / 'cases.json')
    monkeypatch.setattr(qualification, 'commands', lambda *args: [('fixture', [sys.executable, '-c', program])])
    previous = os.umask(0o077)
    try:
        assert qualification.child('source', output, '1' * 40, 'model') == 0
        assert (root / 'public').stat().st_mode & 0o777 == 0o755
        assert (root / 'public/archive').stat().st_mode & 0o777 == 0o644
        assert output.stat().st_mode & 0o777 == 0o700
        assert json.loads((output / 'result.json').read_text())['commands'][0]['exit'] == 0
    finally:
        os.umask(previous)


def test_sigterm_during_real_client_creation_registers_and_reaps_handle(monkeypatch, source, tmp_path):
    original, created = subprocess.Popen, []
    def spawn(argv, **kwargs):
        if argv[:2] != ['docker', 'exec']:
            return original(argv, **kwargs)
        process = original([sys.executable, '-c', 'import time; time.sleep(30)'], **kwargs)
        created.append(process)
        # Reproduce delivery inside the constructor, before launch can record its return.
        os.kill(os.getpid(), signal.SIGTERM)
        return process
    monkeypatch.setattr(ModelDocker, 'launch', qualification.Docker.launch)
    monkeypatch.setattr(qualification.subprocess, 'Popen', spawn)
    try:
        code, report = run_model(monkeypatch, source, tmp_path / 'proof')
        assert code == 1 and len(created) == 1
        assert report['scopes']['single']['pid'] == created[0].pid
        assert report['scopes']['single']['state'] == 'cancelled'
        assert report['scopes']['source']['state'] == 'not-started'
        assert created[0].returncode is not None
        with pytest.raises(ProcessLookupError):
            os.kill(created[0].pid, 0)
        assert not report['cleanup_errors']
    finally:
        for process in created:
            if process.poll() is None:
                process.kill()
            process.wait()


@pytest.mark.parametrize('scope', ['single', 'upgrade'])
@pytest.mark.parametrize('copy_fault', ['', 'retry', 'persistent'])
def test_stopped_export_preserves_failure_and_cancellation_bytes(tmp_path, scope, copy_fault):
    import shutil
    virtual, output = tmp_path / 'stopped-container', tmp_path / 'evidence'
    output.mkdir(mode=0o700)
    paths = {
        '/qualification-repair119/' + ('single-fresh-install.log' if scope == 'single'
                                       else 'f21-direct-historical-upgrade.log'): b'original installer failure',
        '/qualification-repair119/installer-private-logs/backend.log': b'original Ansible fatal',
        '/var/lib/relay414-repair119/owner-lifecycle-logs/helper.log': b'interrupted owner command',
        '/var/lib/relay414-repair119-production-operation.json': b'{"original":"operation"}',
        '/var/lib/relay414-repair119-production-operation.json.inputs.json': b'{"raw":"input"}',
        '/var/lib/relay414-repair119/retired-runtime/original-unit': b'archived legacy bytes',
        '/etc/codex-relay-native-github.d/instances/codex-relay-native-github.json': b'{"broker":"descriptor"}',
        '/etc/codex-relay-native-github/native-github/config.json': b'{"broker":"config"}',
        '/qualification-repair119/keys/do-not-export': b'private key model',
        '/qualification-repair119/official-owner-cli/do-not-export': b'distribution model',
        '/qualification-repair119/source-clone/do-not-export': b'source model',
    }
    for location, raw in paths.items():
        path = virtual / location.lstrip('/')
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
    engine = object.__new__(qualification.Docker)
    engine.output, engine.owned = output, {scope: {'id': 'owned-id', 'stopped': True}}
    attempts = []
    def copy(args):
        assert args[0] == 'cp' and args[1].startswith('owned-id:')
        location = args[1].split(':', 1)[1]
        attempts.append(location)
        if location.endswith('/installer-private-logs') and (
                copy_fault == 'persistent' or copy_fault == 'retry' and attempts.count(location) == 1):
            raise qualification.DockerError('cp', 'read error')
        source = virtual / location.lstrip('/')
        if not source.exists():
            raise qualification.DockerError('cp', 'Could not find the file ' + location)
        if source.is_dir():
            shutil.copytree(source, args[2])
        else:
            shutil.copyfile(source, args[2])
    engine.call = copy
    result = engine.partial(scope)
    shutil.rmtree(virtual)
    target = output / (scope + '-diagnostics')
    expected = [location for location in paths if 'do-not-export' not in location
                and (scope == 'upgrade' or 'retired-runtime' not in location and '/etc/' not in location)]
    for location in expected:
        if copy_fault == 'persistent' and '/installer-private-logs/' in location:
            continue
        path = target / location.lstrip('/')
        assert path.read_bytes() == paths[location]
        assert result['files'][location.lstrip('/')] == qualification.digest(path)
    assert len(result['errors']) == (1 if copy_fault == 'persistent' else 0)
    assert not list(target.rglob('do-not-export'))
    if copy_fault:
        assert attempts.count('/qualification-repair119/installer-private-logs') == 2
    assert result['locations']['/var/tmp/relay-qualification'] == 'absent'
