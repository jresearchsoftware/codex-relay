"""Execute the real public install primitive across injected cutover failures.

Transport/artifact work is bounded here; their root filesystem, real Node,
Ansible and package/build implementations have separate integration fixtures.
These tests ensure a failed prerequisite never falls through to old shutdown.
"""
import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import signal
import sys
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'deploy'))
import ansible_transport
import consumer_drift
from managed_pool import PoolError
import intent_install
import inventory
import install_preflight

spec = importlib.util.spec_from_file_location('preflight_order_backend', ROOT / 'deploy/relay-deploy.py')
backend = importlib.util.module_from_spec(spec)
spec.loader.exec_module(backend)
TARGET, OLD, CONSUMER = 'b' * 40, 'a' * 40, 'c' * 40


@pytest.fixture
def invocation(tmp_path, monkeypatch):
    previous_umask = os.umask(0o022)
    os.umask(previous_umask)
    config = json.loads((ROOT / 'deploy/example.json').read_text())
    config['target']['connection'] = 'local'
    config['environment']['localApply'] = {'source': 'git', 'repository': 'example-org/deployment',
                                          'configPath': 'prod/relay.json'}
    path = tmp_path / 'desired.json'
    path.write_text(json.dumps(config))
    monkeypatch.setattr(sys, 'argv', ['relay-deploy', '--config', str(path), '--phase', 'upgrade',
        '--authorize-upgrade', '--resolved-revision', TARGET, '--consumer-root', str(tmp_path),
        '--log-root', str(tmp_path / 'logs'), '--connection', 'local'])
    args = backend.arguments()
    args.intent_install, args.intent_expected_installed_revision = True, OLD
    args.git_intent = {'product_repository': 'example/codex-relay', 'product_sha': TARGET,
        'config_repository': 'example-org/deployment', 'config_path': 'prod/relay.json',
        'config_sha': 'd' * 40, 'config_blob_sha': 'e' * 40,
        'config_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
        'source_policy': 'accepted-main', 'workflow_run_id': 7, 'action': 'apply'}
    guard = SimpleNamespace(poll=lambda: None)
    args._intent_host_guard, args._intent_pool_guard = guard, guard
    events, records = [], [{'runId': 7, 'terminal': True}]
    gate = {'phase': 'open', 'operation': None}
    state = {'failure': None, 'stage_calls': 0, 'preparation': None, 'consumer_change': False, 'installed': OLD,
             'reviewer_active': False, 'reviewer_marker': None}
    identity = {'revision': TARGET, 'tree': 'f' * 40}
    monkeypatch.setattr(backend, 'source_identity', lambda _: identity)
    monkeypatch.setattr(backend, 'clean_git', lambda _: CONSUMER)
    import managed_pool_transport
    def pool_preflight(*_args, **_kwargs):
        events.append('pool-preflight')
        if _kwargs.get('check_admissions'):
            prepared = state['preparation']
            assert _kwargs.get('maintenance_reader') == (prepared.stage, prepared.desired_digest)
        if state['failure'] == 'pool-preflight-unresolved' and _kwargs.get('check_admissions'):
            raise PoolError('MANAGED_POOL_MAINTENANCE_ADMISSION_UNRESOLVED')
        if state['failure'] == 'pool-preflight':
            raise RuntimeError('INSTALL_PREFLIGHT_INJECTED_POOL_PREFLIGHT')
        if state['failure'] == 'pool-preflight-changed' and events.count('pool-preflight') == 2:
            return 'MANAGED_POOL_PREFLIGHT=CHANGED'
        return 'MANAGED_POOL_PREFLIGHT=PASS'
    monkeypatch.setattr(managed_pool_transport, 'preflight_pool', pool_preflight)
    monkeypatch.setattr(managed_pool_transport, 'reconcile_pool',
                        lambda *_args, **_kwargs: 'MANAGED_POOL_RESULT={"capacity":1}')

    # The controller's invocation lock is private to this synthetic fixture,
    # including when the same suite is exercised by root and an ordinary UID.
    monkeypatch.setattr(backend.tempfile, 'gettempdir', lambda: str(tmp_path))
    monkeypatch.setattr(ansible_transport, 'qualify_target', lambda *_: None)
    monkeypatch.setattr(consumer_drift, 'prepare', lambda *_, **_options: {'status': 'unchanged'})
    monkeypatch.setattr(inventory, 'remote_inventory', lambda *_args, **_kwargs:
        {'blockers': [], 'installed': {'status': 'present', 'revision': state['installed']}
         if state['installed'] is not None else {'status': 'missing'}})
    monkeypatch.setattr(backend, 'git', lambda _root, *argv: Path(argv[2].removeprefix('--output=')).write_bytes(b'archive')
                        if argv[0] == 'archive' else '')

    def injected(name):
        events.append(name)
        if state.get('interrupt') == name:
            signal.raise_signal(signal.SIGINT)
        if state['failure'] == name:
            raise RuntimeError('INSTALL_PREFLIGHT_INJECTED_' + name.upper().replace('-', '_'))

    def target_call(_target, _key, argv, **_options):
        if argv[0] == '/usr/bin/systemctl':
            assert argv[1] == 'show' and argv[-1] == '--value'
            if argv[-2] == '--property=LoadState':
                assert argv[2].endswith('.socket')
                injected('reviewer-socket')
                return SimpleNamespace(returncode=0, stdout=state.get('reviewer_socket', 'not-found'))
            if argv[-2] == '--property=MainPID':
                injected('reviewer-legacy-pid')
                return SimpleNamespace(returncode=0, stdout='10\n')
            assert argv[-2] == '--property=ActiveState'
            injected('reviewer-state')
            return SimpleNamespace(returncode=0, stdout='active\n' if state['reviewer_active'] else 'inactive\n')
        if argv[0] == '/usr/bin/test':
            if argv[1] == '-x':
                assert argv[-1].endswith('/relay-reviewer-maintenance')
                return SimpleNamespace(returncode=1 if state.get('reviewer_legacy') else 0)
            assert argv[1:3] == ['-e', '/etc/codex-relay/reviewer-maintenance.json']
            assert argv[3:] == ['-o', '-L', argv[2]]
            injected('reviewer-marker-probe')
            return SimpleNamespace(returncode=0 if state['reviewer_marker'] else 1)
        assert argv[0].endswith('/relay-reviewer-maintenance')
        action = argv[1]
        if action in ['pause-writer', 'resume']:
            assert argv[2:] == ['--operation', state['preparation'].operation]
        if action == 'pause-writer':
            state['reviewer_marker'] = argv[3]
        if action == 'wait':
            assert state['reviewer_marker'] == state['preparation'].operation
        injected('reviewer-' + action)
        if action == 'resume':
            assert state['reviewer_marker'] == argv[3]
            state['reviewer_marker'] = None
        pid = state.get('reviewer_ready_pid', 10) if action == 'ready' else 10
        status = {'pid': pid, 'ready': True, 'operation': state['reviewer_marker'],
                  'writerAccepting': state['reviewer_marker'] is None}
        return SimpleNamespace(returncode=0, stdout=json.dumps(status))

    def maintain_pool(_target, _key, _config, operation, action, _guard, **_options):
        assert operation == state['preparation'].operation
        if action in ('pause', 'drain'):
            prepared = state['preparation']
            assert _options.get('maintenance_reader') == (prepared.stage, prepared.desired_digest)
        if action == 'pause' and state['failure'] == 'pool-intake-unresolved':
            events.append('pool-pause')
            raise PoolError('MANAGED_POOL_MAINTENANCE_ADMISSION_UNRESOLVED')
        injected('pool-' + action)
        return dict.fromkeys(['paused', 'stopped', 'preserved', 'ready', 'busy'], [])

    monkeypatch.setattr(backend, 'run_target', target_call)
    monkeypatch.setattr(managed_pool_transport, 'maintain_pool', maintain_pool)

    class Preparation:
        def __init__(self, _target, _key, _values, _identity, operation, **_options):
            self.operation = operation
            self.reinstall = _options.get('reinstall', False)
            self.stage = '/opt/fixture/releases/.stage-' + operation
            self.source = self.stage + '/release/reviewed-source'
            self.lease_path = self.stage + '/writer-lock.json'
            self.desired_digest = '2' * 64
            self.initial, self.holder, self.captured, self.cutover_started = None, None, False, False
            self.predispatch_bridge_attempted = False
            self.retained_proof = None
            state['preparation'] = self
        def create(self):
            injected('create')
            root = state.get('inventory_root')
            if root is not None and not self.reinstall:
                releases = root / 'opt/codex-relay/releases'
                releases.mkdir(parents=True, exist_ok=True)
                releases.chmod(0o755)
                releases.parent.chmod(0o755)
                stage = releases / ('.stage-' + self.operation)
                stage.mkdir(mode=0o700)
                stage.chmod(0o700)
        def desired(self): injected('desired')
        def prepare_source_reuse(self, *_args):
            injected('source-reuse')
            self.source_reuse = True
            return True
        def promote_source_reuse(self, *_args):
            injected('source-promote')
            assert self.cutover_started and self.captured and self.holder is not None
            state['installed'] = TARGET
            return {'status': 'SOURCE_UPGRADE_READY', 'revision': TARGET,
                    'consumerRevision': CONSUMER, 'previousRevision': OLD}
        def consumer(self, **_options):
            injected('history')
            self.initial = {'baselineDigest': '1' * 64, 'consumerChange': state['consumer_change'],
                            'consumerRestoreRequired': False}
        def host(self, **_options): injected('host')
        def capture(self): self.captured = True; injected('capture')
        def verify_stage(self): injected('seal')
        def drain_staged(self):
            injected('drain')
            gate['phase'] = 'drained'
            return {'drained': True}
        def execute(self, argv, **_options):
            if 'drain-check' in argv:
                injected('drain-check')
                assert self.holder is not None and gate['phase'] == 'drained'
                return {'drained': state['failure'] != 'drain-changed'}
            assert 'phase' in argv and argv[-1] == 'applying'
            events.append('phase:applying')
            gate['phase'] = 'applying'
            return copy.deepcopy(gate)
        def lock_writer(self):
            injected('writer-lock')
            self.holder = guard
        def final(self, **_options):
            injected('final')
            if state['failure'] == 'config-drift':
                path.write_text('{}')
            if state['failure'] == 'manual-during-drain':
                records.append({'runId': 8, 'manual': True})
            if state['failure'] == 'controller-during-drain':
                records.append({'runId': 8, 'controllerActive': True})
                raise RuntimeError('INSTALL_PREFLIGHT_CONSUMER_ACTIVITY_UNPROVEN')
        def admission_prefix(self): return ['verified-private-admission']
        def after_retirement(self): injected('after-retirement')
        def release_writer(self):
            if self.holder is not None:
                events.append('writer-release')
                self.holder = None
        def abort(self):
            assert self.captured and not self.cutover_started
            events.append('abort')
            gate.update(phase='open', operation=None)
            return {'status': 'old-open-restored'}

    monkeypatch.setattr(install_preflight, 'PreparedInstall', Preparation)

    def admission(_target, _key, _namespace, command, *options):
        events.append(command + (':' + options[options.index('--phase') + 1] if '--phase' in options else ''))
        if '--operation' in options:
            operation = options[options.index('--operation') + 1]
            assert operation == state['preparation'].operation
        if command == 'quiesce':
            assert gate['phase'] == 'open'
            gate.update(phase='quiesced', operation=operation)
        elif command == 'drain':
            if state['failure'] == 'drain':
                raise RuntimeError('INJECTED_DRAIN_UNPROVEN')
            gate['phase'] = 'drained'
        elif command == 'phase': gate['phase'] = options[options.index('--phase') + 1]
        elif command == 'resume': gate.update(phase='open', operation=None)
        return copy.deepcopy(gate)

    def prepare_target(*_args):
        injected('prepare-target')
        return False

    def run_backend(argv, _cwd, _env, log, _guard=None, _extra=None):
        name = Path(argv[3]).name
        if name == 'relay-intent-stage.yml':
            state['stage_calls'] += 1
            event = 'source-stage' if state['stage_calls'] == 1 else 'build-stage'
            injected(event)
        elif name == 'relay-intent-preflight.yml': injected('compatibility')
        elif name == 'relay-intent-prerequisites.yml': injected('prerequisites')
        elif name == 'relay-intent-apt-preflight.yml': injected('apt-preflight')
        else:
            assert name == 'site.yml'
            installed_values = next(iter(json.loads(Path(argv[2]).read_text())['all']['children']['relay']['hosts'].values()))
            if '--check' in argv:
                assert not any(key.startswith('relay_intent_stage') or key == 'relay_intent_writer_lock_lease'
                               for key in installed_values)
            if '--check' not in argv:
                if state.get('reviewer_legacy'):
                    assert installed_values['relay_reviewer_legacy_pid'] == '10'
                injected('backend')
                assert state['preparation'].holder is not None or args.intent_expected_installed_revision == 'none'
                assert state['preparation'].cutover_started
                if state['failure'] == 'backend-return':
                    log.write('failed=1\n')
                    return 2
        log.write('localhost : ok=1 changed=0 unreachable=0 failed=0\n'
                  + f'PRODUCTION_APPLY_VALIDATED={TARGET}\nRELAY_INSTALLED_REVISION={TARGET};consumer={CONSUMER};previous={OLD}\n'
                  + f'RELAY_UPGRADE_ACTIVATION_VALIDATED={TARGET}\n')
        return 0

    monkeypatch.setattr(backend, 'remote_admission', admission)
    monkeypatch.setattr(backend, 'run_backend', run_backend)
    monkeypatch.setattr(intent_install, 'prepare_target', prepare_target)
    try:
        yield args, events, gate, state, records
    finally:
        os.umask(previous_umask)


