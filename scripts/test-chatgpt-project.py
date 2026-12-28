#!/usr/bin/env python3
"""Offline Relay consumer integration tests for the selected shared projector.

HEAD is captured once as a committed test snapshot, not inferred owner acceptance.
Candidate binding/custom/output are exercised against that explicit snapshot.
Fixtures and local commits stay in temporary directories; no network or live
ChatGPT Settings/Sources evidence is obtained by this suite.
"""
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import tomllib
import unittest


ROOT = Path(__file__).resolve().parents[1]
GENERATOR = ROOT / "vibevm/vibedeps/org.jresearch.ai.development-governance/12.5.2/tools/chatgpt/project.py"
SPEC = importlib.util.spec_from_file_location("shared_chatgpt_project", GENERATOR)
PROJECTOR = importlib.util.module_from_spec(SPEC)
# The installed slot is verified as a complete immutable file set.
previous_bytecode_setting = sys.dont_write_bytecode
try:
    sys.dont_write_bytecode = True
    SPEC.loader.exec_module(PROJECTOR)
finally:
    sys.dont_write_bytecode = previous_bytecode_setting
ANCHOR = "https://github.com/jresearchsoftware/codex-relay/issues/101"


def git(root, *args):
    return subprocess.run(["git", "-C", str(root), *args], check=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout


class RelayChatGPTProjectTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.revision = git(ROOT, "rev-parse", "HEAD^{commit}").decode().strip()
        cls.binding = json.loads((ROOT / "chatgpt/binding.json").read_text())
        cls.custom = (ROOT / "chatgpt/custom.md").read_text()
        cls.instructions = (ROOT / "chatgpt/instructions.md").read_bytes()
        # Export only committed native/project inputs, excluding dirty candidates
        # and lifecycle state. No checkout, fetch or repository config is changed.
        cls.archive = git(ROOT, "archive", cls.revision, "AGENTS.md", "vibe.toml", "vibe.lock",
                          "vibevm/vibespecs/boot", "vibevm/vibedeps",
                          *cls.binding["local_sources"])

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="relay-chatgpt-test-")
        self.addCleanup(temporary.cleanup)
        self.temporary = Path(temporary.name)
        self.root = self.temporary / "consumer"
        self.directory = self.root / "chatgpt"
        self.directory.mkdir(parents=True)
        self.binding_path = self.directory / "binding.json"
        self.write_binding(self.binding)
        (self.directory / "custom.md").write_text(self.custom)
        (self.directory / "instructions.md").write_bytes(self.instructions)

    def write_binding(self, binding):
        self.binding_path.write_text(json.dumps(binding, indent=2) + "\n")

    def maintain(self, source=ROOT, revision=None, update=False):
        return PROJECTOR.maintain(self.root, self.binding_path, source,
                                  revision or self.revision, ANCHOR, update)

    def cli(self, action, *extra, source=ROOT, revision=None):
        command = [sys.executable, str(GENERATOR), action,
                   "--repository", str(self.root), "--binding", "chatgpt/binding.json"]
        if action != "compare":
            command += ["--source-repository", str(source), "--accepted-sha",
                        revision or self.revision, "--authority-anchor", ANCHOR]
        return subprocess.run(command + list(extra), stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, text=True)

    def snapshot(self, name="source"):
        source = self.temporary / name
        source.mkdir()
        with tarfile.open(fileobj=io.BytesIO(self.archive)) as archive:
            for item in archive:
                if item.isfile():
                    path = source / item.name
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(archive.extractfile(item).read())
        git(source, "init", "--quiet")
        revision = self.commit(source)
        self.assertEqual(git(source, "status", "--porcelain"), b"")
        self.assertFalse((source / ".vibe").exists())
        return source, revision

    def commit(self, source):
        git(source, "add", "--all")
        git(source, "-c", "user.name=Relay Test Fixture", "-c",
            "user.email=fixture@example.invalid", "-c", "commit.gpgsign=false",
            "-c", "core.hooksPath=/dev/null", "commit", "--quiet", "-m", "Test snapshot")
        return git(source, "rev-parse", "HEAD").decode().strip()

    def test_real_relay_binding_reproduces_complete_desired_output(self):
        self.assertEqual(self.binding["repository"], "jresearchsoftware/codex-relay")
        self.assertEqual(self.binding["native"], "materialized")
        self.assertFalse(self.binding["cache_enabled"])
        artifacts = PROJECTOR.project(ROOT, self.binding, self.custom, self.revision, ANCHOR)
        self.assertEqual(artifacts, {"instructions.md": self.instructions})
        text = self.instructions.decode()
        self.assertLess(len(text), self.binding["character_budget"])
        self.assertTrue(text.startswith(PROJECTOR.MARKER))
        self.assertIn("/blob/main/AGENTS.md", text)
        self.assertNotIn(self.revision, text)
        self.assertFalse((ROOT / "chatgpt/receipt.json").exists())

    def test_custom_edit_check_update_and_no_op_do_not_rewrite_unchanged_bytes(self):
        path = self.directory / "instructions.md"
        timestamp = 1_600_000_000_123_456_789
        os.utime(path, ns=(timestamp, timestamp))
        initial = path.stat().st_mtime_ns
        for action in ("check", "update"):
            result = self.cli(action)
            self.assertEqual(result.returncode, 0, result.stderr)
            status = json.loads(result.stdout)
            self.assertEqual(status["schema"], 4)
            self.assertEqual(status["effective_content"], "NO_OP")
            self.assertEqual(status["sources"], "DISABLED")
            self.assertFalse(status["live_settings_verified"])
            self.assertEqual(path.stat().st_mtime_ns, initial)
        custom = self.directory / "custom.md"
        custom.write_text(self.custom + "\nTemporary consumer instruction.\n")
        result = self.cli("check")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(json.loads(result.stdout)["instructions"], "CHANGED")
        self.assertEqual(path.read_bytes(), self.instructions)
        result = self.cli("update")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["instructions"], "CHANGED")
        self.assertIn(b"Temporary consumer instruction.", path.read_bytes())
        os.utime(path, ns=(timestamp, timestamp))
        result = self.cli("update")
        self.assertEqual(result.returncode, 0, result.stderr)
        status = json.loads(result.stdout)
        self.assertEqual(status["instructions"], "NO_OP")
        self.assertIn("earlier changed-text reconciliation obligation", status["application"])
        self.assertEqual(path.stat().st_mtime_ns, initial)

    def test_optional_sources_are_exact_snapshots_and_cache_only_changes(self):
        binding = dict(self.binding, cache_enabled=True, cache_selection=["AGENTS.md"])
        self.write_binding(binding)
        path = self.directory / "instructions.md"
        initial = path.stat().st_mtime_ns
        source = PROJECTOR.Snapshot(ROOT, self.revision)
        for selection in (["AGENTS.md"], ["AGENTS.md", self.binding["local_sources"][0]]):
            with self.subTest(selection=selection):
                binding["cache_selection"] = selection
                self.write_binding(binding)
                status, changed = self.maintain(update=True)
                self.assertTrue(changed)
                self.assertEqual(status["instructions"], "NO_OP")
                self.assertEqual(status["sources"], "CHANGED")
                self.assertFalse(status["live_settings_verified"])
                self.assertIn("unchanged Instructions require no new application", status["application"])
                self.assertEqual(path.stat().st_mtime_ns, initial)
                manifest = json.loads((self.directory / "sources-manifest.json").read_bytes())
                self.assertEqual(manifest["kind"], "optional-source-cache")
                self.assertEqual(manifest["accepted_sha"], self.revision)
                self.assertEqual(manifest["authority_anchor"], ANCHOR)
                self.assertEqual(manifest["files"], {
                    name: hashlib.sha256(source.read(name)).hexdigest() for name in selection})
                cache = (self.directory / "sources.md").read_bytes()
                for name in selection:
                    self.assertIn(source.read(name), cache)
                    self.assertIn(("/blob/" + self.revision + "/" + name).encode(), cache)
        # Disabling the optional cache only removes its two outputs.
        unrelated = self.directory / "owner-notes.md"
        unrelated.write_text("Preserve this owner file.\n")
        self.write_binding(self.binding)
        status, changed = self.maintain(update=True)
        self.assertTrue(changed)
        self.assertEqual(status["instructions"], "NO_OP")
        self.assertFalse((self.directory / "sources.md").exists())
        self.assertFalse((self.directory / "sources-manifest.json").exists())
        self.assertEqual(unrelated.read_text(), "Preserve this owner file.\n")
        self.assertEqual(path.stat().st_mtime_ns, initial)
        self.assertFalse(self.maintain()[1])

    def test_clean_native_snapshot_and_dirty_worktree_use_explicit_committed_revision(self):
        source, revision = self.snapshot()
        lock = tomllib.loads((source / "vibe.lock").read_text())
        packages = {package["name"]: package for package in lock["package"]}
        relay, shared = packages["codex-relay"], packages["development-governance"]
        # Inspect the materializer's recorded edge and selected routes; this is
        # not another version-range solver or a substitute for VibeVM qualification.
        self.assertIn("org.jresearch.ai/development-governance@=" + shared["version"],
                      relay["dependencies"])
        relay_slot = "vibevm/vibedeps/org.jresearch.ai.codex-relay/" + relay["version"]
        relay_manifest = tomllib.loads((source / relay_slot / "vibe.toml").read_text())
        self.assertIn("org.jresearch.ai/development-governance",
                      relay_manifest["requires"]["packages"])
        root_manifest = tomllib.loads((source / "vibe.toml").read_text())
        self.assertEqual(root_manifest["requires"]["packages"]
                         ["org.jresearch.ai/development-governance"]["version"],
                         "=" + shared["version"])
        routes = tomllib.loads((source / PROJECTOR.INDEX).read_text())["entry"]
        self.assertTrue(any(entry["path"].startswith(relay_slot + "/") for entry in routes))
        self.assertTrue(any(entry["path"].startswith(
            "vibevm/vibedeps/org.jresearch.ai.development-governance/" + shared["version"] + "/")
                            for entry in routes))
        status, changed = self.maintain(source, revision)
        self.assertFalse(changed)
        self.assertEqual(status["instructions"], "NO_OP")
        (source / "AGENTS.md").write_text("Uncommitted candidate guidance.\n")
        route = tomllib.loads((source / PROJECTOR.INDEX).read_text())["entry"][0]["path"]
        (source / route).unlink()
        self.assertTrue(git(source, "status", "--porcelain"))
        self.assertFalse(self.maintain(source, revision)[1])
        self.assertEqual(PROJECTOR.project(source, self.binding, self.custom, revision, ANCHOR),
                         {"instructions.md": self.instructions})

    def test_changed_committed_native_route_keeps_instructions_and_refreshes_selected_cache(self):
        source, previous = self.snapshot()
        route = "vibevm/vibespecs/boot/90-user.md"
        binding = dict(self.binding, cache_enabled=True, cache_selection=[route])
        self.write_binding(binding)
        self.maintain(source, previous, update=True)
        instructions = self.directory / "instructions.md"
        original_mtime = instructions.stat().st_mtime_ns
        old_cache = (self.directory / "sources.md").read_bytes()
        path = source / route
        path.write_bytes(path.read_bytes() + b"\nChanged native routing fixture.\n")
        current = self.commit(source)
        self.assertNotEqual(previous, current)
        # A source-only change validates against the new explicit snapshot even
        # when the effective Instructions remain unchanged.
        self.write_binding(self.binding)
        self.assertEqual(PROJECTOR.project(source, self.binding, self.custom, current, ANCHOR),
                         {"instructions.md": self.instructions})
        self.write_binding(binding)
        status, changed = self.maintain(source, current, update=True)
        self.assertTrue(changed)
        self.assertEqual(status["instructions"], "NO_OP")
        self.assertEqual(status["sources"], "CHANGED")
        self.assertFalse(status["live_settings_verified"])
        self.assertEqual(instructions.stat().st_mtime_ns, original_mtime)
        self.assertEqual(instructions.read_bytes(), self.instructions)
        self.assertNotEqual((self.directory / "sources.md").read_bytes(), old_cache)
        manifest = json.loads((self.directory / "sources-manifest.json").read_bytes())
        self.assertEqual(manifest["accepted_sha"], current)
        self.assertEqual(manifest["files"][route], hashlib.sha256(path.read_bytes()).hexdigest())
        self.assertFalse(self.maintain(source, current)[1])

    def test_committed_invalid_native_inputs_refuse_even_when_instructions_would_be_identical(self):
        mutations = ("lock-schema", "index-schema", "receipt-hash", "lock-identity", "missing-route")
        for mutation in mutations:
            with self.subTest(mutation=mutation):
                source, _ = self.snapshot(mutation)
                index = tomllib.loads((source / PROJECTOR.INDEX).read_text())
                native_route = next(entry["path"] for entry in index["entry"]
                                    if entry["path"].startswith("vibevm/vibedeps/"))
                slot = "/".join(native_route.split("/")[:4])
                if mutation == "missing-route":
                    (source / native_route).unlink()
                    expected = "Missing accepted source"
                else:
                    if mutation == "lock-schema":
                        path, before, after = source / "vibe.lock", "schema_version = 7", "schema_version = 6"
                        expected = "Unsupported native lock schema"
                    elif mutation == "index-schema":
                        path, before, after = source / PROJECTOR.INDEX, "schema = 1", "schema = 2"
                        expected = "Unsupported native INDEX schema"
                    elif mutation == "lock-identity":
                        path = source / "vibe.lock"
                        before = tomllib.loads(path.read_text())["package"][0]["content_hash"]
                        after, expected = "sha256:" + "0" * 64, "Lock/slot identity mismatch"
                    else:
                        path = source / slot / ".vibe-slot.toml"
                        before = tomllib.loads(path.read_text())["file"][0]["sha256"]
                        after, expected = "0" * 64, "Materialized file differs from native receipt"
                    original = path.read_text()
                    self.assertIn(before, original)
                    path.write_text(original.replace(before, after, 1))
                revision = self.commit(source)
                with self.assertRaisesRegex(ValueError, expected):
                    self.maintain(source, revision, update=True)
                self.assertEqual((self.directory / "instructions.md").read_bytes(), self.instructions)
                if mutation == "missing-route":
                    result = self.cli("check", source=source, revision=revision)
                    self.assertEqual(result.returncode, 2)
                    self.assertIn(expected, result.stderr)

    def test_outcome_handoff_uses_shared_section_only_in_orchestration_review(self):
        text = self.instructions.decode()
        self.assertEqual(text.count("## Outcome handoff\n"), 1)
        self.assertEqual(text.count("in-scope bare Outcome link as a handoff"), 1)
        self.assertNotIn("bare Outcome", self.custom)
        for clause in ("only where accepted project guidance adopts the Task/Outcome workflow",
                       "unless explicitly framed for discussion",
                       "Reconcile exact result, current authority and existing effects",
                       "Prevent duplicate publication and terminal replay",
                       "through to completion or a concrete blocker",
                       "Skip routine prompts and reconfirmation",
                       "Direct/Deliberative strategy, independent actor and exact-head boundaries",
                       "Pending required CI gates dependent acceptance/integration",
                       "Continue available independent work and recheck when useful",
                       "report the exact remaining condition and action"):
            self.assertIn(clause, text)
        preview = {**self.binding, "mode": "read-only-preview", "permissions": ["discussion", "assessment"]}
        artifacts = PROJECTOR.project(ROOT, preview, self.custom, self.revision, ANCHOR)
        preview_text = artifacts["instructions.md"].decode()
        self.assertIn("Client mode: read-only-preview", preview_text)
        self.assertNotIn("## Outcome handoff", preview_text)

    def test_owner_export_comparison_is_exact_read_only_and_never_live_proof(self):
        path = self.directory / "instructions.md"
        before = path.stat().st_mtime_ns
        exported = self.temporary / "owner-export.md"
        for format_name in ("raw", "fenced"):
            with self.subTest(format=format_name):
                content = self.instructions
                if format_name == "fenced":
                    content = b"```markdown\n" + content + b"```\n"
                exported.write_bytes(content)
                result = self.cli("compare", "--live-export", str(exported),
                                  "--live-format", format_name)
                self.assertEqual(result.returncode, 0, result.stderr)
                status = json.loads(result.stdout)
                self.assertEqual(status["comparison"], "NO_OP")
                self.assertFalse(status["live_settings_verified"])
                self.assertEqual(status["baseline_provenance"], "owner-supplied export; UI unverified")
                self.assertEqual(exported.read_bytes(), content)
        exported.write_bytes(self.instructions + b"\nUnknown live owner rule.\n")
        result = self.cli("compare", "--live-export", str(exported))
        self.assertEqual(result.returncode, 0, result.stderr)
        status = json.loads(result.stdout)
        self.assertEqual(status["comparison"], "CHANGED")
        self.assertFalse(status["live_settings_verified"])
        self.assertIn("Unknown live owner rule.", status["diff"])
        self.assertEqual(path.read_bytes(), self.instructions)
        self.assertEqual(path.stat().st_mtime_ns, before)
        self.assertIn(b"Unknown live owner rule.", exported.read_bytes())


