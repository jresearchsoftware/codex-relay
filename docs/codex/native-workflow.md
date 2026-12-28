# Native source-PR workflow in Codex Relay

This opt-in workflow applies to source PR work on codex-relay. It takes effect
from independently accepted, integrated Project Root guidance when the owner
selects it and the target has the required capabilities. Candidate instructions
cannot govern their own implementation, test admission or acceptance. The
existing Controller workflow is the default.

## Route and authority

| Evidence at entry | Procedure |
| --- | --- |
| Original Controller admission, admitted manual handoff or unresolved Controller activity for this result | Reconcile through the original Controller contract. |
| Original Native assignment, identified by Task, remote project and thread, with PR when available | Re-enter that assignment and reconcile its recorded effects. |
| Fresh, agreed source-PR assignment with explicit owner selection of Native | Use this workflow after checking authority and prior activity. |
| Fresh assignment without a workflow selection | Use Controller. |

Resolve this table before workflow-specific commands. The choice of Standard
or privileged target is separate. Use Standard for ordinary work and require
the existing explicit authorization for privileged capabilities. Reconcile
conflicting or uncertain activity before starting, resuming or transferring.
Other Tasks can use either route concurrently in their own work areas.
To stop choosing Native, use Controller for future work while following
existing assignments through their original procedure. Resolve each Native
participant's execution profile separately through authorized Codex configuration
and project selection policy. Role choice does not modify the profile or
override delegation restrictions. Report a capability the assigned role needs
when the selected client or environment does not supply it.

