"""Retained original filesystem retirement/recovery; no current fresh SERIAL route."""
from contextlib import contextmanager
import fcntl
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
from types import SimpleNamespace

import pytest
import yaml
from jinja2 import Environment

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'deploy'))
import clean_reinstall as reinstall

SOURCE, TARGET = 'a' * 40, 'b' * 40


class Systemd:
    def __init__(self, config):
        self.units = {name: 'inactive' for name in reinstall.unit_names(config)}
        self.units[reinstall.unit_names(config)[2]] = 'active'
        self.main_pids = {}
        self.calls = []
        self.fail_stop = False
        self.process_root = None
        self.keep_processes = False
        self.before_stop = None

    def __call__(self, arguments, **kwargs):
        _, operation, name, *_ = arguments
        self.calls.append((operation, name))
        if operation == 'show':
            if name.endswith(('.timer', '.socket')):
                return SimpleNamespace(returncode=0, stdout='\n'.join([
                    'LoadState=loaded', 'ActiveState=' + self.units[name],
                    'SubState=' + (('listening' if name.endswith('.socket') else 'waiting') if self.units[name] == 'active' else 'dead'),
                    'FragmentPath=/etc/systemd/system/' + name, 'DropInPaths=']))
            return SimpleNamespace(returncode=0, stdout='\n'.join([
                'LoadState=loaded', 'ActiveState=' + self.units[name],
                'MainPID=' + (self.main_pids.get(name, '42') if self.units[name] == 'active' else '0'),
                'ControlPID=0', 'FragmentPath=/etc/systemd/system/' + name, 'DropInPaths=',
                'ControlGroup=/system.slice/' + name]))
        if operation == 'stop':
            if self.before_stop:
                self.before_stop()
            if self.fail_stop:
                return SimpleNamespace(returncode=1, stdout='')
            self.units[name] = 'inactive'
            if self.process_root and not self.keep_processes:
                for process in self.process_root.iterdir():
                    if any(line.split(':', 2)[2] == '/system.slice/' + name
                           for line in (process / 'cgroup').read_text().splitlines()):
                        shutil.rmtree(process)
        return SimpleNamespace(returncode=0, stdout='')


@pytest.fixture
def installation(tmp_path, request):
    config = json.loads((ROOT / 'deploy/tests/fixtures/retained-serial-deployment.json').read_text())
    root = tmp_path
    if os.getuid() == 0:
        directory = tempfile.TemporaryDirectory(prefix='relay-reinstall-test-', dir='/run')
        request.addfinalizer(directory.cleanup)
        root = Path(directory.name)
    os.chown(root, -1, os.getegid())
    root.chmod(0o700)
    paths = reinstall.namespace_paths(config, root)
    for path in [paths['install'], paths['config'], paths['state'], paths['lock'].parent,
                 root / 'etc/systemd/system', root / 'proc']:
        path.mkdir(parents=True)
    release = paths['install'] / 'releases' / SOURCE
    release.mkdir(parents=True)
    (release / 'artifact-manifest.json').write_text(json.dumps({'commit': SOURCE, 'gitTree': 'c' * 40}))
    (release / 'reviewed-source').mkdir()
    (release / 'reviewed-source/.relay-source.json').write_text(json.dumps({'revision': SOURCE, 'tree': 'c' * 40}))
    (paths['install'] / 'current').symlink_to(release)
    (paths['install'] / 'relay-writer-controller').write_text('old managed wrapper\n')
    for name in ['runner', 'general-runner']:
        runner = paths['install'] / name
        runner.mkdir()
        (runner / '.runner').write_text('synthetic intended registration\n')
        (runner / '.credentials').write_text('synthetic protected registration credential\n')
        (runner / 'bin').mkdir()
        (runner / 'bin/Runner.Listener').write_text('synthetic retained runner\n')
    (paths['config'] / 'writer-private-key').write_text('synthetic external protected key\n')
    (paths['state'] / 'publication-v2.json').write_text('synthetic publication reservation\n')
    marker = paths['config'] / 'reviewer-activation-authorized'
    marker.write_text('authorized\n')
    marker.chmod(0o600)
    for name in reinstall.unit_names(config):
        content = ('Unit=' + name.removesuffix('.timer') + '.service' if name.endswith('.timer')
                   else 'ExecStart=/opt/codex-relay/current/bin/synthetic')
        if name == reinstall.unit_names(config)[2].removesuffix('.service') + '.socket':
            content = ('# managed-by: codex-relay-reviewer-socket\n# relay-install-root=/opt/codex-relay\n'
                       'Service=' + reinstall.unit_names(config)[2] + '\nAccept=no\nListenStream=127.0.0.1:8787')
        elif name.endswith('.socket'):
            content = ('ListenStream=/run/codex-relay-manual-outcome.sock\nAccept=yes\nSocketUser=root\n'
                       'SocketGroup=' + config['environment']['reviewerUser'] + '\nSocketMode=0660')
        elif name.endswith('-relay-manual-outcome@.service'):
            content = 'ExecStart=/opt/codex-relay/relay-manual-outcome-writer\nUser=root'
        identities = dict(zip(reinstall.unit_names(config)[2:5], [config['environment']['reviewerUser'],
                             config['environment']['runner']['user'], config['environment']['generalRunner']['user']]))
        if name in identities:
            content += '\nUser=' + identities[name]
        if name in reinstall.unit_names(config)[3:5]:
            directory = 'runner' if name == reinstall.unit_names(config)[3] else 'general-runner'
            content = 'ExecStart=/opt/codex-relay/' + directory + '/run.sh\nUser=' + identities[name]
        (root / 'etc/systemd/system' / name).write_text(content + '\n')
    user_ids = {name: os.getuid() for name in [config['consumer']['runtimeUser'],
                 config['environment']['runner']['user'], config['environment']['generalRunner']['user']]}
    # Tests normally run as the native Linux development user. Root can create
    # an equivalent isolated fixture without borrowing any host service user.
    if os.getuid() == 0:
        user_ids = {name: 65534 for name in user_ids}
        for name in ['runner', 'general-runner']:
            os.chown(paths['install'] / name, 65534, 65534)
    report = {'blockers': [], 'configuration': {'consumer': 'equivalent', 'deployment': 'equivalent'},
              'installed': {'status': 'present', 'revision': SOURCE}}
    return SimpleNamespace(config=config, root=root, paths=paths, report=report,
                           user_ids=user_ids, systemd=Systemd(config))


def run(value):
    return reinstall.decommission(value.config, TARGET, value.report, root=value.root,
                                 owner_uid=os.getuid(), user_ids=value.user_ids, runner=value.systemd)


def git_installation_snapshot(value):
    """Protected old intent and actual target consumer, independently observed."""
    release = value.paths['install'] / 'current'
    raw = (json.dumps(value.config, sort_keys=True) + '\n').encode()
    snapshot = release / 'deployment-config.json'
    snapshot.write_bytes(raw)
    snapshot.chmod(0o600)
    manifest = release / 'artifact-manifest.json'
    contents = json.loads(manifest.read_text())
    contents['deploymentConfigSha256'] = hashlib.sha256(raw).hexdigest()
    manifest.write_text(json.dumps(contents))
    (value.paths['config'] / 'consumer.json').write_text(json.dumps(value.config['consumer']))
    value.report['configuration'] = {'consumer': 'different', 'deployment': 'different'}


def run_git(value):
    return reinstall.decommission(value.config, TARGET, value.report, root=value.root,
                                 owner_uid=os.getuid(), user_ids=value.user_ids,
                                 runner=value.systemd, git_desired=True)


def test_git_replacement_accepts_profile_and_reviewer_target_changes(installation):
    value = installation
    git_installation_snapshot(value)
    value.config['consumer']['defaultProfile'] = {'model': 'gpt-6.1-sol', 'effort': 'medium'}
    value.config['environment']['reviewerRepositories'] = ['example/new-reviewed-repository']
    result = run_git(value)
    assert result['state'] == 'DECOMMISSIONED'
    journal = json.loads(value.paths['journal'].read_text())
    assert journal['previousEnvironmentComparison'] == 'different'
    assert journal['configurationSha256'] == hashlib.sha256(
        json.dumps(value.config, sort_keys=True).encode()).hexdigest()


