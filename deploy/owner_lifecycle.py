#!/usr/bin/env python3
"""Fixed protected Native owner Apply/recover; no execution admission API."""
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import time

sys.dont_write_bytecode = True
from config import compile_inputs, deployment_repository, loads
from installed_config import read_protected, protected_parents
from lifecycle import (require, report_failure, start_failure_observation, stop_failure_observation,
                       observe_failure_state, print_terminal_failure, LifecycleCheckError)
from lifecycle_process import run as run_child, retain_failure
import git_intent
import repository_source
from timing import public_ansible_timing, public_apply_timing

ROOT = Path(__file__).resolve().parents[1]


def child_progress(line):
    from lifecycle import drain_progress
    if public_ansible_timing(line) or public_apply_timing(line):
        print(line, flush=True)
    elif re.fullmatch(r'RELAY_NATIVE_PROGRESS=[a-z-]+;target=[a-f0-9]{40}', line):
        print(line, flush=True)
    else:
        drain_progress(line)

def public_main(repository):
    require(re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repository), 'product-repository')
    path = '/repos/' + repository + '/git/ref/heads/main'
    headers = {'Accept': 'application/vnd.github+json', 'User-Agent': 'codex-relay-owner-lifecycle',
               'Cache-Control': 'no-cache'}
    raw, attempts = git_intent.github_response('GET', path, headers, limit=8192, expected=200)
    require(len(raw) <= 8192, 'accepted-main-unavailable')
    try:
        value = json.loads(raw)
    except (ValueError, UnicodeError):
        raise LifecycleCheckError('accepted-main-unavailable') from git_intent.GitHubRequestError(
            'GET', 'Git refs or objects', 200, 'invalid-response', attempts, 'non-transient')
    obj = value.get('object') if isinstance(value, dict) else None
    require(isinstance(obj, dict) and value.get('ref') == 'refs/heads/main' and obj.get('type') == 'commit'
            and re.fullmatch('[0-9a-f]{40}', obj.get('sha') if isinstance(obj.get('sha'), str) else ''),
            'accepted-main-unavailable')
    return obj['sha']

def clean_environment():
    return {'HOME': '/root', 'PATH': '/usr/bin:/bin', 'LANG': 'C.UTF-8',
            'GIT_CONFIG_NOSYSTEM': '1', 'GIT_CONFIG_GLOBAL': '/dev/null',
            'GIT_TERMINAL_PROMPT': '0', 'PYTHONDONTWRITEBYTECODE': '1'}

def public_primitive(argv, **options):
    # This child owns target mutations. Its private/streamed diagnostics cannot
    # prove absence of effects to the outer process, including on interruption.
    observe_failure_state(effect='possible')
    # This internal completion is consumed here, never forwarded as a second
    # public success receipt. Observe the whole stream, not clipped diagnostics.
    completion = None
    completions = 0
    def progress(line):
        nonlocal completion, completions
        if line.startswith('RELAY_DEPLOYMENT_RESULT='):
            completions += 1
            match = re.fullmatch(r'RELAY_DEPLOYMENT_RESULT=PASS;phase=install;runtime=native;revision=([0-9a-f]{40});operation=([0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})', line)
            if match:
                completion = {'revision': match[1], 'operation_id': match[2]}
        else:
            child_progress(line)
    result = run_child(argv, phase='owner-apply', dependency='public-deployment-primitive',
                     # Native backend cleanup owns two bounded ten-second
                     # TERM/KILL waits in a separate session. Keep its owner
                     # alive through that escalation and ordinary unwinding.
                     cleanup_timeout=30, forward=progress, **options)
    result.native_completion = completion if completions == 1 else None
    return result

def git(root, *arguments, environment=None):
    argv = ['/usr/bin/git', '-c', 'core.hooksPath=/dev/null',
        '-c', 'core.fsmonitor=false', '-c', 'core.attributesfile=/dev/null',
        '-C', str(root), *arguments]
    options = {'env': clean_environment() if environment is None else environment, 'text': True, 'timeout': 120}
    if arguments and arguments[0] == 'ls-tree':
        # This is semantic validation input, not a diagnostic transcript. Retain
        # the original complete tree reader: truncating it at the child evidence
        # limit would reject supported larger source trees or omit a path check.
        # Any failure still reaches the bounded protected reporter.
        return subprocess.run(argv, capture_output=True, check=True, **options).stdout.strip()
    return run_child(argv, **options, phase='owner-staging', dependency='source-git').stdout.strip()

