"""Actual consumer parser, Writer flock and atomic policy publication on Linux."""
import copy
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'deploy'))
import model_consumer

REVISION = 'a' * 40
OPERATION = '12345678-1234-1234-1234-123456789abc'


@pytest.fixture
def installed():
    if sys.platform != 'linux' or os.geteuid() != 0:
        pytest.skip('real root Linux Writer lease')
    with tempfile.TemporaryDirectory(prefix='relay-model-policy-', dir='/root') as temporary:
        root = Path(temporary)
        namespace = 'model-policy-test'
        config_root = root / 'etc' / namespace
        claims = root / 'var/lib' / namespace / 'claims'
        source = root / 'opt' / namespace / 'releases' / REVISION / 'reviewed-source'
        for path in [config_root, claims, source]:
            path.mkdir(parents=True, mode=0o700)
        for directory in ['controller/src', 'consumer', 'contracts/src', 'runtime/src', 'deploy/native-github']:
            shutil.copytree(ROOT / directory, source / directory,
                            ignore=shutil.ignore_patterns('test', 'fixtures', 'test-support'))
        (source / 'reviewer/src').mkdir(parents=True)
        for path in (ROOT / 'reviewer/src').glob('*.json'):
            shutil.copyfile(path, source / 'reviewer/src' / path.name)
        (source / 'deploy').mkdir(exist_ok=True)
        shutil.copyfile(ROOT / 'deploy/writer_lock_lease.py', source / 'deploy/writer_lock_lease.py')
        (source / '.relay-source.json').write_text(json.dumps({'revision': REVISION}))
        (source.parents[2] / 'current').symlink_to(source.parent)
        consumer = json.loads((ROOT / 'consumer/fixtures/example.json').read_text())
        consumer['paths']['claimRoot'] = str(claims)
        config = {'consumer': consumer, 'environment': {'namespace': namespace}}
        desired = copy.deepcopy(config)
        desired['consumer']['defaultProfile']['cliModelId'] = 'synthetic-model-after'
        (config_root / 'consumer.json').write_text(json.dumps(consumer))
        (config_root / 'consumer.json').chmod(0o644)
        lock = claims / 'publication-v2.lock'
        lock.write_bytes(b'')
        lock.chmod(0o600)
        env = {'PATH': '/usr/bin:/bin', 'RELAY_CONSUMER_CONFIG': str(config_root / 'consumer.json'),
               'RELAY_REPOSITORY': consumer['repository']}
        initialized = subprocess.run(['/usr/bin/node', str(source / 'controller/src/admission-cli.mjs'), 'initialize'],
            env=env, capture_output=True, text=True, timeout=30)
        assert initialized.returncode == 0, initialized.stderr
        initial = json.loads(initialized.stdout)
        def apply(value=desired, **options):
            return model_consumer._apply(value, config, REVISION, OPERATION, ROOT,
                root=root, project=lambda c, _: c['consumer'], **options)
        yield dict(root=root, source=source, claims=claims, config_root=config_root, old=config,
                   desired=desired, apply=apply, initial=initial, env=env)


