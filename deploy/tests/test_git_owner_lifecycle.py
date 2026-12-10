"""Git owner route uses frozen desired data and the selected target parser."""
from contextlib import contextmanager, redirect_stdout, redirect_stderr
import copy
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import shutil
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'deploy'))
sys.path.insert(0, str(Path(__file__).parent))
import owner_lifecycle as owner
from git_intent import GitIntentError
from test_lifecycle import Gate, HEAD, OLD, OPERATION

REAL_TEMPORARY = tempfile.TemporaryDirectory
REAL_RUN = owner.subprocess.run
CONFIG_SHA = 'c' * 40
TOKEN = 'synthetic_ephemeral_workflow_token'


class GitOwnerLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.temporary = REAL_TEMPORARY(prefix='relay-git-owner-')
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.install = self.root / 'fixture'
        self.binding = {'repository': 'example/private-config', 'configPath': 'deploy/production.json',
                        'owner': 'Owner', 'productRepository': 'example/product'}
        self.desired = {'source': {'repository': 'https://github.com/example/product'},
            'consumer': {'owner': 'owner', 'repository': 'example/product', 'desiredValue': 'new'},
            'environment': {'namespace': 'fixture', 'localApply': {'source': 'git',
                'repository': self.binding['repository'], 'configPath': self.binding['configPath']}}}
        self.raw = json.dumps(self.desired).encode()
        self.receipt = {'config_repository': self.binding['repository'], 'config_repository_id': 17,
            'config_path': self.binding['configPath'], 'config_sha': CONFIG_SHA,
            'config_blob_sha': 'd' * 40, 'config_sha256': hashlib.sha256(self.raw).hexdigest(),
            'product_repository': 'example/product', 'product_repository_id': 18,
            'product_sha': HEAD, 'source_policy': 'accepted-main', 'workflow_run_id': 31, 'action': 'apply'}
        self.previous_manifest = {'gitConfigReceipt': copy.deepcopy(self.receipt)}
        self.source = self.root / 'accepted-source'
        self.source.mkdir()
        (self.source / 'deploy').mkdir()
        shutil.copyfile(ROOT / 'deploy/installation-contract.json', self.source / 'deploy/installation-contract.json')
        self.values = {'relay_install_root': str(self.install)}
        self.gate = Gate()
        self.primitive = []
        self.reservation_attempt = None
        self.component_dispatch = False
        self.component_result = None
        self.parser_inputs = []
        self.readbacks = []
        self.locks = []

        @contextmanager
        def lock(path):
            self.locks.append(path)
            try:
                yield 77
            finally:
                self.locks.remove(path)

        def parse(source, raw):
            self.parser_inputs.append((source, raw))
            return copy.deepcopy(self.desired), dict(self.values)

        @contextmanager
        def consumer_access(config, repository):
            yield SimpleNamespace(head=self.receipt['product_sha'], token=None)

        def backend(argv, **kwargs):
            if argv[0].endswith('relay-admission'):
                return SimpleNamespace(stdout=json.dumps({**self.gate(*argv[1:]), 'consumerDigest': 'f' * 64}), returncode=0)
            self.primitive.append((argv, kwargs))
            config_path = Path(argv[argv.index('--config') + 1])
            self.assertEqual(config_path.read_bytes(), self.raw)
            self.assertNotIn(TOKEN, str(argv))
            if '--native-reservation-attempt' in argv:
                self.assertEqual(kwargs.pop('input'), TOKEN.encode() + b'\n')
                self.assertEqual(argv[argv.index('--native-reservation-attempt') + 1],
                                 str(self.reservation_attempt))
            self.assertNotIn(TOKEN, str(kwargs))
            if '--git-config-receipt' in argv:
                path = Path(argv[argv.index('--git-config-receipt') + 1])
                self.assertEqual(json.loads(path.read_bytes()), self.receipt)
                self.assertEqual(self.locks, [])
            return SimpleNamespace(stdout='', returncode=0,
                stdout_proofs=frozenset([self.component_result]) if self.component_result else frozenset())

        for name, value in [('git_anchor', lambda revision: (self.install, dict(self.binding), self.previous_manifest)),
            ('protected_parents', lambda path: None), ('selected_config', parse),
            ('acquire_source', lambda directory, repository, revision, **kwargs: self.source),
            ('public_main', lambda repository: self.receipt['product_sha']), ('acquire', lock),
            ('git_result', lambda *args, **kwargs: self.readbacks.append(args)),
            ('component_apply_dispatch', lambda *_args: self.component_dispatch)]:
            mocked = patch.object(owner, name, value); mocked.start(); self.addCleanup(mocked.stop)
        mocked = patch.object(owner.repository_source, 'consumer_access', consumer_access)
        mocked.start(); self.addCleanup(mocked.stop)
        for mocked in [patch.object(owner.os, 'geteuid', return_value=0),
                       patch.object(owner.subprocess, 'run', side_effect=backend),
                       patch('git_intent.resolve_pair', side_effect=lambda *args: {'config_bytes': self.raw,
                           'receipt': self.receipt, 'workflow_run_attempt': self.reservation_attempt}),
                       patch.object(owner.tempfile, 'TemporaryDirectory',
                                    side_effect=lambda **kwargs: REAL_TEMPORARY(prefix='inner-', dir=self.root))]:
            mocked.start(); self.addCleanup(mocked.stop)
        def child(argv, **options):
            for key in ['phase', 'dependency', 'forward', 'interval']:
                options.pop(key, None)
            return owner.subprocess.run(argv, **options)
        mocked = patch.object(owner, 'run_child', side_effect=child)
        mocked.start(); self.addCleanup(mocked.stop)

    def invoke(self, action='apply'):
        self.receipt['action'] = action
        with redirect_stdout(io.StringIO()) as output:
            owner.run_git(f'git:{action}:{OLD}:{CONFIG_SHA}:31', TOKEN)
        self.assertNotIn(TOKEN, output.getvalue())
        return output.getvalue()

    def test_config_only_apply_uses_new_git_bytes_and_ordinary_install_once_without_outer_lock(self):
        self.receipt['product_sha'] = OLD
        output = self.invoke()
        self.assertEqual(len(self.primitive), 1)
        argv, options = self.primitive[0]
        self.assertEqual(argv[argv.index('--phase') + 1], 'install')
        self.assertEqual(argv[argv.index('--resolved-revision') + 1], OLD)
        self.assertNotIn('--expected-installed-head', argv)
        self.assertEqual(self.gate.calls, [('status',)])
        self.assertEqual(self.parser_inputs, [(self.source, self.raw)])
        self.assertEqual(self.readbacks[0][2], self.receipt)
        self.assertIn('RELAY_GIT_APPLY_VERIFIED=' + OLD, output)

    def test_native_apply_requires_exact_private_workflow_and_forwards_only_private_stdin(self):
        self.desired['environment']['localApply']['poolReservation'] = 'same-run-v1'
        self.raw = json.dumps(self.desired).encode()
        self.receipt['config_sha256'] = hashlib.sha256(self.raw).hexdigest()
        self.reservation_attempt = 2
        with patch.object(owner, 'reservation_workflow_blob', return_value='b' * 40) as render, \
             patch.object(owner.git_intent, 'verify_workflow_blob') as verify:
            verify.side_effect = GitIntentError('GIT_INTENT_WORKFLOW_PROJECTION_MISMATCH')
            with self.assertRaisesRegex(GitIntentError, 'GIT_INTENT_WORKFLOW_PROJECTION_MISMATCH'):
                self.invoke()
            self.assertFalse(self.primitive)
            self.assertFalse(self.gate.calls)
            verify.reset_mock(side_effect=True)
            render.reset_mock()
            self.invoke()
            render.assert_called_once_with(self.source, HEAD, self.raw, component_aware=True)
            verify.assert_called_once_with(self.receipt, TOKEN, 'b' * 40)
        self.assertEqual(len(self.primitive), 1)
        self.assertEqual(self.gate.calls, [('status',)])

    def test_new_helper_retains_exact_legacy_projection_full_route(self):
        self.desired['environment']['localApply']['poolReservation'] = 'same-run-v1'
        self.raw = json.dumps(self.desired).encode()
        self.receipt['config_sha256'] = hashlib.sha256(self.raw).hexdigest()
        self.reservation_attempt = 2
        with patch.object(owner, 'reservation_workflow_blob', side_effect=['b' * 40, 'a' * 40]) as render, \
             patch.object(owner.git_intent, 'verify_workflow_blob', side_effect=[
                 GitIntentError('GIT_INTENT_WORKFLOW_PROJECTION_MISMATCH'), None]) as verify, \
             patch.object(owner, 'component_apply_dispatch', side_effect=AssertionError('legacy has no first job')):
            self.invoke()
        self.assertEqual(render.call_count, 2)
        self.assertEqual(verify.call_args_list[1].args, (self.receipt, TOKEN, 'a' * 40))
        self.assertIn('--native-reservation-attempt', self.primitive[0][0])
        self.assertNotIn('--defer-full-reconcile', self.primitive[0][0])

    def test_first_native_job_applies_component_without_consumer_credentials_or_reservation(self):
        self.desired['environment']['localApply']['poolReservation'] = 'same-run-v1'
        self.desired['consumer']['repository'] = 'example/private-consumer'
        self.raw = json.dumps(self.desired).encode()
        self.receipt['config_sha256'] = hashlib.sha256(self.raw).hexdigest()
        self.reservation_attempt, self.component_dispatch = 2, True
        for result, deferred in [('MODEL_VERIFIED', False), ('FULL_REQUIRED', True)]:
            self.component_result = f'RELAY_INSTALL_{result}={HEAD};config={CONFIG_SHA}'
            self.primitive.clear(); self.readbacks.clear(); self.gate.calls.clear()
            with patch.object(owner, 'reservation_workflow_blob', return_value='b' * 40), \
                 patch.object(owner.git_intent, 'verify_workflow_blob'), \
                 patch.object(owner.repository_source, 'consumer_access', side_effect=AssertionError('unrelated credential')):
                output = self.invoke()
            argv, options = self.primitive[0]
            self.assertIn('--defer-full-reconcile', argv)
            self.assertNotIn('--native-reservation-attempt', argv)
            self.assertNotIn('input', options)
            self.assertEqual(len(self.readbacks), 0 if deferred else 1)
            if deferred:
                self.assertIn('RELAY_OWNER_LIFECYCLE_FULL_REQUIRED=', output)
                self.assertEqual(self.gate.calls, [])
            else:
                self.assertIn('installation-health=not-revalidated', output)

    def test_recover_passes_exact_reviewed_intent_to_public_installer_without_gate_mutation(self):
        declaration = {'operationId': OPERATION, 'retainedTarget': OLD,
            'runners': {'production': {'runnerId': 55, 'runnerName': 'example-production'}}}
        raw = json.dumps(declaration).encode()
        original_run = owner.subprocess.run.side_effect
        observed = []

        def backend(argv, **kwargs):
            if '--retained-runner-maintenance' in argv:
                path = Path(argv[argv.index('--retained-runner-maintenance') + 1])
                observed.append((path.read_bytes(), stat.S_IMODE(path.stat().st_mode)))
            return original_run(argv, **kwargs)

        with patch.object(owner.git_intent, 'recovery_declaration', return_value=(raw, declaration)) as reader, \
             patch.object(owner.subprocess, 'run', side_effect=backend):
            self.invoke('recover')
        reader.assert_called_once_with(self.binding, CONFIG_SHA, TOKEN)
        argv = self.primitive[0][0]
        self.assertIn('--authorize-install-recovery', argv)
        self.assertEqual(argv[argv.index('--install-recovery-operation') + 1], OPERATION)
        self.assertEqual(argv[argv.index('--install-recovery-target') + 1], OLD)
        self.assertEqual(argv[argv.index('--resolved-revision') + 1], HEAD)
        self.assertEqual(observed, [(raw, 0o600)])
        self.assertEqual(self.gate.calls, [('status',)])
        self.assertEqual(len(self.readbacks), 1)

    def test_unavailable_maintenance_stops_recover_and_apply_never_infers_recovery(self):
        with patch.object(owner.git_intent, 'recovery_declaration', side_effect=GitIntentError(
                'GIT_INTENT_RECOVERY_DECLARATION_INVALID')) as reader:
            with self.assertRaises(GitIntentError):
                self.invoke('recover')
            self.assertEqual(self.primitive, [])
            self.invoke('apply')
            self.assertEqual(reader.call_count, 1)
        self.assertNotIn('--authorize-install-recovery', self.primitive[0][0])

    def test_reserved_recover_authenticates_new_dispatch_but_reads_back_original_pair(self):
        declaration = {'operationId': OPERATION, 'retainedTarget': OLD,
            'runners': {'production': {'runnerId': 55, 'runnerName': 'example-production'}}}
        frozen_product = 'f' * 40
        original = {**self.receipt, 'product_sha': frozen_product, 'workflow_run_id': 12}
        reserved = {'desiredRevision': frozen_product, 'gitConfigReceipt': original}
        with patch.object(owner.git_intent, 'recovery_declaration',
                          return_value=(json.dumps(declaration).encode(), declaration)), \
             patch.object(owner, 'retained_recovery_binding', return_value=reserved):
            output = self.invoke('recover')
        argv = self.primitive[0][0]
        self.assertIn('--continue-install-recovery', argv)
        self.assertEqual(argv[argv.index('--resolved-revision') + 1], HEAD)
        self.assertEqual(self.readbacks[0][1:3], (frozen_product, original))
        self.assertIn('RELAY_GIT_RECOVERY_CONTROLLER=' + HEAD, output)
        self.assertIn('RELAY_GIT_APPLY_VERIFIED=' + frozen_product, output)
        self.assertEqual(self.gate.calls, [('status',)])

    def test_successful_backend_and_installed_pair_do_not_imply_open_admission(self):
        self.gate = Gate(phase='recovery-required')
        with self.assertRaisesRegex(ValueError, '^git-apply-admission-not-open$'):
            self.invoke()
        self.assertEqual(len(self.primitive), 1)
        self.assertEqual(len(self.readbacks), 0)
        self.assertEqual(self.gate.calls, [('status',)])
        self.assertEqual(self.gate.phase, 'recovery-required')

    def test_wrong_source_namespace_owner_or_install_root_stop_before_primitive(self):
        for modify in [lambda: self.desired['environment'].update(namespace='foreign'),
                       lambda: self.values.update(relay_install_root='/opt/foreign'),
                       lambda: self.desired['consumer'].update(owner='attacker'),
                       lambda: self.desired['source'].update(repository='https://github.com/other/product'),
                       lambda: self.desired['environment']['localApply'].update(configPath='other.json'),
                       lambda: self.desired['environment']['localApply'].update(qualificationProductSha=HEAD)]:
            desired, values = copy.deepcopy(self.desired), dict(self.values)
            modify()
            with self.assertRaises(ValueError):
                self.invoke()
            self.assertEqual(self.primitive, [])
            self.assertEqual(self.gate.calls, [])
            self.desired, self.values = desired, values

    def test_historical_target_without_git_capability_stops_before_private_config_parse(self):
        contract = self.source / 'deploy/installation-contract.json'
        contract.write_text(json.dumps({'schemaVersion': 1, 'epoch': 1, 'capabilities': ['lifecycle-v1']}))
        with self.assertRaisesRegex(ValueError, '^git-target-installation-contract-unsupported$'):
            self.invoke()
        self.assertEqual(self.parser_inputs, [])
        self.assertEqual(self.primitive, [])
        self.assertEqual(self.gate.calls, [])

    def test_target_proof_argument_preserves_old_gate_abi_and_selects_only_the_new_installed_gate(self):
        release = self.install / 'releases' / OLD
        for capabilities, expected in [(['git-desired-v1'], ()),
                (['git-desired-v1', owner.PREDISPATCH_RETENTION_CAPABILITY],
                 ('--target-source', str(self.source)))]:
            with patch.object(Path, 'lstat', return_value=SimpleNamespace(st_uid=0, st_mode=stat.S_IFLNK | 0o777)), \
                 patch.object(owner.os, 'readlink', return_value=str(release)), \
                 patch.object(owner, 'read_protected', return_value=(json.dumps({'capabilities': capabilities}).encode(), None)):
                self.assertEqual(owner.target_source_arguments(self.install, self.source), expected)
        self.assertEqual(owner.target_source_arguments(self.install, None), ())
        self.assertEqual(owner.target_source_arguments(self.install, self.source), ())

    def test_resume_carries_exact_protected_target_to_capable_installed_gate(self):
        self.receipt['product_sha'] = OLD
        self.previous_manifest['gitConfigReceipt'] = copy.deepcopy(self.receipt)
        self.gate = Gate(phase='drained', target=OLD)
        with patch.object(owner, 'target_source_arguments', return_value=('--target-source', str(self.source))):
            self.invoke('resume')
        mutations = [call for call in self.gate.calls if call[0] in ['phase', 'resume']]
        self.assertTrue(mutations)
        self.assertTrue(all(call[-2:] == ('--target-source', str(self.source)) for call in mutations))

    def test_missing_or_invalid_contract_has_a_precise_fixed_diagnostic_before_parse(self):
        contract = self.source / 'deploy/installation-contract.json'
        contract.unlink()
        with self.assertRaisesRegex(ValueError, '^git-target-installation-contract-missing$'):
            self.invoke()
        for raw in [b'{bad json', b'{"schemaVersion":1,"epoch":0,"capabilities":["git-desired-v1"]}',
                    b'{"schemaVersion":1,"epoch":1,"capabilities":"git-desired-v1"}',
                    b'{"schemaVersion":1,"epoch":1,"epoch":2,"capabilities":["git-desired-v1"]}']:
            contract.write_bytes(raw)
            with self.assertRaisesRegex(ValueError, '^git-target-installation-contract-invalid$'):
                self.invoke()
        contract.unlink()
        contract.symlink_to(ROOT / 'deploy/installation-contract.json')
        with self.assertRaisesRegex(ValueError, '^git-target-installation-contract-invalid$'):
            self.invoke()
        self.assertEqual(self.parser_inputs, [])
        self.assertEqual(self.primitive, [])
        self.assertEqual(self.gate.calls, [])

    def test_future_target_metadata_can_retain_git_capability_without_installed_schema_parsing(self):
        (self.source / 'deploy/installation-contract.json').write_text(json.dumps({
            'schemaVersion': 2, 'epoch': 2, 'capabilities': ['git-desired-v1', 'future-feature-v2'],
            'futureTargetMetadata': {'supportedByTarget': True}}))
        self.invoke()
        self.assertEqual(len(self.parser_inputs), 1)
        self.assertEqual(len(self.primitive), 1)

    def test_stop_closes_gate_and_resume_requires_exact_qualified_pair_then_readback(self):
        self.receipt['product_sha'] = OLD
        self.previous_manifest['gitConfigReceipt'] = copy.deepcopy(self.receipt)
        self.invoke('stop')
        self.assertEqual(self.gate.phase, 'drained')
        self.assertEqual(self.primitive, [])
        self.invoke('resume')
        self.assertEqual(self.gate.phase, 'open')
        self.assertEqual(self.primitive[0][0][self.primitive[0][0].index('--phase') + 1], 'post-check')
        self.assertEqual(len(self.readbacks), 1)

    def test_resume_rejects_changed_repository_identity_or_config_pair_before_reopening(self):
        self.gate = Gate(phase='drained', target=OLD)
        self.previous_manifest['gitConfigReceipt']['product_sha'] = OLD
        for change in [('product_repository_id', 99), ('config_repository_id', 99), ('config_sha', 'e' * 40)]:
            receipt = dict(self.receipt); self.receipt['product_sha'] = OLD
            self.receipt[change[0]] = change[1]
            with self.assertRaisesRegex(ValueError, '^resume-git-apply-required$'):
                self.invoke('resume')
            self.assertEqual(self.gate.phase, 'drained')
            self.assertEqual(self.primitive, [])
            self.receipt = receipt

    def test_resume_restores_original_qualified_product_when_public_main_moves(self):
        self.gate = Gate(phase='drained', target=OLD)
        self.previous_manifest['gitConfigReceipt']['product_sha'] = OLD
        self.receipt['product_sha'] = HEAD
        output = self.invoke('resume')
        self.assertEqual(self.gate.phase, 'open')
        argv = self.primitive[0][0]
        self.assertEqual(argv[argv.index('--resolved-revision') + 1], OLD)
        self.assertEqual(self.readbacks[0][2]['product_sha'], OLD)
        self.assertIn('RELAY_GIT_DISPATCH_PAIR=', output)
        self.assertIn('RELAY_GIT_RESUME_QUALIFIED_PAIR=', output)

    def test_main_preserves_git_error_code_and_never_logs_secret_exception_details(self):
        error_output = io.StringIO()
        with patch.object(owner, 'run_git', side_effect=GitIntentError('GIT_INTENT_WORKFLOW_MISMATCH')):
            with redirect_stderr(error_output):
                status = owner.main([f'git:apply:{OLD}:{CONFIG_SHA}:31'], io.BytesIO(TOKEN.encode()))
        self.assertEqual(status, 1)
        self.assertIn('GIT_INTENT_WORKFLOW_MISMATCH', error_output.getvalue())
        self.assertNotIn(TOKEN, error_output.getvalue())
        error_output = io.StringIO()
        with patch.object(owner, 'run_git', side_effect=OSError(TOKEN)):
            with redirect_stderr(error_output):
                self.assertEqual(owner.main([f'git:apply:{OLD}:{CONFIG_SHA}:31'], io.BytesIO(TOKEN.encode())), 1)
        self.assertNotIn(TOKEN, error_output.getvalue())

    def test_legacy_main_route_does_not_read_git_token_or_change_legacy_request(self):
        request = f'stop:{OLD}:{HEAD}'
        with patch.object(owner, 'run') as legacy, patch('git_intent.read_token') as token_reader:
            self.assertEqual(owner.main([request], io.BytesIO(b'')), 0)
        legacy.assert_called_once_with(request)
        token_reader.assert_not_called()

    def test_private_consumer_clone_uses_distinct_writer_read_token_and_revokes_before_install(self):
        private_token = 'synthetic_writer_read_token'
        self.desired['consumer']['repository'] = 'example/private-consumer'
        revoked = []
        fetches = []

        @contextmanager
        def private_access(config, repository):
            self.assertEqual(repository, 'example/private-consumer')
            try:
                yield SimpleNamespace(head=HEAD, token=private_token)
            finally:
                revoked.append(True)

        def acquire(directory, repository, head, **kwargs):
            fetches.append((repository, head, kwargs))
            return self.source

        with patch.object(owner.repository_source, 'consumer_access', private_access), \
             patch.object(owner, 'acquire_source', side_effect=acquire):
            self.invoke()
        self.assertEqual(fetches[-1], ('example/private-consumer', HEAD, {'read_token': private_token}))
        self.assertNotEqual(private_token, TOKEN)
        self.assertTrue(revoked)
        self.assertEqual(len(self.primitive), 1)
        self.assertNotIn(private_token, str(self.primitive))


