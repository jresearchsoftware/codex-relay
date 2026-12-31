#!/usr/bin/env python3
"""Measure Native host work in a fresh, exclusively owned systemd container.

Use the SAME driver, image, capacity and warmed dependencies for an accepted
baseline and candidate. The existing #119 fixture owns declared external
GitHub/Runner models. Installer, Ansible, files, users, systemd, official Codex,
both App Servers and Broker are real. No live dispatch or billing is measured.
"""
import argparse
import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time


HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('native_fixture', HERE / 'qualify_native_repair.py')
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)
REPORT_ROOT = Path('/qualification-f21')


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def commit(source, message):
    fixture.git(source, 'add', '--all')
    fixture.run(['git', '-C', source, '-c', 'user.name=Native F2.1 TEST',
        '-c', 'user.email=fixture@example.invalid', 'commit', '--quiet', '-m', message],
        env={**os.environ, 'GIT_AUTHOR_DATE': '2000-01-01T00:00:00+00:00',
             'GIT_COMMITTER_DATE': '2000-01-01T00:00:00+00:00'})


def pids(config):
    from config import compile_inputs
    values = compile_inputs(config)
    units = [fixture.NAMESPACE + suffix for suffix in ['-app-server.service',
        '-owner-app-server-proxy.service', '-native-github-broker.service', '-runner.service']]
    units += [member['service'] for member in values['relay_general_runner_pool']['members']
              [:config['consumer']['generalRunnerPool']['desiredCapacity']]]
    return {unit: fixture.run(['systemctl', 'show', unit, '--property=MainPID', '--value']).stdout.strip()
            for unit in units}


def receipt(source, config_path, number):
    """Exact TEST input provenance, not a forged installed success result."""
    raw = config_path.read_bytes()
    external = fixture.external_module(source)
    sys.path.insert(0, str(source / 'deploy'))
    from workflow_projection import render_deployment, PRODUCTION
    config = json.loads(raw)
    revision = fixture.identity(source)['revision']
    workflow = render_deployment(config, revision, source)[PRODUCTION]
    snapshot = external.private_snapshot({config['environment']['localApply']['configPath']: raw,
                                         external.WORKFLOW: workflow})
    value = {'source': 'owner-qualified-test-fixture', 'action': 'apply', 'workflow_run_id': number,
        'product_repository': fixture.PRODUCT, 'product_sha': revision,
        'config_repository': config['environment']['localApply']['repository'],
        'config_path': config['environment']['localApply']['configPath'],
        'config_sha': snapshot['commitSha'], 'config_blob_sha': external.git_object('blob', raw),
        'config_sha256': sha(raw), 'source_policy': 'accepted-main'}
    path = REPORT_ROOT / ('input-receipt-' + str(number) + '.json')
    fixture.write(path, json.dumps(value))
    return path, value


def install(source, config_path, name, number, *, ordinary=False, success=True, phase='install', input_data=None):
    fixture.accepted(source)
    proof, evidence = receipt(source, config_path, number)
    args = ['--phase', phase, '--git-config-receipt', str(proof)]
    if ordinary:args.append('--ordinary-apply')
    if phase.startswith('runner-'):args.append('--authorize-' + phase)
    before = pids(json.loads(config_path.read_bytes()))
    started = time.monotonic()
    result = fixture.installer(source, config_path, name, *args, success=False, input_data=input_data)
    elapsed = time.monotonic() - started
    log = fixture.ROOT / (name + '.log')
    record = {'name': name, 'source': fixture.identity(source), 'configSha256': sha(config_path.read_bytes()),
        'inputReceipt': evidence, 'ordinary': ordinary, 'seconds': round(elapsed, 6),
        'exit': result.returncode, 'log': str(log), 'logSha256': sha(log.read_bytes()),
        'pidsBefore': before, 'pidsAfter': pids(json.loads(config_path.read_bytes())),
        'timing': [line for line in result.stdout.splitlines()
                   if line.startswith(('RELAY_APPLY_TIMING=', 'RELAY_ANSIBLE_TIMING='))]}
    match = re.findall(r'(?m)^RELAY_DEPLOYMENT_RESULT=PASS;phase=install;runtime=native;revision=([a-f0-9]{40});operation=([a-f0-9-]{36})$', result.stdout)
    if phase == 'install' and result.returncode == 0:
        assert len(match) == 1 and match[0][0] == evidence['product_sha']
        assert not fixture.PENDING.exists() and fixture.selected() == evidence['product_sha']
        assert (fixture.INSTALL / 'current/deployment-config.json').read_bytes() == config_path.read_bytes()
        manifest = json.loads((fixture.INSTALL / 'current/artifact-manifest.json').read_bytes())
        assert manifest['gitConfigReceipt'] == evidence
        record['operationId'] = match[0][1]
        record['brokerRevision'] = manifest.get('nativeComponentRevisions', {}).get('broker', match[0][0])
    fixture.write(REPORT_ROOT / (name + '.json'), json.dumps(record, sort_keys=True, indent=2))
    assert not success or result.returncode == 0, name + ' failed; inspect ' + str(log)
    print(json.dumps({key: record[key] for key in ['name', 'seconds', 'exit', 'ordinary']}, sort_keys=True), flush=True)
    return record


