"""Source contract for Relay's project-scoped native Codex roles."""

import re
import tomllib
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
ROLE_GUIDES = {
    "architect": "architect",
    "bigboss": "bigboss",
    "coordinator": "task-coordinator",
    "developer": "developer",
    "project_manager": "project-manager",
    "reviewer": "reviewer",
}


def test_project_defines_six_distinct_roles_without_profiles():
    role_paths = sorted((ROOT / ".codex/agents").glob("*.toml"))
    roles = {}
    for path in role_paths:
        role = tomllib.loads(path.read_text(encoding="utf-8"))
        assert role["name"] == path.stem
        assert set(role) == {"name", "description", "developer_instructions"}
        roles[role["name"]] = role
    assert roles.keys() == ROLE_GUIDES.keys()
    cards = (ROOT / "docs/codex/role-cards.md").read_text(encoding="utf-8")
    for role, guide in ROLE_GUIDES.items():
        relative_guide = f"docs/codex/{guide}.md"
        instructions = roles[role]["developer_instructions"]
        assert relative_guide in instructions
        assert (ROOT / relative_guide).is_file()
        assert re.search(rf"\]\({guide}\.md\) \| `{role}` \|", cards)


def test_controller_coordinator_entrypoint_keeps_its_compatibility_route():
    controller_source = (ROOT / "controller/src/app-server-team.mjs").read_text(encoding="utf-8")
    assert "docs/codex/coordinator.md" in controller_source
    compat = (ROOT / "docs/codex/coordinator.md").read_text(encoding="utf-8")
    anchor = "#enter-an-admitted-app-server-attempt"
    assert f"(task-coordinator.md{anchor})" in compat
    current = (ROOT / "docs/codex/task-coordinator.md").read_text(encoding="utf-8")
    assert "## Enter an admitted App Server attempt" in current


@pytest.mark.parametrize(
    ("project_binding", "role"),
    [
        pytest.param("Local Windows, other or unknown", "Project Manager", id="windows-local"),
        pytest.param("Debian (Standard or Privileged)", "Task Coordinator", id="debian"),
    ],
)
def test_fresh_unassigned_root_uses_project_binding(project_binding, role):
    guidance = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    startup = guidance.split("## Conversation role at startup\n", 1)[1].split("\n## ", 1)[0]
    defaults = dict(re.findall(r"^\| ([^|]+) \| \[([^\]]+)\]\(docs/codex/[^)]+\) \|$",
                               startup, re.MULTILINE))
    assert defaults[project_binding] == role


def test_explicit_and_resumed_roles_precede_the_fresh_default():
    guidance = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    startup = guidance.split("## Conversation role at startup\n", 1)[1].split("\n## ", 1)[0]
    precedence, defaults = startup.split("| Project environment | Default role |", 1)
    precedence = " ".join(precedence.split())
    assert "Resume the original role and assignment." in precedence
    assert "Preserve explicit initial roles, bound handoffs, Controller admissions" in precedence
    assert "caller-assigned child roles" in precedence
    assert "For a fresh, unassigned Codex Relay root, use the actual project environment." in precedence
    defaults = " ".join(defaults.split())
    assert "A Windows App connected to Debian uses the Debian default." in defaults
    assert "WSL or SSH shell commands leave the role and assignment intact." in defaults
    assert "Role choice grants no execution, access, approval, publication or deployment authority." in defaults


def test_unassigned_task_coordinator_waits_before_workflow_actions():
    guidance = (ROOT / "docs/codex/task-coordinator.md").read_text(encoding="utf-8")
    entry, _ = guidance.split("After accepted boot", 1)
    assert "(../../AGENTS.md#conversation-role-at-startup)" in entry
    entry = " ".join(entry.split())
    assert "Without one explicit work assignment, wait" in entry
    assert "A routine inquiry can be assigned without an Issue" in entry
    assert "including Task selection, launch and re-entry." in entry