def acquire_source(directory, repository, head, *, read_token=None):
    """Fresh protected Git only; never consume the runner's checkout/metadata."""
    require(re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repository)
            and re.fullmatch('[0-9a-f]{40}', head), 'source-binding')
    directory.mkdir(mode=0o700)
    git(directory, 'init', '--quiet', '--template=')
    read_environment = repository_source.git_read_environment(clean_environment(), repository, read_token)
    # curl must not discover an unrelated root .netrc or XDG credential state.
    # The fresh checkout contains no repository-controlled files before fetch.
    read_environment['HOME'] = str(directory)
    read_environment['XDG_CONFIG_HOME'] = str(directory / '.xdg-unused')
    try:
        git(directory, 'fetch', '--quiet', '--no-tags', '--depth=1',
            'https://github.com/' + repository + '.git', head,
            environment=read_environment)
    except (OSError, subprocess.SubprocessError):
        if read_token is not None:
            raise repository_source.ConsumerSourceError('CONSUMER_SOURCE_FETCH_FAILED') from None
        raise
    require(git(directory, 'rev-parse', 'FETCH_HEAD^{commit}') == head, 'source-head-mismatch')
    entries = git(directory, 'ls-tree', '-r', '--name-only', head).splitlines()
    require(entries and all(not p.startswith('/') and '..' not in p.split('/')
                           and not any(x.lower() == '.git' for x in p.split('/')) for p in entries),
            'source-path-unsafe')
    require(all(row.split()[0] in ['100644', '100755']
                for row in git(directory, 'ls-tree', '-r', head).splitlines()), 'source-mode-unsafe')
    git(directory, 'checkout', '--quiet', '--detach', head)
    require(not git(directory, 'status', '--porcelain', '--untracked-files=all'), 'source-dirty')
    return directory

def git_anchor(installed, product_root=None):
    """Read only the protected source locator, never installed desired values."""
    import stat
    product_root = ROOT if product_root is None else Path(product_root)
    release = product_root.parent
    install = release.parent.parent
    require(release.name == installed and release.parent.name == 'releases'
            and product_root.name == 'reviewed-source', 'installed-release-path')
    current = install / 'current'
    protected_parents(current)
    metadata = current.lstat()
    require(stat.S_ISLNK(metadata.st_mode) and metadata.st_uid == 0
            and os.readlink(current) == str(release), 'installed-current-binding')
    identity = json.loads(read_protected(product_root / '.relay-source.json', {0o644, 0o640, 0o600})[0])
    manifest = json.loads(read_protected(release / 'artifact-manifest.json', {0o640, 0o600})[0])
    require(isinstance(identity, dict) and isinstance(manifest, dict) and identity.get('revision') == installed
            and isinstance(identity.get('tree'), str) and re.fullmatch('[0-9a-f]{40}', identity['tree'])
            and all(manifest.get(key) == installed for key in ['commit', 'resolvedRevision', 'installedRevision'])
            and manifest.get('gitTree') == identity.get('tree'), 'installed-source-head')
    locator = Path('/etc') / install.name / 'deployment-source.json'
    binding = json.loads(read_protected(locator, {0o600}, group=0)[0])
    require(isinstance(binding, dict) and set(binding) in [
        {'repository', 'configPath', 'owner', 'productRepository'},
        {'repository', 'configPath', 'owner', 'productRepository', 'qualificationProductSha'}], 'git-source-locator')
    # An optional exact qualification pin is provisioned only by the root TEST
    # operator. Git configuration and workflow inputs cannot create this field.
    require('qualificationProductSha' not in binding
            or isinstance(binding['qualificationProductSha'], str)
            and re.fullmatch('[0-9a-f]{40}', binding['qualificationProductSha']), 'git-qualification-pin')
    return install, binding, manifest