@pytest.mark.parametrize('failure', ['create', 'source-stage', 'desired', 'history', 'compatibility', 'host', 'apt-preflight', 'capture', 'build-stage', 'seal'])
def test_known_prerequisite_failure_keeps_old_entrypoint_open(invocation, failure):
    args, events, gate, state, records = invocation
    state['failure'] = failure
    with pytest.raises(RuntimeError, match='INJECTED'):
        backend.run(args)
    assert gate == {'phase': 'open', 'operation': None}
    assert not {'quiesce', 'prepare-target', 'backend', 'phase:recovery-required'}.intersection(events)
    assert records == [{'runId': 7, 'terminal': True}]


@pytest.mark.parametrize('failure', ['final', 'config-drift', 'controller-during-drain', 'drain', 'drain-check',
                                     'drain-changed', 'pool-preflight-changed'])
def test_late_change_aborts_before_active_install_and_preserves_records(invocation, failure):
    args, events, gate, state, records = invocation
    state['failure'] = failure
    with pytest.raises((ValueError, RuntimeError)):
        backend.run(args)
    assert gate == {'phase': 'open', 'operation': None}
    assert 'abort' in events
    assert not {'prepare-target', 'backend', 'phase:recovery-required'}.intersection(events)
    assert records[0] == {'runId': 7, 'terminal': True}
    if failure == 'controller-during-drain':
        assert records[-1] == {'runId': 8, 'controllerActive': True}
    assert args._intent_mutation_started is False


