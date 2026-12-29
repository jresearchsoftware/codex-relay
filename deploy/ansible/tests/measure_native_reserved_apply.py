#!/usr/bin/env python3
"""Compare N1 reserved and N2 available installer branches with one SDK model.

No reservation predicate is replaced: actual ELF Listener/Worker parents,
projected Node holder bytes, Unix UIDs/cgroups and authenticated attempt-specific
job responses must satisfy the ordinary product verifier. GitHub and Runner SDK
are explicitly local models; dispatch, remote acquisition and billing are absent.
"""
import argparse
import gzip
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import pwd
import subprocess
import sys
import tarfile
import time

import yaml

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('available_fixture', HERE / 'qualify_native_available.py')
available = importlib.util.module_from_spec(spec)
spec.loader.exec_module(available)
measurement = available.measurement
fixture = measurement.fixture
ROOT = measurement.REPORT_ROOT
CASES = {'product-update', 'identical-repeat', 'source-only-sha', 'configuration-only', 'raw-provenance-only'}
ACTIVE = {}
OCCUPANCY = []
ROWS = []


class OrdinaryProfilesComplete(Exception):
    pass


def sdk_model(source):
    defaults = yaml.safe_load((source / 'deploy/ansible/group_vars/all.yml').read_bytes())
    version = defaults['relay_runner_package_version']
    code = r'''#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <signal.h>
#include <unistd.h>
#include <sys/wait.h>
static volatile sig_atomic_t stopped=0;
static void stop(int s){stopped=1;}
int main(int argc,char **argv){
 if(strstr(argv[0],"Runner.Worker")){
  pid_t node=fork(); if(node==0){execl("/bin/bash","bash",".f21-holder.sh",(char*)0);return 71;}
  int status=0;while(waitpid(node,&status,0)<0){} return WIFEXITED(status)?WEXITSTATUS(status):72;
 }
 if(argc==2 && !strcmp(argv[1],"--version")){puts("VERSION");return 0;}
 signal(SIGTERM,stop);signal(SIGINT,stop);
 while(!stopped){
  if(access(".f21-start",F_OK)==0){
   unlink(".f21-start");pid_t worker=fork();
   if(worker==0){
    FILE *f=fopen(".f21-holder.env","r");if(!f)return 73;
    char *line=0;size_t size=0;while(getline(&line,&size,f)>0){
     line[strcspn(line,"\r\n")]=0;char *eq=strchr(line,'=');if(!eq)return 74;
     *eq=0;if(setenv(line,eq+1,1))return 75;
    }free(line);fclose(f);execl("./bin/Runner.Worker","./bin/Runner.Worker",(char*)0);return 76;
   }
  }
  while(waitpid(-1,0,WNOHANG)>0){}usleep(20000);
 }
 return 0;
}
'''.replace('VERSION', version)
    c_file, binary = ROOT / 'sdk-model.c', ROOT / 'sdk-model'
    fixture.write(c_file, code, 0o644)
    fixture.run(['cc', '-O2', '-o', binary, c_file])
    archive = Path('/var/cache/relay-native-qualification/external-runner.tar.gz')
    with tarfile.open(archive, 'r:gz') as prior:
        files = {member.name: prior.extractfile(member).read() for member in prior.getmembers()}
    files.update({'bin/Runner.Listener': binary.read_bytes(), 'bin/Runner.Worker': binary.read_bytes()})
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode='w') as stream:
        for name, content in sorted(files.items()):
            member = tarfile.TarInfo(name)
            member.mode, member.size, member.mtime = 0o755, len(content), 0
            stream.addfile(member, io.BytesIO(content))
    with archive.open('wb') as output:
        with gzip.GzipFile(filename='', fileobj=output, mode='wb', mtime=0) as compressed:
            compressed.write(raw.getvalue())
    fixture.write(fixture.EXTERNAL / 'Runner.Listener', binary.read_bytes(), 0o755)
    inputs = fixture.EXTERNAL / 'external-inputs.json'
    model = json.loads(inputs.read_bytes())
    model['relay_runner_package_sha256'] = measurement.sha(archive.read_bytes())
    fixture.write(inputs, json.dumps(model))
    fixture.write(ROOT / 'sdk-model-identity.json', json.dumps({'sourceSha256': measurement.sha(code.encode()),
        'binarySha256': measurement.sha(binary.read_bytes()), 'archiveSha256': model['relay_runner_package_sha256'],
        'kind': 'declared Listener/Worker process model; no actual Runner SDK job acceptance'}))


