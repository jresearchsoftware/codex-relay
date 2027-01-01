"""Execute the public CLI with a recorded backend; no target or credentials used."""
import copy
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'deploy'))
import config


def git(root, *args):
    return subprocess.check_output(['git', '-C', str(root), *args], text=True).strip()


def commit(root):
    git(root, 'init', '--quiet', '--template=', '--initial-branch=main')
    git(root, 'add', '.')
    git(root, '-c', 'user.name=fixture', '-c', 'user.email=fixture@example.invalid', 'commit', '--quiet', '-m', 'fixture')
    return git(root, 'rev-parse', 'HEAD')


def legacy_runner(value):
    return value['environment'].setdefault('runner', {'user':'legacy-production','name':'legacy-production','scope':'organization','group':'legacy-production','labels':['legacy']})


class ConfigurationTests(unittest.TestCase):
    def test_host_apply_lock_cannot_overlap_foreign_protected_paths(self):
        c = json.loads((ROOT / 'deploy/example.json').read_text())
        lock = '/var/lib/' + c['environment']['namespace'] + '-deployment.lock'
        for path in [lock, '/var/lib', lock + '/foreign']:
            for field in ['ownershipRoot', 'protectedPaths']:
                invalid = copy.deepcopy(c)
                invalid['environment']['ingress'][field] = [path] if field == 'protectedPaths' else path
                with self.subTest(path=path, field=field), self.assertRaises(config.InvalidConfig):
                    config.validate(invalid, ROOT)

    def test_installed_local_apply_is_explicit_self_consumer_main_only(self):
        c = json.loads((ROOT / 'deploy/example.json').read_text())
        legacy = config.compile_inputs(c)
        self.assertEqual(legacy['relay_local_apply_source'], 'checkout')
        self.assertEqual(legacy['relay_consumer_deployment_config_relative'], c['environment']['localApply']['configPath'])
        c['source'] = {'repository': 'https://github.com/' + c['consumer']['repository'] + '.git', 'revision': 'main'}
        c['environment']['localApply'] = {'source': 'installed'}
        config.validate(c, ROOT)
        compiled = config.compile_inputs(c)
        self.assertEqual(compiled['relay_local_apply_source'], 'installed')
        self.assertEqual(compiled['relay_consumer_deployment_config_relative'], '')
        for mutate in [
            lambda v: v['environment']['localApply'].update(configPath='deploy/relay.json'),
            lambda v: v['environment']['localApply'].update(source='checkout'),
            lambda v: v['source'].update(repository='https://github.com/foreign/relay.git'),
            lambda v: v['source'].update(revision='a' * 40),
            lambda v: v['consumer'].update(baseBranch='candidate'),
        ]:
            invalid = copy.deepcopy(c)
            mutate(invalid)
            with self.assertRaises(config.InvalidConfig):
                config.validate(invalid, ROOT)

    def test_managed_general_runner_group_is_independent_of_production(self):
        c = config.load(ROOT / 'deploy/example.json', ROOT)
        legacy_runner(c)['group'] = 'consumer-production'
        c['environment']['generalRunner']['group'] = 'consumer-general'
        config.validate(c, ROOT)
        values = config.compile_inputs(c)
        self.assertEqual(values['relay_legacy_production_runner']['group'], 'consumer-production')
        self.assertEqual(values['relay_general_runner_registration_group'], 'consumer-general')
        self.assertEqual(values['relay_general_runner_pool']['group'], 'consumer-general')
        self.assertEqual(len(values['relay_general_runner_pool']['members']), 32)

    def test_general_runner_scope_and_group_reject_ambiguous_or_shared_inputs(self):
        c = json.loads((ROOT / 'deploy/example.json').read_text())
        production_group = legacy_runner(c)['group']
        for extra in [
            {'scope': 'enterprise'}, {'scope': 'repository'},
            {'scope': 'repository', 'group': ''}, {'scope': 'repository', 'group': 'unused'},
            {'scope': 'organization', 'group': ''}, {'scope': 'organization', 'group': "group'command"},
            {'scope': 'organization', 'group': production_group},
            {'scope': 'organization', 'group': production_group.upper()},
        ]:
            with self.subTest(extra=extra):
                current = copy.deepcopy(c)
                current['environment']['generalRunner'].update(extra)
                with self.assertRaises(config.InvalidConfig):
                    config.validate(current, ROOT)

    def test_credential_source_references_survive_without_obsolete_tls_outputs(self):
        c = config.load(ROOT / 'deploy/example.json', ROOT)
        for role, field, source in [('reviewer', 'sourceKeyFile', '/root/reviewer.pem'),
                                    ('writer', 'sourceKeyFile', '/root/writer.pem'),
                                    ('codex', 'sourceTokenFile', '/root/codex-token')]:
            c['environment'][role + 'Credential'] = {field: source}
        config.validate(c, ROOT)
        values = config.compile_inputs(c)
        self.assertEqual(values['relay_reviewer_credential_source_file'], '/root/reviewer.pem')
        self.assertEqual(values['relay_writer_credential_source_file'], '/root/writer.pem')
        self.assertEqual(values['relay_codex_credential_source_file'], '/root/codex-token')
        self.assertNotIn('relay_tls_allow_legacy_lineage', values)
        self.assertNotIn('relay_reviewer_service_name', values)

    def test_ambiguous_bootstrap_configuration_is_rejected(self):
        c = json.loads((ROOT / 'deploy/example.json').read_text())
        c['environment']['tls'] = {'acme': {'email': 'owner@example.invalid',
            'challenge': 'webroot', 'webroot': '/srv/shared/web-root'}}
        c['environment']['ingress']['publicAddresses'] = ['198.51.100.20']
        for mutate in [lambda e: e['ingress'].update(publicAddresses=['ssh.example.invalid']),
                       lambda e: e['ingress'].update(publicAddresses=['198.51.100.20'] * 2),
                       lambda e: e['tls']['acme'].update(challenge='standalone'),
                       lambda e: e['tls']['acme'].update(webroot='/srv/foreign/web-root'),
                       lambda e: e['tls']['acme'].update(email='owner@example.invalid;command'),
                       lambda e: e['tls'].update(source={'certificateFile': '/etc/a.pem', 'privateKeyFile': '/etc/b.pem'}),
                       lambda e: e.update(reviewerCredential={'sourceKeyFile': '../private.pem'}),
                       lambda e: e.update(writerCredential={'sourceKeyFile': '../private.pem'}),
                       lambda e: e.update(writerCredential={'sourceKeyFile': '/root/key.pem', 'mode': '0644'}),
                       lambda e: e.update(codexCredential={'sourceTokenFile': '../token'}),
                       lambda e: e.update(codexCredential={'sourceTokenFile': '/root/token', 'value': 'secret'}),
                       lambda e: e['tls'].update(source={'certificateFile': '/etc/a.pem', 'privateKeyFile': '/etc/a.pem'})]:
            changed = copy.deepcopy(c)
            mutate(changed['environment'])
            with self.subTest(environment=changed['environment']), self.assertRaises(config.InvalidConfig):
                config.validate(changed, ROOT)



    def test_alternate_consumer_passes_the_actual_codex_runtime_contract(self):
        import yaml
        from ansible.parsing.dataloader import DataLoader
        from ansible.template import Templar
        from jinja2 import Environment, StrictUndefined
        c = json.loads((ROOT / 'deploy/example.json').read_text())
        c['environment'].update(namespace='canary-relay', serviceUser='canary-service',
            reviewerUser='canary-reviewer', codexWorkGroup='canary-work')
        legacy_runner(c)['user'] = 'canary-runner'
        c['environment']['generalRunner']['user'] = 'canary-general'
        c['consumer']['runtimeUser'] = 'canary-codex'
        c['consumer']['paths'] = {k: v.replace('codex-relay', 'canary-relay') for k, v in c['consumer']['paths'].items()}
        config.validate(c, ROOT)
        backend = ROOT / 'deploy/ansible'
        values = {**yaml.safe_load((backend / 'group_vars/all.yml').read_text()), **config.compile_inputs(c)}
        templar = Templar(loader=DataLoader(), variables=values)
        keys = ['relay_codex_cli_version', 'relay_codex_installer_url', 'relay_codex_user', 'relay_codex_group',
                'relay_install_root', 'relay_codex_binary_path',
                'relay_codex_package_home', 'relay_codex_package_install_dir',
                'relay_codex_access_token_file', 'relay_config_root', 'relay_codex_work_group']
        resolved = {k: templar.template(values[k]) for k in keys}
        contract = yaml.safe_load((backend / 'roles/relay_codex_runtime/tasks/main.yml').read_text())[0]
        environment = Environment(undefined=StrictUndefined)
        for expression in contract['ansible.builtin.assert']['that']:
            self.assertTrue(environment.compile_expression(expression)(**resolved), expression)

    def test_example_is_valid_and_compiles_consumer_properties(self):
        c = config.load(ROOT / 'deploy/example.json', ROOT)
        result = config.compile_inputs(c)
        self.assertEqual(result['relay_github_repository'], c['consumer']['repository'])
        self.assertNotIn('runner', c['environment'])
        self.assertNotIn('relay_production_runner_user', result)
        self.assertNotIn('relay_runner_name', result)
        self.assertNotIn('relay_docker_nginx_manage', result)

    def test_rejects_unknown_backend_inputs_credential_material_and_shared_identities(self):
        c = json.loads((ROOT / 'deploy/example.json').read_text())
        for mutate in [lambda v: v.update(ansible_playbook='caller.yml'),
                       lambda v: legacy_runner(v).update(user=v['environment']['reviewerUser']),
                       lambda v: v['environment']['ingress'].update(ownershipRoot='/opt'),
                       lambda v: v['target'].update(host='host; command'),
                       lambda v: v['source'].update(revision='--upload-pack=command')]:
            changed = copy.deepcopy(c)
            mutate(changed)
            with self.assertRaises(config.InvalidConfig):
                config.validate(changed, ROOT)

    def test_ambiguous_json_and_template_execution_are_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'config.json'
            for value in ['{"schemaVersion":1,"schemaVersion":2}', '{"input":"{{ lookup(\"pipe\",\"command\") }}"}']:
                path.write_text(value)
                with self.assertRaises(ValueError):
                    config.load(path, ROOT)


