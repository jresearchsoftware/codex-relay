"""Actual Native engine ordering with only external host/API/backend effects modeled."""
import importlib.util
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'deploy'))
import native_installation as installation
import managed_pool_transport as transport
from managed_pool import PoolError
import test_deployment as deployment


@pytest.fixture
def engine(tmp_path, monkeypatch):
    class Fixture(deployment.EntrypointTests):
        pass
    Fixture.setUpClass()
    root = Fixture.product
    spec = importlib.util.spec_from_file_location('native_cli_fixture', root / 'deploy/relay-deploy.py')
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    with patch.object(sys, 'argv', ['relay-deploy.py', '--config', str(Fixture.config), '--phase', 'apply',
                                   '--resolved-revision', Fixture.revision, '--log-root', str(tmp_path / 'logs')]):
        args = cli.arguments()
    events = []
    selection = {'pool': True, 'failure': None, 'proof': None, 'badReceipt': None, 'upgradeProof': None}
    monkeypatch.setattr(installation, 'qualify_identity', lambda *args: None)

    def target(_target, key, argv, **kwargs):
        data = json.loads(kwargs['input']) if kwargs.get('input') else {}
        if 'namespace' in data:
            value = {'revision': Fixture.revision, 'operationPending': False, 'operation': None, 'pool': selection['pool'], 'productionService':None}
            events.append('inventory')
        elif 'packages' in data:
            value = {'status': 'PASS'}
            events.append('apt')
        elif data.get('action') == 'inspect':
            assert argv[-1].endswith('/deploy/native_preflight.py')
            assert set(data['defaults']) == {'relay_codex_cli_version','relay_codex_installer_url',
                'relay_runner_package_version','relay_runner_package_sha256'}
            events.append('upgrade-preflight')
            value = selection['upgradeProof'] or {'status':'NATIVE_PREFLIGHT_VERIFIED','revision':Fixture.revision}
        elif 'action' in data:
            events.append(data['action'])
            if data['action'] == 'prepare':
                value = {'schemaVersion':'2','state':'RECOVERY_REQUIRED','phase':'apply',
                    'target_head':Fixture.revision,'operationId':'11111111-2222-4333-8444-555555555555',
                    'configSha256':data['configSha256'],'previousRevision':Fixture.revision,
                    'previousActive':{},'previousConfig':Fixture.config.read_text()}
            else:
                value = {'status':'NATIVE_SERVICES_ACTIVATED' if data['action']=='activate' else 'NATIVE_INSTALLATION_VERIFIED',
                         'revision':Fixture.revision}
            if selection['badReceipt'] == data['action']:
                value = {'status':'unproven','revision':Fixture.revision}
        else:
            events.append('verify')
            value = selection['proof'] or {'status': 'NATIVE_RUNTIME_VERIFIED', 'revision': Fixture.revision}
        return SimpleNamespace(returncode=0, stdout=json.dumps(value), stderr='')
    monkeypatch.setattr(installation, 'run_target', target)

    def preflight(*args, **kwargs):
        events.append('preflight')
        assert kwargs['maintenance_reader'] == {'source': '/opt/codex-relay/releases/' + Fixture.revision + '/reviewed-source'}
        if selection['failure']:
            raise PoolError(selection['failure'])
        return 'MANAGED_POOL_PREFLIGHT=PASS'
    monkeypatch.setattr(transport, 'preflight_pool', preflight)
    monkeypatch.setattr(transport, 'maintain_pool', lambda *args, **kwargs: events.append('pool-' + args[4]))
    monkeypatch.setattr(transport, 'maintain_reserved_pool', lambda *args, **kwargs: pytest.fail('owner-file is not same-run'))
    monkeypatch.setattr(transport, 'reconcile_pool', lambda *args, **kwargs: events.append('reconcile'))

    class Guard:
        def poll(self): return None
    def backend(argv, cwd, env, log, *guards):
        inventory = json.loads(Path(argv[argv.index('-i') + 1]).read_text())
        values, = inventory['all']['children']['relay']['hosts'].values()
        events.append('backend-preview' if '--check' in argv else 'backend-' + values['relay_native_phase'])
        return 0
    def run():
        return installation.run(args, root, source_identity=cli.source_identity,
            apply_guard=lambda *args: Guard(), release_guard=lambda guard: events.append('release'), run_backend=backend)
    yield SimpleNamespace(run=run, events=events, selection=selection, revision=Fixture.revision)
    Fixture.tearDownClass()


@pytest.mark.parametrize('code', [
    'MANAGED_POOL_GROUP_ELIGIBLE_REPOSITORIES_UNPROVEN',
    'MANAGED_POOL_GROUP_UNTRUSTED_WORKFLOW_REF',
    'MANAGED_POOL_API_UNPROVEN_INSPECT_BEFORE_RETRY',
    'MANAGED_POOL_OWNER_APP_KEY_UNAVAILABLE_ON_OWNER_EXECUTION_HOST',
    'MANAGED_POOL_HOST_GUARD_LOST_INSPECT_BEFORE_RETRY',
])
def test_pool_api_or_identity_failure_stops_after_source_stage_before_any_live_operation(engine, code):
    engine.selection['failure'] = code
    with pytest.raises(PoolError, match=code):
        engine.run()
    assert engine.events[:6] == ['inventory', 'apt', 'backend-stage', 'upgrade-preflight', 'backend-preview', 'preflight']
    assert engine.events[6:] == ['release', 'release']
    assert not any(item in engine.events for item in ['prepare', 'backend-apply', 'pool-pause', 'pool-drain'])


@pytest.mark.parametrize('existing_pool', [True, False])
def test_successful_preflight_preserves_actual_native_mutation_and_final_proof_order(engine, existing_pool):
    engine.selection['pool'] = existing_pool
    engine.run()
    assert engine.events[:7] == ['inventory', 'apt', 'backend-stage', 'upgrade-preflight', 'backend-preview', 'preflight', 'prepare']
    assert engine.events.index('backend-apply') < engine.events.index('activate') < engine.events.index('verify')
    assert engine.events.index('verify') < engine.events.index('complete')
    if existing_pool:
        assert engine.events.index('pool-drain') < engine.events.index('backend-apply')
        assert engine.events.index('verify') < engine.events.index('pool-resume')
    else:
        assert engine.events.index('verify') < engine.events.index('reconcile')


def test_unproven_dependency_preview_refuses_before_operation_or_live_pool_changes(engine):
    engine.selection['upgradeProof'] = {'status':'NATIVE_PREFLIGHT_VERIFIED','revision':'f'*40}
    with pytest.raises(ValueError,match='UPGRADE_PREFLIGHT_UNPROVEN_OLD_INSTALLATION_RETAINED'):
        engine.run()
    assert engine.events == ['inventory','apt','backend-stage','upgrade-preflight','release','release']

@pytest.mark.parametrize('point', ['activate', 'verify', 'complete'])
def test_exit_zero_with_unproven_native_receipt_cannot_report_success(engine, point, capsys):
    if point == 'verify':
        engine.selection['proof'] = {'status':'NATIVE_RUNTIME_VERIFIED','revision':'f'*40}
    else:
        engine.selection['badReceipt'] = point
    with pytest.raises(ValueError):
        engine.run()
    assert 'RELAY_DEPLOYMENT_RESULT=PASS' not in capsys.readouterr().out
    if point in ['activate', 'verify']:
        assert 'complete' not in engine.events and 'pool-resume' not in engine.events
