#!/usr/bin/env python3
"""Couple the installed ordinary Git helper to real installer/cgroup readback.

Run only in the exclusively owned #119-derived systemd TEST fixture. GitHub
authorization/jobs and Git transport are explicit local provider models. The
fixed Bash/Python helper, Git objects, locks, Ansible, process cgroups, runtime
verification, operation record and 17-field terminal receipt execute normally.
"""
import argparse
import contextlib
import copy
import importlib.util
import io
import json
import os
from pathlib import Path
import pwd
import re
import shutil
import signal
import ssl
import subprocess
import sys
import time
from urllib.parse import urlsplit


HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('native_measurement', HERE / 'measure_native_apply.py')
measurement = importlib.util.module_from_spec(spec)
spec.loader.exec_module(measurement)
fixture = measurement.fixture
ROOT = Path('/qualification-f21')


def serve(source):
    external = fixture.external_module(source)
    original = external.Handler
    class Handler(original):
        def reply(self, value, status=200):
            busy = ROOT / 'busy-peer.json'
            if status == 200 and busy.exists() and isinstance(value, dict) and 'runners' in value:
                identifier = json.loads(busy.read_bytes())['runnerId']
                value = {**value, 'runners': [{**row, 'busy': True} if row['id'] == identifier else row
                                            for row in value['runners']]}
                if any(row['id'] == identifier for row in value['runners']):
                    fixture.write(ROOT / 'busy-peer-observed', 'Authenticated pool inventory returned busy peer.\n')
            return super().reply(value, status)

        def checked_dispatch(self):
            path = urlsplit(self.path).path
            if self.command == 'GET' and path == '/installation/repositories' and self.headers.get(
                    'Authorization') == 'Bearer synthetic-refresh-token':
                return self.reply({'total_count': 1, 'repositories': [{'full_name': fixture.REPOSITORY}]})
            data = ROOT / 'workflow-jobs.json'
            if self.command == 'GET' and data.exists():
                jobs = json.loads(data.read_bytes())
                expected = ('/repos/' + jobs['repository'] + '/actions/runs/' + str(jobs['run'])
                            + '/attempts/' + str(jobs['attempt']) + '/jobs')
                if path == expected:
                    if self.headers.get('Authorization') != 'Bearer ' + external.WORKFLOW_TOKEN:
                        return self.reply({'fixture': 'workflow token required'}, 403)
                    return self.reply({'total_count': len(jobs['jobs']), 'jobs': jobs['jobs']})
            return super().checked_dispatch()
    server = external.ThreadingHTTPServer(('127.0.0.1', 443), Handler)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(fixture.EXTERNAL / 'api.crt', fixture.EXTERNAL / 'api.key')
    server.socket = context.wrap_socket(server.socket, server_side=True)
    server.serve_forever()


def install_git_transport_model(source):
    """Keep the real Git reader/object checks; model only the remote transport."""
    real = Path('/usr/bin/git-f21-real')
    wrapper = '''#!/usr/bin/python3
import os,sys
args=sys.argv[1:]
url='https://github.com/''' + fixture.PRODUCT + '''.git'
if 'fetch' in args and url in args:
 args=[r''' + repr(str(source)) + ''' if value==url else value for value in args]
 os.environ['GIT_ALLOW_PROTOCOL']='file:https'
os.execv('/usr/bin/git-f21-real',['git','-c','protocol.file.allow=always',*args])
'''
    if real.exists():
        assert Path('/usr/bin/git').read_text() == wrapper, 'Reconcile the existing external model'
        return
    shutil.copy2('/usr/bin/git', real)
    # This is the disposable fixture's system tool, never a shared host Git.
    # The real App Server may concurrently run a read-only Git child. Replace
    # only this disposable provider model's path; never truncate its live ELF.
    staged = Path('/usr/bin/git-f21-model-stage')
    fixture.write(staged, wrapper, 0o755)
    os.replace(staged, Path('/usr/bin/git'))


