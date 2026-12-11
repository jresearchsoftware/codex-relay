#!/usr/bin/env python3
"""Fixed protected owner apply/stop/resume composition; no caller-selected paths."""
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
from deployment_lock import acquire
from installed_config import verify as installed_config, read_protected, protected_parents
from lifecycle import (execute, require, progress, report_failure, failure_reporting_source,
                       start_failure_observation, stop_failure_observation, observe_failure_state,
                       observe_target_mutation, print_terminal_failure, LifecycleCheckError,
                       deployment_diagnosis, read_post_check, public_log_reference, child_deployment_failure_code)
from lifecycle_process import run as run_child, retain_failure
import git_intent
import repository_source
from timing import public_ansible_timing, public_apply_timing

ROOT = Path(__file__).resolve().parents[1]
PREDISPATCH_RETENTION_CAPABILITY = 'predispatch-retention-v1'


def target_source_arguments(install, source):
    """New installed gates accept a proof path; retained gates keep their ABI."""
    if source is None:
        return ()
    try:
        current = Path(install) / 'current'
        info = current.lstat()
        require(stat.S_ISLNK(info.st_mode) and info.st_uid == 0, 'installed-current-binding')
        release = Path(os.readlink(current))
        require(release.parent == Path(install) / 'releases' and re.fullmatch('[a-f0-9]{40}', release.name),
                'installed-current-binding')
        raw, _ = read_protected(release / 'reviewed-source/deploy/installation-contract.json', {0o644, 0o640, 0o600})
    except FileNotFoundError:
        return ()
    metadata = json.loads(raw)
    return ('--target-source', str(source)) if PREDISPATCH_RETENTION_CAPABILITY in metadata.get('capabilities', []) else ()


PROJECTION_PREFLIGHT_SCRIPT = failure_reporting_source() + '''import json, sys
from pathlib import Path
sys.dont_write_bytecode = True
source = Path(sys.argv[1])
sys.path.insert(0, str(source / 'deploy'))
try:
    raw = sys.stdin.buffer.read(262145)
    if len(raw) > 262144:
        raise ValueError()
    from config import loads
    from workflow_projection import verify
    config = loads(raw.decode('utf-8'), source)
    if 'generalRunnerPool' in config['consumer']:
        config = loads(json.dumps(config, sort_keys=True, separators=(',', ':'), ensure_ascii=False), source)
    verify(config, sys.argv[2], source, Path(sys.argv[3]))
    print('WORKFLOW_PREFLIGHT=PASS')
except Exception as error:
    import os
    if os.geteuid() == 0 and os.getuid() == 0:
        report_failure(error, 'workflow-preflight')
    print('WORKFLOW_REVIEW_REQUIRED', file=sys.stderr)
    sys.exit(1)
'''


def projection_preflight(source, target, consumer, config):
    """Validate with the frozen target's code, never the installed renderer."""
    try:
        result = run_child(['/usr/bin/python3', '-I', '-c', PROJECTION_PREFLIGHT_SCRIPT,
                             str(source), target, str(consumer)],
            input=json.dumps(config), env=clean_environment(), text=True, timeout=180,
            phase='owner-preflight', dependency='workflow-projection')
    except subprocess.CalledProcessError as error:
        raise LifecycleCheckError('WORKFLOW_REVIEW_REQUIRED;consumer-projection-must-match-selected-target') from error
    if result.stdout != 'WORKFLOW_PREFLIGHT=PASS\n':
        raise retain_failure(LifecycleCheckError('WORKFLOW_REVIEW_REQUIRED;consumer-projection-must-match-selected-target'), result)


POOL_PREFLIGHT_SCRIPT = failure_reporting_source() + '''import json, re, sys
sys.dont_write_bytecode = True
sys.path.insert(0, sys.argv[1])
try:
    raw = sys.stdin.buffer.read(262145)
    if len(raw) > 262144:
        raise ValueError()
    from managed_pool_transport import preflight_pool
    preflight_pool(None, None, json.loads(raw), local=True)
    print('MANAGED_POOL_PREFLIGHT=PASS')
except Exception as error:
    import os
    if os.geteuid() == 0 and os.getuid() == 0:
        report_failure(error, 'managed-pool-preflight')
    code = str(error)
    print(code if re.fullmatch('MANAGED_POOL_[A-Z_]{1,100}', code) else
          'MANAGED_POOL_OWNER_PREFLIGHT_UNPROVEN', file=sys.stderr)
    sys.exit(1)
'''


