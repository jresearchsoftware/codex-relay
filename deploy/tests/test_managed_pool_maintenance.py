"""Maintenance preserves native registrations and reconciles uncertain labels."""
import copy
import json
import os
from pathlib import Path

import pytest

from test_managed_pool import setup, Host as ExistingHost
import managed_pool as pool
from lifecycle import DRAIN_FAILURE


class Host(ExistingHost):
    def __init__(self, remote, state):
        super().__init__(remote, state)
        self.transport = None
        self.starts = []
        self.labels_at_start = []
        self.runtime_verifications = []
        self.unverified_runtimes = set()

    def service(self, member):
        active = member['id'] in self.services
        return {'ActiveState': 'active' if active else 'inactive',
                'MainPID': '100' if active else '0', 'ControlPID': '0',
                'ControlGroup': '/system.slice/' + member['service']}

    def owner_transport(self, member, pid):
        return self.transport if member['id'] == 'primary' else None

    def verify_runtime(self, consumers=None):
        endpoints = {consumer.get('maintenance') for consumer in (consumers or {}).values()}
        self.runtime_verifications.append(endpoints)
        pool.require(not endpoints & self.unverified_runtimes, 'NATIVE_RUNTIME_UNVERIFIED')

    def native_idle(self, consumers):
        assert consumers
        return not self.pending_attempts

    def start(self, member, *, enable=True):
        self.starts.append((member['id'], enable))
        self.labels_at_start.append(copy.deepcopy(self.remote.values[self.local[member['id']]]['labels'])
                                    if member['id'] in self.local else [])
        super().start(member)
        self.remote.values[self.local[member['id']]]['status'] = 'online'

    def stop_idle(self, member, remote_idle, *, disable=True):
        assert disable is False
        stopped = super().stop_idle(member, remote_idle)
        if stopped:
            self.remote.values[self.local[member['id']]]['status'] = 'offline'
        return stopped


def fixture(capacity=2):
    contract, state, github, _ = setup(capacity)
    host = Host(github, state)
    pool.reconcile(contract, state, github, host)
    host.starts.clear()
    host.labels_at_start.clear()
    github.label_mutations.clear()
    return contract, state, github, host


def maintain(values, action, **kwargs):
    return pool.maintenance(*values, operation='synthetic-owner-operation', action=action, **kwargs)


@pytest.mark.parametrize('capacity, selected', [(1, 'primary'), (2, 'pool-2')])
def test_recover_cancelled_reservation_reconnects_after_labels(capacity, selected):
    values = fixture(capacity)
    _, state, github, host = values
    original = {key: copy.deepcopy(value['labels']) for key, value in github.values.items()}
    proof = {slot: {'jobId': runner} for slot, runner in host.local.items()}
    maintain(values, 'pause', reservation=lambda *_: proof)

    def released(members, snapshots, receipt):
        assert receipt == proof and set(receipt) == set(snapshots) == set(host.local)
        assert set(receipt) <= members.keys()

    report = maintain(values, 'recover-reservation', check_released=released, timeout=0)
    assert report['stopped'] == host.stops == [selected]
    assert host.starts == [(selected, False)]
    assert host.labels_at_start == [original[host.local[selected]]]
    assert {key: value['labels'] for key, value in github.values.items()} == original
    assert 'maintenance' not in state.value


