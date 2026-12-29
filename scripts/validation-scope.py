#!/usr/bin/env python3
"""Conservative Public CI selection. Unknown or incomplete input runs full checks."""
import argparse
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
SCOPES = ('full', 'documentation', 'roles', 'dispatcher', 'bounded')
ROLE_NAMES = ('architect', 'bigboss', 'task-coordinator', 'developer', 'project-manager',
              'reviewer', 'role-cards')
ROLE_PATHS = {f'docs/codex/{name}.md' for name in ROLE_NAMES} | {
    f'.codex/agents/{name}.toml' for name in
    ('architect', 'bigboss', 'coordinator', 'developer', 'project_manager', 'reviewer')}
# These scripts qualify/measure only this independent package. Their shared
# toolchain/provider inputs stay outside the allowlist and retain full coverage.
DISPATCHER_SCRIPTS = {
    'scripts/qualify-notification-dispatcher.py',
    'scripts/qualify-notification-dispatcher.ps1',
    'scripts/measure-notification-dispatcher.mjs',
    'scripts/notification-skill-probe.mjs',
}
# Source/delivery checks deliberately remain common: instructions and package
# changes reach boot, export, role projection and indirect consumer contracts.
REQUIRED_STEPS = {
    'source': ('whitespace', 'node', 'governance', 'consumers', 'scan'),
    'deployment': ('tests', 'scanner'),
    'runtime': ('dependencies', 'sandbox', 'release', 'installed', 'contracts'),
    'installed-runtime': ('installed',),
    'publisher-readiness': ('publisher',),
}


def category(name):
    path = PurePosixPath(name)
    if path.is_absolute() or '..' in path.parts or path.as_posix() != name:
        return None
    if name in ROLE_PATHS:
        return 'roles'
    if name == 'README.md' or (name.startswith(('docs/qualification/', 'docs/evidence/',
                                              'docs/audits/')) and path.suffix == '.md'):
        return 'documentation'
    if name.startswith('packages/notification-dispatcher/') or name in DISPATCHER_SCRIPTS:
        return 'dispatcher'
    # In particular: AGENTS, boot/governance, validation guidance and scripts,
    # workflows, installation/runtime and all unknown paths use full coverage.
    return None


def select(paths, *, complete=True, event='pull_request'):
    if event != 'pull_request':
        return 'full', 'main push or non-PR execution retains full ordinary coverage'
    if not complete or not paths:
        return 'full', 'comparison unavailable, incomplete or empty'
    categories = {category(path) for path in paths}
    if None in categories:
        return 'full', 'unknown, sensitive or ambiguous changed inputs'
    if len(categories) > 1:
        # All three bounded categories retain the same source/delivery and
        # focused deployment checks, so their union is already fully covered.
        return 'bounded', 'known check union: ' + ', '.join(sorted(categories))
    scope, = categories
    return scope, 'every changed input belongs to the bounded ' + scope + ' scope'


def git(*args, root=ROOT):
    return subprocess.check_output(['git', '-C', str(root), *args], stderr=subprocess.PIPE).decode().strip()


def comparison(base, head, *, root=ROOT):
    """Use the entire PR comparison; --no-renames includes BOTH rename inputs."""
    if not all(re.fullmatch(r'[0-9a-f]{40}', value or '') and value != '0' * 40
               for value in (base, head)):
        raise ValueError('missing exact base/head')
    if git('rev-parse', 'HEAD', root=root) != head:
        raise ValueError('checkout differs from the published head')
    if git('rev-parse', '--is-shallow-repository', root=root) != 'false':
        raise ValueError('shallow comparison')
    git('cat-file', '-e', base + '^{commit}', root=root)
    ancestors = git('merge-base', '--all', base, head, root=root).splitlines()
    if len(ancestors) != 1:
        raise ValueError('missing or ambiguous merge base')
    raw = subprocess.check_output(['git', '-C', str(root), 'diff', '--name-status', '-z',
                                   '--no-renames', ancestors[0], head], stderr=subprocess.PIPE)
    fields = raw.decode('utf-8').split('\0')
    if fields.pop() != '' or len(fields) % 2:
        raise ValueError('incomplete name-status comparison')
    paths = []
    for status, path in zip(fields[::2], fields[1::2]):
        if status not in ('A', 'D', 'M') or not path:
            raise ValueError('unsupported changed input')
        paths.append(path)
    return sorted(set(paths))


def verify_job(job, scope, steps):
    """Check actual Actions step outcomes before exposing aggregate evidence."""
    if scope not in SCOPES or job not in REQUIRED_STEPS:
        raise ValueError('missing or invalid selection')
    if steps.get('scope', {}).get('outcome') != 'success':
        raise ValueError('scope selection did not execute successfully')
    required = REQUIRED_STEPS[job]
    if scope != 'full' and job in ('runtime', 'installed-runtime'):
        required = ('exclusions',)
    for name in required:
        if steps.get(name, {}).get('outcome') != 'success':
            raise ValueError(f'{job}: required {name} work missing or unsuccessful')
    # Paired refresh is required only by full ordinary scope; focused deployment
    # still runs its real local-role and workflow dependencies.
    if job == 'deployment' and scope == 'full':
        if steps.get('refresh', {}).get('outcome') != 'success':
            raise ValueError('deployment: required paired refresh proof missing')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify-job', choices=REQUIRED_STEPS)
    args = parser.parse_args()
    if args.verify_job:
        scope = os.environ.get('VALIDATION_SCOPE', '')
        verify_job(args.verify_job, scope, json.loads(os.environ['STEP_OUTCOMES']))
        with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as output:
            output.write('scope=' + scope + '\n')
        print(f'{args.verify_job}: applicable {scope} checks executed successfully')
        return
    paths = []
    error = None
    try:
        paths = comparison(os.environ.get('BASE_SHA'), os.environ.get('HEAD_SHA'))
    except (ValueError, OSError, UnicodeError, subprocess.SubprocessError) as failure:
        error = type(failure).__name__
    scope, reason = select(paths, complete=error is None, event=os.environ.get('GITHUB_EVENT_NAME'))
    report = {'scope': scope, 'reason': reason, 'comparison_error': error, 'changed_inputs': paths}
    print(json.dumps(report, indent=2))
    if os.environ.get('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as output:
            output.write('scope=' + scope + '\n')
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as summary:
            summary.write('Validation scope: **' + scope + '** — ' + reason + '.\n\n'
                          'Complete changed-input comparison and check commands are in this job log. '
                          'See `docs/validation.md` for retained coverage and exclusions.\n')


if __name__ == '__main__':
    main()
