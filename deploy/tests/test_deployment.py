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
        import yaml
        from ansible.parsing.dataloader import DataLoader
        from ansible.template import Templar
        c = json.loads((ROOT / 'deploy/example.json').read_text())
        c['environment']['runner']['group'] = 'consumer-production'
        backend = ROOT / 'deploy/ansible'
        defaults = yaml.safe_load((backend / 'group_vars/all.yml').read_text())
        general = yaml.safe_load((backend / 'vars/general-runner.yml').read_text())
        reconciliation = yaml.safe_load((backend / 'tasks/production-general-runner.yml').read_text())[1]
        for extra in [{'scope': 'organization', 'group': 'consumer-general'}]:
            with self.subTest(extra=extra):
                current = copy.deepcopy(c)
                current['environment']['generalRunner'].update(extra)
                config.validate(current, ROOT)
                compiled = config.compile_inputs(current)
                self.assertEqual(compiled['relay_runner_registration_scope'], 'organization')
                self.assertEqual(compiled['relay_runner_registration_group'], c['environment']['runner']['group'])
                self.assertEqual(compiled['relay_production_runner_registration_group'], c['environment']['runner']['group'])
                scope, group = extra['scope'], extra['group']
                self.assertEqual(compiled['relay_general_runner_registration_scope'], scope)
                self.assertEqual(compiled['relay_general_runner_registration_group'], group)
                # Both ordinary apply's scoped include and the public enable
                # phase must resolve the same consumer inputs, never inherit
                # the production runner's group when reconciling general.
                apply_values = {**defaults, **compiled, 'relay_general_instance': general}
                apply_templar = Templar(loader=DataLoader(), variables=apply_values)
                enable_templar = Templar(loader=DataLoader(), variables={**defaults, **compiled, **general})
                for key, expected in [('relay_runner_registration_scope', scope),
                                      ('relay_runner_registration_group', group)]:
                    self.assertEqual(apply_templar.template(reconciliation['vars'][key]), expected)
                    self.assertEqual(enable_templar.template(general[key]), expected)

    def test_general_runner_scope_and_group_reject_ambiguous_or_shared_inputs(self):
        c = json.loads((ROOT / 'deploy/example.json').read_text())
        production_group = c['environment']['runner']['group']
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

    def test_tls_sources_and_public_identity_compile_without_ssh_fallback(self):
        c = json.loads((ROOT / 'deploy/example.json').read_text())
        original = config.compile_inputs(c)
        self.assertTrue(original['relay_tls_allow_legacy_lineage'])
        self.assertEqual(original['relay_tls_public_addresses'], [])
        self.assertEqual(original['relay_tls_acme_admitted_ip'], '')
        c['environment']['tls'] = {'source': {
            'certificateFile': '/etc/owner-tls/fullchain.pem',
            'privateKeyFile': '/etc/owner-tls/private.pem'}}
        c['environment']['reviewerCredential'] = {'sourceKeyFile': '/root/owner-reviewer.pem'}
        c['environment']['writerCredential'] = {'sourceKeyFile': '/root/owner-writer.pem'}
        c['environment']['codexCredential'] = {'sourceTokenFile': '/root/owner-codex-token'}
        config.validate(c, ROOT)
        v = config.compile_inputs(c)
        self.assertFalse(v['relay_tls_allow_legacy_lineage'])
        self.assertEqual(v['relay_nginx_server_certificate_file'], '/etc/owner-tls/fullchain.pem')
        self.assertEqual(v['relay_reviewer_credential_source_file'], '/root/owner-reviewer.pem')
        self.assertEqual(v['relay_writer_credential_source_file'], '/root/owner-writer.pem')
        self.assertEqual(v['relay_codex_credential_source_file'], '/root/owner-codex-token')
        c['environment']['tls'] = {'acme': {'email': 'owner@example.invalid',
            'challenge': 'webroot', 'webroot': '/srv/shared/web-root'}}
        c['environment']['ingress']['publicAddresses'] = ['198.51.100.20', '2001:db8::20']
        config.validate(c, ROOT)
        v = config.compile_inputs(c)
        self.assertEqual(v['relay_tls_public_addresses'], ['198.51.100.20', '2001:db8::20'])
        self.assertNotIn(c['target']['host'], v['relay_tls_public_addresses'])
        self.assertTrue(v['relay_tls_acme_configured'])
        self.assertTrue(v['relay_nginx_server_certificate_file'].endswith('/certs/server-fullchain.pem'))

    def test_ambiguous_bootstrap_configuration_is_rejected(self):
        c = json.loads((ROOT / 'deploy/example.json').read_text())
        c['environment']['tls'] = {'acme': {'email': 'owner@example.invalid',
            'challenge': 'webroot', 'webroot': '/srv/shared/web-root'}}
        c['environment']['ingress']['publicAddresses'] = ['198.51.100.20']
        for mutate in [lambda e: e['ingress'].pop('publicAddresses'),
                       lambda e: e['ingress'].update(publicAddresses=['ssh.example.invalid']),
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

    def test_compiler_preserves_omitted_and_explicit_effort_for_runtime_resolution(self):
        for effort in [None, 'max', 'high', 'ultra']:
            c = json.loads((ROOT / 'deploy/example.json').read_text())
            if effort is not None:
                c['consumer']['defaultProfile']['effort'] = effort
            config.validate(c, ROOT)
            values = config.compile_inputs(c)
            if effort is None:
                self.assertNotIn('relay_default_effort', values)
            else:
                self.assertEqual(values['relay_default_effort'], effort)

    def test_compiler_renders_omitted_and_explicit_speed_in_consumer_profile(self):
        from source_stage import render_consumer

        c = json.loads((ROOT / 'deploy/example.json').read_text())
        profile = c['consumer']['defaultProfile']
        profile['cliModelId'] = 'gpt-6.2-sol'
        for effort in [None, 'medium']:
            if effort is not None:
                profile['effort'] = effort
            for speed in [None, 'standard', 'fast', 'standard']:
                with self.subTest(effort=effort, speed=speed):
                    if speed is None:
                        profile.pop('speed', None)
                    else:
                        profile['speed'] = speed
                    config.validate(c, ROOT)
                    values = config.compile_inputs(c)
                    if speed is None:
                        self.assertNotIn('relay_default_speed', values)
                    else:
                        self.assertEqual(values['relay_default_speed'], speed)
                    self.assertEqual(json.loads(render_consumer(ROOT, values))['defaultProfile'], profile)
        profile['speed'] = 'ultrafast'
        with self.assertRaises(config.InvalidConfig):
            config.validate(c, ROOT)

    def test_alternate_consumer_passes_the_actual_codex_runtime_contract(self):
        import yaml
        from ansible.parsing.dataloader import DataLoader
        from ansible.template import Templar
        from jinja2 import Environment, StrictUndefined
        c = json.loads((ROOT / 'deploy/example.json').read_text())
        c['environment'].update(namespace='canary-relay', serviceUser='canary-service',
            reviewerUser='canary-reviewer', codexWorkGroup='canary-work')
        c['environment']['runner']['user'] = 'canary-runner'
        c['environment']['generalRunner']['user'] = 'canary-general'
        c['consumer']['runtimeUser'] = 'canary-codex'
        c['consumer']['paths'] = {k: v.replace('codex-relay', 'canary-relay') for k, v in c['consumer']['paths'].items()}
        config.validate(c, ROOT)
        backend = ROOT / 'deploy/ansible'
        values = {**yaml.safe_load((backend / 'group_vars/all.yml').read_text()), **config.compile_inputs(c)}
        templar = Templar(loader=DataLoader(), variables=values)
        keys = ['relay_codex_cli_version', 'relay_codex_installer_url', 'relay_codex_user', 'relay_codex_group',
                'relay_codex_launcher_path', 'relay_install_root', 'relay_codex_binary_path',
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
        self.assertEqual(result['relay_production_runner_user'], c['environment']['runner']['user'])
        self.assertNotEqual(result['relay_production_runner_user'], result['relay_general_runner_user'])
        self.assertFalse(result['relay_docker_nginx_manage'])

    def test_rejects_unknown_backend_inputs_credential_material_and_shared_identities(self):
        c = json.loads((ROOT / 'deploy/example.json').read_text())
        for mutate in [lambda v: v.update(ansible_playbook='caller.yml'),
                       lambda v: v['environment']['runner'].update(user=v['environment']['reviewerUser']),
                       lambda v: v['environment']['compatibilityLinks'].update({'../escape':'controller'}),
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
        cls.temporary = tempfile.TemporaryDirectory(prefix='relay-deploy-test-')
        cls.base = Path(cls.temporary.name)
        cls.product = cls.base / 'product'
        cls.product.mkdir()
        shutil.copyfile(ROOT / '.gitignore', cls.product / '.gitignore')
        for name in ['deploy', 'consumer', 'controller', 'runtime', 'contracts', 'reviewer']:
            shutil.copytree(ROOT / name, cls.product / name,
                            ignore=shutil.ignore_patterns('__pycache__', 'target', '.pytest_cache'))
        (cls.product / 'deploy/managed_pool_transport.py').write_text(
            'def preflight_pool(*args, **kwargs): return "MANAGED_POOL_PREFLIGHT=PASS"\n'
            'def reconcile_pool(*args, **kwargs): return \'MANAGED_POOL_RESULT={"capacity":1}\'\n'
            'def maintain_pool(target, key, config, operation, action, guard, **options):\n'
            '    return dict.fromkeys(["paused", "stopped", "preserved", "ready", "busy"], [])\n')
        # This fixture records every target command through its Ansible stub.
        # Running the suite as root on Debian must not select the real local
        # target adapter (or inspect/mutate the test runner's host).
        transport = cls.product / 'deploy/ansible_transport.py'
        transport.write_text(transport.read_text()
            + '\n\ndef native_local_eligible(target, *, local=False):\n    return False\n')
        cls.revision = commit(cls.product)
        cls.consumer = cls.base / 'consumer'
        cls.consumer.mkdir()
        c = json.loads((ROOT / 'deploy/example.json').read_text())
        cls.key = cls.base / 'key-reference'
        cls.key.write_text('fixture-only-not-a-key')
        c['target']['identityFile'] = str(cls.key)
        c['environment']['ingress']['publicAddresses'] = ['198.51.100.20', '2001:db8::20']
        c['environment']['tls'] = {'acme': {'email': 'owner@example.invalid',
            'challenge': 'webroot', 'webroot': '/srv/shared/web-root'}}
        c['environment']['reviewerCredential'] = {'sourceKeyFile': '/root/reviewer-input.pem'}
        c['environment']['writerCredential'] = {'sourceKeyFile': '/root/writer-input.pem'}
        c['environment']['codexCredential'] = {'sourceTokenFile': '/root/codex-input-token'}
        cls.config = cls.consumer / 'relay.json'
        cls.config.write_text(json.dumps(c))
        from workflow_projection import project
        project(c, cls.revision, cls.product, cls.consumer)
        cls.consumer_revision = commit(cls.consumer)
        cls.bin = cls.base / 'bin'
        cls.bin.mkdir()
        cls.capture = cls.base / 'capture.json'
        cls.calls = cls.base / 'ssh-calls'
        stubs = {
            'ssh-keygen': '''import sys
if '-F' in sys.argv: print('fixture-known-host')
else: print('256 SHA256:' + ('B' if sys.argv[-1]=='-' else 'A')*43 + ' fixture')
''',
            'ssh': f'''import sys
import json
from pathlib import Path
Path({str(cls.calls)!r}).write_text("strict-preflight")
if 'DEPLOYMENT_LOCK_READY' in sys.argv[-1]:
    print('DEPLOYMENT_LOCK_READY', flush=True)
    sys.stdin.read()
elif '--hold' in sys.argv[-1]:
    print('BOOTSTRAP_GUARD_READY', flush=True)
    sys.stdin.read()
    if Path({str(cls.base / 'guard-fail')!r}).exists(): sys.exit(1)
elif sys.argv[-1].startswith('/usr/bin/systemctl show '):
    print('inactive')
elif sys.argv[-1].startswith('/usr/bin/test -e ') and sys.argv[-1].endswith('/reviewer-maintenance.json'):
    sys.exit(1)
elif '/relay-admission' in sys.argv[-1]:
    with Path({str(cls.base / 'admission-calls')!r}).open('a') as stream:
        stream.write(sys.argv[-1]+'\\n')
    if ' drain ' in sys.argv[-1] and Path({str(cls.base / 'drain-fail')!r}).exists(): sys.exit(1)
    print(json.dumps({{'phase':'recovery-required','active':[],'unknown':[]}}))
''',
            'relay-test-target': f'''import json, os, shlex, subprocess, sys, time
from pathlib import Path
a=sys.argv; task=json.loads(Path(a[a.index('-i')+1]).with_name('request.json').read_text())
command=task['argv']; base=Path({str(cls.base)!r}); output=''; errors=''; rc=0
# Lifecycle progress wraps the SAME admission argv in the private request. The
# live wrapper/SSH behavior has separate unprivileged transport qualification.
if (len(command) in (6, 7) and Path(command[4]).name.startswith('relay-ansible-progress-')
        and 'ADMISSION_DRAIN_PROGRESS' in command[5]):
    task=json.loads(task['input']); command=task['argv']
if 'RELAY_TARGET_IDENTITY=PASS' in shlex.join(command):
    output='RELAY_TARGET_IDENTITY=PASS\\n'
elif 'parent_start' in shlex.join(command):
    directory=base/Path(command[-1]).name; directory.mkdir(mode=0o700)
    value=json.loads(task['input'])
    child=subprocess.Popen([str(base/'bin/ssh'), shlex.join(value['argv'])], stdin=subprocess.PIPE,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if child.stdout.readline().strip()!=value['ready']: rc=1
    else:
        (directory/'ready').touch()
        while not (directory/'release').exists() and child.poll() is None: time.sleep(.01)
    child.stdin.close(); rc=child.wait()
    for name in ['release','ready']: (directory/name).unlink(missing_ok=True)
    directory.rmdir(); output='ANSIBLE_GUARD_RELEASED\\n'
elif 'directory.lstat' in shlex.join(command):
    directory=base/Path(command[-2]).name
    if command[-1]=='release' and directory.exists(): (directory/'release').touch()
    output=('READY' if (directory/'ready').exists() else 'WAIT')+'\\n'
else:
    result=subprocess.run([str(base/'bin/ssh'), shlex.join(command)], input=task['input'], text=True,capture_output=True)
    rc,output,errors=result.returncode,result.stdout,result.stderr
Path(a[a.index('-i')+1]).with_name('result.json').write_text(json.dumps({{'rc':rc,'stdout':output,'stderr':errors}}))
sys.exit(0 if rc==0 else 2)
''',
            'ansible-playbook': f'''import json,sys
from pathlib import Path
a=sys.argv; inventory=json.loads(Path(a[a.index('-i')+1]).read_text())
hosts=inventory['all']['children']['relay']['hosts']; assert list(hosts)==['192.0.2.10']
v=hosts['192.0.2.10']; head=v['relay_source_identity']['revision']; consumer=v['relay_consumer_revision']
assert '--extra-vars' not in a # config permits scoped second-runner overrides
v['_test_playbook']=Path(a[a.index('-i')+2]).name
v['_test_check_mode']='--check' in a
Path({str(cls.capture)!r}).write_text(json.dumps(v))
print('192.0.2.10 : ok=1 changed=0 unreachable=0 failed=0')
print('PRODUCTION_APPLY_VALIDATED='+head)
print('PRODUCTION_CHECK_VALIDATED='+head+';state=stable-no-op;recovery=none')
print('RELAY_INSTALLED_REVISION='+head+';consumer='+consumer+';previous=none')
if v.get('relay_upgrade_lifecycle_managed'): print('RELAY_UPGRADE_ACTIVATION_VALIDATED='+head)
print('TLS_BOOTSTRAP_CHECK=PASS;head='+head)
print('TLS_BOOTSTRAP_RESULT=PASS;phase='+v['relay_tls_phase']+';head='+head)
print('REVIEWER_CREDENTIAL_STAGE=PASS;head='+head)
print('WRITER_CREDENTIAL_STAGE=PASS;head='+head)
print('CODEX_CREDENTIAL_STAGE=PASS;head='+head)
if a[a.index('-i')+2].endswith('relay-production-bootstrap-disposition.yml'):
    print('PRODUCTION_BOOTSTRAP_DISPOSITION_PASS='+head)
''',
        }
        for name, source in stubs.items():
            path = cls.bin / name
            path.write_text('#!/usr/bin/python3\n' + source)
            path.chmod(0o755)

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    def invoke(self, *args):
        self.capture.unlink(missing_ok=True)
        backend = self.bin / 'ansible-playbook'
        original = backend.read_text()
        delegated = self.bin / 'relay-test-backend'
        delegated.write_text(original)
        delegated.chmod(0o755)
        backend.write_text('#!/usr/bin/python3\nimport os,sys\n'
            + 'target=' + repr(str(self.bin / 'relay-test-target')) + '\n'
            + 'backend=' + repr(str(delegated)) + '\n'
            + 'os.execv(target if sys.argv[3].endswith("/operation.json") else backend, [sys.argv[0], *sys.argv[1:]])\n')
        try:
            return subprocess.run([sys.executable, str(self.product / 'deploy/relay-deploy.py'),
                '--config', str(self.config), '--log-root', str(self.base / 'logs'), *args],
                env={**os.environ, 'PATH': str(self.bin) + ':' + os.environ['PATH'],
                 'TMPDIR': str(self.base),
                 'ANSIBLE_CONFIG':'/untrusted/caller.cfg', 'PYTHONDONTWRITEBYTECODE':'1'},
                capture_output=True, text=True)
        finally:
            backend.write_text(original)


    def test_apply_reports_exact_product_and_consumer_without_review_gate(self):
        result = self.invoke('--phase','apply','--requested-revision','main','--resolved-revision',self.revision)
        self.assertEqual(result.returncode, 0, result.stderr)
        for line in ['requested_revision=main', 'resolved_revision='+self.revision,
                     'installed_revision='+self.revision, 'consumer_revision='+self.consumer_revision, 'RELAY_INSTALL_RESULT=PASS']:
            self.assertIn(line, result.stdout)
        values = json.loads(self.capture.read_text())
        self.assertEqual(values['relay_production_operation_target_head'], self.revision)
        self.assertEqual(values['relay_runner_service_state_management'], 'preserve')
        self.assertFalse(values['relay_service_activation_authorized'])
        self.assertFalse(Path(values['relay_source_archive']).exists(), 'temporary transport must be removed')

    def test_explicit_sha_and_normal_post_check_bind_the_same_identity(self):
        result = self.invoke('--phase','post-check','--requested-revision',self.revision)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('installed_revision='+self.revision,result.stdout)

    def test_public_owner_local_connection_keeps_config_binding_without_an_ssh_identity(self):
        key = self.key.read_bytes()
        self.key.unlink()
        try:
            result = self.invoke('--phase', 'apply', '--resolved-revision', self.revision, '--connection', 'local')
            self.assertEqual(result.returncode, 0, result.stderr)
            values = json.loads(self.capture.read_text())
            self.assertEqual(values['ansible_connection'], 'local')
            self.assertNotIn('ansible_ssh_private_key_file', values)
            self.assertEqual(json.loads(values['relay_installed_deployment_config']), config.loads(self.config.read_text(), self.product))
            self.assertFalse(values['relay_service_activation_authorized'])
        finally:
            self.key.write_bytes(key)

    def test_ingress_final_host_guard_failure_cannot_report_success(self):
        marker = self.base / 'guard-fail'
        marker.touch()
        try:
            result = self.invoke('--phase', 'ingress', '--authorize-ingress')
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('host-operation-guard-final-check', result.stderr)
            self.assertNotIn('RELAY_DEPLOYMENT_RESULT=PASS', result.stdout)
        finally:
            marker.unlink()

    def test_bootstrap_phases_are_public_explicit_and_keep_other_lifecycles_off(self):
        for phase, playbook in [('tls-prepare', 'relay-tls-preparation.yml'),
                                ('tls-dry-run', 'relay-tls-preparation.yml'),
                                ('tls-issue', 'relay-tls-preparation.yml'),
                                ('reviewer-credentials', 'relay-reviewer-credentials.yml'),
                                ('writer-credentials', 'relay-writer-credentials.yml'),
                                ('codex-credentials', 'relay-codex-credentials.yml'),
                                ('ingress', 'relay-docker-nginx.yml')]:
            with self.subTest(phase=phase):
                denied = self.invoke('--phase', phase)
                self.assertNotEqual(denied.returncode, 0)
                self.assertFalse(self.capture.exists())
                result = self.invoke('--phase', phase, '--authorize-' + phase)
                self.assertEqual(result.returncode, 0, result.stderr)
                values = json.loads(self.capture.read_text())
                self.assertEqual(values['_test_playbook'], playbook)
                self.assertEqual(values['relay_bootstrap_exact_head'], self.revision)
                self.assertEqual(values['relay_runner_service_state_management'], 'preserve')
                self.assertFalse(values['relay_runner_registration_authorized'])
                self.assertFalse(values['relay_service_activation_authorized'])
                for role in ['reviewer', 'writer', 'codex']:
                    self.assertEqual(values['relay_' + role + '_credentials_authorized'],
                                     phase == role + '-credentials')
                self.assertEqual(values['relay_tls_public_addresses'], ['198.51.100.20', '2001:db8::20'])
                self.assertEqual(values['relay_tls_acme_admitted_ip'], '')
                wrong = self.invoke('--phase', 'check', '--authorize-' + phase)
                self.assertNotEqual(wrong.returncode, 0)
                self.assertFalse(self.capture.exists())

    def bootstrap_fixture(self, module_name, class_name):
        if os.geteuid() != 0 or not shutil.which('openssl'):
            self.skipTest('native root filesystem and OpenSSL required')
        spec = importlib.util.spec_from_file_location('public_' + module_name,
            self.product / 'deploy/ansible/tests' / (module_name + '.py'))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        fixture_type = getattr(module, class_name)
        fixture_type.setUpClass()
        fixture = fixture_type()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        # The real bootstrap guard must see the CLI's exact installed revision.
        current = fixture.root / 'install/current'
        release = current.parent / 'releases' / self.revision
        current.resolve().rename(release)
        current.unlink()
        current.symlink_to(release)
        manifest = release / 'artifact-manifest.json'
        value = json.loads(manifest.read_text())
        value.update(commit=self.revision, installedRevision=self.revision)
        manifest.write_text(json.dumps(value))
        return fixture

    def recovery_backend(self, phase, request, destination, trust_store=None):
        # Only SSH/Ansible transport and remote path mapping are synthetic. The
        # public CLI, Git identities, guard, publication and retry are real.
        backend = self.bin / 'ansible-playbook'
        self.addCleanup(backend.write_text, backend.read_text())
        interrupted = destination.parent / 'fixture-crash-injected'
        helper = 'tls-webroot-bootstrap.py' if phase == 'tls-issue' else 'reviewer-credential-stage.py'
        backend.write_text('#!/usr/bin/python3\n' + textwrap.dedent(f'''\
            import importlib.util, json, os, stat, sys
            from pathlib import Path
            from types import SimpleNamespace
            a = sys.argv
            hosts = json.loads(Path(a[a.index('-i') + 1]).read_text())['all']['children']['relay']['hosts']
            assert list(hosts) == ['192.0.2.10']
            v = hosts['192.0.2.10']
            Path({str(self.capture)!r}).write_text(json.dumps(v))
            head = v['relay_bootstrap_exact_head']
            assert v['relay_production_operation_phase'] == {phase!r}
            assert not v['relay_service_activation_authorized']
            assert not v['relay_runner_registration_authorized']
            assert v['relay_runner_service_state_management'] == 'preserve'
            expected = 'relay-tls-preparation.yml' if {phase!r} == 'tls-issue' else 'relay-' + {phase!r} + '.yml'
            assert Path(a[a.index('-i') + 2]).name == expected
            tools = Path({str(self.product / 'deploy/ansible/tools')!r})
            sys.path.insert(0, str(tools))
            spec = importlib.util.spec_from_file_location('public_bootstrap', tools / {helper!r})
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            request = {request!r}
            destination, interrupted = Path({str(destination)!r}), Path({str(interrupted)!r})
            fsync = os.fsync
            def crash_after_publication(fd):
                fsync(fd)
                if stat.S_ISDIR(os.fstat(fd).st_mode) and destination.exists() and not interrupted.exists():
                    interrupted.touch()
                    os._exit(73)
            os.fsync = crash_after_publication
            if {phase!r} == 'tls-issue':
                assert request['hostname'] == v['relay_tls_acme_hostname']
                request.update(phase=v['relay_tls_phase'], head=head)
                validator = module.validator_module()
                module.validator_module = lambda: SimpleNamespace(validate_sources=lambda *args, **kwargs:
                    validator.validate_sources(*args, **kwargs, trust_store={str(trust_store)!r}))
                module.prepare_ca = lambda _: None
                def no_external_operation(*_):
                    raise AssertionError('validated lineage reuse needs no external operation')
                module.execute = no_external_operation
                result = module.run(request)
                assert result['status'] == 'TLS_EXISTING_CERTIFICATE_REUSED'
                print('TLS_BOOTSTRAP_RESULT=PASS;phase=issue;head=' + head)
            else:
                role = {phase!r}.removesuffix('-credentials')
                assert request['app_id'] == str(v['relay_' + role + '_app_id'])
                assert request['installation_id'] == str(v['relay_' + role + '_app_installation_id'])
                request['exact_head'] = head
                result = module.stage(SimpleNamespace(**request))
                assert result['status'] == role.upper() + '_CREDENTIAL_UNCHANGED'
                print(result['proof'])
            print('192.0.2.10 : ok=1 changed=0 unreachable=0 failed=0')
            '''))
        return interrupted

    def assert_public_recovery(self, phase, destination, interrupted):
        command = ('--phase', phase, '--authorize-' + phase)
        failed = self.invoke(*command)
        self.assertNotEqual(failed.returncode, 0)
        self.assertEqual(failed.stderr.splitlines()[-1], 'RELAY_DEPLOYMENT_BLOCKED=BACKEND_FAILED')
        self.assertIn(f'Relay deployment {phase} failed.', failed.stderr)
        self.assertIn('Ansible exited with code 73', failed.stderr)
        self.assertTrue(interrupted.exists(), 'must reach actual durable publication')
        self.assertEqual(destination.stat().st_nlink, 1)
        identity = destination.stat().st_ino
        if phase == 'tls-issue':
            self.assertFalse((destination.parent / 'server-fullchain.pem').exists())
        recovered = self.invoke(*command)
        self.assertEqual(recovered.returncode, 0, recovered.stderr)
        self.assertIn('RELAY_DEPLOYMENT_RESULT=PASS;phase=' + phase, recovered.stdout)
        self.assertIn('resolved_revision=' + self.revision, recovered.stdout)
        self.assertEqual(destination.stat().st_ino, identity)
        self.assertEqual(destination.stat().st_nlink, 1)

    def test_public_tls_issue_retries_its_interrupted_publication_without_cleanup(self):
        fixture = self.bootstrap_fixture('test_tls_bootstrap_execution', 'BootstrapExecutionTests')
        fixture.config['hostname'] = json.loads(self.config.read_text())['environment']['ingress']['serverName']
        archive, _, _ = fixture.make_server_lineage()
        destination = Path(fixture.config['private_key'])
        interrupted = self.recovery_backend('tls-issue', fixture.config, destination,
                                            fixture.root / 'ca-fixture/root.pem')
        self.assert_public_recovery('tls-issue', destination, interrupted)
        self.assertEqual(destination.read_bytes(), (archive / 'privkey1.pem').read_bytes())
        self.assertEqual(Path(fixture.config['certificate']).read_bytes(), (archive / 'fullchain1.pem').read_bytes())
        self.assertEqual(fixture.foreign.read_bytes(), fixture.foreign_original)

    def test_public_reviewer_credentials_retries_its_interrupted_publication_without_cleanup(self):
        fixture = self.bootstrap_fixture('test_reviewer_credential_staging', 'ReviewerCredentialStagingTests')
        app = json.loads(self.config.read_text())['consumer']['reviewerApp']
        fixture.args.app_id, fixture.args.installation_id = app['appId'], app['installationId']
        fixture.env.write_text('GITHUB_APP_PRIVATE_KEY_FILE=' + str(fixture.destination) + '\n'
            'GITHUB_APP_ID=' + app['appId'] + '\nGITHUB_APP_INSTALLATION_ID=' + app['installationId'] + '\n')
        interrupted = self.recovery_backend('reviewer-credentials', vars(fixture.args), fixture.destination)
        self.assert_public_recovery('reviewer-credentials', fixture.destination, interrupted)
        self.assertEqual(fixture.destination.read_bytes(), fixture.keys[0])
        self.assertEqual(fixture.source.read_bytes(), fixture.keys[0])
        self.assertFalse(list(fixture.credentials.glob('.reviewer-key-*')))

    def test_public_writer_credentials_recovers_without_touching_reviewer_or_codex(self):
        fixture = self.bootstrap_fixture('test_reviewer_credential_staging', 'WriterCredentialStagingTests')
        app = json.loads(self.config.read_text())['consumer']['writerApp']
        fixture.args.app_id, fixture.args.installation_id = app['appId'], app['installationId']
        fixture.env.write_text('GITHUB_APP_PRIVATE_KEY_FILE=' + str(fixture.destination) + '\n'
            'GITHUB_APP_ID=' + app['appId'] + '\nGITHUB_APP_INSTALLATION_ID=' + app['installationId'] + '\n')
        unrelated = fixture.root / 'reviewer-and-codex-state'
        unrelated.write_bytes(b'existing-protected-fixture')
        interrupted = self.recovery_backend('writer-credentials', vars(fixture.args), fixture.destination)
        self.assert_public_recovery('writer-credentials', fixture.destination, interrupted)
        self.assertEqual(fixture.destination.read_bytes(), fixture.keys[0])
        self.assertEqual(fixture.source.read_bytes(), fixture.keys[0])
        self.assertEqual(unrelated.read_bytes(), b'existing-protected-fixture')
        self.assertFalse(list(fixture.credentials.glob('.writer-key-*')))

    def test_tls_check_is_read_only_and_ordinary_apply_does_not_enable_bootstrap(self):
        result = self.invoke('--phase', 'tls-check')
        self.assertEqual(result.returncode, 0, result.stderr)
        values = json.loads(self.capture.read_text())
        self.assertTrue(values['_test_check_mode'])
        self.assertFalse(values['relay_docker_nginx_manage'])
        self.assertFalse(values['relay_reviewer_credentials_authorized'])
        self.assertFalse(values['relay_writer_credentials_authorized'])
        self.assertFalse(values['relay_codex_credentials_authorized'])
        result = self.invoke('--phase', 'apply')
        self.assertEqual(result.returncode, 0, result.stderr)
        values = json.loads(self.capture.read_text())
        self.assertEqual(values['_test_playbook'], 'site.yml')
        self.assertFalse(values['relay_docker_nginx_manage'])
        self.assertFalse(values['relay_reviewer_credentials_authorized'])
        self.assertFalse(values['relay_writer_credentials_authorized'])
        self.assertFalse(values['relay_codex_credentials_authorized'])

    def test_mismatched_or_dirty_source_fails_before_backend(self):
        result = self.invoke('--phase','apply','--resolved-revision','a'*40)
        self.assertNotEqual(result.returncode,0)
        self.assertFalse(self.capture.exists())
        dirty = self.product / 'uncommitted'
        dirty.write_text('uncommitted source')
        try:
            result = self.invoke('--phase','apply')
            self.assertNotEqual(result.returncode,0)
            self.assertFalse(self.capture.exists())
        finally:
            dirty.unlink()

    def test_post_check_reports_the_first_failed_predicate_after_a_zero_backend_exit(self):
        backend = self.bin / 'ansible-playbook'
        original = backend.read_text()
        args = ('--phase', 'post-check', '--requested-revision', self.revision)
        passed = self.invoke(*args)
        self.assertEqual(passed.returncode, 0, passed.stderr)
        self.assertIn('RELAY_INSTALL_RESULT=PASS', passed.stdout)
        for before, after, code in [
            ('failed=0', 'recap-omitted', 'backend-recap'),
            ('changed=0', 'changed=1', 'post-check-drift'),
            ('RELAY_INSTALLED_REVISION=', 'wrong-proof=', 'installed-identity-proof'),
            ('previous=none', 'previous=', 'previous-revision-proof'),
        ]:
            with self.subTest(code=code):
                try:
                    backend.write_text(original.replace(before, after))
                    result = self.invoke(*args)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn(f'RELAY_DEPLOYMENT_POST_CHECK={code};backend_exit=0', result.stderr)
                    self.assertIn('Ansible exited with code 0 before the deployment post-check failed', result.stderr)
                    self.assertNotIn('RELAY_INSTALL_RESULT=PASS', result.stdout)
                    self.assertTrue(json.loads(self.capture.read_text())['_test_check_mode'])
                finally:
                    backend.write_text(original)

    def test_apply_reports_shared_proof_failures_in_the_mutating_phase(self):
        backend = self.bin / 'ansible-playbook'
        original = backend.read_text()
        for before, after, code in [
            ('failed=0', 'recap-omitted', 'backend-recap'),
            ('RELAY_INSTALLED_REVISION=', 'wrong-proof=', 'installed-identity-proof'),
            ('previous=none', 'previous=', 'previous-revision-proof'),
        ]:
            with self.subTest(code=code):
                try:
                    backend.write_text(original.replace(before, after))
                    result = self.invoke('--phase', 'apply')
                    self.assertEqual(result.returncode, 1)
                    self.assertIn(f'RELAY_DEPLOYMENT_INSTALL_PROOF=apply;check={code};backend_exit=0', result.stderr)
                    self.assertIn(f'RELAY_DEPLOYMENT_BLOCKED={code}', result.stderr)
                    self.assertIn('verification failed in the deployment apply phase', result.stderr)
                    self.assertNotIn('RELAY_DEPLOYMENT_POST_CHECK=', result.stderr)
                    self.assertNotIn('deployment post-check failed', result.stderr)
                    self.assertIn('The invocation may have changed the target.', result.stderr)
                    self.assertIn('The installed product is unverified.', result.stderr)
                    self.assertIn('Runtime activation is unverified.', result.stderr)
                    self.assertIn('Admission state is unverified.', result.stderr)
                    self.assertIn('Next action: Run the supported read-only deployment diagnostic', result.stderr)
                    self.assertFalse(json.loads(self.capture.read_text())['_test_check_mode'])
                finally:
                    backend.write_text(original)

    def test_deployment_diagnose_without_task_uses_only_target_reads(self):
        original = self.config.read_bytes()
        result = self.invoke('--phase', 'diagnose')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('Read-only deployment diagnosis', result.stdout)
        self.assertIn('installed product unknown', result.stdout)
        self.assertIn('Admission phase: recovery-required', result.stdout)
        self.assertIn('documented recovery assessment', result.stdout)
        self.assertNotIn('RELAY_INSTALLED_REVISION', result.stdout)
        self.assertFalse(self.capture.exists())
        self.assertEqual(original, self.config.read_bytes())

    def test_lifecycle_flags_are_separate_from_version_selection(self):
        for args in [('--phase','activate'), ('--phase','general-runner-enable'), ('--phase','apply','--authorize-runner-enable'),
                     ('--phase','apply','--reviewed-head',self.revision),
                     ('--phase','stale-dispose','--authorize-stale-disposition')]:
            result=self.invoke(*args)
            self.assertNotEqual(result.returncode,0)
            self.assertFalse(self.capture.exists())

    def test_bootstrap_disposition_has_a_distinct_explicit_evidence_shape(self):
        args = ['--phase', 'stale-dispose', '--authorize-stale-disposition',
                '--stale-phase', 'apply', '--stale-head', 'a' * 40,
                '--stale-apply-shape', 'bootstrap-only', '--stale-state-hash', 'b' * 64]
        result = self.invoke(*args)
        self.assertEqual(result.returncode, 0, result.stderr)
        values = json.loads(self.capture.read_text())
        self.assertEqual(values['relay_production_operation_stale_apply_shape'], 'bootstrap-only')
        self.assertEqual(values['relay_production_operation_stale_actual_completed_phase'], '')
        for invalid in (args + ['--stale-completed-phase', 'apply'], args[:-2],
                        ['--phase', 'apply', '--stale-apply-shape', 'bootstrap-only'],
                        [v if v != 'apply' else 'activate' for v in args]):
            result = self.invoke(*invalid)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(self.capture.exists())


if __name__ == '__main__':
    unittest.main()
