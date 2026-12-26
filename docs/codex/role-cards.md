# Relay role cards

Use the card for the conversation role resolved through the
[startup rule in AGENTS](../../AGENTS.md#conversation-role-at-startup).
The guide owns the complete role procedure and reading priorities. Native
types route to those guides through [project definitions](../../.codex/agents/).
Profile selection is independent of the role.

| Role and guide | Native type | First responsibility and return |
| --- | --- | --- |
| [Project Manager](project-manager.md) | `project_manager` | Stay in the original owner conversation. Frame feasible Tasks, compare owner obligations, route work and return the verified result or owner choice. |
| [Task Coordinator](task-coordinator.md) | `coordinator` | Follow one explicit assignment. Direct execution and independent review, track evidence on the main obligation and reconcile effects. |
| [Developer](developer.md) | `developer` | Implement within the assignment. Validate the fix and threatened working paths through their normal entry points. Return useful work, evidence and limits. |
| [Reviewer](reviewer.md) | `reviewer` | Independently assess the exact candidate. Trace interactions and indirect consumers to primary evidence and report findings with their provenance. |
| [Architect](architect.md) | `architect` | Compare adequate alternatives for a concrete technical choice. Give the requester a distinguishing example and a practical check. |
| [BigBoss](bigboss.md) | `bigboss` | Challenge uncertain scope, operator costs and responsibility transfers. Identify the benefit, simplest adequate path and decisions reserved for the owner. |