@pytest.mark.parametrize('field', ['paths', 'runtimeUser', 'writerApp', 'writerIdentity',
                                  'runner'])
def test_git_replacement_refuses_resource_relocation_before_mutation(installation, field):
    value = installation
    git_installation_snapshot(value)
    if field == 'paths':
        value.config['consumer']['paths']['claimRoot'] += '-relocated'
    elif field in ['runtimeUser', 'writerIdentity']:
        value.config['consumer'][field] = 'different-protected-identity'
    elif field == 'writerApp':
        value.config['consumer']['writerApp']['installationId'] = '9999'
    elif field == 'runner':
        value.config['environment']['runner']['user'] = 'different-runner'
    with pytest.raises(ValueError, match='RESOURCE_MIGRATION_UNSUPPORTED'):
        run_git(value)
    assert not value.paths['journal'].exists() and not value.paths['operation'].exists()
    assert value.paths['install'].joinpath('current').is_symlink()
    assert value.systemd.calls == []


def test_git_replacement_refuses_actual_writer_identity_drift_even_with_clean_report(installation):
    value = installation
    git_installation_snapshot(value)
    path = value.paths['config'] / 'consumer.json'
    actual = json.loads(path.read_text())
    actual['writerApp']['installationId'] = '9999'
    path.write_text(json.dumps(actual))
    value.report['configuration'] = {'consumer': 'equivalent', 'deployment': 'equivalent'}
    with pytest.raises(ValueError, match='RESOURCE_MIGRATION_UNSUPPORTED'):
        run_git(value)
    assert not value.paths['journal'].exists() and value.systemd.calls == []


@pytest.mark.parametrize('old_snapshot', ['absent', 'corrupt', 'digest-mismatch', 'different-resources'])
def test_git_replacement_uses_live_resource_proof_despite_historical_snapshot(installation, old_snapshot):
    value = installation
    git_installation_snapshot(value)
    path = value.paths['install'] / 'current/deployment-config.json'
    if old_snapshot == 'absent':
        path.unlink()
    elif old_snapshot == 'corrupt':
        path.write_text('not-json historical bytes')
        value.report['configuration']['deployment'] = 'invalid'
    elif old_snapshot == 'digest-mismatch':
        path.write_text('{}')
        value.report['configuration']['deployment'] = 'invalid'
    else:
        old = json.loads(path.read_text())
        old['environment']['namespace'] = 'unrelated-historical-namespace'
        old['consumer']['runtimeUser'] = 'obsolete-user'
        path.write_text(json.dumps(old))
    value.config['consumer']['defaultProfile']['effort'] = 'medium'
    assert run_git(value)['state'] == 'DECOMMISSIONED'


def test_git_replacement_rechecks_actual_resource_identity_under_lock(installation, monkeypatch):
    value = installation
    git_installation_snapshot(value)
    original = reinstall.operation_lock
    @contextmanager
    def replaced_writer(*args, **kwargs):
        with original(*args, **kwargs):
            actual = json.loads((value.paths['config'] / 'consumer.json').read_text())
            actual['paths']['claimRoot'] += '-changed-after-preflight'
            (value.paths['config'] / 'consumer.json').write_text(json.dumps(actual))
            yield
    monkeypatch.setattr(reinstall, 'operation_lock', replaced_writer)
    with pytest.raises(ValueError, match='RESOURCE_MIGRATION_UNSUPPORTED'):
        run_git(value)
    assert not value.paths['journal'].exists() and not value.paths['operation'].exists()
    assert all(action in ['show', 'list-units'] for action, _ in value.systemd.calls)


def test_expert_replacement_keeps_intent_equivalence_gate(installation):
    value = installation
    git_installation_snapshot(value)
    with pytest.raises(ValueError, match='INVENTORY_NOT_PROVEN'):
        run(value)
    assert value.systemd.calls == []


def legacy_operation_directory(value):
    directory = value.paths['lock'].parent
    directory.chmod(0o770)
    value.paths['lock'].write_bytes(b'preserved existing operation lock\n')
    value.paths['lock'].chmod(0o644)
    return directory, value.paths['lock']


def harden(value):
    return reinstall.harden_operation_directory(value.config, root=value.root,
                                                owner_uid=os.getuid(), reviewer_gid=os.getgid())


def test_known_legacy_runtime_directory_is_hardened_without_replacing_lock(installation):
    value = installation
    directory, lock = legacy_operation_directory(value)
    before, data = lock.stat(), lock.read_bytes()
    assert harden(value) is True
    assert stat.S_IMODE(directory.stat().st_mode) == 0o750
    assert (lock.stat().st_dev, lock.stat().st_ino) == (before.st_dev, before.st_ino)
    assert stat.S_IMODE(lock.stat().st_mode) == 0o644 and lock.read_bytes() == data
    assert harden(value) is False
    assert not value.paths['journal'].exists() and not value.paths['operation'].exists()


@pytest.mark.parametrize('damage', ['directory-symlink', 'symlink', 'hardlink', 'lock-mode', 'missing-lock',
                                  'unknown-entry', 'writable-parent', 'wrong-group'])
def test_malformed_legacy_directory_is_never_hardened(installation, damage):
    value = installation
    directory, lock = legacy_operation_directory(value)
    if damage == 'directory-symlink':
        retained = directory.with_name(directory.name + '-untrusted-alias')
        directory.rename(retained)
        directory.symlink_to(retained)
    elif damage == 'symlink':
        lock.rename(directory / 'other')
        lock.symlink_to(directory / 'other')
    elif damage == 'hardlink':
        os.link(lock, directory / 'other')
    elif damage == 'lock-mode':
        lock.chmod(0o664)
    elif damage == 'missing-lock':
        lock.unlink()
    elif damage == 'unknown-entry':
        (directory / 'unknown').write_text('unclassified state')
    elif damage == 'writable-parent':
        directory.parent.chmod(0o777)
    before = directory.stat()
    with pytest.raises((ValueError, OSError)):
        if damage == 'wrong-group':
            reinstall.harden_operation_directory(value.config, root=value.root,
                owner_uid=os.getuid(), reviewer_gid=os.getgid() + 1)
        else:
            harden(value)
    assert stat.S_IMODE(directory.stat().st_mode) == 0o770
    assert directory.stat().st_ino == before.st_ino
    assert not value.paths['journal'].exists() and value.systemd.calls == []


def test_busy_legacy_lock_prevents_directory_mutation(installation):
    value = installation
    directory, lock = legacy_operation_directory(value)
    with lock.open('r') as stream:
        fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        with pytest.raises(ValueError, match='OPERATION_BUSY'):
            harden(value)
    assert stat.S_IMODE(directory.stat().st_mode) == 0o770


def test_legacy_directory_replacement_before_chmod_is_rejected(installation, monkeypatch):
    value = installation
    directory, lock = legacy_operation_directory(value)
    retained = directory.with_name(directory.name + '-original')
    original = fcntl.flock
    def replace_after_lock(fd, operation):
        original(fd, operation)
        directory.rename(retained)
        directory.mkdir(mode=0o770)
        directory.chmod(0o770)
        (directory / lock.name).write_text('replacement lock')
        (directory / lock.name).chmod(0o644)
    monkeypatch.setattr(fcntl, 'flock', replace_after_lock)
    with pytest.raises(ValueError, match='OPERATION_DIRECTORY_CHANGED'):
        harden(value)
    assert stat.S_IMODE(retained.stat().st_mode) == 0o770
    assert stat.S_IMODE(directory.stat().st_mode) == 0o770


