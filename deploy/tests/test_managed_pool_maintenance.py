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
        self.admission_observations = []
        self.closed_admissions = set()

    def service(self, member):
        active = member['id'] in self.services
        return {'ActiveState': 'active' if active else 'inactive',
                'MainPID': '100' if active else '0', 'ControlPID': '0',
                'ControlGroup': '/system.slice/' + member['service']}

    def owner_transport(self, member, pid):
        return self.transport if member['id'] == 'primary' else None

    def check_readiness(self):
        pass

    def admission_open(self, consumers):
        endpoints = {consumer['admission'] for consumer in consumers.values()}
        self.admission_observations.append(endpoints)
        return not endpoints & self.closed_admissions

    def admission_statuses(self, consumers):
        assert consumers
        yield {'active': [123] if self.pending_attempts else [], 'unknown': []}

    def admission_activity(self, consumers, *, unresolved=None, diagnostic_repository=None):
        return pool.Host.admission_activity(self, consumers, unresolved=unresolved,
                                            diagnostic_repository=diagnostic_repository)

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
    ('gate', 'ADMISSION_NOT_OPEN'),
    ('busy', 'RECOVERY_RUNNER_BUSY'),
    ('attempt', 'ADMISSION_DRAIN_TIMEOUT'),
    ('receipt', 'RECOVERY_HOLDER_STILL_LIVE'),
    ('operation', 'OPERATION_CONFLICT'),
])
def test_recover_cancelled_reservation_preserves_fence_on_unproven_state(blocker, code):
    values = fixture()
    contract, state, github, host = values
    maintain(values, 'pause', reservation=lambda *_: {'primary': {}, 'pool-2': {}})
    github.label_mutations.clear()
    if blocker == 'gate':
        host.closed_admissions.add(contract['admission'])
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
    assert host.admission_observations == [{contract['admission']}]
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


def test_resume_requires_open_gate_and_observes_prior_partial_restoration_without_duplicate_put():
    values = fixture()
    _, state, github, host = values
    peer_admission = '/opt/relay-peer/relay-admission'
    state.value['consumers']['example/peer'] = {'namespace': 'relay-peer', 'admission': peer_admission}
    for action in ['pause', 'drain', 'restart']:
        maintain(values, action)
    host.closed_admissions.add(peer_admission)
    with pytest.raises(pool.PoolError, match='MAINTENANCE_ADMISSION_NOT_OPEN'):
        maintain(values, 'resume')
    assert all(value['labels'] == [] for value in github.values.values())
    assert peer_admission in host.admission_observations[-1]
    host.closed_admissions.clear()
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


def test_bound_consumer_activity_prevents_pool_stop_even_when_runners_look_idle():
    values = fixture()
    _, state, _, host = values
    peer = {'namespace': 'relay-peer', 'admission': '/opt/relay-peer/relay-admission'}
    state.value['consumers']['example/peer'] = peer
    calls = []

    def admission_statuses(consumers):
        assert consumers['example/peer'] == peer
        calls.append(True)
        yield {'active': [123] if len(calls) == 1 else [], 'unknown': []}

    maintain(values, 'pause')
    host.admission_statuses = admission_statuses
    with pytest.raises(pool.PoolError, match='MAINTENANCE_ADMISSION_DRAIN_TIMEOUT'):
        maintain(values, 'drain', timeout=0)
    assert host.stops == []
    assert maintain(values, 'drain', timeout=0)['stopped'] == ['primary', 'pool-2']


def test_drain_timeout_reuses_one_blocking_inventory_and_looks_up_only_its_bound_run():
    values = fixture()
    contract, _, github, host = values
    own = {'repository': contract['repository'], 'task': 42, 'step': 3, 'runId': 79,
           'inventoryState': 'active', 'controllerLifecycle': 'active', 'outcome': 'absent'}
    inventory_reads = []

    def admission_statuses(_):
        inventory_reads.append(True)
        yield {'active': [78, 79], 'unknown': [], 'pending': [
            {**own, 'repository': 'private/peer', 'runId': 78}, {**own, 'raw': 'private-host-transcript'}]}

    host.admission_statuses = admission_statuses
    observed = []

    def workflow_status(repository, run_id):
        observed.append((repository, run_id))
        return {'workflowStatus': 'completed', 'workflowConclusion': 'failure'}

    github.workflow_status = workflow_status
    maintain(values, 'pause')
    inventory_reads.clear()
    with pytest.raises(pool.PoolError, match=DRAIN_FAILURE) as failure:
        maintain(values, 'drain', timeout=2, now=iter([0, 0, 2]).__next__, wait=lambda _: pytest.fail('late wait'))
    assert inventory_reads == [True]
    assert observed == [(contract['repository'], 79)]
    assert failure.value.observation == {'elapsedSeconds': 2, 'active': 2, 'unknown': 0,
        'blocker': {**own, 'workflowStatus': 'completed', 'workflowConclusion': 'failure'}}
    assert host.stops == []


