"""Source-only managed workflow guards and installed-runtime transports.

Synthetic installed state does not qualify an installed pool or concurrency.
"""
import copy
from functools import lru_cache
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'deploy'))
import config
import workflow_projection
from workflow_fixture import git_terminal

HEAD = 'a' * 40
CONSUMER_HEAD = 'c' * 40
NODE = shutil.which('node')


@lru_cache(maxsize=None)
def _normalized(raw):
    # Use the public file-loading boundary: physical members and the Native contract must
    # come from actual configuration normalization, never a raw singleton dict.
    with tempfile.TemporaryDirectory(prefix='relay-workflow-config-') as temporary:
        path = Path(temporary) / 'deploy.json'
        path.write_text(raw)
        return config.load(path, ROOT)


def normalized(value):
    # Shell cases reuse identical validated inputs, while each caller can mutate
    # its own configuration without changing a later case's starting state.
    return copy.deepcopy(_normalized(json.dumps(value, sort_keys=True)))


def pool_configuration(capacity=6, repositories=None, installed=False):
    value = json.loads((ROOT / 'deploy/example.json').read_text())
    value['consumer']['generalRunnerPool'] = {'desiredCapacity': capacity}
    value['environment']['generalRunner'].update(
        scope='organization', group='sample-general-pool',
        poolApp={'appId': '123', 'installationId': '456',
                 'privateKeyFile': '/owner-private/runner-app.pem'})
    if repositories:
        del value['consumer']['repository']
        value['consumer']['repositories'] = repositories
        value['environment']['repository'] = repositories[0]
    if installed:
        anchor = config.deployment_repository(value)
        value['source']['repository'] = 'https://github.com/' + anchor + '.git'
        value['environment']['localApply'] = {'source': 'installed'}
    return normalized(value)


def workflows(value, repository=None):
    rendered = workflow_projection.render(value, HEAD, ROOT, repository)
    return {name: yaml.safe_load(raw) for name, raw in rendered.items()}


def private_git_configuration(capacity=6, *, reservation=False):
    value = pool_configuration(capacity)
    local_apply = {'source': 'git', 'repository': 'example-org/private-config', 'configPath': 'prod/relay.json'}
    if reservation:
        local_apply['poolReservation'] = 'same-run-v1'
    value['environment']['localApply'] = local_apply
    return normalized(value)


def step(workflow):
    job, = workflow['jobs'].values()
    selected, = job['steps']
    return selected


def calls(result):
    return [json.loads(line.split('=', 1)[1]) for line in result.stdout.splitlines()
            if line.startswith('FIXTURE_CALL=')]


