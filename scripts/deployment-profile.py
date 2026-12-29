#!/usr/bin/env python3
"""Summarize existing pytest case reports without publishing private diagnostics."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path
import re


PHASES = {'setup', 'call', 'teardown'}


def inventory(reports, *, collection=False):
    cases = {}
    for report in reports:
        if report['exit_status'] != 0 or report['collection_issues'] or not report['cases']:
            raise ValueError('unsuccessful or empty case report')
        for node, case in report['cases'].items():
            if node in cases or not case['selected']:
                raise ValueError('duplicate or excluded case')
            phases = case['phases']
            if collection:
                if phases:
                    raise ValueError('expected collection-only inventory')
            else:
                skipped = any(p['outcome'] == 'skipped' for p in phases.values())
                expected = {'setup', 'teardown'} if phases.get('setup', {}).get('outcome') == 'skipped' else PHASES
                if (set(phases) != expected or any(p['outcome'] not in {'passed', 'skipped'} or 'xfail' in p
                                                 for p in phases.values())
                        or skipped and any(not p.get('reason') for p in phases.values() if p['outcome'] == 'skipped')):
                    raise ValueError('missing, failed, xfail or unattributed execution phase')
                for phase in phases.values():
                    duration = phase['duration_seconds']
                    if not isinstance(duration, (int, float)) or not math.isfinite(duration) or duration < 0:
                        raise ValueError('invalid phase duration')
            cases[node] = case
    return cases


def reconcile(expected, actual):
    if set(expected) != set(actual):
        raise ValueError('case inventories differ')
    for node in expected:
        left, right = expected[node]['phases'], actual[node]['phases']
        if left and ({k: (v['outcome'], v.get('reason')) for k, v in left.items()}
                     != {k: (v['outcome'], v.get('reason')) for k, v in right.items()}):
            raise ValueError('case outcomes or skip reasons differ')


def public_name(node):
    # Parameter IDs and failure/skip text can contain private paths or inputs.
    name = node.split('[', 1)[0]
    return name if re.fullmatch(r'deploy/(?:ansible/)?tests/test_[a-zA-Z0-9_]+\.py(?:::[a-zA-Z0-9_]+)+', name) else 'other-case'


def summarize(reports):
    cases = inventory(reports)
    outcomes = Counter()
    totals = Counter()
    groups = defaultdict(Counter)
    files = defaultdict(Counter)
    fixtures = defaultdict(Counter)
    launches = Counter()
    for node, case in cases.items():
        phases = case['phases']
        outcomes['skipped' if any(p['outcome'] == 'skipped' for p in phases.values()) else 'passed'] += 1
        for name, phase in phases.items():
            totals[name] += phase['duration_seconds']
            groups[public_name(node)][name] += phase['duration_seconds']
            files[public_name(node).split('::')[0]][name] += phase['duration_seconds']
        groups[public_name(node)]['cases'] += 1
        files[public_name(node).split('::')[0]]['cases'] += 1
    for report in reports:
        launches.update({k: v for k, v in report.get('subprocess_launches', {}).items()
                         if k in {'ansible-playbook', 'node', 'git', 'bash', 'python', 'other'}})
        for name, timing in report.get('fixtures', {}).items():
            if re.fullmatch('[a-zA-Z_][a-zA-Z0-9_]*', name):
                fixtures[name].update(timing)
    return {'cases': len(cases), 'outcomes': dict(outcomes),
            'inventory_sha256': hashlib.sha256('\n'.join(sorted(cases)).encode()).hexdigest(),
            'phases_seconds': dict(totals),
            'files': {k: dict(v) for k, v in sorted(files.items())},
            'subprocess_launches': dict(launches),
            'pytest_process_seconds': [r.get('elapsed_seconds') for r in reports],
            'slow_cases': sorted(({'name': k, **v} for k, v in groups.items()),
                                 key=lambda v: sum(v.get(p, 0) for p in PHASES), reverse=True)[:20],
            'fixture_setup_inclusive': sorted(({'name': k, **v} for k, v in fixtures.items()),
                                               key=lambda v: v['seconds'], reverse=True)[:15]}


def write_summary(path, result):
    with path.open('a') as output:
        # Full per-file data remains available in the log; keep the rendered
        # step summary short enough to scan.
        compact = {key: value for key, value in result.items() if key != 'files'}
        output.write('\nDeployment pytest profile (seconds; diagnostic, no timing gate):\n\n```json\n'
                     + json.dumps(compact, indent=2, sort_keys=True) + '\n```\n\n'
                     'Fixture setup is inclusive and overlaps nested fixtures; do not add it to phase totals. '
                     'Case labels omit parameter IDs. Skips retain their reasons in the test log, not this summary.\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reports', nargs='+', type=Path)
    parser.add_argument('--expected', nargs='+', type=Path)
    parser.add_argument('--collection', action='store_true', help='expected report is collection-only')
    parser.add_argument('--require-no-skips', action='store_true', help='require executed capability proof, e.g. paired refresh')
    parser.add_argument('--summary', type=Path, help='append public-safe Markdown to a step summary')
    args = parser.parse_args()
    reports = [json.loads(p.read_text()) for p in args.reports]
    if args.expected:
        expected = inventory([json.loads(p.read_text()) for p in args.expected], collection=args.collection)
        reconcile(expected, inventory(reports))
    result = summarize(reports)
    if args.require_no_skips and result['outcomes'].get('skipped', 0):
        raise ValueError('required capability proof contains skipped cases')
    print(json.dumps(result, indent=2, sort_keys=True))
    if args.summary:
        write_summary(args.summary, result)


if __name__ == '__main__':
    main()
