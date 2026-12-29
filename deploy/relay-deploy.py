#!/usr/bin/env python3
"""Relay's owner-operated Native Debian installation and maintenance entrypoint."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time
import uuid

sys.dont_write_bytecode = True
from config import require
from ansible_transport import hold_target
from lifecycle import (report_failure, observe_target_mutation, observe_backend_start, observe_failure_state,
                       start_failure_observation, stop_failure_observation, print_terminal_failure)
from timing import public_ansible_timing

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / 'deploy/ansible'

def command(argv, **kwargs):
    return subprocess.run([str(a) for a in argv], check=True, text=True, capture_output=True, **kwargs).stdout.strip()

def git(root, *args):
    return command(['git', '-c', 'core.hooksPath=/dev/null', '-c', 'core.fsmonitor=false', '-C', root, *args])

def clean_git(root):
    require(Path(git(root, 'rev-parse', '--show-toplevel')).resolve() == root.resolve(), 'source-root')
    require(not git(root, 'status', '--porcelain', '--untracked-files=all'), 'clean-source')
    revision = git(root, 'rev-parse', 'HEAD^{commit}')
    require(re.fullmatch('[0-9a-f]{40}', revision), 'source-revision')
    return revision

def source_identity(root):
    revision = clean_git(root)
    listing = git(root, 'ls-tree', '-r', revision)
    require(listing and all(row.split()[0] in ['100644', '100755'] for row in listing.splitlines()),
            'regular-source-files')
    return {'revision': revision, 'tree': git(root, 'rev-parse', revision + '^{tree}'),
            'sourceTreeSha256': hashlib.sha256(listing.encode()).hexdigest()}


def apply_guard(target, key, namespace):
    # The same reviewed stdlib-only lock implementation runs on the target for
    # an owner apply and locally for the installed helper. No credential or
    # user-selected command is passed to the holder.
    from lifecycle import failure_reporting_source
    source = failure_reporting_source() + (ROOT / 'deploy/deployment_lock.py').read_text()
    remote = ['/usr/bin/python3', '-I', '-c', source,
              '/var/lib/' + namespace + '-deployment.lock']
    return hold_target(target, key, remote, 'DEPLOYMENT_LOCK_READY')

def release_guard(guard):
    """Retain the primary operation failure if releasing its holder also fails."""
    failing = sys.exc_info()[0] is not None
    try:
        guard.stdin.close()
        require(guard.wait(timeout=30) == 0, 'host-operation-guard-final-check;inspect-before-retry')
    except Exception as error:
        report_failure(error, 'guard-release')
        if not failing:
            raise
        print('RELAY_DEPLOYMENT_WARNING=host-operation-guard-final-check-unproven;primary-failure-preserved;inspect-before-retry',
              file=sys.stderr, flush=True)

def run_backend(argv, cwd, env, log, guard=None, extra_guard=None):
    log.flush()
    offset = os.fstat(log.fileno()).st_size
    if '--check' not in argv and '--syntax-check' not in argv:
        observe_target_mutation()
    env = os.environ.copy() if env is None else dict(env)
    env['ANSIBLE_CALLBACK_PLUGINS'] = str(BACKEND / 'callback_plugins')
    env['ANSIBLE_CALLBACKS_ENABLED'] = 'relay_timing'
    # The lifecycle UUID is shared across backend invocations; a standalone
    # invocation receives one correlation ID without creating lifecycle authority.
    operation = env.get('RELAY_TIMING_OPERATION', '')
    if not re.fullmatch(r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}', operation):
        operation = str(uuid.uuid4())
    env['RELAY_TIMING_OPERATION'] = operation
    invocation = str(uuid.uuid4())
    env['RELAY_TIMING_INVOCATION'] = invocation
    process = subprocess.Popen(argv, cwd=cwd, env=env, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    observe_backend_start()
    started = time.monotonic()
    next_progress = started + 30
    # The existing private Ansible log remains the primary diagnostic source.
    # Only fixed source-owned phase names are projected into the Actions log.
    pending = b''
    dependency = 'ansible-playbook'
    dependencies = {
        'relay_artifacts': 'release-artifacts', 'relay_runtime': 'native-runtime',
        'relay_codex_runtime': 'codex-package-and-runtime', 'relay_native_github': 'native-github',
        'relay_runner': 'production-runner-package',
    }
    print('RELAY_DEPLOYMENT_PROGRESS=backend;dependency=ansible-playbook;state=started', flush=True)
    def observe(remaining=65536):
        nonlocal offset, pending, dependency, next_progress
        log.flush()
        # Read through a separate descriptor: the backend's shared write offset
        # must never move while observing progress. Bound each observation.
        with open(log.name if isinstance(log.name, str) else '/proc/self/fd/' + str(log.fileno()), 'rb') as reader:
            reader.seek(offset)
            chunk = reader.read(min(65536, remaining))
        offset += len(chunk)
        pending += chunk
        while b'\n' in pending:
            raw, pending = pending.split(b'\n', 1)
            if len(raw) > 4096:
                continue
            line = raw.decode('utf-8', errors='replace')
            if public_ansible_timing(line, operation, invocation):
                print(line, flush=True)
            match = re.fullmatch(r'TASK \[([^\]]+)\] \*+', line)
            if match:
                name = match[1].split(' : ', 1)[0]
                current = dependencies.get(name)
                if current and current != dependency:
                    dependency = current
                    print(f'RELAY_DEPLOYMENT_PROGRESS=backend;dependency={dependency};state=running;elapsed_seconds={int(time.monotonic()-started)}', flush=True)
                    next_progress = time.monotonic() + 30
        if len(pending) > 4096:
            pending = b'oversized:'
        return bool(chunk)
    try:
        while process.poll() is None:
            observe()
            if time.monotonic() >= next_progress:
                print(f'RELAY_DEPLOYMENT_PROGRESS=backend-running;dependency={dependency};elapsed_seconds={int(time.monotonic()-started)}', flush=True)
                next_progress = time.monotonic() + 30
            if any(holder is not None and holder.poll() is not None for holder in [guard, extra_guard]):
                raise RuntimeError('host-operation-guard-lost;inspect-before-retry')
            try:
                process.wait(timeout=1)
            except subprocess.TimeoutExpired:
                pass
        if any(holder is not None and holder.poll() is not None for holder in [guard, extra_guard]):
            raise RuntimeError('host-operation-guard-lost;inspect-before-retry')
        # Ansible can finish with a burst larger than one observation chunk.
        # Drain only the bytes already written at child exit.
        final_offset = os.fstat(log.fileno()).st_size
        while offset < final_offset and observe(final_offset - offset):
            pass
        observe_failure_state(boundary='backend-returned', backend=dependency, backend_exit=process.returncode)
        print(f'RELAY_ANSIBLE_TIMING=operation={operation};invocation={invocation};kind=backend;wall_ms={int((time.monotonic()-started)*1000)}', flush=True)
        print(f'RELAY_DEPLOYMENT_PROGRESS=backend;dependency={dependency};state={"completed" if process.returncode == 0 else "failed"};exit={process.returncode};elapsed_seconds={int(time.monotonic()-started)}', flush=True)
        return process.returncode
    finally:
        primary = sys.exc_info()[1]
        if primary is not None:
            observe_failure_state(backend=dependency, backend_exit=process.returncode)
        try:
            if process.poll() is None or primary is not None:
                try:
                    os.killpg(process.pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait(timeout=10)
                # Parent exit alone does not stop an ignoring descendant in
                # this invocation's own controller group. Remote effects remain
                # uncertain and are reconciled through the original operation.
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
        except Exception as secondary:
            report_failure(secondary, 'backend-cleanup', private_log=log.name if isinstance(log.name, str) else None)
            if primary is None:
                raise
            print('RELAY_DEPLOYMENT_WARNING=backend-cleanup-unproven;primary-failure-preserved;inspect-before-retry',
                  file=sys.stderr, flush=True)

def arguments():
    class Parser(argparse.ArgumentParser):
        def error(self, message):
            super().error('Invalid or retired deployment arguments. Use --help for the Native interface.')
    parser = Parser(description=__doc__)
    parser.add_argument('--config', required=True, type=Path)
    parser.add_argument('--connection', choices=['ssh', 'local'])
    parser.add_argument('--phase', required=True, choices=['validate', 'install', 'bootstrap', 'apply', 'upgrade',
        'check', 'post-check', 'inventory', 'diagnose', 'workflow-project', 'workflow-verify',
        'workflow-deployment-project', 'owner-lifecycle-bootstrap', 'runner-enable', 'runner-register', 'prepare-reservation-recovery', 'repair'])
    parser.add_argument('--requested-revision')
    parser.add_argument('--resolved-revision')
    parser.add_argument('--consumer-root', type=Path)
    parser.add_argument('--consumer-revision')
    parser.add_argument('--local-reconcile', action='store_true', help=argparse.SUPPRESS)
    parser.add_argument('--workflow-consumer-revision', help=argparse.SUPPRESS)
    parser.add_argument('--repository')
    parser.add_argument('--projection-output', type=Path)
    parser.add_argument('--expected-installed-head')
    parser.add_argument('--git-config-receipt', type=Path)
    parser.add_argument('--log-root', type=Path, default=Path('/tmp/relay-deployment'))
    for flag in ['upgrade', 'workflow-projection', 'bootstrap', 'owner-lifecycle-bootstrap', 'runner-enable', 'runner-register',
                 'install-recovery', 'lifecycle-recovery']:
        parser.add_argument('--authorize-' + flag, action='store_true')
    parser.add_argument('--install-recovery-operation')
    parser.add_argument('--install-recovery-target')
    parser.add_argument('--lifecycle-recovery-operation')
    parser.add_argument('--native-reservation-attempt', type=int)
    parser.add_argument('--ordinary-apply', action='store_true',
                        help='Keep a verified unchanged General pool available; refuse Runner maintenance')
    parser.add_argument('--native-ordinary-attempt', type=int, help=argparse.SUPPRESS)
    parser.add_argument('--authorize-repair', action='store_true')
    parser.add_argument('--repair-failed-operation')
    parser.add_argument('--repair-target')
    parser.add_argument('--repair-config-sha256')
    parser.add_argument('--repair-operation', help='Exact correction UUID for completion readback after pending was cleared')
    return parser.parse_args()


def run(args):
    from native_installation import run as install
    return install(args, ROOT, source_identity=source_identity, apply_guard=apply_guard,
                   release_guard=release_guard, run_backend=run_backend)


def main():
    observation = start_failure_observation('deployment')
    previous = signal.getsignal(signal.SIGTERM)
    def terminate(signum, frame):
        raise KeyboardInterrupt('Native deployment terminated')
    signal.signal(signal.SIGTERM, terminate)
    try:
        run(arguments())
        return 0
    except (Exception, KeyboardInterrupt) as error:
        print_terminal_failure(error, 'native-deployment', report_failure)
        print('RELAY_NATIVE_DEPLOYMENT_UNPROVEN;inspect-original-operation-and-private-log-before-retry', file=sys.stderr)
        return 1
    finally:
        signal.signal(signal.SIGTERM, previous)
        stop_failure_observation(observation)


if __name__ == '__main__':
    raise SystemExit(main())