def add_execution_slot(value):
    import config
    old_names = reinstall.unit_names(value.config)
    # An explicit old topology is retained evidence, not current input.
    topology = json.loads(json.dumps(value.config))
    e, c = topology['environment'], topology['consumer']
    e['instance'] = {'reviewerPort': 18787, 'publicationEnabled': False}
    fields = ['workRoot', 'attemptRoot', 'dispatch', 'launcher',
              'diagnosticsConfig', 'diagnosticsStore', 'diagnosticsRoot']
    c['executionSlots'] = [
        {'id': 'primary', 'runnerName': e['generalRunner']['name'],
         'runnerUser': e['generalRunner']['user'], 'runtimeUser': c['runtimeUser'],
         'workGroup': e['codexWorkGroup'], 'paths': {key: c['paths'][key] for key in fields}},
        {'id': 'second', 'runnerName': 'sample-second', 'runnerUser': 'sample-second-runner',
         'runtimeUser': 'sample-second-codex', 'workGroup': 'sample-second-work',
         'paths': config.execution_slot_paths(e['namespace'], 'second')},
    ]
    value.config['environment']['instance'] = topology['environment']['instance']
    value.config['consumer']['executionSlots'] = topology['consumer']['executionSlots']
    new_names = reinstall.unit_names(value.config)
    for old, new in zip(old_names[:7] + old_names[-3:], new_names[:7] + new_names[-3:]):
        if old != new:
            (value.root / 'etc/systemd/system' / old).rename(value.root / 'etc/systemd/system' / new)
            value.systemd.units[new] = value.systemd.units.pop(old)
    for unit_file in (value.root / 'etc/systemd/system').iterdir():
        content = unit_file.read_text()
        for old, new in zip(old_names[:7], new_names[:7]):
            content = content.replace(old, new)
        unit_file.write_text(content)
    slot = topology['consumer']['executionSlots'][1]
    relative, identity, unit = reinstall.runner_specs(value.config)[-1]
    runner = value.paths['install'] / relative
    runner.mkdir(parents=True)
    (runner / '.runner').write_text('preserved exact slot registration')
    (runner / '.credentials').write_text('protected slot credential fixture')
    uid = next(iter(value.user_ids.values()))
    if os.getuid() == 0:
        os.chown(runner, uid, uid)
    assert runner.stat().st_uid == uid
    for name in [slot['runnerUser'], slot['runtimeUser']]:
        value.user_ids[name] = uid
    (value.root / 'etc/systemd/system' / unit).write_text(
        'ExecStart=/opt/codex-relay/' + relative + '/run.sh\nUser=' + identity + '\n')
    value.systemd.units[unit] = 'inactive'
    return runner, unit, slot


def test_parallel_reinstall_stops_every_slot_and_preserves_each_exact_registration(installation):
    value = installation
    runner, unit, slot = add_execution_slot(value)
    inode = runner.stat().st_ino
    credential = (runner / '.credentials').read_bytes()
    result = run(value)
    assert result['state'] == 'DECOMMISSIONED'
    journal = json.loads(value.paths['journal'].read_text())
    assert 'slots/second/runner' in journal['runners']
    assert unit in journal['units']
    assert ('stop', unit) in value.systemd.calls and ('disable', unit) in value.systemd.calls
    assert runner.stat().st_ino == inode
    assert (runner / '.credentials').read_bytes() == credential


def test_parallel_reinstall_refuses_an_uncontained_additional_runtime(installation):
    value = installation
    runner, unit, slot = add_execution_slot(value)
    process = value.root / 'proc/8123'
    process.mkdir()
    uid = value.user_ids[slot['runtimeUser']]
    (process / 'status').write_text('Name:\tcodex\nUid:\t' + '\t'.join([str(uid)] * 4) + '\n')
    (process / 'cgroup').write_text('0::/foreign-worker\n')
    with pytest.raises(ValueError, match='WORKERS_NOT_QUIESCENT'):
        run(value)
    assert not value.paths['journal'].exists()
    assert runner.exists()


@pytest.mark.parametrize('active,substate', [('active', 'waiting'), ('active', 'elapsed'),
                                          ('inactive', 'dead'), ('failed', 'failed')])
def test_real_timer_properties_without_service_pids_complete_retirement(installation, active, substate):
    value = installation
    timer = reinstall.unit_names(value.config)[0]
    value.systemd.units[timer] = active
    original = value.systemd
    def observed_timer(arguments, **kwargs):
        result = original(arguments, **kwargs)
        if arguments[1:3] == ['show', timer] and value.systemd.units[timer] == active:
            result.stdout = result.stdout.replace('SubState=waiting', 'SubState=' + substate)
            result.stdout = result.stdout.replace('SubState=dead', 'SubState=' + substate)
        return result
    result = reinstall.decommission(value.config, TARGET, value.report, root=value.root,
                                   owner_uid=os.getuid(), user_ids=value.user_ids, runner=observed_timer)
    assert result['state'] == 'DECOMMISSIONED'
    assert ('stop', timer) in value.systemd.calls and ('disable', timer) in value.systemd.calls
    assert json.loads(value.paths['journal'].read_text())['units'][timer] == active


def test_manual_outcome_socket_is_stopped_and_disabled_before_runtime_retirement(installation):
    value = installation
    socket = reinstall.unit_names(value.config)[-2]
    value.systemd.units[socket] = 'active'
    result = run(value)
    assert result['state'] == 'DECOMMISSIONED'
    assert ('stop', socket) in value.systemd.calls and ('disable', socket) in value.systemd.calls
    assert json.loads(value.paths['journal'].read_text())['units'][socket] == 'active'
    template = reinstall.unit_names(value.config)[-1]
    assert not any(name == template for _, name in value.systemd.calls)
    assert template not in json.loads(value.paths['journal'].read_text())['units']


def test_private_reviewer_socket_stops_before_service_and_cannot_reactivate_during_retirement(installation):
    value = installation
    reviewer = reinstall.unit_names(value.config)[2]
    socket = reviewer.removesuffix('.service') + '.socket'
    value.systemd.units[socket] = 'active'
    assert run(value)['state'] == 'DECOMMISSIONED'
    assert value.systemd.calls.index(('stop', socket)) < value.systemd.calls.index(('stop', reviewer))
    assert ('disable', socket) in value.systemd.calls


@pytest.mark.parametrize('canonical', [True, False])
def test_socket_cgroup_is_bound_to_its_managed_unit_before_retirement(installation, canonical):
    value = installation
    socket = reinstall.unit_names(value.config)[-2]
    value.systemd.units[socket] = 'active'
    original = value.systemd
    def socket_properties(arguments, **kwargs):
        result = original(arguments, **kwargs)
        if arguments[1:3] == ['show', socket]:
            group = '/system.slice/' + socket if canonical else '/system.slice/foreign.socket'
            result.stdout += '\nControlPID=0\nControlGroup=' + group
        return result
    if canonical:
        result = reinstall.decommission(value.config, TARGET, value.report, root=value.root,
            owner_uid=os.getuid(), user_ids=value.user_ids, runner=socket_properties)
        assert result['state'] == 'DECOMMISSIONED'
        assert ('stop', socket) in value.systemd.calls
    else:
        with pytest.raises(ValueError, match='UNIT_TRANSITION_PENDING'):
            reinstall.decommission(value.config, TARGET, value.report, root=value.root,
                owner_uid=os.getuid(), user_ids=value.user_ids, runner=socket_properties)
        assert not value.paths['journal'].exists()
        assert not any(action in ['stop', 'disable'] for action, _ in value.systemd.calls)


def test_manual_outcome_template_override_blocks_retirement_before_reservation(installation):
    value = installation
    template = reinstall.unit_names(value.config)[-1]
    (value.root / 'etc/systemd/system' / (template + '.d')).mkdir()
    with pytest.raises(ValueError, match='UNIT_OVERRIDE_UNSUPPORTED'):
        run(value)
    assert not value.paths['journal'].exists()
    assert all(operation == 'show' for operation, _ in value.systemd.calls)


