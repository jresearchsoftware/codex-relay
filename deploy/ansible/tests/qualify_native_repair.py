#!/usr/bin/env python3
"""Exercise administrative Repair in an exclusively owned disposable container.

The public installer, source guards, Ansible, protected records, Unix identities,
systemd, official Codex distribution and Native Broker execute normally. GitHub
acceptance/App/runner responses and the runner distribution are explicit loopback
models. Broken product snapshots contain declared Ansible fault-injection tasks;
the corrected implementation is taken from the named clean candidate checkout.
This program never reads a host installation or uses a real GitHub credential.
"""
import argparse
import copy
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import signal
import shutil
import ssl
import stat
import subprocess
import sys
import tarfile
import time
from urllib.parse import urlsplit
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

ROOT = Path('/qualification-repair119')
NAMESPACE = 'relay414-repair119'
REPOSITORY = 'example-org/repair-target'
PRODUCT = 'example/codex-relay'
EXTERNAL = Path('/qualification-external')
REPORT = ROOT / 'report.json'
STATE = ROOT / 'state.json'
INSTALL = Path('/opt') / NAMESPACE
PENDING = Path('/var/lib') / (NAMESPACE + '-production-operation.json')
POOL = 'repair119-general'
LEGACY = 'e75fe9a1bee20cdac82d573949ad0d89afbb4c42'
FIXTURE_PATH = '/usr/bin:/bin:/usr/local/lib/relay-proof/bin:/usr/local/bin'


def run(argv, *, success=True, timeout=600, **options):
    result = subprocess.run(list(map(str, argv)), text=True, capture_output=True,
                            timeout=timeout, **options)
    if success and result.returncode:
        raise RuntimeError(json.dumps({'command': list(map(str, argv)),
            'exit': result.returncode, 'output': (result.stdout + result.stderr)[-12000:]}))
    return result


def write(path, content, mode=0o600):
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = content.encode() if isinstance(content, str) else content
    path.write_bytes(raw)
    path.chmod(mode)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def git(source, *arguments):
    return run(['git', '-c', 'core.hooksPath=/dev/null', '-C', source, *arguments]).stdout.strip()


def identity(source):
    assert not git(source, 'status', '--porcelain', '--untracked-files=all'), 'Use clean committed source'
    return {'revision': git(source, 'rev-parse', 'HEAD'),
            'tree': git(source, 'rev-parse', 'HEAD^{tree}')}


def require_container():
    assert os.geteuid() == 0 and Path('/.dockerenv').exists()
    assert Path('/run/systemd/private').is_socket()
    assert not run(['systemctl', 'list-jobs', '--no-legend']).stdout.strip(), 'Wait for container boot'
    assert os.access('/run', os.X_OK | os.W_OK)


def require_source(source):
    source = source.resolve(strict=True)
    selected = identity(source)
    for path in [source, *source.parents]:
        info = path.stat()
        assert info.st_uid == 0 and not info.st_mode & 0o022, 'Use protected source ancestry'
    return selected


def configuration(source):
    config = json.loads((source / 'deploy/example.json').read_text())
    config['source'] = {'repository': 'https://github.com/' + PRODUCT + '.git', 'revision': 'main'}
    fingerprint = run(['ssh-keygen', '-lf', '/etc/ssh/ssh_host_ed25519_key.pub']).stdout.split()[1]
    config['target'] = {'host': 'localhost', 'user': 'root', 'connection': 'local',
                        'hostFingerprint': fingerprint}
    consumer = config['consumer']
    consumer.update(repository=REPOSITORY, owner='example-owner', runtimeUser='r119-cli')
    consumer['paths'] = {key: value.replace('/etc/codex-relay', '/etc/' + NAMESPACE)
                         for key, value in consumer['paths'].items()}
    consumer['generalRunnerPool']['desiredCapacity'] = 1
    consumer['repositoryAppServerTargets'] = {REPOSITORY: {
        'socketPath': '/run/' + NAMESPACE + '-app-server/control.sock',
        'codexHome': '/var/lib/' + NAMESPACE + '/app-server/codex-home',
        'workspaceRoot': '/var/lib/' + NAMESPACE + '/app-server-work/checkouts',
        'projectRoot': '/var/lib/' + NAMESPACE + '/app-server-work/projects/repair-target',
        'privileged': {'socketPath': '/run/' + NAMESPACE + '-owner-app-server/control.sock',
            'codexHome': '/root/.codex', 'workspaceRoot': '/root/r119-worktrees',
            'projectRoot': '/root/r119-project'}}}
    environment = config['environment']
    environment.pop('ingress', None)
    environment.update(namespace=NAMESPACE, reviewerUser='r119-reviewer',
        codexWorkGroup='r119-work', appServer=True, codexTokenRequired=False,
        ownerAppServerProxy=True,
        nativeGithub={'enabled': True, 'default': False, 'users': ['root']})
    # Legacy identity is retained only for direct historical upgrade/Repair data.
    environment['runner'] = {'user':'r119-production','name':'r119-production',
        'scope':'organization','group':'repair119-production','labels':['legacy-production']}
    environment['generalRunner'].update(user='r119-general', name=POOL)
    environment['generalRunner']['poolApp']['privateKeyFile'] = str(ROOT / 'keys/pool.pem')
    for role in ['writer', 'reviewer']:
        path = ROOT / 'keys' / (role + '.pem')
        run(['openssl', 'genrsa', '-out', path, '2048'])
        path.chmod(0o600)
        environment[role + 'Credential'] = {'sourceKeyFile': str(path)}
    token = ROOT / 'keys/codex-token'
    write(token, 'synthetic-unused-test-token\n')
    environment['codexCredential'] = {'sourceTokenFile': str(token)}
    return config


