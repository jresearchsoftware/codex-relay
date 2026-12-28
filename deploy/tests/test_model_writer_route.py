"""Bounded accepted Writer source and actual fixed-wrapper integrity proof."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import pytest
import yaml
from jinja2 import Environment, StrictUndefined

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'deploy'))
import config
import model_consumer


@pytest.fixture
def route():
    if sys.platform != 'linux' or os.geteuid() != 0:
        pytest.skip('root Linux installed Writer boundary')
    with tempfile.TemporaryDirectory(prefix='relay-writer-route-', dir='/root') as temporary:
        root = Path(temporary)
        trusted = root / 'trusted'
        trusted.mkdir()
        paths = ['consumer/consumer.mjs', 'consumer/consumer-config.mjs', 'controller/src',
                 'runtime/src', 'runtime/config', 'contracts/src', 'reviewer/src/executable-cr-v2.json',
                 'deploy/writer_lock_lease.py', 'deploy/native-github/github-app-auth.mjs',
                 'deploy/ansible/group_vars/all.yml',
                 'deploy/ansible/roles/relay_controller/templates/relay-writer-controller.j2']
        for name in paths:
            source, destination = ROOT / name, trusted / name
            if name == 'runtime/config' and not source.exists():
                continue
            destination.parent.mkdir(parents=True, exist_ok=True)
            if source.is_dir():
                shutil.copytree(source, destination)
            else:
                shutil.copyfile(source, destination)
                destination.chmod(source.stat().st_mode & 0o777)
        def git(*args):
            result = subprocess.run(['/usr/bin/git', '-C', str(trusted), *args],
                capture_output=True, text=True, timeout=30)
            assert result.returncode == 0, result.stderr
            return result.stdout.strip()
        git('init', '-b', 'main')
        git('add', '.')
        git('-c', 'user.name=fixture', '-c', 'user.email=fixture@example.test', 'commit', '-m', 'accepted Writer fixture')
        revision = git('rev-parse', 'HEAD')
        desired = config.load(ROOT / 'deploy/example.json', ROOT)
        namespace = desired['environment']['namespace']
        release = root / 'opt' / namespace / 'releases' / revision
        installed = release / 'reviewed-source'
        shutil.copytree(trusted, installed, ignore=shutil.ignore_patterns('.git'))
        (release.parent.parent / 'current').symlink_to(release)
        values = config.compile_inputs(desired)
        defaults = yaml.safe_load((trusted / 'deploy/ansible/group_vars/all.yml').read_text())
        renderer = Environment(undefined=StrictUndefined, keep_trailing_newline=True)
        for field in ['relay_consumer_config_path', 'relay_writer_helper_release_path']:
            values[field] = renderer.from_string(defaults[field]).render(values)
        template = trusted / 'deploy/ansible/roles/relay_controller/templates/relay-writer-controller.j2'
        wrapper = root / Path(desired['consumer']['paths']['writerHelper']).relative_to('/')
        wrapper.parent.mkdir(parents=True, exist_ok=True)
        wrapper.write_text(renderer.from_string(template.read_text()).render(values))
        wrapper.chmod(0o750)
        yield dict(root=root, trusted=trusted, config=desired, revision=revision, release=release,
                   installed=installed, wrapper=wrapper)


def verify(route):
    return model_consumer.verify_installed_model_route(route['config'], route['revision'],
        route['trusted'], route['release'], root=route['root'])


def test_actual_wrapper_and_accepted_writer_bytes_are_verified_without_installed_git(route, monkeypatch):
    calls = []
    run = subprocess.run
    def observe(argv, **kwargs):
        calls.append(argv)
        assert argv[0] == '/usr/bin/git'
        assert argv[argv.index('-C') + 1] == str(route['trusted'])
        return run(argv, **kwargs)
    monkeypatch.setattr(subprocess, 'run', observe)
    assert verify(route)
    assert len(calls) == 3


@pytest.mark.parametrize('name', ['consumer/consumer-config.mjs', 'controller/src/privileged-writer-entrypoint.mjs',
    'controller/src/publication-broker.mjs', 'controller/src/admission-control.mjs', 'runtime/src/codex-profile.mjs',
    'contracts/src/github-authority-v4.json', 'deploy/writer_lock_lease.py'])
def test_relevant_installed_source_drift_refuses_before_execution(route, name):
    path = route['installed'] / name
    path.write_bytes(path.read_bytes() + b'\n/* changed */\n')
    with pytest.raises(ValueError, match='MODEL_WRITER_INSTALLED_SOURCE_DRIFT'):
        verify(route)


@pytest.mark.parametrize('alteration', ['consumer', 'lock', 'helper', 'mode', 'symlink'])
def test_actual_fixed_wrapper_binding_and_mode_are_required(route, alteration):
    wrapper = route['wrapper']
    if alteration == 'consumer':
        wrapper.write_text(wrapper.read_text().replace('consumer.json', 'different-consumer.json'))
    elif alteration == 'lock':
        wrapper.write_text(wrapper.read_text().replace('publication-v2.lock', 'different.lock'))
    elif alteration == 'helper':
        wrapper.write_text(wrapper.read_text().replace('privileged-writer-entrypoint.mjs', 'different-helper.mjs'))
    elif alteration == 'mode':
        wrapper.chmod(0o755)
    else:
        saved = wrapper.with_name('saved-wrapper')
        wrapper.rename(saved); wrapper.symlink_to(saved)
    with pytest.raises(ValueError):
        verify(route)


def test_unrelated_site_package_and_credentials_are_outside_selected_proof(route):
    for name in ['deploy/ansible/site.yml', 'reviewer/target/release/reviewer-mcp', 'credentials/private.pem']:
        path = route['installed'] / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('unrelated changed bytes')
        path.chmod(0)
    assert verify(route)


def test_installed_git_metadata_cannot_supply_trusted_source(route):
    with pytest.raises(ValueError, match='MODEL_WRITER_TRUSTED_SOURCE_REQUIRED'):
        model_consumer.verify_installed_model_route(route['config'], route['revision'],
            route['installed'], route['release'], root=route['root'])


def test_public_install_replay_rejects_reverted_consumer_after_completed_apply(route, monkeypatch, capsys):
    import copy
    from functools import partial
    import importlib.util
    import deployment_lock
    import intent_install
    import inventory
    import model_transition as transition

    # Redirect the installer's protected paths into this disposable host. Use
    # the public install dispatch, its real locks, publisher, and installed Node.
    root, revision, release = route['root'], route['revision'], route['release']
    spec = importlib.util.spec_from_file_location('model_install_replay', ROOT / 'deploy/relay-deploy.py')
    backend = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(backend)
    monkeypatch.setattr(backend, 'source_identity', lambda _: {'revision': revision})
    monkeypatch.setattr(intent_install, 'qualify_target', lambda *_: None)
    monkeypatch.setattr(inventory, 'remote_inventory', lambda *_a, **_kw: pytest.fail('unexpected full reconciliation'))
    acquire = deployment_lock.acquire
    monkeypatch.setattr(deployment_lock, 'acquire', lambda path: acquire(root / Path(path).relative_to('/')))
    monkeypatch.setattr(transition, 'try_transition', partial(transition.try_transition, root=root))
    monkeypatch.setattr(model_consumer, 'apply_model_consumer', partial(model_consumer._apply, root=root))
    verify = model_consumer.verify_installed_model_route
    monkeypatch.setattr(model_consumer, 'verify_installed_model_route', lambda c, rev, _, rel, **kw:
                        verify(c, rev, route['trusted'], rel, **kw))

    raw = json.loads((ROOT / 'deploy/example.json').read_text())
    policy = {'source': 'git', 'repository': 'example-org/deployment', 'configPath': 'deploy/relay.json'}
    raw['environment']['localApply'] = policy
    raw['consumer']['defaultProfile']['cliModelId'] = 'synthetic-new-model'
    desired_file = root / 'desired.json'
    desired_file.write_text(json.dumps(raw))
    desired = config.load(desired_file, ROOT)
    old = copy.deepcopy(desired)
    old['consumer']['defaultProfile']['cliModelId'] = 'synthetic-prior-model'
    namespace = old['environment']['namespace']
    config_root = root / 'etc' / namespace
    config_root.mkdir(parents=True)
    consumer = config_root / 'consumer.json'
    consumer.write_text(json.dumps(old['consumer']))
    claims = root / Path(old['consumer']['paths']['claimRoot']).relative_to('/')
    claims.mkdir(parents=True)
    (claims / 'publication-v2.lock').touch(mode=0o600)
    mutex = root / 'run' / namespace / 'production-operation.lock'
    mutex.parent.mkdir(parents=True)
    mutex.touch(mode=0o600)
    # The fixture has no host services. Seed only the admission gate that the
    # real Writer reads and validates under its kernel lock.
    program = """import {createAdmissionControl} from './controller/src/admission-control.mjs';
