#!/usr/bin/env python3
"""#426 installed qualification in fresh exclusively owned systemd TEST.

Reuses the #119/F2.1 installer, external-provider and interruption drivers.
GitHub answers and Runner SDK/job assignment remain explicit models.
"""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent


def module(name, filename):
    spec = importlib.util.spec_from_file_location(name, HERE / filename)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


measurement = module('retirement_measurement', 'measure_native_apply.py')
fixture = measurement.fixture
BASELINE = 'd1c8a997a0aafcf7c3aca5d91959cee744356be5'


def single(source):
    fixture.require_container()
    fixture.require_source(source)
    original = fixture.configuration
    def configured(selected):
        value = original(selected)
        value['consumer']['generalRunnerPool']['desiredCapacity'] = 1
        value['consumer']['projectRootRefreshRepositories'] = [fixture.REPOSITORY]
        value['environment']['projectRootRefreshRunner'] = {
            'user': 'relay-test-refresh', 'name': 'relay-test-refresh', 'group': 'isolated-refresh',
            'label': 'relay-test-refresh', 'workflowRestriction': 'repositories'}
        value['environment']['localApply'] = {'source': 'git',
            'repository': 'example-org/f22-config', 'configPath': 'prod/relay.json',
            'poolReservation': 'same-run-v1'}
        return value
    fixture.configuration = configured
    config, config_path = fixture.prepare(source, legacy=False)
    assert 'runner' not in config['environment']
    measurement.REPORT_ROOT.mkdir(mode=0o700)
    measurement.install(source, config_path, 'single-fresh-install', 801)
    fixture.run(['systemctl', 'start', fixture.NAMESPACE + '-app-server.service',
                 fixture.NAMESPACE + '-app-server-control.socket'])
    fixture.dedicated_absent()
    fixture.broker_clients(config)
    available = module('retirement_available', 'qualify_native_available.py')
    available.coupled(source, config_path)
    interruptions = module('retirement_interruptions', 'qualify_native_available_interruptions.py')
    changed = fixture.ROOT / 'f21-coupled-bounded-config.json'
    interruptions.exercise(source, changed)
    fixture.dedicated_absent()
    report = {'source': fixture.identity(source), 'capacity': 1,
        'ordinary': str(measurement.REPORT_ROOT / 'coupled-report.json'),
        'recoveryAndRepair': str(interruptions.ROOT / 'report.json'),
        'dedicated': fixture.dedicated_absent(),
        'real': ['installer/Ansible/systemd/Unix identity', 'official CLI and both App Servers',
                 'Broker and installed clients', 'primary process/cgroup and pool mutex',
                 'exact installed pair', 'original Recover and linked Repair while sole listener is stopped'],
        'modeled': ['GitHub App/config/source/job responses', 'Runner SDK and assignment into cgroup'],
        'limits': ['no actual GitHub dispatch/queue/fairness/utilization proof',
                   'paired refresh executes after Apply through actual owning interface; queue is not measured',
                   'no consumer migration or live pool reduction']}
    fixture.write(measurement.REPORT_ROOT / 'single-general-report.json',
                  json.dumps(report, indent=2, sort_keys=True))
    print('NATIVE_SINGLE_GENERAL_PASS=' + str(measurement.REPORT_ROOT / 'single-general-report.json'))