def test_post_mutation_failure_retains_same_operation_and_forward_recovery(invocation):
    args, events, gate, state, records = invocation
    state['failure'] = 'backend-return'
    with pytest.raises(ValueError, match='apply-failed'):
        backend.run(args)
    assert gate['phase'] == 'recovery-required'
    assert gate['operation'] == state['preparation'].operation
    assert 'abort' not in events and 'resume' not in events
    assert events.index('writer-release') < events.index('phase:recovery-required')
    assert records == [{'runId': 7, 'terminal': True}]


@pytest.mark.parametrize('interrupt_at', ['final', 'backend'])
def test_sigint_after_quiesce_recovers_according_to_the_cutover_boundary(invocation, interrupt_at):
    args, events, gate, state, records = invocation
    state.update(interrupt=interrupt_at, reviewer_active=True)
    previous = signal.signal(signal.SIGINT, signal.default_int_handler)
    try:
        with pytest.raises(KeyboardInterrupt):
            backend.run(args)
    finally:
        signal.signal(signal.SIGINT, previous)

    assert events.index('quiesce') < events.index(interrupt_at)
    assert records == [{'runId': 7, 'terminal': True}]
    if interrupt_at == 'final':
        assert gate == {'phase': 'open', 'operation': None}
        assert state['installed'] == OLD and state['reviewer_marker'] is None
        assert events.index('abort') < events.index('reviewer-resume') < events.index('pool-resume')
        assert 'backend' not in events and 'phase:recovery-required' not in events
    else:
        assert gate['phase'] == 'recovery-required'
        assert gate['operation'] == state['reviewer_marker'] == state['preparation'].operation
        assert events.index('writer-release') < events.index('phase:recovery-required')
        assert 'abort' not in events and 'resume' not in events and 'pool-resume' not in events


