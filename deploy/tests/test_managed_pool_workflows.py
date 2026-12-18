"""Source-only managed workflow guards and installed-runtime transports.

Synthetic installed state does not qualify an installed pool or concurrency.
"""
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

HEAD = 'a' * 40
CONSUMER_HEAD = 'c' * 40
NODE = shutil.which('node')


def normalized(value):
    # Use the public file-loading boundary: pool slots and the v4 contract must
    # come from actual configuration normalization, never a raw singleton dict.
    with tempfile.TemporaryDirectory(prefix='relay-workflow-config-') as temporary:
        path = Path(temporary) / 'deploy.json'
        path.write_text(json.dumps(value))
        return config.load(path, ROOT)


def pool_configuration(capacity=6, repositories=None, installed=False):
    value = json.loads((ROOT / 'deploy/example.json').read_text())
    value['consumer']['generalRunnerPool'] = {'desiredCapacity': capacity}
    value['environment']['instance'] = {'reviewerPort': 18787, 'publicationEnabled': False}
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
    (release / 'bin/relay-routing.mjs').write_text(
        'export async function main() {\n'
        'console.log("FIXTURE_CALL=" + JSON.stringify({kind: "routing",\n'
        'repository: process.env.RELAY_REPOSITORY, slot: process.env.RELAY_EXECUTION_SLOT})); }\n'
        'export async function reportRoutingResult(run) { await run(); return 0; }\n')
    (release / 'bin/relay-publication-recovery.mjs').write_text(
        'import { readFileSync } from "node:fs";\n'
        'console.log("FIXTURE_CALL=" + JSON.stringify({kind: "recovery",\n'
        'repository: process.env.RELAY_REPOSITORY, slot: process.env.RELAY_EXECUTION_SLOT,\n'
        'request: JSON.parse(readFileSync(0, "utf8"))}));\n')
    identity_stub = tmp_path / 'id-fixture'
    identity_stub.write_text('#!' + sys.executable + '\nimport os\nprint(os.environ["FIXTURE_USER"])\n')
    identity_stub.chmod(0o755)
    sudo_stub = tmp_path / 'sudo-fixture'
    sudo_stub.write_text('#!' + sys.executable + '\nimport json, os, sys\n'
                         'print("FIXTURE_CALL=" + json.dumps({"kind": "lifecycle",\n'
                         '"args": sys.argv[1:], "slot": os.environ.get("RELAY_EXECUTION_SLOT")}))\n'
                         'sys.exit(int(os.environ.get("FIXTURE_EXIT", "0")))\n')
    sudo_stub.chmod(0o755)

    def execute(selected, runner, user, **overrides):
        # Execute the entire rendered Bash guard and its real JS transport.
        # Redirect fixed installed paths/executables only; sudo is never run.
        code = (selected['run'].replace('/opt/codex-relay', str(install))
                .replace('/usr/bin/id', str(identity_stub))
                .replace('/usr/bin/sudo', str(sudo_stub))
                .replace('/usr/bin/node', NODE))
        environment = {key: value for key, value in selected['env'].items() if '${{' not in value}
        environment.update(RUNNER_NAME=runner, FIXTURE_USER=user, GITHUB_SHA=CONSUMER_HEAD,
                           GITHUB_TOKEN='', RELAY_LIFECYCLE_ACTION='apply',
                           RECOVERY_OPERATION='inspect', RECOVERY_RUN_ID='99',
                           RECOVERY_ATTEMPT_ID='run-99', RECOVERY_AUTHORIZATION_ID='', RECOVERY_HEAD='')
        environment.update(overrides)
        return subprocess.run(['bash', '--noprofile', '--norc', '-euo', 'pipefail', '-c', code],
                              env={**os.environ, **environment}, text=True, capture_output=True,
                              timeout=20)

    return execute, compatibility