@pytest.fixture
def installed_runtime(tmp_path):
    if not NODE or os.name == 'nt':
        pytest.skip('Full Bash and installed-path execution requires Linux and Node')
    install = tmp_path / 'installed'
    release = install / 'releases' / HEAD
    source = release / 'reviewed-source'
    (source / 'deploy/workflows').mkdir(parents=True)
    (release / 'bin').mkdir()
    (install / 'current').symlink_to(release, target_is_directory=True)
    (source / '.relay-source.json').write_text(json.dumps({'revision': HEAD}))
    compatibility = source / 'deploy/workflows/contract.json'
    shutil.copyfile(ROOT / 'deploy/workflows/contract.json', compatibility)
    shutil.copyfile(ROOT / 'deploy/installation-contract.json', source / 'deploy/installation-contract.json')
    identity_stub = tmp_path / 'id-fixture'
    identity_stub.write_text('#!/bin/sh\nset -eu\nprintf \'%s\\n\' "$FIXTURE_USER"\n')
    identity_stub.chmod(0o755)
    sudo_stub = tmp_path / 'sudo-fixture'
    control = tmp_path / 'helper-control.json'
    control.write_text('{}')
    sudo_stub.write_text('#!' + sys.executable + '\nimport json, os, sys\n'
        'from pathlib import Path\n'
        'sys.stdin.read()\n'
        'control=json.loads(Path(' + repr(str(control)) + ').read_text())\n'
        'print("FIXTURE_CALL=" + json.dumps({"kind":"lifecycle","args":sys.argv[1:],"slot":os.environ.get("RELAY_EXECUTION_SLOT")}))\n'
        'request=sys.argv[-1]\n'
        'if control.get("receipt",True):\n'
        ' if request.startswith("diagnose:"):print(\'RELAY_NATIVE_DIAGNOSIS={"runtime":"native","revision":"' + HEAD + '"}\')\n'
        ' elif request.startswith(("git-result-v1:","git-available-v1:")):print(control["terminal"])\n'
        ' else:print("RELAY_OWNER_LIFECYCLE_RESULT=VERIFIED;requested=' + HEAD + ';installed=' + HEAD + '")\n'
        'sys.exit(control.get("exit",0))\n')
    sudo_stub.chmod(0o755)

    def execute(selected, runner, user, **overrides):
        control.write_text(json.dumps({'exit': int(overrides.pop('FIXTURE_EXIT', 0)),
                                       'receipt': overrides.pop('FIXTURE_RECEIPT', True)}))
        # Execute the entire rendered Bash guard and its real JS transport.
        # Redirect fixed installed paths/executables only; sudo is never run.
        code = (selected['run'].replace('/opt/codex-relay', str(install))
                .replace('/usr/bin/id', str(identity_stub))
                .replace('/usr/bin/sudo', str(sudo_stub))
                .replace('/usr/bin/node', NODE))
        environment = {key: value for key, value in selected['env'].items() if '${{' not in value}
        environment.update(RUNNER_NAME=runner, FIXTURE_USER=user, GITHUB_SHA=CONSUMER_HEAD,
                           GITHUB_REPOSITORY='example-org/private-config', GITHUB_RUN_ATTEMPT='2',
                           GITHUB_TOKEN='', RELAY_LIFECYCLE_ACTION='apply',
                           RECOVERY_OPERATION='inspect', RECOVERY_RUN_ID='99',
                           RECOVERY_ATTEMPT_ID='run-99', RECOVERY_AUTHORIZATION_ID='', RECOVERY_HEAD='')
        environment.update(overrides)
        control.write_text(json.dumps({**json.loads(control.read_text()), 'terminal': git_terminal(
            action=environment['RELAY_LIFECYCLE_ACTION'], product=HEAD, config=CONSUMER_HEAD,
            repository=environment['GITHUB_REPOSITORY'], run=int(environment.get('GITHUB_RUN_ID', '31')))}))
        return subprocess.run(['bash', '--noprofile', '--norc', '-euo', 'pipefail', '-c', code],
                              env={**os.environ, **environment}, text=True, capture_output=True,
                              timeout=20)

    return execute, compatibility












def test_all_six_general_members_execute_native_apply_and_recover_transport(installed_runtime):
    execute, _ = installed_runtime
    value = pool_configuration(repositories=['example-org/relay', 'example-org/second'], installed=True)
    selected = step(workflows(value)[workflow_projection.PRODUCTION])
    for member in value['consumer']['executionSlots'][:6]:
        for action in ['apply', 'recover']:
            result = execute(selected, member['runnerName'], member['runnerUser'], RELAY_LIFECYCLE_ACTION=action)
            assert result.returncode == 0, result.stderr
            assert calls(result) == [{'kind': 'lifecycle', 'slot': None, 'args': [
                '-n', '/usr/local/sbin/codex-relay-owner-lifecycle', action + ':' + HEAD + ':' + CONSUMER_HEAD]}]


def test_private_git_actions_use_primary_and_keep_explicit_original_recover(installed_runtime):
    execute, _ = installed_runtime
    value = private_git_configuration()
    workflow = yaml.safe_load(workflow_projection.render_deployment(
        value, HEAD, ROOT)[workflow_projection.PRODUCTION])
    assert workflow[True]['workflow_dispatch']['inputs']['action']['options'] == ['apply', 'recover', 'diagnose']
    selected = step(workflow)
    selector = workflow['jobs']['lifecycle']['runs-on']
    selectors = json.loads(selector.split("fromJSON('", 1)[1].split("')", 1)[0])
    assert selectors['ordinary'] == selectors['recover'] == {
        'group': value['environment']['generalRunner']['group'], 'labels': [
        'self-hosted', 'Linux', 'X64', config.general_pool_label(value),
        config.execution_slot_label(value, value['consumer']['executionSlots'][0])]}
    for member in value['consumer']['executionSlots'][:6]:
        for action in ['apply', 'recover']:
            result = execute(selected, member['runnerName'], member['runnerUser'],
                             GITHUB_RUN_ID='31', RELAY_LIFECYCLE_ACTION=action,
                             RELAY_GIT_TOKEN='synthetic-private-workflow-token')
            if member['id'] != 'primary':
                assert result.returncode != 0 and calls(result) == []
                assert ('RELAY_RECOVERY_PRIMARY_TRANSPORT_REQUIRED' if action == 'recover'
                        else 'RELAY_AVAILABLE_APPLY_HELPER_UPGRADE_REQUIRED') in result.stderr
                continue
            assert result.returncode == 0, result.stderr
            assert calls(result) == [{'kind': 'lifecycle', 'slot': None, 'args': [
                '-n', '/usr/local/sbin/codex-relay-owner-lifecycle',
                ('git-available-v1:' if action == 'apply' else 'git-result-v1:')
                + action + ':' + HEAD + ':' + CONSUMER_HEAD + ':31:2']}]
            assert 'synthetic-private-workflow-token' not in result.stdout + result.stderr