@pytest.mark.parametrize('matches', [True, False])
@pytest.mark.parametrize('cleanup_warning', [True, False])
def test_target_transport_binds_drain_evidence_to_the_failed_operation(monkeypatch, matches, cleanup_warning):
    import managed_pool_transport as transport

    operation = '01234567-abcd-4123-8123-0123456789ab'
    receipt = {'operation': operation if matches else 'foreign-operation', 'observation': {
        'active': 1, 'unknown': 0, 'elapsedSeconds': 1800, 'private': 'synthetic-private-log',
        'blocker': {'repository': 'example/peer', 'task': 42, 'step': 2, 'runId': 79}}}
    errors = f'MANAGED_POOL_DRAIN_OBSERVATION={json.dumps(receipt)}\n{DRAIN_FAILURE}\n'
    if cleanup_warning:
        errors += 'ANSIBLE_PROGRESS_CHANNEL_CLEANUP_UNPROVEN\n'

    class FailedTarget:
        returncode = 1

        def communicate(self, **_options):
            return '', errors

        def poll(self):
            return self.returncode

    monkeypatch.setattr(transport, 'TargetProcess', lambda *_a, **_kw: FailedTarget())
    request = json.dumps({'action': 'drain', 'operation': operation, 'contract': {'repository': 'example/relay'}})
    with pytest.raises(pool.PoolError, match=DRAIN_FAILURE) as failure:
        transport._owner_transport(None, None, request, None, local=True, extra_guard=None, progress=True)
    assert getattr(failure.value, 'observation', None) == (
        {'active': 1, 'unknown': 0, 'elapsedSeconds': 1800} if matches else None)
    assert failure.value.__cause__.stderr == errors


def test_native_run_state_read_uses_no_runner_credential_and_requires_exact_identity(monkeypatch):
    observed = []
    row = {'id': 42, 'run_attempt': 1, 'repository': {'full_name': 'example/relay'},
           'status': 'completed', 'conclusion': 'failure'}

    def request(http_request, *, timeout):
        observed.append((http_request.get_method(), http_request.full_url, timeout))
        assert http_request.get_header('Authorization') is None
        from io import BytesIO
        return BytesIO(json.dumps(row).encode())

    monkeypatch.setattr(pool.urllib.request, 'urlopen', request)
    github = pool.GitHub('synthetic-runner-token', 'example')
    assert github.workflow_status('example/relay', 42) == {
        'workflowStatus': 'completed', 'workflowConclusion': 'failure'}
    row['repository']['full_name'] = 'example/peer'
    assert github.workflow_status('example/relay', 42) == {}
    row.update(repository={'full_name': 'example/relay'}, run_attempt=2)
    assert github.workflow_status('example/relay', 42) == {}
    assert observed == [('GET', 'https://api.github.com/repos/example/relay/actions/runs/42/attempts/1', 5)] * 3


def test_admission_observation_reads_each_validated_endpoint_once(monkeypatch):
    host = object.__new__(pool.Host)
    host.maintenance_reader = None
    checked = []
    monkeypatch.setattr(pool, 'protected', checked.append)
    primary = '/opt/relay-primary/relay-admission'
    peer = '/opt/relay-peer/relay-admission'
    host.command = lambda argv, **kwargs: {
        primary: '{"phase":"open","active":[],"unknown":[]}',
        peer: '{"phase":"quiesced","active":[],"unknown":[123]}'
    }[argv[0]]
    consumers = {
        'example/a': {'namespace': 'relay-primary', 'admission': primary},
        'example/b': {'namespace': 'relay-primary', 'admission': primary},
        'example/c': {'namespace': 'relay-peer', 'admission': peer},
    }
    with pytest.raises(pool.PoolError, match='MAINTENANCE_ADMISSION_UNRESOLVED') as error:
        host.attempts_idle(consumers)
    assert error.value.observation == {'unknownRuns': [123]}
    assert checked == [peer]
    host.command = lambda argv, **kwargs: '{"phase":"open","active":[],"unknown":[]}'
    checked.clear()
    assert host.admission_open(consumers)
    assert checked == [peer, primary]
    consumers['example/c']['admission'] = primary
    with pytest.raises(pool.PoolError, match='MAINTENANCE_ADMISSION_BINDING_UNPROVEN'):
        host.attempts_idle(consumers)


