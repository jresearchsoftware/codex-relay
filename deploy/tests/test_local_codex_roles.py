"""Source contract for Relay's project-scoped native Codex roles."""

import re
import tomllib
from pathlib import Path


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