def prepare_owner_server(source, supplied_binary=None):
    """The independent owner daemon is a real official process in this TEST."""
    import yaml
    defaults = yaml.safe_load((source / 'deploy/ansible/group_vars/all.yml').read_text())
    if supplied_binary is None:
        spec = importlib.util.spec_from_file_location('repair119_official_cli',
            source / 'deploy/ansible/tests/qualify_codex_cli.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        tools = ROOT / 'official-owner-cli'
        tools.mkdir(mode=0o700)
        binary, _, _ = module.install_official_codex(tools, defaults)
    else:
        binary = supplied_binary.resolve(strict=True)
        assert binary.is_file() and binary.stat().st_uid == 0 and not binary.stat().st_mode & 0o022
        for parent in binary.parents:
            assert parent.stat().st_uid == 0 and not parent.stat().st_mode & 0o022
        assert run([binary, '--version']).stdout.strip() == 'codex-cli ' + defaults['relay_codex_cli_version']
    write(Path('/etc/codex/requirements.toml'),
        (source / 'deploy/ansible/roles/relay_codex_runtime/templates/relay-app-server-requirements.toml.j2').read_bytes())
    Path('/root/.codex').mkdir(mode=0o700, exist_ok=True)
    for path in ['/root/r119-project', '/root/r119-worktrees']:
        Path(path).mkdir(mode=0o700)
    write(Path('/etc/systemd/system/repair119-owner-daemon.service'),
        '[Unit]\nDescription=Disposable TEST independent owner daemon\n[Service]\nType=exec\n'
        'User=root\nUMask=0077\nWorkingDirectory=/root\nEnvironment=HOME=/root\n'
        'Environment=CODEX_HOME=/root/.codex\nEnvironment=CODEX_NON_INTERACTIVE=1\n'
        'ExecStart=' + str(binary) + ' app-server --listen unix:// --remote-control '
        '--config default_permissions=:danger-full-access\n', 0o644)
    run(['systemctl', 'daemon-reload'])
    run(['systemctl', 'start', 'repair119-owner-daemon.service'])
    socket = Path('/root/.codex/app-server-control/app-server-control.sock')
    deadline = time.monotonic() + 30
    while not socket.exists():
        assert time.monotonic() < deadline, 'Independent owner daemon did not prepare its socket'
        time.sleep(0.1)
    return {'version': run([binary, '--version']).stdout.strip(),
            'binarySha256': digest(binary.resolve().read_bytes())}


def seed_legacy(source, desired):
    """Seed a declared legacy baseline, executing its real compiler and parser.

    This is not a rerun of the historical public installation or Rust service.
    Their unchanged proof remains the accepted #414 evidence. The full exact
    frozen source, actual open gate and real source-shaped units are exercised.
    """
    from jinja2 import Environment, StrictUndefined
    revision = LEGACY
    tree = git(source, 'rev-parse', revision + '^{tree}')
    release = INSTALL / 'releases' / revision
    original = release / 'reviewed-source'
    original.mkdir(parents=True, mode=0o755)
    archive = subprocess.check_output(['git', '-C', str(source), 'archive', revision])
    with tarfile.open(fileobj=io.BytesIO(archive)) as stream:
        assert all((item.isfile() or item.isdir()) and not item.name.startswith('/')
                   and '..' not in Path(item.name).parts for item in stream.getmembers())
        stream.extractall(original)
    for path in [original, *original.rglob('*')]:
        path.chmod(path.stat().st_mode & ~0o022)
    old = json.loads((original / 'deploy/example.json').read_text())
    old['source'] = desired['source']
    old['target'] = desired['target']
    for key in ['repository', 'owner', 'runtimeUser', 'writerApp', 'reviewerApp', 'generalRunnerPool']:
        old['consumer'][key] = copy.deepcopy(desired['consumer'][key])
    old['consumer']['paths'] = {key: value.replace('/codex-relay', '/' + NAMESPACE)
                                for key, value in old['consumer']['paths'].items()}
    for key in ['namespace', 'reviewerUser', 'codexWorkGroup', 'runner', 'generalRunner']:
        old['environment'][key] = copy.deepcopy(desired['environment'][key])
    old['environment']['appServer'] = False
    old['environment']['reviewerBind']['mode'] = 'loopback'
    # Compile through the exact original implementation, in a separate process.
    script = ('import json,sys;from pathlib import Path;sys.path.insert(0,sys.argv[1]+"/deploy");'
        'import config;raw=sys.stdin.read();value=config.loads(raw,Path(sys.argv[1]));'
        'print(json.dumps(config.compile_inputs(value)))')
    raw = json.dumps(old, indent=2) + '\n'
    values = json.loads(run([sys.executable, '-I', '-B', '-c', script, original], input=raw).stdout)
    environment = Environment(undefined=StrictUndefined)
    environment.filters['to_json'] = json.dumps
    template = original / 'deploy/ansible/roles/relay_controller/templates/consumer.json.j2'
    consumer = environment.from_string(template.read_text()).render(**values) + '\n'
    write(Path('/etc') / NAMESPACE / 'consumer.json', consumer, 0o644)
    write(release / 'deployment-config.json', raw)
    write(original / '.relay-source.json', json.dumps({'revision': revision, 'tree': tree}), 0o644)
    write(release / 'artifact-manifest.json', json.dumps({'schemaVersion': '1.0', 'commit': revision,
        'installedRevision': revision, 'resolvedRevision': revision, 'gitTree': tree,
        'deploymentConfigSha256': digest(raw.encode()), 'consumerRevision': None}), 0o640)
    (INSTALL / 'current').symlink_to(release)
    # These are genuine Unix identities in the reconstructed baseline. The
    # original full installation would already own them before this upgrade.
    users = [desired['environment']['reviewerUser'], desired['environment']['runner']['user'],
             desired['environment']['generalRunner']['user'], desired['consumer']['runtimeUser']]
    for user in users:
        run(['groupadd', '--system', user])
        run(['useradd', '--system', '--no-create-home', '--gid', user,
             '--home-dir', '/nonexistent', '--shell', '/usr/sbin/nologin', user])
    run(['groupadd', '--system', desired['environment']['codexWorkGroup']])
    for role in ['writer', 'reviewer']:
        destination = Path('/etc') / NAMESPACE / (role + '-credentials/github-app-private-key.pem')
        destination.parent.mkdir(mode=0o750)
        shutil.copyfile(ROOT / 'keys' / (role + '.pem'), destination)
        destination.chmod(0o600)
    import pwd
    account = pwd.getpwnam(desired['consumer']['runtimeUser'])
    token = Path('/etc') / NAMESPACE / 'codex-credentials/access-token'
    token.parent.mkdir(mode=0o700)
    os.chown(token.parent, account.pw_uid, account.pw_gid)
    shutil.copyfile(ROOT / 'keys/codex-token', token)
    token.chmod(0o600)
    os.chown(token, account.pw_uid, account.pw_gid)
    archive_helper = INSTALL / 'relay-runner-archive-check.py'
    shutil.copyfile(original / 'deploy/ansible/roles/relay_runner/files/relay-runner-archive-check.py',
                    archive_helper)
    archive_helper.chmod(0o700)
    for name in ['relay-manual-outcome.socket', 'relay-manual-outcome@.service']:
        template = original / ('deploy/ansible/roles/relay_controller/templates/' + name + '.j2')
        text = environment.from_string(template.read_text()).render(**values) + '\n'
        # Jinja's default drops the final newline; restore its exact source shape.
        if template.read_text().endswith('\n'):
            text = text.rstrip('\n') + '\n'
        write(Path('/etc/systemd/system') / (NAMESPACE + '-' + name), text, 0o644)
    run(['systemctl', 'daemon-reload'])
    claim = Path(json.loads(consumer)['paths']['claimRoot'])
    claim.mkdir(parents=True, mode=0o700)
    write(claim / 'publication-v2.lock', b'')
    invocation = ['/usr/bin/node', original / 'controller/src/admission-cli.mjs']
    env = {'PATH': '/usr/bin:/bin', 'LANG': 'C', 'LC_ALL': 'C',
           'RELAY_CONSUMER_CONFIG': '/etc/' + NAMESPACE + '/consumer.json', 'RELAY_REPOSITORY': REPOSITORY}
    initialize = json.loads(run([*invocation, 'initialize'], env=env).stdout)
    status = json.loads(run([*invocation, 'status'], env=env).stdout)
    assert status['phase'] == 'open' and status['active'] == status['unknown'] == []
    result = {'revision': revision, 'tree': tree, 'syntheticInstalledBaseline': True,
        'historicalInstallerOrRustServiceRerun': False, 'originalConsumerSha256': digest(consumer.encode()),
        'initialize': initialize, 'status': status}
    write(ROOT / 'legacy-baseline.json', json.dumps(result, indent=2))
    return result


def external_module(source):
    spec = importlib.util.spec_from_file_location('repair119_external',
        source / 'deploy/ansible/tests/fixtures/native-installation-external.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    # Match the surviving Native Apps; these remain declared external responses.
    module.APP_PERMISSIONS['writer'] = {'metadata': 'read', 'contents': 'write',
        'issues': 'read', 'pull_requests': 'write', 'workflows': 'write',
        'actions': 'read', 'checks': 'read', 'statuses': 'read'}
    module.APP_PERMISSIONS['reviewer'] = {'metadata': 'read', 'issues': 'read',
        'pull_requests': 'write', 'actions': 'read', 'checks': 'read'}
    original = module.github_request

    def request(method, target, header, body, raw, contract, github):
        parsed = urlsplit(target)
        credential = module.issued_token(module.authorization(header))
        denial = ROOT / 'deny-repository-app'
        if (method == 'GET' and parsed.path == '/repos/' + REPOSITORY and credential
                and denial.exists() and denial.read_text().strip() == credential['role']):
            with (ROOT / 'denied-app-observations.jsonl').open('a') as stream:
                stream.write(json.dumps({'app': credential['role'], 'method': method,
                    'path': parsed.path, 'status': 403}) + '\n')
            return 403, {'message': 'Declared qualification denial for this App'}
        prefix = '/repos/' + PRODUCT
        model = json.loads((ROOT / 'accepted-products.json').read_text())
        if method == 'GET' and parsed.path.startswith(prefix + '/'):
            suffix = parsed.path[len(prefix):]
            if suffix == '/git/ref/heads/main':
                return 200, {'ref': 'refs/heads/main',
                             'object': {'type': 'commit', 'sha': model['main']}}
            if suffix.startswith('/git/commits/') and suffix.rsplit('/', 1)[1] in model['accepted']:
                return 200, {'sha': suffix.rsplit('/', 1)[1]}
            if suffix.startswith('/compare/'):
                old, separator, new = suffix.removeprefix('/compare/').partition('...')
                if separator and old in model['accepted'] and new == model['main']:
                    return 200, {'status': 'identical' if old == new else 'ahead',
                        'base_commit': {'sha': old}, 'merge_base_commit': {'sha': old}, 'behind_by': 0}
            return 404, {'fixture': 'unaccepted product'}
        return original(method, target, header, body, raw, contract, github)

    module.github_request = request
    original_handler = module.Handler

    class Handler(original_handler):
        def reply(self, value, status=200):
            path = urlsplit(self.path).path
            pause = ROOT / 'pause-first-pool-response'
            pool_state = Path('/var/lib/codex-relay-pools') / POOL / 'pool.json'
            if (pause.exists() and self.command == 'GET' and status == 200
                    and path == '/orgs/' + REPOSITORY.split('/')[0] + '/actions/runners'
                    and pool_state.is_file() and PENDING.is_file()):
                pending = json.loads(PENDING.read_bytes())
                pool = json.loads(pool_state.read_bytes())
                _, contract = module.configuration()
                member = contract['members'][0]
                record = pool['members'].get(member['id'], {})
                marker = Path(member['root']) / '.runner'
                if (pending['schemaVersion'] == '3' and record.get('phase') in ['register', 'registered']
                        and marker.is_file()):
                    registered = json.loads(marker.read_bytes())
                    rows = value.get('runners', [])
                    if any(row['id'] == registered['agentId'] and row['name'] == registered['agentName'] for row in rows):
                        checkpoint = ROOT / 'first-pool-response-checkpoint.json'
                        temporary = checkpoint.with_suffix('.tmp')
                        write(temporary, json.dumps({'operationId': pending['operationId'],
                            'poolProvision': pending['repair'].get('poolProvision'),
                            'poolSha256': digest(pool_state.read_bytes()), 'phase': record['phase'],
                            'runnerId': registered['agentId'], 'runnerName': registered['agentName']}))
                        os.replace(temporary, checkpoint)
                        deadline = time.monotonic() + 180
                        while pause.exists() and time.monotonic() < deadline:
                            time.sleep(0.05)
            # Retain the original model's authentication. Production belongs
            # to its own group and is added only to the organization inventory.
            if (self.command == 'GET' and path == '/orgs/' + REPOSITORY.split('/')[0] + '/actions/runners'
                    and status == 200 and isinstance(value, dict) and 'runners' in value):
                root = INSTALL / 'runner'
                marker, labels = root / '.runner', root / '.qualification-labels.json'
                if marker.is_file() and labels.is_file():
                    registered = json.loads(marker.read_bytes())
                    active = run(['systemctl', 'is-active', NAMESPACE + '-runner.service'], success=False).returncode == 0
                    row = {'id': registered['agentId'], 'name': registered['agentName'],
                        'status': 'online' if active else 'offline', 'busy': False,
                        'labels': [{'name': name, 'type': 'custom'} for name in json.loads(labels.read_bytes())]}
                    assert not any(item['id'] == row['id'] for item in value['runners'])
                    value = {**value, 'runners': [*value['runners'], row],
                             'total_count': value['total_count'] + 1}
            return super().reply(value, status)

    module.Handler = Handler
    return module


def serve(source):
    module = external_module(source)
    server = module.ThreadingHTTPServer(('127.0.0.1', 443), module.Handler)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(EXTERNAL / 'api.crt', EXTERNAL / 'api.key')
    server.socket = context.wrap_socket(server.socket, server_side=True)
    server.serve_forever()


def accepted(source, *others):
    revisions = [identity(source)['revision'], *others]
    write(ROOT / 'accepted-products.json', json.dumps({'main': revisions[0], 'accepted': revisions}))


def config_file(name, config):
    path = ROOT / (name + '.json')
    write(path, json.dumps(config, indent=2) + '\n')
    write(EXTERNAL / 'config.json', path.read_bytes())
    return path


def selected():
    current = INSTALL / 'current'
    return current.resolve().name if current.is_symlink() else None


def observe():
    paths = [INSTALL / name for name in ['relay-native-maintenance', 'relay-codex-smoke',
        'relay-production-local-apply', 'relay-runner-archive-check.py',
        'current/deployment-config.json', 'current/artifact-manifest.json']]
    paths += [Path('/etc') / NAMESPACE / 'consumer.json']
    units = list(Path('/etc/systemd/system').glob(NAMESPACE + '-*'))
    paths += [path for unit in units for path in ([unit] if not unit.is_dir() else unit.rglob('*'))]
    files = {str(path): {'sha256': digest(path.read_bytes()), 'mode': path.stat().st_mode & 0o777,
                        'uid': path.stat().st_uid, 'gid': path.stat().st_gid}
             for path in paths if path.is_file()}
    services = {suffix: run(['systemctl', 'show', NAMESPACE + '-' + suffix,
        '--property=ActiveState,SubState,UnitFileState'], success=False).stdout.strip()
        for suffix in ['app-server.service', 'app-server-control.socket',
                       'owner-app-server-proxy.service', 'owner-app-server-proxy.socket', 'runner.service']}
    return {'selected': selected(), 'pending': digest(PENDING.read_bytes()) if PENDING.exists() else None,
        'config': digest((INSTALL / 'current/deployment-config.json').read_bytes())
            if (INSTALL / 'current/deployment-config.json').exists() else None,
        'activeFiles': files, 'services': services}


def distributions(source):
    """Keep preflight acquisition distinct from the injected backend SDK."""
    import yaml
    defaults = yaml.safe_load((source / 'deploy/ansible/group_vars/all.yml').read_bytes())
    binary = INSTALL / 'codex-runtime/bin/codex'
    prepared_runner = Path('/var/cache') / NAMESPACE / (
        'actions-runner-linux-x64-' + defaults['relay_runner_package_version'] + '.tar.gz')
    official = {'provider': 'official checksum-bound preflight acquisition',
                'present': prepared_runner.is_file()}
    if prepared_runner.is_file():
        official['sha256'] = digest(prepared_runner.read_bytes())
        assert official['sha256'] == defaults['relay_runner_package_sha256']
    model = json.loads((EXTERNAL / 'external-inputs.json').read_bytes())
    sys.path.insert(0, str(source / 'deploy'))
    from config import compile_inputs
    selected_config = json.loads((INSTALL / 'current/deployment-config.json').read_bytes())
    member = compile_inputs(selected_config)['relay_general_runner_pool']['members'][0]
    listener = Path(member['root']) / 'bin/Runner.Listener'
    model_listener = digest((EXTERNAL / 'Runner.Listener').read_bytes())
    assert digest(listener.read_bytes()) == model_listener
    return {'codex': {'provider': 'official distribution',
                'version': run([binary, '--version']).stdout.strip(),
                'sha256': digest(binary.resolve().read_bytes())},
        'runnerPreflight': official,
        'runnerBackend': {'provider': 'declared synthetic distribution and SDK',
            'archiveSha256': model['relay_runner_package_sha256'],
            'installedListenerSha256': model_listener,
            'injection': '/usr/bin/ansible-playbook extra-vars external-inputs.json',
            'liveRunnerJobAcceptanceProven': False}}


def installer(source, config, name, *arguments, success=True, environment=None, input_data=None):
    argv = [sys.executable, source / 'deploy/relay-deploy.py', '--config', config,
            '--connection', 'local', '--log-root', ROOT / 'installer-private-logs', *arguments]
    result = run(argv, success=False, timeout=900,
                 input=input_data,
                 env={**os.environ, 'PATH': FIXTURE_PATH,
                      'PYTHONDONTWRITEBYTECODE': '1', **(environment or {})})
    write(ROOT / (name + '.log'), result.stdout + result.stderr)
    if success and result.returncode:
        raise RuntimeError(name + ' failed; inspect ' + str(ROOT / (name + '.log')))
    return result


def clone(source, name, fault=None, pause=False):
    destination = ROOT / name
    marker = ROOT / (name + '-fixture-source.json')
    binding = {'candidate': identity(source), 'fault': fault, 'pause': pause}
    if destination.exists():
        prior = json.loads(marker.read_text())
        assert prior['binding'] == binding and prior['snapshot'] == identity(destination)
        return destination
    run(['git', 'clone', '--no-hardlinks', source, destination])
    if fault or pause:
        import yaml
        path = destination / 'deploy/ansible/site.yml'
        play = yaml.safe_load(path.read_text())
        tasks = play[0]['post_tasks']
        switch = next(index for index, task in enumerate(tasks)
                      if task.get('name') == 'Select the fully staged Native source after all runtime roles')
        if fault:
            injection = {'name': 'Declared qualification irreparable target fault',
                'ansible.builtin.fail': {'msg': 'QUALIFICATION_IRREPARABLE_TARGET'},
                'when': ["relay_native_phase == 'apply'", 'not ansible_check_mode | bool']}
            if fault == 'configuration':
                injection['when'].append('not relay_codex_token_required | bool')
            tasks.insert(switch + (1 if fault == 'configuration' else 0), injection)
        if pause:
            injection = [{'name': 'Declared qualification Repair interruption checkpoint',
                'ansible.builtin.copy': {'content': 'after-current\n', 'dest': str(ROOT / 'checkpoint')},
                'when': "relay_native_phase == 'apply' and lookup('env', 'RELAY_REPAIR_QUALIFIER_PAUSE') == 'after-current' and not ansible_check_mode"},
                {'name': 'Wait for qualification cancellation after current switch',
                 'ansible.builtin.pause': {'seconds': 600},
                 'when': "relay_native_phase == 'apply' and lookup('env', 'RELAY_REPAIR_QUALIFIER_PAUSE') == 'after-current' and not ansible_check_mode"}]
            tasks[switch + 1:switch + 1] = injection
        write(path, yaml.safe_dump(play, sort_keys=False), 0o644)
        git(destination, 'add', 'deploy/ansible/site.yml')
        run(['git', '-c', 'core.hooksPath=/dev/null', '-C', destination,
             '-c', 'user.name=Native Repair TEST', '-c', 'user.email=fixture@example.invalid',
             'commit', '--quiet', '-m', 'Declare isolated installed fault injection'],
            env={**os.environ, 'GIT_AUTHOR_DATE': '2000-01-01T00:00:00+00:00',
                 'GIT_COMMITTER_DATE': '2000-01-01T00:00:00+00:00'})
    write(marker, json.dumps({'binding': binding, 'snapshot': identity(destination)}))
    return destination


def broker_clients(config, *, owner_direct=False):
    import pwd
    sys.path.insert(0, str(Path(json.loads(STATE.read_text())['baselineSource']) / 'deploy'))
    from config import app_server_identity
    observations = []
    client_source = INSTALL / 'current/reviewed-source/deploy/app-server-connection.mjs'
    rpc = r'''
import {pathToFileURL} from 'node:url';
let text='';for await(const chunk of process.stdin)text+=chunk;
const p=JSON.parse(text);
const {connectAppServer}=await import(pathToFileURL(p.module).href);
const c=await connectAppServer(p.socket,{onNotification(){},ownsRequest(){return false;}});
try{console.log(JSON.stringify(await c.request('command/exec',{
  cwd:p.cwd,permissionProfile:':danger-full-access',timeoutMs:90000,
  outputBytesCap:2000000,command:p.command
})));}finally{c.close();}
'''

    def native(socket, cwd, command):
        result = run(['/usr/bin/node', '--input-type=module', '--eval', rpc], input=json.dumps({
            'module': str(client_source), 'socket': socket, 'cwd': cwd, 'command': command}))
        value = json.loads(result.stdout)
        assert value['exitCode'] == 0, value
        return value['stdout']

    standard = app_server_identity(NAMESPACE)
    owner_socket = '/run/' + NAMESPACE + '-owner-app-server/control.sock'
    if owner_direct:
        # This is the known daemon created by prepare_owner_server, accessible
        # only to its root owner. The official reference is a symlink; retain
        # the installed client's strict canonical-socket guard.
        assert os.geteuid() == 0
        reference = Path('/root/.codex/app-server-control/app-server-control.sock')
        assert reference.lstat().st_uid == 0
        for parent in [reference.parent, *reference.parent.parents]:
            info = parent.lstat()
            assert stat.S_ISDIR(info.st_mode) and info.st_uid == 0 and not info.st_mode & 0o022
        canonical = reference.resolve(strict=True)
        info, parent_info = canonical.lstat(), canonical.parent.lstat()
        assert stat.S_ISSOCK(info.st_mode) and info.st_uid == 0 and not info.st_mode & 0o077
        assert stat.S_ISDIR(parent_info.st_mode) and parent_info.st_uid == 0 and not parent_info.st_mode & 0o022
        owner_socket = str(canonical)
    endpoints = [('standard-app-server', '/run/' + NAMESPACE + '-app-server/control.sock',
        '/var/lib/' + NAMESPACE + '/app-server/home', pwd.getpwnam(standard).pw_uid),
        ('privileged-owning-app-server' if owner_direct else 'privileged-app-server', owner_socket, '/root', 0)]
    for role in ['writer', 'reviewer']:
        argv = ['/usr/local/bin/relay-native-github', '--instance', NAMESPACE,
                role, REPOSITORY, 'gh', 'api', 'repos/' + REPOSITORY]
        result = run(argv)
        assert json.loads(result.stdout)['full_name'] == REPOSITORY
        observations.append({'route': 'root-administrator', 'uid': 0, 'app': role})
        for route, socket, cwd, uid in endpoints:
            assert int(native(socket, cwd, ['/usr/bin/id', '-u']).strip()) == uid
            assert json.loads(native(socket, cwd, argv))['full_name'] == REPOSITORY
            observations.append({'route': route, 'uid': uid, 'app': role})
    return observations


def prepare(source, *, legacy=True, owner_binary=None):
    require_container()
    source_identity = require_source(source)
    assert not ROOT.exists() and not INSTALL.exists() and not EXTERNAL.exists(), 'Use a fresh owned container'
    ROOT.mkdir(mode=0o700)
    (ROOT / 'keys').mkdir(mode=0o700)
    config = configuration(source)
    capabilities = json.loads((source / 'deploy/installation-contract.json').read_bytes())['capabilities']
    if not legacy and 'native-no-dedicated-runner-v1' in capabilities:
        config['environment'].pop('runner', None)
    path = ROOT / 'baseline.json'
    write(path, json.dumps(config, indent=2) + '\n')
    accepted(source)
    official = prepare_owner_server(source, owner_binary)
    module = external_module(source)
    module.prepare(path, source)
    # Only the owned container's broker trusts the fixture's loopback CA.
    write(Path('/etc/systemd/system') / (NAMESPACE + '-native-github-broker.service.d/fixture-ca.conf'),
        '[Service]\nEnvironment=NODE_EXTRA_CA_CERTS=/usr/local/share/ca-certificates/relay-native-qualification.crt\n', 0o644)
    baseline = seed_legacy(source, config) if legacy else {'revision': None,
        'syntheticInstalledBaseline': False, 'kind': 'fresh-uninstalled-namespace'}
    write(STATE, json.dumps({'baselineSource': str(source), 'baseline': baseline,
        'preparationSource': source_identity, 'officialOwnerCodex': official,
        'config': config, 'models': ['GitHub App/API/accepted-source answers',
            'Actions Runner distribution, registration and SDK availability'],
        'real': ['public installer', 'Ansible', 'source verification', 'protected files',
            'Unix users/groups/permissions', 'systemd', 'official Codex distribution', 'Native Broker'] + ([
                'frozen e75 compiler and admission initialize/status/quiesce/drain',
                'source-shaped old unit archive and withdrawal'] if legacy else []),
        'limits': ([
            'legacy baseline is reconstructed TEST state; historical full installer/Rust proof is reused from accepted #414'] if legacy else []) + [
            'no live organization permission, runner job acceptance, model call or production effect']}))
    api_log = (ROOT / 'external-api.log').open('w')
    api = subprocess.Popen([sys.executable, __file__, '--source', str(source), '--action', 'serve',
                            '--disposable-test'], stdout=api_log, stderr=api_log)
    write(ROOT / 'external-api.pid', str(api.pid))
    deadline = time.monotonic() + 10
    while True:
        try:
            with urlopen('https://api.github.com/', timeout=1):
                break
        except HTTPError as error:
            assert error.code == 404
            break
        except (URLError, OSError):
            assert api.poll() is None and time.monotonic() < deadline, 'Fixture API failed to start'
            time.sleep(0.1)
    assert selected() == baseline['revision'] and not PENDING.exists()
    write(ROOT / 'baseline-ready.json', json.dumps({'identity': baseline, **observe()}, indent=2))
    print('NATIVE_REPAIR_QUALIFICATION_PREPARED=' + json.dumps(baseline), flush=True)
    return config, path


def fresh(source, *, owner_binary=None, expect_yaml_absent=False, expect_curl_absent=False):
    """Prove the supported uninstalled target without controller-only modules."""
    require_container()
    assert not Path('/var/lib/codex-relay-pools').exists(), 'Prove the actual absent shared pool state root'
    import yaml
    target_yaml = run(['/usr/bin/python3', '-I', '-B', '-c', 'import yaml'], success=False).returncode == 0
    target_curl = shutil.which('curl')
    target_wget = shutil.which('wget')
    target_apt = run(['/usr/bin/python3', '-I', '-B', '-c', 'import apt'], success=False).returncode == 0
    assert not expect_yaml_absent or not target_yaml
    assert not expect_curl_absent or target_curl is None
    initial = {'controllerPython': sys.executable, 'controllerPyYaml': yaml.__version__,
        'fixedTargetPyYaml': target_yaml, 'fixedTargetAptBinding': target_apt,
        'targetCurl': target_curl, 'targetWget': target_wget, 'generalPoolStateRootInitiallyAbsent': True}
    config, path = prepare(source, legacy=False, owner_binary=owner_binary)
    result = installer(source, path, 'fresh-public-install', '--phase', 'install')
    expected = identity(source)
    assert result.returncode == 0 and selected() == expected['revision'] and not PENDING.exists()
    assert (INSTALL / 'current/deployment-config.json').read_bytes() == path.read_bytes()
    run(['systemctl', 'start', NAMESPACE + '-app-server.service', NAMESPACE + '-app-server-control.socket'])
    installer(source, path, 'fresh-paired-post-check', '--phase', 'post-check')
    apps = broker_clients(config)
    assert run(['/usr/bin/curl', '--version']).returncode == 0
    report = {'candidate': expected, 'initialDependencies': initial,
        'actualAutomaticCurlInstallation': target_curl is None and Path('/usr/bin/curl').exists(),
        'distributions': distributions(source),
        'apps': apps, 'dedicatedProduction': dedicated_absent(),
        'final': observe(), 'sourceMode': 'fresh public installer',
        'models': json.loads(STATE.read_text())['models'],
        'limits': json.loads(STATE.read_text())['limits']}
    write(ROOT / 'fresh-report.json', json.dumps(report, indent=2, sort_keys=True) + '\n')
    print('INSTALLED_NATIVE_FRESH_PREFLIGHT_PASS=' + json.dumps(report, sort_keys=True), flush=True)


def repair_arguments(failed, source, config, correction=None):
    arguments = ['--phase', 'repair', '--authorize-repair', '--repair-failed-operation', failed,
        '--repair-target', identity(source)['revision'], '--repair-config-sha256', digest(config.read_bytes()),
        '--expected-installed-head', selected()]
    if correction:
        arguments += ['--repair-operation', correction]
    return arguments


def receipt(result):
    assert 'RELAY_DEPLOYMENT_RESULT=PASS;phase=install;' not in result.stdout
    rows = [line.partition('=')[2] for line in result.stdout.splitlines()
            if line.startswith('RELAY_OWNER_LIFECYCLE_RESULT=')]
    assert len(rows) == 1, 'Expected one administrative completion receipt'
    value = json.loads(rows[0])
    assert value['action'] == 'repair' and value['transport'] == 'owner-local'
    assert value['kind'] == 'native-administrative-repair-result'
    assert 'workflowRunId' not in value and 'workflowRunAttempt' not in value
    return value


def dedicated_absent():
    unit = NAMESPACE + '-runner.service'
    assert run(['systemctl', 'is-active', unit], success=False).returncode != 0
    assert not (INSTALL / 'runner').exists()
    assert not (INSTALL / 'relay-production-local-apply').exists()
    assert not (Path('/etc/sudoers.d') / (NAMESPACE + '-production-apply')).exists()
    assert not (Path('/etc/systemd/system') / unit).exists()
    manifest = json.loads((INSTALL / 'current/artifact-manifest.json').read_bytes())
    assert manifest['nativeServices'] == {}
    return {'state': 'absent', 'managedServices': {}, 'registrationOrActivation': False}


def legacy_readback(failed, correction):
    retired = Path('/var/lib') / NAMESPACE / 'retired-runtime' / LEGACY
    original = INSTALL / 'releases' / LEGACY / 'reviewed-source'
    config = retired / 'files/config/consumer.json'
    baseline = json.loads((ROOT / 'legacy-baseline.json').read_text())
    assert digest(config.read_bytes()) == baseline['originalConsumerSha256']
    manifest = json.loads((retired / 'manifest.json').read_bytes())
    assert manifest['productRevision'] == LEGACY and manifest['gitTree'] == baseline['tree']
    for row in manifest['files']:
        assert digest((retired / row['archivePath']).read_bytes()) == row['sha256']
    env = {'PATH': '/usr/bin:/bin', 'LANG': 'C', 'LC_ALL': 'C',
           'RELAY_CONSUMER_CONFIG': str(config), 'RELAY_REPOSITORY': REPOSITORY}
    argv = ['/usr/bin/node', original / 'controller/src/admission-cli.mjs']
    status = json.loads(run([*argv, 'status'], env=env).stdout)
    assert status['phase'] == 'drained' and status['operationId'] == failed
    wrong = run([*argv, 'drain', '--operation', correction, '--timeout', '1'], env=env, success=False)
    write(ROOT / 'legacy-wrong-correction-uuid.log', wrong.stdout + wrong.stderr)
    assert wrong.returncode and 'ADMISSION_OPERATION_MISMATCH' in wrong.stdout + wrong.stderr
    for unit in [NAMESPACE + '-relay-manual-outcome.socket', NAMESPACE + '-relay-manual-outcome@.service']:
        assert not (Path('/etc/systemd/system') / unit).exists()
        assert (retired / 'files/units' / unit).is_file()
    return {'originalGate': status, 'wrongCorrectionUuidRejected': True,
            'originalConsumerSha256': baseline['originalConsumerSha256'],
            'archivedFiles': len(manifest['files'])}


def exercise(source):
    require_container()
    candidate = require_source(source)
    assert STATE.exists() and (ROOT / 'baseline-ready.json').exists()
    state = json.loads(STATE.read_text())
    config = state['config']
    early_source = clone(source, 'early-refusal-target')
    early_config = copy.deepcopy(config)
    unsafe_credential = ROOT / 'keys/unsafe-writer-metadata-probe'
    write(unsafe_credential, 'Synthetic metadata probe; contains no private key.\n', 0o644)
    early_config['environment']['writerCredential']['sourceKeyFile'] = str(unsafe_credential)
    early_path = config_file('early-refusal-config', early_config)
    early_before = observe()
    early = installer(early_source, early_path, 'early-preflight-credential-refusal', '--phase', 'install', success=False)
    assert early.returncode and not PENDING.exists() and observe() == early_before
    early_diagnostic = run(['journalctl', '--identifier=codex-relay-deployment', '--lines=1', '--output=cat']).stdout
    assert 'PREFLIGHT_CREDENTIAL_MISSING_OR_UNSAFE' in early_diagnostic
    write(ROOT / 'early-refusal-diagnostic.json', early_diagnostic)
    write(ROOT / 'early-refusal-readback.json', json.dumps({'before': early_before, 'after': observe()}, indent=2))
    product = clone(source, 'broken-product', fault='product')
    corrected = clone(source, 'corrected-product', pause=True)
    raw_path = config_file('product-input', config)
    if not PENDING.exists():
        failed_result = installer(product, raw_path, 'irreparable-product', '--phase', 'install', success=False)
        assert failed_result.returncode and PENDING.exists()
    failed_raw = PENDING.read_bytes()
    failed = json.loads(failed_raw)
    assert failed['schemaVersion'] == '2' and failed['target_head'] == identity(product)['revision']
    assert failed['configSha256'] == digest(raw_path.read_bytes())
    assert distributions(source)['runnerBackend']['installedListenerSha256'] == digest((EXTERNAL / 'Runner.Listener').read_bytes()), \
        'The General Runner must use the declared external distribution model'
    before = observe()
    accepted(corrected, candidate['revision'], failed['target_head'])
    substitution = installer(source, raw_path, 'unauthorized-product-substitution', '--phase', 'install', success=False)
    assert substitution.returncode and observe() == before and PENDING.read_bytes() == failed_raw
    recover = installer(product, raw_path, 'irreparable-original-recover', '--phase', 'install',
        '--authorize-install-recovery', '--install-recovery-operation', failed['operationId'],
        '--install-recovery-target', failed['target_head'], success=False)
    assert recover.returncode and PENDING.read_bytes() == failed_raw
    # Stopped listeners are unavailable for workflow dispatch. Root transport
    # must preserve the exact registrations and restore saved service intent.
    # The physical pool's actual service identity is source-owned.
    sys.path.insert(0, str(source / 'deploy'))
    from config import loads, compile_inputs
    values = compile_inputs(loads(raw_path.read_text(), source))
    pool_units = [member['service'] for member in values['relay_general_runner_pool']['members']
                  [:values['relay_general_runner_pool']['desiredCapacity']]]
    run(['systemctl', 'stop', *pool_units])
    arguments = repair_arguments(failed['operationId'], corrected, raw_path)
    checkpoint = ROOT / 'checkpoint'
    checkpoint.unlink(missing_ok=True)
    argv = [sys.executable, corrected / 'deploy/relay-deploy.py', '--config', raw_path,
        '--connection', 'local', '--log-root', ROOT / 'installer-private-logs', *arguments]
    log = (ROOT / 'interrupted-repair.log').open('w')
    process = subprocess.Popen(list(map(str, argv)), stdout=log, stderr=subprocess.STDOUT,
        env={**os.environ, 'PATH': FIXTURE_PATH, 'PYTHONDONTWRITEBYTECODE': '1',
             'RELAY_REPAIR_QUALIFIER_PAUSE': 'after-current'})
    deadline = time.monotonic() + 300
    while not checkpoint.exists():
        assert process.poll() is None and time.monotonic() < deadline, 'Repair did not reach actual pointer checkpoint'
        time.sleep(0.1)
    process.send_signal(signal.SIGTERM)
    assert process.wait(timeout=60) != 0
    log.close()
    pending = json.loads(PENDING.read_bytes())
    assert pending['schemaVersion'] == '3' and pending['operationId'] != failed['operationId']
    assert pending['repair']['failedRecordRaw'].encode() == failed_raw
    archive = PENDING.with_name(PENDING.name + '.repair-' + pending['operationId'] + '.json')
    # Pause an actual external response after local+remote registration and
    # durable pool state, then interrupt the same real owner controller.
    pool_pause = ROOT / 'pause-first-pool-response'
    pool_checkpoint = ROOT / 'first-pool-response-checkpoint.json'
    assert not (Path('/var/lib/codex-relay-pools') / POOL / 'pool.json').exists()
    write(pool_pause, 'Declared external-response interruption checkpoint.\n')
    pool_log = (ROOT / 'interrupted-after-pool-creation.log').open('w')
    pool_process = subprocess.Popen(list(map(str, [sys.executable, corrected / 'deploy/relay-deploy.py',
        '--config', raw_path, '--connection', 'local', '--log-root', ROOT / 'installer-private-logs',
        *repair_arguments(failed['operationId'], corrected, raw_path)])), stdout=pool_log,
        stderr=subprocess.STDOUT, env={**os.environ, 'PATH': FIXTURE_PATH, 'PYTHONDONTWRITEBYTECODE': '1'})
    try:
        deadline = time.monotonic() + 300
        while not pool_checkpoint.exists():
            assert pool_process.poll() is None and time.monotonic() < deadline, 'Repair did not reach actual first-pool registration'
            time.sleep(0.1)
        pool_process.send_signal(signal.SIGTERM)
        assert pool_process.wait(timeout=60) != 0
    finally:
        pool_pause.unlink(missing_ok=True)
        if pool_process.poll() is None:
            pool_process.terminate()
            pool_process.wait(timeout=60)
        pool_log.close()
    pool_interruption = json.loads(pool_checkpoint.read_bytes())
    assert pool_interruption['operationId'] == pending['operationId']
    assert pool_interruption['poolProvision']['kind'] == 'absent-general-pool-v1'
    assert json.loads(PENDING.read_bytes())['repair']['poolProvision'] == pool_interruption['poolProvision']
    result = installer(corrected, raw_path, 'resumed-product-repair',
        *repair_arguments(failed['operationId'], corrected, raw_path))
    product_receipt = receipt(result)
    assert not PENDING.exists() and selected() == identity(corrected)['revision']
    assert archive.is_file() and json.loads(archive.read_bytes())['repair']['failedRecordRaw'].encode() == failed_raw
    legacy = legacy_readback(failed['operationId'], pending['operationId'])
    assert run(['systemctl', 'is-active', NAMESPACE + '-app-server.service'], success=False).returncode != 0
    assert run(['systemctl', 'is-active', NAMESPACE + '-runner.service'], success=False).returncode != 0
    replay_before = observe()
    replay = installer(corrected, raw_path, 'completed-repair-readback',
        *repair_arguments(failed['operationId'], corrected, raw_path, pending['operationId']))
    assert receipt(replay) == product_receipt and observe() == replay_before
    run(['systemctl', 'start', NAMESPACE + '-app-server.service', NAMESPACE + '-app-server-control.socket'])
    installer(corrected, raw_path, 'paired-native-post-check', '--phase', 'post-check')
    paired_apps = broker_clients(config)
    production = dedicated_absent()
    proxy_units = [NAMESPACE + '-owner-app-server-proxy.socket', NAMESPACE + '-owner-app-server-proxy.service']
    run(['systemctl', 'stop', *proxy_units])
    assert all(run(['systemctl', 'is-active', unit], success=False).returncode for unit in proxy_units)
    stopped_proxy = {name: observe()['services'][name]
                     for name in ['owner-app-server-proxy.socket', 'owner-app-server-proxy.service']}
    broken_config = clone(source, 'configuration-target', fault='configuration')
    accepted(broken_config, candidate['revision'])
    invalid = config_file('irreparable-config', config)
    result = installer(broken_config, invalid, 'irreparable-config-install', '--phase', 'install', success=False)
    assert result.returncode and PENDING.exists() and selected() == identity(broken_config)['revision']
    failed_config = json.loads(PENDING.read_bytes())
    competing_before = observe()
    stale = installer(corrected, raw_path, 'stale-prior-repair',
        *repair_arguments(failed['operationId'], corrected, raw_path, pending['operationId']), success=False)
    assert stale.returncode and observe() == competing_before
    fixed_config = copy.deepcopy(config)
    fixed_config['environment']['codexTokenRequired'] = True
    fixed = config_file('corrected-config', fixed_config)
    # This time the pool has genuine saved registrations and an original
    # maintenance fence. Make its real listeners unavailable before Repair.
    run(['systemctl', 'stop', *pool_units])
    write(ROOT / 'deny-repository-app', 'reviewer\n')
    denied = installer(broken_config, fixed, 'repair-refuses-denied-reviewer',
        *repair_arguments(failed_config['operationId'], broken_config, fixed), success=False)
    assert denied.returncode and PENDING.exists()
    denied_pending = json.loads(PENDING.read_bytes())
    assert denied_pending['schemaVersion'] == '3'
    config_archive = PENDING.with_name(PENDING.name + '.repair-' + denied_pending['operationId'] + '.json')
    assert not config_archive.exists() and 'RELAY_OWNER_LIFECYCLE_RESULT=' not in denied.stdout
    denied_apps = [json.loads(line) for line in (ROOT / 'denied-app-observations.jsonl').read_text().splitlines()]
    assert any(value['app'] == 'reviewer' and value['status'] == 403 for value in denied_apps)
    from managed_pool import State
    fenced = State(Path('/var/lib/codex-relay-pools') / POOL).read()
    assert fenced['maintenance']['operation'] == failed_config['operationId']
    for member in values['relay_general_runner_pool']['members'][:values['relay_general_runner_pool']['desiredCapacity']]:
        assert json.loads((Path(member['root']) / '.qualification-labels.json').read_bytes()) == []
    write(ROOT / 'denied-app-repair-readback.json', json.dumps({'operation': denied_pending['operationId'],
        'failedOperation': failed_config['operationId'], 'pendingSha256': digest(PENDING.read_bytes()),
        'maintenance': fenced['maintenance'], 'noArchive': not config_archive.exists()}, indent=2))
    (ROOT / 'deny-repository-app').unlink()
    result = installer(broken_config, fixed, 'configuration-only-repair',
        *repair_arguments(failed_config['operationId'], broken_config, fixed))
    config_receipt = receipt(result)
    assert selected() == identity(broken_config)['revision'] and not PENDING.exists()
    assert (INSTALL / 'current/deployment-config.json').read_bytes() == fixed.read_bytes()
    assert all(run(['systemctl', 'is-active', unit], success=False).returncode for unit in proxy_units)
    config_correction = config_receipt['operationId']
    assert config_correction == denied_pending['operationId']
    run(['systemctl', 'stop', NAMESPACE + '-app-server.service'])
    before_stopped_readback = observe()
    stopped = installer(broken_config, fixed, 'archive-readback-refuses-stopped-standard',
        *repair_arguments(failed_config['operationId'], broken_config, fixed, config_correction), success=False)
    assert stopped.returncode and observe() == before_stopped_readback
    run(['systemctl', 'start', NAMESPACE + '-app-server.service'])
    restored_readback = installer(broken_config, fixed, 'archive-readback-after-owner-start',
        *repair_arguments(failed_config['operationId'], broken_config, fixed, config_correction))
    assert receipt(restored_readback) == config_receipt
    # Restoration uses the same explicit verified correction. It is not a
    # pointer reset: a later failed product has already replaced active helpers.
    run(['systemctl', 'stop', *pool_units])
    inactive_pool = {member['id']: json.loads((Path(member['root']) / '.runner').read_bytes())['agentId']
        for member in values['relay_general_runner_pool']['members'][:values['relay_general_runner_pool']['desiredCapacity']]}
    known_good = {'product': selected(), 'rawConfig': fixed.read_bytes()}
    another_bad = clone(source, 'broken-before-restoration', fault='product')
    result = installer(another_bad, fixed, 'failure-before-restoration', '--phase', 'install', success=False)
    assert result.returncode and PENDING.exists()
    restoration_failure = json.loads(PENDING.read_bytes())
    before_unsupported = observe()
    old_source = INSTALL / 'releases' / LEGACY / 'reviewed-source'
    unsupported = installer(old_source, fixed, 'unsupported-legacy-pointer-restoration',
        '--phase', 'repair', '--authorize-repair', '--repair-failed-operation', restoration_failure['operationId'],
        '--repair-target', LEGACY, '--repair-config-sha256', digest(fixed.read_bytes()),
        '--expected-installed-head', selected(), success=False)
    assert unsupported.returncode and observe() == before_unsupported
    accepted(broken_config, candidate['revision'])
    restored = installer(broken_config, fixed, 'verified-previous-native-restoration',
        *repair_arguments(restoration_failure['operationId'], broken_config, fixed))
    restoration_receipt = receipt(restored)
    assert not PENDING.exists() and selected() == known_good['product']
    assert (INSTALL / 'current/deployment-config.json').read_bytes() == known_good['rawConfig']
    for member in values['relay_general_runner_pool']['members'][:values['relay_general_runner_pool']['desiredCapacity']]:
        assert run(['systemctl', 'is-active', member['service']], success=False).returncode
        assert json.loads((Path(member['root']) / '.runner').read_bytes())['agentId'] == inactive_pool[member['id']]
    assert all(run(['systemctl', 'is-active', unit], success=False).returncode for unit in proxy_units)
    assert {name: observe()['services'][name] for name in stopped_proxy} == stopped_proxy
    apps = broker_clients(fixed_config, owner_direct=True)
    report = {'candidate': candidate, 'baseline': state['baseline'],
        'syntheticFaultSources': {'product': identity(product), 'configuration': identity(broken_config),
                                 'interruptedCorrection': identity(corrected)},
        'failedProductOperation': failed['operationId'], 'correctionOperation': pending['operationId'],
        'failedConfigurationOperation': failed_config['operationId'],
        'productRepairReceipt': product_receipt, 'configurationRepairReceipt': config_receipt,
        'verifiedRestorationReceipt': restoration_receipt,
        'distributions': distributions(source),
        'apps': apps, 'pairedAppsBeforeDeliberateProxyStop': paired_apps,
        'preservedStoppedProxy': stopped_proxy, 'deniedAppObservations': denied_apps,
        'interruptedFirstPoolCreation': pool_interruption, 'preservedInactiveRegisteredPool': inactive_pool,
        'production': production, 'legacyTransition': legacy, 'models': state['models'], 'real': state['real'],
        'limits': state['limits'],
        'cases': ['early credential refusal preserves active config/helpers/units/current',
            'irreparable product', 'unauthorized substitution refusal', 'exact original Recover failure',
            'stopped General listeners', 'Repair interrupted after pointer switch', 'same correction resume',
            'same correction interrupted after actual first pool registration and durable origin',
            'actual installed Reviewer client denial retains pending without archive or terminal success',
            'archive before pending cleanup', 'completed-operation readback', 'competing-operation refusal',
            'same-product exact configuration correction', 'unsupported old repair interface refuses without mutation',
            'previous working Native pair restored through complete verified Repair',
            'genuinely inactive Standard preserved',
            'dedicated Production absent throughout Apply/Recover/Repair',
            'offline registered General pool repaired under original fence',
            'configured stopped owner proxy preserved through configuration Repair and replay',
            'preexisting intentionally inactive registered General listeners preserved',
            'archive-only readback rejects stopped previously active Standard'], 'final': observe()}
    write(REPORT, json.dumps(report, indent=2, sort_keys=True) + '\n')
    print('INSTALLED_NATIVE_REPAIR_PASS=' + json.dumps(report, sort_keys=True), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--disposable-test', action='store_true', required=True)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--owner-codex-binary', type=Path,
        help='Previously qualified official binary for the separate TEST owner daemon')
    parser.add_argument('--expect-target-yaml-absent', action='store_true')
    parser.add_argument('--expect-target-curl-absent', action='store_true')
    parser.add_argument('--action', choices=['prepare', 'exercise', 'all', 'serve', 'fresh'], default='all')
    args = parser.parse_args()
    os.environ['PYTHONDONTWRITEBYTECODE'] = '1'
    sys.dont_write_bytecode = True
    if args.action == 'serve':
        return serve(args.source)
    if args.action == 'fresh':
        return fresh(args.source, owner_binary=args.owner_codex_binary,
            expect_yaml_absent=args.expect_target_yaml_absent,
            expect_curl_absent=args.expect_target_curl_absent)
    if args.action in ['prepare', 'all']:
        prepare(args.source, owner_binary=args.owner_codex_binary)
    if args.action in ['exercise', 'all']:
        exercise(args.source)


if __name__ == '__main__':
    main()