def upgrade(source):
    fixture.require_container()
    fixture.require_source(source)
    baseline = Path('/qualification-f22-baseline')
    assert not baseline.exists()
    fixture.run(['git', 'clone', '--no-hardlinks', source, baseline])
    fixture.git(baseline, 'checkout', '--detach', BASELINE)
    config, path = fixture.prepare(baseline, legacy=False)
    fixture.installer(baseline, path, 'old-topology-install', '--phase', 'install')
    fixture.installer(baseline, path, 'old-topology-register', '--phase', 'runner-register',
        '--authorize-runner-register', input_data='synthetic-registration-token\n')
    fixture.installer(baseline, path, 'old-topology-enable', '--phase', 'runner-enable',
        '--authorize-runner-enable')
    unit = fixture.NAMESPACE + '-runner.service'
    def service():
        result = fixture.run(['systemctl', 'show', unit,
            '--property=LoadState,ActiveState,MainPID,UnitFileState'])
        return dict(row.split('=', 1) for row in result.stdout.splitlines() if '=' in row)
    before = service()
    assert before['ActiveState'] == 'active' and before['MainPID'] != '0'
    registration = (fixture.INSTALL / 'runner/.runner').read_bytes()
    fixture.accepted(source, BASELINE)
    # The unrelated-cutover refusal uses the actual old installer operation,
    # including byte-identical record/input evidence. It never fabricates a UUID.
    broken = fixture.clone(baseline, 'pre426-pending', fault='product')
    fixture.accepted(broken, BASELINE, fixture.identity(source)['revision'])
    failed = fixture.installer(broken, path, 'old-operation-failure', '--phase', 'install', success=False)
    assert failed.returncode and fixture.PENDING.exists()
    pending_raw = fixture.PENDING.read_bytes()
    inputs_path = fixture.PENDING.with_name(fixture.PENDING.name + '.inputs.json')
    inputs_raw = inputs_path.read_bytes()
    refusal = fixture.installer(source, path, 'unrelated-cutover-refused', '--phase', 'install', success=False)
    assert refusal.returncode and fixture.PENDING.read_bytes() == pending_raw
    assert inputs_path.read_bytes() == inputs_raw and fixture.selected() == BASELINE
    correction_refused = fixture.installer(source, path, 'cross-version-repair-refused',
        *fixture.repair_arguments(json.loads(pending_raw)['operationId'], source, path), success=False)
    assert correction_refused.returncode and 'REPAIR_LEGACY_PRODUCTION_REQUIRES_FROZEN_INSTALLER' in (
        correction_refused.stdout + correction_refused.stderr)
    assert fixture.PENDING.read_bytes() == pending_raw and inputs_path.read_bytes() == inputs_raw
    target_release = fixture.INSTALL / 'releases' / json.loads(pending_raw)['target_head']
    target_manifest = (target_release / 'artifact-manifest.json').read_bytes()
    pool_file = Path('/var/lib/codex-relay-pools') / fixture.POOL / 'pool.json'
    pool_before = pool_file.read_bytes()
    preparation_refused = fixture.installer(source, target_release / 'deployment-config.json',
        'cross-version-reservation-preparation-refused', '--phase', 'prepare-reservation-recovery',
        '--authorize-install-recovery', '--install-recovery-operation', json.loads(pending_raw)['operationId'],
        '--install-recovery-target', json.loads(pending_raw)['target_head'],
        '--expected-installed-head', fixture.selected(), success=False)
    assert preparation_refused.returncode and 'RESERVATION_RECOVERY_LEGACY_PRODUCTION_REQUIRES_FROZEN_HELPER' in (
        preparation_refused.stdout + preparation_refused.stderr)
    assert fixture.PENDING.read_bytes() == pending_raw and inputs_path.read_bytes() == inputs_raw
    assert (target_release / 'artifact-manifest.json').read_bytes() == target_manifest
    assert pool_file.read_bytes() == pool_before
    # This intentionally unfinishable target needs an explicit linked correction,
    # using the accepted #119 root interface rather than a new recovery route.
    pending = json.loads(pending_raw)
    fixture.accepted(baseline, pending['target_head'])
    fixed = fixture.installer(baseline, path, 'old-operation-linked-repair',
        *fixture.repair_arguments(pending['operationId'], baseline, path))
    assert fixture.receipt(fixed)['failedOperationId'] == pending['operationId']
    fixture.accepted(source, BASELINE)
    before = service()
    fixture.installer(source, path, 'upgrade-with-retained-runner', '--phase', 'install')
    assert service()['MainPID'] == before['MainPID']
    assert (fixture.INSTALL / 'runner/.runner').read_bytes() == registration
    manifest = json.loads((fixture.INSTALL / 'current/artifact-manifest.json').read_bytes())
    assert manifest['nativeServices'] == {}
    sys.path.insert(0, str(source / 'deploy'))
    from native_inventory import legacy_production_status
    assert legacy_production_status(fixture.NAMESPACE, unit)['state'] == 'retained-active'
    # Actual reversible TEST operator steps. No product retirement API is added.
    checkpoint = fixture.ROOT / 'retirement-stopped'
    process = subprocess.Popen(['/bin/bash', '-euc',
        'systemctl stop "$1"; systemctl disable "$1"; touch "$2"; sleep 600',
        'retirement-test', unit, str(checkpoint)], start_new_session=True)
    deadline = time.monotonic() + 30
    while not checkpoint.exists():
        assert process.poll() is None and time.monotonic() < deadline
        time.sleep(0.1)
    os.killpg(process.pid, signal.SIGTERM)
    process.wait(timeout=10)
    assert legacy_production_status(fixture.NAMESPACE, unit)['state'] == 'retained-inactive'
    fixture.installer(source, path, 'repeat-preserves-stopped-runner', '--phase', 'install')
    assert service()['ActiveState'] == 'inactive'
    assert (fixture.INSTALL / 'runner/.runner').read_bytes() == registration
    fixture.run(['systemctl', 'enable', '--now', unit])
    assert service()['ActiveState'] == 'active'
    fixture.run(['systemctl', 'stop', unit])
    fixture.run(['systemctl', 'disable', unit])
    # Interrupt after unit withdrawal: surviving exact package/registration and
    # rights are restoration evidence. Re-read state; current Apply cannot recreate it.
    unit_path = Path('/etc/systemd/system') / unit
    original_unit = unit_path.read_bytes()
    unit_path.unlink()
    fixture.run(['systemctl', 'daemon-reload'])
    assert legacy_production_status(fixture.NAMESPACE, unit)['state'] == 'partially-retired'
    fixture.installer(source, path, 'repeat-preserves-partial-retirement', '--phase', 'install')
    assert not unit_path.exists()
    assert (fixture.INSTALL / 'runner/.runner').read_bytes() == registration
    fixture.write(unit_path, original_unit, 0o644)
    fixture.run(['systemctl', 'daemon-reload'])
    assert legacy_production_status(fixture.NAMESPACE, unit)['state'] == 'retained-inactive'
    report = {'source': fixture.identity(source), 'baseline': BASELINE,
        'oldPendingCutoverRefused': True, 'crossVersionRepairRefusedBeforeMutation': True,
        'crossVersionPreparationRefusedBeforeMutation': True,
        'oldRecordSha256': fixture.digest(pending_raw),
        'oldInputsSha256': fixture.digest(inputs_raw), 'oldRepair': fixture.receipt(fixed),
        'activeUpgradePidPreserved': before['MainPID'], 'registrationPreserved': True,
        'interruptedStopRestored': True, 'interruptedPartialWithdrawalRestored': True,
        'final': legacy_production_status(fixture.NAMESPACE, unit),
        'limits': ['old callers must migrate before cutover; retained old helper follows current',
                   'no live unregister/ACL/capacity changes; TEST registration/API are modeled']}
    fixture.write(fixture.ROOT / 'dedicated-retirement-report.json',
                  json.dumps(report, indent=2, sort_keys=True))
    print('NATIVE_DEDICATED_RETIREMENT_PASS=' + str(fixture.ROOT / 'dedicated-retirement-report.json'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--disposable-test', action='store_true', required=True)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--action', choices=['single', 'upgrade'], required=True)
    args = parser.parse_args()
    source = args.source.resolve(strict=True)
    (single if args.action == 'single' else upgrade)(source)


if __name__ == '__main__':
    main()
