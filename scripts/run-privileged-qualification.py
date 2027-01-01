#!/usr/bin/env python3
"""Run three complete qualification scopes in owned disposable TEST containers."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import signal
import stat
import subprocess
import sys
import time
import uuid
from datetime import datetime, timezone


ROOT = Path(__file__).resolve().parents[1]
SCOPES = ('source', 'single', 'upgrade')
CHILD_OUTPUT = Path('/var/tmp/relay-qualification')
CONTAINER_SOURCE = Path('/qualified')
LABEL = 'org.jresearch.relay.qualification'
REQUIRED = {
    'source': {'cases': ('cases.json', None)},
    'single': {
        'single-general': ('/qualification-f21/single-general-report.json', 'source'),
        'coupled': ('/qualification-f21/coupled-report.json', 'source'),
        'interruptions': ('/qualification-f21/interruptions/report.json', 'candidate'),
    },
    'upgrade': {'historical-upgrade': ('/qualification-f21/interruptions/historical-upgrade-report.json', 'candidate')},
}
FIXTURE = '/qualification-repair119/'
DIAGNOSTICS = [
    '/qualification-f21', FIXTURE + 'installer-private-logs',
    '/var/lib/relay414-repair119/owner-lifecycle-logs',
    *[FIXTURE + name for name in ('external-api.log', 'state.json', 'baseline-ready.json',
                                  'legacy-baseline.json', 'baseline.json')],
    '/var/lib/relay414-repair119-production-operation.json',
    '/var/lib/relay414-repair119-production-operation.json.inputs.json',
]
SCOPE_LOGS = {
    'single': ['single-fresh-install', 'f21-config-original-recover', 'f21-component-original-recover',
               'f21-unfinishable-apply', 'f21-unfinishable-recover', 'f21-linked-repair-resume',
               'f21-maintenance-ordinary-refusal', 'f21-maintenance-original-recover'],
    'upgrade': ['f21-direct-historical-upgrade', 'f21-direct-upgrade-post-check'],
}
UPGRADE_DIAGNOSTICS = [
    '/var/lib/relay414-repair119/retired-runtime',
    '/etc/codex-relay-native-github.d/instances/codex-relay-native-github.json',
    '/etc/codex-relay-native-github/native-github/config.json',
]


class DockerError(RuntimeError):
    def __init__(self, operation, stderr):
        super().__init__('Docker operation failed: ' + operation)
        self.stderr = stderr


def now():
    return datetime.now(timezone.utc).isoformat()


def save(path, value):
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + '\n')
    temporary.replace(path)


def digest(path):
    if not stat.S_ISREG(path.lstat().st_mode):
        raise ValueError('qualification artifact must be a regular file')
    return hashlib.sha256(path.read_bytes()).hexdigest()


def identity(source):
    def git(*args):
        return subprocess.check_output(['git', '-C', str(source), *args], text=True).strip()
    if git('status', '--porcelain=v1', '--untracked-files=all'):
        raise ValueError('qualification requires clean committed source')
    return {'revision': git('rev-parse', 'HEAD'), 'tree': git('rev-parse', 'HEAD^{tree}')}


def commands(scope, root, output, base):
    if scope == 'source':
        return [
            ('node', ['npm', 'test']),
            ('deployment-node', ['npm', 'run', 'test:deployment']),
            ('pytest', ['python3', 'scripts/test-deployment.py', '--disposable',
                        '--case-report', str(output / 'cases.json'), '--', '--durations=60']),
            ('consumers', ['python3', 'scripts/qualify.py']),
            ('scan', ['python3', 'scripts/check-candidate.py', '--base', base]),
            ('whitespace', ['git', 'diff', '--check']),
        ]
    script = ('qualify_dedicated_retirement.py' if scope == 'single'
              else 'qualify_native_available_interruptions.py')
    return [('installed', ['python3', 'deploy/ansible/tests/' + script,
                            '--disposable-test', '--source', str(root), '--action', scope])]


def child(scope, output, base, run_id):
    if os.geteuid() != 0 or not Path('/.dockerenv').exists():
        raise ValueError('child scopes require an owned disposable root container')
    # Keep ordinary fixture creation semantics, including public Runner archives.
    # Evidence is protected by its explicit private directory instead.
    os.umask(0o022)
    output.mkdir(mode=0o700, parents=True)
    started = time.monotonic()
    result = {'scope': scope, 'run_id': run_id, 'started_at': now(), 'commands': [], 'artifacts': {}}
    try:
        result['source'] = identity(ROOT)
        result['tools'] = {}
        for name, argv in [('node', ['node', '--version']), ('python', ['python3', '--version']),
                           ('git', ['git', '--version']), ('ansible', ['ansible-playbook', '--version']),
                           ('openssl', ['openssl', 'version']), ('powershell',
                            ['pwsh', '-NoLogo', '-NoProfile', '-Command', '$PSVersionTable.PSVersion.ToString()'])]:
            result['tools'][name] = subprocess.check_output(argv, text=True).strip()
        for name, argv in commands(scope, ROOT, output, base):
            begin = time.monotonic()
            with (output / (name + '.log')).open('wb') as log:
                status = subprocess.run(argv, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT).returncode
            row = {'name': name, 'argv': argv, 'exit': status, 'seconds': time.monotonic() - begin}
            result['commands'].append(row)
            print(json.dumps(row), flush=True)
            if status:
                raise RuntimeError('qualification command failed: ' + name)
        for name, (location, source_key) in REQUIRED[scope].items():
            path = Path(location) if source_key else output / location
            value = json.loads(path.read_text())
            if not isinstance(value, dict):
                raise ValueError('invalid primary report')
            if source_key and value[source_key]['revision'] != result['source']['revision']:
                raise ValueError('primary report source mismatch')
            if scope == 'source':
                profile = runpy.run_path(str(ROOT / 'scripts/deployment-profile.py'))
                result['pytest'] = profile['summarize']([value])
                if result['pytest']['outcomes'] != {'passed': result['pytest']['cases']}:
                    raise ValueError('full disposable report contains skipped cases')
            destination = output / (name + '.json')
            if destination != path:
                shutil.copyfile(path, destination)
            result['artifacts'][name] = {'file': destination.name, 'sha256': digest(destination)}
        if scope != 'source':
            binary = Path('/opt/relay414-repair119/codex-runtime/bin/codex')
            result['official_cli'] = {'version': subprocess.check_output([str(binary), '--version'], text=True).strip(),
                                      'sha256': digest(binary.resolve(strict=True))}
        if identity(ROOT) != result['source']:
            raise ValueError('source changed during qualification')
        result['status'] = 'passed'
    except Exception as error:
        result.update(status='failed', error=str(error))
    finally:
        result['resources'] = {}
        for name in ('memory.peak', 'memory.events', 'cpu.stat', 'pids.peak'):
            try:
                result['resources'][name] = (Path('/sys/fs/cgroup') / name).read_text().strip()
            except OSError:
                result['resources'][name] = 'UNAVAILABLE'
        result.update(finished_at=now(), elapsed_seconds=time.monotonic() - started)
        save(output / 'result.json', result)
    return 0 if result['status'] == 'passed' else 1


class Docker:
    def __init__(self, source, output, image, base, cpus=None, memory=None):
        self.source, self.output, self.base = source, output, base
        self.run_id = uuid.uuid4().hex
        self.owned, self.uncertain, self.warnings = {}, {}, []
        self.logs, self.processes = [], {}
        self.image = json.loads(self.call(['image', 'inspect', image]))[0]['Id']
        self.limits = [*(['--cpus=' + cpus] if cpus else []),
                       *(['--memory=' + memory, '--memory-swap=' + memory] if memory else [])]

    def call(self, args, *, timeout=120):
        started = time.monotonic()
        row = {'argv': ['docker', *args], 'started_at': now()}
        try:
            result = subprocess.run(row['argv'], capture_output=True, text=True, timeout=timeout)
            row.update(exit=result.returncode, stderr=result.stderr)
        except BaseException as error:
            row['error'] = type(error).__name__ + ': ' + str(error)
            raise
        finally:
            row['seconds'] = time.monotonic() - started
            with (self.output / 'docker.jsonl').open('a') as log:
                log.write(json.dumps(row) + '\n')
        if result.returncode:
            raise DockerError(args[0], result.stderr)
        return result.stdout.strip()

    def inspect(self, value):
        result = subprocess.run(['docker', 'container', 'inspect', value], capture_output=True, text=True, timeout=30)
        if result.returncode:
            if re.search(r'No such (?:object|container)', result.stderr, re.I):
                return None
            raise RuntimeError('Docker inspection unavailable')
        return json.loads(result.stdout)[0]

    def adopt(self, scope, name):
        value = self.inspect(name)
        if value is not None:
            if value['Name'] != '/' + name or value['Config']['Labels'].get(LABEL) != self.run_id:
                raise ValueError('container ownership mismatch')
            self.owned[scope] = {'id': value['Id'], 'name': name, 'image': value['Image'],
                                 'host_config': {key: value['HostConfig'].get(key) for key in
                                                 ('NanoCpus', 'Memory', 'MemorySwap', 'PidMode', 'IpcMode',
                                                  'CgroupnsMode', 'NetworkMode', 'Binds', 'PortBindings')}}
        return value

    def prepare(self, scope, bundle, head):
        name = 'relay-qualification-' + self.run_id[:12] + '-' + scope
        self.uncertain[scope] = name
        # Record the name before create: cleanup can reconcile a lost acknowledgement.
        self.call(['create', '--name', name, '--label', LABEL + '=' + self.run_id,
                   '--privileged', '--cgroupns=private', '--network=' + ('none' if scope == 'source' else 'bridge'),
                   '--tmpfs', '/run:exec', '--tmpfs', '/run/lock:exec', '--tmpfs', '/tmp:exec',
                   *self.limits, '--entrypoint', '/lib/systemd/systemd', self.image])
        value = self.adopt(scope, name)
        if value is None:
            raise RuntimeError('created container could not be verified')
        self.uncertain.pop(scope)
        identifier = self.owned[scope]['id']
        if value['Image'] != self.image or value['HostConfig']['Binds'] or value['HostConfig']['PortBindings']:
            raise ValueError('unexpected container binding')
        self.call(['start', identifier])
        self.call(['cp', str(bundle), identifier + ':/var/tmp/source.bundle'])
        self.call(['exec', identifier, 'test', '!', '-e', str(CONTAINER_SOURCE)])
        self.call(['exec', identifier, 'git', 'init', '--quiet', str(CONTAINER_SOURCE)])
        self.call(['exec', identifier, 'git', '-C', str(CONTAINER_SOURCE), 'fetch', '/var/tmp/source.bundle', 'HEAD'])
        self.call(['exec', identifier, 'git', '-C', str(CONTAINER_SOURCE), 'checkout', '--detach', head])
        self.call(['exec', identifier, 'ssh-keygen', '-A'])
        deadline = time.monotonic() + 30
        while True:
            status = subprocess.run(['docker', 'exec', identifier, 'systemctl', 'is-system-running'],
                                    capture_output=True, text=True, timeout=10)
            jobs = self.call(['exec', identifier, 'systemctl', 'list-jobs', '--no-legend'])
            if status.stdout.strip() in {'running', 'degraded'} and not jobs:
                self.owned[scope]['manager'] = status.stdout.strip()
                self.owned[scope]['failed_units'] = self.call(['exec', identifier, 'systemctl', '--failed', '--no-legend'])
                break
            if time.monotonic() >= deadline:
                raise RuntimeError('container boot did not settle')
            time.sleep(.2)

    def launch(self, scope):
        argv = ['docker', 'exec', '-w', str(CONTAINER_SOURCE), self.owned[scope]['id'], 'python3',
                str(CONTAINER_SOURCE / 'scripts/run-privileged-qualification.py'), '--child', scope,
                '--output', str(CHILD_OUTPUT), '--base', self.base, '--run-id', self.run_id]
        log = (self.output / (scope + '-console.log')).open('wb')
        self.logs.append(log)
        # A cancellation exception must not discard a just-created client handle.
        self.launching = True
        try:
            process = subprocess.Popen(argv, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
            self.processes[scope] = process
        finally:
            self.launching = False
        return process

    def collect(self, scope, head):
        destination = self.output / scope
        destination.mkdir(mode=0o700)
        self.call(['cp', self.owned[scope]['id'] + ':' + str(CHILD_OUTPUT) + '/.', str(destination)])
        result = json.loads((destination / 'result.json').read_text())
        expected = commands(scope, CONTAINER_SOURCE, CHILD_OUTPUT, self.base)
        if (result.get('status') != 'passed' or result.get('scope') != scope or result.get('run_id') != self.run_id
                or result.get('source', {}).get('revision') != head
                or [(row['name'], row['argv']) for row in result['commands']] != expected
                or any(row['exit'] != 0 for row in result['commands'])
                or set(result['artifacts']) != set(REQUIRED[scope])):
            raise ValueError('incomplete or mismatched qualification scope')
        for name in REQUIRED[scope]:
            artifact = result['artifacts'][name]
            if artifact['file'] != name + '.json' or digest(destination / artifact['file']) != artifact['sha256']:
                raise ValueError('qualification primary artifact mismatch')
        return result

    def partial(self, scope, include_child=True):
        # Fixed owning-driver paths, available even when no happy report was written.
        destination = self.output / (scope + '-diagnostics')
        destination.mkdir(mode=0o700)
        locations = [str(CHILD_OUTPUT)] if include_child else []
        if scope != 'source':
            locations += DIAGNOSTICS + [FIXTURE + name + '.log' for name in SCOPE_LOGS[scope]]
            if scope == 'upgrade':
                locations += UPGRADE_DIAGNOSTICS
        result = {'locations': {}, 'errors': []}
        for location in locations:
            target = destination / location.lstrip('/')
            target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            for attempt in range(2):
                try:
                    # A failed directory copy may have left a partial destination.
                    if target.is_dir():
                        shutil.rmtree(target)
                    elif target.exists() or target.is_symlink():
                        target.unlink()
                    self.call(['cp', self.owned[scope]['id'] + ':' + location, str(target)])
                    result['locations'][location] = 'copied'
                    break
                except Exception as error:
                    if isinstance(error, DockerError) and 'Could not find the file ' in error.stderr:
                        result['locations'][location] = 'absent'
                        break
                    if attempt:
                        result['locations'][location] = 'error'
                        result['errors'].append(location + ': ' + str(error))
        result['files'] = {str(path.relative_to(destination)): digest(path)
                           for path in destination.rglob('*') if path.is_file() and not path.is_symlink()}
        return result

    def stop(self):
        errors = []
        for scope, name in list(self.uncertain.items()):
            try:
                if self.adopt(scope, name) is None:
                    raise RuntimeError('uncertain creation not reconciled: ' + name)
                self.uncertain.pop(scope)
            except Exception as error:
                errors.append('reconcile ' + scope + ': ' + str(error))
        for row in self.owned.values():
            try:
                current = self.inspect(row['id'])
                if current is None:
                    raise RuntimeError('owned container disappeared before export')
                try:
                    self.call(['stop', '--timeout', '10', row['id']], timeout=20)
                except Exception as error:
                    self.warnings.append(str(error))
                    self.call(['kill', row['id']], timeout=15)
                if self.inspect(row['id'])['State']['Running']:
                    raise RuntimeError('owned container stop unconfirmed')
                row['stopped'] = True
            except Exception as error:
                errors.append('stop ' + row['name'] + ': ' + str(error))
        return errors

    def remove(self, retain=()):
        errors = []
        for scope, row in self.owned.items():
            if scope in retain:
                errors.append('evidence export incomplete; owned container retained: ' + row['id'])
                continue
            try:
                self.call(['rm', '--force', '--volumes', row['id']], timeout=30)
                if self.inspect(row['id']) is not None:
                    raise RuntimeError('owned container removal unconfirmed')
            except Exception as error:
                errors.append('remove ' + row['name'] + ': ' + str(error))
        return errors


def schedule(engine, mode, scopes):
    active, finished = {}, set()
    pending = list(SCOPES)
    if mode == 'overlap':
        pending = ['single', 'source', 'upgrade']
    while pending or active:
        for scope in list(pending):
            ready = not active if mode == 'serial' else (scope != 'upgrade' or 'source' in finished)
            if ready:
                started = time.monotonic()
                process = engine.launch(scope)
                scopes[scope].update(process=process, started_at=now(), state='running', started=started)
                active[scope] = process
                pending.remove(scope)
                if getattr(engine, 'cancelled', False):
                    raise KeyboardInterrupt
        for scope, process in list(active.items()):
            code = process.poll()
            if code is not None:
                scopes[scope].update(exit=code, seconds=time.monotonic() - scopes[scope]['started'],
                                     state='passed' if code == 0 else 'failed')
                finished.add(scope)
                del active[scope]
                if code:
                    raise RuntimeError('qualification scope failed: ' + scope)
        if active:
            time.sleep(.05)


def execute(source, output, image, base, mode, cpus=None, memory=None):
    started = time.monotonic()
    report = {'started_at': now(), 'mode': mode, 'status': 'failed', 'scopes':
              {scope: {'state': 'not-started'} for scope in SCOPES}, 'base': base,
              'errors': [], 'phases_seconds': {}}
    engine, execution_started = None, None
    output.mkdir(mode=0o700, parents=True)
    cleaning = False
    old_handlers = {}
    def interrupt(signum, _frame):
        report['status'] = 'failed'
        report['errors'].append('cancelled by ' + signal.Signals(signum).name)
        if engine is not None:
            engine.cancelled = True
        if not cleaning and not getattr(engine, 'launching', False):
            raise KeyboardInterrupt
    for kind in (signal.SIGINT, signal.SIGTERM):
        old_handlers[kind] = signal.signal(kind, interrupt)
    try:
        report['source'] = identity(source)
        engine = Docker(source, output, image, base, cpus, memory)
        report.update(image=engine.image, run_id=engine.run_id, limits={'cpus': cpus, 'memory': memory},
                      host={'cpus': os.cpu_count(), 'loadavg_before': os.getloadavg(),
                            'memory': [line for line in Path('/proc/meminfo').read_text().splitlines()
                                       if line.startswith(('MemTotal:', 'MemAvailable:'))]})
        bundle = output / 'source.bundle'
        subprocess.run(['git', '-C', str(source), 'bundle', 'create', str(bundle), 'HEAD'], check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        report['bundle_sha256'] = digest(bundle)
        if identity(source) != report['source']:
            raise ValueError('source changed while creating qualification bundle')
        for scope in SCOPES:
            engine.prepare(scope, bundle, report['source']['revision'])
        report['containers'] = engine.owned
        report['phases_seconds']['setup'] = time.monotonic() - started
        execution_started = time.monotonic()
        schedule(engine, mode, report['scopes'])
        report['status'] = 'passed'
    except BaseException as error:
        report['status'] = 'failed'
        report['errors'].append(type(error).__name__ + ': ' + str(error))
    finally:
        cleaning = True
        begin = time.monotonic()
        report['phases_seconds']['execution' if execution_started is not None else 'setup'] = (
            begin - (execution_started if execution_started is not None else started))
        if engine is not None:
            # Stop container descendants first, then reap every client, export, and remove.
            cleanup_errors = []
            try:
                cleanup_errors.extend(engine.stop())
            except Exception as error:
                cleanup_errors.append('stop: ' + str(error))
            for scope, process in engine.processes.items():
                row = report['scopes'][scope]
                row.update(argv=process.args, pid=process.pid)
                was_running = process.poll() is None
                try:
                    if process.poll() is None:
                        try:
                            process.wait(timeout=5)
                        except subprocess.TimeoutExpired:
                            try:
                                os.killpg(process.pid, signal.SIGKILL)
                            except ProcessLookupError:
                                pass
                    process.wait(timeout=5)
                    row['exit'] = process.returncode
                    if row['state'] not in {'passed', 'failed'} or was_running:
                        row['state'] = 'cancelled'
                except Exception as error:
                    cleanup_errors.append('reap ' + scope + ': ' + str(error))
            cleanup_seconds = time.monotonic() - begin
            begin = time.monotonic()
            retain = []
            for scope in engine.owned:
                collected = False
                try:
                    report['scopes'][scope]['result'] = engine.collect(scope, report['source']['revision'])
                    collected = True
                except Exception as error:
                    report['errors'].append('export ' + scope + ': ' + str(error))
                    report['status'] = 'failed'
                try:
                    diagnostics = engine.partial(scope, include_child=not collected)
                    report['scopes'][scope]['diagnostics'] = diagnostics
                    report['errors'].extend('diagnostic export ' + scope + ': ' + error
                                            for error in diagnostics['errors'])
                    if diagnostics['errors']:
                        retain.append(scope)
                except Exception as error:
                    report['errors'].append('diagnostic export ' + scope + ': ' + str(error))
                    retain.append(scope)
            report['phases_seconds']['export'] = time.monotonic() - begin
            begin = time.monotonic()
            try:
                cleanup_errors.extend(engine.remove(retain=retain))
            except Exception as error:
                cleanup_errors.append('remove: ' + str(error))
            report.update(containers=engine.owned, cleanup_errors=cleanup_errors, warnings=engine.warnings,
                          uncertain_containers=getattr(engine, 'uncertain', {}),
                          retained_containers={scope: engine.owned[scope] for scope in retain})
            if cleanup_errors or report['errors'] or any(row['state'] != 'passed' for row in report['scopes'].values()):
                report['status'] = 'failed'
            for log in engine.logs:
                log.close()
            report['phases_seconds']['cleanup'] = cleanup_seconds + time.monotonic() - begin
        for row in report['scopes'].values():
            row.pop('process', None)
            if 'started' in row:
                row.setdefault('seconds', time.monotonic() - row.pop('started'))
        report['phases_seconds'].setdefault('cleanup', 0)
        if 'host' in report:
            report['host']['loadavg_after'] = os.getloadavg()
        try:
            report['source_after'] = identity(source)
            if report['source_after'] != report.get('source'):
                raise ValueError('source changed during qualification')
        except Exception as error:
            report['errors'].append(str(error))
            report['status'] = 'failed'
        report.update(finished_at=now(), elapsed_seconds=time.monotonic() - started)
        for kind, handler in old_handlers.items():
            signal.signal(kind, handler)
        save(output / 'result.json', report)
    print('PRIVILEGED_QUALIFICATION=' + json.dumps({key: report[key] for key in
          ('status', 'mode', 'source', 'elapsed_seconds', 'phases_seconds') if key in report}), flush=True)
    return 0 if report['status'] == 'passed' else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--disposable-test', action='store_true')
    parser.add_argument('--source', type=lambda path: Path(path).resolve(), default=ROOT)
    parser.add_argument('--image')
    parser.add_argument('--base', required=True)
    parser.add_argument('--output', type=lambda path: Path(path).resolve(), required=True)
    parser.add_argument('--mode', choices=('serial', 'overlap'), default='overlap')
    parser.add_argument('--cpus')
    parser.add_argument('--memory')
    parser.add_argument('--child', choices=SCOPES, help=argparse.SUPPRESS)
    parser.add_argument('--run-id', help=argparse.SUPPRESS)
    args = parser.parse_args()
    if not re.fullmatch('[a-f0-9]{40}', args.base):
        parser.error('an exact base SHA is required')
    if args.child:
        return child(args.child, args.output, args.base, args.run_id)
    if not args.disposable_test or sys.platform != 'linux' or not args.image:
        parser.error('Linux, explicit --disposable-test and a trusted prerequisite --image are required')
    if args.output.is_relative_to(args.source):
        parser.error('private evidence output must be outside the source checkout')
    return execute(args.source, args.output, args.image, args.base, args.mode, args.cpus, args.memory)


if __name__ == '__main__':
    raise SystemExit(main())