@pytest.mark.parametrize('capacity', [1, 4, 6, 32])
def test_opt_in_reservation_keeps_only_recover_holders_and_apply_on_primary(capacity):
    value = private_git_configuration(capacity, reservation=True)
    workflow = yaml.safe_load(workflow_projection.render_deployment(value, HEAD, ROOT)[workflow_projection.PRODUCTION])
    jobs = workflow['jobs']
    assert set(jobs) == ({'lifecycle', 'reserve'} if capacity > 1 else {'lifecycle'})
    selector = jobs['lifecycle']['runs-on']
    specification = json.loads(selector.split("fromJSON('", 1)[1].split("')", 1)[0])
    slots = value['consumer']['executionSlots'][:capacity]
    assert specification['apply'] == specification['recover']
    shared_labels = ['self-hosted', 'Linux', 'X64', config.general_pool_label(value)]
    assert specification['apply']['labels'] == [*shared_labels, config.execution_slot_label(value, slots[0])]
    assert specification['ordinary'] == specification['apply']
    assert "inputs.action == 'apply' && 'apply' || inputs.action == 'recover' && 'recover' || 'ordinary'" in selector
    if capacity > 1:
        reserve = jobs['reserve']
        assert reserve['name'] == 'Reserve General runner ${{ matrix.slot }}'
        assert "inputs.action == 'recover'" in reserve['if']
        assert "inputs.action == 'apply'" not in reserve['if']
        assert reserve['strategy']['fail-fast'] is False and reserve['permissions'] == {'actions': 'read'}
        assert reserve['timeout-minutes'] == 245
        assert reserve['runs-on'] == '${{ fromJSON(matrix.runs_on) }}'
        assert [member['slot'] for member in reserve['strategy']['matrix']['include']] == [slot['id'] for slot in slots[1:]]
        for member, slot in zip(reserve['strategy']['matrix']['include'], slots[1:]):
            assert json.loads(member['runs_on']) == {**specification['ordinary'], 'labels': [
                *shared_labels, config.execution_slot_label(value, slot)]}
        assert reserve['steps'][0]['env']['RELAY_HOLDER_SLOT'] == '${{ matrix.slot }}'
    assert workflows(value) == workflows(private_git_configuration(capacity))


@pytest.mark.skipif(not NODE, reason='Node required to evaluate generated job conditions')
def test_fresh_recover_schedules_six_bound_members_only_for_authorized_dispatch():
    value = private_git_configuration(6, reservation=True)
    workflow = yaml.safe_load(workflow_projection.render_deployment(value, HEAD, ROOT)[workflow_projection.PRODUCTION])
    script = r'''
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
const { workflow, owner, repository } = JSON.parse(readFileSync(0, 'utf8'));
const evaluate = (source, github, inputs) => Function('github', 'inputs', 'fromJSON',
  `return (${source.trim().slice(3, -2)});`)(github, inputs, JSON.parse);
const github = { repository, event_name: 'workflow_dispatch', actor: owner, triggering_actor: owner,
  ref: 'refs/heads/main', run_id: 731, run_attempt: 2 };
for (const action of ['apply', 'recover']) {
  const inputs = {action};
  for (const name of ['lifecycle', 'reserve']) {
    assert.equal(evaluate(workflow.jobs[name].if, github, inputs), name === 'lifecycle' || action === 'recover', `${name}:${action}`);
    for (const changed of [{repository:'foreign/config'}, {event_name:'push'},
      {event_name:'pull_request'}, {event_name:'pull_request_target'}, {actor:'foreign'},
      {triggering_actor:'foreign'}, {ref:'refs/heads/candidate'}, {ref:'refs/tags/main'}]) {
      assert.equal(evaluate(workflow.jobs[name].if, {...github, ...changed}, inputs), false,
        `${name}:${action}:${JSON.stringify(changed)}`);
    }
  }
}
for (const action of ['diagnose', 'stop', 'resume', '', undefined]) {
  assert.equal(evaluate(workflow.jobs.reserve.if, github, {action}), false);
}
const primary = evaluate(workflow.jobs.lifecycle['runs-on'], github, {action:'recover'});
assert.deepEqual(primary, evaluate(workflow.jobs.lifecycle['runs-on'], github, {action:'apply'}));
assert.equal(workflow.jobs.reserve.needs, undefined);
const members = workflow.jobs.reserve.strategy.matrix.include;
assert.equal(members.length, 5);
assert.equal(new Set([JSON.stringify(primary), ...members.map(row => row.runs_on)]).size, 6);
'''
    result = subprocess.run([NODE, '--input-type=module', '-e', script], text=True, capture_output=True,
                            input=json.dumps({'workflow': workflow, 'owner': value['consumer']['owner'],
                                              'repository': value['environment']['localApply']['repository']}))
    assert result.returncode == 0, result.stderr