def configure(source, config_path, run_id):
    sys.path.insert(0, str(source / 'deploy'))
    import workflow_projection
    external = fixture.external_module(source)
    from config import loads
    config = loads(config_path.read_text(), source)
    revision = fixture.identity(source)['revision']
    rendered = workflow_projection.render_deployment(config, revision, source)
    workflow = ROOT / 'coupled-workflow.yml'
    fixture.write(workflow, rendered[workflow_projection.PRODUCTION], 0o644)
    definition = ROOT / 'coupled-github-definition.json'
    fixture.write(definition, json.dumps({'productRepository': fixture.PRODUCT,
        'productMain': revision, 'configRepository': config['environment']['localApply']['repository'],
        'owner': config['consumer']['owner'], 'configPath': config['environment']['localApply']['configPath'],
        'activeSnapshot': 'current', 'writerReadPermissions': ['actions', 'checks', 'statuses'],
        'snapshots': [{'name': 'current', 'configFile': str(config_path),
                       'workflowFile': str(workflow), 'runId': run_id, 'runAttempt': 2}]}))
    with contextlib.redirect_stdout(io.StringIO()):external.configure_github(definition)
    model = json.loads(external.GITHUB_INPUTS.read_bytes())
    snapshot = model['snapshots']['current']
    from managed_pool import pool_contract
    contract = pool_contract(config)
    member = contract['members'][0]
    registered = json.loads((Path(member['root']) / '.runner').read_bytes())
    fixture.write(ROOT / 'workflow-jobs.json', json.dumps({'repository': model['configRepository'],
        'run': run_id, 'attempt': 2, 'jobs': [{'id': run_id * 10, 'run_id': run_id,
        'run_attempt': 2, 'head_sha': snapshot['commitSha'], 'name': 'lifecycle',
        'status': 'in_progress', 'conclusion': None, 'runner_id': registered['agentId'],
        'runner_name': member['name'], 'runner_group_id': 1,
        'labels': ['self-hosted', 'Linux', 'X64', contract['label'], member['label']]}]}))
    return model, snapshot, member, external.WORKFLOW_TOKEN


def configured_refresh(source, original_config, changed_config):
    """Use the installed consumer reader and real Git/Unix owners after Apply."""
    origin = Path('/var/lib') / fixture.NAMESPACE / 'f21-refresh-origin.git'
    seed = ROOT / 'refresh-seed'
    assert not origin.exists() and not seed.exists()
    fixture.run(['git', 'init', '--bare', '--initial-branch=main', origin])
    fixture.run(['git', 'init', '--initial-branch=main', seed])
    fixture.write(seed / 'content.txt', 'before\n', 0o644)
    measurement.commit(seed, 'Declare initial Project Root content')
    first = fixture.git(seed, 'rev-parse', 'HEAD')
    fixture.run(['git', '-C', seed, 'push', origin, 'main'])
    prior = original_config['consumer']['repositoryAppServerTargets'][fixture.REPOSITORY]
    desired = changed_config['consumer']['repositoryAppServerTargets'][fixture.REPOSITORY]
    paths = [(Path(prior['projectRoot']), False), (Path(desired['projectRoot']), False),
             (Path(desired['privileged']['projectRoot']), True)]
    actual_user = fixture.run(['systemctl', 'show', fixture.NAMESPACE + '-app-server.service',
                               '--property=User', '--value']).stdout.strip()
    user = pwd.getpwnam(actual_user)
    assert user.pw_uid != 0
    for path, privileged in paths:
        assert not path.exists() or path.is_dir() and not any(path.iterdir()), 'Use fresh or installer-created empty fixture roots'
        path.parent.mkdir(parents=True, exist_ok=True)
        fixture.run(['git', 'clone', origin, path])
        fixture.run(['git', '-C', path, 'remote', 'set-url', 'origin',
                     'https://github.com/' + fixture.REPOSITORY + '.git'])
        if not privileged:
            for entry in [path, *path.rglob('*')]:os.chown(entry, user.pw_uid, user.pw_gid)
    fixture.write(seed / 'content.txt', 'after\n', 0o644)
    measurement.commit(seed, 'Declare available Project Root update')
    fixture.run(['git', '-C', seed, 'push', origin, 'main'])
    second = fixture.git(seed, 'rev-parse', 'HEAD')
    # Provider configuration uses a private umask. This synthetic public Git
    # repository must remain readable by the actual Standard checkout owner.
    for path in [origin, *origin.rglob('*')]:
        assert not path.is_symlink()
        path.chmod(0o755 if path.is_dir() else 0o644)
    value = refresh_with_transport(origin)
    assert all(row == {'status': 'updated', 'revision': second} for row in value.values())
    assert (paths[0][0] / 'content.txt').read_text() == 'before\n'
    assert (paths[1][0] / 'content.txt').read_text() == 'after\n'
    assert (paths[2][0] / 'content.txt').read_text() == 'after\n'
    return {'originalRevision': first, 'updatedRevision': second, 'results': value,
            'previousStandardRootUnchanged': True,
            'standardUid': user.pw_uid, 'privilegedUid': paths[2][0].stat().st_uid,
            'transportModel': 'only exact synthetic repository HTTPS fetch maps to local bare Git'}