def test_managed_recovery_uses_active_pool_and_original_claim_without_slot_input():
    value = pool_configuration()
    result = workflows(value)
    route = result[value['consumer']['routingWorkflow']]
    recovery = result[value['consumer']['recoveryWorkflow']]
    assert route['jobs']['route']['runs-on'] == recovery['jobs']['recover']['runs-on']
    assert 'execution_slot' not in recovery[True]['workflow_dispatch']['inputs']
    assert 'RECOVERY_SLOT' not in recovery['jobs']['recover']['steps'][0]['env']
    assert route['concurrency']['queue'] == recovery['concurrency']['queue'] == 'max'
    assert route['concurrency']['cancel-in-progress'] is False
    assert recovery['concurrency']['cancel-in-progress'] is False
    assert 'inputs.run_id' in recovery['concurrency']['group']
    assert recovery['jobs']['recover']['steps'][0]['env']['EXPECTED_WORKFLOW_CONTRACT'] == 'relay-workflows-v4'


@pytest.mark.parametrize('capacity', [1, 6])
def test_routing_projects_maximum_self_hosted_job_duration_without_a_step_timeout(capacity):
    value = pool_configuration(capacity)
    route = workflows(value)[value['consumer']['routingWorkflow']]
    job = route['jobs']['route']
    assert job['timeout-minutes'] == 7200
    assert all('timeout-minutes' not in selected for selected in job['steps'])
    assert route['concurrency']['cancel-in-progress'] is False


def test_repositories_and_runtime_users_share_one_physical_pool_selector():
    first = pool_configuration(1)
    second = pool_configuration(15)
    second['consumer']['repository'] = 'example-org/another-project'
    second['consumer']['runtimeUser'] = 'another-codex-user'
    for slot in second['consumer']['executionSlots']:
        slot['runtimeUser'] = second['consumer']['runtimeUser']
    one = workflows(first)[first['consumer']['routingWorkflow']]['jobs']['route']
    two = workflows(second)[second['consumer']['routingWorkflow']]['jobs']['route']
    assert one['runs-on'] == two['runs-on']
    assert one['runs-on']['labels'] == [
        'self-hosted', 'Linux', 'X64', config.general_pool_label(first)]
    assert first['environment']['runner']['labels'][0] not in one['runs-on']['labels']
    assert first['environment']['runner']['group'] != one['runs-on']['group']
    assert first['consumer']['executionSlots'] == pool_configuration(32)['consumer']['executionSlots']
    assert one['steps'][0]['env']['RELAY_CONSUMER_CONFIG'] == '/etc/codex-relay/consumer.json'
    assert "github.repository == 'example-org/another-project'" in two['if']


def test_six_member_plural_self_consumer_projects_one_v4_general_pool_and_anchor_lifecycle():
    repositories = ['example-org/relay', 'example-org/second', 'example-org/inactive']
    value = pool_configuration(repositories=repositories, installed=True)
    assert value['consumer']['generalRunnerPool']['desiredCapacity'] == 6
    # Normalized stable routes outlive physical capacity changes.
    slots = value['consumer']['executionSlots']
    assert len(slots) == 32
    assert [slot['runnerName'] for slot in slots[:6]] == [
        'relay-general', *['relay-general-' + str(number) for number in range(2, 7)]]
    expected = {'group': 'sample-general-pool', 'labels': [
        'self-hosted', 'Linux', 'X64', config.general_pool_label(value)]}
    for repository in repositories:
        projected = workflows(value, repository)
        assert (workflow_projection.PRODUCTION in projected) == (repository == repositories[0])
        route = projected[value['consumer']['routingWorkflow']]
        recovery = projected[value['consumer']['recoveryWorkflow']]
        assert set(route[True]) == {'issues', 'pull_request_target', 'workflow_dispatch'}
        assert set(recovery[True]) == {'workflow_dispatch'}
        assert 'execution_slot' not in recovery[True]['workflow_dispatch']['inputs']
        guard = step(route)['run'].split('\nexec /usr/bin/node', 1)[0]
        assert guard.startswith('case "$RUNNER_NAME:$(/usr/bin/id -un)" in\n')
        assert 'pool-32' in guard
        for name, workflow in projected.items():
            job, = workflow['jobs'].values()
            selected = step(workflow)
            assert job['runs-on'] == expected
            assert value['environment']['runner']['group'] != job['runs-on']['group']
            assert value['environment']['runner']['labels'][0] not in job['runs-on']['labels']
            assert selected['env']['EXPECTED_WORKFLOW_CONTRACT'] == 'relay-workflows-v4'
            if name == workflow_projection.PRODUCTION:
                assert selected['run'].startswith('trap ')
                assert guard + '\n' in selected['run']
            else:
                assert selected['run'].startswith(guard + '\n')
            assert '${{' not in selected['run']
            assert "github.repository == '" + repository + "'" in job['if']
            if name != workflow_projection.PRODUCTION:
                assert selected['env']['RELAY_REPOSITORY'] == repository
        assert 'RECOVERY_SLOT' not in step(recovery)['env']
        assert 'RECOVERY_SLOT' not in step(recovery)['run']


