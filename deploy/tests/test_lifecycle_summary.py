"""Execute both generated owner workflows against local receipt-only helpers."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'deploy'))
from workflow_projection import PRODUCTION, render, render_deployment
from test_consumer_workflows import javascript, self_config

REQUESTED = 'a' * 40
INSTALLED = 'b' * 40
CONFIG = 'c' * 40
RETAINED_CONFIG = 'd' * 40
NODE = shutil.which('node')
WORKFLOW_TOKEN = 'synthetic-private-workflow-fixture'


@pytest.fixture(params=['git', 'installed'])
def workflow_fixture(request, tmp_path):
    config = self_config()
    if request.param == 'git':
        config['environment']['localApply'] = {'source': 'git', 'repository': 'example/private', 'configPath': 'prod.json'}
        rendered = render_deployment(config, REQUESTED, ROOT, component_aware=True)
        assert rendered == render_deployment(config, INSTALLED, ROOT, component_aware=True)
    else:
        rendered = render(config, REQUESTED, ROOT)
        assert rendered == render(config, INSTALLED, ROOT)
    workflow = yaml.safe_load(rendered[PRODUCTION])
    assert '${{ github.run_number }}.${{ github.run_attempt }}' in workflow['run-name']
    job, = workflow['jobs'].values()
    step, = job['steps']
    install = tmp_path / 'install'
    release = install / 'releases' / INSTALLED
    source = release / 'reviewed-source'
    (source / 'deploy/workflows').mkdir(parents=True)
    (source / '.relay-source.json').write_text(json.dumps({'revision': INSTALLED}))
    (source / 'deploy/workflows/contract.json').write_text(json.dumps({
        'workflowContract': 'relay-workflows-v3', 'parallelWorkflowContract': 'relay-workflows-v4'}))
    (install / 'current').symlink_to(release)
    helper = tmp_path / 'sudo-fixture'
    summary = tmp_path / 'summary'
    code = javascript(step).replace('/opt/codex-relay', str(install)).replace('/usr/bin/sudo', str(helper))

    def run(lines, exit_code=0, sha=CONFIG, output_error=False, action='apply', log='', helper_body=None):
        helper.write_text('#!' + sys.executable + '\nimport json, os, sys\n'
                          + 'from pathlib import Path\nPath(' + repr(str(tmp_path / 'helper-call')) + ').write_text(json.dumps({'
                          + '"argv": sys.argv[1:], "stdin": sys.stdin.read(), "has_token_env": "RELAY_GIT_TOKEN" in os.environ}))\n'
                          + (helper_body if helper_body is not None else
                             'print(' + repr('\n'.join(lines)) + ')\nsys.exit(' + str(exit_code) + ')\n'))
        helper.chmod(0o755)
        summary.write_text('')
        program = code
        if output_error:
            program = program.replace('await new Promise(resolve => {',
                'setImmediate(() => child.stdout.emit("error",Object.assign(new Error("private-output-error"),{code:"EIO"})));\nawait new Promise(resolve => {')
        result = subprocess.run([NODE, '--input-type=module', '-e', program], text=True, capture_output=True,
            env={**os.environ, 'GITHUB_SHA': sha, 'GITHUB_RUN_ID': '123',
                 'EXPECTED_WORKFLOW_CONTRACT': 'relay-workflows-v4', 'RELAY_LIFECYCLE_ACTION': action,
                 'RELAY_DIAGNOSTIC_LOG': log, 'RELAY_GIT_TOKEN': WORKFLOW_TOKEN,
                 'GITHUB_STEP_SUMMARY': str(summary)})
        return result, summary.read_text()
    return run, request.param


@pytest.mark.skipif(not NODE, reason='Node required for projected workflow fixtures')
def test_summary_distinguishes_requested_pair_from_verified_retained_installation(workflow_fixture):
    run, kind = workflow_fixture
    receipt = (f'RELAY_OWNER_LIFECYCLE_RESULT=OPEN;requested={REQUESTED};config={CONFIG};'
               f'installed={INSTALLED};installed_config={RETAINED_CONFIG}')
    pair = 'RELAY_GIT_PAIR=' + json.dumps({'product_sha': REQUESTED, 'config_sha': CONFIG})
    result, summary = run([pair, receipt])
    assert result.returncode == 0, result.stderr
    assert f'| Requested product | {REQUESTED} |' in summary
    assert f'| Requested configuration/workflow | {CONFIG} |' in summary
    assert f'| Verified installed product | {INSTALLED} |' in summary
    assert f'| Verified installed configuration | {RETAINED_CONFIG} |' in summary
    assert '| Lifecycle outcome | OPEN |' in summary


@pytest.mark.skipif(not NODE, reason='Node required for projected workflow fixtures')
@pytest.mark.parametrize('failure', ['child-failed', 'missing-receipt', 'invalid-receipt', 'invalid-dispatch'])
def test_failure_or_unknown_proof_never_reports_installed_success(workflow_fixture, failure):
    run, _kind = workflow_fixture
    receipt = (f'RELAY_OWNER_LIFECYCLE_RESULT=OPEN;requested={REQUESTED};config={CONFIG};'
               f'installed={INSTALLED};installed_config={RETAINED_CONFIG}')
    lines = [receipt] if failure == 'child-failed' else (
        ['RELAY_GIT_PAIR={"product_sha":"private-config-value"}', receipt + ';private=private-config-value']
        if failure == 'invalid-receipt' else [])
    result, summary = run(lines, 7 if failure == 'child-failed' else 0,
                          sha='main' if failure == 'invalid-dispatch' else CONFIG)
    assert f'| Verified installed product | unknown |' in summary
    assert '| Lifecycle outcome | OPEN |' not in summary
    assert 'private-config-value' not in summary
    assert result.returncode != 0 if failure in ['child-failed', 'invalid-dispatch'] else result.returncode == 0


@pytest.mark.skipif(not NODE, reason='Node required for projected workflow fixtures')
def test_generated_workflow_handles_output_error_and_awaits_failed_close(workflow_fixture):
    run, _kind = workflow_fixture
    receipt = (f'RELAY_OWNER_LIFECYCLE_RESULT=OPEN;requested={REQUESTED};config={CONFIG};'
               f'installed={INSTALLED};installed_config={RETAINED_CONFIG}')
    result, summary = run([receipt], output_error=True)
    assert result.returncode != 0
    assert 'helper-output-failed;code=EIO' in result.stderr
    assert 'private-output-error' not in result.stderr
    assert '| Verified installed product | unknown |' in summary
    assert '| Lifecycle outcome | OPEN |' not in summary


@pytest.mark.parametrize('git_mode', [False, True])
def test_runner_guard_refusal_still_leaves_an_explicit_unknown_summary(tmp_path, git_mode):
    config = self_config()
    if git_mode:
        config['environment']['localApply'] = {'source': 'git', 'repository': 'example/private', 'configPath': 'prod.json'}
    workflow = yaml.safe_load((render_deployment if git_mode else render)(config, REQUESTED, ROOT)[PRODUCTION])
    job, = workflow['jobs'].values()
    step, = job['steps']
    summary = tmp_path / 'guard-summary'
    result = subprocess.run(['bash', '--noprofile', '--norc', '-euo', 'pipefail'], input=step['run'], text=True,
        capture_output=True, env={**os.environ, 'RUNNER_NAME': 'foreign-unregistered-runner',
            'RELAY_LIFECYCLE_ACTION': 'apply', 'GITHUB_STEP_SUMMARY': str(summary)})
    assert result.returncode != 0
    assert 'RELAY_RUNNER_SLOT_IDENTITY_MISMATCH' in result.stderr
    assert 'installed revisions unknown' in summary.read_text()


@pytest.mark.skipif(not NODE, reason='Node required for projected workflow fixtures')
def test_input_transport_failure_cannot_be_replaced_by_successful_close(tmp_path):
    """Replay the event ordering that previously replaced EPIPE with exit zero."""
    observer = (ROOT / 'deploy/workflows/lifecycle-observer.js.in').read_text()
    receipt = (f'RELAY_OWNER_LIFECYCLE_RESULT=OPEN;requested={REQUESTED};config={CONFIG};'
               f'installed={INSTALLED};installed_config={RETAINED_CONFIG}')
    summary = tmp_path / 'summary'
    code = ('import {appendFile} from "node:fs/promises";\n' + observer
        + '\nreport.observe(Buffer.from(' + json.dumps(receipt + '\n') + '));'
        + '\nreport.transportFailed({code:"EPIPE",message:"private-token"},"helper-input");'
        + '\nreport.finish(0);await report.write();')
    result = subprocess.run([NODE, '--input-type=module', '-e', code], capture_output=True, text=True,
        env={**os.environ, 'GITHUB_SHA': CONFIG, 'GITHUB_STEP_SUMMARY': str(summary)})
    assert result.returncode == 0, result.stderr
    assert 'helper-input-failed;code=EPIPE' in result.stderr and 'private-token' not in result.stderr
    assert '| Verified installed product | unknown |' in summary.read_text()
    assert '| Lifecycle outcome | OPEN |' not in summary.read_text()


@pytest.mark.skipif(not NODE, reason='Node required for projected workflow fixtures')
def test_failed_apply_summary_keeps_the_safe_terminal_explanation(workflow_fixture):
    run, _kind = workflow_fixture
    message = 'Ansible exited with code 0 before post-check failed. The exact installed receipt is missing. ' \
              'Next action: run the deployment diagnostic.'
    result, summary = run(['RELAY_OWNER_LIFECYCLE_REPORT=' + json.dumps(message)], 1)
    assert result.returncode == 1
    assert message in summary


@pytest.mark.skipif(not NODE, reason='Node required for projected workflow fixtures')
@pytest.mark.parametrize('workflow_fixture', ['git'], indirect=True)
@pytest.mark.parametrize('case', ['drain', 'unknown', 'post-check', 'success'])
def test_projected_apply_renders_actual_owner_and_deployment_results(workflow_fixture, tmp_path, case):
    run, _ = workflow_fixture
    primitive = tmp_path / 'deployment-fixture.py'
    primitive.write_text(f'''
import importlib.util
import sys
from pathlib import Path
sys.path[:0] = {repr([str(ROOT / 'deploy'), str(ROOT / 'deploy/tests'), *sys.path])}
import pytest
import lifecycle
import managed_pool
from test_intent_install import invocation, install, inventory, observed, CONTRACT, TARGET

case = {case!r}
work = Path({str(tmp_path)!r})
with pytest.MonkeyPatch.context() as patch:
    args, _, receipt, _ = invocation.__wrapped__(work, patch)
    args.phase = 'install'
    inventory_row = observed(metadata=CONTRACT) if case in ('drain', 'unknown') else observed(TARGET, CONTRACT)
    if case in ('post-check', 'success'):
        inventory_row['configuration']['status'] = 'equivalent'
        inventory_row['installed']['gitConfigReceipt'] = receipt
    patch.setattr(inventory, 'remote_inventory', lambda *_a, **_kw: inventory_row)
    spec = importlib.util.spec_from_file_location('fixture_cli', {str(ROOT / 'deploy/relay-deploy.py')!r})
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    patch.setattr(cli, 'arguments', lambda: args)
    patch.setattr(cli, 'report_failure', lambda *_a, **_kw: {{'status': 'unavailable'}})
    operation = '01234567-abcd-4123-8123-0123456789ab'
    def inner(selected):
        cli.observe_deployment_phase(selected.phase)
        if case in ('post-check', 'success'):
            assert selected.phase == 'post-check'
            selected._intent_failure_stage = 'post-check'
            with (work / 'backend.log').open('w') as log:
                recap = 'localhost : ok=1 changed=0 unreachable=0 failed=0'
                identity = f'RELAY_INSTALLED_REVISION={{TARGET}};consumer={{receipt["config_sha"]}};previous=none'
                output = [recap, identity if case == 'success' else 'synthetic-private-log']
                argv = [sys.executable, '-c', 'print(' + repr(chr(10).join(output)) + ')', '--check']
                status = cli.run_backend(argv, work, None, log)
            assert status == 0
            lifecycle.observe_failure_state(proof_backend=('post-check', status))
            cli.verify_post_check((work / 'backend.log').read_text(), TARGET, receipt['config_sha'])
            return
        selected._intent_mutation_started = True
        lifecycle.observe_target_mutation()
        if case == 'unknown':
            raise RuntimeError('synthetic-private-unknown details')
        selected._intent_failure_stage = 'general-runner-drain'
        selected._intent_old_availability_restored = True
        lifecycle.observe_failure_state(boundary='pool-restored', operation_id=operation, repository='example/relay', pool_drain={{
            'elapsedSeconds': 1802, 'active': 1, 'unknown': 0, 'restoredRunners': 6,
            'hostLog': 'synthetic-private-host-log', 'blocker': {{
                'task': 42, 'step': 2, 'runId': 67890, 'repository': 'example/relay',
                'inventoryState': 'active', 'controllerLifecycle': 'active', 'outcome': 'absent',
                'workflowStatus': 'completed', 'workflowConclusion': 'failure'}}}})
        raise managed_pool.PoolError(lifecycle.DRAIN_FAILURE)
    patch.setattr(cli, 'run', lambda options: install.run(options, inner, cli.ROOT, {{'revision': TARGET}}))
    sys.exit(cli.main())
''')
    helper = f'''
sys.path.insert(0, {str(ROOT / 'deploy')!r})
import owner_lifecycle
import lifecycle
def apply(_argument):
    lifecycle.observe_failure_state(phase='apply', boundary='installed-anchor', requested={INSTALLED!r},
                                    config={CONFIG!r}, run='123', repository='example/relay', git_owner=True)
    lifecycle.progress('STAGING', {INSTALLED!r})
    lifecycle.observe_target_mutation()
    owner_lifecycle.public_primitive([sys.executable, {str(primitive)!r}])
    print('RELAY_OWNER_LIFECYCLE_RESULT=OPEN;requested={INSTALLED};config={CONFIG};installed={INSTALLED};installed_config={CONFIG}')
owner_lifecycle.run = apply
owner_lifecycle.report_failure = lambda *_a, **_kw: {{'status': 'unavailable'}}
sys.exit(owner_lifecycle.main(['fixture']))
'''
    result, summary = run([], helper_body=helper)
    public = result.stdout + result.stderr + summary
    assert 'synthetic-private' not in public
    if case == 'success':
        assert result.returncode == 0, result.stderr
        assert '| Lifecycle outcome | OPEN |' in summary
        return
    assert result.returncode == 1
    assert '| Verified installed product | unknown |' in summary
    assert 'Relay did not automatically repeat this operation.' in summary
    if case == 'drain':
        cli = subprocess.run([sys.executable, str(primitive)], capture_output=True, text=True)
        assert cli.returncode == 1
        assert 'RELAY_DEPLOYMENT_BLOCKED=MANAGED_POOL_MAINTENANCE_ADMISSION_DRAIN_TIMEOUT\n' in cli.stderr
        assert 'synthetic-private' not in cli.stdout + cli.stderr
        for expected in ['general-runner-drain', 'MANAGED_POOL_MAINTENANCE_ADMISSION_DRAIN_TIMEOUT',
                         '1802 seconds', '1 active and 0 unresolved attempts',
                         'example/relay Task #42 Step 2, Actions run 67890',
                         'Controller lifecycle: active. Writer Outcome: absent.',
                         'Native workflow status: completed (failure)', 'rollback verified 6 ready runners',
                         'The installed product is unverified.', 'Runtime activation is unverified.',
                         'The last acknowledged gate state was open.', 'Reconcile the original Actions run 67890']:
            assert expected in result.stderr and expected in summary
        assert 'verified boundary was source staging' not in summary
        assert 'RELAY_OWNER_LIFECYCLE_BLOCKED=MANAGED_POOL_MAINTENANCE_ADMISSION_DRAIN_TIMEOUT;' in result.stderr
    elif case == 'post-check':
        assert 'Ansible exited with code 0 before the deployment post-check failed.' in summary
        assert 'exact installed product and configuration receipt is missing' in summary
        assert 'did not enter a target installation or activation mutation' in summary
    else:
        assert 'public deployment helper did not provide a verified failed predicate' in summary
        assert 'may have changed the target' in summary
        assert 'supported read-only deployment diagnostic' in summary


@pytest.mark.skipif(not NODE, reason='Node required for projected workflow fixtures')
@pytest.mark.parametrize('workflow_fixture', ['git'], indirect=True)
@pytest.mark.parametrize('action', ['apply', 'stop', 'resume', 'recover'])
def test_git_owner_actions_pass_the_token_only_on_protected_helper_stdin(workflow_fixture, tmp_path, action):
    run, _kind = workflow_fixture
    result, summary = run([], action=action)
    assert result.returncode == 0, result.stderr
    invocation = json.loads((tmp_path / 'helper-call').read_text())
    assert invocation == {
        'argv': ['-n', '/usr/local/sbin/codex-relay-owner-lifecycle', f'git:{action}:{INSTALLED}:{CONFIG}:123'],
        'stdin': WORKFLOW_TOKEN,
        'has_token_env': False,
    }
    assert WORKFLOW_TOKEN not in result.stdout + result.stderr + summary


@pytest.mark.skipif(not NODE, reason='Node required for projected workflow fixtures')
@pytest.mark.parametrize('workflow_fixture', ['git'], indirect=True)
def test_git_diagnose_projects_the_read_only_report_to_actions(workflow_fixture, tmp_path):
    run, _kind = workflow_fixture
    log = 'relay-aaaaaaaaaaaa-post-check-abcdefghijkl.log'
    message = 'Read-only deployment diagnosis. Admission phase: unknown. Bound post-check evidence is unavailable.'
    result, summary = run(['fixture-private-noise', 'RELAY_OWNER_LIFECYCLE_REPORT=' + json.dumps(message)],
                          action='diagnose', log=log)
    assert result.returncode == 0, result.stderr
    assert message in summary and message in result.stdout
    assert 'fixture-private-noise' not in result.stdout + summary
    invocation = json.loads((tmp_path / 'helper-call').read_text())
    assert invocation == {
        'argv': ['-n', '/usr/local/sbin/codex-relay-owner-lifecycle', f'diagnose:{INSTALLED}:{log}'],
        'stdin': '',
        'has_token_env': False,
    }
    assert WORKFLOW_TOKEN not in result.stdout + result.stderr + summary
    result, summary = run([], action='diagnose', log='../unexpected')
    assert result.returncode == 1 and 'RELAY_DIAGNOSTIC_LOG_INVALID' in result.stderr


@pytest.mark.parametrize('action,exit_code,scoped,terminal', [
    ('stop', 0, False, True), ('resume', 0, False, True),
    ('apply', 0, False, False), ('apply', 1, False, True),
    ('apply', 0, True, True), ('apply', 1, True, True), ('apply', 0, True, False)])
def test_scope_requires_explicit_verified_receipt(tmp_path, action, exit_code, scoped, terminal):
    observer = (ROOT / 'deploy/workflows/lifecycle-observer.js.in').read_text()
    lines = []
    if scoped:
        lines.append('RELAY_OWNER_LIFECYCLE_VERIFICATION=default-model-and-admission-policy;installation-health=not-revalidated')
    if terminal:
        lines.append(f'RELAY_OWNER_LIFECYCLE_RESULT=OPEN;requested={REQUESTED};config={CONFIG};installed={INSTALLED};installed_config={RETAINED_CONFIG}')
    summary = tmp_path / 'scope-summary'
    code = ('import {appendFile} from "node:fs/promises";\n' + observer
        + '\nreport.observe(Buffer.from(' + json.dumps('\n'.join(lines) + '\n') + '));'
        + '\nreport.finish(' + str(exit_code) + ');await report.write();')
    result = subprocess.run([NODE, '--input-type=module', '-e', code], capture_output=True, text=True,
        env={**os.environ, 'GITHUB_SHA': CONFIG, 'RELAY_LIFECYCLE_ACTION': action, 'GITHUB_STEP_SUMMARY': str(summary)})
    assert result.returncode == 0, result.stderr
    actual = summary.read_text()
    if scoped and terminal and exit_code == 0:
        assert 'full installation health not revalidated' in actual
    else:
        assert '| Verification scope | unavailable |' in actual


@pytest.mark.skipif(not NODE, reason='Node required for projected workflow fixtures')
@pytest.mark.parametrize('workflow_fixture', ['git'], indirect=True)
@pytest.mark.parametrize('phase,check,pool_fails', [
    ('apply', 'backend-recap', False),
    ('apply', 'backend-recap', True),
    ('upgrade', 'installed-identity-proof', False),
    ('apply', 'previous-revision-proof', False),
    ('upgrade', 'final-runtime-proof', False),
    ('apply', 'upgrade-same-operation-activation-proof', False),
    ('post-check', 'installed-identity-proof', False),
    ('apply', None, False),
])
def test_git_owner_apply_passes_phase_scoped_install_result_to_actions(workflow_fixture, tmp_path, phase, check, pool_fails):
    run, _ = workflow_fixture
    (tmp_path / 'backend-fixture.json').write_text(json.dumps({'phase': phase, 'missing': check}))
    backend = tmp_path / 'ansible-playbook'
    backend.write_text(r'''#!/usr/bin/python3
import json
from pathlib import Path
import sys
root = Path(__file__).parent
fixture = json.loads((root / 'backend-fixture.json').read_text())
phase, missing = fixture['phase'], fixture['missing']
data = json.loads(Path(sys.argv[sys.argv.index('-i') + 1]).read_text())
values, = data['all']['children']['relay']['hosts'].values()
product = values['relay_requested_revision']
config = values['relay_consumer_revision']
play = Path(sys.argv[sys.argv.index('-i') + 2]).name
with (root / 'backend-calls').open('a') as calls:
    calls.write(play + '\n')
proofs = {
    'backend-recap': 'localhost : ok=1 changed=0 unreachable=0 failed=0',
    'installed-identity-proof': f'RELAY_INSTALLED_REVISION={product};consumer={config};previous=none',
    'final-runtime-proof': 'PRODUCTION_APPLY_VALIDATED=' + product,
    'upgrade-same-operation-activation-proof': 'RELAY_UPGRADE_ACTIVATION_VALIDATED=' + product,
}
if play == 'site.yml':
    assert values['relay_upgrade_requested'] == (phase == 'upgrade')
    assert ('--check' in sys.argv) == (phase == 'post-check')
    if missing == 'previous-revision-proof':
        proofs['installed-identity-proof'] = proofs['installed-identity-proof'].split('previous=')[0]
    elif missing:
        del proofs[missing]
if play == 'site.yml' or missing == 'previous-revision-proof':
    print(*proofs.values(), sep='\n')
else:
    print(proofs['backend-recap'])
print('synthetic-private-diagnostic')
''')
    backend.chmod(0o700)
    primitive = tmp_path / 'fixture-install.py'
    primitive.write_text(f'''
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
sys.path[:0] = {repr([str(ROOT / 'deploy'), str(ROOT / 'deploy/tests'), *sys.path])}
import pytest
import ansible_transport, consumer_drift, install_preflight, source_stage, installed_config, managed_pool_transport
from test_intent_install import invocation, install, inventory, observed, CONTRACT, Guard, TARGET, PREVIOUS

root = Path({str(tmp_path)!r})
tempfile.tempdir = str(root)
assert sys.argv[sys.argv.index('--phase') + 1] == 'install'
spec = importlib.util.spec_from_file_location('fixture_cli', {str(ROOT / 'deploy/relay-deploy.py')!r})
cli = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cli)
phase, missing = {phase!r}, {check!r}
previous = PREVIOUS if phase == 'upgrade' else TARGET

class Preparation:
    holder = None
    initial = None
    retained_proof = None
    captured = False
    reinstall = False
    stage = '/isolated-fixture'
    source = '/isolated-fixture/release/reviewed-source'
    operation = '01234567-abcd-4123-8123-0123456789ab'
    def __init__(self, *_a, **_kw): pass
    def create(self): pass
    def desired(self): pass
    def consumer(self): pass
    def host(self): pass
    def verify_stage(self): pass
    def drain_staged(self): pass
    def lock_writer(self): pass
    def release_writer(self): pass
    def final(self, *, fresh): pass
    def admission_prefix(self): return []
    def execute(self, argv):
        assert argv[0] == 'drain-check', argv
        return {{'drained': True}}


with pytest.MonkeyPatch.context() as patch:
    invocation.__wrapped__(root, patch)
    patch.setenv('PATH', str(root) + ':/usr/bin:/bin')
    patch.setattr(os, 'geteuid', lambda: 0)  # Simulate the protected receipt reader inside this fixture only.
    patch.setattr(installed_config, 'read_protected', lambda path, *_a, **_kw: (path.read_bytes(), None))
    patch.setattr(ansible_transport, 'qualify_target', lambda *_a: None)
    patch.setattr(cli, 'source_identity', lambda *_a: {{'revision': TARGET}})
    patch.setattr(cli, 'clean_git', lambda *_a: TARGET)
    patch.setattr(cli, 'git', lambda *_a: None)
    patch.setattr(cli, 'apply_guard', lambda *_a: Guard())
    patch.setattr(cli, 'report_failure', lambda *_a, **_kw: {{'status': 'unavailable'}})
    patch.setattr(install, 'prepare_target', lambda *_a: False)
    patch.setattr(install_preflight, 'PreparedInstall', Preparation)
    patch.setattr(source_stage, 'prepare', lambda *_a: False)
    patch.setattr(consumer_drift, 'prepare', lambda *_a, **_kw: {{'status': 'unchanged'}})
    patch.setattr(managed_pool_transport, 'preflight_pool', lambda *_a, **_kw: 'fixture-pool-policy')
    patch.setattr(managed_pool_transport, 'maintain_pool', lambda *_a, **_kw:
                  dict.fromkeys(['paused', 'stopped', 'preserved', 'ready', 'busy'], []))
    def reconcile_pool(*_a, **_kw):
        (root / 'pool-reconciled').touch()
        if {pool_fails!r}:
            raise OSError('synthetic-private pool error')
        return 'MANAGED_POOL_RESULT={{"capacity":1}}'
    patch.setattr(managed_pool_transport, 'reconcile_pool', reconcile_pool)
    desired_receipt = json.loads(Path(sys.argv[sys.argv.index('--git-config-receipt') + 1]).read_text())
    def target_inventory(*_a, **_kw):
        state = observed(previous, CONTRACT)
        if phase == 'post-check' or (missing is None and (root / 'pool-reconciled').exists()):
            state['configuration']['status'] = 'equivalent'
            state['installed'].update(gitConfigReceipt=desired_receipt, consumerRevision=desired_receipt['config_sha'])
        return state
    patch.setattr(inventory, 'remote_inventory', target_inventory)
    def host(_target, _key, argv, **_kw):
        if argv[0] == '/usr/bin/systemctl':
            return SimpleNamespace(returncode=0, stdout='inactive')
        assert argv[0].endswith('/relay-admission'), argv
        with (root / 'gate-calls').open('a') as calls:
            calls.write(json.dumps(argv[1:]) + '\\n')
        return SimpleNamespace(returncode=0, stdout='{{"phase":"quiesced"}}')
    patch.setattr(cli, 'run_target', host)
    sys.argv[sys.argv.index('--log-root') + 1] = str(root / 'logs')
    sys.exit(cli.main())
''')
    helper = f'''
import hashlib
import io
import tempfile
tempfile.tempdir = {str(tmp_path)!r}
sys.path[:0] = {repr([str(ROOT / 'deploy'), str(ROOT / 'deploy/tests'), *sys.path])}
import owner_lifecycle as owner
from test_git_owner_lifecycle import GitOwnerLifecycleTests
from test_intent_install import TARGET
from lifecycle_process import run as run_child

fixture = GitOwnerLifecycleTests()
fixture.setUp()
try:
    fixture.desired = json.loads(Path({str(ROOT / 'deploy/example.json')!r}).read_text())
    fixture.install = fixture.root / fixture.desired['environment']['namespace']
    fixture.values['relay_install_root'] = str(fixture.install)
    fixture.binding['repository'] = 'example-org/private-config'
    fixture.receipt['config_repository'] = fixture.binding['repository']
    fixture.desired['environment']['localApply'] = {{
        'source': 'git', 'repository': fixture.binding['repository'], 'configPath': fixture.binding['configPath']}}
    fixture.binding['owner'] = fixture.desired['consumer']['owner']
    fixture.binding['productRepository'] = fixture.desired['source']['repository'].split('github.com/')[1].removesuffix('.git')
    fixture.raw = json.dumps(fixture.desired).encode()
    fixture.receipt.update(product_sha=TARGET, product_repository=fixture.binding['productRepository'],
        config_sha256=hashlib.sha256(fixture.raw).hexdigest(), workflow_run_id=123)
    def child(argv, **kwargs):
        if argv[0].endswith('/relay-admission'):
            return owner.subprocess.run(argv)
        assert argv[1] == str(fixture.source / 'deploy/relay-deploy.py'), argv
        try:
            return run_child([sys.executable, {str(primitive)!r}, *argv[2:]], **kwargs)
        except owner.subprocess.CalledProcessError as error:
            Path({str(tmp_path / 'cli-stderr')!r}).write_text(error.stderr)
            Path({str(tmp_path / 'cli-stdout')!r}).write_text(error.output)
            raise
    owner.run_child = child
    owner.report_failure = lambda *_a, **_kw: {{'status': 'unavailable'}}
    sys.exit(owner.main(sys.argv[-1:], token_stream=io.BytesIO(b'synthetic_workflow_token')))
finally:
    fixture.doCleanups()
'''
    result, summary = run([], helper_body=helper)
    cli_stderr = (tmp_path / 'cli-stderr').read_text() if (tmp_path / 'cli-stderr').exists() else ''
    cli_stdout = (tmp_path / 'cli-stdout').read_text() if (tmp_path / 'cli-stdout').exists() else ''
    calls = (tmp_path / 'backend-calls').read_text().splitlines() if (tmp_path / 'backend-calls').exists() else []
    gate_path = tmp_path / 'gate-calls'
    pool_reconciled = (tmp_path / 'pool-reconciled').exists()
    if check is None:
        assert result.returncode == 0, (result.stderr, cli_stderr, cli_stdout)
        assert '| Lifecycle outcome | OPEN |' in summary
        assert pool_reconciled and calls.count('site.yml') == 1
        assert any(json.loads(row)[0] == 'resume' for row in gate_path.read_text().splitlines())
        return
    assert result.returncode == 1, (result.stderr, cli_stderr, cli_stdout)
    assert 'synthetic-private' not in cli_stdout + cli_stderr + result.stdout + result.stderr + summary
    if phase == 'post-check':
        assert calls == ['site.yml'] and not pool_reconciled and not gate_path.exists()
        assert f'RELAY_DEPLOYMENT_POST_CHECK={check};backend_exit=0' in cli_stderr
        for report in (cli_stderr, result.stderr, summary):
            assert 'Ansible exited with code 0 before the deployment post-check failed.' in report
            assert 'did not enter a target installation or activation mutation' in report
        return
    assert 'relay-intent-stage.yml' in calls and calls.count('site.yml') == 1, (calls, result.stderr, cli_stderr, cli_stdout)
    assert f'RELAY_DEPLOYMENT_INSTALL_PROOF={phase};check={check};backend_exit=0' in cli_stderr
    assert not pool_reconciled
    failure, = (json.loads(line.split('=', 1)[1]) for line in cli_stdout.splitlines()
                if line.startswith('RELAY_INSTALL_FAILURE='))
    assert failure['cause'] == check
    assert failure['hostMutation'] == 'unknown'
    assert failure['automaticRetrySafe'] is False
    assert failure['recovery'] == 'retained-state-requires-diagnosis'
    assert f'RELAY_OWNER_LIFECYCLE_BLOCKED={check};' in result.stderr
    explanations = {
        'backend-recap': 'did not supply its required zero-failure recap',
        'installed-identity-proof': 'exact installed product and configuration receipt is missing',
        'previous-revision-proof': 'lacks its required previous-revision identity',
        'final-runtime-proof': 'did not supply the required runtime validation',
        'upgrade-same-operation-activation-proof': 'The deployment did not prove activation of the selected product',
    }
    for report in (cli_stderr, result.stderr, summary):
        assert f'verification failed in the deployment {phase} phase' in report
        assert explanations[check] in report
        assert 'The invocation may have changed the target.' in report
        assert 'The last acknowledged gate state was closed.' in report
        assert 'The installed product is unverified.' in report
        assert 'Runtime activation is unverified.' in report
        assert 'read-only deployment diagnostic' in report
        assert 'deployment post-check failed' not in report
        assert 'synthetic-private' not in report
    assert 'In Owner Relay lifecycle select diagnose to inspect the installed target.' in summary
    assert 'diagnostic_log set to' not in summary
    gate = [json.loads(row) for row in gate_path.read_text().splitlines()]
    assert not any(row[0] == 'resume' for row in gate)
    assert any('recovery-required' in row for row in gate)
