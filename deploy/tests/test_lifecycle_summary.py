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
@pytest.mark.parametrize('case', ['drain', 'unknown', 'mutating-proof', 'post-check', 'success'])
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
if case == 'mutating-proof':
    from test_deployment import EntrypointTests
    EntrypointTests.setUpClass()
    try:
        fixture = EntrypointTests()
        backend = fixture.bin / 'ansible-playbook'
        backend.write_text(backend.read_text().replace('RELAY_INSTALLED_REVISION=', 'synthetic-private-log='))
        result = fixture.invoke('--phase', 'apply')
        sys.stdout.write(result.stdout)
        sys.stderr.write(result.stderr)
        sys.exit(result.returncode)
    finally:
        EntrypointTests.tearDownClass()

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
    elif case == 'mutating-proof':
        assert 'RELAY_OWNER_LIFECYCLE_BLOCKED=installed-identity-proof;' in result.stderr
        for expected in ['verification failed in the deployment apply phase',
                         'exact installed product and configuration receipt is missing',
                         'The invocation may have changed the target.',
                         'The installed product is unverified.', 'Runtime activation is unverified.',
                         'Admission state is unverified.', 'In Owner Relay lifecycle select diagnose to inspect the installed target.']:
            assert expected in result.stderr and expected in summary
        assert 'deployment post-check failed' not in public
        assert 'diagnostic_log set to' not in public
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
