#!/usr/bin/env python3
"""Read actual installed Native infrastructure and pre-withdrawal obligations.

The fixed installed wrapper exposes only verify/idle. The selected installer
can inspect an original release through --installed-source during direct upgrade.
No action launches work, creates admission or synthesizes execution readiness.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import time

if __name__ == '__main__':
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from native_operation import protected, require, stamp
from source_verification import ProtectedFiles, git_tree_identity


def command(argv, *, input=None, timeout=60, codes=(0,)):
    result = subprocess.run(argv, input=input, capture_output=True, timeout=timeout,
                            env={'PATH': '/usr/bin:/bin', 'LANG': 'C', 'LC_ALL': 'C'})
    require(result.returncode in codes, 'NATIVE_COMMAND_UNPROVEN')
    return result


def service(unit):
    require(re.fullmatch(r'[A-Za-z0-9_.@-]+[.](?:service|socket|timer)', unit or ''), 'UNIT_INVALID')
    result = command(['/usr/bin/systemctl', 'show', unit,
        '--property=LoadState,ActiveState,SubState,MainPID,UnitFileState,FragmentPath,ControlGroup,ControlPID,User,Group'], codes=(0, 4))
    return dict(row.split('=', 1) for row in result.stdout.decode().splitlines() if '=' in row)


def installed(source, *, current_required=True, recovery_operation=None):
    """The installed source/configuration are evidence, never desired inputs."""
    source = Path(source).resolve(strict=True)
    revision, release = source.parent.name, source.parent
    install = release.parent.parent
    require(source.name == 'reviewed-source' and release.parent.name == 'releases'
            and re.fullmatch('[a-f0-9]{40}', revision), 'INSTALLED_SOURCE_INVALID')
    protected(install, directory=True)
    current = install / 'current'
    binding = current.lstat() if current_required else None
    if current_required:
        require(stat.S_ISLNK(binding.st_mode) and binding.st_uid == 0
                and current.resolve(strict=True) == release, 'INSTALLED_CURRENT_CHANGED')
    files = ProtectedFiles()
    manifest_raw = files.read(str(release / 'artifact-manifest.json'))
    source_raw = files.read(str(source / '.relay-source.json'))
    config_raw = files.read(str(release / 'deployment-config.json'), modes={0o600})
    manifest, identity, config = map(json.loads, (manifest_raw, source_raw, config_raw))
    if recovery_operation is not None:
        from native_operation import read, read_inputs, lineage, configuration_evidence
        require(re.fullmatch(r'[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}', recovery_operation),
                'RECOVERY_OPERATION_INVALID')
        operation_path = install.parent.parent / 'var/lib' / (install.name + '-production-operation.json')
        operation = read(operation_path)
        require(operation['operationId'] == recovery_operation
                and revision in [operation['previousRevision'], *[item['target_head'] for item in lineage(operation)]],
                'RECOVERY_OPERATION_CHANGED')
        original_inputs = read_inputs(operation_path, operation)
        if manifest.get('deploymentConfigSha256') != hashlib.sha256(config_raw).hexdigest():
            evidence = configuration_evidence(operation_path, operation)
            known = [raw for target, raw in evidence if target == revision]
            matching = [raw for raw in known if manifest.get('deploymentConfigSha256') == hashlib.sha256(raw.encode()).hexdigest()]
            require(manifest.get('runtime') == 'native' and original_inputs is not None
                    and config_raw.decode() in known and len(set(matching)) == 1,
                    'RECOVERY_PUBLICATION_PAIR_UNPROVEN')
            # This exact interrupted source-owned write has the desired leaf
            # and previous manifest. Read the verified previous context for
            # inactivity; never publish a guessed manifest or report final health.
            config_raw = matching[0].encode()
            config = json.loads(config_raw)
            if config['environment']['localApply'].get('source') == 'git':
                from git_source_locator import operation_receipt
                operation_receipt(config, revision, manifest.get('gitConfigReceipt'), config_raw)
            else:
                previous_receipt = manifest.get('gitConfigReceipt')
                repository = config['source']['repository'].removeprefix('https://github.com/').removeprefix(
                    'git@github.com:').removesuffix('.git')
                require(isinstance(previous_receipt, dict)
                        and previous_receipt.get('product_sha') == revision
                        and previous_receipt.get('product_repository') == repository
                        and previous_receipt.get('config_sha256') == hashlib.sha256(config_raw).hexdigest(),
                        'RECOVERY_PUBLICATION_PAIR_UNPROVEN')
    require(all(manifest.get(key) == revision for key in ['commit', 'installedRevision', 'resolvedRevision'])
            and identity.get('revision') == revision and manifest.get('gitTree') == identity.get('tree')
            and manifest.get('deploymentConfigSha256') == hashlib.sha256(config_raw).hexdigest()
            and config.get('environment', {}).get('namespace') == install.name, 'INSTALLED_IDENTITY_UNPROVEN')
    aliases = {alias: str(source / target)
               for alias, target in config['environment'].get('compatibilityLinks', {}).items()}
    require(git_tree_identity(files, str(source), aliases=aliases,
                generated=historical_generated(files, source, config, manifest)) == identity['tree'],
            'INSTALLED_SOURCE_TREE_CHANGED')
    require(not current_required or stamp(current.lstat()) == stamp(binding), 'INSTALLED_CURRENT_CHANGED')
    return {'install': install, 'release': release, 'source': source, 'revision': revision,
            'manifest': manifest, 'config': config, 'configRaw': config_raw.decode()}


def historical_generated(files, source, config, manifest):
    """Prove the old consumer smoke as an exact data-only template projection.

    The historical installer writes this one 0644 leaf beside its Git archive.
    Its template remains in the verified Git tree. Never evaluate installed
    Jinja/Python; only replace the three original literal path/user tokens.
    """
    name = 'consumer-general-runner-smoke.mjs'
    if manifest.get('runtime') == 'native' or not os.path.lexists(source / name):
        return {}
    namespace = config['environment']['namespace']
    user = config['environment']['generalRunner']['user']
    require(re.fullmatch('[a-z][a-z0-9-]{0,30}', namespace)
            and re.fullmatch('[a-z][a-z0-9-]{0,30}', user), 'LEGACY_GENERATED_BINDING_UNPROVEN')
    template = files.read(str(source / 'deploy/ansible/roles/relay_controller/templates/general-runner-smoke.mjs.j2'))
    for token, value in {'relay_general_runner_user': user, 'relay_install_root': '/opt/' + namespace,
                         'relay_release_root': '/opt/' + namespace + '/releases'}.items():
        template = template.replace(('{{ ' + token + ' }}').encode(), value.encode())
    require(b'{{' not in template and b'{%' not in template, 'LEGACY_GENERATED_TEMPLATE_UNPROVEN')
    return {name: template}


def legacy_obligations(context):
    """Only a genuine frozen installed reader can account for old attempts."""
    source, install = context['source'], context['install']
    legacy = source / 'controller/src/admission-cli.mjs'
    if context['manifest'].get('runtime') == 'native' or not legacy.exists():
        return None
    protected(legacy)
    # Native runtime convergence may already have published the new consumer
    # while current still selects the original release. The original fixed
    # helper follows current/global config, so use the same frozen parser and
    # archived original consumer as the cutover itself.
    from native_transition import legacy_call
    value = legacy_call(context, 'status')
    require(isinstance(value, dict) and value.get('phase') in ['open', 'quiesced', 'drained']
            and all(isinstance(value.get(key), list) and all(type(run) is int and run > 0 for run in value[key])
                    for key in ['active', 'unknown']), 'LEGACY_OBLIGATIONS_UNPROVEN')
    require(not value['active'] and not value['unknown'], 'LEGACY_OBLIGATIONS_UNSETTLED')
    # The deployment record independently protects an interrupted installation;
    # a terminal/open historical Task inventory cannot waive it.
    record = Path('/var/lib') / (install.name + '-production-operation.json')
    if os.path.lexists(record):
        from native_operation import read
        operation = read(record)
        require(operation['previousRevision'] == context['revision']
                    and (value['phase'] == 'open' or value.get('operationId') ==
                         __import__('native_operation').settlement_operation(operation)),
                'LEGACY_DEPLOYMENT_OPERATION_UNSETTLED')
    else:
        require(value['phase'] == 'open', 'LEGACY_DEPLOYMENT_OPERATION_UNSETTLED')
    return {'revision': context['revision'], 'phase': value['phase'], 'active': [], 'unknown': []}


def transition_policy(context):
    legacy = legacy_obligations(context)
    # During this same direct upgrade the original verified release remains
    # the policy source even after current selects Native. This uses the
    # existing deployment operation's original revision, never another ledger.
    if legacy is None:
        record = Path('/var/lib') / (context['install'].name + '-production-operation.json')
        if record.exists():
            from native_operation import read
            previous = read(record)['previousRevision']
            if previous != 'none' and previous != context['revision']:
                source = context['install'] / 'releases' / previous / 'reviewed-source'
                files = ProtectedFiles()
                old_config = files.read(str(source.parent / 'deployment-config.json'), modes={0o600})
                old_manifest = json.loads(files.read(str(source.parent / 'artifact-manifest.json')))
                identity = json.loads(files.read(str(source / '.relay-source.json')))
                config = json.loads(old_config)
                require(old_manifest.get('commit') == previous and identity.get('revision') == previous
                        and old_manifest.get('gitTree') == identity.get('tree')
                        and old_manifest.get('deploymentConfigSha256') == hashlib.sha256(old_config).hexdigest(),
                        'LEGACY_WORKFLOW_BINDING_UNPROVEN')
                aliases = {alias: str(source / target)
                           for alias, target in config['environment'].get('compatibilityLinks', {}).items()}
                require(git_tree_identity(files, str(source), aliases=aliases,
                            generated=historical_generated(files, source, config, old_manifest)) == identity['tree'],
                        'LEGACY_WORKFLOW_BINDING_UNPROVEN')
                if old_manifest.get('runtime') != 'native' and (source / 'controller/src/admission-cli.mjs').exists():
                    context = {**context, 'config': config}
                    legacy = {'revision': previous}
    refs = {}
    if legacy is not None:
        consumer = context['config']['consumer']
        repositories = consumer.get('repositories', [consumer.get('repository')])
        for repository in repositories:
            require(isinstance(repository, str) and re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repository),
                    'LEGACY_WORKFLOW_BINDING_UNPROVEN')
            refs[repository] = []
            for key in ['routingWorkflow', 'recoveryWorkflow']:
                workflow = consumer.get(key)
                require(isinstance(workflow, str) and re.fullmatch(r'[.]github/workflows/[A-Za-z0-9_-]+[.]ya?ml', workflow),
                        'LEGACY_WORKFLOW_BINDING_UNPROVEN')
                refs[repository].append(repository + '/' + workflow + '@refs/heads/' + consumer['baseBranch'])
    return {'revision': context['revision'], 'legacyWorkflowRefsByRepository': refs}


def native_targets(context):
    config = context['config']
    namespace = config['environment']['namespace']
    environment = config['environment']
    standard = environment.get('appServer', False)
    targets = []
    if standard:
        home = '/var/lib/' + namespace + '/app-server/codex-home'
        targets.append({'unit': namespace + '-app-server.service',
            'codexHome': home,
            'nativeSocket': home + '/app-server-control/app-server-control.sock', 'node': '/usr/bin/node'})
    # The owner daemon keeps its own lifecycle. Inspect the actual configured
    # native endpoint, separately from the managed Standard service/proxy.
    configured = config['consumer'].get('repositoryAppServerTargets', {})
    for pair in configured.values():
        for target, privileged in [(pair, False), (pair.get('privileged'), True)] if isinstance(pair, dict) else []:
            if not isinstance(target, dict) or not target.get('socketPath'):
                continue
            if standard and not privileged and not target.get('codexHome') and target['socketPath'] == (
                    '/run/' + namespace + '-app-server/control.sock'):
                # This known proxy belongs to the managed endpoint above.
                # Its home is installation-defined even when omitted by the
                # caller; a newly prepared inactive service stays inactive.
                continue
            candidate = {'nativeSocket': target['socketPath'], 'node': '/usr/bin/node'}
            if privileged:
                candidate['environment'] = 'privileged'
            proxy = '/run/' + namespace + '-owner-app-server/control.sock'
            if (os.geteuid() == 0 and environment.get('ownerAppServerProxy') is True
                    and target['socketPath'] == proxy
                    and service(namespace + '-owner-app-server-proxy.socket').get('ActiveState') in ['inactive', 'failed']):
                # The root-only maintenance observer can inspect the exact
                # existing upstream owned by this managed proxy without starting
                # a deliberately stopped listener or changing daemon authority.
                candidate['nativeSocket'] = '/root/.codex/app-server-control/app-server-control.sock'
            if target.get('codexHome'):
                candidate['codexHome'] = target['codexHome']
            # One endpoint can occur in several repository bindings. Reuse an
            # observation only within the same role: Privileged readiness must
            # never stand in for the stricter Standard permission contract.
            if not any(item.get('environment') == candidate.get('environment') and
                    (item['nativeSocket'] == candidate['nativeSocket'] or
                     candidate.get('codexHome') and item.get('codexHome') == candidate['codexHome']) for item in targets):
                targets.append(candidate)
    return targets


def standard_payload(context):
    namespace = context['install'].name
    state, settings = Path('/var/lib') / namespace / 'app-server', Path('/etc') / namespace / 'app-server'
    from config import app_server_identity
    return {'unit': namespace + '-app-server.service', 'proxyUnit': namespace + '-app-server-control.service',
        'socketUnit': namespace + '-app-server-control.socket', 'user': app_server_identity(namespace),
        'home': str(state / 'home'), 'codexHome': str(state / 'codex-home'),
        'requirements': str(settings / 'requirements.toml'), 'alternatives': str(settings / 'alternatives'),
        'controlSocket': '/run/' + namespace + '-app-server/control.sock',
        'nativeSocket': str(state / 'codex-home/app-server-control/app-server-control.sock'),
        'binary': str(context['install'] / 'codex-runtime/bin/codex'), 'node': '/usr/bin/node',
        'clientModule': str(Path(__file__).with_name('app-server-connection.mjs'))}


def idle(context, *, execute=command):
    # Reuse the owning App Server protocol, including complete loaded-thread,
    # pending-input and active-goal checks, through the extracted connection.
    from app_server_adoption import IDLE_PROBE
    client = Path(__file__).resolve().parent / 'app-server-connection.mjs'
    for target in native_targets(context):
        payload = {**target, 'clientModule': str(client)}
        if 'unit' in target:
            observed = service(target['unit'])
            if observed.get('ActiveState') != 'active':
                continue
            pid = observed.get('MainPID', '')
            require(re.fullmatch('[1-9][0-9]*', pid), 'APP_SERVER_PROCESS_UNPROVEN')
            argv = ['/usr/bin/nsenter', '--target', pid, '--mount', '--', '/usr/bin/node']
        else:
            argv = ['/usr/bin/node']
        result = execute([*argv, '--input-type=module', '--eval', IDLE_PROBE],
                         input=json.dumps(payload).encode(), timeout=45, codes=(0, 1))
        if result.returncode and b'NATIVE_MAINTENANCE_APP_SERVER_BUSY\n' in result.stderr.splitlines(keepends=True):
            raise ValueError('NATIVE_MAINTENANCE_APP_SERVER_BUSY')
        require(result.returncode == 0, 'APP_SERVER_NATIVE_WORK_OR_IDLE_UNPROVEN')
        require(result.stdout == b'APP_SERVER_NATIVE_IDLE\n', 'APP_SERVER_NATIVE_WORK_OR_IDLE_UNPROVEN')
    return {'status': 'NATIVE_RUNTIME_IDLE', 'revision': context['revision']}


def verify_target(target):
    """Qualify the configured endpoint, retaining any explicit home binding."""
    import app_server_adoption as adoption
    import pwd
    # A Standard-only external target has always allowed omission of
    # codexHome. In that case bind the command UID to the actual home
    # returned by its configured owning App Server, without inventing one.
    identity = {'discoverHome': True}
    if target.get('codexHome'):
        home = Path(target['codexHome'])
        identity = {'home': str(home), 'uid': pwd.getpwuid(home.stat().st_uid).pw_uid}
    result = command(['/usr/bin/node', '--input-type=module', '--eval', adoption.PROBE],
        input=json.dumps({**target, **identity, 'direct': True,
            'clientModule': str(Path(__file__).with_name('app-server-connection.mjs'))}).encode(), codes=(0, 1))
    observed = json.loads(result.stdout) if result.returncode == 0 else {}
    require(result.returncode == 0 and isinstance(observed.get('codexHome'), str)
            and (not target.get('codexHome') or observed['codexHome'] == target['codexHome']),
            'PAIRED_APP_SERVER_UNPROVEN')
    return observed


def verify(context):
    install, config = context['install'], context['config']
    namespace = install.name
    binary = install / 'codex-runtime/bin/codex'
    # The package guard validates the immutable official distribution before
    # any executable probe; this readback alone is not model-access proof.
    import runpy
    package_guard = Path(__file__).resolve().parent / 'ansible/roles/relay_codex_runtime/files/relay-codex-package-guard.py'
    protected(package_guard)
    guard = runpy.run_path(str(package_guard))
    guard['qualify'](str(install / 'codex-runtime/package-home'), str(binary), '0.180.0')
    version = command([str(binary), '--version']).stdout.decode().strip()
    require(version == 'codex-cli 0.180.0', 'CODEX_VERSION_UNPROVEN')
    from config import app_server_identity, compile_inputs
    from native_github_lifecycle import Installation
    values = compile_inputs(config)
    if 'nativeComponentRevisions' in context['manifest']:
        consumer_path = Path('/etc') / namespace / 'consumer.json'
        protected(consumer_path)
        require(stat.S_IMODE(consumer_path.stat().st_mode) == 0o600
                and json.loads(consumer_path.read_bytes()) == values['relay_native_consumer'],
                'NATIVE_CONSUMER_EFFECTIVE_STATE_UNPROVEN')
        production = context['manifest'].get('nativeServices', {}).get('productionRunner')
        replacements = {**values, 'relay_production_runner_service_name': production,
                        'relay_production_operation_state_path': str(install / 'relay-production-operation-state')}
        helpers = ['relay-native-maintenance', 'relay-codex-smoke']
        if production is not None:
            helpers.append('relay-runner-enable-start')
        for name in helpers:
            path = install / name
            protected(path)
            expected = (context['source'] / 'deploy/ansible/roles/relay_runtime/templates' / (name + '.j2')).read_text()
            for key, value in replacements.items():
                if isinstance(value, str):
                    expected = expected.replace('{{ ' + key + ' }}', value)
            require('{{' not in expected and path.read_text() == expected
                    and stat.S_IMODE(path.stat().st_mode) == 0o700, 'NATIVE_HELPER_EFFECTIVE_STATE_UNPROVEN')
    selection = config['environment'].get('nativeGithub', {})
    users = selection.get('users', []) + ([app_server_identity(namespace)] if config['environment'].get('appServer') else [])
    apps = {}
    for role in ['writer', 'reviewer']:
        apps[role] = {
            'appId': str(values['relay_' + role + '_app_id']),
            'installationId': str(values['relay_' + role + '_app_installation_id']),
            'privateKeyFile': values.get('relay_' + role + '_credential_key_file') or
                              '/etc/' + namespace + '/' + role + '-credentials/github-app-private-key.pem',
            'repositories': values['relay_writer_repositories'] if role == 'writer' else values['relay_reviewer_repositories']}
    # Product provenance may advance without replacing identical loaded Broker
    # code. Its owner still proves the exact retained source, every runtime byte,
    # configuration, access group and loaded process binding against this target.
    broker_revision = context['manifest'].get('nativeComponentRevisions', {}).get('broker', context['revision'])
    require(isinstance(broker_revision, str) and re.fullmatch('[a-f0-9]{40}', broker_revision),
            'BROKER_COMPONENT_REVISION_UNPROVEN')
    Installation({'namespace': namespace, 'revision': broker_revision, 'source': str(context['source']),
                  'enabled': selection.get('enabled', False), 'default': selection.get('default', False),
                  'adoptLegacy': selection.get('adoptLegacy', False), 'users': sorted(set(users)), 'apps': apps}).verify()
    import app_server_adoption as adoption
    if config['environment'].get('appServer') and service(namespace + '-app-server.service').get('ActiveState') == 'active':
        payload = standard_payload(context)
        payload['socketActive'] = service(payload['socketUnit']).get('ActiveState') == 'active'
        adoption.capture(payload)
    for target in native_targets(context):
        if 'unit' in target:
            continue
        verify_target(target)
    record = Path('/var/lib') / (namespace + '-production-operation.json')
    if record.exists() or record.is_symlink():
        from native_operation import read
        operation = read(record)
        require(operation['target_head'] == context['revision'], 'OPERATION_TARGET_UNPROVEN')
        for unit, previous in operation['previousActive'].items():
            if previous['active'] and unit in [namespace + '-app-server.service', namespace + '-app-server-control.socket',
                                               namespace + '-owner-app-server-proxy.socket']:
                observed = service(unit)
                require(observed.get('ActiveState') == 'active', 'PRESERVED_SERVICE_UNPROVEN')
    return {'status': 'NATIVE_RUNTIME_VERIFIED', 'revision': context['revision']}


def desired_service_intent(retained, config):
    """Keep old maintenance intent while honoring explicit first provision.

    The proxy's original public contract activates a newly configured listener.
    A previously configured listener instead retains actual stopped/enabled
    intent across maintenance. Standard activation remains owner-controlled.
    """
    from native_operation import validate
    validate(retained)
    result = {unit: dict(value) for unit, value in retained['previousActive'].items()}
    socket = config['environment']['namespace'] + '-owner-app-server-proxy.socket'
    previous = json.loads(retained['previousConfig']) if retained['previousConfig'] is not None else {}
    if (socket in result and config['environment'].get('ownerAppServerProxy') is True
            and previous.get('environment', {}).get('ownerAppServerProxy') is not True):
        result[socket] = {'active': True, 'enabled': True}
    return result


def verify_preserved_services(context, retained, *, remote_runners=None):
    """Repair and its archive readback retain the same original service intent.

    This read never creates a pending record, starts an inactive runner or asks
    for new registration authority. General members retain their pool verifier.
    """
    from native_operation import validate
    validate(retained)
    require(retained['schemaVersion'] == '3' and retained['target_head'] == context['revision'],
            'REPAIR_SERVICE_INTENT_BINDING_UNPROVEN')
    return _verify_service_intent(context, retained, remote_runners=remote_runners)


def verify_ordinary_services(context, retained, *, remote_runners=None):
    """Ordinary Apply uses its schema-2 snapshot, never Repair authority."""
    from native_operation import validate
    validate(retained)
    require(retained['schemaVersion'] == '2' and retained['target_head'] == context['revision'],
            'ORDINARY_SERVICE_INTENT_BINDING_UNPROVEN')
    return _verify_service_intent(context, retained, remote_runners=remote_runners, prefix='ORDINARY')


def _verify_service_intent(context, retained, *, remote_runners, prefix='REPAIR'):
    from config import compile_inputs
    from managed_pool import Host
    namespace = context['install'].name
    values = compile_inputs(context['config'])
    production = context['manifest'].get('nativeServices', {}).get('productionRunner')
    require(production is not None or not {'relay-runner.service', namespace + '-runner.service'}.intersection(
        retained['previousActive']), 'RETIRED_PRODUCTION_INTENT_REQUIRES_ORIGINAL_ROUTE')
    require(production is None or production in ['relay-runner.service', namespace + '-runner.service']
            and production in retained['previousActive'], 'PRODUCTION_SERVICE_INTENT_UNPROVEN')
    relevant = {production, namespace + '-app-server.service', namespace + '-app-server-control.socket',
                namespace + '-owner-app-server-proxy.socket'}
    for unit, intent in desired_service_intent(retained, context['config']).items():
        if unit not in relevant:
            continue
        observed = service(unit)
        if intent['active']:
            require(observed.get('ActiveState') == 'active' and (not unit.endswith('.service')
                or re.fullmatch('[1-9][0-9]*', observed.get('MainPID', '')) is not None),
                prefix + '_PRESERVED_ACTIVE_SERVICE_UNPROVEN')
        else:
            require(observed.get('LoadState') == 'not-found' or observed.get('ActiveState') in ['inactive', 'failed']
                and observed.get('MainPID', '0') == observed.get('ControlPID', '0') == '0',
                prefix + '_PRESERVED_INACTIVE_SERVICE_CHANGED')
        require((observed.get('UnitFileState') in ['enabled', 'enabled-runtime']) is intent['enabled'],
                prefix + '_PRESERVED_ENABLEMENT_CHANGED')
    if production is None:
        return {'production': 'not-managed', 'serviceIntent': 'verified'}
    if not retained['previousActive'][production]['active']:
        return {'production': 'preserved-inactive', 'serviceIntent': 'verified'}
    observed = service(production)
    legacy = context['config']['environment']['runner']
    user = legacy['user']
    require(observed.get('User') == observed.get('Group') == user
            and observed.get('ControlGroup') == '/system.slice/' + production,
            'PRODUCTION_PROCESS_IDENTITY_UNPROVEN')
    contract = {'runnerUser': user, 'organization': values['relay_github_repository'].split('/')[0],
                'group': legacy['group']}
    member = {'root': str(context['install'] / 'runner'), 'name': legacy['name'],
              'state': values['relay_state_root'] + '/runner', 'service': production}
    registration = Host(contract).registration(member)
    require(type(registration) is int and registration > 0 and isinstance(remote_runners, list),
            'PRODUCTION_REGISTRATION_OR_REMOTE_READINESS_UNPROVEN')
    matches = [row for row in remote_runners if row.get('id') == registration or row.get('name') == member['name']]
    require(len(matches) == 1 and matches[0].get('id') == registration
        and matches[0].get('name') == member['name']
        and isinstance(matches[0].get('labels'), list)
        and set(legacy['labels']) <= {row.get('name') for row in matches[0]['labels'] if isinstance(row, dict)},
        'PRODUCTION_REGISTRATION_OR_REMOTE_READINESS_UNPROVEN')
    require(matches[0].get('status') == 'online',
        'PRODUCTION_RUNNER_READINESS_UNPROVEN')
    return {'production': 'verified-active', 'serviceIntent': 'verified'}


def wait_preserved_services(context, retained, remote_read, *, timeout=30,
                            now=time.monotonic, wait=time.sleep):
    """Observe a restarted Production listener becoming online without restart."""
    from native_operation import NativeOperationError
    deadline = now() + timeout
    while True:
        try:
            return verify_preserved_services(context, retained, remote_runners=remote_read())
        except NativeOperationError as error:
            if error.code != 'NATIVE_OPERATION_PRODUCTION_RUNNER_READINESS_UNPROVEN' or now() >= deadline:
                raise
            wait(min(1, max(0, deadline - now())))


def main(arguments=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['verify', 'idle', 'transition-policy', 'legacy-obligations'])
    parser.add_argument('--installed-source', type=Path)
    parser.add_argument('--recovery-operation')
    args = parser.parse_args(arguments)
    require(os.geteuid() == 0, 'ROOT_REQUIRED')
    require(args.recovery_operation is None or args.action in ['idle', 'transition-policy'],
            'RECOVERY_READ_ONLY')
    context = installed(args.installed_source or Path(__file__).resolve().parents[1],
                        recovery_operation=args.recovery_operation)
    actions = {'verify': verify, 'idle': idle, 'transition-policy': transition_policy,
               'legacy-obligations': legacy_obligations}
    result = actions[args.action](context)
    print(json.dumps(result, sort_keys=True))


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        code = str(error)
        print(code if re.fullmatch('[A-Z_]{1,120}', code) else 'NATIVE_MAINTENANCE_UNPROVEN', file=sys.stderr)
        raise SystemExit(1)