@pytest.mark.skipif(not NODE, reason='Node is required to evaluate native workflow conditions')
def test_plural_pool_conditions_preserve_owner_ref_event_and_fork_boundaries():
    repositories = ['example-org/relay', 'example-org/second']
    value = pool_configuration(repositories=repositories, installed=True)
    projected = []
    for repository in repositories:
        for name, workflow in workflows(value, repository).items():
            job, = workflow['jobs'].values()
            if name == value['consumer']['routingWorkflow']:
                assert workflow[True]['workflow_dispatch']['inputs']['route']['options'] == ['manual', 'app-server', 'app-server-privileged']
            projected.append({'repository': repository, 'condition': job['if'],
                              'lifecycle': name == workflow_projection.PRODUCTION,
                              'routing': name == value['consumer']['routingWorkflow']})
    code = r'''
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
for (const item of JSON.parse(readFileSync(0, 'utf8'))) {
  const source = item.condition.trim().slice(3, -2);
  const condition = Function('github', 'inputs', `return (${source});`);
  const evaluate = (github, route = 'app-server') => condition(github, {route});
  const base = {repository: item.repository, actor: 'example-owner', triggering_actor: 'example-owner',
    ref: 'refs/heads/main', event_name: 'workflow_dispatch', event: {}};
  assert.equal(evaluate(base), true);
  for (const change of [{repository: 'foreign/repo'},
    {repository: item.repository === 'example-org/relay' ? 'example-org/second' : 'example-org/relay'},
    {actor: 'other'}, {triggering_actor: 'other'}, {ref: 'refs/heads/candidate'}, {ref: 'refs/tags/main'}]) {
    assert.equal(evaluate({...base, ...change}), false);
  }
  if (item.lifecycle) {
    for (const event_name of ['issues', 'pull_request', 'pull_request_target', 'push']) {
      assert.equal(evaluate({...base, event_name}), false);
    }
  }
  if (item.routing) {
    assert.equal(evaluate(base, 'auto'), false);
    assert.equal(evaluate(base, 'manual'), true);
    for (const name of ['codex-ready-app-server', 'codex-ready-manual']) {
      const labeled = {...base, event_name: 'pull_request_target', event: {
        action: 'labeled', label: {name}, pull_request: {head: {repo: {full_name: item.repository}}}}};
      assert.equal(evaluate(labeled), true);
      for (const rejected of ['codex-ready-auto', 'step-3']) {
        assert.equal(evaluate({...labeled, event: {...labeled.event, label: {name: rejected}}}), false);
      }
      assert.equal(evaluate({...labeled, event: {...labeled.event, action: 'unlabeled'}}), false);
      assert.equal(evaluate({...labeled, event: {...labeled.event,
        pull_request: {head: {repo: {full_name: 'foreign/fork'}}}}}), false);
    }
  }
}
'''
    checked = subprocess.run([NODE, '--input-type=module', '-e', code], input=json.dumps(projected),
                             text=True, capture_output=True, timeout=20)
    assert checked.returncode == 0, checked.stderr


def test_all_six_general_members_execute_apply_stop_resume_transport(installed_runtime):
    execute, _ = installed_runtime
    value = pool_configuration(repositories=['example-org/relay', 'example-org/second'], installed=True)
    selected = step(workflows(value)[workflow_projection.PRODUCTION])
    for member in value['consumer']['executionSlots'][:6]:
        for action in ['apply', 'stop', 'resume']:
            result = execute(selected, member['runnerName'], member['runnerUser'], RELAY_LIFECYCLE_ACTION=action)
            assert result.returncode == 0, result.stderr
            assert calls(result) == [{'kind': 'lifecycle', 'slot': member['id'], 'args': [
                '-n', '/usr/local/sbin/codex-relay-owner-lifecycle', action + ':' + HEAD + ':' + CONSUMER_HEAD]}]