def selected_config(source, raw):
    """The accepted target interprets its schema, including future additions."""
    program = '''import json, sys
sys.dont_write_bytecode = True
sys.path.insert(0, sys.argv[1])
from config import loads, compile_inputs
from pathlib import Path
raw = sys.stdin.buffer.read(65537)
if len(raw) > 65536: raise ValueError()
c = loads(raw.decode('utf-8'), Path(sys.argv[1]).parent)
if 'generalRunnerPool' in c['consumer']:
    c = loads(json.dumps(c, sort_keys=True, separators=(',', ':'), ensure_ascii=False), Path(sys.argv[1]).parent)
print(json.dumps({'config': c, 'values': compile_inputs(c)}))
'''
    result = subprocess.run(['/usr/bin/python3', '-I', '-c', program, str(source / 'deploy')],
        input=raw, env=clean_environment(), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        check=False, timeout=180)
    if result.returncode:
        raise LifecycleCheckError('git-selected-config-invalid') from subprocess.CalledProcessError(
            result.returncode, 'fixed-selected-config-parser', output=result.stdout, stderr=getattr(result, 'stderr', ''))
    if len(result.stdout) > 524288:
        raise retain_failure(LifecycleCheckError('git-selected-config-invalid'), result)
    try:
        parsed = json.loads(result.stdout)
    except (ValueError, UnicodeError) as error:
        raise retain_failure(LifecycleCheckError('git-selected-config-invalid'), result) from error
    if not (isinstance(parsed, dict) and isinstance(parsed.get('config'), dict)
            and isinstance(parsed.get('values'), dict)):
        raise retain_failure(LifecycleCheckError('git-selected-config-invalid'), result)
    return parsed['config'], parsed['values']

def git_target_capability(source):
    """Recognize the retained Git interface without parsing a future full schema."""
    from config import unique_object
    import stat
    source = Path(source)
    require(source.is_absolute() and source.is_dir() and not source.is_symlink()
            and (source / 'deploy').is_dir() and not (source / 'deploy').is_symlink(),
            'git-target-source-root-invalid')
    path = source / 'deploy/installation-contract.json'
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        raise LifecycleCheckError('git-target-installation-contract-missing') from None
    except OSError:
        raise LifecycleCheckError('git-target-installation-contract-invalid') from None
    try:
        with os.fdopen(fd, 'rb') as stream:
            before = os.fstat(stream.fileno())
            require(stat.S_ISREG(before.st_mode) and before.st_nlink == 1
                    and 0 < before.st_size <= 65536, 'git-target-installation-contract-invalid')
            raw = stream.read(65537)
            stamp = lambda value: (value.st_dev, value.st_ino, value.st_mode, value.st_nlink,
                value.st_uid, value.st_gid, value.st_size, value.st_mtime_ns, value.st_ctime_ns)
            require(len(raw) == before.st_size and stamp(before) == stamp(os.fstat(stream.fileno()))
                    and stamp(before) == stamp(path.lstat()), 'git-target-installation-contract-invalid')
        metadata = json.loads(raw, object_pairs_hook=unique_object)
        capabilities = metadata.get('capabilities') if isinstance(metadata, dict) else None
        require(isinstance(metadata, dict) and type(metadata.get('schemaVersion')) is int
                and 0 < metadata['schemaVersion'] <= 9007199254740991
                and type(metadata.get('epoch')) is int and 0 < metadata['epoch'] <= 9007199254740991
                and isinstance(capabilities, list) and len(capabilities) <= 64
                and all(isinstance(value, str) and re.fullmatch('[A-Za-z0-9][A-Za-z0-9._-]{0,127}', value)
                        for value in capabilities)
                and len(capabilities) == len(set(capabilities)), 'git-target-installation-contract-invalid')
    except (OSError, UnicodeError, ValueError, TypeError):
        raise LifecycleCheckError('git-target-installation-contract-invalid') from None
    require('git-desired-v1' in capabilities, 'git-target-installation-contract-unsupported')
    return frozenset(capabilities)


