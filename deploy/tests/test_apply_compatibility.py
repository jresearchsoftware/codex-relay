"""Frozen public callers and wrappers; no sudo, installed services or live API."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from jinja2 import Environment, StrictUndefined
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'deploy'))
import git_intent
import workflow_projection
from test_consumer_workflows import javascript
from test_git_install_projection import git_config
from workflow_fixture import git_terminal

FIXTURES = Path(__file__).parent / 'fixtures'
HEAD, CONFIG = 'a' * 40, 'c' * 40


@pytest.mark.parametrize('snapshot', ['v4', 'native-pre-receipt', 'current'])
@pytest.mark.parametrize('action', ['apply', 'recover'])
def test_mixed_result_abi_wrappers_refuse_before_identity_or_protected_source(tmp_path, snapshot, action):
    template = (ROOT / 'deploy/ansible/roles/relay_runner/templates/relay-owner-lifecycle.j2' if snapshot == 'current'
                else FIXTURES / ('owner-helper-' + snapshot + '.j2'))
    rendered = Environment(undefined=StrictUndefined).from_string(template.read_text()).render(
        relay_install_root=str(tmp_path / 'absent-install'), relay_owner_lifecycle_recovery_root='')
    helper = tmp_path / 'helper'
    helper.write_text(rendered)
    request = (f'git:{action}:{HEAD}:{CONFIG}:123' if snapshot == 'current' else
               f'git-result-v1:{action}:{HEAD}:{CONFIG}:123:2')
    result = subprocess.run(['/bin/bash', '-p', str(helper), request], capture_output=True, text=True)
    assert result.returncode == 64
    assert 'ARGUMENT_CONTRACT_INVALID' in result.stderr
    assert 'ROOT_REQUIRED' not in result.stderr and 'INSTALLED_CODE_UNSAFE' not in result.stderr
    assert not (tmp_path / 'absent-install').exists()


@pytest.fixture
def v4_caller(tmp_path):
    workflow = yaml.safe_load((FIXTURES / 'deployment-v4.yml').read_bytes())
    assert 'component_apply' in workflow['jobs']
    assert workflow['jobs']['lifecycle']['needs'] == 'component_apply'
    step, = workflow['jobs']['lifecycle']['steps']
    install = tmp_path / 'install'
    release = install / 'releases' / HEAD
    source = release / 'reviewed-source'
    (source / 'deploy').mkdir(parents=True)
    (source / '.relay-source.json').write_text(json.dumps({'revision': HEAD}))
    (source / 'deploy/installation-contract.json').write_text(json.dumps({'schemaVersion': 1,
        'capabilities': ['managed-pool-reservation-v1', 'default-model-apply-v1']}))
    (install / 'current').symlink_to(release)
    helper = tmp_path / 'helper'
    summary, output = tmp_path / 'summary', tmp_path / 'output'
    code = javascript(step).replace('/opt/codex-relay', str(install)).replace('/usr/bin/sudo', str(helper))
    def run(lines, job='lifecycle'):
        helper.write_text('#!' + sys.executable + '\nimport sys\nsys.stdin.read()\nprint(' + repr('\n'.join(lines)) + ')\n')
        helper.chmod(0o755)
        summary.write_text(''); output.write_text('')
        result = subprocess.run([shutil.which('node'), '--input-type=module', '-e', code], text=True, capture_output=True,
            env={**os.environ, 'GITHUB_SHA': CONFIG, 'GITHUB_RUN_ID': '123', 'GITHUB_JOB': job,
                 'RELAY_EXECUTION_SLOT': 'primary', 'RELAY_LIFECYCLE_ACTION': 'apply', 'RELAY_DIAGNOSTIC_LOG': '',
                 'GITHUB_STEP_SUMMARY': str(summary), 'GITHUB_OUTPUT': str(output), 'RELAY_GIT_TOKEN': 'synthetic-token'})
        return result, summary.read_text(), output.read_text()
    return run


def test_frozen_v4_reader_accepts_its_own_unchanged_success_and_full_required(v4_caller):
    old = [f'RELAY_GIT_PAIR={{"product_sha":"{HEAD}","config_sha":"{CONFIG}"}}',
           f'RELAY_GIT_APPLY_VERIFIED={{"product_sha":"{HEAD}","config_sha":"{CONFIG}"}}',
           f'RELAY_OWNER_LIFECYCLE_RESULT=OPEN;requested={HEAD};config={CONFIG};installed={HEAD};installed_config={CONFIG}']
    result, summary, output = v4_caller(old, 'component_apply')
    assert result.returncode == 0, result.stderr
    assert '| Lifecycle outcome | OPEN |' in summary and output == 'full_required=false\n'
    result, summary, output = v4_caller([f'RELAY_OWNER_LIFECYCLE_FULL_REQUIRED={HEAD};config={CONFIG}'], 'component_apply')
    assert result.returncode == 0, result.stderr
    assert output == 'full_required=true\n' and '| Lifecycle outcome | OPEN |' not in summary


@pytest.mark.parametrize('modern', ['pre-receipt', 'receipt-v1'])
def test_v4_reader_cannot_establish_success_from_either_native_result(v4_caller, modern):
    line = git_terminal() if modern == 'receipt-v1' else (
        f'RELAY_OWNER_LIFECYCLE_RESULT=VERIFIED;requested={HEAD};config={CONFIG};installed={HEAD};installed_config={CONFIG}')
    result, summary, output = v4_caller([line], 'component_apply')
    assert result.returncode != 0 and output == ''
    assert '| Lifecycle outcome | OPEN |' not in summary
    assert 'RELAY_COMPONENT_APPLY_RESULT_UNPROVEN' in result.stderr
    assert '| Verified installed product | unknown |' in summary


def test_old_reservation_blob_guard_refuses_a_native_target_projection(monkeypatch):
    # Replay the retained Git-intent boundary used by e75's reservation helper.
    # This is not a host upgrade or proof of the complete historical helper.
    config = git_config()
    config['environment']['localApply'] = {'source': 'git', 'repository': 'example/private',
        'configPath': 'prod/relay.json', 'poolReservation': 'same-run-v1'}
    target = workflow_projection.render_deployment(config, HEAD, ROOT)[workflow_projection.PRODUCTION]
    published = (FIXTURES / 'deployment-v4.yml').read_bytes() + b'\n'
    blob = lambda raw: hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest()
    monkeypatch.setattr(git_intent, '_file_blob', lambda *args: blob(published))
    receipt = {'config_repository': 'example/private', 'config_sha': CONFIG}
    with pytest.raises(git_intent.GitIntentError, match='GIT_INTENT_WORKFLOW_PROJECTION_MISMATCH'):
        git_intent.verify_workflow_blob(receipt, 'synthetic-token', blob(target))