@pytest.mark.parametrize('blocker, code', [
    ('gate', 'NATIVE_RUNTIME_UNVERIFIED'),
    ('busy', 'RECOVERY_RUNNER_BUSY'),
    ('attempt', 'MAINTENANCE_NATIVE_IDLE_TIMEOUT'),
    ('receipt', 'RECOVERY_HOLDER_STILL_LIVE'),
    ('operation', 'OPERATION_CONFLICT'),
])
def test_recover_cancelled_reservation_preserves_fence_on_unproven_state(blocker, code):
    values = fixture()
    contract, state, github, host = values
    maintain(values, 'pause', reservation=lambda *_: {'primary': {}, 'pool-2': {}})
    github.label_mutations.clear()
    if blocker == 'gate':
        host.unverified_runtimes.add(contract['maintenance'])
    elif blocker == 'busy':
        github.values[host.local['pool-2']]['busy'] = True
    elif blocker == 'attempt':
        host.pending_attempts = True
    elif blocker == 'operation':
        state.value['maintenance']['operation'] = 'another-owner-operation'

    def released(*_):
        if blocker == 'receipt':
            raise pool.PoolError('RECOVERY_HOLDER_STILL_LIVE')

    with pytest.raises(pool.PoolError, match=code):
        maintain(values, 'recover-reservation', check_released=released, timeout=0)
    assert host.stops == host.starts == github.label_mutations == []
    assert state.value['maintenance']['phase'] == 'paused'


def test_recover_cancelled_reservation_replays_lost_label_response():
    values = fixture()
    _, state, github, host = values
    maintain(values, 'pause', reservation=lambda *_: {'primary': {}, 'pool-2': {}})
    github.lose_labels_response = True

    def released(*_):
        pass

    with pytest.raises(pool.PoolError, match='UNKNOWN_LABEL'):
        maintain(values, 'recover-reservation', check_released=released, timeout=0)
    assert state.value['maintenance']['phase'] == 'restore-unverified'
    assert state.value['maintenance']['connectAfterRestore'] == 'pool-2'
    assert host.stops == ['pool-2'] and host.starts == []

    # The first runner already has its labels and could accept work again.
    github.values[host.local['primary']]['busy'] = True
    host.pending_attempts = True
    maintain(values, 'recover-reservation', check_released=released, timeout=0)
    assert host.stops == ['pool-2'] and host.starts == [('pool-2', False)]
    assert 'maintenance' not in state.value


def test_labels_withdraw_before_drain_preserving_ids_enablement_and_inactive_services():
    values = fixture()
    contract, state, github, host = values
    original_ids = copy.deepcopy(host.local)
    original_labels = {key: copy.deepcopy(value['labels']) for key, value in github.values.items()}
    host.services.remove('pool-2')
    assert maintain(values, 'pause')['paused'] == ['primary', 'pool-2']
    assert host.stops == [] and all(value['labels'] == [] for value in github.values.values())
    assert maintain(values, 'drain')['stopped'] == ['primary', 'pool-2']
    assert host.stops == ['primary']
    assert maintain(values, 'restart')['stopped'] == ['primary']
    assert host.starts == []
    assert all(value['labels'] == [] for value in github.values.values())
    maintain(values, 'resume')
    assert {contract['maintenance']} in host.runtime_verifications
    assert 'maintenance' not in state.value
    assert host.starts == [('primary', False)]
    assert host.labels_at_start[-1] == original_labels[original_ids['primary']]
    assert host.local == original_ids
    assert {key: value['labels'] for key, value in github.values.items()} == original_labels
    assert host.mutations == [('primary', False), ('pool-2', False)]


def test_busy_runner_and_unknown_local_children_are_never_stopped_on_timeout():
    values = fixture()
    _, state, github, host = values
    maintain(values, 'pause')
    github.values[host.local['primary']]['busy'] = True
    host.defer_stop = True
    with pytest.raises(pool.PoolError, match='MAINTENANCE_DRAIN_TIMEOUT') as error:
        maintain(values, 'drain', timeout=0)
    assert error.value.observation['busy'] == ['primary', 'pool-2']
    assert host.stops == [] and state.value['maintenance']['phase'] == 'draining'
    github.values[host.local['primary']]['busy'] = False
    host.defer_stop = False
    assert maintain(values, 'drain', timeout=0)['stopped'] == ['primary', 'pool-2']


