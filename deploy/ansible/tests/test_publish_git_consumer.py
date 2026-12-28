"""Real Linux file/lock and Node consumer-transition checks."""
import fcntl
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import selectors
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import ExitStack, redirect_stdout
from unittest.mock import patch


spec = importlib.util.spec_from_file_location('publish_git_consumer',
    Path(__file__).parents[1] / 'scripts/publish_git_consumer.py')
publication = importlib.util.module_from_spec(spec)
spec.loader.exec_module(publication)
OP = '12345678-1234-1234-1234-123456789abc'
REVISION = 'a' * 40
hash_bytes = lambda raw: hashlib.sha256(raw).hexdigest()
ROOT = Path(__file__).resolve().parents[3]


class ControllerDiagnosticTests(unittest.TestCase):
    @unittest.skipUnless(sys.platform == 'linux', 'Linux process group cancellation')
    def test_timeout_contains_descendant_before_it_can_publish_a_late_effect(self):
        with tempfile.TemporaryDirectory(prefix='relay-cancellation-') as temporary:
            effect = Path(temporary) / 'late-effect'
            program = ('import subprocess,sys,time;subprocess.Popen([sys.executable,"-c",'
                + repr('import time;from pathlib import Path;time.sleep(0.5);Path(' + repr(str(effect)) + ').touch()')
                + ']);time.sleep(10)')
            self.assertEqual(self.failure(program, timeout=0.1)['failure'], 'timeout')
            time.sleep(0.6)
            self.assertFalse(effect.exists())

    def child(self, program, action='consumer-transition-check', **options):
        with tempfile.TemporaryDirectory(prefix='relay-controller-diagnostic-') as temporary:
            script = Path(temporary) / 'private-child.py'
            script.write_text(program)
            return publication._execute([sys.executable, str(script), action, '/private/argument'],
                                        {'PATH': '/usr/bin:/bin'}, **options)

    def failure(self, program, **options):
        with self.assertRaisesRegex(publication.ConsumerPublicationError,
                                    '^CONSUMER_PUBLICATION_CONTROLLER_FAILED$') as caught:
            self.child(program, **options)
        return caught.exception.controller_diagnostic

    def test_exact_cli_error_envelope_retains_bounded_code_and_exit(self):
        diagnostic = self.failure('import sys;sys.stdout.write("private stdout");'
            'sys.stderr.write(\'{"code":"ADMISSION_NOT_DRAINED"}\\n\');sys.exit(1)')
        self.assertEqual(diagnostic, {'action': 'consumer-transition-check',
            'failure': 'nonzero_exit', 'exit_code': 1, 'code': 'ADMISSION_NOT_DRAINED'})

    def test_enriched_cli_errors_and_independent_fallback_preserve_native_code_and_timing(self):
        timing = dict(elapsedMs=2, originalCalls=0, originalMs=0, nativeCalls=0, nativeMs=0,
                      compositeCalls=1, compositeMs=1)
        stored = {'status': 'stored', 'executionId': 'host-unknown-fixture', 'mode': 'normal'}
        unavailable = {'status': 'unavailable', 'executionId': 'host-unknown-fixture',
            'code': 'DIAGNOSTICS_STORE_FAILED', 'storeCode': 'ENOSPC',
            'fallbackReference': {'status': 'stored', 'executionId': 'host-unknown-fixture', 'slot': 0}}
        both_unavailable = {**unavailable, 'fallbackCode': 'EROFS', 'originalCode': 'ADMISSION_NOT_DRAINED',
            'originalEvidence': 'observed_not_retained',
            'fallbackReference': {'status': 'unavailable', 'executionId': 'host-unknown-fixture', 'code': 'EROFS'}}
        compact = lambda value: json.dumps(value, separators=(',', ':'))
        for reference in (stored, unavailable, both_unavailable):
            for action in ('consumer-transition-check', 'consumer-transition'):
                with self.subTest(reference=reference['status'], action=action):
                    stderr = 'RELAY_TRANSITION_TIMING ' + compact(timing) + '\n'
                    if reference is both_unavailable:
                        stderr += 'RELAY_DIAGNOSTIC_UNAVAILABLE ' + compact(reference) + '\n'
                    stderr += compact({'code': 'ADMISSION_NOT_DRAINED', 'diagnosticStore': reference}) + '\n'
                    diagnostic = self.failure('import sys;sys.stderr.write(' + repr(stderr) + ');sys.exit(1)', action=action)
                    self.assertEqual(diagnostic, {'action': action, 'failure': 'nonzero_exit',
                        'exit_code': 1, 'code': 'ADMISSION_NOT_DRAINED', 'timing': timing})
                    self.assertNotIn('diagnosticStore', diagnostic)

    def test_private_or_malformed_diagnostic_fields_never_promote_a_native_code(self):
        reference = {'status': 'stored', 'executionId': 'host-fixture', 'mode': 'normal'}
        malformed = [None, [], {'status': 'stored'}, {**reference, 'mode': 'private-mode'},
            {**reference, 'executionId': '/private/path'}, {**reference, 'executionId': 'x' * 129},
            {**reference, 'preview': 'private token'},
            {'status': 'unavailable', 'executionId': 'host-fixture', 'code': 'DIAGNOSTICS_STORE_FAILED'},
            {'status': 'unavailable', 'executionId': 'host-fixture', 'code': 'DIAGNOSTICS_STORE_FAILED',
             'storeCode': 'ENOSPC', 'fallbackReference': {'status': 'stored', 'executionId': 'host-fixture', 'slot': True}}]
        compact = lambda value: json.dumps(value, separators=(',', ':'))
        streams = [compact({'code': 'ADMISSION_FAILED', 'diagnosticStore': item}) for item in malformed]
        streams += [
            '{"code":"ADMISSION_FAILED","diagnosticStore":{"status":"stored","status":"stored","executionId":"fixture","mode":"normal"}}',
            'RELAY_DIAGNOSTIC_UNAVAILABLE {"status":"unavailable","message":"private token"}\n{"code":"ADMISSION_FAILED"}',
            'RELAY_DIAGNOSTIC_UNAVAILABLE ' + compact(reference) + '\n{"code":"ADMISSION_FAILED"}',
            compact({'code': 'ADMISSION_FAILED', 'diagnosticStore': reference, 'path': '/private/path'}),
            compact({'code': 'ADMISSION_FAILED', 'diagnosticStore': reference}) + '\n{"code":"SECOND"}']
        for stderr in streams:
            with self.subTest(stderr=stderr[:80]):
                diagnostic = self.failure('import sys;sys.stderr.write(' + repr(stderr) + ');sys.exit(7)')
                self.assertEqual(diagnostic, {'action': 'consumer-transition-check',
                    'failure': 'nonzero_exit', 'exit_code': 7})

    def test_invalid_noisy_oversize_and_duplicate_envelopes_never_expose_stderr(self):
        for stderr in ('', 'private token /private/path', '{"code":"private-token"}',
                       '{"code":"ADMISSION_FAILED","path":"/private/path"}',
                       'noise\n{"code":"ADMISSION_FAILED"}\n',
                       '{"code":"ADMISSION_FAILED"}\nprivate token',
                       '{"code":"FIRST","code":"SECOND"}',
                       '{"code":"' + 'A' * 81 + '"}',
                       '{"code":"ADMISSION_FAILED"}' + ' ' * 300,
                       'x' * (128 * 1024)):
            with self.subTest(stderr=stderr[:50]):
                diagnostic = self.failure('import sys;sys.stderr.write(' + repr(stderr) + ');sys.exit(7)')
                self.assertEqual(diagnostic, {'action': 'consumer-transition-check',
                    'failure': 'nonzero_exit', 'exit_code': 7})

    def test_unrecognized_action_does_not_echo_argument_or_promote_error_code(self):
        diagnostic = self.failure('import sys;sys.stderr.write(\'{"code":"ADMISSION_FAILED"}\');sys.exit(1)',
                                  action='/private/action')
        self.assertEqual(diagnostic, {'action': 'controller', 'failure': 'nonzero_exit', 'exit_code': 1})

    def test_timeout_invalid_stdout_and_large_stdout_have_fixed_categories(self):
        cases = [('import time;time.sleep(10)', {'timeout': 0.1}, 'timeout'),
                 ('print("private invalid stdout")', {}, 'invalid_stdout'),
                 ('print("[]")', {}, 'invalid_stdout'),
                 ('import sys;sys.stdout.buffer.write(b"\\xff")', {}, 'invalid_stdout'),
                 ('print("x" * (128 * 1024))', {}, 'output_too_large')]
        for program, options, failure in cases:
            with self.subTest(failure=failure):
                self.assertEqual(self.failure(program, **options),
                    {'action': 'consumer-transition-check', 'failure': failure})

    def test_launch_failure_is_bounded_and_success_preserves_json_contract(self):
        with self.assertRaises(publication.ConsumerPublicationError) as caught:
            publication._execute(['/private/missing-program'], {})
        self.assertEqual(caught.exception.controller_diagnostic,
                         {'action': 'controller', 'failure': 'execution_failed'})
        self.assertEqual(self.child('print(\'{"phase":"applying"}\')'), {'phase': 'applying'})

    def test_public_failure_is_one_stdout_json_without_child_output(self):
        diagnostic = self.failure('import sys;sys.stderr.write(\'{"code":"ADMISSION_NOT_DRAINED"}\\n\');sys.exit(1)')
        error = publication.ConsumerPublicationError('CONSUMER_PUBLICATION_CONTROLLER_FAILED', diagnostic)
        # This assertion owns only the public envelope. The host recorder has
        # separate coverage; a synthetic retained receipt prevents this fixture
        # from submitting an expected error to a real cohosted system journal.
        error._deployment_failure_evidence = {'status': 'stored'}
        arguments = [str(ROOT / 'deploy/ansible/scripts/publish_git_consumer.py')]
        for name in ('source', 'config-root', 'desired', 'claim-root', 'repository', 'operation', 'revision'):
            arguments.extend(['--' + name, '/private/input'])
        with patch.object(sys, 'argv', arguments), patch.object(publication, 'publish', side_effect=error):
            output = io.StringIO()
            with redirect_stdout(output), self.assertRaises(SystemExit) as caught:
                publication.main()
        self.assertEqual(caught.exception.code, 1)
        self.assertEqual(len(output.getvalue().splitlines()), 1)
        self.assertEqual(json.loads(output.getvalue()), {
            'error_code': 'CONSUMER_PUBLICATION_CONTROLLER_FAILED', 'controller_diagnostic': diagnostic})


