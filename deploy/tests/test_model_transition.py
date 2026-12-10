"""Crash each durable boundary of a model transition under real kernel locks."""
import fcntl
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'deploy'))
import model_transition as transition


@pytest.fixture
def host(monkeypatch):
    if os.getuid() != 0:
        pytest.skip('installed metadata is root-owned')
    # The real atomic writer rejects writable ancestors. Keep this disposable
    # fixture beneath a protected directory just as the installed paths are.
    with tempfile.TemporaryDirectory(dir='/root', prefix='relay-model-test-') as directory:
        root = Path(directory)
        revision = 'a' * 40
        release = root / 'opt/relay-test/releases' / revision
        source = release / 'reviewed-source'
        source.mkdir(parents=True)
        (release.parent.parent / 'current').symlink_to(release)
        state = root / 'var/lib'
        state.mkdir(parents=True)
        lock = state / 'relay-test-deployment.lock'
        mutex = root / 'run/relay-test/production-operation.lock'
        mutex.parent.mkdir(parents=True)
        mutex.touch(mode=0o600)
        operation = lock.with_name('relay-test-production-operation.json')
        config = {'environment': {'namespace': 'relay-test'},
                  'consumer': {'defaultProfile': {'cliModelId': 'new'}}}
        old = transition.previous_config(config, 'old')
        receipt = {'action': 'apply', 'config_sha': 'b' * 40, 'config_blob_sha': 'c' * 40,
                   'config_sha256': 'd' * 64, 'source_policy': 'accepted-main', 'product_sha': revision,
                   'config_repository': 'demo/config', 'config_repository_id': 2, 'config_path': 'test.json',
                   'product_repository': 'demo/product', 'product_repository_id': 1, 'workflow_run_id': 8}
        prior = dict(receipt, config_sha='e' * 40, config_blob_sha='f' * 40, config_sha256='1' * 64,
                     workflow_run_id=7)
        snapshot = release / 'deployment-config.json'
        manifest = release / 'artifact-manifest.json'
        snapshot.write_bytes(transition.canonical(old))
        snapshot.chmod(0o600)
        tree = '3' * 40
        (source / '.relay-source.json').write_text(json.dumps({'revision': revision, 'tree': tree}))
        manifest.write_text(json.dumps(dict(commit=revision, resolvedRevision=revision,
            installedRevision=revision, gitTree=tree, deploymentConfigSha256=transition.digest(snapshot.read_bytes()),
            gitConfigReceipt=prior, installationState={'schemaVersion': 1, 'stage': 'ready',
                                                       'pairSha256': transition.pair_digest(prior)})))
        manifest.chmod(0o640)
        fixture = SimpleNamespace(config=config, old=old, operation=operation, snapshot=snapshot,
                                  manifest=manifest, receipt=receipt, active='old', stop=None)
        events = []
        fixture.events = events
        atomic = transition.stage_helper(ROOT).atomic

        def write(path, raw, mode):
            atomic(path, raw, mode)
            events.append(path.name)
            if fixture.stop == path.name:
                raise InterruptedError

        def policy(desired, previous, rev, op, source_root, *, mode='publish'):
            assert rev == revision and previous == old and desired == config
            backup = root / 'etc/relay-test' / ('consumer-before-' + op + '.json')
            if mode == 'preflight':
                return fixture.active == 'old' and not backup.exists()
            if mode == 'completed':
                return fixture.active == 'new' and backup.exists()
            backup.parent.mkdir(parents=True, exist_ok=True)
            backup.write_bytes(transition.canonical(old['consumer']))
            backup.chmod(0o600)
            assert transition.decode(operation.read_bytes())['operationId'] == op
            fixture.active = 'new'
            events.append('writer')
            if fixture.stop == 'writer':
                raise InterruptedError
            return True

        monkeypatch.setitem(sys.modules, 'model_consumer', SimpleNamespace(apply_model_consumer=policy,
                                                                     verify_installed_model_route=lambda *a, **k: None))
        monkeypatch.setattr(transition, 'stage_helper', lambda _: SimpleNamespace(atomic=write))
        with lock.open('w') as guard:
            lock.chmod(0o600)
            fcntl.flock(guard, fcntl.LOCK_EX)
            fixture.run = lambda: transition.try_transition(config, revision, receipt, ROOT, guard.fileno(), root=root)
            fixture.guard = guard
            yield fixture