def test_drain_waits_for_inflight_assignment_then_preserves_owner_apply_transport():
    values = fixture()
    _, state, github, host = values
    host.transport = {'pid': 123, 'started': '456', 'cgroup': '/system.slice/relay-general-pool-1.service'}
    maintain(values, 'pause', owner_pid=123)
    github.values[host.local['pool-2']]['busy'] = True
    clock = [0]

    def wait(seconds):
        clock[0] += seconds
        github.values[host.local['pool-2']]['busy'] = False

    report = maintain(values, 'drain', now=lambda: clock[0], wait=wait, timeout=1)
    assert clock[0] == 0.5 and report['preserved'] == ['primary']
    assert host.stops == ['pool-2'] and host.services == {'primary'}
    assert state.value['maintenance']['members']['primary']['phase'] == 'preserved'
    assert maintain(values, 'restart')['stopped'] == ['pool-2']
    assert host.starts == []
    maintain(values, 'resume')
    assert host.starts == [('pool-2', False)]


@pytest.mark.parametrize('mutation', ['identity', 'capacity', 'operation'])
def test_conflicting_binding_refuses_before_any_mutation(mutation):
    values = fixture()
    contract, state, github, host = values
    if mutation == 'identity':
        github.values[host.local['pool-2']]['name'] = 'foreign'
    elif mutation == 'capacity':
        contract['desiredCapacity'] = 1
    else:
        maintain(values, 'pause')
        state.value['maintenance']['operation'] = 'another-owner-operation'
        github.label_mutations.clear()
    with pytest.raises(pool.PoolError, match='MAINTENANCE_'):
        maintain(values, 'pause')
    assert github.label_mutations == [] and host.stops == []


def test_lost_pause_response_keeps_durable_original_labels_and_reconciles_exact_effect():
    values = fixture()
    _, state, github, _ = values
    github.lose_labels_response = True
    with pytest.raises(pool.PoolError, match='UNKNOWN_LABEL'):
        maintain(values, 'pause')
    saved = copy.deepcopy(state.value['maintenance']['members']['primary']['labels'])
    assert saved and state.value['maintenance']['phase'] == 'pausing'
    assert maintain(values, 'pause')['paused'] == ['primary', 'pool-2']
    assert state.value['maintenance']['members']['primary']['labels'] == saved
    assert len(github.label_mutations) == 2


def test_resume_requires_verified_runtime_and_observes_prior_partial_restoration_without_duplicate_put():
    values = fixture()
    _, state, github, host = values
    peer_admission = '/opt/relay-peer/relay-native-maintenance'
    state.value['consumers']['example/peer'] = {'namespace': 'relay-peer', 'maintenance': peer_admission}
    for action in ['pause', 'drain', 'restart']:
        maintain(values, action)
    host.unverified_runtimes.add(peer_admission)
    with pytest.raises(pool.PoolError, match='NATIVE_RUNTIME_UNVERIFIED'):
        maintain(values, 'resume')
    assert all(value['labels'] == [] for value in github.values.values())
    assert peer_admission in host.runtime_verifications[-1]
    host.unverified_runtimes.clear()
    github.lose_labels_response = True
    with pytest.raises(pool.PoolError, match='UNKNOWN_LABEL'):
        maintain(values, 'resume')
    assert state.value['maintenance']['phase'] == 'restore-unverified'
    assert len([value for value in github.values.values() if value['labels']]) == 1
    before = len(github.label_mutations)
    maintain(values, 'resume')
    assert len(github.label_mutations) == before + 1 and 'maintenance' not in state.value


def test_interrupted_restoration_can_be_paused_again_before_another_drain():
    values = fixture()
    _, state, github, _ = values
    for action in ['pause', 'drain', 'restart']:
        maintain(values, action)
    github.lose_labels_response = True
    with pytest.raises(pool.PoolError):
        maintain(values, 'resume')
    maintain(values, 'pause')
    assert all(value['labels'] == [] for value in github.values.values())
    assert state.value['maintenance']['phase'] == 'paused'


def test_normal_reconciliation_does_not_reopen_or_retire_pool_during_maintenance():
    values = fixture()
    contract, state, github, host = values
    maintain(values, 'pause')
    before = len(github.label_mutations)
    assert pool.reconcile(contract, state, github, host)['draining'] == ['primary', 'pool-2']
    assert len(github.label_mutations) == before and not host.stops and not host.starts