def pool_preflight(source, config):
    """Use only the frozen protected target source before admission mutation."""
    if 'generalRunnerPool' not in config['consumer']:
        return
    name = config['environment']['generalRunner']['name']
    # The inner public primitive reacquires this same physical-pool lock. Keep
    # this read-only proof bounded rather than handing a new lock across APIs.
    with acquire('/var/lib/codex-relay-pool-' + name + '-deployment.lock'):
        try:
            result = run_child(['/usr/bin/python3', '-I', '-c', POOL_PREFLIGHT_SCRIPT,
                                 str(source / 'deploy')],
                input=json.dumps(config), env=clean_environment(), text=True, timeout=180,
                phase='owner-preflight', dependency='managed-pool')
        except subprocess.CalledProcessError as error:
            codes = re.findall(r'^MANAGED_POOL_[A-Z_]{1,100}$', error.stderr, re.MULTILINE)
            raise LifecycleCheckError(codes[-1] if codes else 'MANAGED_POOL_OWNER_PREFLIGHT_UNPROVEN') from error
    if result.stdout != 'MANAGED_POOL_PREFLIGHT=PASS\n':
        raise retain_failure(LifecycleCheckError('MANAGED_POOL_OWNER_PREFLIGHT_RESULT_UNPROVEN'), result)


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


def child_progress(line):
    """Forward bounded public progress only; backend text remains causal evidence."""
    from lifecycle import drain_progress
    if public_ansible_timing(line) or public_apply_timing(line) or re.fullmatch(
            r'RELAY_POOL_MAINTENANCE=(?:pause|drain|verify|restart|resume|rollback);operation=[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12};paused=[0-9]{1,2};stopped=[0-9]{1,2};preserved=[0-9]{1,2};ready=[0-9]{1,2};busy=[0-9]{1,2}', line):
        print(line, flush=True)
        return
    if drain_progress(line):
        return
    backend = {'ansible-playbook', 'apt-package-metadata', 'release-artifacts',
        'codex-package-and-runtime', 'reviewer-build-and-runtime', 'production-runner-package',
        'general-runner-package', 'controller-entrypoints', 'reviewer-activation', 'reviewer-listener',
        'service-health', 'runtime-verification'}
    dependencies = {'backend': backend, 'backend-running': backend,
        'source-promotion': {'protected-source-cutover'}, 'staging': {'protected-operation-stage'},
        'preflight': {'host-prerequisites'}, 'lock': {'writer-publication-lock'},
        'target-operation': {'source-preparation', 'source-verification', 'host-prerequisites'},
        'owner-apply': {'public-deployment-primitive'}, 'owner-admission': {'admission-gate'},
        'owner-preflight': {'workflow-projection', 'managed-pool'}, 'owner-staging': {'source-git'}}
    observed = re.fullmatch(r'RELAY_DEPLOYMENT_PROGRESS=([a-z-]+);dependency=([a-z-]+)(?:;state=(?:started|waiting|running|acquiring|acquired|completed|child-completed|failed))?(?:;(?:elapsed_seconds=[0-9]{1,10}|exit=-?[0-9]{1,10})){0,2}', line)
    warnings = {
        'RELAY_DEPLOYMENT_WARNING=host-operation-guard-final-check-unproven;primary-failure-preserved;inspect-before-retry',
        'RELAY_DEPLOYMENT_WARNING=writer-lock-release-unproven;primary-failure-preserved;inspect-before-retry',
        'RELAY_DEPLOYMENT_WARNING=predispatch-recovery-state-unproven;primary-failure-preserved',
        'RELAY_DEPLOYMENT_WARNING=recovery-state-write-unproven;primary-failure-preserved',
        'RELAY_LIFECYCLE_WARNING=recovery-state-write-unproven;admission-remains-closed;inspect-retained-operation',
        'RELAY_LIFECYCLE_WARNING=source-promotion-cleanup-unproven;inspect-before-retry',
        'RELAY_LIFECYCLE_WARNING=remote-drain-progress-unproven;inspect-protected-transport-evidence',
        'RELAY_LIFECYCLE_WARNING=child-cleanup-unproven;inspect-before-retry',
        'RELAY_ANSIBLE_WARNING=cleanup-unproven;primary-failure-preserved;inspect-before-retry'}
    if (observed and observed[2] in dependencies.get(observed[1], set())
            or re.fullmatch(r'RELAY_REVIEWER_RECOVERY_REQUIRED=operation=[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12};phase=(?:before-quiesce|old-admission-open|admission-closed-or-unproven);next=inspect-original-reviewer-operation-before-retry', line)
            or re.fullmatch(r'RELAY_POOL_RECOVERY_REQUIRED=operation=[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12};phase=(?:verified-admission-open|old-admission-open|before-quiesce);next=inspect-original-pool-operation-before-retry', line)
            or re.fullmatch(r'RELAY_LIFECYCLE_PROGRESS=(?:PREFLIGHT|STAGING|LOCK|QUIESCE|DRAIN|QUIESCED|APPLY|ACTIVATE/VERIFY|VERIFY_INSTALLED|RESUME|RECOVERY_REQUIRED|OPEN);target=[0-9a-f]{40}', line)
            or re.fullmatch(r'RELAY_DEPLOYMENT_LOG=protected-log/relay-[0-9a-f]{12}-[a-z-]{1,40}-[A-Za-z0-9_-]{6,32}\.log;access=protected;phase=[a-z-]{1,40}', line)
            or re.fullmatch(r'RELAY_ANSIBLE_FAILURE=phase=(?:ansible-controller-start|native-target-start|native-target|native-target-receipt|target-operation|ansible-target-receipt|target-operation-cleanup|target-operation-interrupted);evidence=protected-transport/relay-ansible-operation-[A-Za-z0-9_-]{6,32};effect=unknown;next=inspect-original-operation-and-private-transport-evidence-before-retry', line)
            or line in warnings):
        print(line, flush=True)


