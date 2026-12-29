#!/usr/bin/env python3
"""Observable standalone install/update/rollback/removal and generated-byte tests."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import tomllib
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("relay_project", ROOT / "guidance/project.py")
project = importlib.util.module_from_spec(spec)
spec.loader.exec_module(project)
builder_spec = importlib.util.spec_from_file_location("project_guidance_builder",
                                                    ROOT / "scripts/build-relay-guidance.py")
builder = importlib.util.module_from_spec(builder_spec)
builder_spec.loader.exec_module(builder)


class LocalRoleRoutingTests(unittest.TestCase):
    def test_native_roles_discover_the_same_guides_as_role_cards(self):
        guides = {
            "architect": "architect",
            "bigboss": "bigboss",
            "coordinator": "task-coordinator",
            "developer": "developer",
            "project_manager": "project-manager",
            "reviewer": "reviewer",
        }
        definitions = ROOT / ".codex/agents"
        cards = (ROOT / "docs/codex/role-cards.md").read_text()
        self.assertEqual({path.stem for path in definitions.glob("*.toml")}, set(guides))
        for role, filename in guides.items():
            with self.subTest(role=role):
                definition = tomllib.loads((definitions / f"{role}.toml").read_text())
                guide = f"docs/codex/{filename}.md"
                self.assertEqual(definition["name"], role)
                self.assertIn(guide, definition["developer_instructions"])
                self.assertTrue((ROOT / guide).is_file())
                self.assertIn(f"]({filename}.md) | `{role}` |", cards)


class ProductWorkflowGuidanceTests(unittest.TestCase):
    """Existing product/local-policy checks retained from the retired ChatGPT suite."""

    def test_native_boundaries_keep_publication_and_independence_explicit(self):
        workflow = (ROOT / 'packages/codex-relay/skill/references/workflow.md').read_text()
        for clause in ('relay-native-github writer', 'relay-native-github reviewer',
                       'full `commit_id`', 'non-force', 'required checks',
                       'historical compatibility', 'replacement', 'Step/admission/Outcome/CR registry'):
            self.assertIn(clause, workflow)
        self.assertNotIn('relay_task_ready', workflow)
        self.assertNotIn('relay_change_request_ready', workflow)

    def test_small_improvements_route_complete_selected_protocol(self):
        binding = (ROOT / 'docs/relay-guidance-ownership.md').read_text()
        self.assertIn('/12.5.2/vibevm/vibespecs/protocols/small-improvements.md', binding)
        self.assertIn('standing delegation', binding)
        self.assertIn('Analysis-only', binding)
        self.assertIn('protected', binding)


class ProjectionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="relay-guidance-test-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.consumer = self.root / "consumer"
        self.consumer.mkdir()
        self.agents = b"# Consumer policy\r\nKeep my local approval convention.\r\n"
        (self.consumer / "AGENTS.md").write_bytes(self.agents)
        neighbor = self.consumer / ".agents/skills/local-skill/SKILL.md"
        neighbor.parent.mkdir(parents=True)
        neighbor.write_text("local skill")
        self.source = self.make_source("one", "0.1.0", "original")

    def make_source(self, directory, version, body, extra=None):
        source = self.root / directory
        files = {"SKILL.md": ("---\nname: codex-relay\ndescription: Relay tasks\n---\n" + body).encode(),
                 "scripts/project.py": (ROOT / "guidance/project.py").read_bytes()}
        files.update(extra or {})
        for name, data in files.items():
            path = source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        manifest = {"schema_version": 1, "name": "codex-relay", "version": version,
                    "files": {name: project.sha(data) for name, data in files.items()}}
        (source / "PROVENANCE.json").write_bytes(project.encoded(manifest))
        return source

    @property
    def destination(self):
        return self.consumer / ".agents/skills/codex-relay"

    def snapshot(self):
        return {path.relative_to(self.consumer).as_posix(): path.read_bytes()
                for path in self.consumer.rglob("*") if path.is_file()}

    def call(self, command="install", source=None, flags=(), success=True, installer=None, environment=None):
        completed = subprocess.run([sys.executable, str(installer or ROOT / "guidance/project.py"), command,
            "--source", str(source or self.source), "--target", str(self.consumer), *flags],
            capture_output=True, text=True, env=environment)
        self.assertEqual(completed.returncode == 0, success, completed.stdout + completed.stderr)
        return completed

    def install(self, **kwargs):
        return self.call(flags=("--apply", "--bootstrap"), **kwargs)

    def test_plan_has_diff_without_changing_any_bytes(self):
        before = self.snapshot()
        result = self.call(flags=("--bootstrap", "--diff"))
        self.assertIn("+original", result.stdout)
        self.assertEqual(before, self.snapshot())

    def test_install_repeat_update_rollback_remove_preserve_local_content(self):
        self.install()
        installed = self.snapshot()
        self.assertEqual(json.loads(self.install().stdout)["changes"], [])
        self.assertEqual(installed, self.snapshot())
        (self.destination / "local-overlay.md").write_text("local overlay")
        next_source = self.make_source("two", "0.2.0", "updated", {"references/new.md": b"new reference"})
        self.install(source=next_source)
        self.assertIn("updated", (self.destination / "SKILL.md").read_text())
        self.install()
        self.assertFalse((self.destination / "references/new.md").exists())
        self.assertEqual((self.destination / "local-overlay.md").read_text(), "local overlay")
        self.call("remove", flags=("--apply",))
        self.assertEqual((self.consumer / "AGENTS.md").read_bytes(), self.agents)
        self.assertEqual((self.destination / "local-overlay.md").read_text(), "local overlay")
        self.assertEqual((self.consumer / ".agents/skills/local-skill/SKILL.md").read_text(), "local skill")
        self.assertFalse((self.destination / "SKILL.md").exists())

    def test_managed_drift_stops_update_and_removal_before_mutation(self):
        self.install()
        (self.destination / "SKILL.md").write_text("my edit")
        before = self.snapshot()
        self.install(success=False)
        self.call("remove", flags=("--apply",), success=False)
        self.assertEqual(before, self.snapshot())

    def test_foreign_target_collision_preserves_everything(self):
        self.destination.mkdir()
        (self.destination / "SKILL.md").write_text("unmanaged")
        before = self.snapshot()
        self.install(success=False)
        self.assertEqual(before, self.snapshot())

    def test_duplicate_skill_name_at_other_local_path_is_preserved_and_refused(self):
        path = self.consumer / ".agents/skills/local-skill/SKILL.md"
        for name in ("codex-relay", "codex-relay # local adapter", '"codex-relay" # comment',
                     "'codex-relay' # comment", '"\\u0063odex-relay" # escaped scalar'):
            with self.subTest(name=name):
                path.write_text("---\nname: " + name + "\ndescription: my existing adapter\n---\nlocal")
                before = self.snapshot()
                self.install(success=False)
                self.assertEqual(before, self.snapshot())

    def test_corrupt_ownership_suffix_cannot_delete_user_agents(self):
        self.install()
        path = self.destination / project.RECEIPT
        receipt = json.loads(path.read_bytes())
        receipt["bootstrap_suffix_hex"] = (self.consumer / "AGENTS.md").read_bytes().hex()
        path.write_bytes(project.encoded(receipt))
        before = self.snapshot()
        self.call("remove", flags=("--apply",), success=False)
        self.assertEqual(before, self.snapshot())

    def test_new_version_cannot_overwrite_unowned_added_path(self):
        self.install()
        (self.destination / "new.md").write_text("local")
        next_source = self.make_source("two", "0.2.0", "updated", {"new.md": b"managed"})
        before = self.snapshot()
        self.install(source=next_source, success=False)
        self.assertEqual(before, self.snapshot())

    def test_corrupt_source_and_unsafe_manifest_cannot_write(self):
        (self.source / "SKILL.md").write_text("drift")
        before = self.snapshot()
        self.install(success=False)
        self.assertEqual(before, self.snapshot())
        for name in ("../outside", "/outside", "C:/outside", "x\\outside"):
            manifest = {"schema_version": 1, "name": "codex-relay", "version": "0.1.0", "files": {name: "0" * 64}}
            (self.source / "PROVENANCE.json").write_bytes(project.encoded(manifest))
            self.install(success=False)
            self.assertEqual(before, self.snapshot())

    def test_malformed_or_drifted_bootstrap_preserves_bytes(self):
        (self.consumer / "AGENTS.md").write_bytes(self.agents + project.START)
        before = self.snapshot()
        self.install(success=False)
        self.assertEqual(before, self.snapshot())
        (self.consumer / "AGENTS.md").write_bytes(self.agents)
        self.install()
        path = self.consumer / "AGENTS.md"
        path.write_bytes(path.read_bytes().replace(b"Live project", b"Local project"))
        before = self.snapshot()
        self.call("remove", flags=("--apply",), success=False)
        self.assertEqual(before, self.snapshot())

    def test_exact_legacy_bootstrap_upgrades_and_removes_without_touching_local_bytes(self):
        self.install()
        path = self.consumer / 'AGENTS.md'
        receipt_path = self.destination / project.RECEIPT
        receipt = json.loads(receipt_path.read_bytes())
        suffix = bytes.fromhex(receipt['bootstrap_suffix_hex'])
        legacy_suffix = suffix.replace(project.BLOCK, project.LEGACY_BLOCK)
        path.write_bytes(path.read_bytes().removesuffix(suffix) + legacy_suffix)
        receipt['bootstrap_suffix_hex'] = legacy_suffix.hex()
        receipt_path.write_bytes(project.encoded(receipt))
        self.install()
        self.assertIn(project.BLOCK, path.read_bytes())
        self.assertNotIn(project.LEGACY_BLOCK, path.read_bytes())
        self.call('remove', flags=('--apply',))
        self.assertEqual(path.read_bytes(), self.agents)

    def test_no_bootstrap_keeps_existing_agents_byte_identical(self):
        self.call(flags=("--apply",))
        self.assertEqual((self.consumer / "AGENTS.md").read_bytes(), self.agents)
        self.call("remove", flags=("--apply",))
        self.assertEqual((self.consumer / "AGENTS.md").read_bytes(), self.agents)

    def test_generated_agents_removed_only_when_owned_and_unchanged(self):
        (self.consumer / "AGENTS.md").unlink()
        self.install()
        self.call("remove", flags=("--apply",))
        self.assertFalse((self.consumer / "AGENTS.md").exists())

    def test_symlink_escape_is_refused_without_following_or_writing(self):
        outside = self.root / "outside"
        outside.mkdir()
        try:
            self.destination.symlink_to(outside, target_is_directory=True)
        except OSError:
            self.skipTest("This platform cannot create symlinks without additional privilege")
        self.install(success=False)
        self.assertEqual(list(outside.iterdir()), [])

    def test_committed_standalone_installs_offline_updates_rolls_back_and_preserves_drift(self):
        metadata = json.loads((ROOT / "guidance/source.json").read_bytes())
        source = ROOT / "guidance/artifacts/standalone" / metadata["name"]
        info, expected = project.manifest_files(source)
        self.assertEqual(info["version"], metadata["version"])
        installer = source / "scripts/project.py"
        # The exported installer runs with no VibeVM or other executable on PATH.
        environment = dict(os.environ, PATH=str(self.root / "empty-executable-path"))
        self.install()
        overlay = self.destination / "local-overlay.md"
        overlay.write_bytes(b"Owner overlay\n")
        self.install(source=source, installer=installer, environment=environment)
        for name, data in expected.items():
            self.assertEqual((self.destination / name).read_bytes(), data, name)
        self.assertEqual(json.loads(self.install(source=source, installer=installer,
                                               environment=environment).stdout)["changes"], [])
        self.install(installer=installer, environment=environment)
        self.assertEqual((self.destination / "SKILL.md").read_bytes(), (self.source / "SKILL.md").read_bytes())
        self.assertFalse((self.destination / "references/shared").exists())
        self.install(source=source, installer=installer, environment=environment)
        protocol = self.destination / "references/shared/vibevm/vibespecs/protocols/task-handoff.md"
        self.assertTrue(protocol.is_file())
        original = protocol.read_bytes()
        protocol.write_bytes(original + b"\nLocal protocol edit to preserve.\n")
        before = self.snapshot()
        self.install(installer=installer, environment=environment, success=False)
        self.call("remove", installer=installer, environment=environment, flags=("--apply",), success=False)
        self.assertEqual(before, self.snapshot())
        protocol.write_bytes(original)
        self.call("remove", installer=installer, environment=environment, flags=("--apply",))
        self.assertEqual((self.consumer / "AGENTS.md").read_bytes(), self.agents)
        self.assertEqual(overlay.read_bytes(), b"Owner overlay\n")
        self.assertEqual((self.consumer / ".agents/skills/local-skill/SKILL.md").read_text(), "local skill")


class GeneratedTests(unittest.TestCase):
    def test_export_binding_covers_relay_package_and_redistribution_metadata(self):
        binding, = json.loads((ROOT / "vibe-publisher.json").read_bytes())["packages"]
        files = builder.inventory(ROOT / binding["root"])
        self.assertCountEqual(binding["files"], files)
        provenance = json.loads(files["skill/PROVENANCE.json"])
        licenses = json.loads(files["LICENSES.json"])
        self.assertEqual(binding["coordinate"], licenses["package"])
        shared = licenses["components"][1]
        slot = ("vibevm/vibedeps/" + provenance["shared_coordinate"].replace("/", ".")
                + "/" + provenance["shared_version"])
        self.assertEqual(shared["paths"], [slot + "/**"])
        self.assertEqual(shared["license_files"], [slot + "/LICENSE"])
        self.assertTrue(files[slot + "/LICENSE"].strip())
        for key in ("source_revision", "distribution_revision"):
            self.assertEqual(shared[key], provenance["shared_" + key])

    def build_fixture(self):
        storage = ROOT / ".vibe"
        storage.mkdir(exist_ok=True)
        temporary = tempfile.TemporaryDirectory(prefix="relay-guidance-test-", dir=storage)
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        files = {name: builder.read_file(ROOT, name) for name in (
            "scripts/build-relay-guidance.py", "guidance/source.json", "guidance/project.py",
            "guidance/licenses.json", "LICENSE", "deploy/workflows/contract.json", "toolchain/vibevm.json")}
        for relative in ("packages/codex-relay/skill", "guidance/dependency-closure", "guidance/artifacts"):
            files.update({str(Path(relative) / name): data
                          for name, data in builder.inventory(ROOT / relative).items()})
        # A project policy graph differs from the frozen Relay delivery closure.
        # The old root slot is deliberately absent; native acquisition owns it.
        files["vibe.toml"] = b'[requires.packages]\n"org.jresearch.ai/development-governance" = "=7.0.0"\n'
        files["vibevm/vibedeps/org.jresearch.ai.development-governance/7.0.0/consumer.txt"] = b"Native Shared 7\n"
        builder.materialize(files, root)
        return root

    def test_source_tree_contract_build_is_offline_and_needs_no_branch_commit_object(self):
        root = self.build_fixture()
        with patch.object(builder.subprocess, "check_output", side_effect=AssertionError("Unexpected Git lookup")):
            self.assertEqual(builder.build(root, check=True)["guidance"], "PASS")
        provenance = json.loads((root / "guidance/artifacts/vpm/skill/PROVENANCE.json").read_text())
        self.assertEqual(provenance["contract_source"], "source-tree")
        self.assertEqual(provenance["contract_revision_role"], "accepted-baseline")
        source = root / "deploy/workflows/contract.json"
        self.assertEqual(provenance["source_files"]["deploy/workflows/contract.json"],
                         hashlib.sha256(source.read_bytes()).hexdigest())
        schema = json.loads(source.read_text())
        schema["description"] = "Changed source-tree contract fixture"
        source.write_text(json.dumps(schema))
        report = builder.build(root, check=True)
        self.assertEqual(report["guidance"], "FAIL")
        self.assertIn("vpm/skill/references/product/contract.json", report["changed"])

    def test_project_shared_update_preserves_every_frozen_delivery_byte(self):
        root = self.build_fixture()
        old_slot = root / "vibevm/vibedeps/org.jresearch.ai.development-governance/5.0.0"
        native_before = builder.inventory(root / "vibevm/vibedeps")
        artifacts_before = builder.inventory(root / "guidance/artifacts")
        self.assertFalse(old_slot.exists())
        self.assertEqual(builder.build(root, check=True)["guidance"], "PASS")
        self.assertEqual(builder.build(root)["changed"], [])
        self.assertEqual(builder.inventory(root / "guidance/artifacts"), artifacts_before)
        self.assertEqual(builder.inventory(root / "vibevm/vibedeps"), native_before)
        self.assertFalse(old_slot.exists())
        provenance = json.loads(artifacts_before["standalone/codex-relay/PROVENANCE.json"])
        self.assertEqual(provenance["shared_version"], "12.1.0")
        self.assertEqual(provenance["shared_requirement"], ">=12.1.0")
        self.assertEqual(provenance["source_files"]["scripts/build-relay-guidance.py"],
                         hashlib.sha256((root / "scripts/build-relay-guidance.py").read_bytes()).hexdigest())

    def test_project_builder_rejects_stale_license_identity_before_changing_outputs(self):
        root = self.build_fixture()
        path = root / "guidance/licenses.json"
        original = json.loads(path.read_text())
        before = builder.inventory(root / "guidance/artifacts")
        for field, value in (("package", "org.jresearch.ai/other"), ("version", "8.0.0"),
                             ("license", "other"), ("contract_revision", "0" * 40)):
            with self.subTest(field=field):
                metadata = json.loads(json.dumps(original))
                if field == "contract_revision":
                    metadata["components"][0][field] = value
                else:
                    metadata[field] = value
                path.write_text(json.dumps(metadata))
                for check in (True, False):
                    with self.assertRaisesRegex(ValueError, "License metadata differs"):
                        builder.build(root, check=check)
                self.assertEqual(builder.inventory(root / "guidance/artifacts"), before)

    def test_project_builder_rejects_changed_frozen_shared_input(self):
        root = self.build_fixture()
        snapshot = root / ("guidance/dependency-closure/vibevm/vibedeps/"
                           "org.jresearch.ai.development-governance/12.1.0/README.md")
        before = builder.inventory(root / "guidance/artifacts")
        snapshot.write_bytes(snapshot.read_bytes() + b"\nChanged snapshot\n")
        with self.assertRaisesRegex(ValueError, "Shared distribution bytes differ"):
            builder.build(root)
        self.assertEqual(builder.inventory(root / "guidance/artifacts"), before)

    def test_project_builder_exposes_product_changes_and_preserves_unknown_outputs(self):
        root = self.build_fixture()
        source = root / "packages/codex-relay/skill/SKILL.md"
        source.write_bytes(source.read_bytes() + b"\nChanged product source\n")
        before = builder.inventory(root / "guidance/artifacts")
        report = builder.build(root, check=True)
        self.assertEqual(report["guidance"], "FAIL")
        self.assertIn("standalone/codex-relay/SKILL.md", report["changed"])
        self.assertIn("vpm/skill/PROVENANCE.json", report["changed"])
        self.assertEqual(builder.inventory(root / "guidance/artifacts"), before)
        unknown = root / "guidance/artifacts/local-notes.txt"
        unknown.write_bytes(b"Preserve local notes\n")
        with self.assertRaisesRegex(ValueError, "Preserve unexpected guidance artifacts"):
            builder.build(root)
        self.assertEqual(builder.inventory(root / "guidance/artifacts"),
                         {**before, "local-notes.txt": b"Preserve local notes\n"})
        unknown.unlink()
        self.assertIn("standalone/codex-relay/SKILL.md", builder.build(root)["changed"])
        self.assertEqual(builder.build(root, check=True)["guidance"], "PASS")

    def test_current_semantics_reconcile_frozen_legacy_bundle_without_rewriting_it(self):
        # The retained artifact demonstrates the actual old obligation, rather than
        # treating a modern resolver refusal as evidence of semantic incompatibility.
        old = ROOT / "vibevm/vibepacks/org.jresearch.ai/codex-relay/v6.1.0"
        old_info = json.loads((old / "skill/PROVENANCE.json").read_text())
        old_workflow = " ".join((old / "skill/references/workflow.md").read_text().split())
        self.assertEqual(old_info["shared_requirement"], ">=2.5.0")
        self.assertEqual(old_info["shared_version"], "5.0.0")
        self.assertIn("including a later expressly authorized Apply", old_workflow)
        self.assertIn("Closure requires effective `close-authorized`", old_workflow)
        shared = ROOT / "vibevm/vibedeps/org.jresearch.ai.development-governance/12.5.2"
        handoff = " ".join((shared / "vibevm/vibespecs/protocols/task-handoff.md").read_text().split())
        self.assertIn("closes on successful merge of the designated completing PR", handoff)
        self.assertIn("close-on-final-result` (equivalently `close-authorized`)", handoff)
        self.assertIn("close-on-condition` (equivalently `keep-open`)", handoff)
        self.assertIn("without another owner-choice prompt, policy-change Decision", handoff)
        current = json.loads((ROOT / "guidance/source.json").read_text())
        self.assertEqual((current["version"], current["shared_requirement"], current["shared_version"]),
                         ("13.0.0", ">=12.1.0", "12.1.0"))
        workflow = " ".join((ROOT / "packages/codex-relay/skill/references/workflow.md").read_text().split())
        self.assertIn("required Apply/publication, migration or other agreed work remains", workflow)
        self.assertIn("original frozen source, permissions and result/recovery contract", " ".join((ROOT / "packages/codex-relay/skill/references/compatibility.md").read_text().split()))
        self.assertNotIn("Closure requires effective `close-authorized`", workflow)
        self.assertIn('<a id="RA-007"></a>', (shared / "vibevm/vibespecs/protocols/requirement-authority.md").read_text())

    def test_generated_forms_preserve_product_bytes_and_distinct_protocol_sources(self):
        completed = subprocess.run([sys.executable, str(ROOT / "scripts/build-relay-guidance.py"), "--check"],
                                   capture_output=True, text=True)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        standalone = ROOT / "guidance/artifacts/standalone/codex-relay"
        package = ROOT / "guidance/artifacts/vpm/skill"
        standalone_info, files = project.manifest_files(standalone)
        native_info = json.loads((package / "PROVENANCE.json").read_bytes())
        native = {name: (package / name).read_bytes() for name in native_info["files"]}
        for name, data in native.items():
            self.assertEqual(hashlib.sha256(data).hexdigest(), native_info["files"][name], name)
        self.assertEqual(standalone_info["delivery_form"], "standalone")
        self.assertEqual(native_info["delivery_form"], "vpm")
        self.assertEqual(native_info["protocol_source"], "consumer-vibe-lock")
        self.assertFalse(any(name.startswith("references/shared/") for name in native))
        shared = {name: data for name, data in files.items() if name.startswith("references/shared/")}
        self.assertTrue(shared)
        expected_native_names = set(files) - set(shared) - {"PROVENANCE.json", "scripts/project.py"}
        self.assertEqual(set(native), expected_native_names)
        for name in expected_native_names - {"references/shared-protocols.md"}:
            self.assertEqual(files[name], native[name], name)
        native_route = native["references/shared-protocols.md"].decode()
        self.assertIn("vibe.lock", native_route)
        self.assertIn("<locked-version>", native_route)
        self.assertNotIn("references/shared/", native_route)
        self.assertIn("shared/vibevm/vibespecs/protocols/", files["references/shared-protocols.md"].decode())
        self.assertEqual(files["LICENSE"], (ROOT / "LICENSE").read_bytes())
        for path in (ROOT / "packages/codex-relay/skill").rglob("*"):
            if path.is_file():
                relative = path.relative_to(ROOT / "packages/codex-relay/skill")
                artifact = package if relative.as_posix() == "references/shared-protocols.md" else standalone
                self.assertEqual(path.read_bytes(), (artifact / relative).read_bytes())


if __name__ == "__main__":
    unittest.main()