def test_unowned_local_registration_is_not_skipped_before_pause():
    values = fixture(1)
    contract, _, github, host = values
    host.local[contract['members'][1]['id']] = 999
    with pytest.raises(pool.PoolError, match='MAINTENANCE_UNOWNED_MEMBER'):
        maintain(values, 'pause')
    assert github.label_mutations == []


def test_resume_preflights_all_members_before_restoring_any_eligibility():
    values = fixture()
    _, state, github, host = values
    for action in ['pause', 'drain', 'restart']:
        maintain(values, action)
    host.services.remove('pool-2')
    before = copy.deepcopy(github.label_mutations)
    with pytest.raises(pool.PoolError, match='MAINTENANCE_RESTART_UNPROVEN'):
        maintain(values, 'resume')
    assert github.label_mutations == before and state.value['maintenance']['phase'] == 'ready'


@pytest.mark.parametrize(('status', 'busy'), [('online', False), ('offline', True), ('offline', None)])
def test_resume_requires_verified_offline_idle_before_restoring_labels(status, busy):
    values = fixture()
    _, state, github, host = values
    for action in ['pause', 'drain', 'restart']:
        maintain(values, action)
    remote = github.values[host.local['primary']]
    remote.update(status=status, busy=busy)
    before = copy.deepcopy(github.label_mutations), list(host.starts)
    with pytest.raises(pool.PoolError, match='MAINTENANCE_CONNECTION_OFFLINE_UNPROVEN'):
        maintain(values, 'resume', timeout=0)
    assert (github.label_mutations, host.starts) == before
    assert state.value['maintenance']['phase'] == 'ready'


def test_resume_observes_offline_then_labelled_start_and_new_online(monkeypatch):
    values = fixture()
    _, state, github, host = values
    for action in ['pause', 'drain', 'restart']:
        maintain(values, action)
    remote = github.values[host.local['primary']]
    remote['status'] = 'online'  # GitHub still reports the previous session.
    clock = [0]
    start = host.start

    def delay_online(member, **kwargs):
        assert remote['status'] == 'offline' and remote['busy'] is False
        assert state.value['maintenance']['connectStartReserved'] is True
        start(member, **kwargs)
        remote['status'] = 'offline'

    def wait(seconds):
        clock[0] += seconds
        remote['status'] = 'online' if 'primary' in host.services else 'offline'

    monkeypatch.setattr(host, 'start', delay_online)
    result = maintain(values, 'resume', now=lambda: clock[0], wait=wait, timeout=1)
    assert clock[0] == 1 and 'primary' in result['ready']
    assert host.labels_at_start[-1] == remote['labels'] and 'maintenance' not in state.value


def test_resume_rechecks_offline_after_restoring_labels(monkeypatch):
    values = fixture()
    _, state, github, host = values
    for action in ['pause', 'drain', 'restart']:
        maintain(values, action)
    runner_id = host.local['primary']
    put_labels = github.labels
    before = list(host.starts)

    def set_status_after_label_put(identity, labels):
        put_labels(identity, labels)
        if identity == runner_id:
            github.values[identity]['status'] = 'online'

    monkeypatch.setattr(github, 'labels', set_status_after_label_put)
    with pytest.raises(pool.PoolError, match='MAINTENANCE_CONNECTION_OFFLINE_UNPROVEN'):
        maintain(values, 'resume', timeout=0)
    assert host.starts == before and state.value['maintenance']['phase'] == 'restore-unverified'


def test_resume_refuses_an_unreserved_connection_before_restoring_any_labels():
    values = fixture()
    _, state, github, host = values
    for action in ['pause', 'drain', 'restart']:
        maintain(values, action)
    host.services.add('primary')
    github.values[host.local['primary']]['status'] = 'online'
    before = copy.deepcopy(github.label_mutations)
    with pytest.raises(pool.PoolError, match='MAINTENANCE_CONNECTION_START_UNPROVEN'):
        maintain(values, 'resume', timeout=0)
    assert github.label_mutations == before and state.value['maintenance']['phase'] == 'ready'