def test_staged_pool_reader_uses_each_original_consumer_and_cleans_private_views(tmp_path, monkeypatch):
    stage = tmp_path / '.stage-12345678-1234-1234-1234-123456789abc'
    reader = stage / 'release/reviewed-source/controller/src/consumer-preflight-cli.mjs'
    reader.parent.mkdir(parents=True)
    reader.touch()
    protected = []
    monkeypatch.setattr(pool, 'protected', protected.append)
    monkeypatch.setattr(pool, 'protected_parents', protected.append)
    host = object.__new__(pool.Host)
    desired = 'a' * 64
    host.maintenance_reader = (str(stage), desired)
    consumers = {
        'example/a': {'namespace': 'relay-primary', 'admission': '/opt/relay-primary/relay-admission'},
        'example/b': {'namespace': 'relay-peer', 'admission': '/opt/relay-peer/relay-admission'},
    }
    observed = {}

    def command(argv, *, text, timeout):
        assert argv[:2] == ['/usr/bin/node', str(reader)] and text and timeout == 210
        args = dict(zip(argv[2::2], argv[3::2], strict=True))
        repo = args['--repository']
        namespace = consumers[repo]['namespace']
        assert args['--config'] == f'/etc/{namespace}/consumer.json'
        assert args['--install-root'] == f'/opt/{namespace}'
        assert args['--desired-digest'] == desired
        scratch = Path(args['--stage-root'])
        assert scratch.parent == stage
        (scratch / 'consumer.json').touch()
        observed[repo] = scratch
        return '{"phase":"open","active":[],"unknown":[]}'

    host.command = command
    assert host.attempts_idle(consumers)
    assert set(observed) == consumers.keys()
    assert all(not scratch.exists() for scratch in observed.values())
    assert protected.count(reader) == 2


def test_admission_disposition_controls_pool_wait_before_runner_changes():
    values = fixture()
    _, _, _, host = values
    status = {'active': [], 'unknown': []}
    host.admission_statuses = lambda consumers: iter([status])
    maintain(values, 'pause')

    def unexpected_wait(_):
        pytest.fail('A settled or unknown attempt must not consume the drain timeout')

    status = {'active': [], 'unknown': [123]}
    progress = []
    with pytest.raises(pool.PoolError, match='MAINTENANCE_ADMISSION_UNRESOLVED'):
        maintain(values, 'drain', timeout=1800, wait=unexpected_wait, progress=progress.append)
    assert host.stops == []
    assert 'active=0 unknown=1 busy=UNAVAILABLE ready=UNAVAILABLE runnerUnknown=2' in progress[-1]
    assert progress[-1].endswith('reason=unresolved-admissions')
    status = {'active': [], 'unknown': []}
    assert maintain(values, 'drain', timeout=1800, wait=unexpected_wait)['stopped'] == ['primary', 'pool-2']


def test_unresolved_in_preflight_and_intake_preserves_native_labels_and_maintenance_state():
    contract, state, github, host = values = fixture()
    before = copy.deepcopy(github.values)
    github.qualify = lambda _: pytest.fail('Known unresolved admission must refuse before App qualification')
    repository = contract['repository']
    observations = []
    host.admission_statuses = lambda consumers: iter([{
        'active': [], 'unknown': [123],
        'pending': [{'repository': repository, 'task': 259, 'step': 2, 'runId': 123,
                     'private': 'private-fixture'},
                    {'repository': 'foreign/private', 'task': 259, 'step': 2, 'runId': 123}],
    }])
    with pytest.raises(pool.PoolError, match='MAINTENANCE_ADMISSION_UNRESOLVED'):
        pool.maintenance_admission_preflight(contract, state, host, progress=observations.append)
    with pytest.raises(pool.PoolError, match='MAINTENANCE_ADMISSION_UNRESOLVED'):
        maintain(values, 'pause', progress=observations.append)
    assert len(observations) == 2 and 'general-runner-preflight' in observations[0]
    assert 'general-runner-intake' in observations[1]
    assert all(f'pending=Task-259/Step-2/run-123[repository={repository}]' in line
               and 'private' not in line for line in observations)
    assert 'maintenance' not in state.value
    assert github.values == before and not github.label_mutations and not host.stops


def test_pool_progress_distinguishes_controller_wait_and_runner_observations():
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
    assert 'active=1 unknown=0 busy=UNAVAILABLE ready=UNAVAILABLE runnerUnknown=2' in progress[1]
    assert progress[1].endswith('waiting-for-controllers')
    assert 'active=0 unknown=0 busy=1 ready=0 runnerUnknown=1' in progress[2]
    assert progress[2].endswith('waiting-for-runners')
    assert 'active=0 unknown=0 busy=0 ready=0 runnerUnknown=0' in progress[3]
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


def test_native_reservation_preserves_busy_listeners_until_admission_reopens():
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
    host.closed_admissions.add(contract['admission'])
    with pytest.raises(pool.PoolError, match='MAINTENANCE_ADMISSION_NOT_OPEN'):
        maintain(values, 'resume', reservation=reservation)
    assert all(value['labels'] == [] for value in github.values.values())
    host.closed_admissions.clear()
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
    ('closed-peer', 'ADMISSION_NOT_OPEN'),
])
def test_reservation_rollback_preserves_fence_when_proof_is_lost(blocker, code):
    values = fixture()
    _, state, github, host = values
    peer = '/opt/relay-peer/relay-admission'
    state.value['consumers']['example/peer'] = {'namespace': 'relay-peer', 'admission': peer}
    proof = lambda *_: {'primary': {'jobId': 1}, 'pool-2': {'jobId': 2}}
    maintain(values, 'pause', reservation=proof)
    retained = state.read()
    if blocker == 'closed-peer':
        host.closed_admissions.add(peer)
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
