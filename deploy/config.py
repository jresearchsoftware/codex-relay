"""Version 1 deployment input. No playbooks, templates or backend variables in it."""
from pathlib import Path, PurePosixPath
import copy
import json
import ipaddress
import re
import subprocess


class InvalidConfig(ValueError):
    pass


def require(condition, field):
    if not condition:
        raise InvalidConfig(f'INVALID_DEPLOYMENT_CONFIG:{field}')


def object_keys(value, required, optional=()):
    return isinstance(value, dict) and set(required) <= value.keys() <= set(required) | set(optional)


def text(value, pattern):
    return isinstance(value, str) and re.fullmatch(pattern, value) is not None


def absolute(value):
    return text(value, r'/[A-Za-z0-9_./-]+') and all(p not in ('', '.', '..') for p in value.split('/')[1:])


def app_server_identity(namespace):
    """Namespaced system identities within the Linux 32-byte name limit."""
    import hashlib
    suffix = hashlib.sha256(namespace.encode()).hexdigest()[:8]
    return namespace[:16] + '-as-' + suffix


def owner_app_server_proxy_socket(namespace):
    return f'/run/{namespace}-owner-app-server/control.sock'


def relative(value):
    return text(value, r'[A-Za-z0-9_./-]+') and all(p not in ('', '.', '..') for p in value.split('/'))


def selector(value):
    return (text(value, r'[A-Za-z0-9][A-Za-z0-9._/-]{0,239}') and '..' not in value
            and all(p and not p.startswith('.') and not p.endswith('.lock') for p in value.split('/')))


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, 'duplicate-key')
        result[key] = value
    return result


def load(path, product_root):
    return loads(Path(path).read_text(), product_root)


def loads(raw, product_root):
    require(len(raw) <= 65536, 'size')
    require(not re.search(r'{{|{%|PRIVATE KEY|(?:github_pat_|gh[pousr]_)[A-Za-z0-9_]{20,}', raw), 'literal-data-only')
    config = json.loads(raw, object_pairs_hook=unique_object)
    require(isinstance(config, dict) and isinstance(config.get('consumer'), dict)
            and isinstance(config['consumer'].get('generalRunnerPool'), dict),
            'generalRunnerPool.required')
    migrate_input(config)
    derive_managed_pool_slots(config)
    validate(config, product_root)
    return config


def configured_repositories(config):
    """Return the installation allowlist without selecting an execution target."""
    consumer = config['consumer']
    return consumer.get('repositories', [consumer.get('repository')])


def deployment_repository(config, repository=None):
    """Resolve the protected lifecycle anchor or an explicit projection target."""
    repositories = configured_repositories(config)
    selected = repository if repository is not None else config['environment'].get(
        'repository', config['consumer'].get('repository'))
    require(isinstance(selected, str) and selected in repositories, 'environment.repository')
    return selected


def migrate_input(config):
    """Read old deployment intent explicitly, without retaining its execution ABI."""
    consumer, environment = config.get('consumer'), config.get('environment')
    require(isinstance(consumer, dict) and isinstance(environment, dict), 'configuration')
    # The runtime consumer copy records the explicit opt-out. The deployment
    # snapshot preserves raw input bytes; peer eligibility identifies the new
    # behavior through the protected product capability, not a missing raw key.
    consumer.setdefault('projectRootRefreshRepositories', [])
    for key in ['taskBranchPrefix', 'routingWorkflow', 'recoveryWorkflow', 'writerIdentity',
                'remediationIdentity', 'defaultProfile', 'validationNames', 'workGroup', 'repositoryRuntimeUsers']:
        consumer.pop(key, None)
    consumer.pop('executionSlots', None)
    if 'paths' in consumer:
        paths = consumer['paths']
        require(isinstance(paths, dict), 'consumer.paths')
        consumer['paths'] = {key: paths[key] for key in ['credentialEnv', 'credentialKeyFile'] if key in paths}
    for pair in consumer.get('repositoryAppServerTargets', {}).values():
        if isinstance(pair, dict):
            for target in [pair, pair.get('privileged')]:
                if isinstance(target, dict):
                    target.pop('teamWorkflow', None)
                    target.pop('developerPublication', None)
    for key in ['serviceUser', 'instance', 'reviewerBind', 'reviewCheckName', 'compatibilityLinks']:
        environment.pop(key, None)
    namespace = environment.get('namespace')
    if isinstance(namespace, str):
        consumer.setdefault('paths', {'credentialEnv': '/etc/' + namespace + '/writer-credentials/github-app.env',
            'credentialKeyFile': '/etc/' + namespace + '/writer-credentials/github-app-private-key.pem'})
    return config