import {CONSUMER_DIGEST} from './consumer/consumer.mjs';
console.log(JSON.stringify(await createAdmissionControl({root:process.argv[1],consumerDigest:CONSUMER_DIGEST}).initialize()));"""
    subprocess.run(['/usr/bin/node', '--input-type=module', '-e', program, str(claims)],
        cwd=route['installed'], env={'RELAY_CONSUMER_CONFIG': str(consumer),
        'RELAY_REPOSITORY': old['consumer']['repository']}, check=True, capture_output=True, timeout=30)
    gate = claims / 'admission-v1.json'
    original_gate = gate.read_bytes()
    receipt = {'config_repository': policy['repository'], 'config_path': policy['configPath'],
               'config_repository_id': 2, 'config_sha': 'b' * 40, 'config_blob_sha': 'c' * 40,
               'config_sha256': transition.digest(desired_file.read_bytes()),
               'product_repository': intent_install.source_repository(desired), 'product_repository_id': 1,
               'product_sha': revision, 'action': 'apply', 'source_policy': 'test-qualified-exact',
               'workflow_run_id': 9}
    prior = dict(receipt, config_sha='a' * 40, config_blob_sha='9' * 40,
                 config_sha256=transition.digest(transition.canonical(old)), workflow_run_id=8)
    tree = subprocess.check_output(['git', '-C', str(route['trusted']), 'rev-parse', 'HEAD^{tree}'], text=True).strip()
    (route['installed'] / '.relay-source.json').write_text(json.dumps({'revision': revision, 'tree': tree}))
    snapshot = release / 'deployment-config.json'
    snapshot.write_bytes(transition.canonical(old))
    snapshot.chmod(0o600)
    manifest = release / 'artifact-manifest.json'
    manifest.write_text(json.dumps(dict(commit=revision, resolvedRevision=revision, installedRevision=revision,
        gitTree=tree, deploymentConfigSha256=transition.digest(snapshot.read_bytes()), gitConfigReceipt=prior)))
    manifest.chmod(0o640)
    receipt_file = root / 'git-config-receipt.json'
    receipt_file.write_bytes(transition.canonical(receipt))
    receipt_file.chmod(0o600)
    monkeypatch.setattr(sys, 'argv', ['relay-deploy', '--phase', 'install', '--config', str(desired_file),
                                     '--git-config-receipt', str(receipt_file),
                                     '--resolved-revision', revision, '--connection', 'local'])
    args = backend.arguments()
    original_umask = os.umask(0o077)
    try:
        for _ in range(2):
            backend.run(args)
            output = capsys.readouterr().out
            result = json.loads(next(s.split('=', 1)[1] for s in output.splitlines()
                                     if s.startswith('RELAY_INSTALL_RESULT=')))
            assert result['status'] == 'PASS' and result['strategy'] == 'default-model'
            assert json.loads(consumer.read_bytes())['defaultProfile']['cliModelId'] == 'synthetic-new-model'
        marker = json.loads(manifest.read_bytes())['defaultModelTransition']
        backup = config_root / ('consumer-before-' + marker['operationId'] + '.json')
        consumer.write_bytes(backup.read_bytes())
        completed = manifest.read_bytes(), snapshot.read_bytes(), backup.read_bytes()
        with pytest.raises(RuntimeError, match='CONSUMER_PUBLICATION_MODEL_READBACK_CHANGED'):
            backend.run(args)
        output = capsys.readouterr().out
        assert 'RELAY_INSTALL_FAILURE=' in output and 'RELAY_INSTALL_RESULT=' not in output
        assert (manifest.read_bytes(), snapshot.read_bytes(), consumer.read_bytes()) == completed
        assert backup.read_bytes() == consumer.read_bytes() and gate.read_bytes() == original_gate
    finally:
        os.umask(original_umask)
