#!/usr/bin/env python3
"""Interrupt actual ordinary effects and exercise original Recover/linked Repair.

Run only in an exclusively owned, already installed systemd TEST fixture.
Provider answers and Runner SDK remain the declared #119 local models. Source
variants are committed TEST inputs, never patches to an active installed tree.
"""
import argparse
import copy
import fcntl
import importlib.util
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time


HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('native_measurement', HERE / 'measure_native_apply.py')
measurement = importlib.util.module_from_spec(spec)
spec.loader.exec_module(measurement)
fixture = measurement.fixture
ROOT = Path('/qualification-f21/interruptions')
PAUSE = Path('/qualification-f21/pause-runtime-proof')
CHECKPOINT = Path('/qualification-f21/runtime-proof-checkpoint')


def retained(name):
    raw = fixture.PENDING.read_bytes()
    inputs = fixture.PENDING.with_name(fixture.PENDING.name + '.inputs.json').read_bytes()
    value = json.loads(raw)
    frame = json.loads(inputs)
    assert frame['operationId'] == value['operationId'] or value['schemaVersion'] == '3'
    fixture.write(ROOT / (name + '-operation.json'), raw)
    fixture.write(ROOT / (name + '-inputs.json'), inputs)
    return value, raw, inputs


def invocation(source, config, proof, *arguments):
    return list(map(str, [sys.executable, source / 'deploy/relay-deploy.py', '--config', config,
        '--connection', 'local', '--log-root', fixture.ROOT / 'installer-private-logs',
        '--git-config-receipt', proof, *arguments]))


def cancel(source, config, proof, name, predicate, *arguments):
    fixture.accepted(source)
    output = ROOT / (name + '.log')
    with output.open('w') as stream:
        process = subprocess.Popen(invocation(source, config, proof, *arguments), stdout=stream,
            stderr=subprocess.STDOUT, env={**os.environ, 'PATH': fixture.FIXTURE_PATH,
                                          'PYTHONDONTWRITEBYTECODE': '1'})
        try:
            deadline = time.monotonic() + 600
            while not predicate():
                assert process.poll() is None and time.monotonic() < deadline, 'Inspect ' + str(output)
                time.sleep(0.02)
            assert process.poll() is None
            checkpoint = fixture.observe()
            if '--ordinary-apply' in arguments:
                # The actual ordinary process still owns the same physical
                # pool mutex after publication, so another reconcile cannot
                # cross the mutable-readback/effect interval.
                mutex = Path('/var/lib/codex-relay-pools') / fixture.POOL / 'pool.lock'
                with mutex.open('rb') as lock:
                    try:fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    except BlockingIOError:checkpoint['physicalPoolMutexHeld'] = True
                    else:raise AssertionError('Ordinary Apply released pool.lock before final readback')
            process.send_signal(signal.SIGTERM)
            assert process.wait(timeout=60) != 0
        finally:
            if process.poll() is None:
                process.send_signal(signal.SIGTERM)
                process.wait(timeout=60)
    value, raw, inputs = retained(name)
    assert value['target_head'] == fixture.identity(source)['revision']
    assert value['configSha256'] == measurement.sha(config.read_bytes())
    fixture.write(ROOT / (name + '-checkpoint.json'), json.dumps(checkpoint, sort_keys=True, indent=2))
    print('NATIVE_AVAILABLE_INTERRUPTED=' + name, flush=True)
    return value, raw, inputs


def recover(source, config, proof, name, operation, original_inputs):
    fixture.accepted(source)
    result = fixture.installer(source, config, name, '--phase', 'install',
        '--git-config-receipt', str(proof), '--authorize-install-recovery',
        '--install-recovery-operation', operation['operationId'],
        '--install-recovery-target', operation['target_head'])
    assert ('operation=' + operation['operationId']) in result.stdout
    assert not fixture.PENDING.exists() and fixture.selected() == operation['target_head']
    assert (fixture.INSTALL / 'current/deployment-config.json').read_bytes() == config.read_bytes()
    assert json.loads(original_inputs)['data']['configRaw'].encode() == config.read_bytes()
    from native_maintenance import desired_service_intent, service
    from config import loads
    for unit, intent in desired_service_intent(operation, loads(config.read_text(), source)).items():
        observed = service(unit)
        assert (observed['ActiveState'] == 'active') == intent['active']
        assert (observed['UnitFileState'] in ['enabled', 'enabled-runtime']) == intent['enabled']
    return {'operationId': operation['operationId'], 'target': operation['target_head'],
            'originalInputsSha256': measurement.sha(original_inputs), 'serviceIntentPreserved': True}