def test_private_git_actions_include_explicit_recover_through_each_existing_member(installed_runtime):
    execute, _ = installed_runtime
    value = private_git_configuration()
    workflow = yaml.safe_load(workflow_projection.render_deployment(
        value, HEAD, ROOT, component_aware=True)[workflow_projection.PRODUCTION])
    assert workflow[True]['workflow_dispatch']['inputs']['action']['options'] == ['apply', 'stop', 'resume', 'recover', 'diagnose']
    selected = step(workflow)
    selector = workflow['jobs']['lifecycle']['runs-on']
    selectors = json.loads(selector.split("fromJSON('", 1)[1].split("')", 1)[0])
    assert selectors['ordinary'] == {'group': value['environment']['generalRunner']['group'], 'labels': [
        'self-hosted', 'Linux', 'X64', config.general_pool_label(value)]}
    assert selectors['recover'] == {**selectors['ordinary'], 'labels': [
        *selectors['ordinary']['labels'], config.execution_slot_label(value, value['consumer']['executionSlots'][0])]}
    for member in value['consumer']['executionSlots'][:6]:
        for action in ['apply', 'stop', 'resume', 'recover']:
            result = execute(selected, member['runnerName'], member['runnerUser'],
                             GITHUB_RUN_ID='31', RELAY_LIFECYCLE_ACTION=action,
                             RELAY_GIT_TOKEN='synthetic-private-workflow-token')
            if action == 'recover' and member['id'] != 'primary':
                assert result.returncode != 0 and calls(result) == []
                assert 'RELAY_RECOVERY_PRIMARY_TRANSPORT_REQUIRED' in result.stderr
                continue
            assert result.returncode == 0, result.stderr
            assert calls(result) == [{'kind': 'lifecycle', 'slot': None, 'args': [
                '-n', '/usr/local/sbin/codex-relay-owner-lifecycle',
                'git:' + action + ':' + HEAD + ':' + CONSUMER_HEAD + ':31']}]
            assert 'synthetic-private-workflow-token' not in result.stdout + result.stderr


@pytest.mark.parametrize('capacity', [1, 4, 32])
def test_opt_in_reservation_projects_only_the_apply_members(capacity):
    value = private_git_configuration(capacity, reservation=True)
    workflow = yaml.safe_load(workflow_projection.render_deployment(value, HEAD, ROOT)[workflow_projection.PRODUCTION])
    jobs = workflow['jobs']
    assert set(jobs) == ({'lifecycle', 'reserve'} if capacity > 1 else {'lifecycle'})
    selector = jobs['lifecycle']['runs-on']
    specification = json.loads(selector.split("fromJSON('", 1)[1].split("')", 1)[0])
    slots = value['consumer']['executionSlots'][:capacity]
    assert specification['apply'] == specification['recover']
    assert specification['apply']['labels'] == [*specification['ordinary']['labels'],
                                               config.execution_slot_label(value, slots[0])]
    assert "inputs.action == 'apply' && 'apply' || inputs.action == 'recover' && 'recover' || 'ordinary'" in selector
    if capacity > 1:
        reserve = jobs['reserve']
        assert reserve['name'] == 'Reserve General runner ${{ matrix.slot }}'
        assert "inputs.action == 'apply'" in reserve['if'] and jobs['lifecycle']['if'].endswith("github.ref == 'refs/heads/main' }}")
        assert reserve['strategy']['fail-fast'] is False and reserve['permissions'] == {'actions': 'read'}
        assert reserve['timeout-minutes'] == 245
        assert reserve['runs-on'] == '${{ fromJSON(matrix.runs_on) }}'
        assert [member['slot'] for member in reserve['strategy']['matrix']['include']] == [slot['id'] for slot in slots[1:]]
        for member, slot in zip(reserve['strategy']['matrix']['include'], slots[1:]):
            assert json.loads(member['runs_on']) == {**specification['ordinary'], 'labels': [
                *specification['ordinary']['labels'], config.execution_slot_label(value, slot)]}
        assert reserve['steps'][0]['env']['RELAY_HOLDER_SLOT'] == '${{ matrix.slot }}'
    assert workflows(value) == workflows(private_git_configuration(capacity))