def test_success_keeps_writer_mutex_through_first_active_effect(invocation):
    args, events, gate, state, _records = invocation
    backend.run(args)
    assert gate == {'phase': 'open', 'operation': None}
    assert events.index('build-stage') < events.index('quiesce')
    assert events.index('apt-preflight') < events.index('capture') < events.index('quiesce')
    assert events.index('drain') < events.index('writer-lock') < events.index('drain-check') < events.index('final')
    assert events.index('final') < events.index('prepare-target') < events.index('backend')
    assert events.index('backend') < events.index('writer-release') < events.index('phase:verified') < events.index('resume')
    assert 'abort' not in events


def test_native_source_batch_replaces_only_first_source_play(invocation, monkeypatch):
    import source_stage
    args, events, _gate, state, _records = invocation
    def prepare(_preparation, guard, pool_guard):
        assert guard.poll() is None and pool_guard.poll() is None
        state['stage_calls'] += 1
        events.append('native-source')
        return True
    monkeypatch.setattr(source_stage, 'prepare', prepare)
    backend.run(args)
    assert events.index('native-source') < events.index('history')
    assert 'desired' not in events
    assert 'source-stage' not in events and 'build-stage' in events


def test_native_source_submission_failure_keeps_old_open_without_play_fallback(invocation, monkeypatch):
    import source_stage
    args, events, gate, _state, _records = invocation
    def failure(*_args): raise RuntimeError('NATIVE_SOURCE_SUBMITTED_FAILURE')
    monkeypatch.setattr(source_stage, 'prepare', failure)
    with pytest.raises(RuntimeError, match='NATIVE_SOURCE_SUBMITTED_FAILURE'):
        backend.run(args)
    assert gate == {'phase': 'open', 'operation': None}
    assert not {'source-stage', 'build-stage', 'quiesce', 'backend'}.intersection(events)


def test_fresh_bootstrap_allows_only_its_prepared_stage_until_cutover(invocation, monkeypatch, tmp_path):
    args, _events, _gate, state, _records = invocation
    args.phase = 'bootstrap'
    args.authorize_upgrade = False
    args.authorize_bootstrap = True
    args.intent_expected_installed_revision = 'none'
    state['installed'] = None
    inventory_root = tmp_path / 'inventory-root'
    inventory_root.mkdir(mode=0o700)
    inventory_root.chmod(0o700)
    state['inventory_root'] = inventory_root
    config = json.loads((ROOT / 'deploy/example.json').read_text())
    user_ids = {name: (os.getuid(), os.getgid()) for name in [
        config['environment']['runner']['user'], config['environment']['generalRunner']['user'],
        config['consumer']['runtimeUser'], config['environment']['reviewerUser']]}
    calls = []

    def observe(_target, _key, selected_config, **options):
        calls.append(options.copy())
        return inventory.inspect(selected_config, root=inventory_root, owner_uid=os.getuid(),
            user_ids=user_ids, git_desired=options.get('git_desired', False),
            allowed_stage_operation=options.get('allowed_stage_operation'))

    monkeypatch.setattr(inventory, 'remote_inventory', observe)
    backend.run(args)

    operation = state['preparation'].operation
    assert [call.get('allowed_stage_operation') for call in calls] == [None, None, operation, operation]
    assert _events.count('pool-preflight') == 2
    assert _events.index('pool-preflight') < _events.index('create')
    assert all(call.get('git_desired') is True for call in calls)