class SelectedTargetConfigTests(unittest.TestCase):
    def test_selected_parser_keeps_native_stderr_behind_the_original_public_code(self):
        with REAL_TEMPORARY(prefix='relay-selected-parser-failure-') as directory:
            source = Path(directory)
            (source / 'deploy').mkdir()
            (source / 'deploy/config.py').write_text('raise RuntimeError("native parser loader failed")\n')
            with self.assertRaisesRegex(ValueError, '^git-selected-config-invalid$') as caught:
                owner.selected_config(source, b'{}')
            self.assertIn(b'native parser loader failed', caught.exception.__cause__.stderr)
            self.assertNotIn('native parser loader failed', str(caught.exception))

    def test_git_failure_retains_actionable_transport_stderr(self):
        error = owner.subprocess.CalledProcessError(7, ['fixed-git-fetch'], stderr='TLS peer verification failed')
        with patch.object(owner, 'run_child', side_effect=error) as invoke:
            with self.assertRaises(owner.subprocess.CalledProcessError) as caught:
                owner.git('/fixture', 'fetch', 'https://github.com/example/product.git', HEAD)
        self.assertEqual(caught.exception.stderr, 'TLS peer verification failed')
        self.assertEqual(invoke.call_args.kwargs['timeout'], 120)

    def test_parser_executes_target_schema_in_isolated_process(self):
        with REAL_TEMPORARY(prefix='relay-selected-parser-') as directory:
            source = Path(directory)
            (source / 'deploy').mkdir()
            (source / 'deploy/config.py').write_text('import json\ndef loads(raw, root):\n return {"selectedTarget":json.loads(raw),"consumer":{}}\ndef compile_inputs(c):\n return {"schema":"target-only"}\n')
            with patch.object(owner, 'loads', side_effect=AssertionError('installed schema used')):
                config, values = owner.selected_config(source, b'{"newTargetField":true}')
            self.assertEqual(config, {'selectedTarget': {'newTargetField': True}, 'consumer': {}})
            self.assertEqual(values, {'schema': 'target-only'})

    def test_anchor_reads_source_locator_without_desired_snapshot_or_consumer_precondition(self):
        install = Path('/opt/fixture')
        release = install / 'releases' / OLD
        source = release / 'reviewed-source'
        binding = {'repository': 'example/private', 'configPath': 'deploy/config.json',
                   'owner': 'Owner', 'productRepository': 'example/product', 'qualificationProductSha': HEAD}
        records = {source / '.relay-source.json': {'revision': OLD, 'tree': 'f' * 40},
            release / 'artifact-manifest.json': {'commit': OLD, 'resolvedRevision': OLD, 'installedRevision': OLD, 'gitTree': 'f' * 40},
            Path('/etc/fixture/deployment-source.json'): binding}
        reads = []

        def read(path, *args, **kwargs):
            reads.append(path)
            return json.dumps(records[path]).encode(), None

        with patch.object(owner, 'ROOT', source), patch.object(owner, 'read_protected', side_effect=read), \
             patch.object(owner, 'protected_parents'), patch.object(Path, 'lstat', return_value=SimpleNamespace(st_mode=stat.S_IFLNK, st_uid=0)), \
             patch.object(owner.os, 'readlink', return_value=str(release)):
            actual_install, actual_binding, _ = owner.git_anchor(OLD)
        self.assertEqual(actual_install, install)
        self.assertEqual(actual_binding, binding)
        self.assertFalse(any(path.name in ('deployment-config.json', 'consumer.json') for path in reads))

    def test_readback_normalizes_with_target_consumer_schema_and_rejects_effective_drift(self):
        with REAL_TEMPORARY(prefix='relay-git-readback-') as directory:
            install = Path(directory) / 'fixture'
            release = install / 'releases' / HEAD
            source = release / 'reviewed-source'
            for name in ('consumer', 'contracts'):
                shutil.copytree(ROOT / name, source / name, copy_function=shutil.copyfile,
                                ignore=shutil.ignore_patterns('__pycache__'))
            (source / 'reviewer/src').mkdir(parents=True)
            shutil.copyfile(ROOT / 'reviewer/src/executable-cr-v2.json',
                            source / 'reviewer/src/executable-cr-v2.json')
            consumer = json.loads((ROOT / 'consumer/fixtures/example.json').read_bytes())
            consumer['defaultProfile'].pop('effort', None)
            actual = copy.deepcopy(consumer)
            actual['defaultProfile']['effort'] = 'xhigh'
            desired = {'consumer': consumer}
            raw = json.dumps(desired).encode()
            receipt = {'config_sha': CONFIG_SHA, 'product_sha': HEAD,
                'product_repository': 'example/product', 'product_repository_id': 1,
                'config_repository': 'example/private', 'config_repository_id': 2,
                'config_blob_sha': 'e' * 40, 'config_path': 'prod/relay.json',
                'config_sha256': hashlib.sha256(raw).hexdigest(), 'workflow_run_id': 31, 'action': 'apply'}
            manifest = {'commit': HEAD, 'resolvedRevision': HEAD, 'installedRevision': HEAD,
                'gitTree': 'f' * 40, 'gitConfigReceipt': copy.deepcopy(receipt),
                'deploymentConfigSha256': hashlib.sha256(raw).hexdigest()}
            records = {source / '.relay-source.json': {'revision': HEAD, 'tree': 'f' * 40},
                release / 'artifact-manifest.json': manifest, release / 'deployment-config.json': raw,
                Path('/etc/fixture/consumer.json'): actual}

            def read(path, *args, **kwargs):
                value = records[path]
                return value if isinstance(value, bytes) else json.dumps(value).encode(), None

            with patch.object(owner, 'read_protected', side_effect=read), patch.object(owner, 'protected_parents'), \
                 patch.object(Path, 'lstat', return_value=SimpleNamespace(st_mode=stat.S_IFLNK, st_uid=0)), \
                 patch.object(owner.os, 'readlink', return_value=str(release)), \
                 patch.object(owner, 'selected_config', return_value=(desired, {})):
                owner.git_result(install, HEAD, receipt, desired)
                owner.git_result(install, HEAD, {**receipt, 'workflow_run_id': 32}, desired)
                self.assertEqual(manifest['gitConfigReceipt']['workflow_run_id'], 31)
                consumer_module = source / 'consumer/consumer-config.mjs'
                original_module = consumer_module.read_bytes()
                consumer_module.write_text('throw new Error("native consumer loader failed");\n')
                with self.assertRaisesRegex(ValueError, '^git-consumer-readback-mismatch$') as caught:
                    owner.git_result(install, HEAD, receipt, desired)
                self.assertIn('native consumer loader failed', caught.exception.__cause__.stderr)
                consumer_module.write_bytes(original_module)
                actual['defaultProfile']['effort'] = 'low'
                with self.assertRaisesRegex(ValueError, '^git-consumer-readback-mismatch$'):
                    owner.git_result(install, HEAD, receipt, desired)
                actual['defaultProfile']['effort'] = 'xhigh'
                manifest['deploymentConfigSha256'] = '0' * 64
                with self.assertRaisesRegex(ValueError, '^git-pair-readback-mismatch$'):
                    owner.git_result(install, HEAD, receipt, desired)