def refresh_with_transport(origin):
    wrapper = Path('/usr/bin/git')
    original = wrapper.read_bytes()
    remote = 'https://github.com/' + fixture.REPOSITORY + '.git'
    model = '''#!/usr/bin/python3
import os,sys
args=sys.argv[1:]
if 'fetch' in args and ''' + repr(remote) + ''' in args:
 args=[''' + repr(str(origin)) + ''' if value==''' + repr(remote) + ''' else value for value in args]
 args.insert(args.index('fetch')+1,''' + repr('--upload-pack=/usr/bin/git -c safe.directory=' + str(origin) + ' upload-pack') + ''')
 os.environ['GIT_ALLOW_PROTOCOL']='file:https'
os.execv('/usr/bin/git-f21-real',['git','-c','protocol.file.allow=always',
 '-c','safe.directory=' + ''' + repr(str(origin)) + ''',*args])
'''
    # Only this owned container's HTTPS transport is modeled. The installed
    # reader, root safety checks, UID changes and fast-forward are unchanged.
    fixture.write(wrapper, model, 0o755)
    try:
        result = fixture.run(['/usr/sbin/runuser', '-u', 'relay-test-refresh', '--',
                              '/usr/bin/sudo', '-n', '/usr/local/sbin/' + fixture.NAMESPACE + '-project-root-refresh',
                              fixture.REPOSITORY],
            input='synthetic-refresh-token\n')
    finally:fixture.write(wrapper, original, 0o755)
    return json.loads(result.stdout)


def peer_work(source, config_path):
    sys.path.insert(0, str(source / 'deploy'))
    from config import loads
    from managed_pool import pool_contract
    config = loads(config_path.read_text(), source)
    contract = pool_contract(config)
    if contract['desiredCapacity'] < 2:return None
    member = contract['members'][1]
    registered = json.loads((Path(member['root']) / '.runner').read_bytes())
    user = pwd.getpwnam(contract['runnerUser'])
    group = '/system.slice/' + member['service']
    launch = ('import os,time;from pathlib import Path;'
        'Path(' + repr('/sys/fs/cgroup' + group + '/cgroup.procs') + ').write_text(str(os.getpid()));'
        'os.setgroups([]);os.setgid(' + str(user.pw_gid) + ');os.setuid(' + str(user.pw_uid) + ');'
        'time.sleep(1200)')
    process = subprocess.Popen(['/usr/bin/python3', '-c', launch])
    deadline = time.monotonic() + 10
    while group not in Path('/proc/' + str(process.pid) + '/cgroup').read_text():
        assert process.poll() is None and time.monotonic() < deadline
        time.sleep(0.02)
    fixture.write(ROOT / 'busy-peer.json', json.dumps({'runnerId': registered['agentId']}))
    return process


