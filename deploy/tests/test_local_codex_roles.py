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
        assert ".agents/skills/codex-relay/SKILL.md" in instructions
        assert "references/roles.md" in instructions
        assert "docs/codex" not in instructions
        assert (ROOT / relative_guide).is_file()
        overlay = (ROOT / relative_guide).read_text(encoding="utf-8")
        assert "packages/codex-relay/skill/references/roles.md" in overlay
        assert "native-workflow.md#route-and-authority" in overlay
        assert re.search(rf"\]\({guide}\.md\) \| `{role}` \|", cards)


def test_retired_controller_has_no_current_role_entrypoint():
    assert not (ROOT / "controller/src/app-server-team.mjs").exists()
    assert not (ROOT / "docs/codex/coordinator.md").exists()
    current = (ROOT / "docs/codex/task-coordinator.md").read_text(encoding="utf-8")
    assert "/blob/aab3981e762ee5188041f4cc836076df5c1ed5cb/docs/codex/task-coordinator.md" in current
    binding = (ROOT / "docs/codex/native-workflow.md").read_text(encoding="utf-8")
    assert "No fresh Controller route" in binding
    assert "legacy-retirement.md" in binding


@pytest.mark.parametrize(
    ("project_binding", "role"),
    [
        pytest.param("Local Windows, other or unknown", "Project Manager", id="windows-local"),
        pytest.param("Debian (Standard or Privileged)", "Task Coordinator", id="debian"),
    ],
)
def test_fresh_unassigned_root_uses_project_binding(project_binding, role):
    guidance = " ".join((ROOT / "AGENTS.md").read_text(encoding="utf-8").split())
    if role == "Task Coordinator":
        assert "Debian (Standard or Privileged) defaults to [Task Coordinator]" in guidance
    else:
        assert "local Windows, other or unknown environments default to [Project Manager]" in guidance


def test_explicit_and_resumed_roles_precede_the_fresh_default():
    guidance = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    startup = " ".join(guidance.split("## Conversation role at startup\n", 1)[1].split("\n## ", 1)[0].split())
    precedence, defaults = startup.split("For a fresh unassigned root", 1)
    assert "Preserve explicit initial roles, bound handoffs and caller-assigned child roles" in precedence
    assert "A Windows App connected to Debian uses the Debian default." in defaults
    assert "Shell transport does not change the role." in defaults
    assert "A role grants no execution, access, publication, approval, deployment, merge or closure authority." in defaults


def test_unassigned_task_coordinator_waits_before_workflow_actions():
    guidance = (ROOT / "docs/codex/task-coordinator.md").read_text(encoding="utf-8")
    portable = (ROOT / "packages/codex-relay/skill/references/roles.md").read_text(encoding="utf-8")
    coordinator = portable.split("## Coordinator\n", 1)[1].split("\n## ", 1)[0]
    assert "Wait for or follow one explicit assignment" in coordinator
    assert "routine inquiries need no Issue" in guidance
    assert "Wait for one explicit assignment" in guidance
    # Startup policy remains local; portable roles import no platform default.
    assert "[startup policy]" in (ROOT / "docs/codex/native-workflow.md").read_text(encoding="utf-8")