def test_capable_installed_gate_receives_sealed_target_source_before_quiesce(invocation, monkeypatch):
    args, _events, gate, state, _records = invocation
    observe, admission = inventory.remote_inventory, backend.remote_admission
    def compatible_inventory(*arguments, **options):
        report = observe(*arguments, **options)
        report['installed']['deploymentContract'] = {'capabilities': ['predispatch-retention-v1']}
        return report
    observed = []
    def checked_drift(*_, target_source):
        assert target_source == state['preparation'].source
        observed.append('drift-check')
        return {'status': 'unchanged'}
    def checked_admission(target, key, namespace, command, *options):
        if command == 'quiesce':
            assert options[-2:] == ('--target-source', state['preparation'].source)
            observed.append(command)
        return admission(target, key, namespace, command, *options)
    monkeypatch.setattr(inventory, 'remote_inventory', compatible_inventory)
    monkeypatch.setattr(backend, 'remote_admission', checked_admission)
    monkeypatch.setattr(consumer_drift, 'prepare', checked_drift)
    backend.run(args)
    assert observed == ['drift-check', 'quiesce']
    assert gate['phase'] == 'open'


def test_staged_drain_uses_sealed_candidate_and_original_consumer():
    preparation = install_preflight.PreparedInstall(None, None, {
        'relay_install_root': '/opt/relay', 'relay_release_root': '/opt/relay/releases',
        'relay_namespace': 'relay', 'relay_consumer_config_path': '/etc/relay/consumer.json',
        'relay_github_repository': 'example/consumer',
    }, {'revision': TARGET}, '12345678-1234-4234-8234-123456789abc')
    preparation.captured, preparation.initial = True, {'baselineDigest': CONSUMER}
    calls = []
    preparation.verify_stage = lambda: calls.append('verify')
    def execute(argv, **options):
        calls.append((argv, options))
        return {'drained': True}
    preparation.execute = execute
    assert preparation.drain_staged()['drained'] is True
    assert calls[0] == 'verify'
    argv, options = calls[1]
    assert 'RELAY_CONSUMER_CONFIG=/etc/relay/consumer.json' in argv
    assert 'RELAY_REPOSITORY=example/consumer' in argv
    assert preparation.source + '/controller/src/admission-cli.mjs' in argv
    assert argv[-5:] == ['drain', '--operation', preparation.operation, '--timeout', '1800']
    assert options['timeout'] == 1860
    preparation.execute = lambda *_args, **_kwargs: {'drained': False}
    with pytest.raises(RuntimeError, match='STAGED_DRAIN_UNPROVEN'):
        preparation.drain_staged()