def public_primitive(argv, **options):
    return run_child(argv, phase='owner-apply', dependency='public-deployment-primitive',
                     forward=child_progress, **options)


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


def installed_proof(config, head):
    install = Path(compile_inputs(config)['relay_install_root'])
    # Full config/manifest/current identity read belongs to this same call.
    installed_config(install / 'releases' / head / 'reviewed-source', head)
    return True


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


def git_result(install, target, receipt, desired, *, execution_digest=None):
    """Verify the pair and effective configuration after the single Apply."""
    import stat
    release = install / 'releases' / target
    current_link = install / 'current'
    protected_parents(current_link)
    info = current_link.lstat()
    require(stat.S_ISLNK(info.st_mode) and info.st_uid == 0 and os.readlink(current_link) == str(release),
            'git-current-readback-mismatch')
    source = release / 'reviewed-source'
    identity = json.loads(read_protected(source / '.relay-source.json', {0o644, 0o640, 0o600})[0])
    manifest = json.loads(read_protected(release / 'artifact-manifest.json', {0o640, 0o600})[0])
    raw = read_protected(release / 'deployment-config.json', {0o600}, group=0)[0]
    pair_keys = ['product_repository', 'product_repository_id', 'product_sha', 'config_repository',
                 'config_repository_id', 'config_sha', 'config_blob_sha', 'config_path', 'config_sha256']
    attested = manifest.get('gitConfigReceipt') if isinstance(manifest, dict) else None
    require(isinstance(identity, dict) and isinstance(manifest, dict) and isinstance(attested, dict)
            and all(key in receipt and attested.get(key) == receipt[key] for key in pair_keys)
            and all(manifest.get(key) == target for key in ['commit', 'resolvedRevision', 'installedRevision'])
            and identity.get('revision') == target
            and isinstance(identity.get('tree'), str) and re.fullmatch('[0-9a-f]{40}', identity['tree'])
            and manifest.get('gitTree') == identity.get('tree')
            and manifest.get('deploymentConfigSha256') == hashlib.sha256(raw).hexdigest(),
            'git-pair-readback-mismatch')
    effective, _ = selected_config(source, raw)
    require(effective == desired,
            'git-effective-config-readback-mismatch')
    verify_git_consumer(install, source, desired['consumer'], execution_digest=execution_digest)


def model_admission_digest(status):
    digest = status.get('consumerDigest')
    require(isinstance(digest, str) and re.fullmatch('[a-f0-9]{64}', digest),
            'git-model-admission-digest-unproven')
    return digest


def verify_git_consumer(install, source, desired, *, execution_digest=None):
    from config import unique_object
    # Model-only publication installs root:root 0644. Check its metadata as
    # well as its effective profile and the gate binding during Resume.
    path = Path('/etc') / install.name / 'consumer.json'
    raw, _ = (read_protected(path, {0o644}, group=0) if execution_digest is not None
              else read_protected(path, {0o600, 0o640, 0o644}))
    current = json.loads(raw, object_pairs_hook=unique_object)
    program = '''import {pathToFileURL} from 'node:url';
const {validateConsumer,verifyModelConsumer}=await import(pathToFileURL(process.argv[1]));
let raw=''; for await(const b of process.stdin){raw+=b; if(Buffer.byteLength(raw)>262144)process.exit(1)}
const input=JSON.parse(raw); const canonical=x=>JSON.stringify(x,(_k,v)=>v&&typeof v==='object'&&!Array.isArray(v)?Object.fromEntries(Object.keys(v).sort().map(k=>[k,v[k]])):v);
if(input.executionDigest!==null){
  if(!Object.hasOwn(input.current.defaultProfile,'executionDigestModel')||typeof verifyModelConsumer!=='function'
      ||!verifyModelConsumer(input.current,input.desired,input.executionDigest))process.exit(1);
}else if(canonical(validateConsumer(input.current))!==canonical(validateConsumer(input.desired)))process.exit(1);
console.log('GIT_CONSUMER_READBACK=PASS');'''
    proof = subprocess.run(['/usr/bin/node', '--input-type=module', '-e', program,
                            str(source / 'consumer/consumer-config.mjs')],
        input=json.dumps({'current': current, 'desired': desired, 'executionDigest': execution_digest}), text=True,
        env=clean_environment(), stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False, timeout=60)
    if proof.returncode:
        raise LifecycleCheckError('git-consumer-readback-mismatch') from subprocess.CalledProcessError(
            proof.returncode, 'fixed-consumer-readback', output=proof.stdout, stderr=getattr(proof, 'stderr', ''))
    if proof.stdout != 'GIT_CONSUMER_READBACK=PASS\n':
        raise retain_failure(LifecycleCheckError('git-consumer-readback-mismatch'), proof)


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