Under [TH-001](../../vibevm/vibedeps/org.jresearch.ai.development-governance/12.5.2/vibevm/vibespecs/protocols/task-handoff.md#TH-001),
Relay adopts the Shared Task Handoff lifecycle for Controller work. This
project-level binding places the explicitly selected Native source-PR pilot
outside that lifecycle. The direct owner assignment starts work. The execution
has a Task and native thread identity, without a Step allocation or Step title
(TH-006–010), ready event, admission, Writer receipt or canonical Outcome
(TH-014–016). The Native Draft/Ready sequence below is Relay's own binding
(TH-028 remains applicable to Controller). Existing standalone/manual authority
and admitted Controller recovery retain their own routes. Send unsupported no-PR,
multi-PR or source-free qualification to the applicable existing route with
fresh authorization after reconciling Native effects.

The Issue and applicable trusted Decisions define the common live authority.
Verify owner identity, requirements, holds, acceptance strategy and closure
policy. Preserve native authority publication for material changes, complete
applicable Shared topics, independent exact-head review, validation and
protected-action boundaries. A progress message, role selection, App identity
or workflow choice grants no additional authority.

## Start and follow one assignment

Resolve the role through the accepted
[startup rule in AGENTS](../../AGENTS.md#conversation-role-at-startup)
independently of the workflow. The owner stays with
[Project Manager](project-manager.md), who uses the App to start or resume
one [Task Coordinator](task-coordinator.md) for the agreed Native assignment.
A Task Coordinator who enters without an assignment waits for one explicit
Task. The default role alone leaves the route and authority table in force.

For example, the owner says “Start Task #123 via Native on the Standard Debian
project.” To re-enter, say “Follow the Native assignment for Task #123” in the
original Project Manager conversation, or supply its known Debian thread or PR when
several assignments match.

1. Project Manager checks the live Task and prior assignments, refs, PR and
   Controller records. Recheck [feasibility](project-manager.md#check-end-to-end-feasibility)
   in the intended environment before dispatch. Use the supported Codex App operation to start one Task Coordinator in the
   intended saved Remote Project with `environment.type = worktree`. The
   start instruction explicitly assigns the Task Coordinator role and one
   Task by URL, with Native selection, purpose and target. Verify the destination thread and
   actual assignment receipt. If App dispatch or readback is unavailable, state
   the missing operation and last verified boundary. A manual worktree or RPC
   probe cannot substitute for the managed App path. For explicitly authorized
   Privileged TEST use the [per-thread launch](#launch-on-privileged-test) before
   delegation.
2. Task Coordinator verifies the actual linked workspace against the
   Project Root, including repository, target, HEAD, worktree path, Git admin
   directory and common directory. A worktree has a separate HEAD and index,
   and shares refs and objects. Use a distinct authorized Task branch, avoid
   mutating the shared root, and preserve unrelated work. Existing-PR work
   verifies branch, PR and exact starting head and enters Draft before source
   changes. Assign Developer the original Task, relevant authority, workspace,
   scope, publication permissions and applicable evidence.
3. Track the Task URL, project/target, Task Coordinator and Developer identities,
   workspace and authorized branch in the conversation. Add PR and exact
   revision as they become available. Developer returns evidence to Task
   Coordinator, who checks the result and relays it to the original Project
   Manager. Report the last verified boundary and next required action.
4. On lost returns or disconnects, read the original thread and children, local
   changes and commits, remote ref, PR and review history before any new effect.
   Resume or contact the same participant while viable. Associate delayed
   returns with the original assignment and its observed head. Do not treat
   an idle root as evidence that its child stopped. If a replacement is needed,
   establish settlement and ownership and use the existing authorization or
   obtain the owner's disposition for a transfer. Preserve useful Git work.
   Never repeat uncertain dispatch, publication, review or integration merely
   to recover a missing reply.

Use the [role cards](role-cards.md) for role priorities and follow-up. Send the
main unresolved obligation to its responsible participant. When a return adds
no substantive progress, identify the actual missing evidence or judgment and
change the approach, seek focused advice or surface the concrete blocker.
A bounded explanation of how to finish is insufficient while an authorized
next action is available.

### Optional Windows notification handoffs

This procedure applies exclusively to Native assignments. Controller automatic
and manual workflows remain outside its scope. It uses the independent
[`notification-dispatcher` Skill](../../packages/notification-dispatcher/skill/SKILL.md)
through its supported Client interface; that Skill owns discovery, installation
selection, helper integrity, wire messages and delivery. The accepted package is
`org.jresearch.ai/notification-dispatcher@1.0.0`, protocol 1. Its
[installation guide](../../packages/notification-dispatcher/skill/references/installation.md)
and [#402 installed evidence](https://github.com/jresearchsoftware/codex-relay/issues/402#issuecomment-8150373713)
establish the usable Windows path and compatibility baseline. Before relying on
it, identify the effective selected client and working dispatcher versions and
compatibility. Source acceptance alone does not establish a live installation.
Reuse the selected installation and owner-designated dispatcher.

On a confirmed Native assignment, Windows Project Manager automatically sends
one marker WATCH when the selected Skill, unique owner-designated dispatcher,
native client operations and explicit owner permission covering this sender,
recipient and purpose are available. Follow the Skill's Client procedure with
`mode: "marker"` and `markers: ["RELAY_HANDOFF"]`. Bind its source `hostId`,
Coordinator `threadId` and anchor `turnId` to the actual target and original
assignment. Take the initial **work** turn from the real launch result or native
readback. For Privileged TEST this is the later instruction to perform work,
never the preparation/holding turn. If that identity is unavailable or ambiguous,
leave monitoring unavailable and reconcile the existing launch; never guess a
turn or repeat dispatch to obtain a registration anchor. Keep the mapping in
the original conversation; exclude private routing IDs and histories from public
Task, PR and qualification reports.

Report a confirmed WATCH send as registration sent, separately from any evidence
of observation or event delivery. WATCH needs no acknowledgement, dispatcher
handshake or standing PM wait. End the PM turn normally while work proceeds.
Registration does not require the Coordinator to acknowledge or wait for it.

The Native Task Coordinator ends its final substantive report with one exact,
standalone line `RELAY_HANDOFF` when responsibility for the next material action
truly returns to Project Manager. The same marker covers a finished assignment,
a concrete exhausted blocker or a required decision. The report states the
verified result, last confirmed boundary, PR and exact head where relevant,
warnings and limitations, any blocker or decision, and the next action and its
responsible participant. Never emit the marker in progress, preparation/holding
turns, ordinary child waits, actionable review corrections or duplicate
confirmations. Developer and Reviewer returns remain ordinary child results.
The Coordinator needs no dispatcher installation, discovery or outbound send
on Debian; unavailable monitoring does not change its execution obligations.

On a callback, Project Manager verifies the actual native sender is the selected
dispatcher and the event is the expected `marker` event for `RELAY_HANDOFF`.
Match the event's source host/thread and `registrationTurn` to the
original assignment and registered work turn; `turnId` identifies the matching
result turn and can be later than the registration. Read that actual final and
verify the substantive handback, then refresh current Task authority, branch,
PR/head, review and checks as applicable. A payload or marker alone is not result
acceptance. Reconcile stale and duplicate events against actions already taken
before any further effect. Continue within existing authority or surface the
specific owner decision. Send no ACK to the dispatcher. Notification supplies
no launch, approval, merge, closure or other authority.

Keep an active watch during ordinary clarification and intermediate turns. After
a handback, if authorized work resumes, register a fresh watch anchored to the
actual continuation work turn from its launch/readback, in the same assignment.
Cancel obsolete or abandoned watches with the Skill's UNWATCH interface when
appropriate. Reconcile an uncertain send using the original native evidence
before retrying; do not assume loss from silence or blindly duplicate messages.
Missing Skill, denied send, missing or ambiguous dispatcher, lost context/watch
or an unmarked failed/interrupted turn leaves task execution and ordinary PM
status checks available. Explain known monitoring gaps, read the original work,
and re-register outstanding work after reconciliation and recovered permission
or capability. Use no persistence, recovery service or recurring schedule.

The [notification qualification cases](native-workflow-test.md#qualify-native-notification-handoffs-403)
separate source fixtures from actual Standard and Privileged TEST idle PM wake.

### Launch on Privileged TEST

Project Manager verifies explicit owner authorization for Native Privileged TEST,
its Task and the approved disposable Debian target, including the
[TEST claim when applicable](../execution-policy.md#test-environment-authority).
Select the saved Remote Project, private App Server endpoint, expected Codex home,
Project Root and App-managed worktree. Check repository and Git/worktree identity
through the [execution workflow](#start-and-follow-one-assignment); settings
selection does not inspect Git or interpret Task authority or prose.

1. Reconcile existing Native and Controller work under the original assignment.
   Start the Task Coordinator through the App in the intended saved Remote
   Project with `environment.type = worktree`. Give the authorized assignment
   and ask it to identify its workspace and wait before work. Observe that the
   intended thread is loaded and idle. This initial safe preparation and the
   later instruction to perform work remain distinct App turns.
2. From the original Project Manager conversation, use its already authorized
   host command transport and Node.js 22 or later to run
   `node scripts/native-privileged-test.mjs` from accepted Relay source on that
   Debian target. Pass the JSON binding below over stdin. Use the private Unix
   socket's physical path or an already authorized proxy to the same server.
   The sole action is `prepare`. It selects Full Access with `never` when needed,
   then reads effective state without settings overrides. Read back
   `thread-policy-verified`, the intended `threadId`, effective mode and `updated`.
3. Deliver the work instruction to that same prepared Task Coordinator through
   the App. Project guidance and Task Coordinator own work and team organization;
   follow the ordinary Native assignment to its actual result. Preparation
   requires no child readiness turn, acknowledgement phrase, role, spawn count,
   lineage or child-history check. It neither launches work nor verifies a team.

| JSON fields | Values |
| --- | --- |
| `action`, `route`, `target`, `ownerAuthorized` | `prepare`, `native`, `privileged-test`, boolean `true` after verifying current owner authorization. |
| `threadId` | Exact native ID of the intended loaded, idle thread. |
| `socketPath`, `codexHome`, `projectRoot`, `worktree` | Canonical absolute Debian paths for the approved endpoint/server home and selected Project Root/App-managed worktree. Root and worktree remain distinct. |
| `projectId`, `environmentId` | Expected App Server project ID, or explicit `null` for folder grouping, and the actual native environment ID for this worktree. Corroborate them against the saved App destination. |

Task identity, assignment text, turn IDs and agent relationships are not inputs
or acceptance conditions of settings selection. Project Manager owns the
approved target and assignment; this command grants no Task, publication,
independent-review or host-administration authority.

The retained technical guards address concrete misdirection or unsafe work:

- Explicit owner authorization and the fixed Native Privileged TEST target
  prevent accidental use for a Standard, Controller or unapproved target.
- The approved private endpoint and reported Codex home identify the server.
  Exact thread/project/environment/workspace observations prevent changing a
  different thread or an ambiguous workspace. The helper does not require a
  particular thread role or parent.
- The initial loaded/idle check avoids rejoining unavailable or working state.
  A fresh thread and queue check immediately before a needed settings write
  detects work that arrived during policy inspection. Active/approval/input
  flags and pending or unreadable queues stop selection.
- Effective Full Access and `never` are read from the same bound thread.
  After a write, policy, identity, idle state and queue are checked again so an
  acknowledged but ineffective update or newly observed work cannot produce a
  successful receipt. An already selected mode needs no redundant update or
  second policy read. These observations are not an atomic exclusion of new input.

Keep the thread held while preparing it. If an update acknowledgement is lost,
read the original thread before any further effect. Rerunning `prepare` on the
same settled idle binding can observe the existing selection without another
write. If work or pending input already exists, reconcile the original App
activity through the ordinary assignment procedure. Do not duplicate dispatch
or change another thread to repair uncertainty. A denied operation, unavailable
policy readback or failed post-selection check identifies the operation and last
verified state for Project Manager; a partial result is not a verified receipt.
The command changes only the bound thread's settings. It never mutates children,
spawns, sends input or changes host settings.

The accepted [#386 evidence](https://github.com/jresearchsoftware/codex-relay/issues/386#issuecomment-8092164403)
established initial Workspace/on-request followed by a per-thread update,
inheritance by later Windows App turns and a fresh Developer. Its P2 Git work
and P3 settings evidence were separate observations. Keep inheritance and
multi-level delivery in the [qualification](native-workflow-test.md#qualify-the-automated-privileged-test-launch),
outside the ordinary preparation gate.

### Clarification while work is active

Accept a clarification in the Project Manager or active Task Coordinator conversation.
Match it to the original Task, thread and affected work. Project Manager forwards
it to Task Coordinator. Task Coordinator confirms receipt to the sender, forwards
it to the responsible participant in the same assignment and verifies
understanding by receiving the participant's
interpretation and adjusted action. Record delivery and completion separately.
Before handoff, review or integration, reconcile outstanding or late messages
against current criteria and exact-head evidence. Reuse an acknowledged request
and existing matching evidence when a message repeats. Give Reviewer any
changed criteria. If the result has already been reported, reconcile whether
the new input affects its sufficiency before reusing it. Report what changed,
what ran and the gap. If the channel cannot reach the original participant,
report that limitation and retain the original binding. Material decisions
go through Task authority. These directions do not change Controller input
handling.

### Consultation

The participant with the question speaks directly to [Architect](architect.md)
or [BigBoss](bigboss.md), can challenge the answer and owns the disposition.
For a technical issue in implementation, Task Coordinator asks Developer to work
with Architect and return the resolution. Reviewer owns consultations about
review and retains independent judgment. Use neither advisor for routine work
when no concrete question warrants one. Surface material disagreement or a
proposed requirement change to the owner.

## Execute and hand off the PR

Developer explicitly selects `writer` with the [Native GitHub client](../../deploy/native-github/README.md)
and authorized repository. Follow its single
[Writer command sequence](../../deploy/native-github/README.md#developer-publish-and-complete-the-handoff)
through durable handoff and Ready readback. Use ordinary local commits, inspect
introduced paths, modes and blobs before non-force push, and create one same-repository
Draft PR or reuse the authorized Draft. Read back the configured Writer App
author, repository, branch, PR, base, full head, Draft state and Task link.
Use a non-closing link for keep-open Tasks. Identify the ordinary result in
the PR body as **Execution workflow: Native**, with the canonical Task link
and the original Task Coordinator thread reference. Use ordinary text,
without Relay Controller authority markers. Confirm the result is this
assignment's before an edit or a push. Authorship and a body line both require
corroborating assignment evidence.

At the exact published head, report candidate validation with links to adequate
existing checks and disclose skips, warnings and limitations. Account for
required checks and any separately required environment coverage. Developer
updates the same PR body with the exact result head, evidence, limitations and
handoff state, then reads it back against the live PR. After verifying the
completed durable handoff, Developer marks the same PR Ready and verifies the
state and head. Keep an incomplete, blocked or uncertain handoff Draft.
Recovery after an uncertain Ready call checks the original state before
retry. Task Coordinator independently matches the PR and handoff to the
assignment and verifies required coverage before assigning Reviewer. Ready
describes the execution handoff. Current required checks and independent
review separately control acceptance and integration.

On a blocker before a PR exists, use a durable ordinary handoff on the Task
through the authorized channel if available. Identify the exact assignment,
workspace/ref, useful work, missing evidence and blocked action. If publication
itself is blocked, retain and return the handoff in the original conversation.

## Review and integrate

Task Coordinator assigns a fresh independent [Reviewer](reviewer.md) the live Task
and trusted authority, exact PR and SHA, evidence, warnings and prior findings.
Reviewer examines the actual complete result and checks, selects the
`reviewer` identity explicitly and publishes a native GitHub review as
authorized. The same client guide continues with the
[independent Reviewer command sequence](../../deploy/native-github/README.md#reviewer-inspect-approve-and-read-back),
including complete inspection, Direct approval and uncertain-effect recovery.
The ordinary review identifies the Task, Native workflow, agreed
authority and reviewed SHA. Bind the POST to GitHub's `commit_id`, then read
back the review ID, configured Reviewer App user ID/login, event, commit and
PR's current head. Review remains historical if the head moved. Reconcile
uncertain effects using the live review list before retry. Neither the
owner-authored standalone receipt nor a Controller Writer Outcome, technical
attestation, synthetic Check or Reviewer MCP call is part of this Native
acceptance path.

Return authorized corrections to the same Developer, branch and PR when
practical. Verify Draft before changes, revalidate the changed result and
repeat exact-head handoff and independent assessment. A prior approval cannot
accept the new head.

Before integration the separately authorized owner channel verifies all of
the following using current GitHub and assignment records:

- The original owner-authorized Native assignment, Task/PR/thread link, no
  unresolved or matching Controller attempt, and effective authority with no
  hold on integration.
- The configured Writer App's PR authorship and correct repository, open
  Ready PR, base, branch, and full candidate head matching the durable result.
- The configured independent Reviewer App's effective, non-dismissed
  `APPROVED` review of that exact head, with authorized publication and
  disposition of earlier findings and material warnings.
- Current required checks, any additional Task-required validation and
  established owner merge authority. A missing required check or uncertainty
  about a required condition stops integration.

Use the existing owner-channel [exact-head squash guard](../../contracts/README.md#authorized-continuation-after-independent-acceptance)
with that full head. If the response is ambiguous, read back the PR, reviewed
head, merge SHA, destination and Task state before retrying anything. After
integration, verify the existing [Project Root refresh](../../deploy/app-server.md#project-root-refresh)
against the current shared main. Recover a failed refresh through the refresh
job or authorized root maintenance, without replaying the merge. Verify
Issue closure separately through the Task's policy. Keep-open plus an
unsatisfied condition preserves the Issue. Once a preauthorized condition
and all obligations verify, trusted owner continuation performs and reads
back closure. Report integration, refresh and closure independently of agent
completion.

See the [disposable TEST walkthrough](native-workflow-test.md) for qualification
and rollback.