def exercise(source, config_path):
    fixture.require_container()
    candidate = fixture.require_source(source)
    assert fixture.STATE.exists() and not fixture.PENDING.exists() and not ROOT.exists()
    ROOT.mkdir(mode=0o700)
    sys.path.insert(0, str(source / 'deploy'))
    config = json.loads(config_path.read_bytes())
    changed = copy.deepcopy(config)
    changed['consumer']['repositoryAppServerTargets'][fixture.REPOSITORY]['projectRoot'] += '-interrupted'
    configured = fixture.config_file('f21-interrupted-config', changed)
    proof, evidence = measurement.receipt(source, configured, 751)
    consumer = Path('/etc') / fixture.NAMESPACE / 'consumer.json'
    desired_root = changed['consumer']['repositoryAppServerTargets'][fixture.REPOSITORY]['projectRoot']
    def config_published():
        return fixture.PENDING.exists() and json.loads(consumer.read_bytes())['repositoryAppServerTargets'][fixture.REPOSITORY]['projectRoot'] == desired_root
    pending, raw, inputs = cancel(source, configured, proof, 'configuration-leaf', config_published,
                                 '--phase', 'install', '--ordinary-apply')
    assert pending['schemaVersion'] == '2'
    assert json.loads(inputs)['data']['receipt'] == evidence
    config_recovery = recover(source, configured, proof, 'f21-config-original-recover', pending, inputs)

    component = fixture.clone(source, 'f21-interrupted-component')
    wrapper = component / 'deploy/ansible/roles/relay_runtime/templates/relay-native-maintenance.j2'
    wrapper.write_text(wrapper.read_text().replace('exec /usr/bin/python3',
        'if [ -e /qualification-f21/pause-runtime-proof ]; then\n'
        '  printf "%s\\n" after-current > /qualification-f21/runtime-proof-checkpoint\n'
        '  while [ -e /qualification-f21/pause-runtime-proof ]; do sleep 1; done\n'
        'fi\nexec /usr/bin/python3', 1))
    measurement.commit(component, 'Declare installed runtime proof cancellation checkpoint')
    component_proof, _ = measurement.receipt(component, configured, 752)
    fixture.write(PAUSE, 'Explicit TEST cancellation checkpoint.\n')
    CHECKPOINT.unlink(missing_ok=True)
    pending, raw, inputs = cancel(component, configured, component_proof, 'component-after-current',
        CHECKPOINT.exists, '--phase', 'install', '--ordinary-apply')
    assert fixture.selected() == fixture.identity(component)['revision']
    PAUSE.unlink()
    component_recovery = recover(component, configured, component_proof,
                                'f21-component-original-recover', pending, inputs)

    broken = fixture.clone(component, 'f21-unfinishable-component')
    fault = broken / 'deploy/ansible/roles/relay_runtime/templates/relay-native-maintenance.j2'
    fault.write_text(fault.read_text().replace('exec /usr/bin/python3', 'exit 74 # Declared unfinishable TEST target\nexec /usr/bin/python3', 1))
    measurement.commit(broken, 'Declare unfinishable runtime proof target')
    broken_proof, _ = measurement.receipt(broken, configured, 753)
    fixture.accepted(broken)
    failed = fixture.installer(broken, configured, 'f21-unfinishable-apply', '--phase', 'install',
        '--ordinary-apply', '--git-config-receipt', str(broken_proof), success=False)
    assert failed.returncode and fixture.PENDING.exists() and fixture.selected() == fixture.identity(broken)['revision']
    failed_value, failed_raw, failed_inputs = retained('unfinishable-original')
    failed_recover = fixture.installer(broken, configured, 'f21-unfinishable-recover', '--phase', 'install',
        '--git-config-receipt', str(broken_proof), '--authorize-install-recovery',
        '--install-recovery-operation', failed_value['operationId'],
        '--install-recovery-target', failed_value['target_head'], success=False)
    assert failed_recover.returncode and fixture.PENDING.read_bytes() == failed_raw
    assert fixture.PENDING.with_name(fixture.PENDING.name + '.inputs.json').read_bytes() == failed_inputs
    fixture.write(PAUSE, 'Separately authorized linked Repair interruption.\n')
    CHECKPOINT.unlink(missing_ok=True)
    repair_args = fixture.repair_arguments(failed_value['operationId'], component, configured)
    correction, correction_raw, original_inputs = cancel(component, configured, component_proof,
        'linked-repair-after-current', CHECKPOINT.exists, *repair_args)
    assert correction['schemaVersion'] == '3' and correction['operationId'] != failed_value['operationId']
    assert correction['repair']['failedRecordRaw'].encode() == failed_raw and original_inputs == failed_inputs
    PAUSE.unlink()
    fixture.accepted(component, failed_value['target_head'])
    repaired = fixture.installer(component, configured, 'f21-linked-repair-resume',
        '--git-config-receipt', str(component_proof),
        *fixture.repair_arguments(failed_value['operationId'], component, configured, correction['operationId']))
    repair_receipt = fixture.receipt(repaired)
    assert repair_receipt['operationId'] == correction['operationId']
    assert repair_receipt['failedOperationId'] == failed_value['operationId']
    archive = fixture.PENDING.with_name(fixture.PENDING.name + '.repair-' + correction['operationId'] + '.json')
    archived = json.loads(archive.read_bytes())
    assert archived['repair']['failedRecordRaw'].encode() == failed_raw
    assert archived['repair']['failedInputsRaw'].encode() == failed_inputs
    assert not fixture.PENDING.exists()

    maintenance = fixture.clone(component, 'f21-interrupted-runner-maintenance')
    unit = maintenance / 'deploy/ansible/roles/relay_runner/templates/relay-managed-pool.service.j2'
    unit.write_text(unit.read_text().replace('[Service]\n', '[Service]\nEnvironment=NATIVE_F21_INTERRUPTED_MAINTENANCE=1\n', 1))
    measurement.commit(maintenance, 'Declare actual Runner maintenance interruption input')
    maintenance_proof, _ = measurement.receipt(maintenance, configured, 754)
    fixture.accepted(maintenance)
    before = measurement.pids(changed)
    refusal = fixture.installer(maintenance, configured, 'f21-maintenance-ordinary-refusal', '--phase', 'install',
        '--ordinary-apply', '--git-config-receipt', str(maintenance_proof), success=False)
    assert refusal.returncode and not fixture.PENDING.exists() and before == measurement.pids(changed)
    from managed_pool import pool_contract
    from config import loads
    contract = pool_contract(loads(configured.read_text(), maintenance))
    members = contract['members'][:contract['desiredCapacity']]
    pool_file = Path('/var/lib/codex-relay-pools') / fixture.POOL / 'pool.json'
    def pool_stopped():
        state = json.loads(pool_file.read_bytes())
        return fixture.PENDING.exists() and state.get('maintenance') is not None and all(
            fixture.run(['systemctl', 'is-active', member['service']], success=False).stdout.strip() == 'inactive'
            for member in members)
    pending, raw, inputs = cancel(maintenance, configured, maintenance_proof, 'runner-paused',
                                 pool_stopped, '--phase', 'install')
    maintenance_recovery = recover(maintenance, configured, maintenance_proof,
                                  'f21-maintenance-original-recover', pending, inputs)
    for member in members:
        assert 'NATIVE_F21_INTERRUPTED_MAINTENANCE=1' in (Path('/etc/systemd/system') / member['service']).read_text()
        assert fixture.run(['systemctl', 'is-active', member['service']]).stdout.strip() == 'active'
    report = {'candidate': candidate, 'configRecovery': config_recovery,
        'componentRecovery': component_recovery, 'maintenanceRecovery': maintenance_recovery,
        'repair': repair_receipt, 'originalFailedOperation': failed_value['operationId'],
        'retainedFailedRecordSha256': measurement.sha(failed_raw),
        'retainedFailedInputsSha256': measurement.sha(failed_inputs), 'final': fixture.observe(),
        'real': ['public installer cancellation and child cleanup', 'durable input and operation records',
                 'effective configuration leaf', 'current pointer', 'Ansible/systemd/official CLI/runtime proof',
                 'unchanged original UUID/target/raw inputs/service intent on Recover',
                 'separately authorized linked Repair and interrupted same-correction continuation'],
        'modeled': ['GitHub App/config/source authorization', 'Runner distribution/SDK/registration'],
        'limits': ['administrative recovery transport is outside affected Runners',
                   'no live workflow dispatch or production effect']}
    fixture.write(ROOT / 'report.json', json.dumps(report, indent=2, sort_keys=True))
    print('NATIVE_AVAILABLE_INTERRUPTION_RECOVERY_REPAIR_PASS=' + str(ROOT / 'report.json'), flush=True)