@pytest.mark.parametrize('point', ['relay-test-production-operation.json', 'writer', 'deployment-config.json',
                                   'artifact-manifest.json'])
def test_recover_original_operation_after_each_publication(host, point):
    host.stop = point
    with pytest.raises(InterruptedError):
        host.run()
    original = host.operation.read_bytes()
    receipt = transition.decode(original)['receipt']
    if point == 'deployment-config.json':
        assert transition.decode(host.snapshot.read_bytes()) == host.config
        assert transition.decode(host.manifest.read_bytes())['gitConfigReceipt'] != receipt

    # A new dispatch can continue only the same frozen config/product pair.
    host.receipt['config_sha'] = '8' * 40
    with pytest.raises(ValueError):
        host.run()
    assert host.operation.read_bytes() == original
    host.receipt['config_sha'] = receipt['config_sha']
    host.receipt['workflow_run_id'] += 1
    host.stop = None
    assert host.run() == receipt
    final = transition.decode(host.manifest.read_bytes())
    assert host.active == 'new' and not host.operation.exists()
    assert final['gitConfigReceipt'] == receipt
    assert final['deploymentConfigSha256'] == transition.digest(host.snapshot.read_bytes())
    assert final['installationState']['pairSha256'] == transition.pair_digest(receipt)
    assert host.run() == receipt  # acknowledgement loss does not start a second operation
    assert host.events.count('relay-test-production-operation.json') == 1


def test_refuse_damaged_split_without_restarting(host):
    host.stop = 'deployment-config.json'
    with pytest.raises(InterruptedError):
        host.run()
    original = host.operation.read_bytes()
    host.manifest.write_bytes(host.manifest.read_bytes() + b' ')
    with pytest.raises(ValueError):
        host.run()
    assert host.operation.read_bytes() == original


def test_mixed_delta_and_foreign_record_stay_with_existing_classifier(host):
    host.config['consumer']['unrelated'] = 1
    assert host.run() is None and not host.events
    host.operation.write_text('{"phase":"apply"}')
    host.operation.chmod(0o600)
    assert host.run() is None and not host.events


def test_lost_host_lock_refuses_before_mutation(host):
    fcntl.flock(host.guard, fcntl.LOCK_UN)
    with pytest.raises(ValueError):
        host.run()
    assert not host.events


def test_split_without_original_record_refuses_full_fallback(host):
    host.stop = 'deployment-config.json'
    with pytest.raises(InterruptedError):
        host.run()
    host.operation.unlink()
    with pytest.raises(ValueError):
        host.run()
    assert host.events.count('relay-test-production-operation.json') == 1


def test_changed_operation_refuses_before_second_write(host):
    host.stop = 'writer'
    with pytest.raises(InterruptedError):
        host.run()
    damaged = transition.decode(host.operation.read_bytes())
    damaged['phase'] = 'apply'
    host.operation.write_bytes(transition.canonical(damaged))
    with pytest.raises(ValueError):
        host.run()
    assert host.events == ['relay-test-production-operation.json', 'writer']


def test_completed_acknowledgement_needs_the_original_backup(host):
    receipt = host.run()
    assert receipt == host.receipt
    op = transition.decode(host.manifest.read_bytes())['defaultModelTransition']['operationId']
    backup = host.snapshot.parents[4] / 'etc/relay-test' / ('consumer-before-' + op + '.json')
    backup.unlink()
    with pytest.raises(FileNotFoundError):
        host.run()
    assert host.events.count('relay-test-production-operation.json') == 1


def test_missing_optional_renderer_falls_back_only_before_reservation(host, monkeypatch):
    def missing(*args, **kwargs):
        raise ModuleNotFoundError(name='jinja2')

    component = sys.modules['model_consumer']
    with monkeypatch.context() as patch:
        patch.setattr(component, 'verify_installed_model_route', missing)
        assert host.run() is None and not host.events
    host.stop = 'writer'
    with pytest.raises(InterruptedError):
        host.run()
    original = host.operation.read_bytes()
    monkeypatch.setattr(component, 'verify_installed_model_route', missing)
    with pytest.raises(ModuleNotFoundError):
        host.run()
    assert host.operation.read_bytes() == original