def test_resume_observes_a_reserved_start_without_restarting(monkeypatch):
    values = fixture()
    _, state, _, host = values
    for action in ['pause', 'drain', 'restart']:
        maintain(values, action)
    start = host.start

    def lose_start_response(member, **kwargs):
        start(member, **kwargs)
        raise pool.PoolError('UNKNOWN_START_RESULT')

    monkeypatch.setattr(host, 'start', lose_start_response)
    with pytest.raises(pool.PoolError, match='UNKNOWN_START_RESULT'):
        maintain(values, 'resume')
    assert state.value['maintenance']['phase'] == 'restore-unverified'
    before = list(host.starts)
    assert 'primary' in maintain(values, 'resume')['ready']
    assert host.starts == before and 'maintenance' not in state.value


def test_changed_owner_transport_is_preserved_as_actionable_blocker():
    values = fixture()
    _, _, _, host = values
    host.transport = {'pid': 123, 'started': '456', 'cgroup': '/system.slice/relay-general-pool-1.service'}
    maintain(values, 'pause', owner_pid=123)
    host.transport = {**host.transport, 'started': '999'}
    with pytest.raises(pool.PoolError, match='MAINTENANCE_OWNER_TRANSPORT_CHANGED'):
        maintain(values, 'drain')
    assert host.stops == []


















def test_pool_progress_distinguishes_native_idle_and_runner_observations():
    contract, _, github, host = values = fixture()
    maintain(values, 'pause')
    host.pending_attempts = True
    github.values[host.local['primary']]['busy'] = True
    github.values[host.local['pool-2']]['busy'] = None
    clock = [0]
    progress = []

    def wait(seconds):
        clock[0] += seconds
        if clock[0] >= 1:
            host.pending_attempts = False
        if clock[0] >= 7:
            for value in github.values.values():
                value['busy'] = False

    maintain(values, 'drain', now=lambda: clock[0], wait=wait, timeout=30, progress=progress.append)
    assert clock[0] == 7
    assert len(progress) == 4
    from lifecycle import POOL_DRAIN_PROGRESS_PATTERN
    assert all(pool.re.fullmatch(POOL_DRAIN_PROGRESS_PATTERN, line) for line in progress)
    assert 'nativeIdle=false busy=UNAVAILABLE ready=UNAVAILABLE runnerUnknown=2' in progress[1]
    assert progress[1].endswith('waiting-for-native-work')
    assert 'nativeIdle=true busy=1 ready=0 runnerUnknown=1' in progress[2]
    assert progress[2].endswith('waiting-for-runners')
    assert 'nativeIdle=true busy=0 ready=0 runnerUnknown=0' in progress[3]
    assert progress[3].endswith('drained')


def test_owner_transport_requires_current_ancestor_and_exact_service_cgroup(monkeypatch):
    host = object.__new__(pool.Host)
    member = {'service': 'synthetic.service'}
    original_stat = Path.read_text

    def read(path, *args, **kwargs):
        if str(path).endswith('/cgroup'):
            return '0::/system.slice/synthetic.service/nested\n'
        return original_stat(path, *args, **kwargs)

    monkeypatch.setattr(Path, 'read_text', read)
    host.service = lambda _: {'ActiveState': 'active', 'ControlGroup': '/system.slice/synthetic.service'}
    result = host.owner_transport(member, os.getpid())
    assert result['pid'] == os.getpid() and result['started'].isdigit()
    monkeypatch.setattr(Path, 'read_text', lambda path: '0::/system.slice/foreign.service\n'
                        if str(path).endswith('/cgroup') else original_stat(path))
    assert host.owner_transport(member, os.getpid()) is None
    with pytest.raises(pool.PoolError, match='OWNER_NOT_ANCESTOR'):
        host.owner_transport(member, 2147483647)