def coupled(source, config_path):
    fixture.require_container()
    fixture.require_source(source)
    assert ROOT.is_dir() and fixture.STATE.is_file() and not fixture.PENDING.exists()
    assert json.loads(config_path.read_bytes())['environment']['localApply']['source'] == 'git'
    install_git_transport_model(source)
    pid = int((fixture.ROOT / 'external-api.pid').read_text())
    os.kill(pid, signal.SIGTERM)
    deadline = time.monotonic() + 10
    while Path('/proc/' + str(pid)).exists():
        status = (Path('/proc/' + str(pid)) / 'stat').read_text().rpartition(') ')[2].split()[0]
        if status == 'Z':break
        assert time.monotonic() < deadline
        time.sleep(0.05)
    log = (ROOT / 'coupled-external-api.log').open('w')
    api = subprocess.Popen([sys.executable, __file__, '--disposable-test', '--source', str(source),
                            '--config', str(config_path), '--action', 'serve'], stdout=log, stderr=log)
    fixture.write(fixture.ROOT / 'external-api.pid', str(api.pid))
    deadline = time.monotonic() + 10
    while True:
        try:
            with fixture.urlopen('https://api.github.com/', timeout=1):break
        except fixture.HTTPError as error:
            assert error.code == 404
            break
        except (fixture.URLError, OSError):
            assert api.poll() is None and time.monotonic() < deadline
            time.sleep(0.05)
    initial = json.loads(config_path.read_bytes())
    changed = copy.deepcopy(initial)
    changed['consumer']['repositoryAppServerTargets'][fixture.REPOSITORY]['projectRoot'] += '-coupled'
    changed_path = fixture.config_file('f21-coupled-bounded-config', changed)
    peer = peer_work(source, config_path)
    results = []
    for run_id, selected_config in [(731, config_path), (732, config_path), (733, changed_path)]:
        model, snapshot, member, token = configure(source, selected_config, run_id)
        selected = fixture.selected()
        before = measurement.pids(json.loads(selected_config.read_bytes()))
        argument = f'git-available-v1:apply:{selected}:{snapshot["commitSha"]}:{run_id}:2'
        # Model only SDK job placement. The kernel performs real cgroup membership
        # and the product's local/GitHub primary transport checks are unchanged.
        launch = ('import os;from pathlib import Path;'
            'Path(' + repr('/sys/fs/cgroup/system.slice/' + member['service'] + '/cgroup.procs')
            + ').write_text(str(os.getpid()));'
            'os.execv(' + repr('/usr/local/sbin/' + fixture.NAMESPACE + '-owner-lifecycle') + ',['
            + repr('/usr/local/sbin/' + fixture.NAMESPACE + '-owner-lifecycle') + ',' + repr(argument) + '])')
        started = time.monotonic()
        result = subprocess.run(['/usr/bin/python3', '-c', launch], input=token + '\n',
            capture_output=True, text=True, timeout=300)
        elapsed = time.monotonic() - started
        output = ROOT / ('coupled-' + str(run_id) + '.log')
        fixture.write(output, result.stdout + result.stderr)
        assert result.returncode == 0, 'Inspect ' + str(output)
        lines = [line for line in result.stdout.splitlines() if line.startswith('RELAY_OWNER_LIFECYCLE_RESULT=')]
        assert len(lines) == 1 and 'RELAY_DEPLOYMENT_RESULT=PASS' not in result.stdout
        receipt = json.loads(lines[0].split('=', 1)[1])
        assert len(receipt) == 17 and receipt['status'] == 'VERIFIED'
        assert receipt['workflow_run_id'] == run_id and receipt['workflow_run_attempt'] == 2
        assert receipt['installed_config_sha'] == receipt['config_sha'] == snapshot['commitSha']
        assert receipt['product_sha'] == receipt['installed_product_sha'] == selected
        assert receipt['config_sha256'] == measurement.sha(selected_config.read_bytes())
        assert not fixture.PENDING.exists() and before == measurement.pids(json.loads(selected_config.read_bytes()))
        assert peer is None or peer.poll() is None
        results.append({'runId': run_id, 'seconds': round(elapsed, 6), 'receipt': receipt,
                        'logSha256': measurement.sha(output.read_bytes()), 'preservedPids': before})
    assert results[0]['receipt']['operation_id'] != results[1]['receipt']['operation_id']
    behavior = configured_refresh(source, initial, changed)
    peer_evidence = None
    if peer is not None:
        assert peer.poll() is None and (ROOT / 'busy-peer-observed').exists()
        peer_evidence = {'pid': peer.pid, 'uid': Path('/proc/' + str(peer.pid)).stat().st_uid,
                        'cgroup': Path('/proc/' + str(peer.pid) + '/cgroup').read_text().strip(),
                        'preservedAcrossThreeApplies': True, 'remoteBusy': 'authenticated provider model',
                        'work': 'representative unprivileged process; actual Runner SDK job acceptance unmeasured'}
        peer.terminate()
        peer.wait(timeout=10)
        (ROOT / 'busy-peer.json').unlink()
    report = {'source': fixture.identity(source), 'results': results, 'boundedConfigurationBehavior': behavior,
        'busyPeer': peer_evidence,
        'real': ['installed fixed Bash/Python owner helper', 'fresh protected Git checkout and object checks',
                 'primary cgroup/process observation', 'installer/locks/Ansible/runtime readback',
                 'new operation UUID and sole 17-field receipt for each current run/attempt'],
        'modeled': ['GitHub App/config/source/job responses', 'remote product Git transport',
                    'Runner SDK and assignment into its real systemd cgroup'],
        'limits': ['no live GitHub dispatch, grants, job acceptance or PROD']}
    fixture.write(ROOT / 'coupled-report.json', json.dumps(report, sort_keys=True, indent=2))
    print('INSTALLED_AVAILABLE_GIT_APPLY_PASS=' + json.dumps({'source': report['source'],
        'receipts': len(results), 'report': str(ROOT / 'coupled-report.json')}), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--disposable-test', action='store_true', required=True)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--config', type=Path, required=True)
    parser.add_argument('--action', choices=['coupled', 'serve'], default='coupled')
    args = parser.parse_args()
    if args.action == 'serve':serve(args.source)
    else:coupled(args.source, args.config)


if __name__ == '__main__':main()
