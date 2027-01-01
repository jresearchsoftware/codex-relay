"""Real local projection and drift checks; no GitHub or installed host access."""
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'deploy'))
from actions_policy import proposal
from config import InvalidConfig, validate
import workflow_projection as projection
from test_consumer_workflows import HEAD, self_config
from workflow_fixture import copy_workflow_source


class ProjectionTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='relay-projection-')
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        source = tempfile.TemporaryDirectory(prefix='relay-projection-source-')
        self.addCleanup(source.cleanup)
        self.source = copy_workflow_source(Path(source.name))
        self.config = self_config()
        repository = self.config['consumer']['repository']
        def target(prefix):
            return {'socketPath': '/run/' + prefix + '/control.sock',
                    'workspaceRoot': '/srv/' + prefix + '/work', 'codexHome': '/srv/' + prefix + '/home',
                    'projectRoot': '/srv/' + prefix + '/project', 'teamWorkflow': 'coordinator-developer-v1'}
        standard = target('example-standard')
        standard['privileged'] = target('example-owner')
        self.config['consumer']['repositoryAppServerTargets'] = {repository: standard}
        self.enable_refresh()
        self.rendered = projection.render(self.config, HEAD, ROOT)

    def enable_refresh(self):
        self.config['consumer']['projectRootRefreshRepositories'] = [self.config['consumer']['repository']]
        self.config['environment']['projectRootRefreshRunner'] = {
            'user': 'relay-refresh', 'name': 'relay-refresh', 'group': 'isolated-refresh',
            'label': 'relay-refresh', 'workflowRestriction': 'repositories'}

    def project(self, revision=HEAD, **kwargs):
        return projection.project(self.config, revision, ROOT, self.root, **kwargs)

    def verify(self, revision=HEAD):
        return projection.verify(self.config, revision, ROOT, self.root)




    def test_project_root_refresh_uses_isolated_runner_and_fixed_protected_operation(self):
        consumer = self.config['consumer']
        repository = consumer['repository']
        consumer['repositoryAppServerTargets'] = {repository: {
            'socketPath': '/run/example-relay/control.sock',
            'workspaceRoot': '/srv/example-relay/work',
            'codexHome': '/srv/example-relay/home',
            'projectRoot': '/srv/example-relay/project',
            'teamWorkflow': 'coordinator-developer-v1',
            'privileged': {
                'socketPath': '/run/owner-relay/control.sock',
                'workspaceRoot': '/srv/owner-relay/work',
                'codexHome': '/srv/owner-relay/home',
                'projectRoot': '/srv/owner-relay/project',
                'teamWorkflow': 'coordinator-developer-v1',
            }
        }}
        validate(json.loads(json.dumps(self.config)), ROOT)
        rendered = projection.render(self.config, HEAD, ROOT)
        self.assertNotIn('.github/workflows/codex-relay-routing.yml', rendered)
        self.assertNotIn('.github/workflows/manual-writer-publication-recovery.yml', rendered)
        dedicated = yaml.safe_load(rendered[projection.PROJECT_ROOT_REFRESH_WORKFLOW])
        self.assertEqual(dedicated[True], {'push': {'branches': ['main']}})
        self.assertEqual(dedicated['concurrency'], {
            'group': 'codex-relay-project-root-refresh-' + repository.replace('/', '-'),
            'cancel-in-progress': False, 'queue': 'max'})
        refresh = dedicated['jobs']['refresh_project_roots']
        self.assertIn("github.event_name == 'push'", refresh['if'])
        self.assertNotIn('github.actor', refresh['if'])
        self.assertEqual(refresh['permissions'], {'contents': 'read'})
        step, = refresh['steps']
        self.assertEqual(step['env'], {'GITHUB_TOKEN': '${{ github.token }}'})
        self.assertEqual(refresh['runs-on'], {'group': 'isolated-refresh',
            'labels': ['self-hosted', 'Linux', 'X64', 'relay-refresh']})
        self.assertIn('test "$RUNNER_NAME:$(/usr/bin/id -un)" = relay-refresh:relay-refresh', step['run'])
        self.assertNotIn('RELAY_EXECUTION_SLOT', step['run'])
        self.assertIn('unset GITHUB_TOKEN', step['run'])
        self.assertIn('printf "%s\\n" "$refresh_token" | /usr/bin/sudo -n', step['run'])
        self.assertIn(f'-project-root-refresh {repository}', step['run'])
        self.assertNotIn('owner-lifecycle', step['run'])

    def test_missing_opt_in_projects_no_automatic_refresh(self):
        self.config['consumer'].pop('projectRootRefreshRepositories')
        self.config['environment'].pop('projectRootRefreshRunner')
        self.assertNotIn(projection.PROJECT_ROOT_REFRESH_WORKFLOW, projection.render(self.config, HEAD, ROOT))

    def previous_refresh(self):
        fixture = json.loads((ROOT / 'deploy/tests/fixtures/project-root-refresh-before.json').read_text())
        self.assertEqual(fixture['sourceRevision'], 'aab3981e762ee5188041f4cc836076df5c1ed5cb')
        self.config = fixture['config']
        self.enable_refresh()
        for path, content in fixture['files'].items():
            target = self.root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content)
        return fixture



    def test_extracting_refresh_never_adopts_an_unowned_collision_or_drift(self):
        fixture = self.previous_refresh()
        collision = self.root / projection.PROJECT_ROOT_REFRESH_WORKFLOW
        collision.write_text('consumer-owned\n')
        with self.assertRaisesRegex(ValueError, 'workflow-unmanaged:'):
            projection.project_result(self.config, HEAD, ROOT, self.root)
        self.assertEqual(collision.read_text(), 'consumer-owned\n')
        for path, content in fixture['files'].items():
            self.assertEqual((self.root / path).read_text(), content)
        collision.unlink()
        routing = self.root / '.github/workflows/codex-relay-routing.yml'
        routing.write_text(routing.read_text() + '# consumer edit\n')
        with self.assertRaisesRegex(ValueError, 'workflow-drift:'):
            projection.project_result(self.config, HEAD, ROOT, self.root)
        self.assertFalse(collision.exists())

    def test_owner_lifecycle_uses_configured_general_runner_and_fixed_namespace_helper(self):
        self.config = self_config()
        self.config['environment']['generalRunner'].update(scope='organization', group='general-only')
        validate(json.loads(json.dumps(self.config)), ROOT)
        rendered = projection.render(self.config, HEAD, ROOT)
        lifecycle = yaml.safe_load(rendered[projection.PRODUCTION])
        job, = lifecycle['jobs'].values()
        step, = job['steps']
        self.assertEqual(job['runs-on'], {
            'group': 'general-only', 'labels': ['self-hosted', 'Linux', 'X64', projection.general_pool_label(self.config)]})
        self.assertIn('/usr/local/sbin/codex-relay-owner-lifecycle', step['run'])
        self.assertIn('codex-relay-general-runner:codex-relay-general-runner) export RELAY_EXECUTION_SLOT=primary', step['run'])
        self.assertEqual(lifecycle[True]['workflow_dispatch']['inputs']['action']['options'],
                         ['apply', 'recover', 'diagnose'])

    def test_lifecycle_projection_change_requires_consumer_review_before_target_verification(self):
        self.config = self_config()
        with tempfile.TemporaryDirectory(prefix='relay-prior-source-') as source:
            templates = Path(source) / 'deploy/workflows'
            shutil.copytree(ROOT / 'deploy/workflows', templates)
            production = templates / 'production.yml.in'
            production.write_text(production.read_text().replace(
                '/usr/local/sbin/@@NAMESPACE@@-owner-lifecycle',
                '/opt/@@NAMESPACE@@/relay-production-local-apply'))
            previous = projection.project(self.config, HEAD, source, self.root)
            before = {path: (self.root / path).read_bytes() for path in [*previous['files'], projection.MANIFEST]}
            with tempfile.TemporaryDirectory(prefix='relay-lifecycle-proposal-') as output:
                target = 'b' * 40
                proposal = projection.prepare(self.config, target, self.source, self.root, output)
                self.assertEqual(proposal['state'], 'workflow-review-required')
                self.assertEqual(proposal['revision'], target)
                self.assertEqual(before, {path: (self.root / path).read_bytes() for path in before})
                with self.assertRaisesRegex(InvalidConfig, 'workflow-projection-target-mismatch'):
                    projection.verify(self.config, target, ROOT, self.root)
                projection.verify(self.config, target, ROOT, output)
                # Consumer review/merge supplies the target bytes; projection
                # preparation itself never commits or publishes the proposal.
                shutil.copytree(output, self.root, dirs_exist_ok=True)
                projection.verify(self.config, target, ROOT, self.root)

    def test_product_revision_alone_never_requires_reprojection(self):
        before = self.project()
        contents = {path: (self.root / path).read_bytes() for path in [*before['files'], projection.MANIFEST]}
        next_head = 'b' * 40
        self.assertEqual(self.verify(next_head), before)
        self.assertEqual(self.project(next_head), before)
        self.assertEqual(contents, {path: (self.root / path).read_bytes() for path in contents})
        with tempfile.TemporaryDirectory(prefix='relay-proposal-') as output:
            self.assertEqual(projection.prepare(self.config, next_head, self.source, self.root, output)['state'], 'ready')
            self.assertEqual(list(Path(output).iterdir()), [])


    def test_content_and_contract_changes_require_review_without_mutating_consumer(self):
        self.project()
        before = {path: (self.root / path).read_bytes() for path in self.rendered}
        for mode in ['content', 'contract']:
            with tempfile.TemporaryDirectory(prefix='relay-source-') as source, tempfile.TemporaryDirectory(prefix='relay-proposal-') as output:
                templates = Path(source) / 'deploy/workflows'
                shutil.copytree(ROOT / 'deploy/workflows', templates)
                if mode == 'content':
                    with (templates / 'production.yml.in').open('a') as stream:
                        stream.write('# actual workflow content change\n')
                else:
                    (templates / 'contract.json').write_text('{"workflowContract":"relay-workflows-v3","parallelWorkflowContract":"relay-workflows-v9"}')
                result = projection.prepare(self.config, 'b' * 40, source, self.root, output)
                self.assertEqual(result['state'], 'workflow-review-required')
                projection.verify(self.config, 'b' * 40, source, output)
                self.assertEqual(before, {path: (self.root / path).read_bytes() for path in before})

    def test_sha_bound_manifest_migrates_once_after_drift_verification(self):
        legacy = {path: raw.replace(b'relay-workflows-v5', HEAD.encode()) for path, raw in self.rendered.items()}
        for path, raw in legacy.items():
            destination = self.root / path
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(raw)
        manifest = {'schemaVersion': 1, 'relayRevision': HEAD,
                    'sourceRepository': self.config['source']['repository'],
                    'consumerRepository': self.config['consumer']['repository'],
                    'files': {path: projection.sha256(raw) for path, raw in legacy.items()}}
        (self.root / projection.MANIFEST).write_text(json.dumps(manifest))
        with tempfile.TemporaryDirectory(prefix='relay-migration-') as output:
            self.assertEqual(projection.prepare(self.config, HEAD, self.source, self.root, output)['state'], 'workflow-review-required')
            self.assertEqual(json.loads((self.root / projection.MANIFEST).read_text()), manifest)
            shutil.copytree(output, self.root, dirs_exist_ok=True)
            self.assertEqual(projection.prepare(self.config, 'b' * 40, self.source, self.root, output)['state'], 'ready')

    def test_equivalent_source_transports_allow_reviewable_managed_updates(self):
        https = 'https://github.com/jresearchsoftware/codex-relay.git'
        ssh = 'git@github.com:jresearchsoftware/codex-relay.git'
        transitions = [(ssh, https), (https, ssh)]
        for previous_locator, target_locator in transitions:
            with self.subTest(previous=previous_locator, target=target_locator):
                with tempfile.TemporaryDirectory() as consumer, tempfile.TemporaryDirectory() as output, \
                        tempfile.TemporaryDirectory() as integration:
                    self.config['source']['repository'] = previous_locator
                    self.config['consumer'].pop('executionSlots', None)
                    self.config['environment']['generalRunner']['name'] = 'previous-runner'
                    validate(json.loads(json.dumps(self.config)), ROOT)
                    previous = projection.project(self.config, HEAD, ROOT, consumer)
                    baseline = {path: (Path(consumer) / path).read_bytes()
                                for path in [*previous['files'], projection.MANIFEST]}
                    self.config['source']['repository'] = target_locator
                    self.config['consumer'].pop('executionSlots', None)
                    self.config['environment']['generalRunner']['name'] = 'updated-runner'
                    validate(json.loads(json.dumps(self.config)), ROOT)
                    # Verification still requires exact accepted-config output:
                    # equivalent transport alone cannot accept stale bytes.
                    with self.assertRaisesRegex(InvalidConfig, 'workflow-projection-target-mismatch'):
                        projection.verify(self.config, HEAD, ROOT, consumer)
                    result = projection.prepare(self.config, HEAD, self.source, consumer, output)
                    self.assertEqual(result['state'], 'workflow-review-required')
                    expected = projection.verify(self.config, HEAD, ROOT, output)
                    self.assertEqual(expected['sourceRepository'], target_locator)
                    self.assertNotEqual(previous['files'], expected['files'])
                    self.assertEqual(baseline, {path: (Path(consumer) / path).read_bytes()
                                                for path in baseline})
                    integration_result = projection.integration(self.config, HEAD, self.source, consumer, integration)
                    self.assertEqual(integration_result['compatibility'], 'stale-compatible')
                    self.assertEqual(projection.verify(self.config, HEAD, ROOT, integration), expected)
                    # Regeneration of one target is stable. Direct projection
                    # uses the same binding check as both preparation paths.
                    self.assertEqual(projection.prepare(self.config, HEAD, self.source, consumer, output), result)
                    self.assertEqual(projection.project(self.config, HEAD, ROOT, consumer), expected)
                    self.assertEqual(projection.project(self.config, HEAD, ROOT, consumer), expected)
                    self.assertEqual(projection.verify(self.config, HEAD, ROOT, consumer), expected)

    def test_source_binding_blocks_other_repositories_hosts_and_ambiguous_locators(self):
        self.project()
        manifest_path = self.root / projection.MANIFEST
        original = manifest_path.read_bytes()
        baseline = {path: (self.root / path).read_bytes() for path in self.rendered}
        locators = [
            'https://github.com/other/codex-relay.git',
            'git@github.com:example/other.git',
            'https://untrusted.invalid/example/codex-relay.git',
            'git@untrusted.invalid:example/codex-relay.git',
            'ssh://git@github.com/example/codex-relay.git',
            'https://github.com:443/example/codex-relay.git',
            'https://github.com@untrusted.invalid/example/codex-relay.git',
            'https://github.com/jresearchsoftware/codex-relay.git?ref=main',
            'https://github.com/jresearchsoftware/codex-relay.git#main',
            'https://github.com/example/%63odex-relay.git',
            'https://github.com/example/../codex-relay.git',
            'https://github.com/jresearchsoftware/codex-relay.git/',
            'https://github.com/./codex-relay.git',
            'git@github.com:example/...git',
            None, ['https://github.com/jresearchsoftware/codex-relay.git'],
        ]
        for locator in locators:
            with self.subTest(locator=locator), tempfile.TemporaryDirectory() as output:
                value = json.loads(original)
                value['sourceRepository'] = locator
                manifest_path.write_text(json.dumps(value))
                for operation in [
                    lambda: self.project(),
                    lambda: projection.prepare(self.config, HEAD, self.source, self.root, output),
                    lambda: projection.integration(self.config, HEAD, self.source, self.root, output),
                    self.verify,
                ]:
                    with self.assertRaises(InvalidConfig):
                        operation()
                    self.assertEqual(baseline, {path: (self.root / path).read_bytes()
                                               for path in baseline})
                    self.assertEqual(list(Path(output).iterdir()), [])
        manifest_path.write_bytes(original)

    def test_invalid_source_is_rejected_before_initial_projection(self):
        self.config['source']['repository'] = 'https://untrusted.invalid/example/codex-relay.git'
        with self.assertRaisesRegex(InvalidConfig, 'workflow-source-repository'):
            self.project()
        self.assertEqual(list(self.root.iterdir()), [])

    def test_transport_transition_retains_managed_drift_and_concurrent_manifest_checks(self):
        self.config['source']['repository'] = 'git@github.com:jresearchsoftware/codex-relay.git'
        self.project()
        self.config['source']['repository'] = 'https://github.com/jresearchsoftware/codex-relay.git'
        path = self.root / next(iter(self.rendered))
        raw = path.read_bytes()
        path.write_bytes(raw + b'# owner edit\n')
        with tempfile.TemporaryDirectory() as output:
            for operation in [self.project, self.verify,
                              lambda: projection.prepare(self.config, HEAD, self.source, self.root, output),
                              lambda: projection.integration(self.config, HEAD, self.source, self.root, output)]:
                with self.assertRaisesRegex(InvalidConfig, 'workflow-drift'):
                    operation()
                self.assertEqual(list(Path(output).iterdir()), [])
        path.write_bytes(raw)
        existing = projection._existing

        def concurrent_manifest_edit(root):
            result = existing(root)
            (root / projection.MANIFEST).write_bytes(b'concurrent owner manifest\n')
            return result

        with patch.object(projection, '_existing', side_effect=concurrent_manifest_edit):
            with self.assertRaisesRegex(ValueError, 'WORKFLOW_PROJECTION_INCOMPLETE;written=;'):
                self.project()
        self.assertEqual(path.read_bytes(), raw)
        self.assertEqual((self.root / projection.MANIFEST).read_bytes(), b'concurrent owner manifest\n')
        self.assertFalse((self.root / '.github/.relay-workflows.lock').exists())

    def test_target_source_is_recomputed_instead_of_trusting_manifest(self):
        self.project()
        changed = dict(self.rendered)
        path = next(iter(changed))
        changed[path] += b'# unexpected target source change\n'
        with patch.object(projection, 'render', return_value=changed):
            with self.assertRaisesRegex(InvalidConfig, 'workflow-projection-target-mismatch'):
                self.verify()

    def test_unmanaged_or_drifted_workflows_are_never_overwritten(self):
        path = self.root / next(iter(self.rendered))
        path.parent.mkdir(parents=True)
        path.write_text('owner workflow\n')
        with self.assertRaisesRegex(InvalidConfig, 'workflow-unmanaged'):
            self.project()
        self.assertEqual(path.read_text(), 'owner workflow\n')
        path.unlink()
        self.project()
        other = self.root / [value for value in self.rendered if value != str(path.relative_to(self.root))][0]
        previous = other.read_bytes()
        path.write_text('direct edit\n')
        for operation in [self.project, self.verify]:
            with self.assertRaisesRegex(InvalidConfig, 'workflow-drift'):
                operation('b' * 40)
        self.assertEqual(path.read_text(), 'direct edit\n')
        self.assertEqual(other.read_bytes(), previous)


    def test_symlink_and_hardlink_paths_fail_without_modifying_the_target(self):
        outside = self.root / 'outside'
        outside.mkdir()
        (self.root / '.github').symlink_to(outside, target_is_directory=True)
        with self.assertRaisesRegex(InvalidConfig, 'workflow-directory'):
            self.project()
        self.assertEqual(list(outside.iterdir()), [])
        (self.root / '.github').unlink()
        self.project()
        path = self.root / next(iter(self.rendered))
        original = path.read_bytes()
        os.link(path, outside / 'linked.yml')
        with self.assertRaisesRegex(InvalidConfig, 'workflow-regular-file'):
            self.project('b' * 40)
        self.assertEqual(path.read_bytes(), original)
        (outside / 'linked.yml').unlink()
        path.unlink()
        path.symlink_to(outside / 'absent')
        with self.assertRaisesRegex(InvalidConfig, 'workflow-drift'):
            self.project('b' * 40)
        self.assertFalse((outside / 'absent').exists())

    def test_malformed_manifest_and_nonexact_target_fail_closed(self):
        self.project()
        manifest = self.root / projection.MANIFEST
        expected = manifest.read_text()
        manifest.write_text(expected.replace('"schemaVersion": 2', '"schemaVersion": 2, "schemaVersion": 2'))
        with self.assertRaisesRegex(InvalidConfig, 'duplicate-key'):
            self.project()
        manifest.write_text(expected.replace('"schemaVersion": 2', '"schemaVersion": true'))
        with self.assertRaisesRegex(InvalidConfig, 'workflow-manifest-version'):
            self.project()
        manifest.write_text(expected)
        for revision in ['main', '../../candidate', '', 'a' * 39]:
            with self.assertRaisesRegex(InvalidConfig, 'workflow-exact-revision'):
                self.project(revision)

    def test_partial_mutation_is_visible_and_cannot_be_blindly_retried(self):
        self.project()
        self.config['environment']['generalRunner']['name'] = 'changed-runner'
        write = projection._write
        count = 0

        def fail_second(path, content):
            nonlocal count
            count += 1
            if count == 2:
                raise OSError('synthetic storage interruption')
            return write(path, content)

        with patch.object(projection, '_write', side_effect=fail_second):
            with self.assertRaisesRegex(ValueError, 'WORKFLOW_PROJECTION_INCOMPLETE;written=.github/workflows/'):
                self.project('b' * 40)
        with self.assertRaisesRegex(InvalidConfig, 'workflow-drift'):
            self.project('b' * 40)
        self.assertFalse((self.root / '.github/.relay-workflows.lock').exists())

    def test_edit_between_individual_writes_is_retained_and_reported(self):
        self.project()
        self.config['environment']['generalRunner']['name'] = 'changed-runner'
        self.config['environment']['projectRootRefreshRunner']['name'] = 'changed-refresh'
        write = projection._write
        paths = list(self.rendered)
        edited = self.root / paths[1]

        def concurrent_edit(path, content):
            write(path, content)
            if path == self.root / paths[0]:
                edited.write_text('concurrent owner edit\n')

        with patch.object(projection, '_write', side_effect=concurrent_edit):
            with self.assertRaisesRegex(ValueError, 'WORKFLOW_PROJECTION_INCOMPLETE'):
                self.project('b' * 40)
        self.assertEqual(edited.read_text(), 'concurrent owner edit\n')

    def test_bootstrap_derives_missing_projection_and_preserves_old_consumer_workflows(self):
        path = self.root / next(iter(self.rendered))
        path.parent.mkdir(parents=True)
        path.write_text('old consumer-owned workflow\n')
        with tempfile.TemporaryDirectory(prefix='relay-bootstrap-artifacts-') as output:
            result = projection.prepare(self.config, HEAD, self.source, self.root, output)
            self.assertEqual(result['state'], 'workflow-review-required')
            self.assertEqual(path.read_text(), 'old consumer-owned workflow\n')
            self.assertFalse((self.root / projection.MANIFEST).exists())
            projection.verify(self.config, HEAD, ROOT, output)
            self.assertEqual(projection.prepare(self.config, HEAD, self.source, self.root, output), result)
            # Simulate the separately owner-reviewed consumer publication.
            shutil.copytree(output, self.root, dirs_exist_ok=True)
            self.assertEqual(projection.prepare(self.config, HEAD, self.source, self.root, output)['state'], 'ready')

    def test_bootstrap_refuses_managed_drift_and_does_not_rewrite_a_reviewed_proposal(self):
        self.project()
        self.config['environment']['generalRunner']['name'] = 'changed-runner'
        with tempfile.TemporaryDirectory(prefix='relay-bootstrap-artifacts-') as output:
            next_head = 'b' * 40
            projection.prepare(self.config, next_head, self.source, self.root, output)
            proposal_path = Path(output) / next(iter(self.rendered))
            proposal_path.write_text('owner edit in proposal\n')
            with self.assertRaisesRegex(InvalidConfig, 'workflow-drift'):
                projection.prepare(self.config, next_head, self.source, self.root, output)
            self.assertEqual(proposal_path.read_text(), 'owner edit in proposal\n')
            source_path = self.root / next(iter(self.rendered))
            source_path.write_text('consumer drift\n')
            with self.assertRaisesRegex(InvalidConfig, 'workflow-drift'):
                projection.prepare(self.config, next_head, self.source, self.root, output)

    def test_bootstrap_cannot_write_proposals_inside_either_checkout(self):
        for checkout in (self.source, self.root):
            with self.subTest(checkout=checkout):
                with self.assertRaisesRegex(InvalidConfig, 'projection-output-outside-checkouts'):
                    projection.prepare(self.config, HEAD, self.source, self.root, checkout / 'output')
                self.assertFalse((checkout / 'output').exists())

    def test_projection_lock_blocks_overlapping_local_mutation(self):
        self.project()
        original_name = self.config['environment']['generalRunner']['name']
        self.config['environment']['generalRunner']['name'] = 'changed-runner'
        (self.root / '.github/.relay-workflows.lock').mkdir()
        with self.assertRaisesRegex(InvalidConfig, 'workflow-projection-in-progress'):
            self.project('b' * 40)
        self.config['environment']['generalRunner']['name'] = original_name
        self.verify()


    def test_retirement_removes_only_drift_checked_old_managed_execution_workflows(self):
        fixture = self.previous_refresh()
        original = json.loads(fixture['files'][projection.MANIFEST])
        retired = {self.config['consumer']['routingWorkflow'], self.config['consumer']['recoveryWorkflow']}
        self.assertTrue(retired <= set(original['files']))
        self.assertTrue(all((self.root / path).exists() for path in retired))
        proposal_root = self.root.parent / (self.root.name + '-native-proposal')
        try:
            evidence = projection.integration(self.config, HEAD, ROOT, self.root, proposal_root)
            self.assertEqual(evidence['compatibility'], 'incompatible')
            self.assertTrue(all((self.root / path).exists() for path in retired))
            result = projection.project_result(self.config, HEAD, ROOT, self.root)
            self.assertEqual(result['retired'], sorted(retired))
            self.assertTrue(all(not (self.root / path).exists() for path in retired))
            self.assertTrue((self.root / projection.PROJECT_ROOT_REFRESH_WORKFLOW).exists())
            self.assertEqual(result['manifest']['workflowContract'], 'relay-workflows-v5')
            self.assertFalse(projection.project_result(self.config, HEAD, ROOT, self.root)['changed'])
        finally:
            shutil.rmtree(proposal_root, ignore_errors=True)

    def test_empty_native_projection_preserves_unmanaged_consumer_workflows(self):
        self.config['environment']['localApply'] = {'source': 'disabled'}
        self.config['consumer'].pop('repositoryAppServerTargets', None)
        managed = self.root / '.github/workflows/consumer-owned.yml'
        managed.parent.mkdir(parents=True)
        managed.write_text('consumer-owned workflow\n')
        result = projection.project_result(self.config, HEAD, ROOT, self.root)
        self.assertEqual(result['manifest']['files'], {})
        self.assertEqual(managed.read_text(), 'consumer-owned workflow\n')
        self.assertEqual(projection.verify(self.config, HEAD, ROOT, self.root), result['manifest'])


if __name__ == '__main__':
    unittest.main()