@pytest.mark.parametrize('failure', [None, 'compatibility', 'final', 'backend-return', 'receipt-finalize', 'reviewer-resume'])
def test_bounded_recovery_uses_current_controller_and_final_pair_before_resume(invocation, monkeypatch, failure):
    """Exercise the public primitive's composition; host adapters remain synthetic here."""
    import bounded_recovery
    args, events, gate, state, records = invocation
    operation = '12345678-1234-4234-8234-123456789abc'
    binding = {'operationId': operation, 'retainedTarget': OLD, 'installedRevision': OLD,
               'controllerRevision': TARGET, 'desiredRevision': TARGET, 'gitConfigReceipt': args.git_intent}
    original_proof = {'binding': binding, 'original': 'protected-original-evidence'}
    reserved = {**original_proof, 'state': 'reserved'}
    args.authorize_lifecycle_recovery, args.lifecycle_recovery_operation = True, operation
    args._intent_bounded_recovery, args._intent_bounded_recovery_proof = binding, original_proof
    state['failure'] = failure
    state['reviewer_marker'] = operation
    gate.update(phase='recovery-required', operation=operation, operationId=operation,
                target=OLD, active=[], unknown=[])
    monkeypatch.setattr(bounded_recovery, 'remote_probe', lambda *_args: original_proof)
    base = install_preflight.PreparedInstall
    class RecoveryPreparation(base):
        def lock_writer(self):
            assert self.holder is None
            super().lock_writer()
        def execute(self, argv, **_options):
            assert self.holder is not None and argv[0] == 'verified-private-admission'
            command, options = argv[1], argv[2:]
            events.append('controller:' + command)
            if command == 'recovery-target': gate['target'] = options[options.index('--target') + 1]
            if command == 'phase': gate['phase'] = options[options.index('--phase') + 1]
            return copy.deepcopy(gate)
        def bounded_recovery(self, _config, selected, proof, *, action='begin'):
            assert self.holder is not None and selected == binding
            events.append('receipt:' + action)
            if action == 'begin': assert proof == original_proof
            else: assert proof == reserved
            if action == 'finalize' and failure == 'receipt-finalize':
                raise RuntimeError('BOUNDED_RECOVERY_FINAL_INSTALLATION_UNPROVEN')
            return reserved
    monkeypatch.setattr(install_preflight, 'PreparedInstall', RecoveryPreparation)
    def readback(report, revision, receipt, **_options):
        assert revision == TARGET and receipt == binding['gitConfigReceipt']
        assert report['installed']['status'] == 'present'
        events.append('final-git-pair-readback')
    monkeypatch.setattr(intent_install, 'readback', readback)
    if failure:
        with pytest.raises((ValueError, RuntimeError)):
            backend.run(args)
        assert gate['phase'] == 'recovery-required' and 'resume' not in events
        assert state['reviewer_marker'] == operation
    else:
        backend.run(args)
        assert gate['phase'] == 'open'
        assert events.index('receipt:begin') < events.index('controller:recovery-target') < events.index('compatibility')
        assert events.index('receipt:revalidate') < events.index('controller:phase') < events.index('backend')
        assert events.index('backend') < events.index('final-git-pair-readback') < events.index('phase:verified')
        assert events.index('phase:verified') < events.index('receipt:finalize') < events.index('resume')
        assert events.index('receipt:finalize') < events.index('reviewer-ready') < events.index('reviewer-resume') < events.index('resume')
        assert state['reviewer_marker'] is None
    assert 'quiesce' not in events and 'abort' not in events
    assert 'reviewer-pause-writer' not in events
    assert state['preparation'].operation == operation and records == [{'runId': 7, 'terminal': True}]


@pytest.mark.parametrize('failure', [None, 'prerequisites', 'build-stage'])
def test_fresh_product_packages_precede_real_staging_without_fabricating_a_gate(invocation, failure):
    args, events, gate, state, records = invocation
    args.phase, args.authorize_upgrade, args.authorize_bootstrap = 'bootstrap', False, True
    args.intent_expected_installed_revision, state['installed'] = 'none', None
    args._intent_fresh_bootstrap = True
    state['failure'] = failure
    if failure:
        with pytest.raises(RuntimeError, match='INJECTED'):
            backend.run(args)
        assert 'backend' not in events
    else:
        backend.run(args)
        assert events.index('prerequisites') < events.index('source-stage') < events.index('build-stage') < events.index('backend')
    assert not {'quiesce', 'drain', 'abort', 'phase:recovery-required'}.intersection(events)
    assert args._intent_product_prerequisites is True
    assert records == [{'runId': 7, 'terminal': True}]


def test_unsupported_replacement_rebind_is_reported_before_old_retirement(invocation):
    args, events, gate, state, _records = invocation
    args.phase, args.authorize_upgrade, args.authorize_reinstall = 'reinstall', False, True
    state['consumer_change'] = True
    with pytest.raises(RuntimeError, match='REINSTALL_CONSUMER_REBIND_UNSUPPORTED') as failure:
        backend.run(args)
    assert 'original gate and history' in failure.value.next_action
    assert gate == {'phase': 'open', 'operation': None}
    assert not {'quiesce', 'prepare-target', 'backend', 'phase:recovery-required'}.intersection(events)


def test_same_consumer_replacement_releases_retirement_lock_and_checks_installed_state(invocation, monkeypatch):
    import clean_reinstall
    args, events, _gate, _state, _records = invocation
    args.phase, args.authorize_upgrade, args.authorize_reinstall = 'reinstall', False, True
    def retire(*_args, action, **_options):
        events.append(action)
        if action == 'decommission':
            assert events[-2] == 'writer-release'
        return {'journalSha256': '1' * 64}
    monkeypatch.setattr(clean_reinstall, 'remote_action', retire)
    backend.run(args)
    assert events.index('final') < events.index('decommission') < events.index('backend') < events.index('complete')
    assert events.count('writer-lock') == events.count('writer-release') == 2
    assert events.index('decommission') < events.index('after-retirement') < events.index('backend')