def reservation_workflow_blob(source, target, raw, *, component_aware=False):
    """Render using the staged product, outside the installed module namespace."""
    program = """import hashlib, sys
from pathlib import Path
sys.dont_write_bytecode = True
source = Path(sys.argv[1])
sys.path.insert(0, str(source / 'deploy'))
from config import loads
from workflow_projection import PRODUCTION, render_deployment
config = loads(sys.stdin.buffer.read(65537).decode('utf-8'), source)
options = {'component_aware': True} if sys.argv[3] == 'component' else {}
workflow = render_deployment(config, sys.argv[2], source, **options)[PRODUCTION]
print(hashlib.sha1(b'blob ' + str(len(workflow)).encode('ascii') + bytes(1) + workflow).hexdigest())
"""
    result = run_child(['/usr/bin/python3', '-I', '-c', program, str(source), target, 'component' if component_aware else 'legacy'],
        input=raw, env=clean_environment(), timeout=180, phase='owner-preflight',
        dependency='deployment-workflow-projection')
    require(re.fullmatch(r'[0-9a-f]{40}\n', result.stdout) is not None,
            'git-runner-reservation-workflow-unproven')
    return result.stdout.strip()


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


def component_apply_dispatch(receipt, attempt, token):
    """Classify the two jobs of the exact reviewed component-aware projection.

    This is a bounded routing hint under an already authenticated Apply. The
    installer independently revalidates component eligibility under its host
    lock; the full route still proves its native reservations before mutation.
    """
    result = git_intent.github_api('/repos/' + receipt['config_repository']
        + '/actions/runs/' + str(receipt['workflow_run_id']) + '/attempts/' + str(attempt)
        + '/jobs?per_page=100', token)
    rows = result.get('jobs') if isinstance(result, dict) else None
    require(isinstance(rows, list) and len(rows) <= 64
            and type(result.get('total_count')) is int and result['total_count'] == len(rows)
            and all(isinstance(row, dict) and type(row.get('id')) is int and row['id'] > 0
                    and row.get('run_id') == receipt['workflow_run_id']
                    and row.get('head_sha') == receipt['config_sha']
                    and ('run_attempt' not in row or type(row['run_attempt']) is int and row['run_attempt'] == attempt)
                    and isinstance(row.get('name'), str) for row in rows)
            and len({row['id'] for row in rows}) == len(rows), 'git-component-jobs-unproven')
    component = [row for row in rows if row['name'] == 'component_apply']
    lifecycle = [row for row in rows if row['name'] == 'lifecycle']
    require(len(component) == 1 and len(lifecycle) <= 1, 'git-component-jobs-unproven')
    first = component[0]
    if first.get('status') == 'in_progress' and first.get('conclusion') is None:
        require(not any(row.get('status') == 'in_progress' and (row['name'] == 'lifecycle'
                or row['name'].startswith('Reserve General runner ')) for row in rows),
                'git-component-job-order-unproven')
        return True
    require(first.get('status') == 'completed' and first.get('conclusion') == 'success'
            and len(lifecycle) == 1 and lifecycle[0].get('status') == 'in_progress'
            and lifecycle[0].get('conclusion') is None, 'git-component-job-order-unproven')
    return False


def retained_recovery_binding(install, declaration, dispatch_receipt, *, filesystem_root=Path('/')):
    """Keep a reserved operation's pair while authenticating a new owner dispatch."""
    path = filesystem_root / 'var/lib' / (install.name + '-production-operation.'
        + declaration['operationId'] + '.continuation.json')
    if not path.exists() and not path.is_symlink():
        return None
    from bounded_recovery import load_receipt
    retained = load_receipt(path, filesystem_root, 0)
    binding = retained['binding']
    require(retained['state'] == 'reserved'
            and binding['operationId'] == declaration['operationId']
            and binding['retainedTarget'] == declaration['retainedTarget']
            and binding.get('runnerMaintenance') == declaration, 'git-retained-recovery-binding-changed')
    original = binding['gitConfigReceipt']
    require(all(original.get(key) == dispatch_receipt.get(key) for key in [
        'config_repository', 'config_repository_id', 'config_path', 'config_blob_sha',
        'config_sha256', 'product_repository', 'product_repository_id']), 'git-retained-recovery-pair-changed')
    return binding


