#!/usr/bin/env python3
"""Native package/role lifecycle counterexamples; no claims of runtime role discovery."""
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import tempfile
import tomllib
import unittest
import sys

sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


roles = load('roles', ROOT / 'packages/codex-relay/skill/scripts/roles.py')
builder = load('builder', ROOT / 'scripts/build-relay-guidance.py')


class RoleProjectionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='relay-native-roles-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.project = self.root / 'consumer'
        self.project.mkdir()
        (self.project / 'AGENTS.md').write_bytes(b'# Consumer policy\r\nMerge belongs to owner.\r\n')
        path = self.project / '.codex/config.toml'
        path.parent.mkdir()
        path.write_text('model = "consumer-model"\n')
        (self.project / '.codex/agents').mkdir()
        (self.project / '.codex/agents/local.toml').write_text('name = "local"\n')
        self.select('13.0.0')

    def select(self, version, suffix=''):
        self.source = self.root / ('source-' + version)
        self.source.mkdir(exist_ok=True)
        source = self.root / ('slot-' + version)
        source.mkdir(exist_ok=True)
        inventory = builder.inventory(ROOT / 'guidance/artifacts/vpm/skill')
        for name, data in inventory.items():
            if name.startswith('roles/'):
                inventory[name] = data + suffix.encode()
        provenance = json.loads(inventory['PROVENANCE.json'])
        provenance['version'] = version
        provenance['files'] = {name: roles.digest(data) for name, data in inventory.items()
                               if name != 'PROVENANCE.json'}
        inventory['PROVENANCE.json'] = roles.encoded(provenance)
        builder.materialize(inventory, self.source)
        slot = self.project / 'vibevm/vibedeps/org.jresearch.ai.codex-relay' / version
        builder.materialize({'skill/' + name: data for name, data in inventory.items()}, slot)
        (slot / 'vibe.toml').write_text('[package]\nversion = ' + json.dumps(version) + '\n')
        (slot / '.vibe-slot.toml').write_text('source_hash = "sha256:' + 'a' * 64 + '"\n')
        (self.project / 'vibe.lock').write_text('[[package]]\ngroup = "org.jresearch.ai"\nname = "codex-relay"\nversion = '
            + json.dumps(version) + '\ncontent_hash = "sha256:' + 'a' * 64 + '"\n')

    def call(self, operation='install', **kwargs):
        return roles.project_roles(self.project, self.source, operation, **kwargs)

    def snapshot(self):
        return builder.inventory(self.project)

    def test_plan_repeat_update_rollback_remove_preserve_consumer_files(self):
        before = self.snapshot()
        self.assertIn('+name = "developer"', self.call(diff=True)['diff'])
        self.assertEqual(self.snapshot(), before)
        self.call(apply=True)
        self.assertTrue(self.call('status')['matches_selected'])
        self.assertEqual(self.call(apply=True)['changes'], [])
        self.select('13.1.0', '# next Native release\n')
        self.call(apply=True)
        self.assertIn('next Native release', (self.project / '.codex/agents/developer.toml').read_text())
        self.select('13.0.0')
        self.call(apply=True)
        self.assertNotIn('next Native release', (self.project / '.codex/agents/developer.toml').read_text())
        self.call('remove', apply=True)
        # Uninstalled package slots/lock are VibeVM-owned and not role projection effects.
        for name, data in before.items():
            if name in ('AGENTS.md', '.codex/config.toml', '.codex/agents/local.toml'):
                self.assertEqual(self.snapshot()[name], data)
        self.assertFalse((self.project / roles.RECEIPT).exists())
        self.assertEqual(list((self.project / '.codex/agents').iterdir()), [self.project / '.codex/agents/local.toml'])

    def test_owned_drift_or_missing_file_refuses_all_mutation(self):
        for content in ('local edit', None):
            with self.subTest(content=content):
                path = self.project / '.codex/agents/developer.toml'
                if (self.project / roles.RECEIPT).exists():
                    path.write_bytes((self.source / 'roles/developer.toml').read_bytes())
                self.call(apply=True)
                if content is None:
                    path.unlink()
                else:
                    path.write_text(content)
                before = self.snapshot()
                for operation in ('install', 'remove'):
                    with self.assertRaisesRegex(ValueError, 'missing or locally changed'):
                        self.call(operation, apply=True)
                    self.assertEqual(self.snapshot(), before)
                self.assertTrue(self.call('status')['conflicts'])

    def test_unowned_conflict_preflights_before_any_write(self):
        (self.project / '.codex/agents/reviewer.toml').write_text('name="reviewer"\n# local')
        before = self.snapshot()
        with self.assertRaisesRegex(ValueError, 'Unowned role conflict'):
            self.call(apply=True, migrate_366=True)
        self.assertEqual(self.snapshot(), before)

    def test_exact_366_migration_and_modified_kit_refusal(self):
        for role, expected in roles.KIT_366.items():
            data = (ROOT / 'deploy/examples/consumer-roles/.codex/agents' / (role + '.toml')).read_bytes()
            self.assertEqual(roles.digest(data), expected)
            (self.project / '.codex/agents' / (role + '.toml')).write_bytes(data)
        before = self.snapshot()
        with self.assertRaises(ValueError):
            self.call(apply=True)
        self.assertEqual(self.snapshot(), before)
        self.call(apply=True, migrate_366=True)
        self.assertEqual(self.call(apply=True, migrate_366=True)['changes'], [])
        self.call('remove', apply=True)
        data = (ROOT / 'deploy/examples/consumer-roles/.codex/agents/developer.toml').read_bytes()
        (self.project / '.codex/agents/developer.toml').write_bytes(data + b'# local edit\n')
        before = self.snapshot()
        with self.assertRaises(ValueError):
            self.call(apply=True, migrate_366=True)
        self.assertEqual(self.snapshot(), before)

    def test_receipt_cannot_delete_arbitrary_path(self):
        self.call(apply=True)
        p = self.project / roles.RECEIPT
        receipt = json.loads(p.read_bytes())
        receipt['files']['AGENTS.md'] = roles.digest((self.project / 'AGENTS.md').read_bytes())
        p.write_bytes(roles.encoded(receipt))
        before = self.snapshot()
        with self.assertRaisesRegex(ValueError, 'ownership receipt'):
            self.call('remove', apply=True)
        self.assertEqual(self.snapshot(), before)

    def test_source_and_lock_slot_mismatch_preserve_consumer(self):
        for filename in ('roles/developer.toml', 'PROVENANCE.json'):
            p = self.source / filename
            original = p.read_bytes()
            p.write_bytes(original + b'\n')
            before = self.snapshot()
            with self.assertRaises(ValueError):
                self.call(apply=True)
            self.assertEqual(self.snapshot(), before)
            p.write_bytes(original)
        p = self.project / 'vibe.lock'
        p.write_text(p.read_text().replace('sha256:' + 'a' * 64, 'sha256:' + 'b' * 64))
        with self.assertRaisesRegex(ValueError, 'lock/slot'):
            self.call(apply=True)

    def test_symlink_parent_is_rejected(self):
        shutil.rmtree(self.project / '.codex/agents')
        outside = self.root / 'outside'
        outside.mkdir()
        (self.project / '.codex/agents').symlink_to(outside, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, 'Link'):
            self.call(apply=True)
        self.assertEqual(list(outside.iterdir()), [])