@pytest.mark.parametrize('consumer_change', [False, True])
def test_planned_pool_maintenance_stages_full_apply_before_pausing_intake(invocation, consumer_change):
    args, events, gate, state, records = invocation
    state['consumer_change'] = consumer_change
    backend.run(args)
    assert gate == {'phase': 'open', 'operation': None}
    assert records == [{'runId': 7, 'terminal': True}]
    assert {'source-reuse', 'source-promote'}.isdisjoint(events)
    checks = [index for index, name in enumerate(events) if name == 'pool-preflight']
    assert len(checks) == 2
    assert events.index('create') < events.index('history') < checks[0] < events.index('compatibility') < events.index('host')
    assert events.index('host') < events.index('build-stage') < events.index('seal') < events.index('reviewer-state')
    assert events.index('drain-check') < checks[1] < events.index('final') < events.index('backend')
    assert events.index('reviewer-state') < events.index('pool-pause') < events.index('pool-drain') < events.index('quiesce')
    assert events.index('phase:verified') < events.index('pool-restart') < events.index('resume') < events.index('pool-resume')


@pytest.mark.parametrize('boundary', ['preflight', 'intake'])
def test_unresolved_pool_admission_preserves_open_installation(invocation, capsys, boundary):
    args, events, gate, state, records = invocation
    state['failure'] = 'pool-' + boundary + '-unresolved'
    with pytest.raises(PoolError, match='MANAGED_POOL_MAINTENANCE_ADMISSION_UNRESOLVED'):
        backend.run(args)
    assert gate == {'phase': 'open', 'operation': None}
    assert records == [{'runId': 7, 'terminal': True}]
    assert not getattr(args, '_intent_mutation_started', False)
    assert args._intent_failure_stage == 'general-runner-' + boundary
    assert {'pool-drain', 'pool-restart', 'pool-resume', 'quiesce'}.isdisjoint(events)
    assert 'create' in events
    assert 'RELAY_POOL_RECOVERY_REQUIRED=' not in capsys.readouterr().out


@pytest.mark.parametrize(('failure', 'phase'), [('pool-pause', 'before-quiesce'),
                                                ('pool-resume', 'verified-admission-open')])
def test_pool_failure_reports_original_operation_and_preserves_verified_gate(invocation, capsys, failure, phase):
    args, events, gate, state, _records = invocation
    state['failure'] = failure
    with pytest.raises(RuntimeError, match='INSTALL_PREFLIGHT_INJECTED_POOL_'):
        backend.run(args)
    assert gate == {'phase': 'open', 'operation': None}
    assert 'phase:recovery-required' not in events
    assert ('quiesce' in events) is (failure == 'pool-resume')
    output = capsys.readouterr().out
    operation = state['preparation'].operation
    assert f'RELAY_POOL_RECOVERY_REQUIRED=operation={operation};phase={phase};' in output


@pytest.mark.parametrize('failure', ['reviewer-pause-writer', 'reviewer-wait'])
def test_failed_reviewer_pause_restores_submissions_before_quiesce(invocation, capsys, failure):
    args, events, gate, state, _records = invocation
    state.update(reviewer_active=True, failure=failure)
    with pytest.raises(RuntimeError, match='INSTALL_PREFLIGHT_INJECTED_REVIEWER_'):
        backend.run(args)
    assert gate == {'phase': 'open', 'operation': None}
    assert state['reviewer_marker'] is None
    assert events.index(failure) < events.index('reviewer-ready') < events.index('reviewer-resume')
    assert 'quiesce' not in events
    assert events.index('reviewer-resume') < events.index('pool-restart') < events.index('pool-resume')
    output = capsys.readouterr().out
    assert 'RELAY_REVIEWER_RECOVERY_REQUIRED=' not in output
    assert 'RELAY_POOL_RECOVERY_REQUIRED=' not in output


@pytest.mark.parametrize(('failure', 'phase'), [('reviewer-wait', 'before-quiesce'),
                                                ('final', 'old-admission-open')])
def test_reviewer_cleanup_retains_pause_if_old_process_changed(invocation, capsys, failure, phase):
    args, events, gate, state, _records = invocation
    state.update(reviewer_active=True, reviewer_ready_pid=11, failure=failure)
    with pytest.raises(RuntimeError, match='INJECTED'):
        backend.run(args)
    assert gate == {'phase': 'open', 'operation': None}
    operation = state['preparation'].operation
    assert state['reviewer_marker'] == operation
    assert {'reviewer-resume', 'phase:recovery-required'}.isdisjoint(events)
    assert ('abort' in events) is (failure == 'final')
    assert f'RELAY_REVIEWER_RECOVERY_REQUIRED=operation={operation};phase={phase};' in capsys.readouterr().out


def test_deferred_pool_failure_stops_fallback_before_host_staging_or_quiesce(invocation):
    args, events, gate, state, _records = invocation
    state['failure'] = 'pool-preflight'
    with pytest.raises(RuntimeError, match='INJECTED_POOL_PREFLIGHT'):
        backend.run(args)
    assert events.count('pool-preflight') == 1
    assert gate == {'phase': 'open', 'operation': None}
    assert not {'compatibility', 'host', 'apt-preflight', 'build-stage', 'pool-pause',
                'pool-drain', 'quiesce', 'backend'}.intersection(events)


def test_legacy_reviewer_admits_first_socket_migration_without_writer_pause(invocation):
    args, events, _gate, state, _records = invocation
    state.update(reviewer_active=True, reviewer_legacy=True)
    backend.run(args)
    assert events.index('reviewer-legacy-pid') < events.index('pool-pause') < events.index('backend')
    assert 'reviewer-pause-writer' not in events