def derive_managed_pool_slots(config):
    """Keep physical runner IDs/names stable; these are not execution slots."""
    consumer, environment = config.get('consumer', {}), config.get('environment', {})
    require(isinstance(consumer.get('generalRunnerPool'), dict), 'generalRunnerPool.required')
    general = environment.get('generalRunner', {})
    require(all(key in general for key in ['name', 'user']), 'generalRunnerPool.generalRunner')
    consumer['executionSlots'] = [{'id': 'primary' if number == 1 else f'pool-{number}',
        'runnerName': general['name'] + ('' if number == 1 else f'-{number}'),
        'runnerUser': general['user']} for number in range(1, 33)]


def validate(c, product_root):
    require(object_keys(c, ['schemaVersion', 'source', 'target', 'consumer', 'environment']), 'keys')
    migrate_input(c)
    derive_managed_pool_slots(c)
    require(c['schemaVersion'] == 1, 'schemaVersion')
    source = c['source']
    require(object_keys(source, ['repository'], ['revision']), 'source')
    require(text(source['repository'], r'(?:git@github\.com:|https://github\.com/)[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:\.git)?'), 'source.repository')
    require(selector(source.get('revision', 'main')), 'source.revision')
    target = c['target']
    require(object_keys(target, ['host', 'user', 'hostFingerprint'], ['connection', 'identityFile', 'identityFingerprint']), 'target')
    require(target.get('connection', 'ssh') in ['ssh', 'local'], 'target.connection')
    require(text(target['host'], r'[A-Za-z0-9][A-Za-z0-9.-]{0,252}') and target['user'] == 'root', 'target.identity')
    if target.get('connection', 'ssh') == 'ssh' or 'identityFile' in target:
        require(isinstance(target.get('identityFile'), str) and absolute(target['identityFile'].replace('~/', '/home/operator/', 1)), 'target.identityFile')
    for key in ['identityFingerprint', 'hostFingerprint']:
        if key == 'hostFingerprint' or target.get('connection', 'ssh') == 'ssh' or key in target:
            require(text(target.get(key), r'SHA256:[A-Za-z0-9+/]{43}'), 'target.' + key)
    consumer = c['consumer']
    require(set(['writerApp', 'reviewerApp', 'runtimeUser', 'generalRunnerPool']) <= consumer.keys(), 'consumer.required-native-fields')
    native = {key: value for key, value in consumer.items() if key != 'executionSlots'}
    validation = subprocess.run(['node', '--input-type=module', '-e',
        'import {validateConsumer} from "./consumer/consumer-config.mjs";let s="";for await(const b of process.stdin)s+=b;'
        'try{validateConsumer(JSON.parse(s))}catch{process.exit(1)}'], input=json.dumps(native), text=True, cwd=product_root, capture_output=True)
    require(validation.returncode == 0, 'consumer')
    e = c['environment']
    require(object_keys(e, ['namespace', 'reviewerUser', 'codexWorkGroup', 'generalRunner', 'localApply', 'codexTokenRequired'],
        ['runner', 'repository', 'ingress', 'reviewerRepositories', 'tls', 'reviewerCredential', 'writerCredential', 'codexCredential', 'appServer', 'ownerAppServerProxy', 'nativeGithub', 'projectRootRefreshRunner']), 'environment')
    for key in ['namespace', 'reviewerUser', 'codexWorkGroup']:
        require(text(e[key], r'[a-z][a-z0-9-]{0,30}') and e[key] != 'root', key)
    require(consumer['paths'] == {'credentialEnv': '/etc/' + e['namespace'] + '/writer-credentials/github-app.env',
            'credentialKeyFile': '/etc/' + e['namespace'] + '/writer-credentials/github-app-private-key.pem'}, 'native.credential-path-namespace')
    repository = deployment_repository(c)
    repositories = configured_repositories(c)
    require(all(item.split('/')[0] == repository.split('/')[0] for item in repositories), 'generalRunnerPool.organization')
    for key in ['appServer', 'ownerAppServerProxy']:
        require(type(e.get(key, False)) is bool, key)
    broker = e.get('nativeGithub', {})
    require(object_keys(broker, [], ['enabled', 'default', 'adoptLegacy', 'users'])
        and all(type(broker.get(key, False)) is bool for key in ['enabled', 'default', 'adoptLegacy'])
        and isinstance(broker.get('users', []), list)
        and all(text(name, r'[a-z_][a-z0-9_-]{0,30}') for name in broker.get('users', [])), 'environment.nativeGithub')
    proxy = owner_app_server_proxy_socket(e['namespace'])
    targets = consumer.get('repositoryAppServerTargets', {}).values()
    require(all(pair['socketPath'] != proxy for pair in targets), 'ownerAppServerProxy.privileged-only')
    require(e.get('ownerAppServerProxy', False) == any(pair.get('privileged', {}).get('socketPath') == proxy for pair in targets), 'ownerAppServerProxy.binding')
    # A legacy dedicated identity is accepted as migration/recovery data. It
    # never requests provisioning, registration or activation in this product.
    r, g = e.get('runner'), e['generalRunner']
    require(r is None or object_keys(r, ['user', 'name', 'scope', 'group', 'labels']), 'runner')
    require(object_keys(g, ['user', 'name', 'scope', 'group', 'poolApp']), 'generalRunner')
    for runner in ([r] if r is not None else []) + [g]:
        require(text(runner['user'], r'[a-z][a-z0-9-]{0,30}') and runner['user'] != 'root', 'runner.user')
        require(text(runner['name'], r'[A-Za-z0-9][A-Za-z0-9_.-]{0,99}'), 'runner.name')
        require(runner['scope'] == 'organization' and text(runner['group'], r'[A-Za-z0-9][A-Za-z0-9_.-]{0,99}'), 'runner.group')
    require(r is None or r['group'].lower() != g['group'].lower() and r['name'] != g['name'], 'isolated-runner-groups')
    require(text(g['name'], r'[a-z][a-z0-9-]{0,54}'), 'generalRunnerPool.name')
    app = g['poolApp']
    require(object_keys(app, ['appId', 'installationId', 'privateKeyFile'])
        and all(text(app[key], r'[1-9][0-9]{0,19}') for key in ['appId', 'installationId'])
        and absolute(app['privateKeyFile']), 'generalRunner.poolApp')
    require(r is None or isinstance(r['labels'], list) and len(r['labels']) == 1
        and all(text(label, r'[A-Za-z0-9][A-Za-z0-9_.-]{0,63}') for label in r['labels']), 'runner.labels')
    users = [e['reviewerUser'], g['user'], consumer['runtimeUser']] + ([r['user']] if r else [])
    refresh = e.get('projectRootRefreshRunner')
    require(not consumer.get('projectRootRefreshRepositories') or refresh is not None,
            'projectRootRefreshRunner.required')
    if refresh is not None:
        require(object_keys(refresh, ['user', 'name', 'group', 'label', 'workflowRestriction'])
            and text(refresh['user'], r'[a-z][a-z0-9-]{0,30}') and refresh['user'] != 'root'
            and text(refresh['name'], r'[A-Za-z0-9][A-Za-z0-9_.-]{0,99}')
            and text(refresh['group'], r'[A-Za-z0-9][A-Za-z0-9_.-]{0,99}')
            and text(refresh['label'], r'[A-Za-z0-9][A-Za-z0-9_.-]{0,63}')
            and refresh['workflowRestriction'] in ['repositories', 'selected-workflows']
            and refresh['group'].lower() != g['group'].lower()
            and (r is None or refresh['group'].lower() != r['group'].lower()
                 and refresh['name'].lower() != r['name'].lower())
            and refresh['name'] not in [slot['runnerName'] for slot in consumer['executionSlots']]
            and refresh['user'] not in broker.get('users', []), 'projectRootRefreshRunner')
        users.append(refresh['user'])
    if e.get('appServer'):
        users.append(app_server_identity(e['namespace']))
    require(len(set(users)) == len(users) and e['codexWorkGroup'] not in users, 'isolated-users')
    for key in ['reviewerRepositories']:
        if key in e:
            require(isinstance(e[key], list) and bool(e[key]) and len(set(e[key])) == len(e[key])
                and all(text(item, r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+') for item in e[key]), key)
    ingress = e.get('ingress', {'serverName': 'unused.invalid', 'foreignServerName': 'other.invalid',
        'ownershipRoot': '/srv/shared', 'service': 'nginx.service', 'protectedPaths': [], 'protectedServices': []})
    require(object_keys(ingress, ['serverName', 'ownershipRoot', 'foreignServerName', 'service', 'protectedPaths', 'protectedServices'], ['publicAddresses']), 'ingress')
    for key in ['serverName', 'foreignServerName']:
        require(text(ingress[key], r'[A-Za-z0-9][A-Za-z0-9.-]{0,252}'), 'ingress.' + key)
    require(absolute(ingress['ownershipRoot']) and isinstance(ingress['protectedPaths'], list)
        and all(absolute(path) for path in ingress['protectedPaths']), 'ingress.paths')
    require(isinstance(ingress['protectedServices'], list) and all(text(unit, r'[A-Za-z0-9_.-]+\.service')
        for unit in [ingress['service'], *ingress['protectedServices']]), 'ingress.services')
    if 'publicAddresses' in ingress:
        try:
            canonical = [str(ipaddress.ip_address(item)) for item in ingress['publicAddresses']]
            require(1 <= len(canonical) <= 16 and canonical == ingress['publicAddresses'] and len(set(canonical)) == len(canonical), 'ingress.publicAddresses')
        except (ValueError, TypeError):
            require(False, 'ingress.publicAddresses')
    require(e['namespace'] != 'codex-relay-pools', 'generalRunnerPool.namespace-collision')
    owned = [prefix + e['namespace'] for prefix in ['/opt/', '/etc/', '/var/lib/', '/var/log/', '/run/']]
    owned += ['/var/lib/' + e['namespace'] + '-deployment.lock', '/opt/codex-relay-pools/' + g['name'],
              '/var/lib/codex-relay-pools/' + g['name'], '/var/lib/codex-relay-pool-' + g['name'] + '-deployment.lock']
    for path in owned:
        require(not any(path == protected or path.startswith(protected + '/') or protected.startswith(path + '/')
            for protected in [ingress['ownershipRoot'], *ingress['protectedPaths']]), 'path-overlap')
    local = e['localApply']
    if local.get('source') == 'installed':
        actual = source['repository'].removeprefix('https://github.com/').removeprefix('git@github.com:').removesuffix('.git')
        require(object_keys(local, ['source']) and actual == repository and consumer['baseBranch'] == 'main'
            and source.get('revision', 'main') == 'main', 'localApply.installed-self-consumer')
    elif local.get('source') == 'git':
        require(object_keys(local, ['source', 'repository', 'configPath'], ['poolReservation'])
            and text(local['repository'], r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+') and relative(local['configPath'])
            and local['configPath'].endswith('.json') and consumer['baseBranch'] == 'main'
            and local.get('poolReservation', 'same-run-v1') == 'same-run-v1', 'localApply.git')
    else:
        require(object_keys(local, ['configPath']) and relative(local['configPath']), 'localApply')
    require(type(e['codexTokenRequired']) is bool, 'codexTokenRequired')
    if 'tls' in e:
        tls = e['tls']
        require(object_keys(tls, [], ['source', 'acme']), 'tls')
        if 'source' in tls:
            require(object_keys(tls['source'], ['certificateFile', 'privateKeyFile'])
                and all(absolute(path) for path in tls['source'].values())
                and tls['source']['certificateFile'] != tls['source']['privateKeyFile'], 'tls.source')
        if 'acme' in tls:
            acme = tls['acme']
            require('source' not in tls and object_keys(acme, ['email', 'challenge', 'webroot'])
                and text(acme['email'], r'[A-Za-z0-9._+%-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,63}')
                and acme['challenge'] == 'webroot' and absolute(acme['webroot'])
                and acme['webroot'].startswith(ingress['ownershipRoot'] + '/'), 'tls.acme')
    for key, field in [('reviewerCredential', 'sourceKeyFile'), ('writerCredential', 'sourceKeyFile'), ('codexCredential', 'sourceTokenFile')]:
        if key in e:
            require(object_keys(e[key], [field]) and absolute(e[key][field]), key)


def execution_slot_label(c, slot):
    """A fixed native runner label, unique to repository, installation and slot."""
    import hashlib
    identity = c['environment']['generalRunner']['name'] + ':' + slot['id']
    return 'relay-slot-' + hashlib.sha256(identity.encode('utf-8')).hexdigest()[:24]


def general_pool_label(c):
    import hashlib
    return 'relay-pool-' + hashlib.sha256(c['environment']['generalRunner']['name'].encode()).hexdigest()[:24]


def compile_inputs(c):
    """Compile only surviving Native infrastructure and protected App references."""
    c = copy.deepcopy(c)
    migrate_input(c)
    derive_managed_pool_slots(c)
    e, consumer, target = c['environment'], c['consumer'], c['target']
    ns, repository = e['namespace'], deployment_repository(c)
    install, config, state = '/opt/' + ns, '/etc/' + ns, '/var/lib/' + ns
    runner, general = e.get('runner'), e['generalRunner']
    production_service = 'relay-runner.service' if ns == 'codex-relay' else ns + '-runner.service'
    ingress = e.get('ingress', {})
    app_user = app_server_identity(ns)
    writer_paths = consumer['paths']
    result = {
        'relay_namespace': ns, 'relay_install_root': install, 'relay_config_root': config,
        'relay_state_root': state, 'relay_log_root': '/var/log/' + ns, 'relay_runtime_root': '/run/' + ns,
        'relay_release_root': install + '/releases',
        'relay_reviewer_user': e['reviewerUser'], 'relay_reviewer_group': e['reviewerUser'],
        'relay_production_operation_record_path': '/var/lib/' + ns + '-production-operation.json',
        'relay_production_operation_lock_path': '/run/' + ns + '/production-operation.lock',
        'relay_production_host': target['host'],
        'relay_runner_repository': repository, 'relay_github_repository': repository,
        'relay_owner_actor': consumer['owner'], 'relay_github_base_branch': consumer['baseBranch'],
        'relay_writer_repositories': configured_repositories(c),
        'relay_reviewer_repositories': sorted(set(e.get('reviewerRepositories', configured_repositories(c)))),
        'relay_runner_package_cache_root': '/var/cache/' + ns,
        'relay_legacy_production_runner_service_name': production_service,
        'relay_general_runner_name': general['name'], 'relay_general_runner_user': general['user'],
        'relay_general_runner_registration_scope': general['scope'], 'relay_general_runner_registration_group': general['group'],
        'relay_dispatch_user': general['user'], 'relay_dispatch_group': general['user'],
        'relay_dispatch_work_root': state + '/cli-work',
        'relay_codex_user': consumer['runtimeUser'], 'relay_codex_group': consumer['runtimeUser'],
        'relay_codex_work_group': e['codexWorkGroup'], 'relay_codex_token_required': e['codexTokenRequired'],
        'relay_codex_home': state + '/codex-home', 'relay_codex_access_token_root': config + '/codex-credentials',
        'relay_codex_access_token_file': config + '/codex-credentials/access-token',
        'relay_app_server_manage': e.get('appServer', False), 'relay_app_server_user': app_user, 'relay_app_server_group': app_user,
        'relay_native_github_enabled': e.get('nativeGithub', {}).get('enabled', False),
        'relay_native_github_default': e.get('nativeGithub', {}).get('default', False),
        'relay_native_github_adopt_legacy': e.get('nativeGithub', {}).get('adoptLegacy', False),
        'relay_native_github_users': e.get('nativeGithub', {}).get('users', []),
        'relay_owner_app_server_proxy_configured': 'ownerAppServerProxy' in e,
        'relay_owner_app_server_proxy_manage': e.get('ownerAppServerProxy', False),
        'relay_owner_app_server_proxy_socket': owner_app_server_proxy_socket(ns),
        # Keep the protected staging path stable across old owner helpers.
        'relay_owner_lifecycle_stage_root': state + '/production-apply',
        'relay_owner_lifecycle_helper_path': '/usr/local/sbin/' + ns + '-owner-lifecycle',
        'relay_owner_lifecycle_sudoers_file': '/etc/sudoers.d/' + ns + '-owner-lifecycle',
        'relay_local_apply_source': e['localApply'].get('source', 'checkout'),
        'relay_deployment_source': ({'repository': e['localApply']['repository'],
            'configPath': e['localApply']['configPath'], 'owner': consumer['owner'],
            'productRepository': c['source']['repository'].removeprefix('https://github.com/').removeprefix('git@github.com:').removesuffix('.git')}
            if e['localApply'].get('source') == 'git' else {}),
        'relay_consumer_deployment_config_relative': e['localApply'].get('configPath', ''),
        'relay_writer_credential_root': str(Path(writer_paths['credentialEnv']).parent),
        'relay_writer_credential_env_file': writer_paths['credentialEnv'], 'relay_writer_credential_key_file': writer_paths['credentialKeyFile'],
        'relay_reviewer_credential_root': config + '/reviewer-credentials',
        'relay_reviewer_credential_env_file': config + '/reviewer-credentials/github-app.env',
        'relay_reviewer_credential_key_file': config + '/reviewer-credentials/github-app-private-key.pem',
        'relay_reviewer_credential_source_file': e.get('reviewerCredential', {}).get('sourceKeyFile', ''),
        'relay_writer_credential_source_file': e.get('writerCredential', {}).get('sourceKeyFile', ''),
        'relay_codex_credential_source_file': e.get('codexCredential', {}).get('sourceTokenFile', ''),
        'relay_repository_app_server_targets': consumer.get('repositoryAppServerTargets', {}),
        'relay_project_root_refresh_runner': copy.deepcopy(e.get('projectRootRefreshRunner', {})),
        'relay_project_root_refresh_enabled': bool(consumer.get('projectRootRefreshRepositories')),
        'relay_nexus_protected_paths': ingress.get('protectedPaths', []),
        'relay_nexus_protected_services': ingress.get('protectedServices', []),
        'relay_native_consumer': {key: copy.deepcopy(consumer[key]) for key in
            ['version', 'repository', 'repositories', 'owner', 'baseBranch', 'repositoryAppServerTargets',
             'projectRootRefreshRepositories'] if key in consumer},
    }
    if consumer.get('validationWorkflow'):
        result['relay_validation_workflow'] = consumer['validationWorkflow']
    if 'repositories' in consumer:
        result['relay_github_repositories'] = consumer['repositories']
    for role in ['writer', 'reviewer']:
        app = consumer[role + 'App']
        for key, suffix in [('slug', 'app_slug'), ('appId', 'app_id'), ('installationId', 'app_installation_id'), ('expectedActor', 'expected_actor')]:
            result['relay_' + role + '_' + suffix] = app[key]
    from managed_pool import pool_contract
    result['relay_general_runner_pool'] = pool_contract(c)
    result['relay_general_runner_service_name'] = result['relay_general_runner_pool']['members'][0]['service']
    result['relay_general_runner_labels'] = [general_pool_label(c), execution_slot_label(c, consumer['executionSlots'][0])]
    if runner is not None:
        result['relay_legacy_production_runner'] = copy.deepcopy(runner)
    return result