def test_opt_in_projection_requires_selected_source_capability(tmp_path):
    source = tmp_path / 'deploy'
    (source / 'workflows').mkdir(parents=True)
    shutil.copyfile(ROOT / 'deploy/workflows/contract.json', source / 'workflows/contract.json')
    (source / 'installation-contract.json').write_text(json.dumps({
        'schemaVersion': 1, 'epoch': 1, 'capabilities': ['git-desired-v1']}))
    with pytest.raises(ValueError, match='deployment-pool-reservation-capability'):
        workflow_projection.render_deployment(private_git_configuration(2, reservation=True), HEAD, tmp_path)


@pytest.mark.parametrize('action', ['apply', 'recover'])
def test_opt_in_apply_and_recover_check_primary_and_installed_capability_before_sudo(installed_runtime, action):
    execute, workflow_contract = installed_runtime
    value = private_git_configuration(6, reservation=True)
    workflow = yaml.safe_load(workflow_projection.render_deployment(value, HEAD, ROOT)[workflow_projection.PRODUCTION])
    selected, = workflow['jobs']['lifecycle']['steps']
    members = value['consumer']['executionSlots'][:6]
    installation = workflow_contract.parent.parent / 'installation-contract.json'
    for mode in ['none', 'reservation-only', 'ordinary']:
        capabilities = ['git-desired-v1'] + (['managed-pool-reservation-v1'] if mode != 'none' else [])
        if mode == 'ordinary':capabilities.append('native-available-apply-v1')
        installation.write_text(json.dumps({'schemaVersion': 1, 'capabilities': capabilities}))
        for member in members:
            result = execute(selected, member['runnerName'], member['runnerUser'], GITHUB_RUN_ID='731',
                             GITHUB_RUN_ATTEMPT='2', RELAY_LIFECYCLE_ACTION=action,
                             RELAY_GIT_TOKEN='synthetic-fresh-workflow-token')
            if mode != 'none' and (action == 'recover' or mode == 'ordinary') and member['id'] == 'primary':
                assert result.returncode == 0, result.stderr
                assert calls(result) == [{'kind': 'lifecycle', 'slot': None, 'args': [
                    '-n', '/usr/local/sbin/codex-relay-owner-lifecycle',
                    ('git-available-v1:' if action == 'apply' else 'git-result-v1:')
                    + action + ':' + HEAD + ':' + CONSUMER_HEAD + ':731:2']}]
            else:
                assert result.returncode != 0 and calls(result) == []
                expected = ('RELAY_RECOVERY_PRIMARY_TRANSPORT_REQUIRED' if action == 'recover' and member['id'] != 'primary'
                            else 'RELAY_AVAILABLE_APPLY_HELPER_UPGRADE_REQUIRED' if mode == 'reservation-only' and member['id'] == 'primary'
                            else 'RELAY_POOL_RESERVATION_RUNTIME_UNQUALIFIED')
                assert expected in result.stderr
            assert 'synthetic-fresh-workflow-token' not in result.stdout + result.stderr
        for invalid in ['stop', 'resume']:
            secondary = members[1]
            result = execute(selected, secondary['runnerName'], secondary['runnerUser'], GITHUB_RUN_ID='731',
                             RELAY_LIFECYCLE_ACTION=invalid)
            assert result.returncode != 0 and calls(result) == [], result.stderr


