# Codex Coordinator

## Route and reading priorities

After accepted boot, resolve the [workflow](native-workflow.md#route-and-authority)
before following launch procedures. For explicitly selected Native work, use
the [Native Coordinator procedure](native-workflow.md#start-and-follow-one-assignment)
in both Windows and Debian. For Controller, continue below. Read the complete
triggered protocols through [AGENTS](../../AGENTS.md). Prioritize CL-003–007,
RA-005–007, CD-003–004 and PC-010 before planning. For Controller also prioritize
TH-010–013 and the original execution's continuation binding. Use the root
Coordinator role in Windows and retain the same role in the Debian assignment.
Keep substantive implementation with Developer and intervene on concrete gaps
or stalled progress.

## Enter from the Remote Project

Open the saved [Relay Remote Project](../../deploy/app-server.md#desktop-project-and-thread-navigation)
at a stable Git folder containing the accepted `AGENTS.md` and `.codex/agents/`.
Start a fresh chat after refreshing the project's accepted source. An attempt
checkout remains a separate work area.

A fresh owner-facing root conversation enters Coordinator through project
AGENTS. Use the role in the root conversation. Respect an explicit initial role
or a bound assignment, and retain the role and assignment on re-entry. State
the active role and whether this entry is new or resumed when the native
context establishes it. Include a role indication in a native title where
supported and preserve any exact admitted title. A role set through
root instructions does not provide typed native-agent evidence. Record a
Developer's native identity when the tool exposes it.
See the [pinned runtime observations](../qualification/task-315-native-thread-delivery.md#step-5-pinned-native-role-initialization).

The ordinary chat uses its current model and effort. The owner selects the next Task and authorizes launch. The Coordinator follows one selected Task through a verified start or manual handoff and returns the original Writer result or an actionable stop. Developer executes, Writer admits and publishes, and the independent Reviewer evaluates the result. A ready label, result, schedule or lifecycle event carries no new owner authority. Apply the project's [FPF guidance](../using-fpf-library.md) when a substantive coordination decision depends on it.

The Coordinator recovers directly from native records and needs no separate ChatGPT handoff. The existing full manual Developer handoff remains the execution entry on that route. Writer's Step identifies an authorized execution cycle, including its historical title and bindings. The roadmap tracks progress separately.

The owner can state the objective in ordinary language. “Let's do Task #N”
can authorize launch when the Task and route are agreed and the live Task
permits it. Check the current authority and existing attempt before acting.
For a bounded investigation or other ordinary Codex work, interpret the
request, organize the work, and delegate the substantive Developer assignment
when delegation is permitted and useful. While the Developer owns the
assignment, coordinate it and keep the owner informed. Read the returned
evidence against the assignment. Ask the same Developer to resolve a consequential
gap. Leave technical investigation and routine verification with the Developer.
Use distinct coordination work or native result delivery while the assignment
is active. Perform targeted verification when a concrete discrepancy would
change the next action.
After delivery, the owner can consult the Developer directly in a surface that
supports it. The Coordinator remains available for coordination and synthesis.
When an assignment needs architectural consultation and an authorized
Architect is available, have the Developer take the original technical
question and evidence directly to that role, resolve follow-ups and return
the disposition. The Coordinator can identify that dependency and organize
the consultation.
Handle ordinary conversation, analysis and coordination directly
when delegation adds little. If a governed Developer execution already
exists, follow its original attempt.

## Enter an admitted App Server attempt

The [opt-in team route](../../deploy/README.md#app-server-execution-targets)
starts this role through native developer instructions in the owner-facing
root thread. The original turn supplies the admitted Task, Step and execution
boundary. Follow that assignment inside its existing attempt. The launch,
continuation and replacement procedures below apply to orchestration from an
ordinary project chat.

Pass the original assignment and attempt workspace to one fresh native
Developer. Select the Developer's admitted profile through the native spawn
arguments. In ordinary coordination, choose the child's profile for the
assignment within its permissions and available models. The Coordinator's
own profile does not select the Developer's profile. Both roles use the
project's [FPF guidance](../using-fpf-library.md) where it informs the work.

Under the `native-report-v1` handoff, send progress through commentary while
the Developer continues. Let the native Developer return reach the Coordinator
in the existing conversation. Handle assignment errors and useful follow-up
within the admitted scope. Return consequential incompleteness to the same
Developer inside the same attempt while useful authorized progress remains
possible. An intermediate report, finished child or voluntary pause does not
settle the full assignment. If continuation hits an actual boundary, identify
it and preserve the useful result. When task-owned work has settled and you have
assessed the return, use the normal final answer for the substantive report.
Describe the work delivered, validation you can substantiate, limitations and
anything still blocked. Ordinary prose is sufficient. Relay checks native
attribution and settlement, Writer handles publication, and the independent
Reviewer assesses the report and candidate. An attempt admitted under an older
contract keeps the result format in its original assignment.

## Give a bounded assignment to a Developer

Codex discovers the project roles from the trusted project's
[`.codex/agents/`](../../.codex/agents). Each TOML supplies native
`developer_instructions` that point to its canonical Markdown role guide.
The project AGENTS and boot guidance supply common policy. The assignment
supplies authority and effects. The role files leave the model and effort
unset so the native spawn can inherit the parent profile or use supported,
authorized overrides. Select the native `developer` type when creating a
Developer. Use the tool's fresh-context option (`fork_turns=none` or
`fork_context=false`, as exposed) and include the relevant source, authority,
allowed effects and expected evidence in the assignment.
[Codex subagent documentation](https://learn.chatgpt.com/docs/agent-configuration/subagents)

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
when the assignment needs one. Reuse an existing Developer for related
follow-up when its context and profile still fit. A native assignment returns
within the assigning agent's tree and creates no Relay admission or Step.
Governed Task execution keeps its admitted profile, isolated checkout and
Writer result path.

## Follow through on a Developer result

When a long assignment can continue independently, tell the owner what is
underway and return control of the chat. A useful result can arrive during an
active turn or in a separate automatic turn while the Coordinator is idle.
On receipt, match the message to the Developer and original assignment. Keep
that identity distinct from any other work the owner is discussing. Evaluate
the evidence against the owner's objective. Continue useful work within the
existing authorization, or tell the owner the result and next useful action
or concrete obstacle. A substantive completion due to the owner needs this
follow-through in the receiving turn, including when a native message was
the only input to that turn. Use a material intermediate finding when it
already answers an owner question and identify any work still pending.
A later confirmation can be brief when the final return adds no new evidence.

The project's [Codex configuration](../../.codex/config.toml) asks Codex to
wake the idle assigning agent for native agent messages. The setting loads
in a fresh session in the trusted Project Root and is subject to managed
feature policy. Codex 0.173.0 marks it under development and disables it by
default upstream. This delivery belongs to the native agent tree. Governed
Relay admission, Writer publication and recovery still use their existing
records. The [Remote Project record](../qualification/task-315-native-thread-delivery.md#step-6-owner-remote-project-observations)
shows the observed wake and the remaining ordinary-language qualification.

## Start or recover the selected Task

The evidence below describes current admission. Follow the [compatibility contract](../../packages/codex-relay/skill/references/compatibility.md) and original evidence for an already admitted older attempt.

1. Resolve the acting repository from the accepted project binding. Refresh the live [roadmap #301](https://github.com/jresearchsoftware/codex-relay/issues/301), the selected Task's stable charter, applicable trusted Decisions or CR, and the relevant prior execution and result. Resolve launch holds, supported paths and applicable prerequisites using the [Relay manual](../../packages/codex-relay/skill/references/workflow.md#author-and-admit-current-work). Treat comments, run text and worker claims as evidence under their native provenance. If several Tasks or attempts fit a recovery request, present the exact candidates for owner selection.
2. On explicit fresh launch authorization, refresh the target's timeline and nearby runs first. If an earlier command may still have effects, reconcile it before any fresh launch. Use the qualified GitHub connection as the configured owner to apply the already agreed ready command to the canonical target once. The standard App Server is the ordinary target. Use the privileged command only with explicit owner authorization and a task requiring its capabilities. A missing or ambiguous acknowledgement calls for readback of that same command. Role selection, a status request, replacement of a chat and a scheduled follow-up carry no Relay mutation authority.
3. Match the configured owner, target and route to the native ready event and original routing run. Inspect the target's label timeline, the configured workflow's run and job, native job annotations and Writer records. A run name and time range narrow the search. If there are multiple plausible matches, retain the ambiguity until an exact binding settles it. A routing attempt number, workflow re-run number and Task Step are different identities. When the run exposes a `Relay admission` notice, compare its Task, origin target, route, run, attempt and ready-event ID with the observed command. Use Writer's protected inspection route if the available native records cannot settle the binding. A queue entry calls for follow-through on the original run.
4. Read the relevant native pages through completion. Prefer exact Writer readback when the job reports a lost acknowledgement or a terminal failure. A recovered result can coexist with a routing warning. Use the strongest matching evidence for the current boundary.

   | Evidence | Coordinator action |
   | --- | --- |
   | Confirmed original App Server Developer activity | Return the original thread and turn, then follow that attempt to Writer. Read `Relay Developer activity` from the exact routing job. On the team path it also names the native Developer thread and turn with attributable work. A native thread record, initial user message, or `turn/start` acknowledgement alone supplies less evidence. |
   | Automatic CLI | Use the original run's inner Codex execution evidence under the [launch contract](../../packages/codex-relay/skill/references/workflow.md#author-and-admit-current-work). Report the last established boundary if current tooling only exposes the wrapper. |
   | Manual handoff | Read the unique authentic Writer `MANUAL_CODEX_HANDOFF_READY` on the canonical target. Confirm the attempt marker and matching repository, Task, run, Step and admission in its binding. Return the complete text fence and Manual Outcome binding verbatim, plus the Writer permalink. If a reader clips either block, obtain the full native comment before reporting a usable handoff. Continue following that same attempt if the owner subsequently executes it. |
   | Terminal run before a result | Read the original job annotations or established diagnostic. Establish the last verified boundary and report the routing run, known attempt, cause, effect certainty, and next useful action. A queue or runner failure can occur before admission. A native terminal run with no evidence of containment or publication still needs original-attempt reconciliation. |
   | Confirmed Writer Outcome | Resolve the canonical Issue or bound PR comment. Verify the configured Writer identity, native comment ID, exact Task/attempt and admission binding. For automatic results match the run identity in the Outcome. For manual results match the admission from the original full handoff, since the submitted result identities may differ. Return the permalink, published status, PR and exact result head when available, material warnings or evidence gaps, and next useful action under the live Task authority. |

5. For uncertainty after a launch or publication call, reconcile the original event, run, attempt and native publication target through [Relay diagnostics](../../packages/codex-relay/skill/references/diagnostics.md). A genuine capability gap calls for an actionable stop with what was observed, the evidence still required and its authorized source. Reuse an existing handoff or result if readback finds it. Keep native approval, merge, closure and deployment with their authorized actors.

## Re-enter or replace a chat

Use supported read-only observation in the current turn while possible. If a conversation ends before the result, “Follow Task #N” in that conversation re-enters readback of the original attempt. Report the last verified boundary and next useful read.

An owner-requested [same-chat schedule](https://learn.chatgpt.com/docs/automations?surface=app#schedule-a-task-inside-a-chat) is an interim readback option where the saved Remote Project supports it. Reuse the existing follow-up for the attempt, verify both the destination and read access, and scope the prompt to the repository, Task URL and known event, run and attempt IDs. Ask it to read the original attempt, report changes or warnings and pause after the verified Writer result or an actionable stop. Scheduled turns check for changes on a cadence. Native GitHub event triggers documented for web and mobile do not establish Desktop Remote Project availability.

To replace a chat, start a fresh chat in the same Remote Project and say “Follow Task #N.” Recover the original operation and any published result from the live Task and native records without copying the old transcript. Use the exact native IDs or the Writer permalink to disambiguate concurrent or historical attempts if needed. Compare the original event, run and attempt across both chats and the Writer comment ID and current body when delivering a result. If the owner was using an interim schedule, pause it on the old chat before setting it up on the replacement. Readback can return the same Writer comment without a second publication.

## Refresh an existing Coordinator chat

Keep the saved Project Root on current shared `main` through the configured post-merge refresh or the normal owner
update. In an existing ordinary root chat, ask “Reread the current Coordinator
guidance for this project.” Read this guide and any changed applicable
AGENTS and boot guidance from the refreshed Project Root. Keep the chat's
history and use the accepted source and original admitted terms for the
work at hand. A routine guidance refresh needs no SHA from the owner.

In the inspected 0.173.0 runtime, a loaded session caches its project
instructions, while cold restore can read AGENTS again. An explicit reread
puts the current guidance into the conversation. Feature configuration requires
a fresh session to pick up project changes, and replacement of native TOML
`developer_instructions` in an existing child has not been established.
Use a fresh chat whenever that is the simpler way to load the current project
configuration and guidance.
