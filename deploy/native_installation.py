"""Native composition of the existing source, Ansible, host and pool transports."""
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import uuid

from ansible_transport import connection_vars, run_target
from config import loads, compile_inputs, deployment_repository, require as input_require
from git_source_locator import expected_locator
from intent_install import _receipt, _git, qualify_identity
from native_operation import require
from lifecycle import observe_failure_state, public_log_reference


INVENTORY = Path(__file__).with_name('native_inventory.py').read_text()


def converged_preview(output):
    """The complete owning role preview, not runtime health alone, must agree."""
    _, marker, recap = output.rpartition('PLAY RECAP ')
    if not marker:
        return False
    rows = re.findall(r'(?m)^\S+\s+:\s+ok=\d+\s+changed=(\d+)\s+unreachable=(\d+)\s+failed=(\d+)'
                      r'\s+skipped=\d+\s+rescued=(\d+)\s+ignored=(\d+)\s*$', recap)
    return len(rows) == 1 and all(value == '0' for value in rows[0])


def _checkout_config(args, root, original, digest, consumer):
    """Verify the fixed helper's root-owned export; never use runner Git state."""
    import configparser
    import stat
    from installed_config import read_protected, check_public_main, verify
    from intent_install import source_repository
    head = args.consumer_revision
    require(isinstance(head, str) and re.fullmatch('[a-f0-9]{40}', head)
            and args.workflow_consumer_revision == head, 'LOCAL_CHECKOUT_REVISION_INVALID')
    compiled = compile_inputs(original)
    relative = compiled['relay_consumer_deployment_config_relative']
    require(relative and not Path(relative).is_absolute()
            and all(part not in ['', '.', '..'] for part in relative.split('/')),
            'LOCAL_CHECKOUT_CONFIG_PATH_INVALID')
    path = Path(args.config)
    stage = path
    for _ in relative.split('/'):
        stage = stage.parent
    require(path == stage / relative
            and stage.parent == Path(compiled['relay_production_local_apply_stage_root'])
            and re.fullmatch(head + r'\.[A-Za-z0-9]{8}', stage.name),
            'LOCAL_CHECKOUT_STAGE_INVALID')
    info = stage.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == info.st_gid == 0
            and stat.S_IMODE(info.st_mode) == 0o700, 'LOCAL_CHECKOUT_STAGE_UNSAFE')
    marker = stage / '.production-local-apply-head'
    marked, marker_stamp = read_protected(marker, {0o400}, group=0)
    require(marked == (head + '\n').encode(), 'LOCAL_CHECKOUT_REVISION_INVALID')
    raw, config_stamp = read_protected(path, {0o600}, group=0)
    git_root = stage / '.git'
    metadata = git_root.lstat()
    require(stat.S_ISDIR(metadata.st_mode) and metadata.st_uid == metadata.st_gid == 0
            and not metadata.st_mode & 0o022, 'LOCAL_CHECKOUT_GIT_UNSAFE')
    for entry in git_root.rglob('*'):
        metadata = entry.lstat()
        require(metadata.st_uid == metadata.st_gid == 0 and not metadata.st_mode & 0o022
                and (stat.S_ISDIR(metadata.st_mode) or stat.S_ISREG(metadata.st_mode) and metadata.st_nlink == 1),
                'LOCAL_CHECKOUT_GIT_UNSAFE')
    git_config, _ = read_protected(git_root / 'config', {0o600, 0o644}, group=0)
    parsed = configparser.ConfigParser(interpolation=None, strict=True)
    parsed.read_string(git_config.decode())
    allowed = {'repositoryformatversion': ['0'], 'bare': ['false'], 'filemode': ['true', 'false'],
               'logallrefupdates': ['true']}
    require(parsed.sections() == ['core'] and not parsed.defaults()
            and set(parsed['core']) <= set(allowed)
            and all(value in allowed[key] for key, value in parsed['core'].items()),
            'LOCAL_CHECKOUT_GIT_UNSAFE')
    require(not os.path.lexists(git_root / 'commondir')
            and not os.path.lexists(git_root / 'objects/info/alternates'),
            'LOCAL_CHECKOUT_GIT_UNSAFE')
    environment = {'HOME': '/nonexistent', 'PATH': '/usr/bin:/bin', 'GIT_CONFIG_NOSYSTEM': '1',
                   'GIT_CONFIG_GLOBAL': '/dev/null', 'GIT_OPTIONAL_LOCKS': '0'}
    def git(*arguments):
        return subprocess.run(['/usr/bin/git', '-c', 'core.fsmonitor=false', '-c', 'core.hooksPath=/dev/null',
            '-c', 'core.attributesfile=/dev/null', '-C', str(stage), *arguments], env=environment,
            capture_output=True, check=True, timeout=120).stdout
    require(git('rev-parse', 'HEAD^{commit}').strip().decode() == head
            and git('cat-file', 'blob', head + ':' + relative) == raw, 'LOCAL_CHECKOUT_CONFIG_UNPROVEN')
    desired = loads(raw.decode(), root)
    require(desired['environment']['namespace'] == original['environment']['namespace']
            and desired['environment']['localApply'] == original['environment']['localApply']
            and desired['target'] == original['target']
            and deployment_repository(desired) == deployment_repository(original)
            and desired['consumer']['owner'].casefold() == original['consumer']['owner'].casefold()
            and source_repository(desired) == source_repository(original)
            and desired['source'].get('revision', 'main') in ['main', args.expected_installed_head],
            'LOCAL_CHECKOUT_BINDING_INVALID')
    check_public_main(deployment_repository(original), head)
    _, checked_digest, checked_consumer = verify(root, args.expected_installed_head,
        expected_digest=digest, require_local_apply=False)
    require(checked_digest == digest and checked_consumer == consumer
            and read_protected(marker, {0o400}, group=0) == (marked, marker_stamp)
            and read_protected(path, {0o600}, group=0) == (raw, config_stamp),
            'LOCAL_CHECKOUT_INPUT_CHANGED')
    return raw, desired


