# Native workflow in Codex Relay

Native is the default and sole execution route for new owner-authorized agent
work in this project. Ordinary human contributors use [CONTRIBUTING](../../CONTRIBUTING.md).
The [four owner decisions in #301](https://github.com/jresearchsoftware/codex-relay/issues/301)
and [increment A, #407](https://github.com/jresearchsoftware/codex-relay/issues/407)
authorize this Relay-local contract. It takes effect through independently
accepted, integrated Project Root guidance. Candidate rules cannot govern their
own execution or acceptance. [#414](https://github.com/jresearchsoftware/codex-relay/issues/414) retires Controller,
legacy Writer and Rust Reviewer MCP from the current product. Deployment and
consumer role distribution remain separately authorized work.

## Route and authority

| Evidence at entry | Procedure |
| --- | --- |
| Unresolved historical Controller/manual operation | Reconcile its exact frozen source and authority before shared runtime withdrawal; see [transition obligations](../legacy-retirement.md). Do not redispatch it as Native. |
| Existing Native assignment | Re-enter the original assignment and reconcile its recorded effects. Preserve its original permissions and holds. |
| Clear owner instruction to perform agreed new Relay work | Use Native after resolving the actual work, authority and prior activity. No additional workflow selection or launch confirmation is needed. |
| Discussion, an inquiry, backlog capture, Task authoring or preparation | Perform only the requested discussion, inquiry or preparation. These do not launch development. |

Resolve this table before workflow-specific commands. The Issue is the current
statement of tracked work: goals, requirements, boundaries and completion
conditions in ordinary prose. Project Manager (PM) keeps it current with agreed
requirements and attributable owner choices, clarifying technical details
within the goal without permission for each edit. Preserve material rationale,
attribution and meaningful history, linking or commenting when useful. Neither
PM nor team consensus can change the goal, expand authority or choose a material
product trade-off reserved for the owner. Bring such choices to the owner before
affected work or acceptance and preserve the decision in the existing records.
A formal Decision record or service field is unnecessary for new Native Tasks.

Use an Issue for independent development changes and substantial work needing
tracking. Short investigations, diagnostics and consultations can proceed in
conversation, including bounded delegation; consider lasting results and
follow-up needs. An Issue alone authorizes no execution. A clear owner
instruction authorizes PM to launch or resume the agreed work, within explicit
holds, budgets, protected boundaries and the selected profile.

Under [TH-001](../../vibevm/vibedeps/org.jresearch.ai.development-governance/12.5.2/vibevm/vibespecs/protocols/task-handoff.md#TH-001),
this Native workflow is outside the Shared Task Handoff lifecycle. It needs no
Step, ready label, admission snapshot, Writer receipt, machine Outcome or
executable CR. Its ordinary Issue maintenance, PR handoff, review, correction
and completion rules live here. The other applicable Shared topics retain their
complete meaning through the [local governance binding](../relay-guidance-ownership.md#relay-local-native-workflow-binding).
The [owner-authorized retirement](../../chatgpt/README.md) removes Relay's own
generated ChatGPT Instructions integration; other consumers retain their
applicable conditional TH-029 obligations.
Existing standalone/manual permissions and historical operations retain their
original authority. The current product supplies no Controller route. Other
projects retain their own adoption authority.

## Start and follow one assignment

Resolve the conversation role through the accepted
[startup rule in AGENTS](../../AGENTS.md#conversation-role-at-startup)
independently of target and profile. PM stays in the original owner conversation
and uses the Codex App to start or resume Task Coordinator for agreed tracked
work. A fresh unassigned Task Coordinator waits for one explicit assignment.
PM may handle a routine inquiry or bounded consultation in conversation without
manufacturing a Task or a full development team.

For example, “Start Task #123” starts agreed work via Native. “What would this
change involve?” requests discussion. “Follow Task #123” resumes its original
assignment; reconcile ambiguity before any duplicate effect.

PM checks end-to-end feasibility proportionately to the actual work, using the
responsible actor's supported operations and relevant evidence. Select Standard
by default, or Privileged TEST when the assigned work needs it within delegated
scope, without a separate target prompt. Explicit owner limits and budgets
prevail. Target choice supplies no PROD, shared infrastructure or credential
authority. Use the supported App operation with `environment.type = worktree`
for repository work and verify the actual destination and assignment receipt;
a manual worktree or RPC probe does not replace that managed path. Use the
[per-thread procedure](#launch-on-privileged-test) for Privileged TEST.

Task Coordinator verifies the assigned repository, target, HEAD, worktree,
Git admin/common directory, existing work and effective capabilities. Keep a
distinct authorized branch per independent change and preserve shared Project
Root and other worktrees. Existing-PR work reconciles its current head and enters
Draft before source changes. Pass Developer the original assignment, accepted
source, authority, workspace, scope and expected evidence. Select participant
profiles through authorized settings, independently of roles.

Keep the original assignment and participant/workspace mapping in the private
conversation, with Task and PR links and exact heads as they become available.
Keep all real private thread/turn IDs, histories and transcripts out of public
Issues, PRs, reviews, source and published logs. Public records use the canonical
Task, branch, exact result and ordinary assignment attribution instead. There is
no new registry. Role or App identity alone proves neither assignment nor authority.

Task Coordinator owns execution and in-scope corrections. Developer owns source,
validation and CI follow-through; independent Reviewer owns assessment and verdict.
Use the same Developer, Reviewer, branch and PR across iterations by default.
Assign a fresh independent Reviewer initially; replace participants for actual
availability, independence or expertise needs after reconciling ownership and
work. PM receives reserved decisions and integration obligations. Use the
[role cards](role-cards.md) to find the responsible participant.

### Pause, uncertain effects and transfer

On pause, lost return or disconnect, preserve useful changes and commits and
reconcile the original assignment, active participants, workspace, refs, PRs,
checks, review history and any uncertain external effects before further mutation.
Resume or contact the same participant while viable. An idle root does not mean
its child stopped. Associate delayed returns with their original assignment and
observed head. Do not repeat dispatch, push, PR creation, review, merge or closure
merely because acknowledgement is missing; use the operation's supported readback.

For a necessary transfer, establish who has stopped, settle overlapping writes,
hand over useful work and current obligations, and preserve the original authority.
Escalate a genuinely missing permission, inaccessible boundary or unresolved
material choice through PM. Continue independent authorized work where useful.
A pause or participant replacement needs neither a new Step nor a new registry,
and supplies no authority to replay a terminal operation or discard work.

### Optional Windows notification handoffs

This procedure applies to Native assignments. It uses the independent
[`notification-dispatcher` Skill](../../packages/notification-dispatcher/skill/SKILL.md)
through its supported Client interface; that Skill owns discovery, installation
selection, helper integrity, wire messages and delivery. The accepted package is
`org.jresearch.ai/notification-dispatcher@1.1.0`, protocol 1. Its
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

Project Manager verifies that the agreed work needs Native Privileged TEST
within the standing target-selection delegation and any explicit owner limits,
and identifies the approved disposable Debian target, including the
[TEST claim when applicable](../execution-policy.md#test-environment-authority).
Select the saved Remote Project, private App Server endpoint, expected Codex home,
Project Root and App-managed worktree. Check repository and Git/worktree identity
through the [execution workflow](#start-and-follow-one-assignment); settings
selection does not inspect Git or interpret Task authority or prose.

1. Reconcile existing Native work and unresolved historical operations.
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

- Owner authority, including the standing target-selection delegation, and the fixed Native Privileged TEST target
  prevent accidental use for a Standard or unapproved target.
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
go through Task authority.

### Consultation

The participant with the question speaks directly to [Architect](architect.md)
or [BigBoss](bigboss.md), can challenge the answer and owns the disposition.
For a technical issue in implementation, Task Coordinator asks Developer to work
with Architect and return the resolution. Reviewer owns consultations about
review and retains independent judgment. Use neither advisor for routine work
when no concrete question warrants one. Surface material disagreement or a
proposed requirement change to the owner.

## Execute and hand off the PR

Developer explicitly selects `writer` and the authorized repository with the
[Native GitHub client](../../deploy/native-github/README.md). Follow its
[Writer example](../../deploy/native-github/README.md#developer-publish-and-complete-the-handoff)
for ordinary local commits, inspection of every introduced path/mode/blob,
non-force push, Draft creation or reuse and verified handoff. Reconcile this
assignment's branch/PR before each mutation and preserve existing identity.
Read back expected Writer identity, repository, base, branch, full head, state,
Task link and ordinary assignment attribution. Use **Execution workflow: Native**
in the PR body. Authentication does not grant publication or acceptance authority.

Developer runs applicable validation, investigates CI failures, makes in-scope
corrections and follows required checks to completion. Use targeted checks while
correcting, the accepted full candidate set before handoff, and valid existing
exact-result evidence where sufficient. Disclose real skips, material warnings,
missing coverage and remaining obligations. Coordinator checks sufficiency and
routes gaps to their owner; it does not duplicate Developer's CI polling or tests
without a concrete reason.

Publish a concise durable result in the same PR body with the exact result head,
behavior, validation/evidence, limitations and handoff state. Verify it and then
mark that completed result Ready and read back the same PR/head/state. Keep an
incomplete or uncertain handoff Draft. Ready records execution handoff, not
passing CI, independent approval or merge readiness. CI and substantive review
may overlap; disclose pending checks and resolve them before final approval.
Read back an uncertain Ready call before retrying it. Use existing native records
for reconstructible check results; no duplicate formal report or PASS comment.

### Results without one PR

Reports, diagnostics and operational evidence need no artificial PR, empty
commit or fabricated SHA. Identify the actual result and its evidence in the
conversation and existing Task record where tracking or durable evidence matters.
Substantive research and material operational qualification receive independent
assessment; routine inquiries receive proportional verification. Reserved choices
need owner discussion before adoption. Every code change receives independent
review. For a tracked result with several PRs, link each result and exact head in
the Task, assess readiness and independent acceptance per PR, and integrate each
on its own evidence. The combined goal and remaining obligations determine Task
completion; one completed sibling cannot accept or complete the others.

## Review and integrate

Task Coordinator initially assigns a fresh independent
[Reviewer](reviewer.md) the live requirements and attributable owner decisions,
exact result, evidence, warnings and prior findings. A Developer or implementation
helper cannot independently accept that result. For source PRs, Reviewer examines
the complete diff, affected behavior and primary evidence, explicitly selects
`reviewer` and publishes an ordinary GitHub review bound to the full `commit_id`.
Follow the [Reviewer example](../../deploy/native-github/README.md#reviewer-inspect-approve-and-read-back)
and read back expected App identity, review ID/state/commit and current PR head.
Native acceptance uses the ordinary review record, never a synthetic execution receipt.
For no-PR results, return an attributable independent assessment of the identified
artifact; do not fabricate GitHub PR approval or a machine Task Approval.

For agreed requirements, Reviewer may publish **APPROVE or REQUEST_CHANGES**
without another owner preview or permission. Tie blocking findings to requirements,
provenance and concrete evidence; distinguish defects, required evidence gaps,
inherited debt and optional proposals. A hold or disagreement alone is no fake
defect. CI and substantive assessment can proceed together, but required checks,
validation gaps and material warnings must be resolved before final approval.
When accepting the result itself requires an unresolved owner choice, provide
a substantive non-approving assessment for that discussion and preserve its
attributable resolution before approval. Report quality acceptance does not
adopt a research recommendation or authorize its implementation.

Coordinator manages in-scope corrections to resolution without a new launch,
Task, Step or formal CR. Re-enter Draft before source changes, keep the same
participants/branch/PR by default, and return the updated verified handoff to
Reviewer. Reassess the complete current head: check prior findings, changed and
coupled behavior, reuse still-valid evidence and obtain fresh affected proof.
Old-head approval remains historical. Coordinator cannot override independent
judgment. Resolve technical disagreements with evidence or focused consultation;
escalate unresolved product, scope or authority choices through PM before acceptance.
After an uncertain review POST, reconcile original review records before retry.

### PM integration and completion

PM has standing owner authority for guarded exact-head squash merge of accepted
Relay Native PRs. Before each merge, verify the assignment and agreed scope,
current repository/base/branch/full head, Ready handoff, effective independent
Reviewer approval of that exact head, required checks and additional agreed
validation, disposition of blockers/warnings, integration risks and absence of
owner holds. Account for the actual effects of merge; an unauthorized external
effect or reserved choice goes to the owner. An approval alone grants no Apply,
release, access change, PROD or cross-project operation.

Use the owner-channel connector's `merge_pull_request` operation with
`merge_method: "squash"` and `expected_head_sha` equal to the full independently
approved current SHA. Keep an explicit neutral squash title/body for a
non-closing result. For a genuinely completing PR, preserve its verified
intended closing link. Read back repository/base, merged state, reviewed head,
returned merge SHA and actual Issue linkage before dependent work. A lost
response requires readback of that original operation before retry. The
guard supplies no atomic exact-base guarantee or additional authority. GitHub enforces mergeability; ordinary base movement
requires assessment of integration risk, not a fictional atomic base guarantee.
A head change requires applicable fresh validation and independent acceptance.
Read back an ambiguous merge against the PR, reviewed head, merge SHA, destination
and Issue before retrying anything.

PM verifies integration, applicable post-merge workflows and
[Project Root refresh](../../deploy/app-server.md#project-root-refresh), then
follows remaining obligations to completion. Recover a failed refresh through
its existing job or authorized maintenance without replaying merge. Source
integration does not prove deployment, release, publication or live settings.
Relay's [retired own ChatGPT Instructions integration](../../chatgpt/README.md)
adds no live Settings reconciliation condition after retirement acceptance.
This owner-authorized scope change neither performs former live qualification
nor changes another consumer's applicable TH-029 obligations.

PM may close completed Issues and verify closure without another owner prompt
once the agreed goal, checks, independent acceptance, integration and further
obligations are verified. Preserve explicit holds and unresolved work. Use
ordinary completion prose; Native needs no mandatory closure field. A final PR
may use `Closes #N` only when that merge completes all obligations. Intermediate
PRs and results with remaining Apply, publication, live verification or other
work use `Related to #N`; once those obligations verify, PM closes and reads back
closure. Missing completion intent calls for clarification, never unsafe closure
or an invented indefinite hold. Keep integration, refresh and closure distinct
in a concise owner report with links, material limitations and next actions.
Record material evidence that would otherwise be lost in existing Task/PR records.

See the [walkthrough and source scenarios](native-workflow-test.md) for
qualification. Existing assignments retain their frozen terms throughout.