def test_opt_in_projection_requires_selected_source_capability(tmp_path):
    source = tmp_path / 'deploy'
    (source / 'workflows').mkdir(parents=True)
    shutil.copyfile(ROOT / 'deploy/workflows/contract.json', source / 'workflows/contract.json')
    (source / 'installation-contract.json').write_text(json.dumps({
        'schemaVersion': 1, 'epoch': 1, 'capabilities': ['git-desired-v1']}))
    with pytest.raises(ValueError, match='deployment-pool-reservation-capability'):
        workflow_projection.render_deployment(private_git_configuration(2, reservation=True), HEAD, tmp_path)


def test_opt_in_apply_checks_primary_and_installed_capability_before_sudo(installed_runtime):
    execute, workflow_contract = installed_runtime
    value = private_git_configuration(2, reservation=True)
    workflow = yaml.safe_load(workflow_projection.render_deployment(value, HEAD, ROOT)[workflow_projection.PRODUCTION])
    selected, = workflow['jobs']['lifecycle']['steps']
    primary, secondary = value['consumer']['executionSlots'][:2]
    installation = workflow_contract.parent.parent / 'installation-contract.json'
    for capable in [False, True]:
        capabilities = ['git-desired-v1'] + (['managed-pool-reservation-v1'] if capable else [])
        installation.write_text(json.dumps({'schemaVersion': 1, 'capabilities': capabilities}))
        for member in [primary, secondary]:
            result = execute(selected, member['runnerName'], member['runnerUser'], GITHUB_RUN_ID='31')
            if capable and member == primary:
                assert result.returncode == 0, result.stderr
                assert len(calls(result)) == 1
            else:
                assert result.returncode != 0 and calls(result) == []
                assert 'RELAY_POOL_RESERVATION_RUNTIME_UNQUALIFIED' in result.stderr
        for action in ['stop', 'resume']:
            result = execute(selected, secondary['runnerName'], secondary['runnerUser'], GITHUB_RUN_ID='31',
                             RELAY_LIFECYCLE_ACTION=action)
            assert result.returncode == 0 and len(calls(result)) == 1, result.stderr


def test_holder_waits_for_terminal_lifecycle_in_the_same_attempt(installed_runtime):
    execute, _ = installed_runtime
    value = private_git_configuration(2, reservation=True)
    workflow = yaml.safe_load(workflow_projection.render_deployment(value, HEAD, ROOT)[workflow_projection.PRODUCTION])
    selected, = workflow['jobs']['reserve']['steps']
    member = value['consumer']['executionSlots'][1]
    assert 'exec /usr/bin/node --input-type=module' in selected['run']
    assert '/usr/bin/sudo' not in selected['run']
    fixture = '''
const delay = async () => {};
let reads = 0;
globalThis.fetch = async (url, options) => {
  if (url !== 'https://api.github.com/repos/example-org/private-config/actions/runs/31/attempts/2/jobs?per_page=100' ||
      options.headers.authorization !== 'Bearer synthetic-reservation-read-token' || options.redirect !== 'error') {
    process.exit(3);
  }
  reads += 1;
  console.log('FIXTURE_HOLDER_READ=' + reads);
  const lifecycle = { name: 'lifecycle', run_id: reads === 2 ? 30 : 31,
    status: 'completed', conclusion: 'failure' };
  return { ok: reads !== 1, json: async () => ({ total_count: 1, jobs: [lifecycle] }) };
};
'''.strip()
    selected['run'] = selected['run'].replace("import { setTimeout as delay } from 'node:timers/promises';", fixture)
    environment = {'GITHUB_JOB': 'reserve', 'GITHUB_REPOSITORY': 'example-org/private-config',
                   'GITHUB_RUN_ID': '31', 'GITHUB_RUN_ATTEMPT': '2', 'RELAY_HOLDER_SLOT': 'pool-2',
                   'RELAY_HOLDER_TOKEN': 'synthetic-reservation-read-token',
                   'GITHUB_WORKFLOW_REF': 'example-org/private-config/' + workflow_projection.PRODUCTION + '@refs/heads/main'}
    result = execute(selected, member['runnerName'], member['runnerUser'], **environment)
    assert result.returncode == 0, result.stderr
    assert 'FIXTURE_HOLDER_READ=3\nRELAY_POOL_RESERVATION=lifecycle-terminal' in result.stdout
    assert 'synthetic-reservation-read-token' not in result.stdout + result.stderr
    result = execute(selected, member['runnerName'], member['runnerUser'], **{**environment, 'RELAY_HOLDER_SLOT': 'pool-3'})
    assert result.returncode != 0 and 'FIXTURE_HOLDER_READ=' not in result.stdout
    result = execute(selected, member['runnerName'], member['runnerUser'], **{**environment, 'GITHUB_JOB': 'route'})
    assert result.returncode != 0 and 'RELAY_POOL_RESERVATION_IDENTITY_INVALID' in result.stderr