def test_native_reservation_preserves_busy_listeners_until_runtime_verifies():
    values = fixture()
    contract, state, github, host = values
    original_labels = {key: copy.deepcopy(value['labels']) for key, value in github.values.items()}
    for value in github.values.values():
        value['busy'] = True
    proof = {'primary': {'jobId': 1}, 'pool-2': {'jobId': 2}}

    def reservation(members, snapshots, group_id):
        assert set(members) >= set(snapshots) == set(proof)
        return proof

    maintain(values, 'pause', reservation=reservation)
    assert state.value['maintenance']['nativeReservation'] == proof
    assert maintain(values, 'drain', reservation=reservation)['preserved'] == list(host.local)
    assert maintain(values, 'verify', reservation=reservation)['preserved'] == list(host.local)
    maintain(values, 'restart', reservation=reservation)
    host.unverified_runtimes.add(contract['maintenance'])
    with pytest.raises(pool.PoolError, match='NATIVE_RUNTIME_UNVERIFIED'):
        maintain(values, 'resume', reservation=reservation)
    assert all(value['labels'] == [] for value in github.values.values())
    host.unverified_runtimes.clear()
    maintain(values, 'resume', reservation=reservation)
    assert 'maintenance' not in state.value
    assert {key: value['labels'] for key, value in github.values.items()} == original_labels
    assert host.stops == host.starts == []


def test_native_reservation_requires_live_unchanged_jobs_before_maintenance():
    values = fixture()
    _, state, github, host = values
    with pytest.raises(pool.PoolError, match='MAINTENANCE_NATIVE_RESERVATION_TIMEOUT'):
        maintain(values, 'pause', reservation=lambda *_: None, timeout=0)
    assert 'maintenance' not in state.value and github.label_mutations == []
    maintain(values, 'pause', reservation=lambda *_: {'primary': {'jobId': 1}})
    with pytest.raises(pool.PoolError, match='MAINTENANCE_NATIVE_RESERVATION_CHANGED'):
        maintain(values, 'drain', reservation=lambda *_: {'primary': {'jobId': 2}})
    with pytest.raises(pool.PoolError, match='MAINTENANCE_NATIVE_RESERVATION_MODE_CHANGED'):
        maintain(values, 'drain')
    assert host.stops == [] and all(value['labels'] == [] for value in github.values.values())


def test_reservation_rolls_back_partial_pause_without_stopping_runners():
    values = fixture()
    _, state, github, host = values
    original = {key: copy.deepcopy(value['labels']) for key, value in github.values.items()}
    proof = lambda *_: {'primary': {'jobId': 1}, 'pool-2': {'jobId': 2}}

    # Failure before the reservation is persisted needs no label changes.
    assert maintain(values, 'rollback', reservation=proof)['ready'] == []
    assert not github.label_mutations
    github.lose_labels_response = True
    with pytest.raises(pool.PoolError, match='UNKNOWN_LABEL'):
        maintain(values, 'pause', reservation=proof)
    assert state.value['maintenance']['phase'] == 'pausing'
    assert github.values[host.local['primary']]['labels'] == []

    restored = maintain(values, 'rollback', reservation=proof)
    assert restored['ready'] == ['primary', 'pool-2']
    assert {key: value['labels'] for key, value in github.values.items()} == original
    assert github.label_mutations == [(host.local['primary'], []),
        (host.local['primary'], [label['name'] for label in original[host.local['primary']]])]
    assert not host.stops and not host.starts and 'maintenance' not in state.value


@pytest.mark.parametrize(('blocker', 'code'), [
    ('lost-holder', 'NATIVE_RESERVATION_CHANGED'),
    ('closed-peer', 'NATIVE_RUNTIME_UNVERIFIED'),
])
def test_reservation_rollback_preserves_fence_when_proof_is_lost(blocker, code):
    values = fixture()
    _, state, github, host = values
    peer = '/opt/relay-peer/relay-native-maintenance'
    state.value['consumers']['example/peer'] = {'namespace': 'relay-peer', 'maintenance': peer}
    proof = lambda *_: {'primary': {'jobId': 1}, 'pool-2': {'jobId': 2}}
    maintain(values, 'pause', reservation=proof)
    retained = state.read()
    if blocker == 'closed-peer':
        host.unverified_runtimes.add(peer)
    changed = proof if blocker == 'closed-peer' else lambda *_: None
    with pytest.raises(pool.PoolError, match=code):
        maintain(values, 'rollback', reservation=changed)
    assert state.read() == retained
    assert all(value['labels'] == [] for value in github.values.values())
    assert not host.stops and not host.starts


