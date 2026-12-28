"""Native filesystem coverage of the fixed runtime-identity cleanup helper."""
import importlib.util
import hashlib
import json
import os
import pwd
from pathlib import Path
import subprocess
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

from jinja2 import Environment, StrictUndefined


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / 'roles/relay_codex_runtime/templates/relay-codex-cleanup.py.j2'
sys.path.insert(0, str(ROOT.parent))
from test_identity import ordinary_identity, own_fixture, process_identity, unprivileged_environment

ORDINARY_CASES = {
    'test_os_failure_has_bounded_safe_context_and_retains_private_artifact',
    'test_unsearchable_directory_retains_stat_cause_without_permission_repair',
    'test_pool_permission_damage_fixture_allows_real_sandbox_cleanup',
    'test_parent_permissions_can_retain_empty_sandbox_with_exact_operation',
}


@unittest.skipIf(os.name != 'posix', 'descriptor-relative cleanup needs native Linux')
class SandboxCleanupTests(unittest.TestCase):
    def setUp(self):
        self.ordinary = ordinary_identity() if self._testMethodName in ORDINARY_CASES else None
        self.temp = tempfile.TemporaryDirectory(dir='/tmp' if self.ordinary and os.geteuid() == 0 else None)
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.work = self.base / 'work'
        self.cwd = self.work / 'run-39'
        self.sandbox = self.cwd / '.codex-sandbox'
        self.private = self.sandbox / 'home/tmp/arg0'
        self.private.mkdir(parents=True)
        self.private.chmod(0o700)
        (self.private / 'private-state').write_text('protected attempt evidence')
        metadata = self.sandbox.stat()
        self.identity = f'{metadata.st_dev}:{metadata.st_ino}'
        self.helper = self.base / 'cleanup.py'
        self.render_helper()

    def render_helper(self, **values):
        env = Environment(undefined=StrictUndefined)
        env.filters['to_json'] = json.dumps
        self.helper.write_text(env.from_string(TEMPLATE.read_text()).render(
            relay_dispatch_work_root=str(self.work), **values))

    def repository_sandbox(self, repository):
        cwd = self.work / 'repositories' / repository / 'run-40'
        sandbox = cwd / '.codex-sandbox'
        sandbox.mkdir(parents=True)
        (sandbox / 'private').write_text('retained unless correctly bound')
        metadata = sandbox.stat()
        return cwd, sandbox, f'{metadata.st_dev}:{metadata.st_ino}'

    def test_repository_cleanup_uses_fixed_root_and_preserves_other_attempts(self):
        cwd, sandbox, identity = self.repository_sandbox('example/alpha')
        other, retained, _ = self.repository_sandbox('example/beta')
        self.render_helper(relay_github_repositories=['example/alpha', 'example/beta'],
                           relay_codex_user=pwd.getpwuid(os.geteuid()).pw_name)
        self.assertEqual(self.invoke(cwd=cwd, identity=identity),
                         (0, {'schemaVersion': 1, 'status': 'removed'}))
        self.assertFalse(sandbox.exists())
        self.assertTrue(retained.exists())
        self.assertTrue(self.sandbox.exists())

    def test_repository_cleanup_rejects_unconfigured_root_and_preserves_legacy_support(self):
        cwd, sandbox, identity = self.repository_sandbox('foreign/repo')
        self.render_helper(relay_github_repositories=['example/alpha'],
                           relay_codex_user=pwd.getpwuid(os.geteuid()).pw_name)
        self.assertEqual(self.invoke(cwd=cwd, identity=identity)[1]['code'],
                         'SANDBOX_CLEANUP_PATH_INVALID')
        self.assertEqual(self.invoke(), (0, {'schemaVersion': 1, 'status': 'removed'}))
        self.assertTrue(sandbox.exists())

    def test_repository_cleanup_rejects_other_runtime_identity(self):
        cwd, sandbox, identity = self.repository_sandbox('example/alpha')
        self.render_helper(relay_github_repositories=['example/alpha'],
                           relay_codex_user=pwd.getpwuid(os.geteuid()).pw_name,
                           relay_repository_runtime_users={'example/alpha': 'different-runtime-user'})
        self.assertEqual(self.invoke(cwd=cwd, identity=identity)[1]['code'],
                         'SANDBOX_CLEANUP_PATH_INVALID')
        self.assertTrue(sandbox.exists())

    def test_repository_cleanup_rejects_alias_and_wrong_inode(self):
        cwd, sandbox, identity = self.repository_sandbox('example/alpha')
        self.render_helper(relay_github_repositories=['example/alpha'],
                           relay_codex_user=pwd.getpwuid(os.geteuid()).pw_name)
        self.assertEqual(self.invoke(cwd=cwd, identity=self.identity)[1]['code'],
                         'SANDBOX_CLEANUP_IDENTITY_MISMATCH')
        saved = cwd.parent / 'saved'
        cwd.rename(saved)
        cwd.symlink_to(saved, target_is_directory=True)
        self.assertEqual(self.invoke(cwd=cwd, identity=identity)[0], 1)
        self.assertTrue((saved / '.codex-sandbox/private').exists())

    def invoke(self, cwd=None, identity=None):
        if self.ordinary:
            own_fixture(self.base, self.ordinary)
        options = process_identity(self.ordinary) if self.ordinary else {}
        result = subprocess.run([sys.executable, '-I', '-S', str(self.helper),
            '--cwd', str(cwd or self.cwd), '--sandbox-identity', identity or self.identity],
            cwd=self.base, text=True, capture_output=True, timeout=10,
            env=unprivileged_environment(self.ordinary, self.base) if self.ordinary else None, **options)
        self.assertEqual(result.stderr, '')
        if self.ordinary:
            print(f'cleanup child UID={self.ordinary.pw_uid} GID={self.ordinary.pw_gid}; {result.stdout.strip()}')
        return result.returncode, json.loads(result.stdout)

    def test_private_descendants_removed_without_mode_repair(self):
        self.assertEqual(self.private.stat().st_mode & 0o777, 0o700)
        self.assertEqual(self.invoke(), (0, {'schemaVersion': 1, 'status': 'removed'}))
        self.assertFalse(self.sandbox.exists())
        self.assertTrue(self.cwd.exists())

    def test_descendant_symlink_never_deletes_outside_artifacts(self):
        outside = self.base / 'outside'
        outside.mkdir()
        evidence = outside / 'evidence'
        evidence.write_text('must survive')
        (self.sandbox / 'escape').symlink_to(outside, target_is_directory=True)
        self.assertEqual(self.invoke()[0], 0)
        self.assertEqual(evidence.read_text(), 'must survive')

    def test_replacement_inode_is_retained_without_mutation(self):
        previous = self.cwd / 'previous'
        self.sandbox.rename(previous)
        self.sandbox.mkdir()
        marker = self.sandbox / 'replacement'
        marker.write_text('keep')
        status, receipt = self.invoke()
        self.assertEqual(status, 1)
        self.assertEqual(receipt['code'], 'SANDBOX_CLEANUP_IDENTITY_MISMATCH')
        self.assertEqual(marker.read_text(), 'keep')
        self.assertTrue((previous / 'home/tmp/arg0/private-state').exists())

    def test_symlink_checkout_and_sandbox_are_rejected(self):
        link = self.work / 'run-40'
        link.symlink_to(self.cwd, target_is_directory=True)
        self.assertEqual(self.invoke(cwd=link)[0], 1)
        saved = self.cwd / 'saved'
        self.sandbox.rename(saved)
        self.sandbox.symlink_to(saved, target_is_directory=True)
        self.assertEqual(self.invoke()[0], 1)
        self.assertTrue((saved / 'home/tmp/arg0/private-state').exists())

    def test_symlink_swap_between_stat_and_open_cannot_traverse_outside(self):
        outside = self.base / 'outside'
        outside.mkdir()
        evidence = outside / 'evidence'
        evidence.write_text('must survive')
        spec = importlib.util.spec_from_file_location('cleanup_fixture', self.helper)
        helper = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(helper)
        original_open = os.open
        swapped = False

        def swap(path, flags, *args, **kwargs):
            nonlocal swapped
            if path == 'arg0' and not swapped:
                swapped = True
                self.private.rename(self.private.with_name('saved'))
                self.private.symlink_to(outside, target_is_directory=True)
            return original_open(path, flags, *args, **kwargs)

        with patch.object(helper.os, 'open', side_effect=swap):
            with self.assertRaises(OSError):
                helper.cleanup(['--cwd', str(self.cwd), '--sandbox-identity', self.identity])
        self.assertTrue(swapped)
        self.assertEqual(evidence.read_text(), 'must survive')
        self.assertTrue((self.private.with_name('saved') / 'private-state').exists())

    def test_arbitrary_and_nested_paths_are_rejected(self):
        for cwd in [self.work, self.cwd / 'nested', self.base / 'run-39',
                    self.work / 'unadmitted', self.work / 'run-039']:
            status, receipt = self.invoke(cwd=cwd)
            self.assertEqual(status, 1)
            self.assertEqual(receipt['code'], 'SANDBOX_CLEANUP_PATH_INVALID')
        self.assertTrue(self.private.exists())

    def test_replay_after_removal_does_not_mutate_checkout(self):
        self.assertEqual(self.invoke()[0], 0)
        marker = self.cwd / 'keep'
        marker.write_text('keep')
        status, receipt = self.invoke()
        self.assertEqual(status, 1)
        self.assertEqual(receipt['code'], 'ENOENT')
        self.assertEqual(marker.read_text(), 'keep')

    def test_os_failure_has_bounded_safe_context_and_retains_private_artifact(self):
        self.private.chmod(0)
        try:
            status, receipt = self.invoke()
            self.assertEqual(status, 1)
            self.assertEqual(receipt['status'], 'retained')
            self.assertEqual(receipt['code'], 'EACCES')
            self.assertEqual(receipt['operation'], 'open-directory')
            self.assertEqual(receipt['syscall'], 'open')
            self.assertEqual(receipt['path'], '.codex-sandbox/home/tmp/arg0')
            self.assertNotIn(str(self.base), json.dumps(receipt))
            self.assertLess(len(json.dumps(receipt)), 512)
        finally:
            self.private.chmod(0o700)
        self.assertTrue((self.private / 'private-state').exists())

    def test_unsearchable_directory_retains_stat_cause_without_permission_repair(self):
        self.private.chmod(0o600)
        try:
            status, receipt = self.invoke()
            self.assertEqual(status, 1)
            self.assertEqual(receipt['code'], 'EACCES')
            self.assertEqual(receipt['operation'], 'stat-entry')
            self.assertEqual(receipt['syscall'], 'stat')
            self.assertEqual(receipt['path'], '.codex-sandbox/home/tmp/arg0/<entry-' +
                             hashlib.sha256(b'private-state').hexdigest()[:12] + '>')
            self.assertEqual(self.private.stat().st_mode & 0o777, 0o600)
            self.assertLess(len(json.dumps(receipt)), 512)
            self.assertNotIn(str(self.base), json.dumps(receipt))
        finally:
            self.private.chmod(0o700)
        self.assertTrue((self.private / 'private-state').exists())

    def test_pool_permission_damage_fixture_allows_real_sandbox_cleanup(self):
        # Run the actual incident-producing tests inside the sandbox, including
        # both active/stopped unsearchable cases. Pytest success alone missed
        # the permission residue in the original automatic attempts.
        (self.sandbox / 'tmp').mkdir()
        source = ROOT.parent.parent
        if os.geteuid() == 0:
            # The child cannot read a /root checkout. Stage the actual test and
            # its source dependencies without changing source permissions.
            source = self.base / 'source'
            for name in ('deploy', 'consumer', 'contracts', 'runtime'):
                shutil.copytree(ROOT.parent.parent / name, source / name,
                                ignore=shutil.ignore_patterns('__pycache__', 'target'))
        own_fixture(self.base, self.ordinary)
        environment = unprivileged_environment(self.ordinary, self.base) or dict(os.environ)
        environment.update(TMPDIR=str(self.sandbox / 'tmp'), PYTHONDONTWRITEBYTECODE='1')
        environment.pop('RELAY_TEST_DISPOSABLE', None)
        environment.pop('RELAY_TEST_DISPOSABLE_PROJECT_ROOTS', None)
        result = subprocess.run([sys.executable, '-m', 'pytest', '-q', '-p', 'no:cacheprovider',
            str(source / 'deploy/tests/test_managed_pool.py'),
            '-k', 'test_pool_external_relink_damage_requires_stopped_repair_without_mutation',
            '--basetemp', str(self.sandbox / 'tmp/pytest')],
            cwd=source, env=environment, text=True, capture_output=True, timeout=60,
            **process_identity(self.ordinary))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('12 passed', result.stdout)
        self.assertEqual(self.invoke(), (0, {'schemaVersion': 1, 'status': 'removed'}))
        self.assertFalse(self.sandbox.exists())

    def test_entry_bound_stops_and_retains_remaining_artifacts(self):
        self.helper.write_text(self.helper.read_text().replace('MAX_ENTRIES = 100000', 'MAX_ENTRIES = 1'))
        status, receipt = self.invoke()
        self.assertEqual(status, 1)
        self.assertEqual(receipt['code'], 'SANDBOX_CLEANUP_LIMIT_EXCEEDED')
        self.assertTrue((self.private / 'private-state').exists())

    def test_parent_permissions_can_retain_empty_sandbox_with_exact_operation(self):
        self.cwd.chmod(0o500)
        try:
            status, receipt = self.invoke()
            self.assertEqual(status, 1)
            self.assertEqual(receipt['code'], 'EACCES')
            self.assertEqual(receipt['operation'], 'rmdir-sandbox')
            self.assertEqual(receipt['syscall'], 'rmdir')
            self.assertEqual(receipt['path'], '.codex-sandbox')
            self.assertTrue(self.sandbox.is_dir())
            self.assertEqual(list(self.sandbox.iterdir()), [])
            self.assertEqual(self.cwd.stat().st_mode & 0o777, 0o500)
        finally:
            self.cwd.chmod(0o700)

    @unittest.skipUnless(shutil.which('node'), 'requires Node for the actual launcher boundary')
    def test_launcher_cleanup_and_probe_do_not_require_credentials_or_diagnostic_store(self):
        self.helper.rename(self.base / 'relay-codex-cleanup.py')
        diagnostic = self.base / 'diagnostic.mjs'
        shutil.copyfile(ROOT / 'roles/relay_codex_runtime/files/relay-codex-diagnostic.mjs', diagnostic)
        shutil.copyfile(ROOT / 'roles/relay_codex_runtime/files/relay-codex-isolation.mjs', self.base / 'relay-codex-isolation.mjs')
        values = {
            'relay_install_root': str(self.base), 'relay_dispatch_work_root': str(self.work),
            'relay_codex_diagnostic_path': str(diagnostic),
            'relay_codex_access_token_file': str(self.base / 'missing-token'),
            'relay_codex_binary_path': str(self.base / 'missing-binary'),
            'relay_codex_package_home': str(self.base / 'package-home'),
            'relay_diagnostics_config_path': str(self.base / 'missing-diagnostics'),
            'relay_rust_toolchain_root': '/missing-rust',
            'relay_writer_commit_name': 'fixture', 'relay_writer_commit_email': 'fixture@example.invalid',
            'relay_remediation_commit_name': 'fixture', 'relay_remediation_commit_email': 'fixture@example.invalid',
        }
        env = Environment(undefined=StrictUndefined)
        env.filters['to_json'] = json.dumps
        launcher = self.base / 'launcher.mjs'
        launcher.write_text(env.from_string((ROOT / 'roles/relay_codex_runtime/templates/relay-codex-launcher.mjs.j2').read_text()).render(values))
        clean_env = {'PATH': '/usr/bin:/bin', 'LANG': 'C', 'LC_ALL': 'C'}
        probe = subprocess.run([shutil.which('node'), str(launcher), '--check-runtime'],
            env=clean_env, text=True, capture_output=True, timeout=10)
        self.assertEqual((probe.returncode, probe.stderr), (0, ''))
        self.assertEqual(probe.stdout, 'CODEX_LAUNCHER_RUNTIME_READY\n')
        result = subprocess.run([shutil.which('node'), str(launcher), 'cleanup', '--cwd', str(self.cwd),
            '--sandbox-identity', self.identity], env=clean_env, text=True, capture_output=True, timeout=10)
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.assertEqual(json.loads(result.stdout), {'schemaVersion': 1, 'status': 'removed'})
        self.assertFalse(self.sandbox.exists())


if __name__ == '__main__':
    unittest.main()
