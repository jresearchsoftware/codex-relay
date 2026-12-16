"""Unprivileged regressions for the installed-proof fixture, not Unix identity proof."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import installed_runtime_proof as proof


class InstalledQualificationTests(unittest.TestCase):
    def test_child_failure_projection_is_bounded_and_excludes_runtime_material(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for number in range(10):
                (root / f'{number}.json').write_text(json.dumps({
                    'environment': {'omitted': 'protected-runtime-material'},
                    'launcherDiagnostic': {'code': 'CHILD_STDERR', 'childExitCode': 1, 'childStarted': True,
                        'preview': 'RUST_DEVELOPMENT_PROOF_FAILED cargo-test linker `cc` not found [REDACTED] ' + 'я' * 2000,
                        'debug': {'omitted': 'protected-runtime-material'}}}))
            output = io.StringIO()
            with mock.patch.object(proof, 'Path', return_value=root), contextlib.redirect_stdout(output):
                records = proof.launcher_diagnostics_since({root / '0.json'})
            self.assertEqual(len(records), 8)
            self.assertNotIn('protected-runtime-material', output.getvalue())
            for record in records:
                self.assertEqual(set(record), {'code', 'childExitCode', 'childStarted', 'preview'})
                self.assertLessEqual(len(record['preview'].encode('utf8')), 1024)
                self.assertIn('cargo-test linker `cc` not found', record['preview'])
                self.assertNotIn('\ufffd', record['preview'])

    def test_child_failure_projection_refuses_unredacted_fixture_credentials(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'failure.json').write_text(json.dumps({'launcherDiagnostic': {'preview': 'fixture-only-credential'}}))
            output = io.StringIO()
            with mock.patch.object(proof, 'Path', return_value=root), contextlib.redirect_stdout(output):
                with self.assertRaisesRegex(AssertionError, 'FIXTURE_DIAGNOSTIC_SECRET_LEAK'):
                    proof.launcher_diagnostics_since(set())
            self.assertEqual(output.getvalue(), '')


if __name__ == '__main__':
    unittest.main()