def test_reservation_rollback_reconciles_uncertain_restore_without_duplicate_put():
    values = fixture(1)
    _, state, github, host = values
    proof = lambda *_: {'primary': {'jobId': 1}}
    maintain(values, 'pause', reservation=proof)
    github.lose_labels_response = True
    with pytest.raises(pool.PoolError, match='UNKNOWN_LABEL'):
        maintain(values, 'rollback', reservation=proof)
    assert state.value['maintenance']['phase'] == 'restore-unverified'
    assert github.values[host.local['primary']]['labels']
    mutations = copy.deepcopy(github.label_mutations)

    assert maintain(values, 'rollback', reservation=proof)['ready'] == ['primary']
    assert github.label_mutations == mutations
    assert not host.stops and not host.starts and 'maintenance' not in state.value


def test_active_native_work_refuses_intake_before_labels_or_maintenance_intent():
    contract, state, github, host = values = fixture()
    host.pending_attempts = True
    original = state.read()
    before = copy.deepcopy(github.values)
    with pytest.raises(pool.PoolError, match='MAINTENANCE_NATIVE_WORK_ACTIVE'):
        pool.maintenance_native_preflight(contract, state, host)
    with pytest.raises(pool.PoolError, match='MAINTENANCE_NATIVE_WORK_ACTIVE'):
        maintain(values, 'pause')
    assert state.read() == original and github.values == before
    assert not github.label_mutations and not host.stops


def test_migration_of_own_old_pool_binding_verifies_real_native_runtime_and_preserves_peer():
    contract, state, github, host = fixture()
    old_members = copy.deepcopy(state.value['members'])
    own = contract['repository']
    peer = {'namespace': 'peer-relay', 'admission': '/opt/peer-relay/relay-admission'}
    state.value['consumers'][own] = {'namespace': contract['namespace'],
        'admission': '/opt/' + contract['namespace'] + '/relay-admission'}
    state.value['consumers']['example-org/peer'] = peer.copy()
    calls = []
    host.native_status = lambda consumers, action: calls.append((copy.deepcopy(consumers), action)) or True
    pool.reconcile(contract, state, github, host)
    assert calls == [({own: {'namespace': contract['namespace'], 'maintenance': contract['maintenance']}}, 'verify')]
    assert state.value['consumers'][own]['maintenance'] == contract['maintenance']
    assert state.value['consumers']['example-org/peer'] == peer
    assert state.value['members'] == old_members and state.value['desiredCapacity'] == contract['desiredCapacity']


def test_native_helper_receipt_and_endpoint_binding_are_checked_before_runner_mutation(monkeypatch):
    from types import SimpleNamespace
    host = object.__new__(pool.Host)
    host.maintenance_reader = None
    host.contract = {'namespace': 'relay-primary'}
    checked = []
    monkeypatch.setattr(pool, 'protected', checked.append)
    endpoint = '/opt/relay-primary/relay-native-maintenance'
    consumers = {'example-org/project': {'namespace': 'relay-primary', 'maintenance': endpoint}}
    calls = []
    response = SimpleNamespace(returncode=0, stdout=json.dumps({'status': 'NATIVE_RUNTIME_IDLE', 'revision': 'a' * 40}), stderr='')
    monkeypatch.setattr(pool.subprocess, 'run', lambda argv, **kwargs: calls.append(argv) or response)
    assert host.native_idle(consumers)
    assert calls == [[endpoint, 'idle']] and checked == [endpoint]
    response.stdout = json.dumps({'status': 'NATIVE_RUNTIME_VERIFIED', 'revision': 'a' * 40})
    with pytest.raises(pool.PoolError, match='NATIVE_MAINTENANCE_RECEIPT_UNPROVEN'):
        host.native_idle(consumers)
    response.returncode, response.stderr = 1, 'NATIVE_MAINTENANCE_APP_SERVER_BUSY'
    assert host.native_idle(consumers) is False
    response.stderr = 'NATIVE_OPERATION_INSTALLED_SOURCE_TREE_CHANGED'
    with pytest.raises(pool.PoolError, match='NATIVE_MAINTENANCE_UNPROVEN'):
        host.native_idle(consumers)
    consumers['example-org/project']['maintenance'] = '/opt/foreign/relay-native-maintenance'
    count = len(calls)
    with pytest.raises(pool.PoolError, match='NATIVE_MAINTENANCE_BINDING_UNPROVEN'):
        host.native_idle(consumers)
    assert len(calls) == count