def prepare(source, **options):
    value = ORIGINAL_PREPARE(source, **options)
    sdk_model(source)
    # The base provider has no workflow job route. Replace only this owned
    # loopback provider before any installation/Broker has obtained a token.
    import signal
    pid = int((fixture.ROOT / 'external-api.pid').read_text())
    os.kill(pid, signal.SIGTERM)
    deadline = time.monotonic() + 10
    while Path('/proc/' + str(pid)).exists():
        if Path('/proc/' + str(pid) + '/stat').read_text().rpartition(') ')[2].split()[0] == 'Z':break
        assert time.monotonic() < deadline
        time.sleep(0.02)
    log = (ROOT / 'workflow-provider.log').open('w')
    process = subprocess.Popen([sys.executable, __file__, '--disposable-test', '--source', str(source),
                                '--action', 'serve'], stdout=log, stderr=log)
    fixture.write(fixture.ROOT / 'external-api.pid', str(process.pid))
    time.sleep(0.3)
    assert process.poll() is None
    return value


def provenance(source, config_path, number):
    if number not in range(710, 715):return ORIGINAL_RECEIPT(source, config_path, number)
    model, snapshot, primary, token = available.configure(source, config_path, number)
    from config import loads
    from managed_pool import pool_contract
    config = loads(config_path.read_text(), source)
    contract = pool_contract(config)
    proof, evidence = ORIGINAL_RECEIPT(source, config_path, number)
    assert evidence['config_sha'] == snapshot['commitSha'], 'One exact configuration/workflow input snapshot required'
    ACTIVE.update(source=source, config=config, contract=contract, primary=primary, token=token,
                  run=number, proof=proof, receipt=evidence, ordinary=OPTIMIZED)
    if not OPTIMIZED:
        jobs_path = ROOT / 'workflow-jobs.json'
        jobs = json.loads(jobs_path.read_bytes())
        workflow = yaml.safe_load((ROOT / 'coupled-workflow.yml').read_bytes())
        holders = [step['run'] for step in workflow['jobs']['reserve']['steps']
                   if 'run' in step and "exec /usr/bin/node --input-type=module <<'NODE'" in step['run']]
        assert len(holders) == 1
        # Execute exactly the generated shell/Node holder, including its own
        # workflow guards and authenticated poll/release loop.
        script = holders[0]
        from runner_reservation import observe_holder
        user = pwd.getpwnam(contract['runnerUser'])
        active = []
        for member in contract['members'][1:contract['desiredCapacity']]:
            registered = json.loads((Path(member['root']) / '.runner').read_bytes())
            jobs['jobs'].append({'id': number * 10 + len(jobs['jobs']), 'run_id': number,
                'run_attempt': 2, 'head_sha': snapshot['commitSha'],
                'name': 'Reserve General runner ' + member['id'], 'status': 'in_progress', 'conclusion': None,
                'runner_id': registered['agentId'], 'runner_name': member['name'], 'runner_group_id': 1,
                'labels': ['self-hosted', 'Linux', 'X64', contract['label'], member['label']]})
            environment = {'GITHUB_RUN_ID': str(number), 'GITHUB_RUN_ATTEMPT': '2',
                'GITHUB_REPOSITORY': model['configRepository'],
                'GITHUB_WORKFLOW_REF': model['configRepository'] + '/' + fixture.external_module(source).WORKFLOW + '@refs/heads/main',
                'GITHUB_SHA': snapshot['commitSha'], 'GITHUB_JOB': 'reserve',
                'RELAY_HOLDER_SLOT': member['id'], 'RELAY_HOLDER_TOKEN': token,
                'RELAY_EXECUTION_SLOT': member['id'], 'RUNNER_NAME': member['name'],
                'RUNNER_ENVIRONMENT': 'self-hosted',
                'NODE_EXTRA_CA_CERTS': '/usr/local/share/ca-certificates/relay-native-qualification.crt'}
            # The generated General guard reads actual runner labels from its
            # job environment. Reuse its exact expected execution variables.
            environment.update(RELAY_RUNNER_CLASS='General', RELAY_POOL_SLOT=member['id'])
            for name, content in [('.f21-holder.sh', script), ('.f21-holder.env',
                    ''.join(key + '=' + value + '\n' for key, value in environment.items()))]:
                path = Path(member['root']) / name
                fixture.write(path, content, 0o700 if name.endswith('.sh') else 0o600)
                os.chown(path, user.pw_uid, user.pw_gid)
            holder = {'runnerRoot': member['root'], 'runnerUid': user.pw_uid, 'service': member['service']}
            expected = {key.encode(): value.encode() for key, value in environment.items()
                        if key in ['GITHUB_RUN_ID','GITHUB_RUN_ATTEMPT','GITHUB_REPOSITORY',
                                   'GITHUB_WORKFLOW_REF','GITHUB_SHA','GITHUB_JOB','RELAY_HOLDER_SLOT']}
            active.append({'member': member, 'holder': holder, 'expected': expected,
                           'started': time.monotonic(), 'holderScriptSha256': measurement.sha(script.encode()),
                           'installedWorkerSha256': measurement.sha((Path(member['root']) / 'bin/Runner.Worker').read_bytes()),
                           'installedListenerSha256': measurement.sha((Path(member['root']) / 'bin/Runner.Listener').read_bytes())})
        fixture.write(jobs_path, json.dumps(jobs))
        assert len(active) == 1, 'This comparable fixture holds capacity two'
        fixture.write(ROOT / 'busy-peer.json', json.dumps({'runnerId': jobs['jobs'][1]['runner_id']}))
        for row in active:
            fixture.write(Path(row['member']['root']) / '.f21-start', 'run\n', 0o644)
        deadline = time.monotonic() + 20
        for row in active:
            while True:
                observed = observe_holder(row['member']['id'], row['holder'], row['expected'])
                if observed is not None:
                    row['evidence'] = observed
                    break
                assert time.monotonic() < deadline, 'Actual projected holder did not start'
                time.sleep(0.02)
        ACTIVE['holders'] = active
    return proof, evidence