@pytest.mark.parametrize('action', ['apply', 'recover'])
@pytest.mark.parametrize('fault', ['missing-file', 'invalid-json', 'schema', 'capabilities'])
def test_fresh_reservation_never_calls_helper_with_missing_or_invalid_runtime_contract(installed_runtime, action, fault):
    execute, workflow_contract = installed_runtime
    value = private_git_configuration(6, reservation=True)
    workflow = yaml.safe_load(workflow_projection.render_deployment(value, HEAD, ROOT)[workflow_projection.PRODUCTION])
    selected, = workflow['jobs']['lifecycle']['steps']
    installation = workflow_contract.parent.parent / 'installation-contract.json'
    if fault == 'missing-file':
        installation.unlink()
    else:
        invalid = ('{' if fault == 'invalid-json' else json.dumps({'schemaVersion': 2 if fault == 'schema' else 1,
            'capabilities': 'managed-pool-reservation-v1' if fault == 'capabilities' else ['managed-pool-reservation-v1']}))
        installation.write_text(invalid)
    member = value['consumer']['executionSlots'][0]
    result = execute(selected, member['runnerName'], member['runnerUser'], GITHUB_RUN_ID='731',
                     GITHUB_RUN_ATTEMPT='2', RELAY_LIFECYCLE_ACTION=action)
    assert result.returncode != 0 and calls(result) == [], result.stdout + result.stderr


@pytest.mark.parametrize('action', ['apply', 'recover'])
def test_fresh_reservation_rejects_foreign_runner_or_user_before_transport(installed_runtime, action):
    execute, workflow_contract = installed_runtime
    value = private_git_configuration(6, reservation=True)
    workflow = yaml.safe_load(workflow_projection.render_deployment(value, HEAD, ROOT)[workflow_projection.PRODUCTION])
    selected, = workflow['jobs']['lifecycle']['steps']
    (workflow_contract.parent.parent / 'installation-contract.json').write_text(json.dumps({
        'schemaVersion': 1, 'capabilities': ['managed-pool-reservation-v1']}))
    primary = value['consumer']['executionSlots'][0]
    for runner, user in [('foreign-runner', primary['runnerUser']), (primary['runnerName'], 'foreign-user'),
                         (value['environment']['runner']['name'], value['environment']['runner']['user'])]:
        result = execute(selected, runner, user, GITHUB_RUN_ID='731', GITHUB_RUN_ATTEMPT='2',
                         RELAY_LIFECYCLE_ACTION=action)
        assert result.returncode != 0 and calls(result) == []
        assert 'RELAY_RUNNER_SLOT_IDENTITY_MISMATCH' in result.stderr