class PublishConsumerTests(unittest.TestCase):
    def setUp(self):
        # The native reader must traverse the fixture, including when the
        # deployment entrypoint keeps its general scratch private.
        scratch = '/run' if sys.platform == 'linux' and os.geteuid() == 0 else None
        self.directory = tempfile.TemporaryDirectory(prefix='relay-consumer-publication-', dir=scratch)
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.source = self.root / 'source'
        self.config = self.root / 'config'
        self.claims = self.root / 'claims'
        for directory in (self.source / 'controller/src', self.source / 'consumer', self.config, self.claims):
            directory.mkdir(parents=True, exist_ok=True)
        (self.source / 'controller/src/admission-cli.mjs').write_text('// fixture')
        (self.source / 'consumer/consumer-config.mjs').write_text('// fixture')
        (self.source / '.relay-source.json').write_text(json.dumps({'revision': REVISION}))
        self.old = b'{"accepted":"old"}'
        self.new = b'{"accepted":"new"}'
        self.consumer = self.config / 'consumer.json'
        self.consumer.write_bytes(self.old)
        self.desired = self.config / ('.consumer-' + OP + '.desired.json')
        self.desired.write_bytes(self.new)
        self.backup = self.config / ('consumer-before-' + OP + '.json')
        self.gate = {'operationId': OP, 'target': REVISION, 'phase': 'applying', 'consumerDigest': hash_bytes(self.old)}
        (self.claims / 'admission-v1.json').write_text(json.dumps(self.gate))
        (self.claims / 'admission-pool-v1.json').write_text(json.dumps(self.gate))
        self.calls = []
        self.fail_check = False
        self.fail_transition = False

    def execute(self, argv, env):
        self.calls.append(argv)
        self.assertEqual(env['RELAY_CONSUMER_CONFIG'], str(self.consumer))
        self.assertEqual(set(env), {'PATH', 'LANG', 'LC_ALL', 'RELAY_CONSUMER_CONFIG', 'RELAY_REPOSITORY',
                                   'RELAY_TRANSITION_TRACE', 'RELAY_CONSUMER_PUBLICATION_RECEIPT'})
        self.assertEqual(env['RELAY_TRANSITION_TRACE'], '1')
        self.assertEqual(env['RELAY_CONSUMER_PUBLICATION_RECEIPT'], '1')
        # Every controller/validator operation observes one continuous lock.
        with (self.claims / 'publication-v2.lock').open('rb') as locked:
            with self.assertRaises(BlockingIOError):
                fcntl.flock(locked.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        if '--input-type=module' in argv:
            return {'digest': hash_bytes(Path(argv[-1]).read_bytes())}
        if 'consumer-transition-check' in argv:
            if self.fail_check:
                raise publication.ConsumerPublicationError('CONSUMER_PUBLICATION_CONTROLLER_FAILED')
            self.assertEqual(self.consumer.read_bytes(), self.old)
            return {'operationId': OP, 'target': REVISION, 'previousDigest': hash_bytes(self.old)}
        self.assertIn('consumer-transition', argv)
        self.assertEqual(argv[argv.index('--previous-digest') + 1], hash_bytes(self.old))
        self.assertEqual(self.consumer.read_bytes(), self.new)
        self.assertEqual(self.backup.read_bytes(), self.old)
        if self.fail_transition:
            raise publication.ConsumerPublicationError('CONSUMER_PUBLICATION_CONTROLLER_FAILED', {
                'action': 'consumer-transition', 'failure': 'nonzero_exit',
                'exit_code': 1, 'code': 'ADMISSION_NOT_DRAINED'})
        self.gate['consumerDigest'] = hash_bytes(self.new)
        for name in ('admission-v1.json', 'admission-pool-v1.json'):
            (self.claims / name).write_text(json.dumps(self.gate))
        return {'operationId': OP, 'target': REVISION, 'phase': 'applying', 'consumerDigest': hash_bytes(self.new)}

    def publish(self, **changes):
        arguments = {'source': self.source, 'config_root': self.config, 'desired': self.desired,
            'claim_root': self.claims, 'repository': 'example/product', 'operation': OP,
            'revision': REVISION, 'owner_uid': os.geteuid(), 'boundary': self.root, 'execute': self.execute}
        arguments.update(changes)
        return publication.publish(**arguments)

    def test_atomic_publish_keeps_old_config_and_lock_across_both_controller_calls(self):
        result = self.publish()
        self.assertEqual(result['status'], 'PUBLISHED')
        self.assertEqual(self.consumer.read_bytes(), self.new)
        self.assertEqual(self.backup.read_bytes(), self.old)
        self.assertEqual(self.backup.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.consumer.stat().st_mode & 0o777, 0o644)
        self.assertEqual(len([call for call in self.calls if 'consumer-transition-check' in call]), 1)
        self.assertEqual(len([call for call in self.calls if 'consumer-transition' in call]), 1)

    @unittest.skipUnless(sys.platform == 'linux' and os.geteuid() == 0, 'root Linux identity transition required')
    def test_private_umask_keeps_public_consumer_and_serial_snapshot_readable_but_backup_private(self):
        # Only this disposable fixture is made traversable for an ordinary UID.
        self.root.chmod(0o755)
        self.config.chmod(0o755)
        (self.config / 'serial-pool-compat-v1.json').write_text(json.dumps({
            'target': {'consumerDigest': hash_bytes(self.old)}}))
        previous = os.umask(0o077)
        try:
            result = self.publish()
        finally:
            os.umask(previous)
        self.assertEqual(result['status'], 'PUBLISHED')
        snapshot = self.config / 'serial-pool-target-consumer-v1.json'
        program = ('from pathlib import Path;import sys;'
            'assert Path(sys.argv[1]).read_bytes()==b\'{"accepted":"new"}\';'
            'assert Path(sys.argv[2]).read_bytes()==b\'{"accepted":"old"}\';'
            '\ntry:Path(sys.argv[3]).read_bytes()'
            '\nexcept PermissionError:pass'
            '\nelse:raise AssertionError("private backup readable by runtime UID")')
        checked = subprocess.run(['/usr/bin/python3', '-I', '-c', program,
            str(self.consumer), str(snapshot), str(self.backup)], capture_output=True, text=True,
            user=65534, group=65534, extra_groups=[], timeout=30)
        self.assertEqual(checked.returncode, 0, checked.stderr)
        for path, mode in [(self.consumer, 0o644), (snapshot, 0o644), (self.backup, 0o600)]:
            info = path.stat()
            self.assertEqual((info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode), info.st_nlink), (0, 0, mode, 1))

    @unittest.skipUnless(sys.platform == 'linux' and os.geteuid() == 0, 'root Linux identity transition required')
    def test_private_umask_actual_node_transition_publishes_a_runtime_readable_consumer(self):
        self._native_configuration_transition('effort', 'medium')

    @unittest.skipUnless(sys.platform == 'linux' and os.geteuid() == 0, 'root Linux identity transition required')
    def test_default_model_only_actual_node_transition(self):
        self._native_configuration_transition('cliModelId', 'gpt-6.1-terra')

    @unittest.skipUnless(sys.platform == 'linux' and os.geteuid() == 0, 'root Linux identity transition required')
    def test_default_model_only_interrupted_publication_recovers_same_operation(self):
        self._native_configuration_transition('cliModelId', 'gpt-6.1-terra', interrupt=True)

    @unittest.skipUnless(sys.platform == 'linux' and os.geteuid() == 0, 'root Linux identity transition required')
    def test_writer_allowlist_actual_node_transition(self):
        self._native_configuration_transition('repositories', ['example-org/sample-project', 'example-org/second'])

    def _native_configuration_transition(self, field, value, *, interrupt=False):
        with tempfile.TemporaryDirectory(prefix='relay-consumer-native-', dir='/run') as temporary, ExitStack() as stack:
            root = Path(temporary)
            root.chmod(0o755)
            source, config, claims = root / 'source', root / 'config', root / 'claims'
            for component in ['consumer', 'controller', 'contracts', 'runtime', 'reviewer', 'deploy/native-github']:
                shutil.copytree(ROOT / component, source / component,
                    ignore=shutil.ignore_patterns('__pycache__', 'node_modules', 'target'))
            for path in [source, *source.rglob('*')]:
                path.chmod(0o755 if path.is_dir() else 0o644)
            (source / '.relay-source.json').write_text(json.dumps({'revision': REVISION}))
            config.mkdir(mode=0o755)
            config.chmod(0o755)
            claims.mkdir(mode=0o700)
            consumer = config / 'consumer.json'
            sys.path.insert(0, str(ROOT / 'deploy'))
            from config import derive_managed_pool_slots
            deployment = json.loads((ROOT / 'deploy/example.json').read_text())
            derive_managed_pool_slots(deployment)
            old = deployment['consumer']
            old['paths']['claimRoot'] = str(claims)
            # Native expected-error diagnostics must remain inside this fixture,
            # including the primary-slot override and independent fallback.
            for name, paths in [('primary', old['paths']), *[
                    (slot['id'], slot['paths']) for slot in old.get('executionSlots', [])]]:
                paths['diagnosticsRoot'] = str(root / 'diagnostics' / name)
                paths['diagnosticsConfig'] = str(root / 'diagnostics-config' / (name + '.json'))
                paths['diagnosticsStore'] = str(root / 'diagnostics-store' / name)
            old['defaultProfile']['effort'] = 'xhigh'
            if field == 'repositories':
                old['repositories'] = [old.pop('repository')]
            consumer.write_text(json.dumps(old))
            consumer.chmod(0o644)
            new = json.loads(json.dumps(old))
            def section(config):
                return config if field == 'repositories' else config['defaultProfile']
            section(new)[field] = value
            self.assertNotEqual(section(old)[field], value)
            unchanged = json.loads(json.dumps(new))
            section(unchanged)[field] = section(old)[field]
            self.assertEqual(unchanged, old)
            desired = config / ('.consumer-' + OP + '.desired.json')
            desired.write_text(json.dumps(new))
            desired.chmod(0o600)
            lock = claims / 'publication-v2.lock'
            lock.write_bytes(b'')
            lock.chmod(0o600)
            cli = source / 'controller/src/admission-cli.mjs'
            repository = old.get('repository', old.get('repositories', [None])[0])
            env = {'PATH': '/usr/bin:/bin', 'LANG': 'C.UTF-8', 'RELAY_CONSUMER_CONFIG': str(consumer),
                   'RELAY_REPOSITORY': repository}

            def admission(*arguments):
                result = subprocess.run(['/usr/bin/node', str(cli), *arguments], env=env,
                    capture_output=True, text=True, timeout=30)
                self.assertEqual(result.returncode, 0, result.stderr)
                return json.loads(result.stdout)

            initialized = admission('initialize')
            admission('quiesce', '--operation', OP, '--target', REVISION)
            premature = ['/usr/bin/node', str(cli), 'consumer-transition-check',
                         '--operation', OP, '--revision', REVISION]
            with self.assertRaises(publication.ConsumerPublicationError) as caught:
                publication._execute(premature, {**env, 'RELAY_TRANSITION_TRACE': '1',
                                                 'RELAY_CONSUMER_PUBLICATION_RECEIPT': '1'})
            diagnostic = dict(caught.exception.controller_diagnostic)
            self.assertGreaterEqual(diagnostic.pop('timing')['elapsedMs'], 0)
            self.assertEqual(diagnostic, {
                'action': 'consumer-transition-check', 'failure': 'nonzero_exit', 'exit_code': 1,
                'code': 'ADMISSION_PHASE_INVALID'})
            self.assertNotIn(b'Relay admission consumer-transition-check failed', caught.exception.__cause__.stderr)
            operator = subprocess.run(premature, env=env, capture_output=True, text=True, timeout=30)
            self.assertEqual(operator.returncode, 1)
            self.assertIn('Relay admission consumer-transition-check failed (ADMISSION_PHASE_INVALID)', operator.stderr)
            self.assertEqual(json.loads(operator.stderr.splitlines()[-1])['code'], 'ADMISSION_PHASE_INVALID')
            self.assertTrue(admission('drain-check', '--operation', OP)['drained'])
            admission('phase', '--operation', OP, '--phase', 'applying')

            lease = None
            if field in ('cliModelId', 'repositories'):
                lease = root / 'writer-lease.json'
                (source / 'deploy').mkdir(exist_ok=True)
                helper = source / 'deploy/writer_lock_lease.py'
                shutil.copyfile(ROOT / 'deploy/writer_lock_lease.py', helper)
                holder = stack.enter_context(subprocess.Popen([sys.executable, '-I', str(helper), '--hold',
                    str(lock), str(lease), OP, REVISION, initialized['consumerDigest']],
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE))
                stack.callback(holder.stdin.close)
                with selectors.DefaultSelector() as streams:
                    streams.register(holder.stdout, selectors.EVENT_READ)
                    self.assertTrue(streams.select(5))
                    self.assertEqual(holder.stdout.readline(), b'WRITER_LOCK_READY\n')

            digest_calls = 0
            def actual_locked_execute(argv, environment):
                nonlocal digest_calls
                if argv[1:2] == ['--input-type=module']:
                    digest_calls += 1
                with lock.open('rb') as stream:
                    with self.assertRaises(BlockingIOError):
                        fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                return publication._execute(argv, environment)

            started = time.monotonic()
            if interrupt:
                # Terminate the real publisher only after its durable consumer
                # rename. Validators, the Writer flock and all admission CLI
                # calls remain real; only the process interruption is injected.
                program = '''import importlib.util,os,signal,sys
from pathlib import Path
spec=importlib.util.spec_from_file_location('publication',sys.argv[1])
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
atomic=m._atomic
consumer=Path(sys.argv[3])/'consumer.json'
def interrupted(path,raw,mode):
    atomic(path,raw,mode)
    if Path(path)==consumer:os.kill(os.getpid(),signal.SIGTERM)
m._atomic=interrupted
m.publish(*sys.argv[2:9],writer_lock_lease=sys.argv[9])
'''
                stopped = subprocess.run([sys.executable, '-c', program, str(Path(publication.__file__)),
                    str(source), str(config), str(desired), str(claims), repository, OP, REVISION, str(lease)],
                    capture_output=True, text=True, timeout=30)
                self.assertEqual(stopped.returncode, -15, stopped.stderr)
                self.assertEqual(consumer.read_bytes(), desired.read_bytes())
                backup = config / ('consumer-before-' + OP + '.json')
                original_backup = backup.read_bytes()
                self.assertEqual(json.loads(original_backup), old)
                gate_path = claims / 'admission-v1.json'
                interrupted_gate = json.loads(gate_path.read_bytes())
                self.assertEqual(interrupted_gate['consumerDigest'], initialized['consumerDigest'])
                self.assertEqual((interrupted_gate['operationId'], interrupted_gate['target'],
                                  interrupted_gate['phase']), (OP, REVISION, 'applying'))
                # Installed status refuses a mismatched consumer and gate.
                denied = subprocess.run(['/usr/bin/node', str(cli), 'status'], env=env,
                    capture_output=True, text=True, timeout=30)
                self.assertNotEqual(denied.returncode, 0)
                self.assertIn('CONSUMER_CONFIG_CHANGED', denied.stderr)
            previous = os.umask(0o077)
            publish_started = time.monotonic()
            try:
                result = publication.publish(source, config, desired, claims, repository, OP, REVISION,
                    writer_lock_lease=lease, execute=actual_locked_execute)
            finally:
                os.umask(previous)
            self.assertEqual(result['status'], 'PUBLISHED')
            publish_ms = round((time.monotonic() - publish_started) * 1000)
            publish_digest_calls = digest_calls
            if not interrupt:
                self.assertLessEqual(publish_digest_calls, 2)
            observed = admission('status', '--operation', OP)
            self.assertEqual(observed['consumerDigest'], result['consumerDigest'])
            self.assertNotEqual(observed['consumerDigest'], initialized['consumerDigest'])
            self.assertEqual((observed['operationId'], observed['target'], observed['phase']), (OP, REVISION, 'applying'))
            self.assertEqual(observed['active'], [])
            self.assertEqual(observed['unknown'], [])
            backup = config / ('consumer-before-' + OP + '.json')
            self.assertEqual(json.loads(backup.read_bytes()), old)
            if interrupt:
                self.assertEqual(backup.read_bytes(), original_backup)
            program = ('import{pathToFileURL}from"node:url";import{readFileSync}from"node:fs";'
                'const m=await import(pathToFileURL(process.argv[1]));'
                'const c=m.loadConsumer(process.argv[2]);let denied=false;'
                'try{readFileSync(process.argv[3])}catch(e){if(e.code==="EACCES")denied=true;else throw e}'
                'if(!denied)throw Error("private backup readable by runtime UID");'
                'console.log(JSON.stringify({value:process.argv[4]==="repositories"?c.repositories:c.defaultProfile[process.argv[4]],digest:m.consumerDigest(c)}));')
            runtime = subprocess.run(['/usr/bin/node', '--input-type=module', '-e', program,
                str(source / 'consumer/consumer-config.mjs'), str(consumer), str(backup), field],
                capture_output=True, text=True, env={'PATH': '/usr/bin:/bin', 'LANG': 'C.UTF-8'},
                user=65534, group=65534, extra_groups=[], timeout=30)
            self.assertEqual(runtime.returncode, 0, runtime.stderr)
            self.assertEqual(json.loads(runtime.stdout), {'value': value, 'digest': observed['consumerDigest']})
            self.assertEqual(stat.S_IMODE(backup.stat().st_mode), 0o600)
            self.assertEqual(stat.S_IMODE(consumer.stat().st_mode), 0o644)
            replay = publication.publish(source, config, desired, claims, repository, OP, REVISION,
                writer_lock_lease=lease, execute=actual_locked_execute)
            self.assertEqual(replay['status'], 'UNCHANGED')
            self.assertEqual(backup.read_bytes(), json.dumps(old).encode())
            self.assertEqual(admission('status', '--operation', OP), observed)
            if os.environ.get('RELAY_TEST_COMPONENT_TIMING') == '1':
                print('RELAY_TEST_COMPONENT_TIMING=' + json.dumps({
                    'component': 'consumer-policy' if field == 'repositories' else 'consumer-default-profile', 'field': field,
                    'publishMs': publish_ms, 'publishDigestCalls': publish_digest_calls,
                    'interrupted': interrupt, 'elapsedMs': round((time.monotonic() - started) * 1000),
                    'scope': 'isolated native file/Node transition, recovery and replay; no installed Apply',
                }, sort_keys=True))

    def test_post_transition_readback_rejects_drift_outside_admission_digest(self):
        def raw(model, capacity):
            return json.dumps({'defaultProfile': {'cliModelId': model},
                               'generalRunnerPool': {'desiredCapacity': capacity}}).encode()
        def digest(data):
            # consumerDigest excludes desired capacity.
            config = json.loads(data)
            config['generalRunnerPool'] = {}
            return hash_bytes(json.dumps(config).encode())
        self.old = raw('old', 2)
        self.new = raw('new', 2)
        self.consumer.write_bytes(self.old)
        self.desired.write_bytes(self.new)
        def execute(argv, env):
            result = self.execute(argv, env)
            if '--input-type=module' in argv:
                return {'digest': digest(Path(argv[-1]).read_bytes())}
            if 'consumer-transition' in argv:
                self.consumer.write_bytes(raw('new', 3))
                return {**result, 'consumerDigest': digest(self.new)}
            return result
        with self.assertRaisesRegex(publication.ConsumerPublicationError,
                                    'CONSUMER_PUBLICATION_TRANSITION_REQUIRES_RECOVERY'):
            self.publish(execute=execute)
        self.assertEqual(self.backup.read_bytes(), self.old)
        self.assertEqual(digest(self.consumer.read_bytes()), digest(self.desired.read_bytes()))
        self.assertNotEqual(self.consumer.read_bytes(), self.desired.read_bytes())

    def test_missing_post_transition_file_requires_original_operation_recovery(self):
        def execute(argv, env):
            result = self.execute(argv, env)
            if 'consumer-transition' in argv:
                self.consumer.unlink()
            return result
        with self.assertRaisesRegex(publication.ConsumerPublicationError,
                                    'CONSUMER_PUBLICATION_TRANSITION_REQUIRES_RECOVERY'):
            self.publish(execute=execute)
        self.assertEqual(self.backup.read_bytes(), self.old)

    def test_failed_precheck_preserves_actual_config_and_does_not_create_backup(self):
        self.fail_check = True
        with self.assertRaises(publication.ConsumerPublicationError):
            self.publish()
        self.assertEqual(self.consumer.read_bytes(), self.old)
        self.assertFalse(self.backup.exists())
        self.assertFalse(any('consumer-transition' in call for call in self.calls))

    def test_same_consumer_digest_does_not_require_pending_manual_outcomes(self):
        self.fail_check = True
        self.desired.write_bytes(self.old)
        self.assertEqual(self.publish()['status'], 'UNCHANGED')
        self.assertFalse(any('consumer-transition-check' in call or 'consumer-transition' in call for call in self.calls))
        self.assertFalse(self.backup.exists())
        self.assertEqual(self.consumer.read_bytes(), self.old)

    def test_semantic_noop_with_different_json_bytes_preserves_original_binding(self):
        self.desired.write_bytes(b'{"accepted": "old"}\n')
        self.fail_check = True
        original_execute = self.execute

        def semantic_execute(argv, env):
            value = original_execute(argv, env)
            if '--input-type=module' in argv:
                normalized = json.dumps(json.loads(Path(argv[-1]).read_bytes()), sort_keys=True).encode()
                return {'digest': hash_bytes(normalized)}
            return value

        self.assertEqual(self.publish(execute=semantic_execute)['status'], 'UNCHANGED')
        self.assertEqual(self.consumer.read_bytes(), self.old)
        self.assertFalse(self.backup.exists())

    def test_same_digest_capacity_change_requires_current_operation_without_rebinding(self):
        self.consumer.write_bytes(b'{"generalRunnerPool":{"desiredCapacity":2}}')
        self.desired.write_bytes(b'{"generalRunnerPool":{"desiredCapacity":1}}')
        digest = hash_bytes(b'{"generalRunnerPool":{}}')
        gate_path = self.claims / 'admission-v1.json'
        self.gate.update(phase='open', consumerDigest=digest)
        gate_path.write_text(json.dumps(self.gate))

        def capacity_independent_digest(argv, env):
            self.assertIn('--input-type=module', argv)
            self.execute(argv, env)
            return {'digest': digest}

        with self.assertRaisesRegex(publication.ConsumerPublicationError,
                                    '^CONSUMER_PUBLICATION_CAPACITY_OPERATION_UNPROVEN$'):
            self.publish(execute=capacity_independent_digest)
        self.assertEqual(json.loads(self.consumer.read_bytes())['generalRunnerPool']['desiredCapacity'], 2)

        self.gate['phase'] = 'applying'
        gate_bytes = json.dumps(self.gate)
        gate_path.write_text(gate_bytes)
        self.assertEqual(self.publish(execute=capacity_independent_digest), {
            'status': 'PUBLISHED', 'operationId': OP, 'target': REVISION, 'consumerDigest': digest})
        self.assertEqual(self.consumer.read_bytes(), self.desired.read_bytes())
        self.assertEqual(gate_path.read_text(), gate_bytes)
        self.assertFalse(self.backup.exists())
        self.assertEqual(self.publish(execute=capacity_independent_digest)['status'], 'UNCHANGED')

    def test_failed_transition_keeps_known_config_and_original_backup_for_exact_recovery(self):
        self.fail_transition = True
        with self.assertRaisesRegex(publication.ConsumerPublicationError,
                                    '^CONSUMER_PUBLICATION_TRANSITION_REQUIRES_RECOVERY$') as caught:
            self.publish()
        self.assertEqual(caught.exception.controller_diagnostic, {
            'action': 'consumer-transition', 'failure': 'nonzero_exit',
            'exit_code': 1, 'code': 'ADMISSION_NOT_DRAINED'})
        self.assertEqual(self.consumer.read_bytes(), self.new)
        self.assertEqual(self.backup.read_bytes(), self.old)
        self.fail_transition = False
        self.calls.clear()
        self.assertEqual(self.publish()['status'], 'PUBLISHED')
        self.assertFalse(any('consumer-transition-check' in call for call in self.calls))

    def test_serial_snapshot_is_frozen_at_original_receipt_target_and_never_overwritten(self):
        (self.config / 'serial-pool-compat-v1.json').write_text(json.dumps({
            'target': {'consumerDigest': hash_bytes(self.old)}}))
        self.publish()
        snapshot = self.config / 'serial-pool-target-consumer-v1.json'
        self.assertEqual(snapshot.read_bytes(), self.old)
        before = snapshot.stat().st_ino
        self.publish()
        self.assertEqual(snapshot.stat().st_ino, before)
        snapshot.write_bytes(b'{"tampered":true}')
        with self.assertRaisesRegex(publication.ConsumerPublicationError,
                                    '^CONSUMER_PUBLICATION_SERIAL_TARGET_CHANGED$'):
            self.publish()

    def test_symlinks_hardlinks_and_unprotected_parents_are_rejected_before_execution(self):
        for kind in ('symlink', 'hardlink', 'writable-parent'):
            with self.subTest(kind=kind):
                if kind == 'symlink':
                    self.desired.unlink(); self.desired.symlink_to(self.consumer)
                elif kind == 'hardlink':
                    self.desired.unlink(); os.link(self.consumer, self.desired)
                else:
                    self.desired.unlink(); self.desired.write_bytes(self.new)
                    self.config.chmod(0o777)
                with self.assertRaises(publication.ConsumerPublicationError):
                    self.publish()
                self.assertEqual(self.calls, [])
        self.config.chmod(0o755)

    def test_arbitrary_desired_path_and_wrong_source_revision_rejected(self):
        with self.assertRaisesRegex(publication.ConsumerPublicationError,
                                    '^CONSUMER_PUBLICATION_DESIRED_PATH_INVALID$'):
            self.publish(desired=self.root / 'outside.json')
        (self.source / '.relay-source.json').write_text(json.dumps({'revision': 'b' * 40}))
        with self.assertRaisesRegex(publication.ConsumerPublicationError,
                                    '^CONSUMER_PUBLICATION_SOURCE_MISMATCH$'):
            self.publish()


if __name__ == '__main__':
    unittest.main()