def test_active_manual_outcome_writer_instance_blocks_retirement_before_reservation(installation):
    value = installation
    template = reinstall.unit_names(value.config)[-1]
    instance = template.replace('@.', '@connection.')
    original = value.systemd
    def running_writer(arguments, **kwargs):
        if arguments[1] == 'list-units':
            return SimpleNamespace(returncode=0, stdout=instance + ' loaded active running Bounded Writer\n')
        if arguments[1:3] == ['show', instance]:
            return SimpleNamespace(returncode=0, stdout='\n'.join([
                'LoadState=loaded', 'ActiveState=active', 'SubState=running', 'MainPID=123', 'ControlPID=0',
                'FragmentPath=/etc/systemd/system/' + template, 'DropInPaths=']))
        return original(arguments, **kwargs)
    with pytest.raises(ValueError, match='REINSTALL_WORKERS_NOT_QUIESCENT'):
        reinstall.decommission(value.config, TARGET, value.report, root=value.root,
                              owner_uid=os.getuid(), user_ids=value.user_ids, runner=running_writer)
    assert not value.paths['journal'].exists()
    assert all(operation == 'show' for operation, _ in value.systemd.calls)


@pytest.mark.parametrize('state', ['SubState=running', 'SubState=unknown', 'MainPID=123',
                                  'ControlPID=123', 'ControlGroup=/system.slice/unexpected',
                                  'ActiveState=activating', 'ActiveState=deactivating',
                                  'ActiveState=inactive', 'SubState=', 'SubState'])
def test_ambiguous_or_transitioning_timer_fails_before_reservation(installation, state):
    value = installation
    timer = reinstall.unit_names(value.config)[0]
    value.systemd.units[timer] = 'active'
    original = value.systemd
    def timer_transition(arguments, **kwargs):
        result = original(arguments, **kwargs)
        if arguments[1:3] == ['show', timer]:
            key = state.split('=', 1)[0]
            result.stdout = '\n'.join(line for line in result.stdout.splitlines()
                                      if not line.startswith(key + '=')) + '\n' + state
        return result
    with pytest.raises(ValueError, match='REINSTALL_UNIT_TRANSITION_PENDING'):
        reinstall.decommission(value.config, TARGET, value.report, root=value.root,
                               owner_uid=os.getuid(), user_ids=value.user_ids, runner=timer_transition)
    assert not value.paths['journal'].exists() and not value.paths['operation'].exists()
    assert all(operation == 'show' for operation, _ in value.systemd.calls)


@pytest.mark.parametrize('property_name,code', [('ControlPID', 'UNIT_TRANSITION_PENDING'),
                                              ('MainPID', 'UNIT_IDENTITY_UNPROVEN')])
def test_missing_pid_property_on_service_still_fails_closed(installation, property_name, code):
    value = installation
    service = reinstall.unit_names(value.config)[2]
    original = value.systemd
    def service_without_pid(arguments, **kwargs):
        result = original(arguments, **kwargs)
        if arguments[1:3] == ['show', service]:
            result.stdout = '\n'.join(line for line in result.stdout.splitlines()
                                      if not line.startswith(property_name + '='))
        return result
    with pytest.raises(ValueError, match='REINSTALL_' + code):
        reinstall.decommission(value.config, TARGET, value.report, root=value.root,
                               owner_uid=os.getuid(), user_ids=value.user_ids, runner=service_without_pid)
    assert not value.paths['journal'].exists() and not value.paths['operation'].exists()
    assert all(operation == 'show' for operation, _ in value.systemd.calls)


def test_active_recovery_service_still_blocks_with_stable_timer(installation):
    value = installation
    timer, service = reinstall.unit_names(value.config)[:2]
    value.systemd.units[timer] = value.systemd.units[service] = 'active'
    with pytest.raises(ValueError, match='REINSTALL_WORKERS_NOT_QUIESCENT'):
        run(value)
    assert not value.paths['journal'].exists() and not value.paths['operation'].exists()
    assert all(operation == 'show' for operation, _ in value.systemd.calls)


def snapshot(path):
    metadata = path.stat()
    return path.read_bytes(), (metadata.st_dev, metadata.st_ino, metadata.st_mode,
                               metadata.st_uid, metadata.st_gid, metadata.st_mtime_ns)


def idle_listener(value, *, general=False, cgroup_version=2):
    name = reinstall.unit_names(value.config)[4 if general else 3]
    directory = 'general-runner' if general else 'runner'
    base = '/opt/codex-relay/' + directory
    value.systemd.units[name] = 'active'
    first = 142 if general else 42
    value.systemd.main_pids[name] = str(first)
    value.systemd.process_root = value.root / 'proc'
    for pid, parent, exe, args in [
        (str(first), '1', '/usr/bin/bash', ['/bin/bash', base + '/run.sh']),
        (str(first + 1), str(first), '/usr/bin/bash', ['/bin/bash', base + '/run-helper.sh']),
        (str(first + 2), str(first + 1), base + '/bin/Runner.Listener', ['./bin/Runner.Listener', 'run']),
    ]:
        process = value.root / 'proc' / pid
        process.mkdir()
        if os.getuid() == 0:
            os.chown(process, 65534, 65534)
        uid = process.stat().st_uid
        (process / 'status').write_text('Uid:\t' + '\t'.join([str(uid)] * 4) + '\nPPid:\t' + parent + '\n')
        (process / 'stat').write_text(pid + ' (fixture) S ' + parent + ' ' + '0 ' * 17 + '100 0\n')
        (process / 'cmdline').write_bytes(b'\0'.join(arg.encode() for arg in args) + b'\0')
        hierarchy = '0::' if cgroup_version == 2 else '1:name=systemd:'
        (process / 'cgroup').write_text(hierarchy + '/system.slice/' + name + '\n')
        (process / 'exe').symlink_to(exe)
        (process / 'cwd').symlink_to(base)
    return value.root / 'proc' / str(first + 2)


@pytest.mark.parametrize('general', [False, True])
@pytest.mark.parametrize('cgroup_version', [1, 2])
def test_active_idle_chain_is_retired_after_durable_reservation(installation, general, cgroup_version):
    value = installation
    idle_listener(value, general=general, cgroup_version=cgroup_version)
    def reserved():
        assert json.loads(value.paths['journal'].read_text())['stage'] == 'RESERVED'
        assert value.paths['operation'].is_file()
    value.systemd.before_stop = reserved
    assert run(value)['state'] == 'DECOMMISSIONED'
    assert list((value.root / 'proc').iterdir()) == []
    assert (value.paths['install'] / 'runner/.credentials').is_file()


def test_both_idle_runner_units_are_retired_without_operator_stop(installation):
    value = installation
    idle_listener(value)
    idle_listener(value, general=True)
    assert run(value)['state'] == 'DECOMMISSIONED'
    assert list((value.root / 'proc').iterdir()) == []
    assert all((value.paths['install'] / name / '.credentials').is_file()
               for name in ['runner', 'general-runner'])


CHAIN_DAMAGE = ['missing-chain', 'missing-helper', 'missing-listener', 'duplicate-helper',
                'duplicate-listener', 'duplicate-branch', 'extra-protected', 'extra-root',
                'extra-foreign', 'extra-root-child-cgroup', 'extra-foreign-child-cgroup',
                'extra-missing-status']


def damage_idle_chain(value, process, damage, monkeypatch):
    helper = process.parent / str(int(process.name) - 1)
    if damage in ['missing-chain', 'missing-helper', 'missing-listener']:
        if damage != 'missing-listener':
            shutil.rmtree(helper)
        if damage != 'missing-helper':
            shutil.rmtree(process)
        return

    def duplicate(source, pid):
        extra = source.parent / pid
        shutil.copytree(source, extra, symlinks=True)
        if os.getuid() == 0:
            os.chown(extra, source.stat().st_uid, source.stat().st_gid)
        return extra

    extra = duplicate(helper if damage in ['duplicate-helper', 'duplicate-branch'] else process, '999')
    if damage == 'duplicate-branch':
        branch = duplicate(process, '998')
        status = branch / 'status'
        status.write_text(status.read_text().replace('PPid:\t' + helper.name, 'PPid:\t999'))
    if damage.startswith('duplicate-'):
        return
    (extra / 'exe').unlink()
    (extra / 'exe').symlink_to('/usr/bin/sleep')
    (extra / 'cmdline').write_bytes(b'/usr/bin/sleep\0infinity\0')
    if 'child-cgroup' in damage:
        cgroup = extra / 'cgroup'
        cgroup.write_text(cgroup.read_text().strip() + '/child\n')
    if damage == 'extra-missing-status':
        (extra / 'status').unlink()
    if 'root' in damage or 'foreign' in damage:
        uid = 0 if 'root' in damage else 65533
        (extra / 'status').write_text('Uid:\t' + '\t'.join([str(uid)] * 4) + '\nPPid:\t1\n')
        if os.getuid() == 0:
            os.chown(extra, uid, uid)
        else:
            original_stat = Path.stat
            def foreign_stat(path, *args, **kwargs):
                result = original_stat(path, *args, **kwargs)
                if path == extra:
                    fields = list(result)
                    fields[4] = uid
                    return os.stat_result(fields)
                return result
            monkeypatch.setattr(Path, 'stat', foreign_stat)