if __name__ == '__main__':
    unittest.main()


def test_component_dispatch_requires_exact_same_attempt_job_order():
    import pytest
    receipt = {'config_repository': 'example/private', 'workflow_run_id': 31, 'config_sha': CONFIG_SHA}
    component = {'id': 1, 'run_id': 31, 'head_sha': CONFIG_SHA, 'run_attempt': 2,
                 'name': 'component_apply', 'status': 'in_progress', 'conclusion': None}
    lifecycle = {**component, 'id': 2, 'name': 'lifecycle'}
    # Use the actual function outside the scheduler fixture's patched binding.
    for first_stage in [True, False]:
        rows = [component] if first_stage else [{**component, 'status': 'completed', 'conclusion': 'success'}, lifecycle]
        with patch.object(owner.git_intent, 'github_api', return_value={'total_count': len(rows), 'jobs': rows}):
            assert owner.component_apply_dispatch(receipt, 2, TOKEN) is first_stage
    for rows in [[component, lifecycle], [{**component, 'run_attempt': 1}],
                 [{**component, 'head_sha': OLD}], [{**component, 'status': 'completed', 'conclusion': 'failure'}, lifecycle], []]:
        with patch.object(owner.git_intent, 'github_api', return_value={'total_count': len(rows), 'jobs': rows}):
            with pytest.raises(ValueError, match='git-component-job'):
                owner.component_apply_dispatch(receipt, 2, TOKEN)