def git_result(install, target, receipt, desired):
    release = install / 'releases' / target
    current = install / 'current'
    protected_parents(current)
    info = current.lstat()
    require(stat.S_ISLNK(info.st_mode) and info.st_uid == 0 and current.resolve(strict=True) == release,
            'git-current-readback-mismatch')
    manifest = json.loads(read_protected(release / 'artifact-manifest.json', {0o640, 0o600})[0])
    raw = read_protected(release / 'deployment-config.json', {0o600}, group=0)[0]
    attested = manifest.get('gitConfigReceipt')
    keys = ['product_repository', 'product_sha', 'config_repository', 'config_sha',
            'config_blob_sha', 'config_path', 'config_sha256']
    require(manifest.get('runtime') == 'native' and isinstance(attested, dict)
            and all(attested.get(key) == receipt.get(key) for key in keys)
            and all(manifest.get(key) == target for key in ['commit', 'installedRevision', 'resolvedRevision'])
            and manifest.get('deploymentConfigSha256') == hashlib.sha256(raw).hexdigest()
            and receipt.get('config_sha256') == hashlib.sha256(raw).hexdigest(),
            'git-pair-readback-mismatch')
    effective, _ = selected_config(release / 'reviewed-source', raw)
    require(effective == desired, 'git-effective-config-readback-mismatch')
    return {'installed_product_sha': manifest['installedRevision'],
            'installed_config_sha': attested['config_sha']}


