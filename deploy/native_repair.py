"""Explicit root correction of one unfinishable Native installation operation.

This administrative route has no General Runner dependency and no delegated
sudo wrapper. It never grants access, edits a failed manifest or substitutes a
pair in ordinary Recover. The caller retains the host and pool deployment locks.
"""
import hashlib
import json
import os
from pathlib import Path
import re

import native_operation as operation
from config import loads, compile_inputs, deployment_repository
from installed_config import read_protected
from intent_install import source_repository
from native_reservation_recovery import protect_helper


def boundary(config):
    """Existing identity, access and pool ownership; behavior may be corrected."""
    environment, consumer = config['environment'], config['consumer']
    from managed_pool import pool_contract
    pool = pool_contract(config)
    return {'namespace': environment['namespace'], 'target': config['target'],
        'owner': consumer['owner'].casefold(), 'productRepository': source_repository(config),
        'deploymentRepository': deployment_repository(config), 'localApply': environment['localApply'],
        'pool': pool, 'productionRunner': environment.get('runner'),
        'runtimeUser': consumer['runtimeUser'], 'reviewerUser': environment.get('reviewerUser'),
        'codexWorkGroup': environment.get('codexWorkGroup'),
        'nativeGithub': environment.get('nativeGithub', {}),
        'appServer': environment.get('appServer', False),
        'ownerAppServerProxy': environment.get('ownerAppServerProxy', False),
        'appServerTargets': consumer.get('repositoryAppServerTargets', {}),
        'credentials': {key: environment.get(key) for key in
            ['writerCredential', 'reviewerCredential', 'codexCredential']}}


def accepted_product(config, revision, *, api=None):
    """Reuse the accepted-main/ancestor predicate without fabricating a run."""
    import git_intent
    raw = json.dumps({'source': {'repository': config['source']['repository'],
                                'revision': revision}}).encode()
    selected, policy = git_intent._product_selection(raw, source_repository(config), {},
                                                    api or git_intent.github_api)
    operation.require(selected == revision and policy in ['accepted-main', 'accepted-ancestor'],
                      'REPAIR_PRODUCT_NOT_ACCEPTED')
    return policy