def run_git(request, token, *, installed_source=None):
    match = re.fullmatch(r'git:(apply|stop|resume|recover):([0-9a-f]{40}):([0-9a-f]{40}):([1-9][0-9]{0,19})', request)
    require(os.geteuid() == 0 and match is not None, 'git-argument-contract')
    action, installed, config_sha, run_id = match.groups()
    owner_started = time.monotonic()
    observe_failure_state(phase=action, run=run_id, config=config_sha, git_owner=True)
    progress('PREFLIGHT', installed)
    require(installed_source is None or action == 'recover', 'recovery-bootstrap-route-only')
    install, binding, previous_manifest = (git_anchor(installed) if installed_source is None
                                          else git_anchor(installed, installed_source))
    observe_failure_state(boundary='installed-anchor', installed=installed, installed_anchor=installed)
    frozen = git_intent.resolve_pair(binding, {'action': action, 'configSha': config_sha, 'runId': int(run_id)}, token)
    maintenance = git_intent.recovery_declaration(binding, config_sha, token) if action == 'recover' else None
    # Public product Git never receives the private native token.
    receipt = frozen['receipt']
    target = receipt['product_sha'] if action in ['apply', 'recover'] else installed
    observe_failure_state(requested=target)
    print(('RELAY_GIT_PAIR=' if action in ['apply', 'recover'] else 'RELAY_GIT_DISPATCH_PAIR=')
          + json.dumps(receipt, sort_keys=True), flush=True)
    stage = Path('/var/lib') / install.name / 'production-apply'
    protected_parents(stage / 'entry')
    with tempfile.TemporaryDirectory(prefix='git-owner-lifecycle-', dir=stage) as temporary:
        work = Path(temporary)
        progress('STAGING', target)
        source = acquire_source(work / 'product', binding['productRepository'], target)
        capabilities = git_target_capability(source)
        # Parse literal Git data using the selected accepted product's schema.
        desired, values = selected_config(source, frozen['config_bytes'])
        require(Path(values['relay_install_root']) == install
                and desired['environment']['namespace'] == install.name
                and desired['consumer']['owner'].casefold() == binding['owner'].casefold(),
                'git-config-target-mismatch')
        selected_repository = desired['source']['repository'].removeprefix('https://github.com/').removeprefix(
            'git@github.com:').removesuffix('.git')
        require(selected_repository == binding['productRepository'], 'git-product-repository-mismatch')
        desired_apply = desired['environment']['localApply']
        reservation_mode = desired_apply.get('poolReservation')
        require({name: value for name, value in desired_apply.items() if name != 'poolReservation'} == {
            'source': 'git', 'repository': binding['repository'], 'configPath': binding['configPath']},
            'git-config-source-mismatch')
        reservation_input = None
        component_dispatch = False
        if action == 'apply' and reservation_mode is not None:
            require(reservation_mode == 'same-run-v1'
                    and 'managed-pool-reservation-v1' in capabilities,
                    'git-target-runner-reservation-unavailable')
            component_projection = False
            if 'default-model-apply-v1' in capabilities:
                try:
                    git_intent.verify_workflow_blob(receipt, token,
                        reservation_workflow_blob(source, target, frozen['config_bytes'], component_aware=True))
                    component_projection = True
                except git_intent.GitIntentError as error:
                    if str(error) != 'GIT_INTENT_WORKFLOW_PROJECTION_MISMATCH':
                        raise
                    # Accept only the exact retained full-route bytes. An old
                    # projection never supplies a component-first nomination.
                    git_intent.verify_workflow_blob(receipt, token,
                        reservation_workflow_blob(source, target, frozen['config_bytes']))
            else:
                git_intent.verify_workflow_blob(receipt, token,
                    reservation_workflow_blob(source, target, frozen['config_bytes']))
            attempt = frozen.get('workflow_run_attempt')
            require(type(attempt) is int and 0 < attempt <= 9007199254740991,
                    'git-runner-reservation-attempt-unproven')
            # The new projection first attempts the actual bounded Apply;
            # native holders are scheduled only if that attempt reports that
            # the full route is necessary before any component mutation.
            if component_projection:
                component_dispatch = component_apply_dispatch(receipt, attempt, token)
            if not component_dispatch:
                reservation_input = token.encode('ascii') + b'\n'
        token = None
        config_path = work / 'git-config.json'
        config_path.write_bytes(frozen['config_bytes'])
        config_path.chmod(0o600)
        receipt_path = work / 'git-receipt.json'
        receipt_path.write_text(json.dumps(receipt) + '\n')
        receipt_path.chmod(0o600)
        repository = deployment_repository(desired)
        observe_failure_state(repository=repository)
        if component_dispatch:
            # Component selection/publication consumes no consumer integration
            # checkout, credential, or moving repository head.
            consumer = source
        else:
            with repository_source.consumer_access(desired, repository) as access:
                consumer_head = access.head
                consumer = source if repository == binding['productRepository'] and consumer_head == target else acquire_source(
                    work / 'consumer', repository, consumer_head, read_token=access.token)
        gate_path = str(install / 'relay-admission')

        def gate(*arguments):
            if arguments[0] in ['quiesce', 'recovery-target', 'phase', 'resume']:
                arguments += target_source_arguments(install, source)
            result = run_child([gate_path, *arguments], env=clean_environment(),
                phase='owner-admission', dependency='admission-gate', forward=child_progress, timeout=1860)
            return json.loads(result.stdout)

        if action == 'stop':
            progress('LOCK', target)
            with acquire('/var/lib/' + install.name + '-deployment.lock'):
                git_anchor(installed)
                execute(gate, installed, None, None, stop=True)
                git_anchor(installed)
            print(f'RELAY_OWNER_LIFECYCLE_RESULT=QUIESCED;requested={target};config={config_sha};installed={installed};installed_config=unknown', flush=True)
            return
        if action == 'resume':
            previous_pair = previous_manifest.get('gitConfigReceipt', {})
            require(all(previous_pair.get(key) == receipt.get(key) for key in [
                'config_repository', 'config_repository_id', 'config_sha', 'config_path', 'config_sha256',
                'product_repository', 'product_repository_id'])
                and previous_pair.get('product_sha') == installed, 'resume-git-apply-required')
            print('RELAY_GIT_RESUME_QUALIFIED_PAIR=' + json.dumps(previous_pair, sort_keys=True), flush=True)
            progress('LOCK', target)
            with acquire('/var/lib/' + install.name + '-deployment.lock') as lock_fd:
                git_anchor(installed)
                state = gate('status')
                require(state['phase'] in ['quiesced', 'drained'] and state['target'] == installed,
                        'resume-recovery-requires-diagnosis')

                def verify_resume():
                    argv = ['/usr/bin/python3', str(source / 'deploy/relay-deploy.py'), '--config', str(config_path),
                        '--consumer-root', str(consumer), '--phase', 'post-check', '--connection', 'local',
                        '--resolved-revision', installed, '--local-lifecycle',
                        '--lifecycle-operation', state['operationId'], '--lifecycle-lock-fd', str(lock_fd)]
                    public_primitive(argv, env=clean_environment(), pass_fds=(lock_fd,))
                    if 'defaultModelTransition' in previous_manifest:
                        current = gate('status', '--operation', state['operationId'])
                        require(current['phase'] == 'applying' and current['target'] == installed,
                                'lifecycle-admission-binding')
                        git_result(install, installed, previous_pair, desired,
                                   execution_digest=model_admission_digest(current))
                    else:
                        git_result(install, installed, previous_pair, desired)
                    return True

                execute(gate, installed, verify_resume, lambda evidence, head: bool(evidence),
                        operation=state['operationId'], already_quiesced=True)
            print(f'RELAY_OWNER_LIFECYCLE_RESULT=OPEN;requested={target};config={config_sha};installed={installed};installed_config={previous_pair["config_sha"]}', flush=True)
            return
        # The ordinary installer owns the single host lock and lifecycle gate.
        argv = ['/usr/bin/python3', str(source / 'deploy/relay-deploy.py'),
            '--config', str(config_path), '--consumer-root', str(consumer), '--connection', 'local',
            '--phase', 'install', '--resolved-revision', target, '--git-config-receipt', str(receipt_path),
            '--log-root', '/var/log/' + install.name + '/owner-lifecycle']
        if component_dispatch:
            argv += ['--defer-full-reconcile']
        verified_receipt = receipt
        if maintenance is not None:
            raw, declaration = maintenance
            # Public install remains the sole recovery authority and validates
            # exact components, registrations, snapshot, processes and live work.
            declaration_path = work / 'runner-maintenance.json'
            declaration_path.write_bytes(raw)
            declaration_path.chmod(0o600)
            argv += ['--authorize-install-recovery', '--install-recovery-operation', declaration['operationId'],
                     '--install-recovery-target', declaration['retainedTarget'],
                     '--retained-runner-maintenance', str(declaration_path)]
            retained = retained_recovery_binding(install, declaration, receipt)
            if retained is not None:
                argv += ['--continue-install-recovery']
                target, verified_receipt = retained['desiredRevision'], retained['gitConfigReceipt']
        observe_target_mutation()
        if action == 'apply':
            elapsed_ms = int((time.monotonic() - owner_started) * 1000)
            print(f'RELAY_APPLY_TIMING=owner_run={run_id};phase=owner-preparation;wall_ms={elapsed_ms}', flush=True)
        proofs = frozenset([f'RELAY_INSTALL_FULL_REQUIRED={target};config={receipt["config_sha"]}',
                            f'RELAY_INSTALL_MODEL_VERIFIED={target};config={receipt["config_sha"]}'])
        if reservation_input is not None:
            argv += ['--native-reservation-attempt', str(attempt)]
            applied = public_primitive(argv, env=clean_environment(), input=reservation_input, stdout_proofs=proofs)
        else:
            applied = public_primitive(argv, env=clean_environment(), stdout_proofs=proofs)
        actual_proofs = getattr(applied, 'stdout_proofs', frozenset())
        if component_dispatch and f'RELAY_INSTALL_FULL_REQUIRED={target};config={receipt["config_sha"]}' in actual_proofs:
            require(len(actual_proofs) == 1, 'git-component-result-conflicting')
            print(f'RELAY_OWNER_LIFECYCLE_FULL_REQUIRED={target};config={receipt["config_sha"]}', flush=True)
            return
        if component_dispatch:
            require(f'RELAY_INSTALL_MODEL_VERIFIED={target};config={receipt["config_sha"]}' in actual_proofs,
                    'git-component-result-unproven')
        model_verified = f'RELAY_INSTALL_MODEL_VERIFIED={target};config={receipt["config_sha"]}' in actual_proofs
        progress('VERIFY_INSTALLED', target)
        if model_verified:
            admission = gate('status')
            require(admission['phase'] == 'open', 'git-apply-admission-not-open')
            git_result(install, target, verified_receipt, desired,
                       execution_digest=model_admission_digest(admission))
        else:
            git_result(install, target, verified_receipt, desired)
            observe_failure_state(boundary='installed', installed=target)
            admission = gate('status')
            if admission['phase'] in ['quiesced', 'drained', 'applying', 'verified', 'recovery-required']:
                observe_failure_state(admission='closed', operation_id=admission.get('operationId'))
            require(admission['phase'] == 'open', 'git-apply-admission-not-open')
        if verified_receipt != receipt:
            print('RELAY_GIT_RECOVERY_CONTROLLER=' + receipt['product_sha']
                  + ';dispatch-config=' + config_sha, flush=True)
        if model_verified:
            print('RELAY_OWNER_LIFECYCLE_VERIFICATION=default-model-and-admission-policy;installation-health=not-revalidated', flush=True)
        print('RELAY_GIT_APPLY_VERIFIED=' + target + ';config=' + verified_receipt['config_sha'], flush=True)
        print(f'RELAY_OWNER_LIFECYCLE_RESULT=OPEN;requested={receipt["product_sha"]};config={config_sha};installed={target};installed_config={verified_receipt["config_sha"]}', flush=True)