class SmallImprovementPlanningGuidanceTests(unittest.TestCase):
    """Compact bootstrap routes the full local policy rather than copying it."""

    def test_standing_inclusion_and_native_scope_are_visible_in_both_forms(self):
        for name in ("custom.md", "instructions.md"):
            text = (ROOT / "chatgpt" / name).read_text()
            with self.subTest(surface=name):
                for phrase in (
                    "docs/relay-guidance-ownership.md", "locked Shared 12.5.2",
                    "repo:jresearchsoftware/codex-relay is:issue is:open label:small-improvement",
                    "Apply SI at the first suitable source-changing opportunity",
                    "Include all eligible same-repository candidates, including unrelated topics",
                    "Bind Native scope to the assignment",
                    "Honor exclusions, revocations, prior admissions, approved PRs and protected limits",
                    "Keep unfinished work open and labeled", "Skip analysis-only and unchanged work",
                ):
                    self.assertIn(phrase, text)
        binding = (ROOT / "docs/relay-guidance-ownership.md").read_text()
        self.assertIn("/12.5.2/vibevm/vibespecs/protocols/small-improvements.md", binding)
        self.assertIn("Include both bounded fixes", binding)
        self.assertIn("record the protected candidate's ordinary authorized route", binding)

    def test_settings_and_human_command_rules_preserve_applicability_and_copyback(self):
        for name in ("custom.md", "instructions.md"):
            text = (ROOT / "chatgpt" / name).read_text()
            with self.subTest(surface=name):
                for phrase in (
                    "onboarding/bootstrap and relevant settings decisions",
                    "explicit Yes or No with observed value or unknown",
                    "Reuse unchanged attributable choices",
                    "A package update alone triggers no settings questions or writes",
                    "one paste-safe next action and one coherent status/error copyback for the actual shell",
                    "Batch deterministic commands and stop before judgment, permission or safety changes",
                ):
                    self.assertIn(phrase, text)

    def test_capability_examples_share_existing_route_and_preserve_real_boundaries(self):
        workflow = (ROOT / "packages/codex-relay/skill/references/workflow.md").read_text()
        for clause in ("Assess ChatGPT's orchestration capabilities separately",
                       "A missing connected App does not prove that an authorized",
                       "shell or SSH execution path is unavailable",
                       "CONTRIBUTING.md#execution-environment-and-shell-routing",
                       "An actually missing or unauthorized required path blocks",
                       "cannot replace a required native Reviewer/Writer tool"):
            self.assertIn(clause, workflow)
        examples = (ROOT / "chatgpt/README.md").read_text()
        for example in ("ChatGPT lacks a deployment App; assigned Codex has an already authorized shell/SSH path",
                        "Required Codex transport is actually unavailable or unauthorized"):
            self.assertIn(example, examples)
        for name in ("custom.md", "instructions.md"):
            self.assertIn("Use the Skill's execution-capability distinction and accepted shell routing",
                          (ROOT / "chatgpt" / name).read_text())

    def test_current_bootstrap_routes_bare_links_before_substantive_reads(self):
        text = (ROOT / "chatgpt/instructions.md").read_text()
        for clause in ("For a bare project link with no stated or established purpose",
                       "use its URL or minimal lookup to identify ownership",
                       "If foreign, name both projects and stop",
                       "allow external reads, Issue proposals and contribution PRs",
                       "For explicit foreign controls, hand off the canonical Issue/PR"):
            self.assertIn(clause, text)

    def test_routine_sync_uses_accepted_tip_with_governing_and_result_identities_preserved(self):
        text = (ROOT / "chatgpt/instructions.md").read_text()
        for clause in ("Freeze governing guidance using current owner authority, independent acceptance and Git evidence",
                       "Candidates, projections and caches cannot prove acceptance or repin",
                       "Flag gaps and hold dependent work",
                       "Rely on scoped guarantees. Routine sync uses canonical accepted tips",
                       "Use exact IDs for independent review or reproduction",
                       "is a discovery link, never an acceptance pin",
                       "Refresh live authority/head/checks before dependent action",
                       "Stop actions lacking qualified tools"):
            self.assertIn(clause, text)

    def test_current_bootstrap_routes_native_authority_and_existing_check_obligations(self):
        text = (ROOT / "chatgpt/instructions.md").read_text()
        for clause in ("Trace required CI and optional or unsolicited suites through GH-011 and IR-007/008",
                       "Assess actual optional failures",
                       "Native is default and sole execution route for new Relay work",
                       "existing Controller and standalone assignments, holds and recovery under their original terms",
                       "Native follows current Issue prose and attributable owner choices",
                       "PM maintains agreed requirements",
                       "A clear owner instruction to perform agreed work authorizes execution; discussion/preparation do not",
                       "Use Native role guides for no-PR/multi-PR work, review, corrections and PM integration/completion",
                       "Keep private routing IDs and transcripts out of public records",
                       "reconcile changed effective text after acceptance/integration and before Task completion"):
            self.assertIn(clause, text)
        self.assertLess(len(text), json.loads((ROOT / "chatgpt/binding.json").read_text())["character_budget"])


if __name__ == "__main__":
    unittest.main()