@pytest.mark.parametrize('general', [False, True])
@pytest.mark.parametrize('damage', CHAIN_DAMAGE)
@pytest.mark.parametrize('under_lock', [False, True])
@pytest.mark.parametrize('cgroup_version', [1, 2])
def test_inexact_active_chain_blocks_before_any_retirement(installation, general, damage, under_lock,
                                                          cgroup_version, monkeypatch):
    value = installation
    # Keep both units active so an intact chain cannot hide an inexact peer.
    process = idle_listener(value, general=general, cgroup_version=cgroup_version)
    idle_listener(value, general=not general)
    mutated = False
    def mutate():
        nonlocal mutated
        assert not value.paths['journal'].exists()
        assert not value.paths['operation'].exists()
        assert not any(operation in ['stop', 'disable'] for operation, _ in value.systemd.calls)
        damage_idle_chain(value, process, damage, monkeypatch)
        mutated = True
    if under_lock:
        original_lock = reinstall.operation_lock
        @contextmanager
        def change_after_lock(*args, **kwargs):
            with original_lock(*args, **kwargs):
                # Prove the mutation happens after acquisition, not before the
                # initial observation or before entering the operation lock.
                with value.paths['lock'].open('r') as contender:
                    with pytest.raises(BlockingIOError):
                        fcntl.flock(contender, fcntl.LOCK_EX | fcntl.LOCK_NB)
                mutate()
                yield
        monkeypatch.setattr(reinstall, 'operation_lock', change_after_lock)
    else:
        mutate()
    with pytest.raises(ValueError, match='WORKERS_NOT_QUIESCENT'):
        run(value)
    assert mutated
    assert not value.paths['journal'].exists()
    assert not value.paths['operation'].exists()
    assert not any(operation in ['stop', 'disable'] for operation, _ in value.systemd.calls)
    assert (value.paths['install'] / 'current').is_symlink()
    assert all((value.paths['install'] / name / '.credentials').is_file()
               for name in ['runner', 'general-runner'])


@pytest.mark.parametrize('damage', ['worker', 'codex', 'unknown', 'cgroup', 'parent', 'arguments',
                                  'cwd', 'uid', 'missing', 'deleted', 'zombie', 'root-owned-proc'])
def test_real_or_ambiguous_execution_blocks_before_reservation(installation, damage, monkeypatch):
    value = installation
    process = idle_listener(value)
    if damage in ['worker', 'codex', 'unknown', 'deleted']:
        (process / 'exe').unlink()
        (process / 'exe').symlink_to({'worker': '/opt/codex-relay/runner/bin/Runner.Worker',
            'codex': '/opt/codex-relay/codex-runtime/codex', 'unknown': '/usr/bin/node',
            'deleted': '/opt/codex-relay/runner/bin/Runner.Listener (deleted)'}[damage])
    elif damage == 'cgroup':
        (process / 'cgroup').write_text('0::/user.slice/foreign\n')
    elif damage in ['parent', 'uid']:
        status = process / 'status'
        text = status.read_text()
        status.write_text(text.replace('PPid:\t43', 'PPid:\t99') if damage == 'parent' else text.replace('Uid:', 'Other:'))
    elif damage == 'arguments':
        (process / 'cmdline').write_bytes(b'./bin/Runner.Listener\0run\0--unknown\0')
    elif damage == 'cwd':
        (process / 'cwd').unlink()
        (process / 'cwd').symlink_to('/tmp/foreign')
    elif damage == 'root-owned-proc':
        original_stat = Path.stat
        def stat_process(path, *args, **kwargs):
            result = original_stat(path, *args, **kwargs)
            if path == process:
                fields = list(result)
                fields[4] = 0
                return os.stat_result(fields)
            return result
        monkeypatch.setattr(Path, 'stat', stat_process)
    elif damage == 'missing':
        (process / 'cmdline').unlink()
    else:
        (process / 'stat').write_text((process / 'stat').read_text().replace(' S ', ' Z '))
    with pytest.raises(ValueError, match='WORKERS_NOT_QUIESCENT'):
        run(value)
    assert not value.paths['journal'].exists()
    assert not any(operation == 'stop' for operation, _ in value.systemd.calls)


def test_post_stop_surviving_listener_preserves_reservation_and_runtime(installation):
    value = installation
    idle_listener(value)
    value.systemd.keep_processes = True
    with pytest.raises(ValueError, match='WORKERS_NOT_QUIESCENT'):
        run(value)
    assert json.loads(value.paths['journal'].read_text())['stage'] == 'RESERVED'
    assert value.paths['operation'].is_file()
    assert (value.paths['install'] / 'current').is_symlink()


def test_post_stop_service_child_blocks_even_with_unprotected_uid(installation):
    value = installation
    def add_child():
        child = value.root / 'proc/999'
        if child.exists():
            return
        child.mkdir()
        (child / 'status').write_text('Uid: 0 0 0 0\n')
        (child / 'cgroup').write_text('0::/system.slice/' + reinstall.unit_names(value.config)[2] + '/child\n')
    value.systemd.before_stop = add_child
    with pytest.raises(ValueError, match='WORKERS_NOT_QUIESCENT'):
        run(value)
    assert value.paths['operation'].is_file()
    assert (value.paths['install'] / 'current').is_symlink()


def test_retirement_preserves_registration_credentials_and_durable_records(installation):
    value = installation
    preserved = [value.paths['config'] / 'writer-private-key', value.paths['state'] / 'publication-v2.json']
    preserved += [value.paths['install'] / name / leaf for name in ['runner', 'general-runner']
                  for leaf in ['.runner', '.credentials', 'bin/Runner.Listener']]
    before = {path: snapshot(path) for path in preserved}
    result = run(value)
    assert result['state'] == 'DECOMMISSIONED'
    assert result['journalSha256'] == hashlib.sha256(value.paths['journal'].read_bytes()).hexdigest()
    assert reinstall.validate_remote_result(result, value.config, TARGET, value.report, 'decommission') == result
    assert not (value.paths['install'] / 'current').exists()
    assert {path: snapshot(path) for path in preserved} == before
    journal = json.loads(value.paths['journal'].read_text())
    archive = value.root / journal['archive'].lstrip('/')
    assert (archive / 'runtime/releases' / SOURCE / 'artifact-manifest.json').is_file()
    assert (archive / 'runtime/relay-writer-controller').read_text() == 'old managed wrapper\n'
    assert (archive / 'reviewer-activation-authorized').read_text() == 'authorized\n'
    assert not (value.paths['config'] / 'reviewer-activation-authorized').exists()
    assert stat.S_IMODE(archive.stat().st_mode) == 0o700
    assert json.loads(value.paths['operation'].read_text()) == {
        'schemaVersion': '1', 'state': 'RECOVERY_REQUIRED', 'phase': 'apply', 'target_head': TARGET}


@pytest.mark.parametrize('change', ['consumer', 'deployment', 'blocker'])
def test_inventory_is_not_destruction_authority_when_intent_unproven(installation, change):
    value = installation
    if change == 'blocker':
        value.report['blockers'] = ['ambiguous-runner']
    else:
        value.report['configuration'][change] = 'different'
    with pytest.raises(ValueError, match='INVENTORY_NOT_PROVEN'):
        run(value)
    assert not value.paths['journal'].exists()
    assert (value.paths['install'] / 'current').is_symlink()
    assert not value.systemd.calls


