"""Public consumer wiring; no installed runner or GitHub qualification is implied."""

import itertools
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = ROOT / '.github/workflows'
NODE = shutil.which('node')
HEAD = 'a' * 40
sys.path.insert(0, str(ROOT / 'deploy'))
from workflow_projection import render, general_pool_label


def self_config():
    """Synthetic inputs with the public consumer's non-secret workflow wiring."""
    config = json.loads((ROOT / 'deploy/example.json').read_text())
    config['source']['repository'] = 'https://github.com/jresearchsoftware/codex-relay.git'
    config['consumer']['repository'] = 'jresearchsoftware/codex-relay'
    config['consumer']['owner'] = 'foal'
    # Legacy input is intentionally retained to exercise migration readers.
    config['environment']['runner'] = {'user':'codex-relay-runner', 'name':'codex-relay-runner',
        'scope':'organization', 'group':'codex-relay-runner', 'labels':['codex-relay']}
    config['environment']['generalRunner'].update(user='codex-relay-general-runner', name='codex-relay-general-runner')
    config['environment']['localApply'] = {'source': 'installed'}
    return config


def workflow(name):
    # Managed workflows are tested from canonical source at a synthetic pinned
    # product revision. The repository projection remains the installed owner
    # version until an accepted release is explicitly projected and reviewed.
    sources = render(self_config(), HEAD, ROOT)
    raw = sources.get('.github/workflows/' + name)
    value = yaml.safe_load(raw if raw is not None else (WORKFLOWS / name).read_bytes())
    # PyYAML's YAML 1.1 boolean resolver recognizes GitHub's unquoted `on` key.
    if True in value:
        value['on'] = value.pop(True)
    return value


def control_step(value):
    job, = value['jobs'].values()
    step, = job['steps']
    return job, step


def javascript(step):
    script = step['run'].split("<<'NODE'\n", 1)[1]
    return script.rsplit('\nNODE', 1)[0]


class ConsumerWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.validation = workflow('relay-exact-head-validation.yml')


    def test_candidate_keeps_disposable_exact_head_validation(self):
        self.assertEqual(set(self.validation['on']), {'pull_request', 'push'})
        self.assertEqual(self.validation['permissions'], {'contents': 'read'})
        self.assertEqual(self.validation['jobs']['candidate']['name'], 'Candidate checks')
        for key, job in self.validation['jobs'].items():
            self.assertEqual(job['runs-on'], 'ubuntu-24.04')
            self.assertNotIn('permissions', job)
            if key == 'candidate':
                continue  # This aggregate executes no candidate source.
            checkout = job['steps'][0]
            self.assertEqual(checkout['with']['ref'], '${{ github.event.pull_request.head.sha || github.sha }}')
            self.assertIs(checkout['with']['persist-credentials'], False)
            self.assertEqual(checkout['with']['fetch-depth'], 0)
            for step in job['steps']:
                if 'uses' in step:
                    self.assertRegex(step['uses'], r'^[A-Za-z0-9_/-]+@[0-9a-f]{40}$')
        self.assertFalse((WORKFLOWS / 'ci.yml').exists(), 'Avoid duplicate candidate check producers')

    def test_candidate_aggregate_preserves_all_predecessor_failures(self):
        jobs = self.validation['jobs']
        aggregate = jobs['candidate']
        self.assertEqual(aggregate['needs'], ['source', 'deployment', 'runtime', 'installed-runtime', 'publisher-readiness'])
        self.assertEqual(aggregate['if'], '${{ always() }}')
        step, = aggregate['steps']
        self.assertNotIn('continue-on-error', step)
        self.assertNotIn('if', step)
        variables = ('SOURCE', 'DEPLOYMENT', 'RUNTIME', 'INSTALLED', 'PUBLISHER')
        environment = {'PATH': os.environ['PATH']}
        environment.update({name + '_RESULT': 'success' for name in variables})
        environment.update({name + '_SCOPE': 'full' for name in variables})
        def execute(env):
            return subprocess.run(['bash', '--noprofile', '--norc', '-euo', 'pipefail', '-c', step['run']],
                                  env=env, text=True, capture_output=True).returncode
        self.assertEqual(execute(environment), 0)
        for name in variables:
            for outcome in ('failure', 'cancelled', 'skipped', ''):
                with self.subTest(name=name, outcome=outcome):
                    self.assertNotEqual(execute({**environment, name + '_RESULT': outcome}), 0)
            # A green job without its completed applicable-work evidence fails.
            self.assertNotEqual(execute({**environment, name + '_SCOPE': ''}), 0)
            self.assertNotEqual(execute({**environment, name + '_SCOPE': 'roles'}), 0)
        for scope in ('documentation', 'roles', 'dispatcher', 'bounded'):
            self.assertEqual(execute({**environment, **{name + '_SCOPE': scope for name in variables}}), 0)
        source_commands = '\n'.join(step.get('run', '') for step in jobs['source']['steps'])
        deployment_commands = '\n'.join(step.get('run', '') for step in jobs['deployment']['steps'])
        for command in ('npm test', 'python3 scripts/build-relay-guidance.py --check',
                        'python3 scripts/prepare-relay-self-adoption.py --check',
                        'python3 scripts/qualify-relay-guidance-vpm.py',
                        'python3 scripts/qualify-notification-dispatcher.py',
                        'python3 scripts/qualify.py', 'python3 scripts/check-candidate.py'):
            self.assertIn(command, source_commands)
        self.assertIn('git diff --check "$BASE_SHA" HEAD', source_commands)
        for command in ('python3 scripts/test-deployment.py', 'python3 scripts/tests/test_check_candidate.py',
                        'RELAY_TEST_DISPOSABLE_PROJECT_ROOTS=1', 'deploy/tests/test_project_root_refresh.py',
                        'deploy/tests/test_local_codex_roles.py', 'deploy/tests/test_validation_scope.py'):
            self.assertIn(command, deployment_commands)
        for key, job in jobs.items():
            if key == 'candidate':
                continue
            self.assertNotIn('needs', job)
            self.assertNotIn('if', job)
            self.assertNotIn('continue-on-error', job)
            self.assertEqual(job['outputs'], {'scope': '${{ steps.evidence.outputs.scope }}'})
            proof = job['steps'][-1]
            self.assertEqual(proof['if'], '${{ always() }}')
            self.assertEqual(proof['run'], 'python3 scripts/validation-scope.py --verify-job ' + key)
            for check in job['steps']:
                self.assertNotIn('continue-on-error', check)

    def test_cli_compatibility_keeps_targeted_unprivileged_qualification(self):
        steps = self.validation['jobs']['runtime']['steps']
        contracts = next(step for step in steps if '-m unittest' in step.get('run', ''))
        self.assertNotIn('sudo', contracts['run'])
        self.assertIn('deploy.ansible.tests.test_codex_runtime_contract', contracts['run'])
        self.assertIn('npm run test:deployment', contracts['run'])
        release = next(step for step in steps if 'qualify_codex_cli.sh' in step.get('run', ''))
        self.assertEqual(release['run'], 'bash deploy/ansible/tests/qualify_codex_cli.sh')
        self.assertLess(steps.index(release), steps.index(contracts))
        for step in (contracts, release):
            self.assertEqual(step['if'], "${{ steps.scope.outputs.scope == 'full' }}")
            self.assertNotIn('continue-on-error', step)
            self.assertNotIn('||', step['run'])
        sandbox_setup = next(step for step in steps if step.get('name') == 'Prepare Ubuntu App Server sandbox')
        self.assertLess(steps.index(sandbox_setup), steps.index(release))
        for step in steps:
            command = step.get('run', '')
            if step is sandbox_setup:
                self.assertEqual([line.strip() for line in command.splitlines() if 'sudo' in line], [
                    'sudo apt-get update -qq',
                    'sudo apt-get install -y --no-install-recommends bubblewrap apparmor-profiles',
                    'sudo apparmor_parser -r /usr/share/apparmor/extra-profiles/bwrap-userns-restrict',
                ])
            else:
                self.assertNotIn('sudo', command)
            self.assertNotIn('installed_runtime_proof.py', command)
            self.assertNotIn('-m pytest', command)
            self.assertNotIn('unittest discover', command)
            if command and shutil.which('bash') and os.name != 'nt':
                checked = subprocess.run(['bash', '-n'], input=command, text=True, capture_output=True)
                self.assertEqual(checked.returncode, 0, checked.stderr)

    def test_guidance_publisher_uses_accepted_upstream_and_exact_producer(self):
        publication = workflow('publish-guidance.yml')
        self.assertEqual(publication['on']['workflow_run'], {
            'workflows': ['Public CI'], 'types': ['completed'], 'branches': ['main']})
        self.assertEqual(set(publication['on']), {'workflow_run', 'workflow_dispatch'})
        self.assertEqual(set(publication['on']['workflow_dispatch']['inputs']), {'source_sha'})
        self.assertIs(publication['on']['workflow_dispatch']['inputs']['source_sha']['required'], False)
        self.assertEqual(publication['permissions'], {'contents': 'read', 'actions': 'read'})
        self.assertNotIn('concurrency', publication)
        resolver = publication['jobs']['resolve-source']
        self.assertEqual(resolver['runs-on'], 'ubuntu-24.04')
        self.assertEqual(resolver['outputs'], {'source_sha': '${{ steps.source.outputs.source_sha }}'})
        step, = resolver['steps']
        self.assertEqual(step['id'], 'source')
        self.assertEqual(step['env'], {'MANUAL_SOURCE_SHA': '${{ inputs.source_sha }}'})
        self.assertNotIn('${{', step['run'])
        self.assertNotIn('secrets.', json.dumps(resolver))
        job = publication['jobs']['publish']
        self.assertEqual(job['needs'], 'resolve-source')
        self.assertEqual(job['concurrency'], {
            'group': 'relay-guidance-publication-${{ needs.resolve-source.outputs.source_sha }}',
            'cancel-in-progress': False})
        self.assertEqual(job['uses'],
                         'jresearchsoftware/shared-governance/.github/workflows/vibe-publisher.yml@main')
        self.assertEqual(job['with'], {
            'mode': 'publish',
            'source_sha': '${{ needs.resolve-source.outputs.source_sha }}',
            'binding': 'vibe-publisher.json', 'package': 'org.jresearch.ai/codex-relay'})
        self.assertEqual(job['secrets'], {
            'DEVELOPMENT_GOVERNANCE_PUBLISH_TOKEN': '${{ secrets.DEVELOPMENT_GOVERNANCE_PUBLISH_TOKEN }}'})

        steps = self.validation['jobs']['publisher-readiness']['steps']
        publisher = next(step for step in steps if step.get('with', {}).get('repository') == 'jresearchsoftware/shared-governance')
        self.assertEqual(publisher['with'], {
            'repository': 'jresearchsoftware/shared-governance', 'ref': 'main',
            'path': '.publisher', 'persist-credentials': False})
        check = next(step for step in steps if 'publisher.py check' in step.get('run', ''))
        self.assertEqual(check['env']['SOURCE_SHA'], '${{ github.event.pull_request.head.sha || github.sha }}')
        self.assertIn('--source . --source-sha "$SOURCE_SHA" --base "$BASE_SHA" --main "$BASE_SHA"', check['run'])
        self.assertIn('.publisher/tooling/vibe-publisher/publisher.py', check['run'])
        self.assertNotIn('continue-on-error', check)
        self.assertNotIn('if', check)
        self.assertNotIn('secrets.', json.dumps(check))

    @unittest.skipUnless(NODE, 'Node is required to exercise the publication event filter')
    def test_guidance_publisher_accepts_only_bound_main_push_or_main_retry(self):
        job = workflow('publish-guidance.yml')['jobs']['resolve-source']
        script = r"""
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
const job = JSON.parse(readFileSync(0, 'utf8'));
const evaluate = (source, github, inputs) =>
  Function('github', 'inputs', `return (${source.replace(/^\$\{\{/, '').replace(/\}\}$/, '')});`)(github, inputs);
const source = 'a'.repeat(40), retry = 'b'.repeat(40);
const original = { repository: 'jresearchsoftware/codex-relay', ref: 'refs/heads/main',
  event_name: 'workflow_run', event: { workflow_run: { conclusion: 'success', event: 'push',
  head_branch: 'main', head_sha: source, head_repository: { full_name: 'jresearchsoftware/codex-relay' } } } };
const cases = [
  [g => {}, true],
  [g => { g.repository = 'foreign/repo'; }, false],
  [g => { g.event.workflow_run.conclusion = 'failure'; }, false],
  [g => { g.event.workflow_run.event = 'pull_request'; }, false],
  [g => { g.event.workflow_run.head_branch = 'topic'; }, false],
  [g => { g.event.workflow_run.head_repository.full_name = 'foreign/repo'; }, false],
  [g => { g.event_name = 'push'; }, false],
  [g => { g.event_name = 'workflow_dispatch'; g.event.workflow_run = {}; }, true],
  [g => { g.event_name = 'workflow_dispatch'; g.ref = 'refs/heads/topic'; }, false],
];
for (const [change, expected] of cases) {
  const github = structuredClone(original); change(github);
  assert.equal(evaluate(job.if, github, {source_sha: retry}), expected);
}
"""
        checked = subprocess.run([NODE, '--input-type=module', '-e', script], cwd=ROOT,
                                 input=json.dumps(job), text=True, capture_output=True)
        self.assertEqual(checked.returncode, 0, checked.stderr)

    @unittest.skipUnless(shutil.which('bash'), 'Bash is required to execute source resolution')
    def test_guidance_source_resolution_uses_exact_event_identity(self):
        # Exercise the actual workflow code without checkout, credentials or API
        # transport. Accepted-main membership and exact successful source CI are
        # enforced by the Shared Publisher.
        resolver = workflow('publish-guidance.yml')['jobs']['resolve-source']
        step, = resolver['steps']
        dispatch_sha, explicit_sha, automatic_sha = ('a' * 40, 'b' * 40, 'c' * 40)
        run = {'conclusion': 'success', 'event': 'push', 'head_branch': 'main',
               'head_sha': automatic_sha,
               'head_repository': {'full_name': 'jresearchsoftware/codex-relay'}}

        def resolve(event_name='workflow_dispatch', supplied='', event=None, changes=None):
            with tempfile.TemporaryDirectory(prefix='relay-source-resolution-') as directory:
                root = Path(directory)
                event_path, output, summary = (root / name for name in ('event.json', 'output', 'summary'))
                event_path.write_text(json.dumps({'workflow_run': run} if event is None else event))
                environment = {key: os.environ[key] for key in ('PATH', 'SYSTEMROOT', 'LANG', 'LC_ALL')
                               if key in os.environ}
                environment.update(GITHUB_REPOSITORY='jresearchsoftware/codex-relay',
                                   GITHUB_REF='refs/heads/main', GITHUB_EVENT_NAME=event_name,
                                   GITHUB_SHA=dispatch_sha, GITHUB_EVENT_PATH=str(event_path),
                                   GITHUB_OUTPUT=str(output), GITHUB_STEP_SUMMARY=str(summary))
                if supplied is not None:
                    environment['MANUAL_SOURCE_SHA'] = supplied
                for key, value in (changes or {}).items():
                    if value is None:
                        environment.pop(key, None)
                    else:
                        environment[key] = value
                checked = subprocess.run(['bash', '--noprofile', '--norc', '-euo', 'pipefail', '-c', step['run']],
                                         cwd=root, env=environment, text=True, capture_output=True)
                return (checked, output.read_text() if output.exists() else '',
                        summary.read_text() if summary.exists() else '')

        for supplied, event, expected in (
            (None, {}, dispatch_sha), ('', {}, dispatch_sha),
            (None, {'workflow_run': run, 'inputs': {'source_sha': explicit_sha}}, dispatch_sha),
            ('', {'workflow_run': run, 'inputs': {'source_sha': explicit_sha}}, dispatch_sha),
            (explicit_sha, {'workflow_run': run}, explicit_sha),
        ):
            with self.subTest(supplied=supplied, event=event):
                checked, output, summary = resolve(supplied=supplied, event=event)
                self.assertEqual(checked.returncode, 0, checked.stderr)
                self.assertEqual(output, f'source_sha={expected}\n')
                self.assertIn(expected, summary)
                self.assertIn('Shared Publisher must qualify', summary)
        checked, output, summary = resolve(event_name='workflow_run', supplied=explicit_sha)
        self.assertEqual(checked.returncode, 0, checked.stderr)
        self.assertEqual(output, f'source_sha={automatic_sha}\n')
        self.assertIn('workflow_run.head_sha', summary)

        rejected = [
            {'supplied': value} for value in
            ('main', 'abc123', 'B' * 40, 'g' * 40, ' ' + explicit_sha, explicit_sha + '\n')
        ]
        rejected += [
            {'changes': {'GITHUB_SHA': value}} for value in ('', 'main', None)
        ]
        rejected.append({'event_name': 'push'})
        for field, value in (('head_sha', ''), ('head_sha', 'main'), ('head_sha', 'D' * 40)):
            rejected.append({'event_name': 'workflow_run', 'event': {'workflow_run': {**run, field: value}}})
        rejected += [
            {'event_name': 'workflow_run', 'event': {}},
            {'event_name': 'workflow_run',
             'event': {'workflow_run': {key: value for key, value in run.items() if key != 'head_sha'}}},
        ]
        for case in rejected:
            with self.subTest(rejected=case):
                checked, output, _ = resolve(**case)
                self.assertNotEqual(checked.returncode, 0, checked.stdout)
                self.assertEqual(output, '', 'Rejected events must not produce a publishable source')




if __name__ == '__main__':
    unittest.main()
