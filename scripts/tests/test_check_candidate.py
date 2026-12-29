#!/usr/bin/env python3
"""Candidate scanner counterexamples using only disposable local repositories."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from urllib.parse import urlsplit

SPEC = importlib.util.spec_from_file_location('candidate', Path(__file__).parents[1] / 'check-candidate.py')
CANDIDATE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CANDIDATE)


class CandidateTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='relay-candidate-scan-')
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.git('-c', 'init.templateDir=', 'init', '-q')
        self.write('README.md', '# Candidate\n')
        self.commit()
        self.base = self.git('rev-parse', 'HEAD').strip()

    def git(self, *args):
        return subprocess.check_output(['git', '-c', 'core.hooksPath=/dev/null',
            '-c', 'user.name=Candidate fixture', '-c', 'user.email=fixture@example.invalid',
            '-c', 'commit.gpgsign=false', *args], cwd=self.root, text=True,
            env={**os.environ, 'GIT_CONFIG_GLOBAL': '/dev/null', 'GIT_CONFIG_NOSYSTEM': '1'},
            stderr=subprocess.DEVNULL)

    def write(self, name, data):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(data)

    def commit(self):
        self.git('add', '--all')
        self.git('commit', '-qm', 'Fixture')

    def check(self, manifest=None):
        return CANDIDATE.check(self.root, base=self.base, manifest=manifest or {'sources': {}})

    def test_scans_every_introduced_blob_even_if_deleted_from_final_tree(self):
        secret = 'ghp_' + 'A' * 40
        self.write('removed.txt', secret)
        self.commit()
        (self.root / 'removed.txt').unlink()
        self.commit()
        result = self.check()
        self.assertEqual(result['candidate'], 'FAIL')
        self.assertTrue(any('blob ' in item and 'credential marker' in item for item in result['failures']))
        self.assertNotIn(secret, json.dumps(result))

    def test_indexed_and_unstaged_current_bytes_are_both_scanned(self):
        self.write('file.txt', 'ghp_' + 'B' * 40)
        self.git('add', 'file.txt')
        self.write('file.txt', 'safe working tree')
        self.assertEqual(self.check()['candidate'], 'FAIL')
        self.git('add', 'file.txt')
        self.write('file.txt', 'ghp_' + 'C' * 40)
        self.assertEqual(self.check()['candidate'], 'FAIL')

    def test_symlink_modes_are_rejected_without_reading_external_target(self):
        (self.root / 'alias').symlink_to('/etc/shadow')
        self.git('add', 'alias')
        result = self.check()
        self.assertEqual(result['candidate'], 'FAIL')
        self.assertTrue(any('Git mode' in item for item in result['failures']))

    def test_transient_unsupported_git_mode_is_checked_after_tip_deletion(self):
        (self.root / 'alias').symlink_to('/outside-owned-fixture')
        self.commit()
        (self.root / 'alias').unlink()
        self.commit()
        result = self.check()
        self.assertEqual(result['candidate'], 'FAIL')
        self.assertTrue(any('unsupported introduced Git mode' in item for item in result['failures']))

    def test_production_manifest_cannot_select_its_own_new_baseline(self):
        self.write('scripts/historical-links.json', json.dumps({'baseline': self.base, 'sources': {}}))
        self.git('add', '--all')
        with self.assertRaisesRegex(ValueError, 'independently accepted baseline'):
            CANDIDATE.check(self.root, base=self.base)

    def test_exact_frozen_source_can_resolve_its_original_target_only(self):
        source = '[Historic](target.md#original)\n'
        self.write('history.md', source)
        self.write('target.md', '# Original\n')
        self.commit()
        self.base = self.git('rev-parse', 'HEAD').strip()
        manifest = {'baseline': self.base, 'sources': {'history.md': {
            'mode': '100644', 'sha256': hashlib.sha256(source.encode()).hexdigest()}}}
        (self.root / 'target.md').unlink()
        self.git('add', '--all')
        self.assertEqual(self.check(manifest)['candidate'], 'PASS')
        self.write('history.md', source + 'Edited historical assertion.\n')
        manifest['sources']['history.md']['sha256'] = hashlib.sha256((self.root / 'history.md').read_bytes()).hexdigest()
        self.assertEqual(self.check(manifest)['candidate'], 'FAIL')

    def test_active_files_get_no_historical_link_exemption(self):
        self.write('active.md', '[Missing](removed.md)\n')
        self.git('add', 'active.md')
        self.assertEqual(self.check()['candidate'], 'FAIL')
        self.write('invalid.json', '{broken')
        self.git('add', 'invalid.json')
        self.assertTrue(any('invalid JSON' in item for item in self.check()['failures']))


if __name__ == '__main__':
    unittest.main()