def test_pre_current_snapshot_absence_uses_owner_config_with_visible_comparison_gap(installation):
    value = installation
    value.report['configuration']['deployment'] = 'unavailable'
    result = run(value)
    assert result['state'] == 'DECOMMISSIONED'
    assert json.loads(value.paths['journal'].read_text())['previousEnvironmentComparison'] == 'unavailable'


def test_new_unit_names_cannot_hide_old_namespace_services_without_snapshot(installation):
    value = installation
    value.report['configuration']['deployment'] = 'unavailable'
    value.config['environment']['instance'] = {'reviewerPort': 18787, 'publicationEnabled': False}
    with pytest.raises(ValueError, match='UNSUPPORTED_RUNTIME_UNIT'):
        run(value)
    assert not value.paths['journal'].exists()


@pytest.mark.parametrize('mode', [0o644, 0o664, 0o666])
def test_unknown_indirect_service_runtime_reference_blocks_retirement(installation, mode, capsys):
    value = installation
    unit = value.root / 'etc/systemd/system/owner-sidecar.service'
    unit.write_text('ExecStart=/usr/bin/node /opt/codex-relay/current/sidecar.mjs\n')
    unit.chmod(mode)
    with pytest.raises(ValueError, match='UNSUPPORTED_RUNTIME_UNIT'):
        run(value)
    assert not value.paths['journal'].exists()
    assert not value.paths['operation'].exists() and not value.systemd.calls
    assert not capsys.readouterr().err


@pytest.mark.parametrize('unit_root', ['etc/systemd/system', 'usr/lib/systemd/system',
                                      'lib/systemd/system'])
@pytest.mark.parametrize('binding', ['ExecStart=/opt/codex-relay/current/sidecar',
                                   'ExecStart=/usr/bin/node /opt/codex-relay/current/sidecar'])
def test_unknown_symlinked_runtime_service_blocks_before_mutation(installation, unit_root, binding):
    value = installation
    target = value.root / unit_root / 'vendor.service'
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(binding + '\n')
    link = value.root / 'etc/systemd/system/owner-sidecar.service'
    link.symlink_to('/' + str(target.relative_to(value.root)))
    with pytest.raises(ValueError, match='UNSUPPORTED_RUNTIME_UNIT'):
        run(value)
    assert not value.paths['journal'].exists()
    assert not value.systemd.calls


@pytest.mark.parametrize('usr_merge', [False, True])
def test_unrelated_symlink_chain_is_classified_without_retiring_it(installation, usr_merge):
    value = installation
    vendor = value.root / 'usr/lib/systemd/system'
    vendor.mkdir(parents=True)
    target = vendor / 'vendor.service'
    target.write_text('# /opt/codex-relay/comment\n; /opt/codex-relay/comment\nExecStart=/usr/bin/true\n')
    if usr_merge:
        (value.root / 'lib').symlink_to('usr/lib')
    alias = vendor / 'alias.service'
    alias.symlink_to('vendor.service')
    link = value.root / 'etc/systemd/system/owner-sidecar.service'
    link.symlink_to('/lib/systemd/system/alias.service' if usr_merge else '../../..//usr/lib/systemd/system/alias.service')
    result = run(value)
    assert result['state'] == 'DECOMMISSIONED'
    assert link.is_symlink() and target.exists()
    assert not any(name == link.name for _, name in value.systemd.calls)


@pytest.mark.parametrize('shape', ['dangling', 'outside', 'directory', 'fifo',
                                  'cycle', 'directory-link', 'writable-directory', 'hardlink',
                                  'wrong-link-owner'])
def test_unclassifiable_unknown_symlink_fails_closed_without_reading_target(installation, shape, monkeypatch):
    value = installation
    base = value.root / 'usr/lib/systemd/system'
    base.mkdir(parents=True)
    target = base / 'vendor.service'
    target.write_text('ExecStart=/opt/codex-relay/current/sidecar\n')
    link = value.root / 'etc/systemd/system/owner-sidecar.service'
    if shape == 'dangling':
        target.unlink()
    elif shape == 'outside':
        target = value.paths['config'] / 'writer-private-key'
    elif shape in ['directory', 'fifo']:
        target.unlink()
        target.mkdir() if shape == 'directory' else os.mkfifo(target)
    elif shape == 'cycle':
        target.unlink()
        target.symlink_to('vendor.service')
    elif shape == 'directory-link':
        alias = base / 'redirect'
        alias.symlink_to(base, target_is_directory=True)
        target = alias / 'vendor.service'
    elif shape == 'writable-directory':
        base.chmod(0o777)
    elif shape == 'hardlink':
        os.link(target, base / 'duplicate.service')
    link.symlink_to('/' + str(target.relative_to(value.root)))
    if shape == 'wrong-link-owner':
        original = Path.lstat
        invalid = link
        def lstat(path, *args, **kwargs):
            result = original(path, *args, **kwargs)
            if path == invalid:
                values = list(result)
                values[4] = os.getuid() + 1
                return os.stat_result(values)
            return result
        monkeypatch.setattr(Path, 'lstat', lstat)
    original_open = os.open
    def guarded_open(path, *args, **kwargs):
        assert Path(path) != target, 'unsafe target was opened'
        return original_open(path, *args, **kwargs)
    monkeypatch.setattr(os, 'open', guarded_open)
    with pytest.raises(ValueError, match='UNKNOWN_UNIT_UNCLASSIFIABLE;inspect-top-level-systemd-service-links'):
        run(value)
    assert not value.paths['journal'].exists()
    assert not value.systemd.calls


@pytest.mark.parametrize('mode', [0o664, 0o666])
@pytest.mark.parametrize('linked', [False, True])
def test_mutable_unrelated_foreign_unit_warns_and_is_preserved(installation, capsys, mode, linked):
    value = installation
    unit = value.root / 'etc/systemd/system/unrelated.service'
    target = unit
    if linked:
        target = value.root / 'usr/lib/systemd/system/vendor.service'
        target.parent.mkdir(parents=True)
        unit.symlink_to('/usr/lib/systemd/system/vendor.service')
    target.write_text('# /opt/codex-relay/comment\n; /opt/codex-relay/comment\nExecStart=/usr/bin/true\n')
    target.chmod(mode)
    before = snapshot(target)
    assert run(value)['state'] == 'DECOMMISSIONED'
    assert snapshot(target) == before
    assert not any(name == unit.name for _, name in value.systemd.calls)
    warning = capsys.readouterr().err
    assert warning.count('REINSTALL_FOREIGN_UNIT_WARNING;') == 1
    assert '/etc/systemd/system/unrelated.service' in warning
    assert '"mode": "' + format(mode, '04o') + '"' in warning
    assert '"uid": ' + str(target.stat().st_uid) in warning
    assert '"gid": ' + str(target.stat().st_gid) in warning
    assert 'review-unit-provenance-and-writers' in warning
    assert 'content-and-group-membership-can-change-after-inspection' in warning


def test_normal_foreign_read_atime_change_does_not_count_as_mutation(installation, capsys):
    value = installation
    unit = value.root / 'etc/systemd/system/unrelated.service'
    unit.write_text('ExecStart=/usr/bin/true\n')
    unit.chmod(0o644)
    os.utime(unit, ns=(1, unit.stat().st_mtime_ns))
    before = snapshot(unit)
    assert run(value)['state'] == 'DECOMMISSIONED'
    assert snapshot(unit) == before
    assert not capsys.readouterr().err