def run_git(request, token, *, installed_source=None):
    ordinary = request.startswith('git-available-v1:')
    match = re.fullmatch(r'(?:git-result-v1|git-available-v1):(apply|recover):([0-9a-f]{40}):([0-9a-f]{40}):([1-9][0-9]{0,19}):([1-9][0-9]{0,15})', request)
    require(os.geteuid() == 0 and match is not None, 'native-git-argument-contract')
    action, installed, config_sha, run_id, dispatch_attempt = match.groups()
    require(not ordinary or action == 'apply', 'native-ordinary-apply-only')
    install, binding, original = git_anchor(installed, installed_source)
    require(not ordinary or not os.path.lexists(Path('/var/lib') / (install.name + '-production-operation.json')),
            'native-ordinary-pending-use-original-recover')
    recovery = retained = retained_receipt = None
    if action == 'recover':
        # A fresh dispatch authorizes continuation, not another target selection.
        # Bind the original protected operation and staged pair before querying
        # any moving Git reference or acquiring source into disposable staging.
        from native_operation import read
        from native_maintenance import installed as inspect
        from git_source_locator import operation_receipt
        from native_reservation_recovery import desired_pair
        recovery_path = Path('/var/lib') / (install.name + '-production-operation.json')
        recovery = read(recovery_path)
        require(recovery['schemaVersion'] == '2', 'native-repair-explicit-continuation-required')
        retained = inspect(install / 'releases' / recovery['target_head'] / 'reviewed-source', current_required=False)
        retained_inputs = desired_pair(recovery_path, recovery, retained)
        raw = retained_inputs['configRaw'].encode()
        require(retained['manifest'].get('runtime') == 'native' and retained['install'] == install
                and (installed == recovery['target_head'] or recovery['previousRevision'] == installed)
                and hashlib.sha256(raw).hexdigest() == recovery['configSha256'],
                'original-native-recovery-pair-required')
        retained_config, retained_values = selected_config(retained['source'], raw)
        require(Path(retained_values['relay_install_root']) == install
                and retained_config['consumer']['owner'].casefold() == binding['owner'].casefold(),
                'original-native-recovery-authority-changed')
        retained_receipt = operation_receipt(retained_config, recovery['target_head'], retained_inputs['receipt'], raw)
        require(retained_receipt['config_repository'] == binding['repository']
                and retained_receipt['config_path'] == binding['configPath']
                and retained_receipt['product_repository'] == binding['productRepository'],
                'original-native-recovery-authority-changed')
        def recovery_unchanged():
            require(read(recovery_path) == recovery
                    and git_anchor(installed, installed_source) == (install, binding, original)
                    and inspect(retained['source'], current_required=False) == retained
                    and desired_pair(recovery_path, recovery, retained) == retained_inputs,
                    'original-native-recovery-input-changed')
    frozen = git_intent.resolve_pair(binding, {'action': action, 'configSha': config_sha, 'runId': int(run_id)}, token)
    receipt, raw = frozen['receipt'], frozen['config_bytes']
    attempt = frozen.get('workflow_run_attempt')
    require(type(attempt) is int and 0 < attempt <= 9007199254740991
            and attempt == int(dispatch_attempt), 'native-result-attempt-unproven')
    if recovery is not None:
        stable = ['config_repository', 'config_path', 'config_sha', 'config_blob_sha', 'config_sha256', 'product_repository']
        stable += [key for key in ['config_repository_id', 'product_repository_id'] if key in retained_receipt]
        require(raw == retained_inputs['configRaw'].encode()
                and all(receipt.get(key) == retained_receipt.get(key) for key in stable)
                and (receipt['product_sha'] == recovery['target_head']
                     or retained_config['source'].get('revision', 'main') == 'main'
                     and receipt['source_policy'] == 'accepted-main'), 'original-native-recovery-pair-changed')
        # Pair provenance stays frozen. These two fields describe this freshly
        # authorized workflow transport, including its current same-run holders.
        receipt = {**retained_receipt, 'workflow_run_id': receipt['workflow_run_id'], 'action': receipt['action']}
        recovery_unchanged()
    target = receipt['product_sha']
    stage = Path('/var/lib') / install.name / 'production-apply'
    protected_parents(stage / 'entry')
    with tempfile.TemporaryDirectory(prefix='native-owner-', dir=stage) as temporary:
        work = Path(temporary)
        source = acquire_source(work / 'product', binding['productRepository'], target)
        capabilities = git_target_capability(source)
        require(not ordinary or 'native-available-apply-v1' in capabilities,
                'native-ordinary-target-unsupported-use-compatible-or-admin-route')
        require('native-infrastructure-v1' in capabilities, 'native-target-required')
        require('native-installation-result-v1' in capabilities,
                'native-installation-result-required')
        desired, values = selected_config(source, raw)
        require(Path(values['relay_install_root']) == install and desired['consumer']['owner'].casefold() == binding['owner'].casefold(),
                'git-config-target-mismatch')
        policy = desired['environment']['localApply']
        require(policy.get('source') == 'git' and policy['repository'] == binding['repository']
                and policy['configPath'] == binding['configPath'], 'git-config-source-mismatch')
        config_path, receipt_path = work / 'config.json', work / 'receipt.json'
        config_path.write_bytes(raw);config_path.chmod(0o600)
        receipt_path.write_text(json.dumps(receipt));receipt_path.chmod(0o600)
        argv = ['/usr/bin/python3', str(source / 'deploy/relay-deploy.py'), '--config', str(config_path),
            '--phase', 'install', '--connection', 'local', '--resolved-revision', target,
            '--expected-installed-head', installed, '--git-config-receipt', str(receipt_path),
            '--log-root', '/var/lib/' + install.name + '/owner-lifecycle-logs']
        if action == 'recover':
            require(recovery['target_head'] == target and recovery['configSha256'] == hashlib.sha256(raw).hexdigest(),
                    'original-native-recovery-pair-required')
            argv += ['--authorize-install-recovery', '--install-recovery-operation', recovery['operationId'],
                     '--install-recovery-target', target]
        reservation = not ordinary and desired['environment']['localApply'].get('poolReservation') == 'same-run-v1'
        if ordinary:
            argv += ['--ordinary-apply', '--native-ordinary-attempt', str(attempt)]
        if reservation:
            attempt = frozen.get('workflow_run_attempt')
            require(type(attempt) is int and attempt > 0, 'native-reservation-attempt-unproven')
            argv += ['--native-reservation-attempt', str(attempt)]
        if recovery is not None:
            recovery_unchanged()
        result = public_primitive(argv, env=clean_environment(), **({'input': token.encode() + b'\n'} if reservation or ordinary else {}))
        completion = result.native_completion
        require(isinstance(completion, dict) and completion['revision'] == target
                and (recovery is None or completion['operation_id'] == recovery['operationId']),
                'native-installation-completion-unproven')
        checked = git_result(install, target, receipt, desired)
    terminal = {key: receipt[key] for key in ['action', 'workflow_run_id',
        'product_repository', 'product_sha', 'config_repository', 'config_path', 'config_sha',
        'config_blob_sha', 'config_sha256', 'source_policy']}
    terminal.update(schema_version=1, status='VERIFIED', operation_id=completion['operation_id'],
                    workflow_run_attempt=attempt, verification='native-installation', **checked)
    print('RELAY_OWNER_LIFECYCLE_RESULT=' + json.dumps(terminal, sort_keys=True, separators=(',', ':')), flush=True)