def run(request):
    require(os.geteuid() == 0, 'root-required')
    match = re.fullmatch(r'(apply|stop|resume):([0-9a-f]{40}):([0-9a-f]{40})', request)
    require(match is not None, 'argument-contract')
    action, installed, consumer_head = match.groups()
    observe_failure_state(phase=action, config=consumer_head)
    progress('PREFLIGHT', installed)
    config, _, _ = installed_config(ROOT, installed)
    observe_failure_state(boundary='installed-anchor', installed=installed)
    values = compile_inputs(config)
    repository = deployment_repository(config)
    observe_failure_state(repository=repository)
    source_repository = config['source']['repository'].removeprefix('https://github.com/').removeprefix(
        'git@github.com:').removesuffix('.git')
    gate_path = values['relay_install_root'] + '/relay-admission'
    source = None

    def gate(*arguments):
        if arguments[0] in ['quiesce', 'recovery-target', 'phase', 'resume']:
            arguments += target_source_arguments(values['relay_install_root'], source)
        result = run_child([gate_path, *arguments], env=clean_environment(),
            phase='owner-admission', dependency='admission-gate', forward=child_progress, timeout=1860)
        return json.loads(result.stdout)

    progress('LOCK', installed)
    with acquire('/var/lib/' + values['relay_namespace'] + '-deployment.lock') as lock_fd:
        # Revalidate the protected installation under the mutex before any state
        # change. Bind public main ONCE. Later movement cannot retarget this call.
        installed_config(ROOT, installed)
        selected = public_main(source_repository)
        if source_repository == repository:
            require(selected == consumer_head, 'consumer-dispatch-stale')
        else:
            require(public_main(repository) == consumer_head, 'consumer-dispatch-stale')
        target = selected if action == 'apply' else installed
        observe_failure_state(requested=target)
        print(f'RELAY_LIFECYCLE_SELECTED={target};installed={installed};consumer={consumer_head}', flush=True)
        if action == 'stop':
            execute(gate, target, None, None, stop=True)
            print(f'RELAY_OWNER_LIFECYCLE_RESULT=QUIESCED;requested={target};config={consumer_head};installed={installed};installed_config=unknown', flush=True)
            return
        state = gate('status') if action == 'resume' else None
        if state:
            # Uncertain apply/recovery is not an ordinary graceful resume.
            require(state['phase'] in ['quiesced', 'drained'], 'resume-recovery-requires-diagnosis')
            require(state['target'] == installed, 'resume-installed-target-mismatch')
        with tempfile.TemporaryDirectory(prefix='owner-lifecycle-',
                                         dir=values['relay_production_local_apply_stage_root']) as temporary:
            work = Path(temporary)
            progress('STAGING', target)
            source = acquire_source(work / 'product', source_repository, target)
            consumer = source if repository == source_repository and target == consumer_head else acquire_source(
                work / 'consumer', repository, consumer_head)
            projection_preflight(source, target, consumer, config)
            # Freeze source and consumer before quiesce. The existing public API
            # performs committed projection checks again at its mutation boundary.
            phase = 'post-check' if action == 'resume' else ('apply' if target == installed else 'upgrade')
            operation = state['operationId'] if state else None
            if action == 'apply':
                pool_preflight(source, config)

            required_proofs = frozenset([
                f'RELAY_LIFECYCLE_VERIFIED={target}',
                f'installed_revision={target}',
                f'RELAY_WORKFLOW_PROJECTION=PASS;revision={target};consumer={consumer_head}'])

            def apply():
                nonlocal operation
                current = gate('status')
                operation = current['operationId']
                argv = ['/usr/bin/python3', str(source / 'deploy/relay-deploy.py'),
                    '--config', str(ROOT.parent / 'deployment-config.json'), '--consumer-root', str(consumer),
                    '--phase', phase, '--requested-revision', target, '--resolved-revision', target,
                    '--local-lifecycle', '--lifecycle-operation', operation,
                    '--lifecycle-lock-fd', str(lock_fd)]
                if phase == 'upgrade':
                    argv.append('--authorize-upgrade')
                try:
                    return public_primitive(argv, env=clean_environment(), pass_fds=(lock_fd,),
                                            stdout_proofs=required_proofs)
                except subprocess.CalledProcessError as error:
                    raise LifecycleCheckError('lifecycle-public-primitive-failed') from error

            def verify_result(evidence, revision):
                if evidence.stdout_proofs != required_proofs:
                    error = retain_failure(LifecycleCheckError('lifecycle-same-operation-proof-missing'), evidence)
                    error.observation['missingStdoutProofs'] = sorted(required_proofs - evidence.stdout_proofs)
                    raise error
                return installed_proof(config, revision)

            execute(gate, target, apply, verify_result, operation=operation,
                    already_quiesced=state is not None)
            print(f'RELAY_OWNER_LIFECYCLE_RESULT=OPEN;requested={target};config={consumer_head};installed={target};installed_config=unknown', flush=True)