class Binding:
    def __init__(self, args, source, identity, raw, config, receipt, *, filesystem_root=Path('/'), api=None):
        operation.require(os.geteuid() == 0 and args.connection == 'local'
            and getattr(args, 'authorize_repair', False)
            and not args.local_reconcile and not args.authorize_install_recovery
            and not args.authorize_lifecycle_recovery and args.native_reservation_attempt is None
            and args.consumer_root is None and args.consumer_revision is None
            and args.workflow_consumer_revision is None
            and re.fullmatch(r'[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}',
                             args.repair_failed_operation or '')
            and args.repair_target == identity['revision']
            and args.repair_config_sha256 == hashlib.sha256(raw).hexdigest()
            and re.fullmatch('[a-f0-9]{40}', args.expected_installed_head or ''),
            'REPAIR_EXACT_OWNER_AUTHORIZATION_REQUIRED')
        protect_helper(source)
        self.args, self.source, self.identity = args, source, identity
        self.raw, self.config, self.receipt = raw, config, receipt
        self.install = filesystem_root / Path(compile_inputs(config)['relay_install_root']).relative_to('/')
        self.path = filesystem_root / 'var/lib' / (self.install.name + '-production-operation.json')
        self.completed = False
        self.pool_provision = None
        self.value = None
        if not os.path.lexists(self.path):
            correction = getattr(args, 'repair_operation', None)
            operation.require(isinstance(correction, str) and re.fullmatch(
                r'[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}', correction),
                'REPAIR_PENDING_OR_EXACT_COMPLETION_REQUIRED')
            archive = self.path.with_name(self.path.name + '.repair-' + correction + '.json')
            value = operation.read(archive)
            operation.require(value['schemaVersion'] == '3'
                and value['repair']['authorization'] == self.authorization()
                and value['operationId'] == correction
                and value['repair']['desiredInputs']['configRaw'].encode() == raw,
                'REPAIR_COMPLETION_BINDING_CHANGED')
            self.value, self.completed = value, True
            self.original = value
            self.before = None
        else:
            self.original = operation.read(self.path)
            self.before = self.path.read_bytes()
            operation.read_inputs(self.path, self.original)
            continuing = self.original['schemaVersion'] == '3' and self.original['repair']['authorization'] == self.authorization()
            operation.require(continuing or self.original['operationId'] == args.repair_failed_operation,
                              'REPAIR_FAILED_OPERATION_CHANGED')
            operation.require(args.repair_operation in [None, self.original['operationId']],
                              'REPAIR_CORRECTION_OPERATION_CHANGED')
            if continuing:
                self.value = self.original
                operation.require(self.original['repair']['desiredInputs']['configRaw'].encode() == raw
                    and self.original['repair']['desiredInputs']['receipt'] == receipt,
                    'REPAIR_CORRECTED_INPUTS_CHANGED')
        # A clean protected checkout establishes integrity; accepted ancestry is
        # a separate existing GitHub predicate. No qualification bypass is added.
        self.acceptance = accepted_product(config, identity['revision'], api=api)
        failed = (operation.lineage(self.original)[1] if self.value is not None
                  else self.original)
        legacy_units = {'relay-runner.service', self.install.name + '-runner.service'}
        operation.require(not legacy_units.intersection(failed['previousActive']),
                          'REPAIR_LEGACY_PRODUCTION_REQUIRES_FROZEN_INSTALLER')
        old_inputs = (failed['repair']['desiredInputs'] if failed['schemaVersion'] == '3'
            else json.loads(self.original['repair']['failedInputsRaw'])['data']
                if self.original['schemaVersion'] == '3'
                else operation.read_inputs(self.path, failed))
        operation.require(old_inputs is not None, 'REPAIR_ORIGINAL_INPUTS_REQUIRED')
        prior = loads(old_inputs['configRaw'], source)
        operation.require(boundary(prior) == boundary(config), 'REPAIR_IDENTITY_ACCESS_OR_POOL_CHANGE_UNSUPPORTED')
        self.pool_operation = operation.settlement_operation(self.original)
        self.pool_provision = self.original.get('repair', {}).get('poolProvision')
        if self.pool_provision is not None:
            operation.require(self.pool_provision == pool_provision(self.config), 'REPAIR_POOL_PROVISION_CHANGED')
        self.observed_context()

    def authorization(self):
        return {'failedOperation': self.args.repair_failed_operation,
            'productRevision': self.identity['revision'], 'configSha256': hashlib.sha256(self.raw).hexdigest()}

    def observed_context(self):
        from native_maintenance import installed
        current = installed(self.install / 'current/reviewed-source',
            recovery_operation=None if self.completed else self.original['operationId'])
        allowed = {self.original['previousRevision'], *[value['target_head'] for value in operation.lineage(self.original)]}
        if self.value is not None:
            allowed.add(self.value['target_head'])
        evidence = operation.configuration_evidence(self.path, self.original)
        operation.require(current['install'] == self.install and current['revision'] in allowed
            and (current['revision'], current['configRaw']) in evidence
            and (not self.completed or current['revision'] == self.identity['revision']
                 and current['configRaw'].encode() == self.raw),
                          'REPAIR_INSTALLED_STATE_UNPROVEN')
        return current

    def unchanged(self, *, before_activation=False):
        protect_helper(self.source)
        from owner_lifecycle import git
        operation.require(git(self.source, 'rev-parse', 'HEAD^{commit}') == self.identity['revision']
            and not git(self.source, 'status', '--porcelain', '--untracked-files=all')
            and read_protected(self.args.config, {0o600}, group=0)[0] == self.raw,
            'REPAIR_PROTECTED_INPUT_CHANGED')
        if self.completed:
            operation.require(not os.path.lexists(self.path), 'REPAIR_COMPETING_OPERATION')
        else:
            expected = self.value or self.original
            operation.require(operation.read(self.path) == expected, 'REPAIR_PENDING_CHANGED')
            operation.read_inputs(self.path, expected)
            if before_activation:
                operation.require(self.path.read_bytes() == self.before, 'REPAIR_PENDING_CHANGED')
        return self.observed_context()

    def activate(self, desired_inputs):
        self.unchanged(before_activation=self.value is None)
        if self.value is None:
            self.value = operation.begin_repair(self.path, self.args.repair_failed_operation,
                self.identity['revision'], hashlib.sha256(self.raw).hexdigest(), desired_inputs,
                pool_provision=self.pool_provision)
            self.original = self.value
        else:
            operation.require(desired_inputs == self.value['repair']['desiredInputs'],
                              'REPAIR_CORRECTED_INPUTS_CHANGED')
        return self.value

    def result(self):
        """Administrative evidence is distinct from GitHub apply/recover ABI."""
        operation.require(self.value is not None and not os.path.lexists(self.path),
                          'REPAIR_COMPLETION_UNPROVEN')
        operation.require(operation.read(operation.repair_archive_path(self.path, self.value)) == self.value,
                          'REPAIR_COMPLETION_ARCHIVE_CHANGED')
        return {'schemaVersion': 1, 'kind': 'native-administrative-repair-result', 'action': 'repair',
            'status': 'VERIFIED', 'verification': 'native-installation',
            'transport': 'owner-local', 'operationId': self.value['operationId'],
            'failedOperationId': self.args.repair_failed_operation,
            'productRepository': self.receipt['product_repository'],
            'selectedProduct': self.identity['revision'], 'installedProduct': self.identity['revision'],
            'configSha256': hashlib.sha256(self.raw).hexdigest(),
            'installedConfigSha256': hashlib.sha256(self.raw).hexdigest(),
            'configSource': self.receipt.get('source', 'owner-git')}