@unittest.skipUnless(sys.platform == 'linux', 'Linux product entrypoint')
class EntrypointTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory(prefix='relay-native-cli-')
        cls.base = Path(cls.temporary.name)
        cls.product = cls.base / 'product'
        cls.product.mkdir()
        for name in ['deploy', 'consumer']:
            shutil.copytree(ROOT / name, cls.product / name,
                            ignore=shutil.ignore_patterns('__pycache__', 'target', '.pytest_cache'))
        shutil.copyfile(ROOT / '.gitignore', cls.product / '.gitignore')
        cls.capture = cls.base / 'target-calls.json'
        cls.state = cls.base / 'target-state.json'
        # Only the target transport and identity qualification are external
        # mocks. Parsing, source verification, phase routing and Native proof
        # acceptance run the actual current frontend/engine.
        runtime = cls.product / 'deploy/native_installation.py'
        runtime.write_text(runtime.read_text() + "\n" + textwrap.dedent(f"""
            from types import SimpleNamespace
            def qualify_identity(*args, **kwargs): pass
            def run_target(target, key, argv, **kwargs):
                state = json.loads(Path({str(cls.state)!r}).read_text())
                capture = Path({str(cls.capture)!r})
                calls = json.loads(capture.read_text()) if capture.exists() else []
                calls.append(argv);capture.write_text(json.dumps(calls))
                value = (state.get('proof', {{'status':'NATIVE_RUNTIME_VERIFIED','revision':state['revision']}})
                         if argv[0].endswith('/relay-native-maintenance') else state)
                return SimpleNamespace(returncode=0,stdout=json.dumps(value),stderr='')
            """))
        lifecycle = cls.product / 'deploy/lifecycle.py'
        lifecycle.write_text(lifecycle.read_text() + '\n# Fixture confines causal evidence to its caller capture.\ndef report_failure(*args, **kwargs): return None\n')
        cls.revision = commit(cls.product)
        cls.config = cls.base / 'relay.json'
        cls.config.write_bytes((ROOT / 'deploy/example.json').read_bytes())

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    def setUp(self):
        self.capture.unlink(missing_ok=True)
        self.state.write_text(json.dumps({'revision': self.revision, 'operationPending': False}))

    def invoke(self, *args):
        return subprocess.run([sys.executable, str(self.product / 'deploy/relay-deploy.py'),
            '--config', str(self.config), '--log-root', str(self.base / 'logs'), *args],
            env={'PATH': os.environ['PATH'], 'HOME': str(self.base), 'TMPDIR': str(self.base),
                 'LANG': 'C.UTF-8', 'PYTHONDONTWRITEBYTECODE': '1'}, capture_output=True, text=True)

    def test_validate_checks_actual_source_without_a_target_operation(self):
        result = self.invoke('--phase', 'validate', '--resolved-revision', self.revision)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('RELAY_DEPLOYMENT_CONFIG=PASS;runtime=native', result.stdout)
        self.assertFalse(self.capture.exists())

    def test_mismatched_or_dirty_source_fails_before_target_read_or_mutation(self):
        result = self.invoke('--phase', 'validate', '--resolved-revision', 'f' * 40)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.capture.exists())
        changed = self.product / 'unreviewed.txt'
        changed.write_text('unreviewed source')
        try:
            result = self.invoke('--phase', 'diagnose')
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(self.capture.exists())
        finally:
            changed.unlink()

    def test_inventory_and_diagnose_use_only_the_read_only_target_program(self):
        for phase in ['inventory', 'diagnose']:
            result = self.invoke('--phase', phase, '--resolved-revision', self.revision)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('RELAY_NATIVE_INVENTORY=', result.stdout)
            calls = json.loads(self.capture.read_text())
            self.assertTrue(all(call[:3] == ['/usr/bin/python3', '-I', '-c'] for call in calls))
            self.assertFalse(any('ansible-playbook' in call for call in calls))

    def test_post_check_needs_exact_installed_source_and_actual_native_proof(self):
        for phase in ['check', 'post-check']:
            result = self.invoke('--phase', phase, '--resolved-revision', self.revision)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('RELAY_DEPLOYMENT_RESULT=PASS;phase=' + phase, result.stdout)
            for change in [{'revision': 'f' * 40}, {'proof': {'status':'NATIVE_RUNTIME_VERIFIED','revision':'f'*40}},
                           {'proof': {'status':'OPEN','revision':self.revision}}]:
                self.state.write_text(json.dumps({'revision': self.revision, **change}))
                failed = self.invoke('--phase', phase, '--resolved-revision', self.revision)
                self.assertNotEqual(failed.returncode, 0)
                self.assertNotIn('RELAY_DEPLOYMENT_RESULT=PASS;', failed.stdout)
            self.state.write_text(json.dumps({'revision': self.revision}))

    def test_phase_authorization_fails_before_any_target_operation(self):
        for phase in ['bootstrap', 'upgrade', 'workflow-project', 'owner-lifecycle-bootstrap']:
            result = self.invoke('--phase', phase, '--resolved-revision', self.revision)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(self.capture.exists())

    def test_retired_control_and_tls_actions_cannot_enter_native_execution(self):
        for phase in ['stop', 'resume', 'tls-issue', 'reviewer-credentials', 'recovery']:
            result = self.invoke('--phase', phase)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('Invalid or retired deployment arguments', result.stderr)
            self.assertFalse(self.capture.exists())


if __name__ == '__main__':
    unittest.main()