def run_diagnosis(request):
    match = re.fullmatch(r'diagnose:([0-9a-f]{40})(?::([^:]+))?', request)
    require(os.geteuid() == 0 and match is not None, 'argument-contract')
    expected, log = match.groups()
    require(log is None or public_log_reference(log) == 'protected-log/' + log, 'argument-contract')
    observe_failure_state(phase='diagnose')
    install = ROOT.parent.parent.parent
    installed, configuration, gate = None, 'unknown', None
    try:
        anchored_install, _, manifest = git_anchor(expected)
        require(install == anchored_install, 'installed-release-path')
        installed = expected
        try:
            _, digest, _ = installed_config(ROOT, expected, require_local_apply=False)
            pair = manifest.get('gitConfigReceipt')
            if (isinstance(pair, dict) and pair.get('product_sha') == expected and pair.get('config_sha256') == digest
                    and isinstance(pair.get('config_sha'), str) and re.fullmatch('[0-9a-f]{40}', pair['config_sha'])):
                configuration = pair['config_sha']
        except (OSError, ValueError):
            pass
        try:
            result = run_child([str(install / 'relay-admission'), 'status'], env=clean_environment(),
                               phase='owner-admission', dependency='admission-gate', timeout=45)
            gate = json.loads(result.stdout)
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
            pass
        # A concurrent release switch defeats this observation round.
        require(git_anchor(expected)[2] == manifest, 'git-current-readback-mismatch')
    except (OSError, ValueError):
        installed, configuration, gate = None, 'unknown', None
    proof = read_post_check(Path('/var/log') / install.name / 'owner-lifecycle' / log) if log else None
    message = deployment_diagnosis(installed, configuration, gate, log=log, proof=proof)
    print(message, flush=True)
    print('RELAY_OWNER_LIFECYCLE_REPORT=' + json.dumps(message, ensure_ascii=True), flush=True)


