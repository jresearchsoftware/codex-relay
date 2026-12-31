"""Native maintenance proves real source identity and both owning endpoints."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).parents[1]))
import native_maintenance as maintenance


@pytest.fixture
def installed_source():
    if os.getuid() != 0:
        pytest.skip('root protected installed-source fixture')
    with tempfile.TemporaryDirectory(prefix='relay-native-maintenance-', dir='/run') as directory:
        root = Path(directory)
        git = root / 'git'
        git.mkdir()
        subprocess.run(['git', 'init', '-q', str(git)], check=True)
        (git / 'deployed.txt').write_text('immutable source bytes\n')
        subprocess.run(['git', '-C', str(git), 'add', '.'], check=True)
        subprocess.run(['git', '-C', str(git), '-c', 'user.name=fixture', '-c', 'user.email=fixture@example.invalid',
                        'commit', '-qm', 'synthetic native installation'], check=True)
        revision = subprocess.check_output(['git', '-C', str(git), 'rev-parse', 'HEAD'], text=True).strip()
        tree = subprocess.check_output(['git', '-C', str(git), 'rev-parse', 'HEAD^{tree}'], text=True).strip()
        install = root / 'opt/fixture'
        source = install / 'releases' / revision / 'reviewed-source'
        source.mkdir(parents=True)
        (source / 'deployed.txt').write_bytes((git / 'deployed.txt').read_bytes())
        config = json.dumps({'environment': {'namespace': 'fixture', 'compatibilityLinks': {}}, 'consumer': {}})
        (source.parent / 'deployment-config.json').write_text(config)
        (source.parent / 'deployment-config.json').chmod(0o600)
        (source / '.relay-source.json').write_text(json.dumps({'revision': revision, 'tree': tree}))
        (source.parent / 'artifact-manifest.json').write_text(json.dumps({'runtime': 'native', 'commit': revision,
            'installedRevision': revision, 'resolvedRevision': revision, 'gitTree': tree,
            'deploymentConfigSha256': hashlib.sha256(config.encode()).hexdigest()}))
        (install / 'current').symlink_to(source.parent)
        yield source, revision


def test_full_git_tree_and_configuration_are_verified_before_native_use(installed_source):
    source, revision = installed_source
    result = maintenance.installed(source)
    assert result['revision'] == revision
    assert maintenance.legacy_obligations(result) is None
    (source / 'deployed.txt').write_text('changed by another actor\n')
    with pytest.raises(ValueError, match='INSTALLED_SOURCE_TREE_CHANGED'):
        maintenance.installed(source)


@pytest.mark.parametrize('fault', ['extra', 'missing', 'mode', 'symlink', 'config'])
def test_installation_tampering_is_not_treated_as_healthy(installed_source, fault):
    source, _ = installed_source
    path = source / 'deployed.txt'
    if fault == 'extra':
        (source / 'unexpected.py').write_text('extra source')
    elif fault == 'missing':
        path.unlink()
    elif fault == 'mode':
        path.chmod(0o755)
    elif fault == 'symlink':
        path.unlink()
        path.symlink_to('/etc/hostname')
    else:
        (source.parent / 'deployment-config.json').write_text('{}')
    with pytest.raises((RuntimeError, ValueError, OSError)):
        maintenance.installed(source)


def context():
    standard = {'socketPath': '/run/example-standard/control.sock', 'codexHome': '/var/lib/example/app-server/codex-home'}
    privileged = {'socketPath': '/run/example-owner/control.sock', 'codexHome': '/var/lib/example-owner/codex-home'}
    return {'revision': 'a' * 40, 'config': {'environment': {'namespace': 'example', 'appServer': False},
        'consumer': {'repositoryAppServerTargets': {'example/project': {**standard, 'privileged': privileged}}}}}


def test_both_paired_native_endpoints_are_observed_independently():
    observed = []
    def execute(argv, **options):
        observed.append(json.loads(options['input']))
        return SimpleNamespace(returncode=0, stdout=b'APP_SERVER_NATIVE_IDLE\n', stderr=b'')
    result = maintenance.idle(context(), execute=execute)
    assert result == {'status': 'NATIVE_RUNTIME_IDLE', 'revision': 'a' * 40}
    assert [value['nativeSocket'] for value in observed] == [
        '/run/example-standard/control.sock', '/run/example-owner/control.sock']
    assert 'environment' not in observed[0] and observed[1]['environment'] == 'privileged'


@pytest.mark.parametrize('same', ['socket', 'home'])
@pytest.mark.parametrize('managed', [False, True])
def test_target_deduplication_preserves_both_permission_contracts(same, managed):
    value = context()
    value['config']['environment']['appServer'] = managed
    bindings = value['config']['consumer']['repositoryAppServerTargets']
    pair = bindings['example/project']
    if managed:
        pair['codexHome'] = '/var/lib/example/app-server/codex-home'
    privileged = pair['privileged']
    privileged['socketPath' if same == 'socket' else 'codexHome'] = pair['socketPath' if same == 'socket' else 'codexHome']
    # A later Standard binding must not disappear behind an earlier Privileged
    # observation, while repeated bindings for the same role still deduplicate.
    bindings['example/second'] = {**privileged, 'privileged': dict(privileged)}
    targets = maintenance.native_targets(value)
    assert sum(target.get('environment') == 'privileged' for target in targets) == 1
    assert any('environment' not in target for target in targets)
    if not managed:
        assert len(targets) == 2
    else:
        assert targets[0]['unit'] == 'example-app-server.service'


def test_privileged_role_comes_only_from_nested_binding():
    value = context()
    pair = value['config']['consumer']['repositoryAppServerTargets']['example/project']
    pair['environment'] = 'privileged'
    targets = maintenance.native_targets(value)
    assert 'environment' not in targets[0]
    assert targets[1]['environment'] == 'privileged'


@pytest.mark.parametrize('busy', [True, False])
def test_busy_native_work_is_distinct_from_unavailable_required_evidence(busy):
    def execute(argv, **options):
        return SimpleNamespace(returncode=1, stdout=b'',
            stderr=b'NATIVE_MAINTENANCE_APP_SERVER_BUSY\n' if busy else b'private unavailable-protocol details')
    with pytest.raises(ValueError, match='NATIVE_MAINTENANCE_APP_SERVER_BUSY' if busy else 'IDLE_UNPROVEN'):
        maintenance.idle(context(), execute=execute)

def test_already_valid_direct_target_without_explicit_home_is_inspected():
    config={'environment':{'namespace':'fixture','appServer':False},'consumer':{'repositoryAppServerTargets':{
        'example/project':{'socketPath':'/run/owner-control.sock','workspaceRoot':'/srv/worktrees'}}}}
    context={'config':config,'revision':'a'*40}
    assert maintenance.native_targets(context)==[{'nativeSocket':'/run/owner-control.sock','node':'/usr/bin/node'}]
    observed=[]
    def execute(argv,**kwargs):
        observed.append(json.loads(kwargs['input']))
        return SimpleNamespace(returncode=0,stdout=b'APP_SERVER_NATIVE_IDLE\n',stderr=b'')
    assert maintenance.idle(context,execute=execute)['status']=='NATIVE_RUNTIME_IDLE'
    assert observed[0]['nativeSocket']=='/run/owner-control.sock' and 'codexHome' not in observed[0]


@pytest.mark.parametrize('explicit_home', [False, True])
def test_external_verification_uses_actual_home_or_preserves_declared_binding(monkeypatch, tmp_path, explicit_home):
    target = {'nativeSocket': '/run/owner-control.sock', 'node': '/usr/bin/node'}
    home = str(tmp_path)
    if explicit_home:
        target['codexHome'] = home
    observed = []
    def execute(argv, **kwargs):
        observed.append(json.loads(kwargs['input']))
        return SimpleNamespace(returncode=0, stdout=json.dumps({'codexHome': home}).encode(), stderr=b'')
    monkeypatch.setattr(maintenance, 'command', execute)
    assert maintenance.verify_target(target)['codexHome'] == home
    assert observed[0]['direct'] is True
    if explicit_home:
        assert observed[0]['home'] == home and observed[0]['uid'] == os.getuid()
        assert 'discoverHome' not in observed[0]
        target['codexHome'] = '/run'
        with pytest.raises(ValueError, match='PAIRED_APP_SERVER_UNPROVEN'):
            maintenance.verify_target(target)
    else:
        assert observed[0]['discoverHome'] is True
        assert 'codexHome' not in observed[0] and 'uid' not in observed[0]


def test_managed_standard_proxy_without_explicit_home_keeps_owning_service_binding():
    value = {'config': {'environment': {'namespace': 'fixture', 'appServer': True},
        'consumer': {'repositoryAppServerTargets': {'example/project': {
            'socketPath': '/run/fixture-app-server/control.sock', 'workspaceRoot': '/srv/worktrees'}}}}}
    targets = maintenance.native_targets(value)
    assert len(targets) == 1 and targets[0]['unit'] == 'fixture-app-server.service'
    assert targets[0]['codexHome'] == '/var/lib/fixture/app-server/codex-home'
    value['config']['consumer']['repositoryAppServerTargets']['example/project']['codexHome'] = '/wrong/home'
    assert len(maintenance.native_targets(value)) == 2


@pytest.mark.parametrize('active',[True,False])
def test_stopped_managed_owner_proxy_uses_its_exact_existing_upstream_without_activation(monkeypatch,active):
    monkeypatch.setattr(maintenance.os,'geteuid',lambda:0)
    value={'config':{'environment':{'namespace':'fixture','appServer':False,'ownerAppServerProxy':True},
        'consumer':{'repositoryAppServerTargets':{'example/project':{
            'socketPath':'/run/standard/control.sock','privileged':{
                'socketPath':'/run/fixture-owner-app-server/control.sock','codexHome':'/root/.codex'}}}}}}
    observed=[]
    def service(unit):
        observed.append(unit)
        return {'ActiveState':'active' if active else 'inactive'}
    monkeypatch.setattr(maintenance,'service',service)
    monkeypatch.setattr(maintenance,'command',lambda *_a,**_k:pytest.fail('target selection must not activate'))
    targets=maintenance.native_targets(value)
    assert targets==[{'nativeSocket':'/run/standard/control.sock','node':'/usr/bin/node'},
        {'nativeSocket':'/run/fixture-owner-app-server/control.sock' if active else
            '/root/.codex/app-server-control/app-server-control.sock','node':'/usr/bin/node',
            'environment':'privileged','codexHome':'/root/.codex'}]
    assert observed==['fixture-owner-app-server-proxy.socket']


@pytest.mark.parametrize('root,managed,endpoint',[(False,True,'/run/fixture-owner-app-server/control.sock'),
    (True,False,'/run/fixture-owner-app-server/control.sock'),(True,True,'/run/foreign/control.sock')])
def test_owner_observer_does_not_substitute_foreign_unmanaged_or_unprivileged_endpoint(monkeypatch,root,managed,endpoint):
    value={'config':{'environment':{'namespace':'fixture','ownerAppServerProxy':managed},
        'consumer':{'repositoryAppServerTargets':{'example/project':{'socketPath':endpoint,'codexHome':'/declared/home'}}}}}
    monkeypatch.setattr(maintenance.os,'geteuid',lambda:0 if root else 1000)
    monkeypatch.setattr(maintenance,'service',lambda *_:pytest.fail('not the protected managed binding'))
    assert maintenance.native_targets(value)==[{'nativeSocket':endpoint,'node':'/usr/bin/node','codexHome':'/declared/home'}]


def test_legacy_obligations_uses_frozen_original_reader_during_partial_cutover(monkeypatch, tmp_path):
    import native_transition
    source = tmp_path / 'old-source'
    parser = source / 'controller/src/admission-cli.mjs'
    parser.parent.mkdir(parents=True)
    parser.write_text('// original parser fixture\n')
    context = {'source': source, 'install': Path('/opt/fixture'), 'revision': 'a' * 40,
        'manifest': {}, 'config': {}}
    calls = []
    def original_reader(selected, *args):
        assert selected is context and args == ('status',)
        calls.append(args)
        return {'phase': 'open', 'active': [], 'unknown': []}
    monkeypatch.setattr(native_transition, 'legacy_call', original_reader)
    monkeypatch.setattr(maintenance, 'protected', lambda _: None)
    monkeypatch.setattr(maintenance, 'command', lambda *_a, **_k: pytest.fail('must not use the changed global consumer/helper'))
    assert maintenance.legacy_obligations(context)['revision'] == 'a' * 40
    assert calls == [('status',)]


def test_original_operation_read_context_never_waives_runtime_verification(monkeypatch):
    monkeypatch.setattr(maintenance.os, 'geteuid', lambda: 0)
    monkeypatch.setattr(maintenance, 'installed', lambda *_a, **_k: pytest.fail('must refuse before reading partial context'))
    for action in ['verify', 'legacy-obligations']:
        with pytest.raises(ValueError, match='RECOVERY_READ_ONLY'):
            maintenance.main([action, '--recovery-operation', '12345678-1234-4234-8234-123456789abc'])