@pytest.mark.parametrize('capacity,members', [(6, [0, 1, 5]), (1, [0])])
def test_routing_and_recovery_transport_targets_survive_retired_original_member(
        installed_runtime, capacity, members):
    execute, _ = installed_runtime
    repositories = ['example-org/relay', 'example-org/second']
    value = pool_configuration(capacity, repositories=repositories, installed=True)
    for repository in repositories:
        projected = workflows(value, repository)
        for index in members:
            member = value['consumer']['executionSlots'][index]
            routed = execute(step(projected[value['consumer']['routingWorkflow']]),
                             member['runnerName'], member['runnerUser'])
            assert routed.returncode == 0, routed.stderr
            assert calls(routed) == [{'kind': 'routing', 'repository': repository, 'slot': member['id']}]
            for operation in ['inspect', 'recover', 'inspect-prepublication', 'recover-prepublication']:
                recovering = operation in ['recover', 'recover-prepublication']
                prepublication = operation in ['inspect-prepublication', 'recover-prepublication']
                result = execute(step(projected[value['consumer']['recoveryWorkflow']]),
                                 member['runnerName'], member['runnerUser'], RECOVERY_OPERATION=operation,
                                 RECOVERY_AUTHORIZATION_ID='123' if recovering else '',
                                 RECOVERY_HEAD=HEAD if prepublication else '',
                                 # The workflow must overwrite an inherited stale
                                 # execution identity and never select this slot.
                                 RELAY_EXECUTION_SLOT='pool-6', RECOVERY_SLOT='pool-6')
                assert result.returncode == 0, result.stderr
                request = {'runId': 99, 'attemptId': 'run-99'}
                if operation != 'recover':
                    request['operation'] = operation
                if recovering:
                    request['authorizationId'] = 123
                if prepublication:
                    request['head'] = HEAD
                assert calls(result) == [{'kind': 'recovery', 'repository': repository,
                                          'slot': member['id'], 'request': request}]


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


def test_normalized_v4_transports_reject_stale_installed_v3_contract(installed_runtime):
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


@pytest.mark.parametrize('capacity', [1, 4, 32])
def test_component_projection_defers_reservations_until_full_apply_is_needed(capacity):
    value = private_git_configuration(capacity, reservation=True)
    rendered = workflow_projection.render_deployment(value, HEAD, ROOT, component_aware=True)
    jobs = yaml.safe_load(rendered[workflow_projection.PRODUCTION])['jobs']
    assert set(jobs) == ({'component_apply', 'lifecycle', 'reserve'} if capacity > 1 else {'component_apply', 'lifecycle'})
    first, lifecycle = jobs['component_apply'], jobs['lifecycle']
    assert first['steps'] == lifecycle['steps']
    assert first['outputs'] == {'full_required': '${{ steps.apply.outputs.full_required }}'}
    assert lifecycle['needs'] == 'component_apply'
    assert "needs.component_apply.outputs.full_required == 'true'" in lifecycle['if']
    assert "needs.component_apply.result == 'success'" in lifecycle['if']
    assert "default-model-apply-v1" in first['steps'][0]['run']
    assert "RELAY_COMPONENT_APPLY_RESULT_UNPROVEN" in first['steps'][0]['run']
    if capacity > 1:
        assert jobs['reserve']['needs'] == 'component_apply'
        assert "needs.component_apply.outputs.full_required == 'true'" in jobs['reserve']['if']
        assert "needs.component_apply.result == 'success'" in jobs['reserve']['if']