def profile(source, optimized, wait_ready=False):
    fixture.require_container()
    sys.path.insert(0, str(source / 'deploy'))
    assert not REPORT_ROOT.exists(), 'Use a fresh exclusively owned container'
    REPORT_ROOT.mkdir(mode=0o700)
    original_config = fixture.configuration
    def configuration(selected):
        value = original_config(selected)
        value['consumer']['generalRunnerPool']['desiredCapacity'] = 2
        value['environment']['localApply'] = {'source': 'git', 'repository': 'example-org/f21-config',
            'configPath': 'prod/relay.json', 'poolReservation': 'same-run-v1'}
        return value
    fixture.configuration = configuration
    config, config_path = fixture.prepare(source, legacy=False)
    install(source, config_path, 'setup-install', 700)
    fixture.run(['systemctl', 'start', fixture.NAMESPACE + '-app-server.service',
                 fixture.NAMESPACE + '-app-server-control.socket'])
    install(source, config_path, 'setup-production-register', 701, phase='runner-register',
            input_data='synthetic-registration-token\n')
    install(source, config_path, 'setup-production-enable', 702, phase='runner-enable')
    initial_apps = fixture.broker_clients(config)
    fixture.write(REPORT_ROOT / 'setup-ready.json', json.dumps({'source': fixture.identity(source),
        'capacity': 2, 'driverSha256': sha(Path(__file__).read_bytes())}))
    print('NATIVE_APPLY_PROFILE_READY', flush=True)
    if wait_ready:
        while not (REPORT_ROOT / 'begin').exists():time.sleep(0.2)
    # Each source variant is a declared, committed TEST input. The first changes
    # an executable's observable diagnostic; the next changes documentation only.
    update = fixture.clone(source, 'f21-component-update')
    template = update / 'deploy/ansible/roles/relay_runtime/templates/relay-codex-smoke.j2'
    template.write_text(template.read_text().replace('set -eu\n',
        'set -eu\nif [ "${1:-}" = --check-runtime ]; then printf "%s\\n" NATIVE_F21_COMPONENT_UPDATED >&2; fi\n', 1))
    commit(update, 'Declare isolated observable component update')
    rows = [install(update, config_path, 'product-update', 710, ordinary=optimized)]
    smoke = fixture.run([fixture.INSTALL / 'relay-codex-smoke', '--check-runtime'])
    assert 'NATIVE_F21_COMPONENT_UPDATED' in smoke.stderr
    rows.append(install(update, config_path, 'identical-repeat', 711, ordinary=optimized))
    provenance = fixture.clone(update, 'f21-provenance-update')
    fixture.write(provenance / 'docs/qualification/f21-source-only.md', 'Declared TEST provenance-only product revision.\n', 0o644)
    commit(provenance, 'Declare product identity with unchanged installed behavior')
    rows.append(install(provenance, config_path, 'source-only-sha', 712, ordinary=optimized))
    configured = copy.deepcopy(config)
    configured['consumer']['repositoryAppServerTargets'][fixture.REPOSITORY]['projectRoot'] += '-f21'
    changed = fixture.config_file('f21-bounded-config', configured)
    rows.append(install(provenance, changed, 'configuration-only', 713, ordinary=optimized))
    effective = json.loads((Path('/etc') / fixture.NAMESPACE / 'consumer.json').read_bytes())
    assert effective['repositoryAppServerTargets'][fixture.REPOSITORY]['projectRoot'].endswith('-f21')
    raw = fixture.ROOT / 'f21-raw-provenance-only.json'
    fixture.write(raw, json.dumps(configured, sort_keys=True, separators=(',', ':')) + '\n')
    assert json.loads(raw.read_bytes()) == configured and raw.read_bytes() != changed.read_bytes()
    rows.append(install(provenance, raw, 'raw-provenance-only', 714, ordinary=optimized))
    maintenance = fixture.clone(provenance, 'f21-runner-maintenance')
    unit = maintenance / 'deploy/ansible/roles/relay_runner/templates/relay-managed-pool.service.j2'
    unit.write_text(unit.read_text().replace('[Service]\n', '[Service]\nEnvironment=NATIVE_F21_MAINTENANCE=1\n', 1))
    commit(maintenance, 'Declare isolated General Runner unit maintenance')
    if optimized:
        refusal = install(maintenance, raw, 'runner-maintenance-ordinary-refusal', 715, ordinary=True, success=False)
        assert refusal['exit'] and not fixture.PENDING.exists()
        assert refusal['pidsBefore'] == refusal['pidsAfter']
    rows.append(install(maintenance, raw, 'runner-maintenance-admin', 716))
    assert any('NATIVE_F21_MAINTENANCE=1' in path.read_text()
               for path in Path('/etc/systemd/system').glob(fixture.POOL + '-pool-*.service'))
    assert len({row['operationId'] for row in rows}) == len(rows)
    if optimized:
        for row in rows[:-1]:
            assert row['pidsBefore'] == row['pidsAfter'], row['name'] + ' changed an unrelated process'
        assert rows[2]['brokerRevision'] == rows[1]['brokerRevision']
    result = {'source': fixture.identity(source), 'optimized': optimized, 'capacity': 2,
        'driverSha256': sha(Path(__file__).read_bytes()),
        'initialApps': initial_apps, 'rows': rows, 'distributions': fixture.distributions(source),
        'cache': 'Official CLI and runner archives plus prerequisites prepared by the same full setup before measurement.',
        'real': ['public installer', 'Ansible', 'Linux users and files', 'systemd and PIDs',
                 'official Codex CLI', 'both App Servers', 'Native Broker and installed App clients'],
        'modeled': ['GitHub authorization/source acceptance/config provenance', 'Runner SDK, registration and API'],
        'unmeasured': ['workflow dispatch/queue/source acquisition', 'actual holder jobs', 'provider billing', 'PROD'],
        'projectedRunnerCost': 'For ordinary workflows only: baseline capacity * host elapsed; optimized one primary * host elapsed. Administrative maintenance is outside Runner jobs. These are modeled occupancy, not measured billing.',
        'timingLimits': 'Ansible task/role spans overlap, and native-transport includes named subphases; do not sum overlapping observations.'}
    fixture.write(REPORT_ROOT / 'profile.json', json.dumps(result, indent=2, sort_keys=True))
    print('NATIVE_APPLY_PROFILE_PASS=' + json.dumps({'source': result['source'], 'optimized': optimized,
        'workloads': len(rows), 'report': str(REPORT_ROOT / 'profile.json')}), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--disposable-test', action='store_true', required=True)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--optimized', action='store_true')
    parser.add_argument('--wait-ready', action='store_true',
                        help='Wait for /qualification-f21/begin after setup so comparisons run without competing qualification')
    args = parser.parse_args()
    profile(args.source.resolve(strict=True), args.optimized, args.wait_ready)


if __name__ == '__main__':main()