def installer(source, config, name, *arguments, **options):
    if name not in CASES:return ORIGINAL_INSTALLER(source, config, name, *arguments, **options)
    args = list(arguments)
    assert ('--ordinary-apply' in args) == OPTIMIZED
    args += ['--native-ordinary-attempt' if OPTIMIZED else '--native-reservation-attempt', '2']
    argv = list(map(str, [sys.executable, source / 'deploy/relay-deploy.py', '--config', config,
        '--connection', 'local', '--log-root', fixture.ROOT / 'installer-private-logs', *args]))
    cgroup = '/sys/fs/cgroup/system.slice/' + ACTIVE['primary']['service'] + '/cgroup.procs'
    launch = 'import os;from pathlib import Path;Path(' + repr(cgroup) + ').write_text(str(os.getpid()));os.execv(' + repr(argv[0]) + ',' + repr(argv) + ')'
    started = time.monotonic()
    result = fixture.run([sys.executable, '-c', launch], success=False, timeout=900,
        input=ACTIVE['token'] + '\n', env={**os.environ, 'PATH': fixture.FIXTURE_PATH,
                                          'PYTHONDONTWRITEBYTECODE': '1'})
    elapsed = time.monotonic() - started
    fixture.write(fixture.ROOT / (name + '.log'), result.stdout + result.stderr)
    row = {'name': name, 'branch': 'N2-ordinary' if OPTIMIZED else 'N1-reserved',
           'installerSeconds': elapsed, 'holderProcesses': [], 'excluded': ['dispatch', 'queue',
               'remote source acquisition', 'workflow job setup/teardown', 'provider billing']}
    if not OPTIMIZED:
        jobs_path = ROOT / 'workflow-jobs.json'
        jobs = json.loads(jobs_path.read_bytes())
        jobs['jobs'][0].update(status='completed', conclusion='success' if result.returncode == 0 else 'failure')
        fixture.write(jobs_path, json.dumps(jobs))
        from runner_reservation import process_identity
        for holder in ACTIVE['holders']:
            observed = holder['evidence']
            deadline = time.monotonic() + 30
            while Path('/proc/' + str(observed['pid'])).exists():
                if process_identity(Path('/proc') / str(observed['pid'])) is None:break
                assert time.monotonic() < deadline, 'Projected holder did not release'
                time.sleep(0.05)
            row['holderProcesses'].append({'evidence': observed,
                'secondsFromSchedulingThroughObservedRelease': time.monotonic() - holder['started'],
                'holderScriptSha256': holder['holderScriptSha256'],
                'installedWorkerSha256': holder['installedWorkerSha256'],
                'installedListenerSha256': holder['installedListenerSha256']})
        (ROOT / 'busy-peer.json').unlink()
    row['modeledOccupancyRunnerMinutes'] = (elapsed + sum(
        holder['secondsFromSchedulingThroughObservedRelease'] for holder in row['holderProcesses'])) / 60
    OCCUPANCY.append(row)
    fixture.write(ROOT / 'reservation-occupancy.json', json.dumps(OCCUPANCY, indent=2, sort_keys=True))
    return result


