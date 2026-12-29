"""Git deployment owns its dispatcher; consumer artifacts remain independent."""
import hashlib
import json
from pathlib import Path
import sys

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'deploy'))
from config import loads
import workflow_projection as workflows
from workflow_fixture import copy_workflow_source

HEAD = 'a' * 40


def git_config():
    config = json.loads((ROOT / 'deploy/example.json').read_text())
    config['environment']['localApply'] = {
        'source': 'git', 'repository': 'example-org/private-deployment', 'configPath': 'prod/relay.json'}
    def target(prefix):
        return {'socketPath': '/run/' + prefix + '/control.sock', 'workspaceRoot': '/srv/' + prefix + '/work',
                'codexHome': '/srv/' + prefix + '/home', 'projectRoot': '/srv/' + prefix + '/project',
                'teamWorkflow': 'coordinator-developer-v1'}
    standard = target('standard')
    standard['privileged'] = target('owner')
    config['consumer']['repositoryAppServerTargets'] = {config['consumer']['repository']: standard}
    return loads(json.dumps(config), ROOT)


def test_private_dispatcher_has_no_checkout_product_input_or_automatic_trigger():
    config = git_config()
    consumer = workflows.render(config, HEAD, ROOT)
    private = workflows.render_deployment(config, HEAD, ROOT)
    assert workflows.PRODUCTION not in consumer
    assert list(private) == [workflows.PRODUCTION]
    workflow = yaml.safe_load(private[workflows.PRODUCTION])
    assert set(workflow[True]) == {'workflow_dispatch'}
    inputs = workflow[True]['workflow_dispatch']['inputs']
    assert {'product_revision', 'config_revision'}.isdisjoint(inputs)
    assert workflow['permissions'] == {'contents': 'read', 'actions': 'read'}
    for job in workflow['jobs'].values():
        assert "github.repository == 'example-org/private-deployment'" in job['if']
        assert "github.ref == 'refs/heads/main'" in job['if']
        assert all('uses' not in step for step in job['steps'])


def test_missing_consumer_projection_produces_complete_artifact_without_rerun(tmp_path):
    consumer = tmp_path / 'consumer'
    consumer.mkdir()
    source = copy_workflow_source(tmp_path / 'source')
    result = workflows.integration(git_config(), HEAD, source, consumer, tmp_path / 'artifacts')
    assert result['compatibility'] == 'missing'
    assert not list(consumer.iterdir())
    assert (Path(result['directory']) / workflows.MANIFEST).is_file()
    assert (Path(result['deploymentDirectory']) / workflows.PRODUCTION).is_file()
    assert 'does not need another installer run' in result['next']


def test_drift_is_not_mislabeled_compatible(tmp_path):
    config = git_config()
    consumer = tmp_path / 'consumer'
    consumer.mkdir()
    workflows.project(config, HEAD, ROOT, consumer)
    routing = consumer / workflows.PROJECT_ROOT_REFRESH_WORKFLOW
    routing.write_bytes(routing.read_bytes() + b'# unreviewed local edit\n')
    with pytest.raises(ValueError, match='workflow-drift'):
        workflows.integration(config, HEAD, ROOT, consumer, tmp_path / 'artifacts')


def test_known_abi_with_intact_older_baseline_is_stale_compatible(tmp_path):
    config = git_config()
    consumer = tmp_path / 'consumer'
    consumer.mkdir()
    workflows.project(config, HEAD, ROOT, consumer)
    path = workflows.PROJECT_ROOT_REFRESH_WORKFLOW
    older = (consumer / path).read_bytes() + b'# accepted older projection fixture\n'
    (consumer / path).write_bytes(older)
    manifest = json.loads((consumer / workflows.MANIFEST).read_text())
    manifest['files'][path] = hashlib.sha256(older).hexdigest()
    (consumer / workflows.MANIFEST).write_text(json.dumps(manifest))
    source = copy_workflow_source(tmp_path / 'source')
    result = workflows.integration(config, HEAD, source, consumer, tmp_path / 'artifacts')
    assert result['compatibility'] == 'stale-compatible'


def test_invalid_target_contract_is_not_an_additive_compatibility_escape(tmp_path):
    source = tmp_path / 'source'
    (source / 'deploy/workflows').mkdir(parents=True)
    (source / 'deploy/workflows/contract.json').write_text(json.dumps({
        'workflowContract': 'relay-workflows-v3', 'unknownExecutablePolicy': 'ignored'}))
    with pytest.raises(ValueError, match='workflow-contract'):
        workflows.render(git_config(), HEAD, source)


@pytest.mark.parametrize('path', ['../prod/relay.json', '/prod/relay.json', 'prod/relay.sh'])
def test_git_config_paths_are_literal_json_paths(path):
    config = git_config()
    config['environment']['localApply']['configPath'] = path
    with pytest.raises(ValueError, match='localApply.git'):
        loads(json.dumps(config), ROOT)


def test_reviewed_reviewer_target_removal_retains_actual_unit_ownership_check(tmp_path):
    import importlib.util
    spec = importlib.util.spec_from_file_location('git_instance_guard',
        ROOT / 'deploy/ansible/scripts/verify_instance_identity.py')
    guard = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(guard)
    config_root, units = tmp_path / 'config', tmp_path / 'units'
    config_root.mkdir()
    units.mkdir()
    (config_root / 'reviewer-mcp.json').write_text(json.dumps({
        'repositories': ['example/first', 'example/second']}))
    with pytest.raises(ValueError, match='REPOSITORY_COLLISION'):
        guard.verify('/opt/fixture', config_root, ['example/first'], [], units)
    guard.verify('/opt/fixture', config_root, ['example/first'], [], units, git_desired=True)
    (units / 'fixture-reviewer.service').write_text('[Service]\nExecStart=/opt/foreign/reviewer-mcp-http\n')
    with pytest.raises(ValueError, match='UNIT_COLLISION'):
        guard.verify('/opt/fixture', config_root, ['example/first'], ['fixture-reviewer.service'],
                     units, git_desired=True)