def run(args, root, *, source_identity, apply_guard, release_guard, run_backend):
    timing_operation = str(uuid.uuid4())
    ordinary = getattr(args, 'ordinary_apply', False)
    ordinary_attempt = getattr(args, 'native_ordinary_attempt', None)
    apply_plan = None
    observe_failure_state(phase=args.phase)
    repairing = args.phase == 'repair'
    observe_failure_state(repair=repairing)
    repair_binding = None
    if repairing:
        # This explicit administrative path must not run privileged Git against
        # a model-owned checkout or linked/unproven Git administration.
        from native_reservation_recovery import protect_helper
        protect_helper(root)
    reservation_preparation = args.phase == 'prepare-reservation-recovery'
    preparation_unchanged = None
    retained_context = None
    if reservation_preparation:
        from native_reservation_recovery import bind
        # Verify the separately selected helper before using protected original
        # source as data/backend input. Never substitute its revision as target.
        from native_reservation_recovery import protect_helper
        protect_helper(root)
        helper_root = root
        helper_identity = source_identity(root)
        args, retained_context, retained_receipt, preparation_unchanged = bind(args, root)
        root = retained_context['source']
    original_consumer = retained_context['recoveryInputs']['consumerRevision'] if reservation_preparation else None
    original_receipt = retained_receipt if reservation_preparation else None
    if args.local_reconcile:
        require(os.geteuid() == 0, 'LOCAL_RECONCILE_ROOT_REQUIRED')
        from native_maintenance import installed
        from installed_config import read_protected
        from installed_config import verify as verify_snapshot
        context = installed(root)
        require(args.expected_installed_head == context['revision']
                and getattr(args, 'connection', None) in [None, 'local']
                and getattr(args, 'consumer_root', None) is None
                and re.fullmatch('[a-f0-9]{40}', args.workflow_consumer_revision or ''),
                'LOCAL_RECONCILE_BINDING_INVALID')
        original, digest, consumer = verify_snapshot(root, args.expected_installed_head, require_local_apply=False)
        policy = original['environment']['localApply'].get('source', 'checkout')
        if policy == 'installed':
            require(args.config == root.parent / 'deployment-config.json' and args.consumer_revision is None,
                    'LOCAL_RECONCILE_BINDING_INVALID')
            verified, digest, original_consumer = verify_snapshot(
                root, args.expected_installed_head, check_main=True,
                workflow_consumer_revision=args.workflow_consumer_revision)
            raw = read_protected(args.config, {0o600}, group=0)[0]
            config = loads(raw.decode(), root)
            require(hashlib.sha256(raw).hexdigest() == digest and config == verified,
                    'LOCAL_RECONCILE_SNAPSHOT_CHANGED')
            original_receipt = context['manifest'].get('gitConfigReceipt')
        else:
            require(policy == 'checkout', 'LOCAL_RECONCILE_POLICY_INVALID')
            raw, config = _checkout_config(args, root, original, digest, consumer)
            original_consumer = args.consumer_revision
        identity = json.loads(read_protected(root / '.relay-source.json', {0o644, 0o640, 0o600})[0])
    else:
        raw = (retained_context['recoveryInputs']['configRaw'].encode()
               if reservation_preparation else args.config.read_bytes())
        config = loads(raw.decode(), root)
        identity = (json.loads((root / '.relay-source.json').read_text())
                    if reservation_preparation else source_identity(root))
    values = compile_inputs(config)
    revision = identity['revision']
    observe_failure_state(requested=revision)
    input_require(args.resolved_revision in [None, revision], 'resolved-revision-mismatch')
    phase = args.phase
    if phase == 'validate':
        print('RELAY_DEPLOYMENT_CONFIG=PASS;runtime=native')
        return
    if phase in ['workflow-project', 'workflow-verify', 'workflow-deployment-project']:
        import workflow_projection as workflows
        def consumer_head():
            path = args.consumer_root
            input_require(path is not None, 'consumer-root')
            head = _git(path, 'rev-parse', 'HEAD^{commit}')
            input_require(re.fullmatch('[a-f0-9]{40}', head) and args.consumer_revision in [None, head], 'consumer-revision')
            input_require(not _git(path, 'status', '--porcelain', '--untracked-files=all'), 'clean-consumer')
            return head
        head = None
        if phase != 'workflow-deployment-project':
            head = consumer_head()
        if phase == 'workflow-verify':
            result = workflows.verify(config, revision, root, args.consumer_root, args.repository)
        else:
            input_require(args.authorize_workflow_projection, 'explicit-workflow-projection')
            if phase == 'workflow-deployment-project':
                input_require(args.consumer_root is None and args.repository is None,
                              'deployment-projection-inputs')
                output = args.projection_output
                input_require(output is not None and not output.resolve().is_relative_to(root.resolve())
                    and (args.consumer_root is None or not output.resolve().is_relative_to(args.consumer_root.resolve())),
                    'projection-output-outside-checkouts')
                result = workflows.project_deployment(config, revision, root, args.projection_output)
            else:
                result = workflows.project_result(config, revision, root, args.consumer_root, args.repository)
            result.pop('manifest', None)
            result.update(schemaVersion=1, kind='deployment' if phase == 'workflow-deployment-project' else 'consumer',
                repository=config['environment']['localApply']['repository'] if phase == 'workflow-deployment-project'
                           else deployment_repository(config, args.repository),
                productRevision=revision, sourceRepository=config['source']['repository'],
                configSha256=hashlib.sha256(raw).hexdigest())
            if head is not None:
                result['consumerRevision'] = head
            print('RELAY_WORKFLOW_PROJECTION_RESULT=' + json.dumps(result, sort_keys=True), flush=True)
        print(f'RELAY_WORKFLOW_PROJECTION=PASS;revision={revision};consumer={head}', flush=True)
        print('RELAY_DEPLOYMENT_RESULT=PASS;phase=' + phase)
        return
    if phase == 'owner-lifecycle-bootstrap':
        require(args.authorize_owner_lifecycle_bootstrap and args.connection == 'local', 'BOOTSTRAP_AUTHORITY_REQUIRED')
        from owner_lifecycle_bootstrap import bootstrap
        print('RELAY_OWNER_LIFECYCLE_BOOTSTRAPPED=' + bootstrap(config, revision))
        return
    require(phase in ['install', 'bootstrap', 'apply', 'upgrade', 'check', 'post-check', 'inventory', 'diagnose', 'runner-enable', 'runner-register', 'repair'],
            'RETIRED_OR_UNSUPPORTED_PHASE')
    require(phase != 'upgrade' or args.authorize_upgrade, 'UPGRADE_AUTHORITY_REQUIRED')
    require(phase != 'bootstrap' or args.authorize_bootstrap, 'BOOTSTRAP_AUTHORITY_REQUIRED')
    target = dict(config['target'])
    if args.local_reconcile:
        target['connection'] = 'local'
    elif args.connection:
        target['connection'] = args.connection
    require(not ordinary or os.geteuid() == 0 and target.get('connection') == 'local'
            and phase == 'install' and not repairing and not reservation_preparation,
            'ORDINARY_APPLY_OWNER_LOCAL_INSTALL_REQUIRED')
    require(ordinary_attempt is None or ordinary and type(ordinary_attempt) is int and ordinary_attempt > 0,
            'ORDINARY_APPLY_DISPATCH_INVALID')
    key = Path(target.get('identityFile', '/unused-local-identity')).expanduser()
    qualify_identity(target, key)
    namespace = config['environment']['namespace']

    def target_command(argv, data=None, timeout=330):
        started = time.monotonic()
        result = run_target(target, key, list(map(str, argv)), input=json.dumps(data) if data is not None else None,
                            timeout=timeout, local=target.get('connection') == 'local' and os.geteuid() == 0)
        module = Path(str(argv[-1])).name
        phase = ('native-' + str(data['action']) if module == 'native_transition.py' and isinstance(data, dict)
                 else 'native-preflight' if module == 'native_preflight.py'
                 else 'native-runtime' if module == 'verify' else 'native-transport')
        print('RELAY_APPLY_TIMING=operation=' + timing_operation + ';phase=' + phase
              + ';wall_ms=' + str(round((time.monotonic() - started) * 1000)), flush=True)
        if result.returncode:
            try:
                require(False, 'TARGET_OPERATION_UNPROVEN_INSPECT_ORIGINAL_LOG')
            except ValueError as error:
                raise error from subprocess.CalledProcessError(result.returncode, 'fixed-native-target-operation',
                    output=result.stdout, stderr=result.stderr)
        require(len(result.stdout.encode()) <= 1048576, 'TARGET_RESULT_OVERSIZED')
        return json.loads(result.stdout)

    def inventory():
        if reservation_preparation or repairing:
            # This route is already root/local, host-qualified and bound to the
            # protected original pair. Avoid an unrelated strict remote reader
            # rejecting the one known partial publication before repair starts.
            from native_inventory import inventory as observe_inventory
            result = observe_inventory(namespace, config['environment']['generalRunner']['name'],
                values['relay_production_runner_service_name'],
                root=retained_context['install'].parent.parent if reservation_preparation else Path('/'),
                recovery_operation=recover)
        else:
            result = target_command(['/usr/bin/python3', '-I', '-c', INVENTORY],
                                  {'namespace': namespace, 'pool': config['environment']['generalRunner']['name'],
                                   'productionService': values['relay_production_runner_service_name']})
        production = result.get('productionService', values['relay_production_runner_service_name'])
        require(production in ['relay-runner.service', namespace+'-runner.service'], 'PRODUCTION_IDENTITY_UNPROVEN')
        values.update(relay_runner_service_name=production, relay_production_runner_service_name=production)
        return result

    if phase in ['inventory', 'diagnose']:
        print('RELAY_NATIVE_INVENTORY=' + json.dumps(inventory(), sort_keys=True))
        return
    if phase in ['check', 'post-check']:
        observed = inventory()
        observe_failure_state(installed=observed['revision'], active_effect='not-entered')
        require(observed['revision'] == revision, 'INSTALLED_REVISION_MISMATCH')
        result = target_command(['/opt/' + namespace + '/relay-native-maintenance', 'verify'])
        require(result == {'status': 'NATIVE_RUNTIME_VERIFIED', 'revision': revision}, 'FINAL_PROOF_UNPROVEN')
        print('RELAY_DEPLOYMENT_RESULT=PASS;phase=' + phase + ';runtime=native;revision=' + revision)
        return
    receipt = original_receipt or _receipt(args, config, root, identity, raw)
    if repairing:
        from native_repair import Binding
        repair_binding = Binding(args, root, identity, raw, config, receipt)
    if phase in ['runner-enable', 'runner-register']:
        require(getattr(args, 'authorize_' + phase.replace('-', '_')), 'RUNNER_AUTHORITY_REQUIRED')
        guard = apply_guard(target, key, namespace)
        try:
            observed = inventory()
            require(observed['revision'] == revision and not observed['operationPending'], 'RUNNER_INSTALLED_STATE_UNPROVEN')
            require(target_command(['/opt/' + namespace + '/relay-native-maintenance', 'verify']) ==
                    {'status': 'NATIVE_RUNTIME_VERIFIED', 'revision': revision}, 'FINAL_PROOF_UNPROVEN')
            if phase == 'runner-register':
                import getpass
                from runner_registration import register_runner
                token = getpass.getpass('Temporary Production Runner registration token: ') if sys.stdin.isatty() else sys.stdin.readline(4098).rstrip('\r\n')
                print(register_runner(target, key, values, revision, token or None, guard))
                token = None
            else:
                result = run_target(target, key, ['/opt/' + namespace + '/relay-runner-enable-start'], timeout=90)
                require(result.returncode == 0 and result.stdout.endswith('RELAY_PRODUCTION_RUNNER_ACTIVE\n'), 'RUNNER_ACTIVATION_UNPROVEN')
            print('RELAY_DEPLOYMENT_RESULT=PASS;phase=' + phase + ';runtime=native')
        finally:
            release_guard(guard)
        return
    # Keep one original operation for an explicitly authorized interrupted Apply.
    recover = args.install_recovery_operation if args.authorize_install_recovery else (
        args.lifecycle_recovery_operation if args.authorize_lifecycle_recovery else None)
    if repairing:
        recover = None if repair_binding.completed else repair_binding.original['operationId']
    require(not args.authorize_install_recovery or recover is not None, 'RECOVERY_IDENTITY_REQUIRED')
    require(not args.authorize_install_recovery or args.install_recovery_target == revision,
            'RECOVERY_TARGET_REQUIRED')
    from managed_pool_transport import preflight_pool, maintain_pool, maintain_reserved_pool, reconcile_pool
    reservation_token = None
    if args.native_reservation_attempt is not None:
        require(os.geteuid() == 0 and target.get('connection') == 'local'
                and args.native_reservation_attempt > 0
                and config['environment']['localApply'].get('poolReservation') == 'same-run-v1'
                and receipt.get('workflow_run_id') is not None, 'NATIVE_RESERVATION_BINDING_REQUIRED')
        from git_intent import read_token
        reservation_token = read_token(sys.stdin.buffer)
    ordinary_token = None
    if ordinary_attempt is not None:
        require(args.native_reservation_attempt is None and receipt.get('workflow_run_id') is not None,
                'ORDINARY_APPLY_DISPATCH_INVALID')
        from git_intent import read_token
        ordinary_token = read_token(sys.stdin.buffer)
    with ExitStack() as stack:
        lock_started = time.monotonic()
        guard = apply_guard(target, key, namespace)
        stack.callback(release_guard, guard)
        pool_namespace = 'codex-relay-pool-' + config['environment']['generalRunner']['name']
        pool_guard = apply_guard(target, key, pool_namespace)
        stack.callback(release_guard, pool_guard)
        print('RELAY_APPLY_TIMING=operation=' + timing_operation + ';phase=native-locks;wall_ms='
              + str(round((time.monotonic() - lock_started) * 1000)), flush=True)
        observed = inventory()
        observe_failure_state(installed=observed['revision'], active_effect='not-entered')
        native_services = {'productionRunner': values['relay_production_runner_service_name']}
        if args.expected_installed_head:
            require(observed['revision'] == args.expected_installed_head, 'STARTING_INSTALLATION_CHANGED')
        require(phase != 'apply' or observed['revision'] in [None, revision], 'REVISION_CHANGE_REQUIRES_UPGRADE_OR_INSTALL')
        if repairing:
            repair_binding.unchanged()
            if repair_binding.completed:
                from native_repair import verify_result
                print('RELAY_OWNER_LIFECYCLE_RESULT=' + json.dumps(verify_result(repair_binding), sort_keys=True), flush=True)
                return
            require(observed['operationPending'] and observed['operation'] == {
                key: repair_binding.original[key] for key in ['schemaVersion', 'operationId', 'target_head', 'configSha256']},
                'REPAIR_PENDING_CHANGED')
        else:
            require(not observed['operationPending'] or observed['operation'] == {
                'schemaVersion': '2', 'operationId': recover, 'target_head': revision,
                'configSha256': hashlib.sha256(raw).hexdigest()}, 'PENDING_INSPECT_BEFORE_RECOVERY')
            require(recover is None or observed['operationPending'], 'RECOVERY_RECORD_MISSING')
        require(reservation_token is None or observed['pool'], 'NATIVE_RESERVATION_POOL_REQUIRED')
        if ordinary:
            require(recover is None and not observed['operationPending'] and observed['pool'],
                    'ORDINARY_APPLY_REQUIRES_SETTLED_NATIVE_POOL')
            from native_apply_plan import select, pool_guard as acquire_pool_guard, verify_pool
            from native_maintenance import installed
            original = installed('/opt/' + namespace + '/current/reviewed-source')
            apply_plan = select(original, {'source': root, 'revision': revision, 'config': config})
            require('runner' not in apply_plan['components'],
                    'ORDINARY_RUNNER_MAINTENANCE_REQUIRED_USE_ADMIN_INSTALL')
            descriptor = acquire_pool_guard(config, root)
            stack.callback(os.close, descriptor)
            values['relay_native_components'] = apply_plan['components']
            values['relay_native_component_revisions'] = {'broker': apply_plan['brokerRevision']}

        def verify_ordinary_pool(source, retained=None):
            if not ordinary:
                return
            started = time.monotonic()
            require(guard.poll() is None and pool_guard.poll() is None, 'DEPLOYMENT_GUARD_LOST')
            verify_pool(config, source, workflow=({'config_repository': receipt['config_repository'],
                'config_sha': receipt['config_sha'], 'workflow_run_id': receipt['workflow_run_id'],
                'workflow_run_attempt': ordinary_attempt} if ordinary_attempt is not None else None),
                token=ordinary_token, retained=retained)
            print('RELAY_APPLY_TIMING=operation=' + timing_operation + ';phase=native-pool-proof;wall_ms='
                  + str(round((time.monotonic() - started) * 1000)), flush=True)
        def pool_maintenance(action, operation_id, reader=None):
            if repairing:
                from native_repair import maintain_pool as repair_pool
                selection = {'source': str(root), 'helperRevision': revision,
                             'recoveryOperation': repair_binding.value['operationId']}
                return repair_pool(repair_binding, action, guard, pool_guard, selection)
            if reservation_preparation:
                preparation_unchanged()
                return maintain_reserved_pool(config, operation_id, action, guard, pool_guard, root,
                    None, None, maintenance_reader={'source': str(helper_root),
                        'helperRevision': helper_identity['revision'], 'recoveryOperation': recover}, released=True)
            if reservation_token is None:
                return maintain_pool(target, key, config, operation_id, action, guard,
                                     extra_guard=pool_guard, maintenance_reader=reader)
            return maintain_reserved_pool(config, operation_id, action, guard, pool_guard, root,
                {'config_repository': receipt['config_repository'], 'config_sha': receipt['config_sha'],
                 'workflow_run_id': receipt['workflow_run_id'], 'workflow_run_attempt': args.native_reservation_attempt},
                reservation_token, maintenance_reader=reader)
        if reservation_preparation:
            observe_failure_state(phase='reservation-preparation', active_effect='possible')
            preparation_unchanged()
            # Settle the old holders before package acquisition or backend effects.
            pool_maintenance('pause', recover, {'source': str(root)})
            pool_maintenance('drain', recover, {'source': str(root)})
        import yaml
        defaults = yaml.safe_load((root / 'deploy/ansible/group_vars/all.yml').read_text())
        from apt_preflight import __file__ as apt_source
        print('RELAY_NATIVE_PROGRESS=package-preflight;target=' + revision, flush=True)
        apt_started = time.monotonic()
        apt = target_command(['/usr/bin/python3', '-I', '-c', Path(apt_source).read_text()],
                             {'packages': list(dict.fromkeys([*defaults['relay_base_packages'], 'python3-apt']))}, timeout=570)
        require(apt.get('status') == 'PASS', 'APT_PREREQUISITES_UNPROVEN')
        print('RELAY_APPLY_TIMING=operation=' + timing_operation + ';phase=native-apt;wall_ms='
              + str(round((time.monotonic() - apt_started) * 1000)), flush=True)
        if apt.get('warningCount'):
            print('RELAY_DEPLOYMENT_WARNING=apt-acquisition-warnings;count=' + str(apt['warningCount']), flush=True)
        with tempfile.TemporaryDirectory(prefix='relay-native-install-') as temporary:
            work = Path(temporary)
            archive = work / 'source.tar'
            if not args.local_reconcile and not reservation_preparation:
                with archive.open('wb') as stream:
                    subprocess.run(['git', '-c', 'core.hooksPath=/dev/null', '-C', str(root), 'archive', revision],
                                   stdout=stream, check=True)
            config_sha = hashlib.sha256(raw).hexdigest()
            values.update({'relay_review_root': str(root), 'relay_source_identity': identity,
                'relay_source_archive': '' if args.local_reconcile or reservation_preparation else str(archive), 'relay_requested_revision': (retained_context['recoveryInputs']['requestedRevision']
                    if reservation_preparation else args.requested_revision or revision),
                'relay_consumer_revision': original_consumer if args.local_reconcile or reservation_preparation else args.consumer_revision or receipt.get('config_sha'),
                'relay_deployment_profile': 'production', 'relay_upgrade_lifecycle_managed': True,
                'relay_runner_service_state_management': 'preserve', 'relay_runner_service_enabled': False,
                'relay_runner_registration_enabled': False, 'relay_runner_registration_authorized': False,
                'relay_installed_deployment_config': raw.decode(), 'relay_installed_deployment_config_sha256': config_sha,
                'relay_git_config_receipt': receipt,
                'relay_deployment_contract': json.loads((root / 'deploy/installation-contract.json').read_text()),
                'relay_deployment_source': expected_locator(config, revision, receipt if receipt.get('config_sha') else None,
                                                           raw if receipt.get('config_sha') else None),
                'relay_compatibility_links': [],
                'relay_native_target': revision})
            values['relay_native_services'] = native_services
            # Stage already protects this complete exact Native source. Both
            # Git and owner-file recovery must survive failure before current
            # moves, retaining their separate original installed-source binding.
            values['relay_owner_lifecycle_recovery_root'] = '/opt/' + namespace + '/releases/' + revision + '/reviewed-source'
            logs = args.log_root
            logs.mkdir(parents=True, exist_ok=True, mode=0o700)
            descriptor, name = tempfile.mkstemp(prefix='relay-' + revision[:12] + '-native-', suffix='.log', dir=logs)
            log_path = Path(name)
            observe_failure_state(log=public_log_reference(log_path))
            with os.fdopen(descriptor, 'w') as log:
                def backend(selected, *, check=False, syntax=False):
                    require(guard.poll() is None and pool_guard.poll() is None, 'DEPLOYMENT_GUARD_LOST')
                    values['relay_native_phase'] = selected
                    host = {**connection_vars(target, key), **values}
                    if check:
                        # The signed APT acquisition above owns package proof,
                        # including apt's implicitly bootstrapped Python binding.
                        # Ansible apt --check cannot bootstrap that binding on a
                        # supported fresh Debian host. Keep preview read-only;
                        # ordinary Apply retains its existing automatic setup.
                        host['relay_manage_base_packages'] = False
                    inventory_path = work / 'inventory.json'
                    inventory_path.write_text(json.dumps({'all': {'children': {'relay': {'hosts': {target['host']: host}}}}}))
                    env = {**os.environ, 'ANSIBLE_CONFIG': str(root / 'deploy/ansible/ansible.cfg'),
                           'ANSIBLE_NOCOLOR': '1', 'PYTHONDONTWRITEBYTECODE': '1',
                           'RELAY_TIMING_OPERATION': timing_operation}
                    argv = ['ansible-playbook', '-i', str(inventory_path), str(root / 'deploy/ansible/site.yml')]
                    if check:
                        argv.append('--syntax-check' if syntax else '--check')
                    log.flush()
                    before = log.tell()
                    started = time.monotonic()
                    result = run_backend(argv, root / 'deploy/ansible', env, log, guard, pool_guard)
                    print('RELAY_APPLY_TIMING=operation=' + timing_operation + ';phase=native-'
                        + ('preview' if check else selected) + ';wall_ms='
                        + str(round((time.monotonic() - started) * 1000)), flush=True)
                    require(result == 0, 'BACKEND_FAILED_INSPECT_PRIVATE_LOG')
                    log.flush()
                    with log_path.open('rb') as preview:
                        preview.seek(before)
                        return check and not syntax and converged_preview(preview.read().decode(errors='replace'))
                observe_failure_state(phase='stage')
                print('RELAY_NATIVE_PROGRESS=stage;target=' + revision, flush=True)
                backend('stage')
                source = '/opt/' + namespace + '/releases/' + revision + '/reviewed-source'
                if not reservation_preparation:
                    observe_failure_state(phase='upgrade-preflight')
                    print('RELAY_NATIVE_PROGRESS=upgrade-preflight;target=' + revision, flush=True)
                    prepared = target_command(['/usr/bin/python3', '-I', source + '/deploy/native_preflight.py'],
                        {'action': 'inspect', 'config': config, 'revision': revision,
                         'fresh': observed['revision'] is None,
                         **({'ordinary': True} if ordinary else {}),
                         'tokenSupplied': bool(os.environ.get('CODEX_ACCESS_TOKEN')),
                         'defaults': {key: defaults[key] for key in ['relay_codex_cli_version',
                             'relay_codex_installer_url', 'relay_runner_package_version',
                             'relay_runner_package_sha256']}}, timeout=1800)
                    require(prepared.get('status') == 'NATIVE_PREFLIGHT_VERIFIED' and prepared.get('revision') == revision,
                            'UPGRADE_PREFLIGHT_UNPROVEN_OLD_INSTALLATION_RETAINED')
                    if ordinary:
                        require(prepared.get('applyPlan') == apply_plan, 'ORDINARY_APPLY_PLAN_CHANGED')
                        print('RELAY_NATIVE_APPLY_PLAN=' + json.dumps(apply_plan, sort_keys=True), flush=True)
                    values['relay_prepared_codex_package'] = prepared.get('preparedCli') or ''
                    if prepared.get('deferredCli'):
                        print('RELAY_NATIVE_PREFLIGHT_PENDING=cli-package;requires=normal-fresh-base-package-setup', flush=True)
                    preview_complete = (backend('apply', check=True, syntax=observed['revision'] is None)
                        if apply_plan is None or apply_plan['components'] else True)
                reader = ({'source': str(root), 'helperRevision': revision, 'recoveryOperation': recover}
                    if repairing else {'source': str(helper_root), 'helperRevision': helper_identity['revision'],
                           'recoveryOperation': recover} if reservation_preparation else {'source': source})
                preflight_options = {'repair_binding': repair_binding} if repairing else {}
                if ordinary:
                    verify_ordinary_pool(source)
                else:
                    print(preflight_pool(target, key, config, guard, extra_guard=pool_guard,
                                         maintenance_reader=reader, **preflight_options), flush=True)
                if repairing:
                    provision_continuation = repair_binding.pool_provision is not None and observed['pool']
                    if provision_continuation:
                        current = repair_binding.observed_context()
                        require(preview_complete and current['revision'] == revision
                            and current['configRaw'].encode() == raw,
                            'REPAIR_FIRST_PROVISION_RESOURCE_CONVERGENCE_UNPROVEN')
                    desired_inputs = {'configRaw': raw.decode(), 'receipt': receipt,
                        'consumerRevision': values['relay_consumer_revision'],
                        'requestedRevision': values['relay_requested_revision']}
                    correction = repair_binding.activate(desired_inputs)
                    recover = correction['operationId']
                    print('RELAY_REPAIR_PENDING=operation=' + recover + ';failed=' + args.repair_failed_operation
                        + ';target=' + revision + ';config_sha256=' + config_sha
                        + ';next=repeat-exact-owner-repair', flush=True)
                    if provision_continuation:
                        # The exact prior backend is fully converged, including
                        # prepared inactive resources. Resume only the existing
                        # first-creation owner, without running Apply around live
                        # newly created listeners or resnapshotting their intent.
                        from native_repair import verify_apps, verify_result
                        observe_failure_state(phase='first-provision-runtime-verification')
                        require(target_command(['/opt/' + namespace + '/relay-native-maintenance', 'verify']) ==
                            {'status': 'NATIVE_RUNTIME_VERIFIED', 'revision': revision}, 'FINAL_PROOF_UNPROVEN')
                        verify_apps(repair_binding)
                        observe_failure_state(phase='pool-first-provision-continuation', active_effect='possible')
                        reconcile_pool(target, key, config, revision, guard, extra_guard=pool_guard,
                                       config_digest=config_sha)
                        verify_result(repair_binding, pending=True, apps_verified=True)
                        require(target_command(['/usr/bin/python3', '-I', source + '/deploy/native_transition.py'],
                            {'action': 'complete', 'config': config, 'revision': revision, 'operationId': recover}) ==
                            {'status': 'NATIVE_INSTALLATION_VERIFIED', 'revision': revision}, 'COMPLETION_PROOF_UNPROVEN')
                        print('RELAY_OWNER_LIFECYCLE_RESULT=' + json.dumps(repair_binding.result(), sort_keys=True), flush=True)
                        return
                prepare_source = str(helper_root) if reservation_preparation else source
                observe_failure_state(phase='prepare', active_effect='possible')
                operation = target_command(['/usr/bin/python3', '-I', prepare_source + '/deploy/native_transition.py'],
                    {'action': 'prepare', 'config': config, 'configSha256': config_sha, 'revision': revision,
                     'recover': recover, 'nativeServices': native_services,
                     **({'applyPlan': apply_plan} if ordinary else {}),
                     **({'repair': True} if repairing else {}),
                     **({'recoveryHelper': {'revision': helper_identity['revision'], 'operationId': recover}}
                        if reservation_preparation else {}),
                     'desiredInputs': {'configRaw': raw.decode(), 'receipt': receipt,
                         'consumerRevision': values['relay_consumer_revision'],
                         'requestedRevision': values['relay_requested_revision']}})
                from native_operation import validate as validate_operation
                validate_operation(operation)
                require(operation['target_head'] == revision and operation['configSha256'] == config_sha
                        and recover in [None, operation['operationId']], 'PREPARE_PROOF_UNPROVEN')
                operation_id = operation['operationId']
                if observed['pool'] and not ordinary:
                    for action in ['pause', 'drain']:
                        observe_failure_state(phase='pool-' + action)
                        print('RELAY_NATIVE_PROGRESS=pool-' + action + ';target=' + revision, flush=True)
                        pool_maintenance(action, operation_id, reader)
                values['relay_native_operation'] = operation
                from native_maintenance import desired_service_intent
                proxy = desired_service_intent(operation, config).get(namespace + '-owner-app-server-proxy.socket')
                if proxy is not None:
                    values['relay_owner_app_server_proxy_active_intent'] = proxy['active']
                    values['relay_owner_app_server_proxy_enabled_intent'] = proxy['enabled']
                observe_failure_state(phase='repair-apply' if repairing else 'apply')
                print('RELAY_NATIVE_PROGRESS=apply;target=' + revision, flush=True)
                if reservation_preparation:
                    pool_maintenance('verify', operation_id, reader)
                backend('apply')
                if reservation_preparation:
                    preparation_unchanged()
                    pool_maintenance('verify', operation_id, reader)
                observe_failure_state(phase='activation')
                require(target_command(['/usr/bin/python3', '-I', source + '/deploy/native_transition.py'],
                               {'action': 'activate', 'config': config, 'revision': revision,
                                **({'components': apply_plan['components']} if ordinary else {}),
                                'nativeServices': native_services}) ==
                        {'status': 'NATIVE_SERVICES_ACTIVATED', 'revision': revision}, 'ACTIVATION_PROOF_UNPROVEN')
                observe_failure_state(phase='runtime-verification')
                require(target_command(['/opt/' + namespace + '/relay-native-maintenance', 'verify']) ==
                        {'status': 'NATIVE_RUNTIME_VERIFIED', 'revision': revision}, 'FINAL_PROOF_UNPROVEN')
                if repairing:
                    from native_repair import verify_apps
                    observe_failure_state(phase='services-and-apps-verification')
                    verify_apps(repair_binding)
                if reservation_preparation:
                    preparation_unchanged()
                    # Eligibility restoration still belongs to the original
                    # pool recovery, after actual runtime health. The Native
                    # deployment record remains pending for fresh workflow proof.
                    pool_maintenance('recover-reservation', operation_id)
                    preparation_unchanged()
                    print('RELAY_RESERVATION_RECOVERY=RUNTIME_PREPARED;operation=' + operation_id
                          + ';helper=' + helper_identity['revision']
                          + ';target=' + revision + ';deployment=pending', flush=True)
                    return
                if ordinary:
                    verify_ordinary_pool(source, operation)
                elif observed['pool']:
                    for action in ['restart', 'resume']:
                        observe_failure_state(phase='pool-' + action)
                        pool_maintenance(action, operation_id)
                else:
                    observe_failure_state(phase='pool-reconcile')
                    reconcile_pool(target, key, config, revision, guard, extra_guard=pool_guard,
                                   config_digest=config_sha)
                if repairing:
                    from native_repair import verify_result
                    observe_failure_state(phase='repair-final-verification')
                    verify_result(repair_binding, pending=True, apps_verified=True)
                observe_failure_state(phase='completion')
                require(target_command(['/usr/bin/python3', '-I', source + '/deploy/native_transition.py'],
                    {'action': 'complete', 'config': config, 'revision': revision, 'operationId': operation_id}) ==
                    {'status': 'NATIVE_INSTALLATION_VERIFIED', 'revision': revision}, 'COMPLETION_PROOF_UNPROVEN')
                if repairing:
                    print('RELAY_OWNER_LIFECYCLE_RESULT=' + json.dumps(repair_binding.result(), sort_keys=True), flush=True)
                else:
                    print('RELAY_DEPLOYMENT_RESULT=PASS;phase=install;runtime=native;revision=' + revision
                          + ';operation=' + operation_id, flush=True)