@pytest.mark.parametrize('action', ['apply', 'recover'])
@pytest.mark.parametrize('conclusion', ['success', 'failure', 'cancelled'])
def test_all_five_holders_wait_for_terminal_lifecycle_in_the_fresh_attempt(installed_runtime, action, conclusion):
    execute, _ = installed_runtime
    value = private_git_configuration(6, reservation=True)
    workflow = yaml.safe_load(workflow_projection.render_deployment(value, HEAD, ROOT)[workflow_projection.PRODUCTION])
    selected, = workflow['jobs']['reserve']['steps']
    members = value['consumer']['executionSlots'][1:6]
    assert 'exec /usr/bin/node --input-type=module' in selected['run']
    assert '/usr/bin/sudo' not in selected['run']
    fixture = '''
const delay = async () => {};
let reads = 0;
globalThis.fetch = async (url, options) => {
  if (url !== 'https://api.github.com/repos/example-org/private-config/actions/runs/731/attempts/2/jobs?per_page=100' ||
      options.headers.authorization !== 'Bearer synthetic-reservation-read-token' || options.redirect !== 'error') {
    process.exit(3);
  }
  reads += 1;
  console.log('FIXTURE_HOLDER_READ=' + reads);
  const lifecycle = { name: 'lifecycle', run_id: reads === 2 ? 730 : 731,
    status: reads === 3 ? 'in_progress' : 'completed', conclusion: reads === 3 ? null : '@@CONCLUSION@@' };
  return { ok: reads !== 1, json: async () => ({ total_count: 1, jobs: [lifecycle] }) };
};
'''.strip().replace('@@CONCLUSION@@', conclusion)
    selected['run'] = selected['run'].replace("import { setTimeout as delay } from 'node:timers/promises';", fixture)
    environment = {'GITHUB_JOB': 'reserve', 'GITHUB_REPOSITORY': 'example-org/private-config',
                   'GITHUB_RUN_ID': '731', 'GITHUB_RUN_ATTEMPT': '2', 'RELAY_LIFECYCLE_ACTION': action,
                   'RELAY_HOLDER_TOKEN': 'synthetic-reservation-read-token',
                   'GITHUB_WORKFLOW_REF': 'example-org/private-config/' + workflow_projection.PRODUCTION + '@refs/heads/main'}
    for member in members:
        result = execute(selected, member['runnerName'], member['runnerUser'],
                         **{**environment, 'RELAY_HOLDER_SLOT': member['id']})
        assert result.returncode == 0, result.stderr
        assert 'FIXTURE_HOLDER_READ=4\nRELAY_POOL_RESERVATION=lifecycle-terminal' in result.stdout
        assert 'synthetic-reservation-read-token' not in result.stdout + result.stderr
    member = members[0]
    result = execute(selected, member['runnerName'], member['runnerUser'], **{**environment, 'RELAY_HOLDER_SLOT': members[1]['id']})
    assert result.returncode != 0 and 'FIXTURE_HOLDER_READ=' not in result.stdout
    result = execute(selected, member['runnerName'], member['runnerUser'],
                     **{**environment, 'RELAY_HOLDER_SLOT': member['id'], 'GITHUB_JOB': 'route'})
    assert result.returncode != 0 and 'RELAY_POOL_RESERVATION_IDENTITY_INVALID' in result.stderr




def test_pool_guards_reject_foreign_runner_and_wrong_user_before_transport(installed_runtime):
    execute, _ = installed_runtime
    value = pool_configuration(repositories=['example-org/relay', 'example-org/second'], installed=True)
    general = value['environment']['generalRunner']
    production = value['environment']['runner']
    for workflow in workflows(value).values():
        selected = step(workflow)
        for runner, user in [('foreign-runner', general['user']),
                             (general['name'] + '-33', general['user']),
                             (general['name'], 'foreign-user'),
                             (general['name'] + '-2', value['consumer']['runtimeUser']),
                             (production['name'], production['user'])]:
            result = execute(selected, runner, user)
            assert result.returncode != 0
            assert 'RELAY_RUNNER_SLOT_IDENTITY_MISMATCH' in result.stderr
            assert not calls(result)
            assert 'installedRelayHead' not in result.stdout


def test_native_lifecycle_rejects_stale_installed_contract(installed_runtime):
    execute, compatibility = installed_runtime
    value = pool_configuration(repositories=['example-org/relay', 'example-org/second'], installed=True)
    member = value['consumer']['executionSlots'][1]
    compatibility.write_text(json.dumps({'workflowContract': 'relay-workflows-v3'}))
    for workflow in workflows(value).values():
        result = execute(step(workflow), member['runnerName'], member['runnerUser'])
        assert result.returncode != 0
        expected = ('INSTALLED_RELAY_IDENTITY_MISMATCH' if 'lifecycle' in workflow['jobs']
                    else 'RELAY_REPOSITORY_INTEGRATION_OUTDATED')
        assert expected in result.stderr
        assert not calls(result)

@pytest.mark.parametrize('installed', [False, True])
@pytest.mark.parametrize('failure', [{'FIXTURE_RECEIPT': False}, {'FIXTURE_EXIT': 7}])
def test_rendered_native_transport_requires_receipt_and_successful_helper_exit(installed_runtime, installed, failure):
    execute, _ = installed_runtime
    value = pool_configuration(installed=True) if installed else private_git_configuration()
    workflow = (workflows(value)[workflow_projection.PRODUCTION] if installed else
                yaml.safe_load(workflow_projection.render_deployment(value, HEAD, ROOT)[workflow_projection.PRODUCTION]))
    member = value['consumer']['executionSlots'][0]
    result = execute(step(workflow), member['runnerName'], member['runnerUser'],
                     GITHUB_RUN_ID='31', RELAY_GIT_TOKEN='synthetic-private-workflow-token', **failure)
    assert result.returncode != 0
    assert len(calls(result)) == 1
    assert 'synthetic-private-workflow-token' not in result.stdout + result.stderr