def test_installed_socket_with_missing_control_is_not_legacy(invocation):
    args, events, _gate, state, _records = invocation
    state.update(reviewer_active=True, reviewer_legacy=True, reviewer_socket='loaded')
    with pytest.raises(ValueError, match='reviewer-legacy-identity-unproven'):
        backend.run(args)
    assert 'pool-pause' not in events


@pytest.mark.parametrize(('phase', 'recovery'), [('pause', 'rollback'), ('drain', 'rollback'), ('resume', 'resume')])
def test_reserved_pool_recovers_uncertain_labels_only_on_original_open_boundary(
        invocation, monkeypatch, capsys, phase, recovery):
    args, events, gate, state, _records = invocation
    config = json.loads(args.config.read_text())
    config['environment']['localApply']['poolReservation'] = 'same-run-v1'
    args.config.write_text(json.dumps(config))
    args.git_intent['config_sha256'] = hashlib.sha256(args.config.read_bytes()).hexdigest()
    args.native_reservation_attempt = 1
    monkeypatch.setattr(backend.os, 'geteuid', lambda: 0)

    def maintain_reserved_pool(_config, operation, action, _guard, _pool_guard, _source, workflow, token, **_options):
        assert operation == state['preparation'].operation and workflow['workflow_run_id'] == 7
        assert token == 'synthetic-native-token'
        event = 'pool-' + action
        events.append(event)
        if action == phase and events.count(event) == 1:
            raise RuntimeError('INJECTED_ORIGINAL_LABEL_ERROR')
        return dict.fromkeys(['paused', 'stopped', 'preserved', 'ready', 'busy'], [])

    import managed_pool_transport
    monkeypatch.setattr(managed_pool_transport, 'maintain_reserved_pool', maintain_reserved_pool)
    with pytest.raises(RuntimeError, match='INJECTED_ORIGINAL_LABEL_ERROR'):
        backend.run(args, reservation_token='synthetic-native-token')
    assert gate == {'phase': 'open', 'operation': None}
    failed = events.index('pool-' + phase)
    assert 'pool-' + recovery in events[failed + 1:]
    assert ('quiesce' in events) is (phase == 'resume')
    output = capsys.readouterr().out
    assert 'RELAY_POOL_RECOVERY_REQUIRED=' not in output
    if phase in ('pause', 'drain'):
        failed_phase = {'pause': 'intake-pause', 'drain': 'runner-drain'}[phase]
        assert re.search(rf'RELAY_APPLY_TIMING=operation={state["preparation"].operation};'
                         rf'phase={failed_phase};wall_ms=\d+;owner_run=7;outcome=failed$', output, re.MULTILINE)


@pytest.mark.parametrize('failed_handback', ['restart', 'resume'])
def test_closed_gate_abort_reports_retained_native_pool_after_handback_failure(
        invocation, monkeypatch, capsys, failed_handback):
    import managed_pool_transport
    import owner_lifecycle

    args, events, gate, state, _records = invocation
    config = json.loads(args.config.read_text())
    config['environment']['localApply']['poolReservation'] = 'same-run-v1'
    args.config.write_text(json.dumps(config))
    args.git_intent['config_sha256'] = hashlib.sha256(args.config.read_bytes()).hexdigest()
    args.native_reservation_attempt = 1
    state.update(failure='final', reviewer_active=True)
    monkeypatch.setattr(backend.os, 'geteuid', lambda: 0)

    def maintain_reserved_pool(_config, operation, action, _guard, _pool_guard, _source, _workflow, _token, **_options):
        assert operation == state['preparation'].operation
        events.append('pool-' + action)
        if action == failed_handback:
            assert gate['phase'] == 'open' and state['reviewer_marker'] is None
            raise RuntimeError('ORIGINAL_RESERVATION_UNPROVEN')
        return dict.fromkeys(['paused', 'stopped', 'preserved', 'ready', 'busy'], [])

    monkeypatch.setattr(managed_pool_transport, 'maintain_reserved_pool', maintain_reserved_pool)
    with pytest.raises(RuntimeError, match='INJECTED'):
        backend.run(args, reservation_token='synthetic-native-token')

    assert gate == {'phase': 'open', 'operation': None}
    assert events.index('quiesce') < events.index('abort') < events.index('reviewer-resume')
    assert events.index('reviewer-resume') < events.index('pool-' + failed_handback)
    assert 'phase:recovery-required' not in events
    output = capsys.readouterr().out.splitlines()
    operation = state['preparation'].operation
    diagnostic = (f'RELAY_POOL_RECOVERY_REQUIRED=operation={operation};phase=old-admission-open;'
                  'next=inspect-original-pool-operation-before-retry')
    assert diagnostic in output
    owner_lifecycle.child_progress(diagnostic)
    assert capsys.readouterr().out.strip() == diagnostic
