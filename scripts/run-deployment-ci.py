#!/usr/bin/env python3
"""Run ordinary deployment trees in isolated processes and reconcile execution."""
import argparse
import json
import os
from pathlib import Path
import resource
import runpy
import signal
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
PROFILE = runpy.run_path(str(ROOT / 'scripts/deployment-profile.py'))
SUITES = ('deploy/tests', 'deploy/ansible/tests')


def run_processes(commands):
    processes = []
    try:
        for command in commands:
            processes.append(subprocess.Popen(command, start_new_session=True))
        codes = [process.wait() for process in processes]
        if any(codes):
            raise RuntimeError('deployment process exits: ' + str(codes))
    except BaseException:
        # Give pytest its normal interrupt/fixture teardown before force. This
        # owns the direct children, not every session a test may itself create.
        for process in processes:
            if process.poll() is None:
                try:
                    os.killpg(process.pid, signal.SIGINT)
                except ProcessLookupError:
                    pass
        deadline = time.monotonic() + 20
        for process in processes:
            try:
                process.wait(timeout=max(.01, deadline - time.monotonic()))
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                process.wait()
        raise


def execute(output, mode):
    if os.geteuid() == 0:
        raise ValueError('ordinary CI only; use the unchanged single full --disposable entrypoint for qualification')
    output.mkdir(parents=True, exist_ok=True)
    entry = [sys.executable, str(ROOT / 'scripts/test-deployment.py')]
    expected = output / 'collection.json'
    started = time.monotonic()
    initial_usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    expected.unlink(missing_ok=True)
    run_processes([[*entry, '--case-report', str(expected), '--', '--collect-only', '-qq']])
    groups = [SUITES] if mode == 'sequential' else [(suite,) for suite in SUITES]
    paths = [output / f'cases-{index}.json' for index in range(len(groups))]
    # Refuse stale evidence if this command is reused after interruption.
    for path in paths:
        path.unlink(missing_ok=True)
    run_processes([[*entry, '--case-report', str(path), '--', *group] for path, group in zip(paths, groups)])
    reports = [json.loads(path.read_text()) for path in paths]
    PROFILE['reconcile'](PROFILE['inventory']([json.loads(expected.read_text())], collection=True),
                         PROFILE['inventory'](reports))
    summary = PROFILE['summarize'](reports)
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    summary.update(arrangement=mode, elapsed_seconds=time.monotonic() - started,
                   child_cpu_seconds=usage.ru_utime + usage.ru_stime - initial_usage.ru_utime - initial_usage.ru_stime,
                   cpus=os.cpu_count())
    (output / 'summary.json').write_text(json.dumps(summary, indent=2, sort_keys=True) + '\n')
    print('DEPLOYMENT_PROFILE=' + json.dumps(summary, sort_keys=True), flush=True)
    return reports, summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode', choices=['sequential', 'parallel'], default='sequential')
    parser.add_argument('--output', type=lambda path: Path(path).resolve(), required=True)
    parser.add_argument('--summary', type=Path)
    args = parser.parse_args()
    def interrupt(_signum, _frame):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, interrupt)
    _, summary = execute(args.output, args.mode)
    if args.summary:
        PROFILE['write_summary'](args.summary, summary)


if __name__ == '__main__':
    main()