def pool_provision(config):
    import managed_pool as pool
    contract = pool.pool_contract(config)
    return {'kind': 'absent-general-pool-v1', 'binding': pool.binding(contract),
            'desiredCapacity': contract['desiredCapacity'], 'ownerRepository': contract['repository']}


def observe_pool_provision(binding, contract, state, host, github):
    """Retain positive first-creation proof in the existing atomic envelope.

    Missing pool.json alone proves nothing. Existing owner checks, registration
    absence and actual stopped/cgroup evidence must all agree before recording
    this disposition. Never infer origin after an interrupted creation.
    """
    from source_verification import protected_read
    import managed_pool as pool
    if binding.original['schemaVersion'] == '3' or state.read() is not None:
        return
    template = protected_read(binding.source / 'deploy/ansible/roles/relay_runner/templates/relay-managed-pool.service.j2',
                              boundary=binding.source)[0].decode()
    plan = pool.installation_plan(contract, template, service_probe=host.service)
    operation.require(plan.get('status') == 'PASS', 'REPAIR_POOL_PROVISION_OWNERSHIP_UNPROVEN')
    remote = github.runners()
    pool.require_absent_remote_members(contract, remote)
    for member in contract['members'][:contract['desiredCapacity']]:
        previous = binding.original['previousActive'].get(member['service'])
        operation.require(previous is not None and not previous['active']
            and not host.registration_metadata_present(member) and host.removal_stopped(member),
            'REPAIR_POOL_PROVISION_ABSENCE_UNPROVEN')
    binding.pool_provision = pool_provision(binding.config)


