# Codex Coordinator

## Enter from the Remote Project

Open the saved [Relay Remote Project](../../deploy/app-server.md#desktop-project-and-thread-navigation)
at a stable Git folder containing the accepted `AGENTS.md` and `.codex/agents/`.
Start a fresh chat after refreshing the project's accepted source. An attempt
checkout remains a separate work area.

On Codex 0.173.0, App Server's root `thread/start` supports instructions and
profile settings but has no native custom-role selector. For direct
owner-facing coordination, say “Act as Coordinator for this project.”
Root AGENTS routes that request to this guide in the ordinary chat.
For a native `coordinator` agent, ask the root chat to spawn that exact
`agent_type`. The chat remains the owner's surface and the child returns the
result there. A role name in a prompt or chat title supplies no native type.
See the [pinned runtime observations](../qualification/task-315-native-thread-delivery.md#step-5-pinned-native-role-initialization).

The ordinary chat uses its current model and effort. The owner selects the next Task and authorizes launch. The Coordinator follows one selected Task through a verified start or manual handoff and returns the original Writer result or an actionable stop. Developer executes, Writer admits and publishes, and the independent Reviewer evaluates the result. A ready label, result, schedule or lifecycle event carries no new owner authority. Apply the project's [FPF guidance](../using-fpf-library.md) when a substantive coordination decision depends on it.

The Coordinator recovers directly from native records and needs no separate ChatGPT handoff. The existing full manual Developer handoff remains the execution entry on that route. Writer's Step identifies an authorized execution cycle, including its historical title and bindings. The roadmap tracks progress separately.

## Give a bounded assignment to a Developer

Codex discovers the project roles from the trusted project's
[`.codex/agents/`](../../.codex/agents). Each TOML supplies native
`developer_instructions` that point to its canonical Markdown role guide.
The project AGENTS and boot guidance supply common policy. The assignment
supplies authority and effects. The role files leave the model and effort
unset so the native spawn can inherit the parent profile or use supported,
authorized overrides. Use a fresh child with `fork_context=false` and include
the relevant source, authority, allowed effects and expected evidence in its
assignment. [Codex subagent documentation](https://learn.chatgpt.com/docs/agent-configuration/subagents)

An ordinary root Coordinator chat can spawn the native
[`developer` role](developer.md) directly. To exercise both native types in a
single exchange, the root must be able to spawn a Coordinator which can in turn
spawn a Developer. That uses two levels of native delegation. The pinned
V1 backend defaults to one level. On V1, an effective `agents.max_depth` of
at least two and enough concurrent slots allow the nested exchange when
delegation is authorized. The pinned V2 schema ignores this setting. With
only one level, use the direct root-to-Developer path for ordinary work.
[Role configuration schema](https://github.com/openai/codex/blob/rust-v0.173.0/codex-rs/core/config.schema.json)

The Developer has its own native conversation and may share the same working
directory. Give it a bounded write scope or arrange an independent checkout
when the assignment needs one. Use the existing agent identity for a follow-up
when possible. The built-in return path serves the assigning agent within
the current tree. It establishes no general delivery to arbitrary top-level
chats or completed turns. A native assignment creates no Relay admission or
Step.

Use the [read-only owner qualification prompt](../qualification/task-315-native-thread-delivery.md#qualify-in-the-owner-remote-project)
to observe native role selection, instruction application and return in the
intended Desktop project.

## Start or recover the selected Task

The evidence below describes current admission. Follow the [compatibility contract](../../packages/codex-relay/skill/references/compatibility.md) and original evidence for an already admitted older attempt.

1. Resolve the acting repository from the accepted project binding. Refresh the live [roadmap #301](https://github.com/jresearchsoftware/codex-relay/issues/301), the selected Task's stable charter, applicable trusted Decisions or CR, and the relevant prior execution and result. Resolve launch holds, supported paths and applicable prerequisites using the [Relay manual](../../packages/codex-relay/skill/references/workflow.md#author-and-admit-current-work). Treat comments, run text and worker claims as evidence under their native provenance. If several Tasks or attempts fit a recovery request, present the exact candidates for owner selection.
2. On explicit fresh launch authorization, refresh the target's timeline and nearby runs first. If an earlier command may still have effects, reconcile it before any fresh launch. Use the qualified GitHub connection as the configured owner to apply the already agreed ready command to the canonical target once. A missing or ambiguous acknowledgement calls for readback of that same command. Role selection, a status request, replacement of a chat and a scheduled follow-up carry no Relay mutation authority.
3. Match the configured owner, target and route to the native ready event and original routing run. Inspect the target's label timeline, the configured workflow's run and job, native job annotations and Writer records. A run name and time range narrow the search. If there are multiple plausible matches, retain the ambiguity until an exact binding settles it. A routing attempt number, workflow re-run number and Task Step are different identities. When the run exposes a `Relay admission` notice, compare its Task, origin target, route, run, attempt and ready-event ID with the observed command. Use Writer's protected inspection route if the available native records cannot settle the binding. A queue entry calls for follow-through on the original run.
4. Read the relevant native pages through completion. Prefer exact Writer readback when the job reports a lost acknowledgement or a terminal failure. A recovered result can coexist with a routing warning. Use the strongest matching evidence for the current boundary.

   | Evidence | Coordinator action |
   | --- | --- |
   | Confirmed original App Server Developer activity | Return the original thread and turn, then follow that attempt to Writer. Read `Relay Developer activity` from the exact routing job. The controller emits it after verifying the native workspace, original assignment and attributable model activity. A native thread record, initial user message, or `turn/start` acknowledgement alone supplies less evidence. |
   | Automatic CLI | Use the original run's inner Codex execution evidence under the [launch contract](../../packages/codex-relay/skill/references/workflow.md#author-and-admit-current-work). Report the last established boundary if current tooling only exposes the wrapper. |
   | Manual handoff | Read the unique authentic Writer `MANUAL_CODEX_HANDOFF_READY` on the canonical target. Confirm the attempt marker and matching repository, Task, run, Step and admission in its binding. Return the complete text fence and Manual Outcome binding verbatim, plus the Writer permalink. If a reader clips either block, obtain the full native comment before reporting a usable handoff. Continue following that same attempt if the owner subsequently executes it. |
   | Terminal run before a result | Read the original job annotations or established diagnostic. Establish the last verified boundary and report the routing run, known attempt, cause, effect certainty, and next useful action. A queue or runner failure can occur before admission. A native terminal run with no evidence of containment or publication still needs original-attempt reconciliation. |
   | Confirmed Writer Outcome | Resolve the canonical Issue or bound PR comment. Verify the configured Writer identity, native comment ID, exact Task/attempt and admission binding. For automatic results match the run identity in the Outcome. For manual results match the admission from the original full handoff, since the submitted result identities may differ. Return the permalink, published status, PR and exact result head when available, material warnings or evidence gaps, and next useful action under the live Task authority. |

5. For uncertainty after a launch or publication call, reconcile the original event, run, attempt and native publication target through [Relay diagnostics](../../packages/codex-relay/skill/references/diagnostics.md). A genuine capability gap calls for an actionable stop with what was observed, the evidence still required and its authorized source. Reuse an existing handoff or result if readback finds it. Keep native approval, merge, closure and deployment with their authorized actors.

## Re-enter or replace a chat

Use supported read-only observation in the current turn while possible. If a conversation ends before the result, “Follow Task #N” in that conversation re-enters readback of the original attempt. Report the last verified boundary and next useful read.

An owner-requested [same-chat schedule](https://learn.chatgpt.com/docs/automations?surface=app#schedule-a-task-inside-a-chat) is an interim readback option where the saved Remote Project supports it. Reuse the existing follow-up for the attempt, verify both the destination and read access, and scope the prompt to the repository, Task URL and known event, run and attempt IDs. Ask it to read the original attempt, report changes or warnings and pause after the verified Writer result or an actionable stop. Scheduled turns check for changes on a cadence. Native GitHub event triggers documented for web and mobile do not establish Desktop Remote Project availability.

To replace a chat, start a fresh chat in the same Remote Project and say “Act as Coordinator for this project. Follow Task #N.” Recover the original operation and any published result from the live Task and native records without copying the old transcript. Use the exact native IDs or the Writer permalink to disambiguate concurrent or historical attempts if needed. Compare the original event, run and attempt across both chats and the Writer comment ID and current body when delivering a result. If the owner was using an interim schedule, pause it on the old chat before setting it up on the replacement. Readback can return the same Writer comment without a second publication.