def run(request, *, installed_source=None):
    selected = request.split(':')
    action = selected[1] if selected[0] == 'git' and len(selected) > 1 else selected[0]
    if action in ['apply', 'recover']:
        observe_failure_state(phase=action)
    match = re.fullmatch(r'(apply|recover):([0-9a-f]{40}):([0-9a-f]{40})', request)
    require(os.geteuid() == 0 and match is not None, 'native-owner-argument-contract')
    action, installed, dispatch_head = match.groups()
    require(installed_source is None or action == 'recover', 'native-recovery-bootstrap-route-only')
    from native_maintenance import installed as inspect
    context = inspect(ROOT if installed_source is None else Path(installed_source))
    config = loads(context['configRaw'], ROOT)
    require(context['revision'] == installed and config['environment']['localApply'].get('source', 'checkout') != 'git',
            'native-installed-owner-binding-required')
    repository = deployment_repository(config)
    require(public_main(repository) == dispatch_head, 'consumer-dispatch-stale')
    product = config['source']['repository'].removeprefix('https://github.com/').removeprefix('git@github.com:').removesuffix('.git')
    recovery = None
    if action == 'recover':
        from native_operation import read
        recovery_path = Path('/var/lib') / (context['install'].name + '-production-operation.json')
        recovery = read(recovery_path)
        require(recovery['schemaVersion'] == '2', 'native-repair-explicit-continuation-required')
        target = recovery['target_head']
        desired = inspect(context['install'] / 'releases' / target / 'reviewed-source', current_required=False)
        from native_reservation_recovery import desired_pair
        original_inputs = desired_pair(recovery_path, recovery, desired)
        require(desired['manifest'].get('runtime') == 'native'
                and desired['install'] == context['install']
                and (context['revision'] == target or recovery['previousRevision'] == context['revision'])
                and hashlib.sha256(original_inputs['configRaw'].encode()).hexdigest() == recovery['configSha256'],
                'original-native-recovery-pair-required')
        if installed_source is not None:
            selected = inspect(ROOT, current_required=False)
            require(selected['source'] == desired['source'] and selected['revision'] == target
                    and selected['configRaw'] == desired['configRaw'], 'native-selected-recovery-source-mismatch')
    else:
        target = public_main(product)
    stage = Path('/var/lib') / context['install'].name / 'production-apply'
    protected_parents(stage / 'entry')
    with tempfile.TemporaryDirectory(prefix='native-owner-', dir=stage) as temporary:
        work = Path(temporary)
        # Recovery keeps the original exact target and raw configuration. The
        # ordinary protected Git transport supplies that same source revision;
        # it never selects a new product or consumer revision for this operation.
        source = acquire_source(work / 'product', product, target)
        require('native-infrastructure-v1' in git_target_capability(source), 'native-target-required')
        policy = config['environment']['localApply']
        raw = (original_inputs['configRaw'] if recovery else context['configRaw']).encode()
        consumer_revision = original_inputs['consumerRevision'] if recovery else context['manifest'].get('consumerRevision')
        if recovery is not None:
            require(consumer_revision is None or isinstance(consumer_revision, str)
                    and re.fullmatch('[a-f0-9]{40}', consumer_revision), 'original-native-recovery-consumer-invalid')
        if recovery is None and policy.get('source', 'checkout') == 'checkout':
            consumer = acquire_source(work / 'consumer', repository, dispatch_head)
            relative = compile_inputs(config)['relay_consumer_deployment_config_relative']
            raw = (consumer / relative).read_bytes()
            consumer_revision = dispatch_head
        path = work / 'config.json';path.write_bytes(raw);path.chmod(0o600)
        argv = ['/usr/bin/python3', str(source / 'deploy/relay-deploy.py'), '--config', str(path),
            '--phase', 'install', '--connection', 'local', '--resolved-revision', target,
            '--expected-installed-head', installed,
            '--log-root', '/var/lib/' + context['install'].name + '/owner-lifecycle-logs']
        if consumer_revision:
            argv += ['--consumer-revision', consumer_revision]
        if recovery is not None:
            argv += ['--authorize-install-recovery', '--install-recovery-operation', recovery['operationId'],
                     '--install-recovery-target', target]
            receipt = original_inputs['receipt']
            require(receipt is None or isinstance(receipt, dict), 'original-native-recovery-receipt-invalid')
            if receipt is not None and receipt.get('source') == 'owner-file':
                repository = desired['config']['source']['repository'].removeprefix('https://github.com/').removeprefix(
                    'git@github.com:').removesuffix('.git')
                require(receipt == {'source':'owner-file','config_sha256':recovery['configSha256'],
                    'product_repository':repository,'product_sha':target}, 'original-native-recovery-receipt-invalid')
            elif receipt is not None:
                receipt_path = work / 'receipt.json'
                receipt_path.write_text(json.dumps(receipt));receipt_path.chmod(0o600)
                argv += ['--git-config-receipt', str(receipt_path)]
        public_primitive(argv, env=clean_environment())
    print(f'RELAY_OWNER_LIFECYCLE_RESULT=VERIFIED;requested={target};installed={target}', flush=True)