def native_read(installed):
    program = """import {CONSUMER,CONSUMER_DIGEST} from './consumer/consumer.mjs';
console.log(JSON.stringify({profile:CONSUMER.defaultProfile,digest:CONSUMER_DIGEST}));"""
    result = subprocess.run(['/usr/bin/node', '--input-type=module', '-e', program],
        cwd=installed['source'], env=installed['env'], capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def test_live_attempts_continue_and_gate_remains_open_across_publication_replay(installed):
    f = installed
    # Relevant transition has no reason to classify or wait for this running
    # attempt. Its original protected bytes remain unchanged throughout.
    publication_root = f['claims'] / 'publication-v2'
    publication_root.mkdir()
    attempt = publication_root / '123.json'
    attempt_bytes = b'{"original":"active admitted work with frozen model"}'
    attempt.write_bytes(attempt_bytes)
    gate_path = f['claims'] / 'admission-v1.json'
    gate_before = gate_path.read_bytes()
    assert f['apply'](mode='preflight')
    assert not (f['config_root'] / ('consumer-before-' + OPERATION + '.json')).exists()
    assert f['apply']()
    current = native_read(f)
    assert current['profile']['cliModelId'] == 'synthetic-model-after'
    assert current['digest'] == f['initial']['consumerDigest']
    assert gate_path.read_bytes() == gate_before
    assert attempt.read_bytes() == attempt_bytes
    backup = f['config_root'] / ('consumer-before-' + OPERATION + '.json')
    original = backup.read_bytes()
    for _ in range(2):
        assert f['apply']()
        assert backup.read_bytes() == original
        assert gate_path.read_bytes() == gate_before
    assert not list(f['config_root'].glob('*.writer-lease.json'))


def test_original_frozen_envelope_and_concurrent_new_policy_read(installed, monkeypatch):
    f = installed
    fixture = str(ROOT / 'controller/test/fixture.mjs')
    old_program = ('import {currentEnvelope} from ' + json.dumps(fixture)
                   + ';console.log(JSON.stringify(currentEnvelope()));')
    old = subprocess.run(['/usr/bin/node', '--input-type=module', '-e', old_program],
        env=f['env'], capture_output=True, text=True, timeout=30)
    assert old.returncode == 0, old.stderr
    envelope = json.loads(old.stdout)
    p = model_consumer._publisher()
    execute = p._execute
    reader = None
    def concurrent_execute(argv, env, **kwargs):
        nonlocal reader
        result = execute(argv, env, **kwargs)
        if '--input-type=module' in argv and 'createAdmissionControl' in argv[3]:
            reader_program = """import {CONSUMER,CONSUMER_DIGEST} from './consumer/consumer.mjs';
console.log(JSON.stringify({profile:CONSUMER.defaultProfile,digest:CONSUMER_DIGEST}));"""
            reader = subprocess.Popen(['/usr/bin/flock', '-w', '5', str(f['claims'] / 'publication-v2.lock'),
                '/usr/bin/node', '--input-type=module', '-e', reader_program], cwd=f['source'], env=f['env'],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            time.sleep(0.03)
            assert reader.poll() is None, 'concurrent reader bypassed Writer mutex'
        return result
    monkeypatch.setattr(p, '_execute', concurrent_execute)
    monkeypatch.setattr(model_consumer, '_publisher', lambda: p)
    assert f['apply']()
    assert reader is not None
    output, errors = reader.communicate(timeout=10)
    assert reader.returncode == 0, errors
    current = json.loads(output)
    assert current['profile']['cliModelId'] == 'synthetic-model-after'
    assert current['digest'] == envelope['consumerDigest']
    validation = ('import {validateEnvelope} from ' + json.dumps(str(ROOT / 'controller/src/execution-contract.mjs'))
        + ';let s="";for await(const b of process.stdin)s+=b;const e=JSON.parse(s);validateEnvelope(e);'
        + 'console.log(JSON.stringify(e.profile));')
    checked = subprocess.run(['/usr/bin/node', '--input-type=module', '-e', validation],
        env=f['env'], input=old.stdout, capture_output=True, text=True, timeout=30)
    assert checked.returncode == 0, checked.stderr
    assert json.loads(checked.stdout) == envelope['profile']
    assert json.loads(checked.stdout)['cliModelId'] == f['old']['consumer']['defaultProfile']['cliModelId']


def test_killed_holder_stale_receipt_is_reconciled_only_under_original_lock(installed):
    f = installed
    lease = f['config_root'] / ('.consumer-' + OPERATION + '.writer-lease.json')
    holder = subprocess.Popen([sys.executable, '-I', str(f['source'] / 'deploy/writer_lock_lease.py'),
        '--hold', str(f['claims'] / 'publication-v2.lock'), str(lease), OPERATION, REVISION,
        f['initial']['consumerDigest']], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        assert holder.stdout.readline() == b'WRITER_LOCK_READY\n'
        holder.kill(); holder.wait(timeout=10)
        assert lease.exists()
        assert f['apply']()
        assert not lease.exists()
    finally:
        holder.stdin.close(); holder.stdout.close(); holder.stderr.close()


def test_later_full_consumer_transition_can_retire_the_anchor(installed):
    f = installed
    assert f['apply']()
    cli = f['source'] / 'controller/src/admission-cli.mjs'
    operation = OPERATION[:-1] + 'd'
    for args in [('quiesce', '--operation', operation, '--target', REVISION),
                 ('drain-check', '--operation', operation),
                 ('phase', '--operation', operation, '--phase', 'applying')]:
        result = subprocess.run(['/usr/bin/node', str(cli), *args], env=f['env'],
            capture_output=True, text=True, timeout=30)
        assert result.returncode == 0, result.stderr
    desired = copy.deepcopy(f['desired']['consumer'])
    desired['defaultProfile']['effort'] = 'medium'
    path = f['config_root'] / ('.consumer-' + operation + '.desired.json')
    path.write_text(json.dumps(desired)); path.chmod(0o600)
    p = model_consumer._publisher()
    result = p.publish(f['source'], f['config_root'], path, f['claims'], desired['repository'],
        operation, REVISION, boundary=f['root'])
    assert result['status'] == 'PUBLISHED'
    current = native_read(f)
    assert 'executionDigestModel' not in current['profile']
    assert current['digest'] != f['initial']['consumerDigest']
    assert current['profile']['cliModelId'] == 'synthetic-model-after'


def test_real_rename_interruption_recovers_original_operation_and_repeats_safely(installed, monkeypatch):
    f = installed
    p = model_consumer._publisher()
    atomic = p._atomic
    def interrupt(path, raw, mode):
        atomic(path, raw, mode)
        if Path(path).name == 'consumer.json':
            raise RuntimeError('simulated process interruption after durable rename')
    monkeypatch.setattr(p, '_atomic', interrupt)
    monkeypatch.setattr(model_consumer, '_publisher', lambda: p)
    with pytest.raises(RuntimeError, match='interruption'):
        f['apply']()
    assert native_read(f)['profile']['cliModelId'] == 'synthetic-model-after'
    monkeypatch.setattr(p, '_atomic', atomic)
    assert f['apply']()
    assert f['apply']()
    assert native_read(f)['digest'] == f['initial']['consumerDigest']


@pytest.mark.parametrize('change', ['mixed', 'gate', 'anchor', 'missing', 'current', 'legacy', 'unsupported', 'digest'])
def test_preflight_refuses_relevant_uncertainty_without_changing_consumer(installed, change):
    f = installed
    desired = copy.deepcopy(f['desired'])
    if change == 'mixed':
        desired['consumer']['owner'] = 'different-owner'
    elif change == 'anchor':
        desired['consumer']['defaultProfile']['executionDigestModel'] = 'forged'
    elif change == 'gate':
        path = f['claims'] / 'admission-v1.json'
        gate = json.loads(path.read_text())
        gate.update(phase='quiesced', operationId=OPERATION, target=REVISION)
        path.write_text(json.dumps(gate)); path.chmod(0o600)
    elif change == 'missing':
        (f['claims'] / 'admission-v1.json').unlink()
    elif change == 'current':
        path = f['config_root'] / 'consumer.json'
        drift = copy.deepcopy(f['old']['consumer']); drift['owner'] = 'different-owner'
        path.write_text(json.dumps(drift))
    elif change == 'legacy':
        (f['config_root'] / 'serial-pool-compat-v1.json').write_text('{}')
    elif change == 'unsupported':
        path = f['source'] / 'consumer/consumer-config.mjs'
        path.write_text(path.read_text().replace('export function prepareModelConsumer(', 'function prepareModelConsumer('))
    elif change == 'digest':
        path = f['claims'] / 'admission-v1.json'
        gate = json.loads(path.read_text()); gate['consumerDigest'] = 'f' * 64
        path.write_text(json.dumps(gate)); path.chmod(0o600)
    before = (f['config_root'] / 'consumer.json').read_bytes()
    assert f['apply'](desired, mode='preflight') is False
    assert (f['config_root'] / 'consumer.json').read_bytes() == before
    assert not (f['config_root'] / ('consumer-before-' + OPERATION + '.json')).exists()