class PackageTests(unittest.TestCase):
    def test_single_vpm_delivery_and_exact_export(self):
        expected = builder.assemble()
        actual = {'vpm/' + name: data for name, data in builder.inventory(ROOT / 'guidance/artifacts/vpm').items()}
        actual['vpm-consumer.toml.in'] = (ROOT / 'guidance/artifacts/vpm-consumer.toml.in').read_bytes()
        self.assertEqual(expected, actual)
        self.assertFalse(any(name.startswith('standalone/') for name in expected))
        self.assertFalse((ROOT / 'guidance/project.py').exists())
        provenance = json.loads(expected['vpm/skill/PROVENANCE.json'])
        self.assertEqual(provenance['version'], '13.0.0')
        for name, value in provenance['files'].items():
            self.assertEqual(value, hashlib.sha256(expected['vpm/skill/' + name]).hexdigest())
        manifest = tomllib.loads(expected['vpm/vibe.toml'].decode())
        self.assertEqual(manifest['skill'][0]['include'], ['SKILL.md', 'LICENSE', 'PROVENANCE.json', 'references/**', 'roles/**', 'scripts/**'])
        self.assertEqual({name.removeprefix('vpm/skill/roles/').removesuffix('.toml') for name in expected
                          if name.startswith('vpm/skill/roles/')}, set(roles.ROLES))

    def test_model_neutral_roles_follow_portable_guidance(self):
        for role in roles.ROLES:
            definition = tomllib.loads((ROOT / 'packages/codex-relay/skill/roles' / (role + '.toml')).read_text())
            self.assertEqual(set(definition), {'name', 'description', 'developer_instructions'})
            self.assertIn('.agents/skills/codex-relay/SKILL.md', definition['developer_instructions'])
            self.assertNotIn('docs/codex', definition['developer_instructions'])
        self.assertFalse((ROOT / '.agents/skills/codex-relay-native/SKILL.md').exists())


if __name__ == '__main__':
    unittest.main()
