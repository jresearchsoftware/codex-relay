"""Source contracts for the surviving official CLI installation role."""
from pathlib import Path
import unittest
import yaml
ROOT=Path(__file__).resolve().parents[1]
class CodexRuntimeContractTests(unittest.TestCase):
    def setUp(self):
        self.tasks=yaml.safe_load((ROOT/'roles/relay_codex_runtime/tasks/main.yml').read_text())
        self.by_name={t['name']:t for t in self.tasks}
        self.raw=(ROOT/'roles/relay_codex_runtime/tasks/main.yml').read_text()
    def test_runtime_is_pinned_and_governed_by_ansible(self):
        defaults=yaml.safe_load((ROOT/'group_vars/all.yml').read_text())
        self.assertEqual(defaults['relay_codex_cli_version'],'0.180.0')
        self.assertEqual(defaults['relay_codex_installer_url'],'https://chatgpt.com/codex/install.sh')
        install=self.by_name['Install the pinned official Codex CLI into the relay namespace']
        self.assertIn('--release',install['ansible.builtin.command']['argv'])
        self.assertEqual(install['environment']['CODEX_NON_INTERACTIVE'],'1')
        self.assertIn('role: relay_codex_runtime',(ROOT/'site.yml').read_text())
    def test_existing_package_is_verified_before_root_version_probe(self):
        names=list(self.by_name)
        self.assertLess(names.index('Verify existing managed package metadata before any root CLI version probe'),names.index('Inspect the existing Codex CLI version before installation'))
        probe=self.by_name['Inspect the existing Codex CLI version before installation']
        self.assertTrue(any('islnk' in value for value in probe['when']))
        self.assertTrue(any('packages/standalone/releases' in value for value in probe['when']))
    def test_runtime_home_and_package_boundaries_remain_separate(self):
        dirs=self.by_name['Create the fixed Codex runtime and credential namespaces']['loop']
        home=next(d for d in dirs if d['path']=='{{ relay_codex_home }}')
        self.assertEqual(home['mode'],'0700')
        self.assertEqual(home['owner'],'{{ relay_codex_user }}')
        package=(ROOT/'roles/relay_codex_runtime/tasks/package-access.yml').read_text()
        self.assertIn('relay-codex-package-guard.py',package)
        tasks=yaml.safe_load(package)
        probe=next(t for t in tasks if t['name']=='Verify the installed CLI is executable by its runtime identity without credentials')
        self.assertEqual(probe['ansible.builtin.command']['argv'][:3], ['/usr/sbin/runuser','-u','{{ relay_codex_user }}'])
    def test_temporary_namespace_repair_does_not_follow_aliases(self):
        tasks=yaml.safe_load((ROOT/'roles/relay_codex_runtime/tasks/runtime-namespace.yml').read_text())
        self.assertEqual(len(tasks),3)
        for task in tasks:
            spec=task['ansible.builtin.file']
            self.assertFalse(spec['follow'])
            self.assertEqual(spec['owner'],'{{ relay_codex_user }}')
        self.assertEqual(tasks[-1]['ansible.builtin.file']['recurse'],True)
    def test_native_cli_role_has_no_automatic_task_launcher(self):
        for retired in ('relay_codex_launcher_path','relay_execution_slots','relay_intent_stage_root','codex-result-schema','--sandbox'):
            self.assertNotIn(retired,self.raw)
