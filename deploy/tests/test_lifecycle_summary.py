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
        rendered = render_deployment(config, REQUESTED, ROOT)
        assert rendered == render_deployment(config, INSTALLED, ROOT)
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
        'workflowContract': 'relay-workflows-v5', 'parallelWorkflowContract': 'relay-workflows-v5'}))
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
                 **({'EXPECTED_WORKFLOW_CONTRACT': 'relay-workflows-v5'} if request.param == 'installed' else {}), 'RELAY_LIFECYCLE_ACTION': action,
                 'RELAY_DIAGNOSTIC_LOG': log, 'RELAY_GIT_TOKEN': WORKFLOW_TOKEN,
                 'GITHUB_STEP_SUMMARY': str(summary)})
        return result, summary.read_text()
    return run, request.param


def receipt(kind):
    return (f'RELAY_OWNER_LIFECYCLE_RESULT=VERIFIED;requested={REQUESTED};config={CONFIG};'
            f'installed={REQUESTED};installed_config={CONFIG}' if kind == 'git' else
            f'RELAY_OWNER_LIFECYCLE_RESULT=VERIFIED;requested={REQUESTED};installed={REQUESTED}')


def test_summary_reports_only_the_actual_verified_native_pair(workflow_fixture):
    run, kind = workflow_fixture
    result, summary = run([receipt(kind)])
    assert result.returncode == 0, result.stderr
    assert f'| Verified installed product | {REQUESTED} |' in summary
    assert f'| Verified installed configuration | {CONFIG if kind == "git" else "unknown"} |' in summary
    assert '| Lifecycle outcome | VERIFIED |' in summary


@pytest.mark.parametrize('failure', ['child-failed', 'missing', 'malformed', 'wrong-product', 'wrong-config', 'retired'])
def test_missing_or_unproven_receipt_cannot_be_a_success(workflow_fixture, failure):
    run, kind = workflow_fixture
    actual = receipt(kind)
    if failure == 'missing': actual = ''
    elif failure == 'malformed': actual += ';private=private-source-value'
    elif failure == 'wrong-product': actual = actual.replace('installed=' + REQUESTED, 'installed=' + INSTALLED)
    elif failure == 'wrong-config':
        actual = receipt('git').replace('installed_config=' + CONFIG, 'installed_config=' + RETAINED_CONFIG)
    elif failure == 'retired': actual = actual.replace('VERIFIED', 'OPEN')
    result, summary = run([actual], exit_code=7 if failure == 'child-failed' else 0)
    assert result.returncode != 0
    assert '| Verified installed product | unknown |' in summary
    assert '| Lifecycle outcome | VERIFIED |' not in summary
    assert 'private-source-value' not in summary


def test_output_failure_wins_over_a_successful_receipt_and_close(workflow_fixture):
    run, kind = workflow_fixture
    result, summary = run([receipt(kind)], output_error=True)
    assert result.returncode != 0
    assert 'helper-output-failed;code=EIO' in result.stderr
    assert 'private-output-error' not in result.stderr
    assert '| Verified installed product | unknown |' in summary


@pytest.mark.parametrize('action', ['apply', 'recover'])
def test_git_helper_token_is_only_on_protected_stdin(workflow_fixture, tmp_path, action):
    run, kind = workflow_fixture
    result, summary = run([receipt(kind)], action=action)
    assert result.returncode == 0, result.stderr
    call = json.loads((tmp_path / 'helper-call').read_text())
    expected = f'git:{action}:{INSTALLED}:{CONFIG}:123' if kind == 'git' else f'{action}:{INSTALLED}:{CONFIG}'
    assert call['argv'] == ['-n', '/usr/local/sbin/codex-relay-owner-lifecycle', expected]
    assert call['stdin'] == (WORKFLOW_TOKEN if kind == 'git' else '')
    assert call['has_token_env'] is False
    assert WORKFLOW_TOKEN not in result.stdout + result.stderr + summary


def test_diagnose_reports_source_identity_without_claiming_runtime_health(workflow_fixture, tmp_path):
    run, kind = workflow_fixture
    result, summary = run(['RELAY_NATIVE_DIAGNOSIS=' + json.dumps({'runtime': 'native', 'revision': INSTALLED})], action='diagnose')
    assert result.returncode == 0, result.stderr
    assert 'read-only diagnosis completed' in summary
    call = json.loads((tmp_path / 'helper-call').read_text())
    assert call['argv'][-1] == f'diagnose:{INSTALLED}'
    assert call['stdin'] == ''


@pytest.mark.parametrize('action', ['stop', 'resume', 'upgrade', 'apply; private-command'])
def test_retired_or_untrusted_actions_never_invoke_the_helper(workflow_fixture, tmp_path, action):
    run, kind = workflow_fixture
    result, _ = run([receipt(kind)], action=action)
    assert result.returncode != 0
    assert not (tmp_path / 'helper-call').exists()


def test_input_transport_failure_cannot_be_replaced_by_zero_close(tmp_path):
    observer = (ROOT / 'deploy/workflows/lifecycle-observer.js.in').read_text()
    summary = tmp_path / 'summary'
    code = ('import {appendFile} from "node:fs/promises";\n' + observer
        + '\nreport.observe(Buffer.from(' + json.dumps(receipt('git') + '\n') + '));'
        + '\nreport.transportFailed({code:"EPIPE",message:"private-token"},"helper-input");'
        + '\nprocess.exitCode=report.finish(0);await report.write();')
    result = subprocess.run([NODE, '--input-type=module', '-e', code], capture_output=True, text=True,
        env={**os.environ, 'GITHUB_SHA': CONFIG, 'GITHUB_STEP_SUMMARY': str(summary)})
    assert result.returncode != 0
    assert 'helper-input-failed;code=EPIPE' in result.stderr and 'private-token' not in result.stderr
    assert '| Verified installed product | unknown |' in summary.read_text()

@pytest.mark.parametrize('workflow_fixture',['git'],indirect=True)
@pytest.mark.parametrize('fault',[None,'missing','extra','different','digest'])
def test_selected_native_diagnostic_log_requires_exact_bounded_metadata(workflow_fixture, tmp_path, fault):
    run,kind=workflow_fixture
    name='relay-aaaaaaaaaaaa-native-abcdef.log'
    metadata={'name':name,'bytes':12,'lines':1,'sha256':'a'*64,'content':'retained-in-protected-host-log'}
    value={'runtime':'native','revision':INSTALLED,'log':metadata}
    if fault=='missing':del value['log']
    elif fault=='extra':metadata['private']='private-log-content'
    elif fault=='different':metadata['name']='relay-bbbbbbbbbbbb-native-abcdef.log'
    elif fault=='digest':metadata['sha256']='invalid'
    result,summary=run(['RELAY_NATIVE_DIAGNOSIS='+json.dumps(value)],action='diagnose',log=name)
    assert (result.returncode==0)==(fault is None),result.stderr
    if fault is None:
        assert 'read-only diagnosis completed' in summary
        assert json.loads((tmp_path/'helper-call').read_text())['argv'][-1]==f'diagnose:{INSTALLED}:{name}'
    else:assert 'failed; diagnostic report unavailable' in summary
    assert 'private-log-content' not in summary