@pytest.mark.skipif(os.geteuid() != 0, reason='actual foreign ownership requires root')
@pytest.mark.parametrize('uid,gid,mode', [(65534, 65534, 0o644), (0, 65534, 0o664), (65534, 0, 0o664)])
@pytest.mark.parametrize('reference', [False, True])
def test_actual_foreign_owner_and_group_policy(installation, capsys, uid, gid, mode, reference):
    value = installation
    unit = value.root / 'etc/systemd/system/foreign-owner.service'
    unit.write_text('ExecStart=' + ('/opt/codex-relay/current/sidecar' if reference else '/usr/bin/true') + '\n')
    os.chown(unit, uid, gid)
    unit.chmod(mode)
    before = snapshot(unit)
    if reference:
        with pytest.raises(ValueError, match='REINSTALL_UNSUPPORTED_RUNTIME_UNIT'):
            run(value)
        assert not value.paths['journal'].exists() and not value.paths['operation'].exists()
        assert not value.systemd.calls
        assert not capsys.readouterr().err
    else:
        assert run(value)['state'] == 'DECOMMISSIONED'
        warning = capsys.readouterr().err
        assert '"uid": ' + str(uid) in warning and '"gid": ' + str(gid) in warning
        assert '"groupLookup":' in warning and '"groupWriters":' in warning
        if uid == 0 and gid == 65534:
            assert 65534 in json.loads(warning.split(';')[1])['groupWriters']
    assert snapshot(unit) == before


@pytest.mark.parametrize('group_case', ['owner-only', 'primary', 'supplementary', 'unavailable'])
def test_warning_analyzes_group_membership(installation, capsys, monkeypatch, group_case):
    value = installation
    unit = value.root / 'etc/systemd/system/group-writable.service'
    unit.write_text('ExecStart=/usr/bin/true\n')
    unit.chmod(0o664)
    uid, gid = unit.stat().st_uid, unit.stat().st_gid
    owner = SimpleNamespace(pw_name='owner', pw_uid=uid, pw_gid=gid)
    writer = SimpleNamespace(pw_name='writer', pw_uid=uid + 100, pw_gid=gid if group_case == 'primary' else gid + 1)
    if group_case == 'unavailable':
        def missing_group(_):
            raise KeyError('group unavailable')
        monkeypatch.setattr(reinstall.grp, 'getgrgid', missing_group)
    else:
        monkeypatch.setattr(reinstall.grp, 'getgrgid', lambda _: SimpleNamespace(
            gr_mem=['writer'] if group_case == 'supplementary' else []))
    monkeypatch.setattr(reinstall.pwd, 'getpwall', lambda: [owner, writer])
    assert run(value)['state'] == 'DECOMMISSIONED'
    warning = json.loads(capsys.readouterr().err.split(';')[1])
    assert warning['groupWriters'] == ([writer.pw_uid] if group_case in ['primary', 'supplementary'] else [])
    assert warning['groupLookup'] == ('group-unavailable' if group_case == 'unavailable' else
                                     'listed-other-writers' if warning['groupWriters'] else 'no-other-listed-account')


@pytest.mark.parametrize('shape', ['oversized', 'encoding', 'unreadable', 'changed-before-open'])
def test_uninspectable_regular_foreign_unit_fails_before_reservation(installation, monkeypatch, shape):
    value = installation
    unit = value.root / 'etc/systemd/system/uninspectable.service'
    unit.write_bytes(b'ExecStart=/usr/bin/true\n')
    if shape == 'oversized':
        unit.write_bytes(b'#' * (1024 * 1024 + 1))
    elif shape == 'encoding':
        unit.write_bytes(b'\xff')
    else:
        original = os.open
        def altered_open(path, *args, **kwargs):
            if Path(path) == unit:
                if shape == 'unreadable':
                    raise PermissionError('synthetic inaccessible unit')
                unit.write_text('ExecStart=/opt/codex-relay/current/sidecar\n')
            return original(path, *args, **kwargs)
        monkeypatch.setattr(os, 'open', altered_open)
    with pytest.raises(ValueError, match='UNKNOWN_UNIT_UNCLASSIFIABLE;inspect-top-level-systemd-service-links'):
        run(value)
    assert not value.paths['journal'].exists() and not value.paths['operation'].exists()
    assert not value.systemd.calls


def test_foreign_reference_added_under_operation_lock_blocks_reservation(installation, monkeypatch):
    value = installation
    unit = value.root / 'etc/systemd/system/mutable.service'
    unit.write_text('ExecStart=/usr/bin/true\n')
    unit.chmod(0o664)
    original = reinstall.operation_lock
    @contextmanager
    def change_after_lock(*args):
        with original(*args):
            unit.write_text('ExecStart=/opt/codex-relay/current/sidecar\n')
            yield
    monkeypatch.setattr(reinstall, 'operation_lock', change_after_lock)
    with pytest.raises(ValueError, match='REINSTALL_UNSUPPORTED_RUNTIME_UNIT'):
        run(value)
    assert not value.paths['journal'].exists() and not value.paths['operation'].exists()
    assert all(action in ['show', 'list-units'] for action, _ in value.systemd.calls)


@pytest.mark.skipif(os.geteuid() != 0, reason='synthetic device identity requires root')
def test_unknown_mask_is_classified_without_opening_device(installation, monkeypatch):
    value = installation
    device = value.root / 'dev/null'
    device.parent.mkdir()
    os.mknod(device, stat.S_IFCHR | 0o666, os.makedev(1, 3))
    link = value.root / 'etc/systemd/system/owner-mask.service'
    link.symlink_to('/dev/null')
    original_open = os.open
    def guarded_open(path, *args, **kwargs):
        assert Path(path) != device, 'mask device was opened'
        return original_open(path, *args, **kwargs)
    monkeypatch.setattr(os, 'open', guarded_open)
    assert run(value)['state'] == 'DECOMMISSIONED'
    assert link.is_symlink()


def test_missing_snapshot_never_admits_mismatched_source_identity(installation):
    value = installation
    value.report['configuration']['deployment'] = 'unavailable'
    identity = value.paths['install'] / 'releases' / SOURCE / 'reviewed-source/.relay-source.json'
    identity.write_text(json.dumps({'revision': TARGET, 'tree': 'c' * 40}))
    with pytest.raises(ValueError, match='INSTALLED_IDENTITY_UNPROVEN'):
        run(value)
    assert not value.paths['journal'].exists()


def test_existing_operation_or_journal_is_never_reset(installation):
    value = installation
    for path in [value.paths['operation'], value.paths['journal']]:
        path.write_text('unknown prior mutation\n')
        with pytest.raises(ValueError, match='RECOVERY_REQUIRED'):
            run(value)
        assert path.read_text() == 'unknown prior mutation\n'
        path.unlink()


def test_active_runner_blocks_before_any_mutation(installation):
    value = installation
    value.systemd.units[reinstall.unit_names(value.config)[3]] = 'active'
    with pytest.raises(ValueError, match='WORKERS_NOT_QUIESCENT'):
        run(value)
    assert not value.paths['journal'].exists()
    assert not any(operation == 'stop' for operation, _ in value.systemd.calls)


def test_surviving_worker_process_blocks_before_mutation(installation):
    value = installation
    process = value.root / 'proc/123'
    process.mkdir()
    if os.getuid() == 0:
        os.chown(process, 65534, 65534)
    with pytest.raises(ValueError, match='WORKERS_NOT_QUIESCENT'):
        run(value)
    assert not value.paths['journal'].exists()


def test_service_stop_failure_retains_durable_reservation_and_cannot_replay(installation):
    value = installation
    value.systemd.fail_stop = True
    with pytest.raises(ValueError, match='SERVICE_TRANSITION_FAILED'):
        run(value)
    assert value.paths['operation'].is_file()
    assert json.loads(value.paths['journal'].read_text())['stage'] == 'RESERVED'
    assert json.loads(value.paths['journal'].read_text())['serviceTransition'] == {
        'unit': reinstall.unit_names(value.config)[0], 'action': 'stop'}
    assert (value.paths['install'] / 'current').is_symlink()
    with pytest.raises(ValueError, match='RECOVERY_REQUIRED'):
        run(value)