def historical_upgrade(source):
    """Reconstruct the accepted legacy boundary; retain a separate real Broker."""
    fixture.require_container()
    candidate = fixture.require_source(source)
    sys.path.insert(0, str(source / 'deploy'))
    from config import loads, compile_inputs
    from native_github_lifecycle import Installation
    config, config_path = fixture.prepare(source, legacy=True)
    ROOT.mkdir(mode=0o700, parents=True)
    values = compile_inputs(loads(config_path.read_text(), source))
    original = json.loads((fixture.INSTALL / 'current/deployment-config.json').read_bytes())['consumer']
    original_refs = sorted(fixture.REPOSITORY + '/' + original[key] + '@refs/heads/' + original['baseBranch']
                           for key in ['routingWorkflow', 'recoveryWorkflow'])
    assert len(set(original_refs)) == 2
    acl = fixture.EXTERNAL / 'selected-workflows.json'
    fixture.write(acl, json.dumps(original_refs))
    namespace = 'codex-relay-native-github'
    fixture.write(Path('/etc/systemd/system') / (namespace + '-native-github-broker.service.d/fixture-ca.conf'),
        '[Service]\nEnvironment=NODE_EXTRA_CA_CERTS=/usr/local/share/ca-certificates/relay-native-qualification.crt\n', 0o644)
    payload = {'namespace': namespace, 'revision': candidate['revision'], 'source': str(source),
        'enabled': True, 'default': False, 'adoptLegacy': False, 'users': ['root'],
        'apps': {role: {'appId': str(values['relay_' + role + '_app_id']),
            'installationId': str(values['relay_' + role + '_app_installation_id']),
            'privateKeyFile': values['relay_' + role + '_credential_key_file'],
            'repositories': [fixture.REPOSITORY]} for role in ['writer', 'reviewer']}}
    separate = Installation(payload)
    separate.reconcile()
    separate.verify()
    unit = namespace + '-native-github-broker.service'
    before_pid = fixture.run(['systemctl', 'show', unit, '--property=MainPID', '--value']).stdout.strip()
    before_files = {str(path): measurement.sha(path.read_bytes())
                    for path in [separate.descriptor, separate.config]}
    result = fixture.installer(source, config_path, 'f21-direct-historical-upgrade', '--phase', 'install')
    operations = re.findall(r'(?m)^RELAY_DEPLOYMENT_RESULT=PASS;phase=install;runtime=native;revision=[a-f0-9]{40};operation=([a-f0-9-]{36})$', result.stdout)
    assert len(operations) == 1 and not fixture.PENDING.exists() and fixture.selected() == candidate['revision']
    retired = Path('/var/lib') / fixture.NAMESPACE / 'retired-runtime' / fixture.LEGACY
    archived = json.loads((retired / 'manifest.json').read_bytes())
    for row in archived['files']:
        assert measurement.sha((retired / row['archivePath']).read_bytes()) == row['sha256']
    separate.verify()
    assert before_pid == fixture.run(['systemctl', 'show', unit, '--property=MainPID', '--value']).stdout.strip()
    assert before_files == {str(path): measurement.sha(path.read_bytes())
                            for path in [separate.descriptor, separate.config]}
    assert json.loads(acl.read_bytes()) == original_refs, 'Upgrade must not withdraw the original ACL'
    # This separate owner action is modeled only after the original operation
    # settles. No installer step changes a real or modeled GitHub group ACL.
    settled_refs = sorted({ref for refs in values['relay_general_runner_pool']['workflowRefsByRepository'].values()
                           for ref in refs})
    fixture.write(acl, json.dumps(settled_refs))
    fixture.run(['systemctl', 'start', fixture.NAMESPACE + '-app-server.service',
                 fixture.NAMESPACE + '-app-server-control.socket'])
    fixture.installer(source, config_path, 'f21-direct-upgrade-post-check', '--phase', 'post-check')
    apps = fixture.broker_clients(config)
    report = {'candidate': candidate, 'baseline': json.loads(fixture.STATE.read_bytes())['baseline'],
        'operationId': operations[0], 'retiredManifestSha256': measurement.sha((retired / 'manifest.json').read_bytes()),
        'archivedFiles': len(archived['files']), 'apps': apps, 'final': fixture.observe(),
        'generalWorkflowAcl': {'heldThroughOriginalUpgrade': original_refs,
            'afterSeparateModeledOwnerWithdrawal': settled_refs, 'liveMutation': False},
        'separateBroker': {'pid': before_pid, 'files': before_files, 'preserved': True},
        'distributions': fixture.distributions(source),
        'limits': ['legacy state reconstructed from exact accepted e75 source, not a rerun of historical Rust installation',
                   'original full historical installation proof reused from accepted #414',
                   'separate Broker is actual accepted Native component code with modeled GitHub App responses',
                   'GitHub authorization and Runner SDK/registration modeled; no live dispatch or PROD']}
    fixture.write(ROOT / 'historical-upgrade-report.json', json.dumps(report, indent=2, sort_keys=True))
    print('NATIVE_F21_DIRECT_HISTORICAL_UPGRADE_PASS=' + str(ROOT / 'historical-upgrade-report.json'), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--disposable-test', action='store_true', required=True)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--config', type=Path)
    parser.add_argument('--action', choices=['interruptions', 'upgrade'], default='interruptions')
    args = parser.parse_args()
    source = args.source.resolve(strict=True)
    if args.action == 'upgrade':historical_upgrade(source)
    else:
        assert args.config is not None, '--config is required for installed interruptions'
        exercise(source, args.config.resolve(strict=True))


if __name__ == '__main__':main()