DIAGNOSTIC_LOG_ROOT = Path('/var/lib')
DIAGNOSTIC_LOG_NAME = r'relay-[0-9a-f]{12}-[a-z-]{1,40}-[A-Za-z0-9_-]{6,32}[.]log'


def read_diagnostic_log(context, name):
    """Read one fixed protected log, exposing identity and safe counts only."""
    from native_operation import protected, stamp
    require(re.fullmatch(DIAGNOSTIC_LOG_NAME, name or ''), 'diagnostic-log-name-invalid')
    path = DIAGNOSTIC_LOG_ROOT / context['install'].name / 'owner-lifecycle-logs' / name
    before = protected(path)
    require(stat.S_IMODE(before.st_mode) in [0o600, 0o640] and before.st_size <= 64*1024*1024,
            'diagnostic-log-file-unsafe')
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    digest, size, lines = hashlib.sha256(), 0, 0
    with os.fdopen(descriptor, 'rb') as stream:
        require(stamp(os.fstat(stream.fileno())) == stamp(before), 'diagnostic-log-changed')
        while chunk := stream.read(65536):
            size += len(chunk)
            require(size <= before.st_size, 'diagnostic-log-changed')
            digest.update(chunk);lines += chunk.count(b'\n')
        require(stamp(os.fstat(stream.fileno())) == stamp(before) and size == before.st_size,
                'diagnostic-log-changed')
    require(stamp(path.lstat()) == stamp(before), 'diagnostic-log-changed')
    return {'name': name, 'bytes': size, 'lines': lines, 'sha256': digest.hexdigest(),
            'content': 'retained-in-protected-host-log'}


def diagnose(request):
    from native_maintenance import installed as inspect
    match = re.fullmatch(r'diagnose:([0-9a-f]{40})(?::(' + DIAGNOSTIC_LOG_NAME + r'))?', request)
    require(os.geteuid() == 0 and match is not None, 'native-diagnose-argument-contract')
    context = inspect(ROOT)
    require(context['revision'] == match[1], 'native-installed-owner-binding-required')
    result = {'revision': context['revision'], 'runtime': 'native'}
    if match[2]:
        result['log'] = read_diagnostic_log(context, match[2])
    print('RELAY_NATIVE_DIAGNOSIS=' + json.dumps(result, sort_keys=True))


def main(arguments=None, token_stream=None):
    args = sys.argv[1:] if arguments is None else arguments
    previous_umask = os.umask(0o077)
    observation = start_failure_observation('owner')
    previous = signal.getsignal(signal.SIGTERM)
    def terminate(signum, frame):
        raise KeyboardInterrupt('owner lifecycle terminated')
    signal.signal(signal.SIGTERM, terminate)
    try:
        require(len(args) == 1 or len(args) == 3 and args[0].startswith(('git-result-v1:', 'git-available-v1:', 'recover:'))
                and args[1] == '--installed-source' and Path(args[2]).is_absolute(), 'argument-contract')
        if args[0].startswith(('git-result-v1:', 'git-available-v1:')):
            token = git_intent.read_token(sys.stdin.buffer if token_stream is None else token_stream)
            run_git(args[0], token, installed_source=args[2] if len(args) == 3 else None)
        elif args[0].startswith('diagnose:'):
            diagnose(args[0])
        else:
            run(args[0], **({'installed_source': args[2]} if len(args) == 3 else {}))
        return 0
    except (Exception, KeyboardInterrupt) as error:
        print_terminal_failure(error, 'native-owner-lifecycle', report_failure, owner_summary=True)
        print('RELAY_OWNER_LIFECYCLE_BLOCKED=inspect-original-operation-and-protected-log', file=sys.stderr)
        return 1
    finally:
        signal.signal(signal.SIGTERM, previous)
        stop_failure_observation(observation)
        os.umask(previous_umask)


if __name__ == '__main__':
    raise SystemExit(main())