def profile_install(source, config, name, number, **options):
    if name.startswith('runner-maintenance-'):
        raise OrdinaryProfilesComplete()
    row = ORIGINAL_PROFILE_INSTALL(source, config, name, number, **options)
    if name in CASES:ROWS.append(row)
    return row


def main():
    global ORIGINAL_PREPARE, ORIGINAL_RECEIPT, ORIGINAL_INSTALLER, ORIGINAL_PROFILE_INSTALL, OPTIMIZED
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--disposable-test', action='store_true', required=True)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--optimized', action='store_true')
    parser.add_argument('--wait-ready', action='store_true')
    parser.add_argument('--action', choices=['profile', 'serve'], default='profile')
    args = parser.parse_args()
    source = args.source.resolve(strict=True)
    if args.action == 'serve':return available.serve(source)
    OPTIMIZED = args.optimized
    ORIGINAL_PREPARE, ORIGINAL_RECEIPT, ORIGINAL_INSTALLER = fixture.prepare, measurement.receipt, fixture.installer
    ORIGINAL_PROFILE_INSTALL = measurement.install
    fixture.prepare, measurement.receipt, fixture.installer = prepare, provenance, installer
    measurement.install = profile_install
    try:measurement.profile(source, OPTIMIZED, args.wait_ready)
    except OrdinaryProfilesComplete:pass
    assert len(ROWS) == len(CASES) and not fixture.PENDING.exists()
    fixture.write(ROOT / 'reserved-driver-identity.json', json.dumps({'sha256': measurement.sha(Path(__file__).read_bytes()),
        'measurementDriverSha256': measurement.sha((HERE / 'measure_native_apply.py').read_bytes()),
        'providerDriverSha256': measurement.sha((HERE / 'qualify_native_available.py').read_bytes())}))
    report = {'source': fixture.identity(source), 'branch': 'N2-ordinary' if OPTIMIZED else 'N1-reserved',
        'capacity': 2, 'rows': ROWS, 'occupancy': OCCUPANCY,
        'sdkModel': json.loads((ROOT / 'sdk-model-identity.json').read_bytes()),
        'drivers': json.loads((ROOT / 'reserved-driver-identity.json').read_bytes()),
        'distributions': fixture.distributions(source),
        'measurementBoundary': 'public installer process with actual N1 reservation or N2 ordinary dispatch flags/token and primary cgroup',
        'cache': 'Same full setup prepares official CLI/Runner archives and dependencies before both measurements',
        'runnerMaintenance': 'Separate admin/admin pair retained from the original owner-installer profile; no reservation success is fabricated',
        'real': ['public installer/Ansible/systemd/official CLI/Native Broker/App Servers',
                 'actual Listener/Worker/Node parent chain, UID, cgroup and fixed projected holder script',
                 'unmodified token/attempt/job/registration/reservation proof and preserved General listeners'],
        'modeled': ['GitHub authorization/source/config/job responses and runner busy projection',
                    'Runner distribution and job scheduling into actual services'],
        'occupancyLimits': 'Modeled workflow occupancy = measured primary installer interval plus scheduled holder through observed natural release. Excludes real dispatch/queue/acquisition/job setup/teardown/billing; polling tail included.'}
    fixture.write(ROOT / 'reserved-profile.json', json.dumps(report, indent=2, sort_keys=True))
    print('NATIVE_RESERVED_APPLY_PROFILE_PASS=' + str(ROOT / 'reserved-profile.json'), flush=True)


if __name__ == '__main__':main()