def test_component_projection_refuses_old_installed_helper_before_sudo(installed_runtime):
    execute, workflow_contract = installed_runtime
    value = private_git_configuration(2, reservation=True)
    workflow = yaml.safe_load(workflow_projection.render_deployment(value, HEAD, ROOT, component_aware=True)[workflow_projection.PRODUCTION])
    installation = workflow_contract.parent.parent / 'installation-contract.json'
    installation.write_text(json.dumps({'schemaVersion': 1, 'capabilities': ['git-desired-v1', 'managed-pool-reservation-v1']}))
    primary = value['consumer']['executionSlots'][0]
    result = execute(workflow['jobs']['component_apply']['steps'][0], primary['runnerName'], primary['runnerUser'],
                     GITHUB_JOB='component_apply', GITHUB_RUN_ID='31')
    assert result.returncode != 0 and calls(result) == []
    assert 'RELAY_POOL_RESERVATION_RUNTIME_UNQUALIFIED' in result.stderr


@pytest.mark.parametrize('full_required', [False, True])
def test_first_job_exports_only_verified_component_or_premutation_full_result(installed_runtime, tmp_path, full_required):
    execute, workflow_contract = installed_runtime
    value = private_git_configuration(2, reservation=True)
    workflow = yaml.safe_load(workflow_projection.render_deployment(value, HEAD, ROOT, component_aware=True)[workflow_projection.PRODUCTION])
    selected = workflow['jobs']['component_apply']['steps'][0]
    installation = workflow_contract.parent.parent / 'installation-contract.json'
    installation.write_text(json.dumps({'schemaVersion': 1, 'capabilities': [
        'git-desired-v1', 'managed-pool-reservation-v1', 'default-model-apply-v1']}))
    helper = tmp_path / 'bounded-helper'
    line = (f'RELAY_OWNER_LIFECYCLE_FULL_REQUIRED={HEAD};config={CONSUMER_HEAD}' if full_required else
            f'RELAY_OWNER_LIFECYCLE_RESULT=OPEN;requested={HEAD};config={CONSUMER_HEAD};installed={HEAD};installed_config={CONSUMER_HEAD}')
    scope = 'RELAY_OWNER_LIFECYCLE_VERIFICATION=default-model-and-admission-policy;installation-health=not-revalidated'
    helper.write_text('#!' + sys.executable + '\nimport sys\nsys.stdin.read()\nprint(' + repr(line) + ')\nprint(' + repr(scope) + ')\n')
    helper.chmod(0o755)
    selected['run'] = selected['run'].replace('/usr/bin/sudo', str(helper))
    output, summary = tmp_path / 'outputs', tmp_path / 'summary'
    primary = value['consumer']['executionSlots'][0]
    result = execute(selected, primary['runnerName'], primary['runnerUser'], GITHUB_JOB='component_apply',
                     GITHUB_RUN_ID='31', GITHUB_OUTPUT=str(output), GITHUB_STEP_SUMMARY=str(summary))
    assert result.returncode == 0, result.stderr
    assert output.read_text() == 'full_required=' + str(full_required).lower() + '\n'
    assert ('full Apply pending' if full_required else 'full installation health not revalidated') in summary.read_text()


def test_legacy_deployment_wire_templates_remain_accepted_main_bytes():
    import hashlib
    # e655e5d8063b0bc2404c2550a8b46fc21cb3648c: retained only for an
    # old installed helper's staged-product three-argument renderer ABI.
    expected = {'deployment.yml.legacy.in': 'faad01b3fc655479355345440a965242cb05ba7efddadfcf862b2c571a60ebc1',
                'lifecycle-observer.js.legacy.in': 'e945845ae2b3525b2c8ca7048ea75c3549e04ee9a6d17a4dc0c16fcd094d8808'}
    for name, digest in expected.items():
        assert hashlib.sha256((ROOT / 'deploy/workflows' / name).read_bytes()).hexdigest() == digest