def test_staged_native_reader_source_requires_exact_namespace_revision_and_full_tree(monkeypatch):
    import source_verification
    contract = {'namespace': 'relay-primary'}
    source = '/opt/relay-primary/releases/' + 'a' * 40 + '/reviewed-source'
    monkeypatch.setattr(pool, 'protected_parents', lambda _: None)
    class Files:
        def read(self, path, **kwargs):
            assert path == source + '/.relay-source.json'
            return json.dumps({'revision': 'a' * 40, 'tree': 'b' * 40}).encode()
    monkeypatch.setattr(source_verification, 'ProtectedFiles', Files)
    monkeypatch.setattr(source_verification, 'git_tree_identity', lambda files, path: 'b' * 40)
    assert pool.maintenance_reader_source(contract, {'source': source}) == Path(source)
    monkeypatch.setattr(source_verification, 'git_tree_identity', lambda files, path: 'c' * 40)
    with pytest.raises(pool.PoolError, match='NATIVE_MAINTENANCE_SOURCE_UNPROVEN'):
        pool.maintenance_reader_source(contract, {'source': source})
    for selection in [{'source': source.replace('/relay-primary/', '/foreign/')},
                      {'source': source + '/../reviewed-source'}, {'source': source, 'digest': 'untrusted'}]:
        with pytest.raises(pool.PoolError, match='NATIVE_MAINTENANCE_BINDING_UNPROVEN'):
            pool.maintenance_reader_source(contract, selection)


def test_legacy_peer_keeps_binding_and_must_settle_before_native_idle_probe(monkeypatch):
    from types import SimpleNamespace
    host = object.__new__(pool.Host)
    host.contract = {'namespace': 'relay-primary'}
    host.maintenance_reader = {'source': '/selected/immutable-source'}
    source = Path('/verified-immutable-source')
    monkeypatch.setattr(pool, 'maintenance_reader_source', lambda contract, selected: source)
    monkeypatch.setattr(pool, 'protected', lambda _: None)
    consumers = {'example-org/peer': {'namespace': 'legacy-peer', 'admission': '/opt/legacy-peer/relay-admission'}}
    before = copy.deepcopy(consumers)
    calls = []
    failed_legacy = [False]
    def run(argv, **kwargs):
        calls.append(argv)
        if argv[3] == 'legacy-obligations':
            return SimpleNamespace(returncode=int(failed_legacy[0]), stdout='null', stderr='')
        return SimpleNamespace(returncode=0, stdout=json.dumps({'status': 'NATIVE_RUNTIME_IDLE', 'revision': 'a' * 40}), stderr='')
    monkeypatch.setattr(pool.subprocess, 'run', run)
    assert host.native_idle(consumers)
    assert [row[3] for row in calls] == ['legacy-obligations', 'idle']
    assert all(row[-1] == '/opt/legacy-peer/current/reviewed-source' for row in calls)
    assert consumers == before
    calls.clear()
    failed_legacy[0] = True
    with pytest.raises(pool.PoolError, match='PEER_LEGACY_OBLIGATIONS_UNSETTLED'):
        host.native_idle(consumers)
    assert len(calls) == 1 and calls[0][3] == 'legacy-obligations'
    assert consumers == before