def main(arguments=None, token_stream=None):
    arguments = sys.argv[1:] if arguments is None else arguments
    previous_termination = None
    if threading.current_thread() is threading.main_thread() and signal.getsignal(signal.SIGTERM) == signal.SIG_DFL:
        previous_termination = signal.SIG_DFL
        def interrupted(_signum, _frame):
            raise InterruptedError('owner-lifecycle-interrupted')
        signal.signal(signal.SIGTERM, interrupted)
    observation = start_failure_observation('owner')
    try:
        require(len(arguments) == 1 or (len(arguments) == 3 and arguments[0].startswith('git:recover:')
                and arguments[1] == '--installed-source' and Path(arguments[2]).is_absolute()), 'argument-contract')
        if arguments[0].startswith('diagnose:'):
            run_diagnosis(arguments[0])
        elif arguments[0].startswith('git:'):
            token = git_intent.read_token(sys.stdin.buffer if token_stream is None else token_stream)
            if len(arguments) == 3:
                run_git(arguments[0], token, installed_source=arguments[2])
            else:
                run_git(arguments[0], token)
        else:
            run(arguments[0])
        return 0
    except (Exception, KeyboardInterrupt) as error:
        print_terminal_failure(error, 'owner-lifecycle', report_failure, owner_summary=True)
        # Protected logs retain backend evidence; no private config or transport
        # stderr is copied into public errors. Admission is never reopened here.
        from git_intent import GitIntentError
        known = isinstance(error, (LifecycleCheckError, GitIntentError, repository_source.ConsumerSourceError))
        code = str(error).split(';', 1)[0] if known else 'input-or-io'
        code = child_deployment_failure_code(error) or code
        if not re.fullmatch(r'[A-Za-z][A-Za-z-]{0,79}|WORKFLOW_REVIEW_REQUIRED|MANAGED_POOL_[A-Z_]{1,100}|GIT_INTENT_[A-Z_]{1,100}|CONSUMER_SOURCE_[A-Z0-9_]{1,100}', code):
            code = 'input-or-io'
        print(f'RELAY_OWNER_LIFECYCLE_BLOCKED={code};inspect-state-and-protected-deployment-log', file=sys.stderr)
        return 1
    finally:
        stop_failure_observation(observation)
        if previous_termination is not None:
            signal.signal(signal.SIGTERM, previous_termination)


if __name__ == '__main__':
    raise SystemExit(main())