def maintain_pool(binding, action, guard, pool_guard, reader):
    """Keep the old fence; settle actual holders before an administrative repair.

    Unlike same-run Recover this route can start with stopped/offline listeners.
    It proves the old transport has ended and every live process is an idle
    listener before changing anything. Original registration/label/service intent
    remains owned by the existing pool maintenance state.
    """
    import fcntl
    import stat
    import managed_pool as pool
    from pool_authorization import installation_authorization
    from runner_reservation import process_identity, verify_released_reservation
    from source_verification import protected_read, require_unchanged_pool_plan
    operation.require(action in ['pause', 'drain', 'restart', 'resume']
        and guard.poll() is None and pool_guard.poll() is None and binding.value is not None,
        'REPAIR_POOL_GUARDS_REQUIRED')
    binding.unchanged()
    contract = pool.pool_contract(binding.config)
    host = pool.Host(contract, reader)
    state = pool.State(Path('/var/lib/codex-relay-pools') / contract['name'])
    auth = installation_authorization(binding.config)
    operation.require(all(auth.get(key) == contract[key] for key in ['organization', 'appId', 'installationId']),
                      'REPAIR_POOL_AUTHORITY_CHANGED')
    github = pool.GitHub(auth['installationToken'], contract['organization'])
    template = protected_read(binding.source / 'deploy/ansible/roles/relay_runner/templates/relay-managed-pool.service.j2',
                              boundary=binding.source)[0].decode()

    def settled(members, intent):
        binding.unchanged()
        snapshots = intent['members']
        operation.require(intent['operation'] == binding.pool_operation, 'REPAIR_POOL_FENCE_CHANGED')
        if 'nativeReservation' in intent:
            verify_released_reservation(members, snapshots, intent['nativeReservation'])
        remote = github.runners()
        for slot, saved in snapshots.items():
            member = members[slot]
            old = saved.get('ownerTransport')
            if old is not None:
                try:
                    current = process_identity(Path('/proc') / str(old['pid']))
                except FileNotFoundError:
                    current = None
                operation.require(current is None or current[1] != old['started'], 'REPAIR_POOL_HOLDER_STILL_LIVE')
            operation.require(host.owner_transport(member, os.getpid()) is None,
                              'REPAIR_CANNOT_RUN_INSIDE_GENERAL_RUNNER')
            operation.require(host.removal_stopped(member) or host.verify_idle_listener(member),
                              'REPAIR_POOL_PROCESS_STATE_UNPROVEN')
            matches = [item for item in remote if item.get('id') == saved['runnerId'] or item.get('name') == member['name']]
            operation.require(len(matches) == 1 and matches[0].get('id') == saved['runnerId']
                and matches[0].get('name') == member['name'] and matches[0].get('busy') is False
                and matches[0].get('status') in ['online', 'offline']
                and saved['active'] is binding.value['previousActive'][member['service']]['active'],
                'REPAIR_POOL_REGISTRATION_OR_INTENT_CHANGED')

    descriptor = os.open(state.root / 'pool.lock', os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        info = os.fstat(descriptor)
        operation.require(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and info.st_nlink == 1
                          and stat.S_IMODE(info.st_mode) == 0o600, 'REPAIR_POOL_LOCK_UNSAFE')
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        require_unchanged_pool_plan(pool.installation_plan(contract, template))
        intent = (state.read() or {}).get('maintenance')
        released = None
        if isinstance(intent, dict) and 'nativeReservation' in intent:
            released = lambda members, snapshots, proof: settled(members, intent)
        return pool.maintenance(contract, state, github, host, operation=binding.pool_operation,
            action=action, owner_pid=os.getpid(), repair=binding.value, repair_settled=settled,
            released_reservation=released, progress=lambda line: print(line, flush=True))
    finally:
        os.close(descriptor)


def verify_apps(binding):
    """Functional access before restoring pool eligibility, Broker-owned."""
    from native_preflight import broker_payload
    from native_github_lifecycle import Installation
    from native_maintenance import installed, wait_preserved_services
    current = installed(binding.install / 'current/reviewed-source')
    production = current['manifest'].get('nativeServices', {}).get('productionRunner')
    remote_read = lambda: None
    if binding.value['previousActive'].get(production, {}).get('active'):
        import managed_pool as pool
        from pool_authorization import installation_authorization
        authorization = installation_authorization(binding.config)
        remote_read = pool.GitHub(authorization['installationToken'], authorization['organization']).runners
    wait_preserved_services(current, binding.value, remote_read)
    return Installation(broker_payload(binding.config, binding.identity['revision'],
        binding.install / 'current/reviewed-source')).verify_access()


def verify_result(binding, *, pending=False, apps_verified=False):
    """Only exact installed/runtime/pool readback can produce terminal success."""
    from native_maintenance import installed, verify, verify_preserved_services
    current = installed(binding.install / 'current/reviewed-source')
    operation.require(current['revision'] == binding.identity['revision']
        and current['configRaw'].encode() == binding.raw
        and current['manifest'].get('gitConfigReceipt') == binding.receipt, 'REPAIR_INSTALLED_PAIR_CHANGED')
    verify(current)
    if not apps_verified:
        verify_apps(binding)
    import managed_pool as pool
    from pool_authorization import installation_authorization
    contract = pool.pool_contract(binding.config)
    state = pool.State(Path('/var/lib/codex-relay-pools') / contract['name']).read()
    operation.require(isinstance(state, dict) and state.get('maintenance') is None
        and state.get('binding') == pool.binding(contract), 'REPAIR_POOL_COMPLETION_UNPROVEN')
    host = pool.Host(contract)
    auth = installation_authorization(binding.config)
    github = pool.GitHub(auth['installationToken'], contract['organization'])
    github.qualify(contract)
    remote = github.runners()
    verify_preserved_services(current, binding.value, remote_runners=remote)
    records = state.get('members', {})
    provision = binding.value['repair'].get('poolProvision')
    operation.require(provision is None or provision == pool_provision(binding.config), 'REPAIR_POOL_PROVISION_CHANGED')
    for member in contract['members'][:contract['desiredCapacity']]:
        saved = binding.value['previousActive'].get(member['service'])
        operation.require(saved is not None, 'REPAIR_POOL_SERVICE_INTENT_UNPROVEN')
        record = records.get(member['id'], {})
        matches = [item for item in remote if item.get('id') == record.get('runnerId')]
        active = saved['active'] or provision is not None
        operation.require(len(matches) == 1 and matches[0].get('name') == member['name']
            and host.registration(member) == record.get('runnerId')
            and (host.ready(member) and matches[0].get('status') == 'online'
                 if active else host.removal_stopped(member)), 'REPAIR_RUNNER_READINESS_UNPROVEN')
    if pending:
        operation.require(operation.read(binding.path) == binding.value, 'REPAIR_PENDING_CHANGED')
        return None
    return binding.result()