def test_interruption_after_runtime_retirement_retains_all_bytes(installation, monkeypatch):
    value = installation
    original = reinstall.os.rename

    def interrupt(source, target):
        if source.name == 'runner':
            raise OSError('synthetic interrupt before runner restore')
        return original(source, target)

    monkeypatch.setattr(reinstall.os, 'rename', interrupt)
    with pytest.raises(OSError, match='synthetic interrupt'):
        run(value)
    journal = json.loads(value.paths['journal'].read_text())
    assert journal['stage'] == 'RUNTIME_RETIRED'
    archive = value.root / journal['archive'].lstrip('/')
    assert (archive / 'runtime/runner/.credentials').is_file()
    assert value.paths['operation'].is_file()
    with pytest.raises(ValueError, match='RECOVERY_REQUIRED'):
        run(value)


def test_busy_production_lock_prevents_reservation(installation):
    value = installation
    with value.paths['lock'].open('w') as lock:
        value.paths['lock'].chmod(0o600)
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with pytest.raises(ValueError, match='OPERATION_BUSY'):
            run(value)
    assert not value.paths['journal'].exists()


def test_protected_inputs_under_retired_runtime_are_rejected(installation):
    value = installation
    value.config['consumer']['paths']['credentialKeyFile'] = '/opt/codex-relay/private/key'
    with pytest.raises(ValueError, match='PROTECTED_STATE_OVERLAPS_RUNTIME'):
        run(value)
    assert not value.paths['journal'].exists()


def test_foreign_or_symlinked_unit_cannot_be_stopped(installation):
    value = installation
    unit = value.root / 'etc/systemd/system' / reinstall.unit_names(value.config)[2]
    unit.write_text('ExecStart=/opt/other/current/service\n')
    with pytest.raises(ValueError, match='UNIT_IDENTITY_UNPROVEN'):
        run(value)
    assert not value.paths['journal'].exists()
    unit.unlink()
    unit.symlink_to(value.paths['config'] / 'writer-private-key')
    with pytest.raises(ValueError, match='UNSAFE_PATH'):
        run(value)


def test_complete_needs_exact_fresh_install_and_cleared_operation(installation):
    value = installation
    run(value)
    with pytest.raises(ValueError, match='OPERATION_STILL_PENDING'):
        reinstall.complete(value.config, TARGET, root=value.root, owner_uid=os.getuid())
    value.paths['operation'].unlink()
    with pytest.raises(ValueError, match='FINAL_IDENTITY_UNPROVEN'):
        reinstall.complete(value.config, TARGET, root=value.root, owner_uid=os.getuid())
    release = value.paths['install'] / 'releases' / TARGET
    release.mkdir(parents=True)
    (release / 'artifact-manifest.json').write_text(json.dumps({key: TARGET for key in [
        'commit', 'installedRevision', 'resolvedRevision']}))
    (value.paths['install'] / 'current').symlink_to(release)
    result = reinstall.complete(value.config, TARGET, root=value.root, owner_uid=os.getuid())
    assert result['state'] == 'COMPLETE'
    assert not value.paths['journal'].exists()
    archive = value.root / result['archive'].lstrip('/')
    assert json.loads((archive / 'decommission.json').read_text())['stage'] == 'COMPLETE'


def test_retired_tree_is_admitted_as_fresh_by_existing_apply_gate(installation):
    value = installation
    idle_listener(value)
    run(value)
    spec = importlib.util.spec_from_file_location('reinstall_upgrade_gate',
             ROOT / 'deploy/ansible/scripts/verify_upgrade.py')
    upgrade = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(upgrade)
    assert upgrade.verify_apply(value.paths['install'], TARGET,
                                owner_uid=os.getuid(), boundary=value.root) == 'none'
    assert (value.paths['install'] / 'runner/.credentials').is_file()


@pytest.mark.skipif(os.geteuid() != 0 or not shutil.which('ansible-playbook'),
                    reason='root native Ansible required for protected operation-record composition')
def test_actual_operation_inspection_and_begin_accept_reinstall_reservation(installation):
    value = installation
    idle_listener(value)
    retired = run(value)
    before = snapshot(value.paths['operation'])
    variables = {
        'relay_deployment_profile': 'production',
        'relay_production_operation_phase': 'apply',
        'relay_production_operation_target_head': TARGET,
        'relay_production_operation_record_path': str(value.paths['operation']),
        'relay_production_operation_lock_path': str(value.paths['lock']),
        'relay_production_operation_schema_version': '1',
        'relay_local_apply_source': 'installed',
        'relay_installed_config_recovery_authorized': True,
        'relay_installed_config_reconcile': False,
        'relay_clean_reinstall_journal_sha256': retired['journalSha256'],
        'relay_installed_deployment_config': json.dumps(value.config),
        'relay_state_root': str(value.paths['state']),
    }
    tasks = [
        {'ansible.builtin.include_tasks': str(ROOT / 'deploy/ansible/tasks/production-operation-state.yml')},
        {'ansible.builtin.include_tasks': str(ROOT / 'deploy/ansible/tasks/production-operation-state-begin.yml')},
        {'ansible.builtin.assert': {'that': [
            'relay_production_operation_recovery_matching | bool',
            "relay_production_operation_active_phase == 'apply'",
            "relay_production_operation_active_head == '" + TARGET + "'",
        ]}},
    ]
    playbook = value.root / 'reinstall-apply-operation.yml'
    playbook.write_text(yaml.safe_dump([{'hosts': 'localhost', 'connection': 'local',
                         'gather_facts': False, 'vars': variables, 'tasks': tasks}]))
    result = subprocess.run(['ansible-playbook', '-i', 'localhost,', '-c', 'local', str(playbook)],
                            cwd=ROOT / 'deploy/ansible', capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
    assert snapshot(value.paths['operation']) == before
    assert (value.paths['install'] / 'runner/.credentials').is_file()


def test_unknown_runtime_contents_are_retained_and_block_retirement(installation):
    value = installation
    unknown = value.paths['install'] / 'owner-state'
    unknown.mkdir()
    with pytest.raises(ValueError, match='UNSUPPORTED_RUNTIME_ENTRY'):
        run(value)
    assert unknown.is_dir()
    assert not value.paths['journal'].exists()


@pytest.mark.parametrize('field,replacement', [
    ('sourceRevision', 'c' * 40), ('targetRevision', SOURCE), ('journalSha256', 'A' * 64),
    ('journalSha256', ''), ('recoveryPath', '/var/lib/other-clean-reinstall.json'),
])
def test_transport_result_cannot_substitute_another_retirement(installation, field, replacement):
    value = installation
    result = run(value)
    result[field] = replacement
    with pytest.raises(ValueError, match='REMOTE_RESULT_INVALID'):
        reinstall.validate_remote_result(result, value.config, TARGET, value.report, 'decommission')


def test_transport_completion_must_bind_exact_installed_head_and_archive(installation):
    value = installation
    result = {'state': 'COMPLETE', 'installedRevision': TARGET,
              'archive': '/opt/.codex-relay-retired-' + SOURCE + '-' + TARGET}
    assert reinstall.validate_remote_result(result, value.config, TARGET, value.report, 'complete') == result
    for field, replacement in [('installedRevision', SOURCE), ('archive', '/opt/foreign')]:
        altered = {**result, field: replacement}
        with pytest.raises(ValueError, match='REMOTE_RESULT_INVALID'):
            reinstall.validate_remote_result(altered, value.config, TARGET, value.report, 'complete')


@pytest.mark.skipif(os.geteuid() != 0, reason='native root helper check')
def test_direct_credential_helper_refuses_pending_reinstall_before_creating_files(installation):
    value = installation
    value.paths['journal'].write_text('{"stage":"DECOMMISSIONED"}')
    template = ROOT / 'deploy/ansible/roles/relay_runtime/templates/relay-credential-provision.j2'
    helper = value.root / 'credential-helper.sh'
    helper.write_text(Environment().from_string(template.read_text()).render(
                      relay_state_root=str(value.paths['state']), relay_deployment_profile='production'))
    before = sorted(value.root.rglob('*'))
    result = subprocess.run(['/bin/sh', str(helper)], capture_output=True, text=True)
    assert result.returncode == 51
    assert 'CREDENTIAL_PROVISIONING_REINSTALL_RECOVERY_REQUIRED' in result.stdout
    assert sorted(value.root.rglob('*')) == before
