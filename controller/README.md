# Codex relay routing

Load an explicit [consumer configuration](../consumer/README.md) before execution.

For owner acceptance and ordinary authorized standalone/manual work, see the
[Task workflow guide](../docs/task-workflow.md#owner-acceptance-and-execution-routes).
This contract describes native Relay routing, not a requirement to fabricate
native admission for the standalone route.
A Task marked `Authority model: github-native-v1` uses its current stable charter,
applicable trusted Decisions and an independent exact-head native Change Request
when remediation is needed. New schema `4.0` execution snapshots are created by
trusted Writer at admission; no complete public Task Request or authored Step is
required. Writer resolves route, profile, scope and starting facts and allocates
Step once in the protected attempt record. Labels and titles are projections.
The current Node runtime accepts schema-v4 admissions only; legacy Issue parsing,
complete v3 Request selection and CR2/YAML execution are retired. Exact already
admitted schema-v3/legacy operations complete, publish or recover through their
frozen original source and unchanged bindings. Fresh unmarked work fails with
`CURRENT_PROTOCOL_REQUIRED`; historical Requests are opaque evidence and supply
no execution fields or additional migration gate.

A trusted historical schema-v3 Decision can remain in native provenance. Exact
already-admitted v4 result handling verifies its selected native identity and body
hash. For fresh work, later active v4 Decisions must already replace every effective
historical amendment field; no extra Decision or formal supersession is required
when existing evidence does so. Still-effective unhandled v3 semantics stop with
`CURRENT_PROTOCOL_REQUIRED`. A current decisive PR remediation review must be v4;
old Request history does not establish a separate purpose/scope amendment gate.
Use the [authority contract](../contracts/README.md#github-native-task-authority)
for migration, trust, supersession and selected context.

Fresh Issue work, explicitly authorized Issue implementation continuation or
applicable PR remediation starts when the configured owner applies a ready
command to the canonical GitHub target. Use `codex-ready-app-server` for the
standard App Server, `codex-ready-app-server-privileged` for the explicitly
authorized privileged target, or `codex-ready-manual` for the copyable handoff. The
[admission workflow](../vibevm/vibepacks/org.jresearch.ai/codex-relay/v12.1.0/skill/references/workflow.md#author-and-admit-current-work)
describes direct owner and explicitly authorized orchestration client submission.
Owner `workflow_dispatch` on the configured base branch remains an optional
fallback with `task`, optional `step`, `route` (`manual`, `app-server` or
`app-server-privileged`) and optional `pull_request`. It uses the same current authority and Step allocation.
Exact old replay and recovery stay on their original route and runtime.
Generated workflows skip the old CLI label and dispatch route. The installed
Writer refuses a new CLI admission from a stale workflow before consuming the
owner command or reserving a Step. Existing attempt bindings still select their
original recovery path.

App Server admission resolves the selected repository's
[`repositoryAppServerTargets` entry](../consumer/README.md) from the installed
consumer configuration. A missing entry reports `APP_SERVER_TARGET_NOT_CONFIGURED`
before any Developer starts or Step is allocated. Writer verifies and records the
native App Server command, reserves the same automatic controller slot, and binds
the configured socket, checkout parent and optional Desktop `projectRoot` to the immutable attempt. The installed routing
workflow must expose the new command. Generate and integrate the updated
[workflow projection](../deploy/README.md#workflow-projection-and-pinned-runtime)
for each repository that needs it.

At a genuinely new routed admission, Writer reads the canonical Issue's single
valid `step-N` position under its existing serialization lock and compares it
with successful durable admissions. The next Step is N+1; without a label it is
last admitted Step+1, or 1 when neither exists. An owner-maintained position
above Writer history permits standalone iterations. A position below successful
history, malformed/conflicting labels, overflow or a concurrent position change
fails with an actionable diagnostic. Rejected launches allocate no Step;
same-attempt replay/recovery retains its Step. The label supplies numbering,
never execution or admission authority. Writer projects the position only after
durable admission and verifies the native result.
A fresh command may admit independent work while an earlier Outcome is missing;
physical resource, exact-ref and publication guards still apply. Writer projects
the admitted Step/title on the Issue and each validated bound manual/automatic
result PR through one shared path; delayed association and safe same-Step repair
reuse that path without author restrictions or historical synchronization.
Exact older attempts preserve their original Step and projection checks through
their frozen runtime; they supply no fresh-admission authority. The `step` namespace remains
reserved; Step alone never launches work.

The trusted Writer verifies the owner actor and triggering actor, repository,
workflow path, first native run execution, native title binding, current command
event, canonical Issue and applicable starting-head/CR authority. Issue label events use `issues`;
PR label events use `pull_request_target` to run the default-branch workflow,
with read-only workflow permissions and a trusted configured-base checkout. PR branch
bytes are never executed by this routing job. Once the owner event, target and
ready command are safely bound, the Writer reserves that event in the existing
bounded attempt record and consumes the command exactly once, including when
Step or Issue/CR/head admission is rejected. Safe rejection publishes one
`BLOCKED_BEFORE_WORKER` Outcome on the bound target; no Codex worker starts.
`CURRENT_PROTOCOL_REQUIRED` is outside that domain-blocker path: it stops before
new admission reservation, ready-command consumption, Step projection, worker
launch or Writer Outcome. A protocol mismatch cannot fabricate an old-schema
BLOCKED chain; the visible diagnostic identifies the current-v4 correction.
Correct the metadata/authority and apply the ready label again for a fresh
event. A rejected compatibility Step cannot become valid through a later label
repair. New schema `4.0` admission binds the resolved protected snapshot instead.
Unbound, unauthorized, stale or cross-target commands cause no label mutation or
unrelated publication. Before a target is trusted, `OWNER_RUN_NOT_ADMITTED` remains an
unbound rejection: no worker, ready-label consumption or target-bound Writer
Outcome is authorized. The routing JSON and Actions admission warning include
an allowlisted `reason` naming the first failed predicate (`run_id`,
`repository`, `actor`, `triggering_actor`, `status`, `workflow_path`, `event`,
`head_branch`, `run_attempt`, `run_title`, `subject_number`, `issue_kind`,
`pr_base_repository`, `pr_head_repository` or `pr_head_branch`). Raw API values
and protected consumer expectations are not projected. Older installed helpers
may supply only the common code; missing reasons remain unknown. Inspect the
original owner run and configured expectations before a fresh owner command;
do not look for an Outcome on an untrusted target or blindly replay the run.
Later run readback cannot reconstruct the status observed by the guard. A
successful Actions wrapper reports a handled stop, not admission or execution.

Native v4 consumption reserves one DELETE of the original
ready label, revalidates immediately before it and checks native timeline IDs
afterward. GitHub has no atomic event-conditioned DELETE: a replacement in that
interval may already have been erased. `READY_EVENT_REPLACED` or
`READY_CONSUMPTION_UNCERTAIN` retains the original attempt, launches no worker
and emits an actionable owner diagnostic; the DELETE is never blindly repeated.
Inspect the target, remove any remaining ready label and apply the intended
command in a later second. `READY_EVENT_AMBIGUOUS` rejects multiple distinct
ready events in the same timestamp second before consumption; identical native
event deliveries deduplicate by ID. Individual Step-label operations preserve
new ready labels. Retained v3/legacy consumption and exact replay keep their
original contract. Step stays in place. `runId` / `run-<runId>`
identifies the attempt inside its configured repository and installation. Protected
records verify the explicit repository; separate installations retain separate
roots even when native numeric run IDs coincide. Each runner journal uses an
exclusive initial file reservation and a Linux kernel lock for that run across
checkout, inference, collection and handoff. A competing same-run controller
reports `ATTEMPT_CONTROLLER_BUSY` without touching the original controller's
diagnostics or completion receipt. Independent run locks do not serialize model
calls; process death releases the lock while retained execution state still
prevents unknown work from being inferred again. Same-run replay cannot repeat a model call, and a fresh run cannot
reuse the consumed native command event. The event must be the latest ready
transition, authored by the owner, no more than two minutes before native run
creation. A later distinct native owner command may request an independent
attempt before an earlier attempt completes; it cannot reuse the earlier event
or authorize another invocation of that attempt. Retained v3/legacy prior-run
ordering remains unchanged. Stale commands fail closed; no retry queue is created.

The default SERIAL projection uses native Actions `queue: max` in the shared
control group. An explicit bounded parallel projection retains that queue
guarantee for each native run, using `<namespace>-control-${{ github.run_id }}`,
with installed execution slots providing finite capacity and protected Writer
reservations guarding actual shared resources. Independent automatic or mixed
attempts on the same Task can overlap when those resources permit it.
The pool bounds active automatic controllers to the configured slot count;
`queue: max` bounds native waiting to 100 per concurrency group. Distinct run
groups can also wait for the finite runner pool, so this is not a single
installation-wide pending-count limit. Native overflow or owner cancellation
before admission leaves the ready command unconsumed and visible on its target;
inspect its native and original protected state before using any shared resource. Cancellation
after reservation preserves that attempt and cannot trigger new inference.
The routing workflow uses an `exec` controller launch so native SIGINT reaches
its cancellation handler. Cooperative cancellation waits for the model-UID
launcher's group-reaping acknowledgement before durable terminal routing. Caller
lifetime pipes also request cleanup when the controller or dispatcher dies;
an abruptly killed controller may leave no terminal receipt, which remains an
unresolved original attempt even after physical child exit. Its uncertainty
holds only the resources it can affect; missing logical completion alone does
not block an independent Task or Step. Neither native
`cancelled` nor successful group signalling proves containment by itself.
Native groups coordinate only their GitHub repository; distinct repository
installations need separate protected paths and qualified host identities.
The two-minute ready-event check compares
event time with native run creation, so later job waiting does not change that
comparison; current authority and protected prior attempts are still verified
at admission. Native scheduling does not reserve a Step or permit a retry.
See [control scheduling](../docs/concurrency-scheduling.md) for cancellation,
overflow, runtime bounds and qualification limits.

A schema `4.0` native `REQUEST_CHANGES` binds the exact repository, PR, branch,
base and reviewed head, findings and bounded execution overrides. It does not
contain Step, require a replacement Request or independently authorize Task
closure. Reviewer publishes the independent review; Writer allocates Step and
projects metadata only when remediation is admitted. Repeating publication
retains the same native review ID. `APPROVE` allocates no Step. Remediation must
match the applicable CR's execution requirements; display metadata never replaces
that authority. Reserved historical Reviewer publications retain their original
body, authored Step and projection anchor. A missing old anchor may return
`LEGACY_STEP_BINDING_REQUIRED`; reconcile the original binding under that
operation's authority and replay its original payload, preserving the native
review ID and Step. The removed owner metadata CLI is not a recovery interface.
There is no Step-history scan, counter, registry, ledger or workflow engine.

Actions evaluates native metadata at run creation. Issue names use the Issue
number and native label projection, for example
`Auto implementation · Task 12 · step-5 · codex-ready-auto`. Unrelated Issue
labels also appear purely for display; adding, removing or reordering them
does not change launch authority. Admission binds only the ready command and
Step display metadata in the Issue label projection; new schema `4.0` execution
uses the Step resolved by Writer. PR names use the existing
synchronized bounded title, for example
`Auto remediation · PR #13 · Task 12 · Step 6 · CR purpose`. Manual
names begin `Manual handoff`, and App Server names begin `App Server implementation`
or `App Server remediation`. Descriptive PR tails are bounded, and Task/Step
lead the title. A stale ready command blocks admission; compatibility Task/Step
projection checks remain unchanged. Neither Issue prose nor arbitrary PR/CR prose is parsed to construct
the pre-start name.
This uses GitHub's native [run-name contexts](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#run-name)
and [label projection/join expressions](https://docs.github.com/en/actions/reference/workflows-and-actions/expressions#join).

Current schema-v4 admission resolves repository starting facts from the stable
charter's effective trusted Decisions, exact refs and any applicable CR. Omitted
facts use the configured base at admission and
`<taskBranchPrefix>task-<issue-number>`; they do not select old Issue execution
fields or a historical complete Request. Exact older attempts retain the facts
and validation rules of their frozen original runtime.
The Issue template asks for an explicit closure decision. Missing or malformed
closure selects `keep-open` with an operator-visible warning.

For new schema `4.0` Issue work, independent advancement of the configured base
preserves the immutable admitted starting commit. For work starting from
the published base, admission and worker preflight resolve accepted ancestry.
Checkout fetches the selected ref directly. Writer uses the fetched base objects
for its ancestry check before a new push. A fresh task branch starts at the
admitted commit, excluding unrelated later main content. A diverged/replaced base,
unavailable commit or moved task ref still blocks. Issue continuation keeps its
exact task head; PR remediation keeps its exact admitted integration-base gate.
Retained schema `3.0` and legacy attempts keep their historical checks.
These base observations apply to active admission, preflight, checkout and
ordinary progress publication. Exact-attempt publication and terminal
prepublication recovery retain their original evidence and authorization gates;
recovery does not acquire an additional current-main ancestry requirement.

<a id="same-cr-continuation-after-a-blocked-result"></a>

## Same-CR continuation at a published result

For schema-v4 PR remediation, the native CR's reviewed head **A** remains
immutable finding provenance. A later starting head **B** can be admitted for
the same Task, PR and CR only from the preceding protected Writer publication
lineage. A terminal Outcome verified at its canonical native target must
attest that exact result in its original status. Automatic attempts require the Writer's verified
`publishedHead`; manual attempts require the protected `manualSubmission`, its
original admission/claim digest and the canonical Writer Outcome. A worker claim,
an arbitrary current PR head or a local unpublished commit cannot establish B.

A new Decision is needed only when the continuation changes effective
authority or an explicit hold. Unchanged authority needs no repeated technical
continuation Decision. A genuine new owner ready event admits the next Step at B;
a Decision alone neither allocates Step nor launches work. Writer verifies the
original admission, attempt, Task/PR/CR, branch/base, source digests, configured
native Reviewer/Writer Bot identities, exact native Outcome/body bindings and
Git ancestry/ref observations. The live CR must remain current and executable
with original reviewed head A, while the live PR/ref must match proven B.
Unresolved or unknown publication in that required predecessor lineage, moved or foreign heads,
changed base/branch, stale or missing CR, altered authority/publication evidence,
replayed ready events and unsafe route/profile changes stop admission. Ordinary
replay/recovery still keeps the original attempt and cannot run inference again.

Admission verifies Draft at B through a bounded lifecycle intent keyed by the
new `runId` in `pr-lifecycle-admission-v1`. This is separate from the existing
review-ID-keyed `pr-lifecycle-v1` receipt for A; original lifecycle, journal and
Outcome records are retained unchanged. The public `begin-remediation` operation
continues to accept only the original current CR's reviewed head A. The internal
continuation intent cannot turn an arbitrary head into review authority.

The same run-scoped namespace also permits a fresh admission at unchanged A
when trusted Task Decisions changed after an earlier terminal prepublication
BLOCKED. Writer verifies that the original review-ID receipt is settled and
still bound to the same repository, PR, review and reviewed head; it retains
those original bytes and reserves the new admission's Draft observation under
its `runId`. A pending original intent or mismatched effect remains blocked.
Same-attempt replay keeps the selected admission namespace. A fresh checkout at
the exact published head needs no old-worktree recovery or replacement CR.

For a verified SERIAL-to-managed transition with plural repositories, the
review-ID lifecycle store coexists with preserved flat `pr-lifecycle-v1` receipts.
The existing protected transition receipt and original consumer identify the
flat records' anchor repository. Every operation validates the complete retained
and configured namespace tree before using a selected receipt; foreign, corrupt,
ambiguous, colliding or unresolved original intents fail closed. New receipts
are written only under `pr-lifecycle-v1/repositories/<owner>/<repository>/`.
Equal review IDs in different repositories remain independent. Completed flat
receipts remain byte-for-byte read-only: exact current-review/authority replay
can confirm an already-Draft PR, but cannot reserve another intent or change PR
state through that receipt. Current namespaced intents retain exact binding and
lost-response reconciliation. This adapter does not relax the generic attempt
or publication namespace guard, rewrite transition provenance or original state,
or qualify an installed release. A retained unresolved intent requires its own
original-authority disposition; the adapter never adopts it into a newer CR.

PR #134 and run `38813244210` exposed the old coupling of reviewed head and
continuation starting head. The transient Ready/new-current-head-CR bridge used
under that installed protocol was a temporary workaround. It is obsolete under
this corrected, qualified protocol: a new CR solely because trusted Writer
advanced the blocked result head is unnecessary. Historical PR/CR/Writer/review
evidence remains unchanged. This source contract and its tests do not establish
installed qualification or authorize deployment; retained schema-v3 and legacy
admissions keep their original contract.

## Issue-authorized implementation continuation

Current Issue implementation uses the stable charter and trusted Decisions to
resolve scope and repository starting facts. It does not parse the former
`Implementation continuation head/branch/pull request` prose fields or select an
old complete Request. A trusted current Decision can select these starting facts
through its bounded `amendments` object, for example:

```json
{
  "branch": "codex/task-42",
  "base_sha": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "starting_head": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
  "existing_pr": 43
}
```

Use the actual complete commit identities and PR, with current purpose/scope and
existing permission boundaries. `existing_pr` is `null` only when the selected
branch has no current open PR. This example is part of a trusted schema-v4
Decision, not a standalone launch command. A new Decision is unnecessary when
existing effective authority already supplies the required direction and facts.
Writer can carry forward its exact previously published head on the same branch
when no new trusted starting pin replaces it; caller JSON or arbitrary PR
movement cannot supply that provenance. See the
[authority contract](../contracts/README.md#github-native-task-authority).

For a fresh Issue Step, an absent task ref starts from the authorized base. A
precreated ref at that same commit can be used directly. Writer records its
observed head for the ordinary non-force publication. An automatic retry after
completed automatic no-change Steps can also start from the current authorized
base. Writer requires a continuous protected admission history for those Steps
with finalized Issue Outcomes, no admitted remote branch or PR, and no
publication receipts or pending intents. It verifies the exact ref is absent
and checks for native PR history on that branch. The prior source/result SHA
remains in the original Outcome. A gap in the history, lost published ref,
unexpected live head, or failed lookup stops automatic recovery.

When the preceding PR
merged the retained result into the configured base, deleting its branch or
recreating it at the new authorized base permits a new Step on the same name.
If the branch still points to Writer’s published head, a new Step can continue
there after the merge. The prior admission and result keep their original
identities. A different
live tip, unresolved prior publication, or loss of unmerged retained work
requires reconciliation. An explicit continuation must still match its selected
head and PR. Writer checks existing branch PRs across bases before using the
branch. The selected PR must be unique and match the configured repository/base,
canonical Issue linkage and exact head. Step labels and bounded Task title must be compatible
with the admitted projection; conflicting future-Step or foreign-Task metadata
stops admission. Writer pins the existing PR number in the attempt record and
projects its newly admitted Step/title. Closure, disappearance or replacement
cannot authorize another target or a replacement PR.

Apply `codex-ready-app-server` for standard App Server execution,
`codex-ready-app-server-privileged` for explicitly authorized work on a configured privileged
App Server, or `codex-ready-manual` to the
canonical Issue for the intended route. This keeps the authenticated Writer publication identity and needs no Reviewer
CR merely to continue authorized implementation. The executor chooses ordinary
local Git methods, including task-owned commits, accepted-upstream integration,
conflict resolution and organization of its own unpublished work. Preserve the
published frontier and other people's work. Original authorship is preserved as
data; it is not authentication. Writer imports bounded object bytes into a fresh
trusted repository, scans every introduced reachable commit/tree/blob including
intermediate deleted content, and publishes only by a non-force push after live
ref and authority checks. No local Git method grants PR integration authority.
Each genuinely new admitted execution receives the next Step through the current
numbering procedure. Local corrections and exact replay/recovery keep the same
admission and Step. Exact already-admitted legacy/v3 operations keep their original
facts, Request/CR bindings and Step under their frozen source; no successor Request
or owner new-phase CLI is part of the current path.

Before the first continuation push, Writer requires the remote at the admitted
starting head; after its own publication it requires `publishedHead`. It
revalidates live authority and the pinned PR, then reobserves the exact previous
Git ref before reserving the ordinary non-force push. Observed remote movement
blocks publication. Exact post-push observation and the existing uncertainty and
owner-authorized recovery rules remain in force. Ref observations and non-force
push do not provide atomic compare-and-swap against external ref changes. No new
service or state registry is introduced.

## Issue publication and worker handoff

For a migrated Task, authority parent and result surface are separate. New
schema `4.0` attempts bind the exact charter, active Decisions and applicable CR
by native body hashes, together with the protected
admission digest, attempt and Step. Already admitted schema `3.0` attempts retain
the exact native Request reference; previously admitted snapshots preserve any
original compatibility Request binding. Writer posts
the terminal typed Outcome on the unique durably known PR, or the Issue before
PR creation and for legitimate no-PR/no-change work. A pending PR creation
intent or ambiguous artifact blocks surface selection; it cannot fall back to
the Issue. A no-change handoff requires route-specific completion evidence,
collection at the admitted source head and current authority. Known local
source residue prevents a no-change handoff. A preserved collection with
incomplete worktree observation discloses that limitation. A no-change handoff
performs no push and creates no PR. The ordinary native `issue_comment` event
on that
typed Outcome is the completion signal: automation verifies Writer identity,
authority/admission or compatibility Request, attempt and immutable result before acting. No additional label,
receipt comment, Check or parallel completion ledger is needed.

### Retained automatic CLI attempts

The current router starts automatic work through App Server. An old workflow
projection cannot admit fresh CLI work. An exact older run can reconcile its
already recorded result or contained publication through its existing evidence
and recovery path. When an old reservation has no worker receipt, the installed
Writer returns `LEGACY_CLI_EXECUTION_RETIRED` before advancing the reservation
or consuming its command. Keep the original runtime and use the applicable
original-attempt recovery or [pre-dispatch finalization](#pre-dispatch-admission-finalization)
procedure. The fixed dispatcher supports the separate operator smoke and its
runtime probe. Invocation without an operator mode reports
`LEGACY_CLI_EXECUTION_RETIRED` before reading a worker envelope.

### Automatic Outcome size and worker claims

Retained CLI attempts can carry a worker summary of up to 16,384 Unicode code
points. The protected runner journal records the route-specific handoff before
collection and publication. For new App Server attempts the admitted target
binds `native-report-v1`. Its checkpoint carries the attributable native report
and execution observations. Writer presents the report as executor claims, with
redaction and a visible warning for truncation. Retained attempts use the
original interpretation of their journal and checkpoint.

An empty, completed continuation can leave the preceding substantive answer
eligible for delivery. Controller checks the original causal root, descendant
returns and native settlement, and records the report turn separately from the
settled turn when they differ. If a late return overlaps or follows that
preceding answer, or the continuation exposes other unresolved activity,
Controller can ask the same Coordinator once to reconcile its report after
settlement. Native item history may omit inter-agent message payloads, so this
ordering alone cannot verify the result. The protected checkpoint reserves the
request and binds it to the original thread and causal root. Reconnect and
recovery read that reservation and native history without sending it again.
The reconciliation report must come from the turn containing the reserved
input and begin after that input completed. Subsequent passive, completed
wakes can advance the settled turn while preserving that report. Later
material activity still requires verified disposition.
If the continuation or its final report cannot be verified, Controller retains
a bounded diagnostic and the existing Writer settlement rules apply.

The journal is host evidence with protected access. Report-sized deliverables
requested by a Task use that Task's authorized artifact route.

Writer redacts and escapes worker claims before measuring their UTF-8 size.
The successful summary can use up to 48 KiB within a 60 KiB budget for the
entire automatic Outcome comment, including the authority block and attempt
marker. Validation claims remain individually bounded and share the remaining
space. Shortened summaries and omitted validation claims are identified in
the visible Outcome, with a limitation recorded in the authority block.
Presentation clipping alone leaves a successful result eligible for independent
review. Reviewers use the actual result and its primary evidence to assess any
gap. Writer reuses the reserved body on publication retry.

A newly generated manual handoff keeps its copyable prompt to approximately
10–15 lines: Task/Step, repository, canonical authority, exact thread and requested
profile, admitted branch and required starting head when present, and the minimal
instruction to read `AGENTS.md`, current authority and referenced accepted
governance. It directs safe checkout normalization before the head gate, stops at
a real mismatch or protected boundary, and requires one canonical Writer Outcome.
Writer displays the complete prompt in an open text fence and puts the exact
Manual Outcome JSON in a collapsed details section. The visible description
identifies the JSON as the admitted submission binding. The handoff still
preserves all prompt and binding bytes for copying and parsing.
Selected Decision links, integrity digests, scope/policy prose and the full
progress-bounded policy stay outside that prompt; protected admission and native
Outcome bindings retain their exact values. Retained v3 prompts still identify
their exact selected Request. Existing reserved or published historical handoff
bytes and rendering reservations remain immutable.

A manual non-source admission may omit branch/base/head and receives the same
minimal handoff. After an owner-admitted manual session, the owner-managed OpenAI
MCP tool `submit_manual_outcome` submits only `{repository, task, run_id, result}`;
Task and run ID are positive JSON integers and `result` is the complete canonical
schema `3.0` or `4.0` Outcome. No public owner manual-result comment, second
dispatch or approval is required. The qualified mTLS Reviewer ingress invokes a
fixed nonprivileged client and a protected socket-activated Writer capability.
Writer validates the exact admitted attempt, current authority, result and unique
artifact, reserves the result digest, publishes one Writer Bot Outcome and reads
back its identity and exact bytes. The submission remains an execution claim,
not independent acceptance. It does not import Git, launch work, approve, deploy,
merge or close anything. An immutable check/run result does not invent a Git head.

The installed historical `manual-outcome` protocol with owner `authorizationId`
and a canonical `relay-manual-result` source comment remains available for
compatible schema `3.0` callers. It is no longer a required precursor to the
narrow MCP submission. Existing in-flight attempts are not rewritten.

For schema-v4 execution and completion, valid intervening trusted Task Decisions
do not by themselves invalidate ongoing source work or its truthful result. Writer verifies the
original source bytes, native identities and immutable admission, resolves
current trusted Task authority separately, and records the difference in the
same Outcome for independent review. It never rewrites the admission or claims
that the executor satisfied requirements added later. This applies to manual
and automatic completion, including a blocked result when a later action is
no longer authorized.

A historical schema-v4 Issue-parent manual Outcome stays on its original Issue
when a later immutable admission owns the current PR on the same Task branch.
Writer checks the original attempt's PR bindings and publication effects without
adopting the sibling PR or changing its ref, metadata or readiness. An original
PR target, unresolved original effect or ambiguous PR ownership still blocks
Issue publication; only the exact original Issue Outcome POST may be recovered.
The late report remains attributable to its original admission and Step and
grants no acceptance of the current head.

During automatic source execution, added boundary prose, additive scope and
changed validation requirements do not block preflight, contained source collection or ordinary task-branch publication.
The original scope, profile and permissions remain frozen; a later Decision does
not grant the running worker protected operations. Writer records the current
Decision sources and changed fields in the one Outcome. Independent review checks
current requirements, including amended work the worker could not incorporate.
There is no live worker polling, steering service or extra execution for drift.
Already-admitted manual handoff remains conservative about changed boundary and
validation fields before dispatch; its truthful result reporting still accepts
trusted Decision drift.

Task boundaries and acceptance requirements define the work and its evaluation,
not an ordinary stop/control interface. Manual Codex takes direct owner stop or
control instructions in the active session. Automatic execution uses native
GitHub Actions cancellation of its active run: the entrypoint's SIGINT/SIGTERM
handler propagates an AbortSignal to dispatcher/runtime containment. Cancellation
still requires containment evidence and reconciliation of uncertain effects;
GitHub's cancelled state alone proves neither. Admission quiescence only stops
new admissions. This adds no Task Decision cancellation command or polling.

Existing structured `continuation: {"hold": true, "next": null}` remains an
internal safety guard at the applicable effect checks. Removed admitted scope,
changed branch/base/head/PR pins, source/actor tampering, closed Tasks, changed
CRs, foreign or moved refs and uncertain effects retain their guards. Boundary
strings are arbitrary prose: Writer cannot infer whether new wording is a
clarification or revocation. A prose-only prohibition remains a semantic
obligation for its reader and current review. A hold arriving after source
publication does not undo the push or prevent exposing the exact result for
independent review; it still governs acceptance and owner continuation.

Contained collection is a bounded read of admitted task-owned source. It verifies
original sources and identity using reporting validation, so a later hold, scope
removal or changed starting pin does not erase useful local commits before a
publication decision. The runner retains its collection evidence; publication
still revalidates current effect permission and may stop with a truthful BLOCKED
Outcome. Existing retained-source recovery and explicit current owner authority
apply to unpublished progress; a fresh attempt can instead start from the last
canonical published head without mandatory salvage of an old worktree.

Reporting a result grants no new operation permission. Source publication and
other execution actions remain bounded by admitted authority and the concrete
current stops above; revoked permission stops the action while preserving useful
progress and allowing truthful result reporting. Independent exact-head
PR review or no-PR Task Approval evaluates the delivered result against current
requirements. Missing amended work needs normal remediation, and material Task changes
authority after approval requires fresh acceptance before merge or closure.
Native source tampering, changed charter/CR/compatibility identity, attempt or
PR/head mismatches and duplicate delivery still fail closed. Retained schema-v3
Requests and attempts keep their strict historical currentness and bindings;
neither ordinary recovery nor new source code rebinds them.

A schema-v4 manual result explicitly names its target PR in `result.parent`.
Writer checks the authenticated capability and protected admission, repository,
admitted branch, configured base, single Task link (for example `Related to #N`)
and exact Git result head. An existing-PR admission also fixes the PR number.
No PR-body admission digest or PR-author identity is required. Explicit target
publication reads that PR and its trusted authority records; unrelated open or
historical PRs on the same branch do not disqualify it. This is publication of
an execution claim, not a new admission or a judgment of work quality.

Wrong target, repository, Task link, branch, base or head returns respectively
`MANUAL_PR_TARGET_MISMATCH`, `MANUAL_PR_REPOSITORY_MISMATCH`,
`MANUAL_PR_TASK_MISMATCH`, `MANUAL_PR_BRANCH_MISMATCH`, `MANUAL_PR_BASE_MISMATCH`
or `MANUAL_PR_HEAD_MISMATCH` before freezing a new claim. Correct an unreserved
input and resubmit in the same attempt. After reservation the exact claim stays
immutable; duplicate delivery recovers the original Outcome or reports the
specific conflicting/uncertain effect. Relevant unresolved sibling effects
remain protected. Historical reporting does not mutate successor lifecycle.

Writer publishes and reads back one Bot Outcome before making the same exact
open PR Ready; BLOCKED keeps Draft and a disposed PR is never reopened.
Authority, head and target are rechecked at lifecycle boundaries. Source CI and
Writer publication do not establish independent exact-head acceptance or a
deployed capability. Implicit automatic PR discovery/recovery still reconciles
its own creation intents and native provenance; it is not a caller-selected
manual target.

Historical schema-v3 result artifacts retain their original `Execution request
native ID` and `Execution request digest` markers and Task relationship. The digest
covers the complete original native Request comment, including its provenance.
Exact old result discovery/acceptance and frozen-runtime recovery keep those
bindings without rewriting the artifact or publishing a fresh old Request.
Current manual results use the explicit schema-v4 target/admission binding above.

For automatic Git publication, only an open PR for the admitted repository,
branch and configured base may receive publication. Closed and merged PRs using that branch remain
history: they neither block a fresh PR nor receive labels, readiness changes or
automatic terminal Outcomes. The manual-result exception above uses the exact
already-disposed artifact without changing its lifecycle. A single current PR
must retain the exact repository, branch
and Issue linkage; multiple current candidates fail closed. Before mutating a
resolved target, Writer records its PR number in the existing attempt receipt.
A missing or replaced target then blocks continuation rather than creating or
adopting another PR. With no current or previously resolved PR, a blocked Outcome
targets the admitted Issue. The same current-target resolution
applies to owner-authorized publication recovery, preserving its exact previous
head check. A reserved PR creation is never repeated merely because no open PR
is visible, including when the created PR has since closed. Before a PR number
has been observed, uncertain creation must reconcile a compatible current PR
carrying the same native attempt marker or stop without another POST.

The automatic worker follows [progress-bounded execution](../docs/execution-policy.md):
it may iteratively diagnose, correct and validate any repository file required
by the admitted goal. Writer identity, the task commit chain, safe Git paths and regular-file modes,
repository sandboxing, secret scanning/redaction, starting-head/branch identity,
and Writer/Reviewer authority separation remain enforced. On the Writer
publication route, the worker hands its candidate to Writer. The Writer publishes
one terminal Outcome, with bounded and redacted worker summary and validation
claims separate from observed Git metadata.
Actual model/effort remains `UNAVAILABLE` unless runtime evidence exposes it;
claims never establish native CI success. Native exact-head CI, independent
review, merge and Issue closure remain separate gates. Unavailable usage is reported
as unavailable; it never authorizes another model call.

Generated automatic handoffs leave routine root/sudo-only installed-runtime
proof to native exact-head CI after publication, whether Writer or the Developer
publishes. When the admitted Task explicitly authorizes functional work in
disposable TEST, the executor uses existing administrative access to perform
in-scope installation, configuration, service operations and rollback under
the owning project's [TEST Environment Authority](../docs/execution-policy.md#test-environment-authority).
A handoff supplies no privileges. Confirm TEST ownership and any required shared
TEST claim, preserve PROD, non-TEST users, credentials and other active work,
and report the specific blocked operation and redacted access evidence if a
required capability is unavailable. Record observed TEST results independently
of native CI status on the exact head.

Before returning, the governed worker reconciles task-owned changes under its
actual identity and permissions: preserve meaningful work in ordinary commits,
remove only confirmed disposable residue when safe, and report anything that
cannot be reconciled. Collection imports object bytes into a fresh repository;
it never runs trusted Git against worker metadata. Git observation failures,
including unreadable worktree paths, cannot stand in for a clean/dirty result.

After known terminal, contained success and durable PR/Outcome publication,
remaining uncommitted/non-ignored residue alone is a green
`COMPLETED_WITH_WARNINGS` handoff. `UNCOMMITTED_WORK_REMAINS` remains in the
terminal receipt, Outcome and workflow warning, including on terminal replay.
It requires reconciliation against the worker claims and published diff at the
next owner/review boundary. The controller does not classify arbitrary bytes as
generated, silently discard or commit them, publish them, or launch another
worker. Blocked execution with unreconciled work and unknown execution,
containment, collection, authority, evidence or publication remain failures.

Run `npm test` here and the affected runtime/contract suites. Consumer-owned
installed runtime/user/sudo proof requires its separate integration checks.

## Lifecycle admission and drain

App Server work occupies an automatic reservation on the selected slot and
records its exact repository target in the admission. While a native turn is
active or its state is uncertain, the gate holds the physical resource and
the Task's original execution boundary. A reconnect uses the recorded
assignment and cannot create a replacement turn. The protected journal binds
terminal status to the original attempt, thread and turn. Writer checks that
evidence before collection. The checkpoint retains the independent execution
checkout and the configured `projectRoot` for targets that use Desktop
grouping. Settlement and collection use the original execution evidence.
Writer displays the original thread UUID, the server-selected profile,
observed subagent use and attributable native usage from the protected journal.
The cumulative snapshot is identified by its reporting turn. Missing native
fields remain `UNAVAILABLE`.

An admitted team target with Subagents On initializes a Coordinator in the
root thread with a separate profile. The Coordinator owns the assignment,
native return, follow-up and final disposition. Native Codex delivers agent
messages and wakes the Coordinator. The controller reads the canonical
structured result from the admitted root and confirms that task-owned turns,
goals and background terminals have settled before handing the result to
Writer. An idle interval after a progress response holds the existing
reservation. A failed child turn can be part of a valid Coordinator
disposition once all work settles. Root usage and any observed Developer
profile selection are reported separately. Reconciliation reads the original
attempt, and cancellation uses its bound root and descendant turn IDs.
An observed spawn whose thread is missing from native inventory leaves
settlement unresolved.

Task/Step naming is best effort: report a harmless
failure or mismatch and continue on the original bound thread. Do not replace
it to repair its name. Native identity, assignment and uncertain effects still
require reconciliation. A new launch for the same Task can select any eligible
route after the original operation is reconciled.


The root-only `relay-admission` helper controls automatic
Issue and CR admission. Its durable gate is
`paths.claimRoot/admission-v1.json`, outside runner and worker write access.
The gate and Writer share `publication-v2.lock`. New automatic admission checks
the gate and reserves `controllerLifecycle` in the existing Writer attempt
record under that same lock, before consuming the ready label. Quiesce closes
the gate under the lock, so it cannot race an admitted execution reservation.
A refused automatic launch reports `ADMISSION_QUIESCED`, starts no worker and
does not claim a terminal Outcome. Manual handoff and publication-only recovery
retain their existing authority and remain available.

Physical slot occupancy is separate from the complete controller lifecycle.
A manual handoff alone does not occupy an automatic slot. A matching retained
journal can release a slot once the returned child is verified reaped (or
verified not started with containment unnecessary) and complete collection has
durably recorded `collection.preserved: true`, an exact head and a known
clean/dirty observation. Collection writes that receipt before Writer publication;
all work remains in the original per-attempt checkout. Unknown children or
incomplete preservation hold the affected slot. Existing strong terminal
receipts remain valid without adding fields to historical records. An unrelated
known slot is excluded before its journal is read; unresolvable shared resource
or migration ownership still fails closed with the conflicting identity.
Pending publication retains its exact ref/PR/operation guard and original
read-back recovery, independently of physical slot availability.

The lifecycle reservation covers the controller invocation through checkout,
execution, containment, collection and Writer finalization. An already
admitted invocation can finish while quiesced. For App Server, the final
controller call can durably record exact native containment even if the
execution failed or Outcome publication was unavailable. Writer obtains this
disposition from the matching protected journal. The caller cannot assert it.
A failed or missing final report remains a result failure. The current native
report route can record terminal containment after its bounded disposition wait
when the original turn and descendants have settled.

A contained attempt with no unresolved external effects can drain for ordinary
maintenance without an Outcome. A fresh owner launch for the same Task can
also proceed after Writer verifies a complete App Server containment receipt,
settled effects and the new launch's current authority and starting state.
A pending ref, PR, relationship, handoff, ready-label or comment effect retains
its exact recovery guard even after resource release. A sealed Outcome comment
without its final receipt is publication in progress. Exact result acceptance,
same-CR lineage to a changed head and consumer configuration replacement retain
their original evidence requirements. An App Server reservation can be active
before dispatch creates a journal. With a matching journal, an active
reservation whose original controller lock is free is reported as unknown,
including when execution stopped before recording a return or diagnostic.
Native activity and unknown containment retain the reservation. Older attempts
without lifecycle metadata retain their existing terminal journal contract.

#### Reconciling an exact retained App Server attempt

An authorized host operator can use the root-only `relay-admission
inspect-app-server-settlement --run RUN --task TASK --step STEP` operation to
check a retained active lifecycle with a protected App Server checkpoint and a
missing Outcome. `settle-app-server` takes the same identity and stores the
observed native containment in the existing Writer lifecycle record. Both
operations acquire the installation Writer mutex and try the original
controller lock without waiting. They require the original first routing
workflow to be terminal and readable through the public GitHub run API, and
the original selected App Server instance, workspace, user message and native
history to match. The observer checks descendant identity, root and descendant
turns, goals, queues and background terminals. Unavailable, active or changed
evidence stops settlement. Private or otherwise unreadable workflow evidence
also stops this route.

Settlement leaves the original journal, checkout, result requirements and
pending Writer effects available for their original recovery paths. It sends
no execution message, interrupts no work, creates no PR or Outcome, and blocks
full execution replay of the reconciled attempt on the current controller.
Run the read-only inspection first and review the reported containment and
publication state before the separately authorized settlement. An existing
valid completion receipt makes repeat settlement idempotent. Inspect the
installed admission status afterward. Reconcile any pending publication through
its original exact-effect recovery procedure before maintenance or a fresh
same-Task launch. A later authorized launch leaves this attempt's journal,
checkout and absent Outcome as recorded.

When the previous installation is itself blocking Apply, a separately
authorized operator can run the same source-controlled CLI from an
independently accepted, hash-verified product source staged under a root-owned
protected directory. Use the existing installation's protected consumer JSON
and repository selection, for example:

```sh
env -i PATH=/usr/bin:/bin LANG=C LC_ALL=C \
  RELAY_CONSUMER_CONFIG=/etc/example-relay/consumer.json \
  RELAY_REPOSITORY=example/consumer \
  /usr/bin/node /opt/example-reviewed-source/controller/src/admission-cli.mjs \
  inspect-app-server-settlement --run 123 --task 45 --step 2
```

The staged CLI takes the existing mutex itself. Use the same accepted source
and binding for `settle-app-server` if authorized. It changes no activation
pointer or service. If the protected checkout, original lock, GitHub evidence,
or native evidence cannot be established, leave the original state in place
and retain the diagnostic for the operator. A terminal GitHub check or runner
idleness alone never resolves the admission.

Drain polls bounded snapshots and releases the Writer lock between snapshots,
allowing admitted controllers to finish. Each snapshot allows
the protected retained-history inventory the remaining overall drain
deadline rather than a separate five-second subprocess limit. The one-second
lock acquisition wait remains unchanged; contention permits another observation
while the deadline remains. A slow inventory does not bypass any history checks.
Drain emits bounded active/unknown counts, elapsed time and up to 20 verified
pending Task/Step/run identities on stderr when inventory changes and every
thirty seconds while unchanged; stdout remains one JSON receipt. Pending
identities include the configured repository and an explicitly recorded,
configured execution slot when known, including peers in a multi-repository
installation. Historical absent locations stay absent. These fields are
projections of the protected inventory, never caller-selected metadata. Timeout, unreadable state or an unknown attempt preserves quiesce for
owner inspection. Drain neither relaunches Codex nor discards retained work or
diagnostics. During ordinary managed-pool Apply, this gate follows the native
runner eligibility pause and physical drain. Graceful stop continues to close
admission while leaving the units online. See the
[Apply contract](../deploy/README.md#shared-managed-general-runner-pool).

For new native automatic label admissions, Writer stores a pre-dispatch marker
with the reservation before projecting the Step. It retains the marker through
the ready-label DELETE intent and stores the durable `readyConsumed` receipt
without removing the marker before returning a launchable envelope. Before that
receipt, the exact original marker with no journal or checkout proves that the
controller did not receive worker launch authority. Writer resolves that
evidence in the retained record's configured repository and original slot,
including when admission is for a different repository. The scan grants no
execution or recovery authority over the retained attempt. If inventory
blocks a fresh admission, the pre-worker diagnostic identifies the conflicting
run, its verified repository and slot, and whether the reservation is active,
release is unproven or the evidence is unreadable. After consumption, the
marker alone does not prove whether the returned envelope reached a worker;
inventory keeps the attempt active/unknown until trusted controller completion
provides the matching terminal journal and containment proof. Only then does the
physical slot become available and the completion operation retire the marker.
Missing or conflicting evidence remains unknown. The original Step and
ready-event identity remain reserved; replay of the marked attempt cannot resume
deletion or launch a worker.

The physical slot and native effects remain separate. A pre-consumption marker
can release the slot only with the exact no-worker proof above; a consumed marker
needs terminal containment evidence or the explicit original-run finalizer. A
ready DELETE or blocked Outcome publication with an uncertain result remains
unknown to drain and normally blocks a fresh Step until reconciled; it is not
permission to repeat the DELETE or publish another Outcome. Writer may retire a
`READY_EVENT_REPLACED` predecessor only after the exact no-worker record, original
first-attempt failure, unchanged events, sealed unedited BLOCKED Outcome and a
distinct durable owner admission all revalidate. The Outcome is published inside
the original routing run, so its comment timestamp can precede that run's final
`updated_at`; this ordering is expected and is not a retirement failure. The
successor owner event must still be strictly later than the Outcome.

Admission of otherwise valid new work is independent of that predecessor
receipt. When only the predecessor's retirement evidence is missing or
contradictory, the new owner admission may proceed after its own authority,
resource and no-conflicting-effects checks; the old record stays unknown and
continues to block drain until a later valid admission retires it. If interruption
occurs after the new admission is durable but before ready-command consumption, the
same exact run can recover on an Actions rerun (`run_id` unchanged,
`run_attempt` incremented) while its ready command remains unconsumed. Writer
revalidates the live run's workflow, repository, owner and triggering actor,
target and command identity, and requires the original durable admission with
no consumption intent, journal, checkout or publication effects. The original
replaced predecessor must still be its failed first attempt. This recovery
reuses the stored Step and event, writes no second admission, and never repeats
a prior DELETE. An already finalized predecessor receipt is reused only for its
exact successor envelope digest. Automatic replay revalidates the
open admission gate and original slot before changing the ready command, then
allows only the first journal reservation for that exact unconsumed run. Once
the command is consumed, a marked attempt can return for publication only
when its original journal proves a contained execution and the exact collected
candidate recorded in Writer’s pending push intent or verified publication.
Writer reconciles that candidate against the retained checkout and task ref.
A changed candidate or ref stops replay and preserves the publication evidence.
This path reuses the original admission without another worker launch or push.

A missing, edited or ambiguous Outcome still cannot retire the predecessor.
A projection failure before a DELETE intent has no such
pending ready-label mutation and does not indefinitely occupy the lifecycle gate
when the protected no-worker evidence is complete.

The gate binds one lifecycle operation UUID, the exact selected target and the
consumer digest. Its phases are `open`, `quiesced`, `drained`, `applying`,
`verified` and `recovery-required`. A successful graceful stop retains
`drained`, which is still quiesced admission. Initial installation initializes a
missing gate but preserves existing state. Managed lifecycle installation only
reads the required gate; a missing gate fails closed. No restart, failed apply or recovery
implicitly reopens admission. Resume requires an explicitly verified installed
revision and no active or unknown attempts. The public deployment coordinator
owns deployment authority and same-operation verification; the helper stores
only lifecycle control state and reuses the existing attempt records.

Apply uses the same operational inventory for a code-only replacement and a
consumer digest change. An active reservation may still reach its runner.
A held controller lock can indicate collection or publication even when the
worker has already returned. Both cases use the normal bounded drain. A later
locked read verifies that the affected worker has stopped before replacement.
Missing, unreadable or mismatched execution evidence blocks cutover when it
leaves containment unproven. The original controller receipt can establish
containment on its own. Earlier executions without that receipt use their
bound runner journal. The retained SERIAL reader still validates its frozen
source, envelopes and gate before applying the maintenance rule.

The Writer mutex excludes live trusted writes during cutover. Outcome quality
and publication state, PR metadata, and historical ref, comment and handoff
intents remain inputs to the original Task and recovery operations. A manual
handoff has no installation-owned worker. Maintenance leaves original attempt,
journal, checkout and recovery bindings intact. Fresh mutation of old attempts
under a new consumer digest remains forbidden.

The root helper exposes the read-only
`consumer-transition-preflight --desired-digest SHA256` observation. It returns
the current and desired digests, operation/target, active and unknown runs, and
`eligible`. Preflight permits active controllers to reach bounded drain. Unknown
worker containment makes preflight ineligible. This observation allocates no
attempt and changes no gate. The final check requires both sets to be empty
under the Writer lock after admission quiesces.

The Git installer authenticates the old consumer before importing that runtime.
A drifted file may be overlaid with independently proven old bytes only in a
private read-only mount view for preflight. The selected Git commit remains
the sole desired configuration. After preparation/drain, the actual canonical
consumer must be proven again; an available private old view alone cannot
authorize reopening admission.

During the short active install, a root holder can retain the existing Writer
mutex. Its private receipt is checked against the actual kernel flock, process
birth, descriptor/inode, operation and frozen target before the bounded admission
prefix or publisher reuses it. It creates no native admission or replacement
publication authority. Before any active effect, a failed final proof can
restore the exact original open gate only while the complete old-availability
proof remains valid. Attempt/history records are preserved. Post-mutation
failures retain their original forward-recovery boundary; see the
[installation preparation contract](../docs/git-managed-installation.md#preparation-before-cutover).

During `applying`, the trusted backend records its original Reviewer,
production-runner and general-runner activity/enablement intent through
`snapshot --operation UUID` with bounded JSON on stdin. Additional runner
intents use exactly `slot-<slot-id>` keys;
`primary` retains the `general` key. Snapshot keys must match the immutable
consumer topology bound by the existing digest, including all configured slots.
The previous three-component format and optional `manualOutcome` key remain
valid when no additional slots are configured. A managed dedicated App Server
adds the complete optional pair `appServer` and `appServerSocket`, preserving
daemon and control-listener intent independently. The socket-activated proxy
has no separate enablement intent. Unconfigured installations retain their
prior shape; a managed backend can omit both new keys only when both units
are proved absent. Older retained snapshots keep those components inactive
through installation and recovery. The gate stores the
first complete known snapshot in `previousActive` and returns that same intent
on subsequent calls for the operation. A failed activation therefore cannot
replace formerly active intent with the failure's current inactive state.
Recovery retains this snapshot; successful resume clears it. Unknown or
incomplete activity cannot establish a snapshot or deployment proof.

An explicitly owner-authorized recovery may select an exact accepted rollback
revision through the root-only `recovery-target --operation UUID --target SHA`
operation. It requires the bound `recovery-required` phase and no active or
unknown controller records. It changes only the target, retaining the original
service intent for the same operation. Ordinary apply cannot retarget its
admission; rollback still requires installed verification before resume.

## Reviewed base reconciliation

A dirty reviewed PR may enter remediation through the owner's ready label or optional dispatch.
Its current Change Request, linked Issue, branch and exact task head remain
mandatory. The admitted base is an immutable input identity. Verified descendant
advancement of the configured base is ordinary integration context; replaced or
unrelated base history and movement of the task's own remote head stop the
specific publication. Checkout and publication verify ancestry, while current
merge compatibility is evaluated separately. Conflict resolution stays within
the authorized development cycle.

Implementation and remediation support ordinary local Git graphs and preserve
original author/committer data. Task head ancestry must preserve the admitted
published frontier. Newly introduced reachable content is scanned across the
complete graph, including intermediate changes absent from the final tree.
Candidate acquisition reads only the reachable missing closure from loose or
indexed packed objects; unrelated unreachable objects and test residue are not
new publication content. Packed refs are supported. Unsafe metadata and candidate
paths remain rejected, and trusted Git never runs against worker metadata.

A safely imported committed candidate may survive incomplete residue observation
with `WORKTREE_OBSERVATION_INCOMPLETE`. The worktree state is unknown, not clean;
retain the checkout and disclose the inspection gap. This does not permit reading
unsafe links, discarding useful local work, or skipping candidate scans.

A contained successful remediation may return no source change when a finding is
rebutted, already satisfied or not reproducible. Writer publishes the bound
no-change result on the existing PR without an artificial commit. Independent
exact-head review still decides the finding and acceptance.

### Publication, execution handoff and integration readiness

Writer keeps an active implementation/remediation PR Draft. Writer also leaves
blocked, incomplete, failed and unconfirmed handoffs Draft. This includes a
domain `BLOCKED` Outcome and a controller/journal failure after a successful
worker return.

Once execution has settled and Writer publication is verified, an authorized
owner or owner orchestration can use ordinary GitHub Ready for review for the
same exact candidate after disposition of the stopping reason. The owner
preserves the original Outcome and rechecks the exact PR/head and native state.
This separate owner action leaves Writer's technical completion and recovery
records intact. The independent Reviewer applies the current Task authority.

Immediately after its verified non-force progress push, Writer tolerates PR
list/detail head propagation only between that exact predecessor and published
candidate, for the already bound PR. Branch, repository, base, linkage and
Step/title checks remain unchanged. Other reads retain strict observation
agreement, and successful Outcome/Ready handoff still requires the exact
published head. A stale PR read never authorizes another push or a new head.

For an eligible handoff, `finish` publishes and reads back one exact-candidate
Outcome while the PR is still Draft. The new App Server contract uses
`DELIVERED_PENDING_FRESH_REVIEW` (typed `delivered`) to record delivery without
asserting implementation success. `complete-handoff` then reads the protected
runner journal for route-specific completion and containment, complete
collection, exact candidate and the matching durable Outcome. The CLI route
uses its structured result. The `native-report-v1` App Server route uses its
bound native completion evidence and preserves the report for the Reviewer to
assess. Writer neither infers adequacy from prose nor requires a model-authored
status. Writer completes the controller reservation, reserves the exact native
lifecycle intent, revalidates authority, marks that PR Ready and reads back the
same open PR/head/state. Ready means the candidate and report were durably
handed off for independent review. Review, native checks, merge and integration
retain their own evidence and authority.

A failed Ready mutation retains the successful Outcome and Draft. A lost response
or unavailable readback retains the exact pending intent; no Ready success is
claimed. Native state may be uncertain until a fresh read reconciles it. Same-run
replay, or the bounded Writer `complete-handoff` operation with the original
`runId`/`attemptId`, resumes this transition without another worker, push or
Outcome POST. A matching observed Ready state reconciles an accepted mutation;
a fresh observed Draft permits the same idempotent transition. Changed head,
PR, authority or Outcome stops recovery. Completed replay returns the stored
receipt. The runner's terminal receipt precedes Ready; the Writer's lifecycle
receipt records its verified native state. A pending transition prevents a
controller drain from claiming completion.

After successful native `REQUEST_CHANGES` publication, Reviewer returns the
bounded Writer lifecycle action in `structuredContent.pr_lifecycle`. The normal
production routing entrypoint consumes the equivalent action from the verified
current native CR during Writer admission, before reserving automatic execution
or consuming the ready command. Both label and workflow-dispatch routing follow
this path, for automatic and manual remediation. A verified
[same-CR continuation at a published result](#same-cr-continuation-at-a-published-result)
instead binds the Draft transition to its protected admission and Writer-proven
starting head. The original review action remains bound to the
admitted CR's authority digest as well as its native review ID and exact head.
Manual handoff revalidates the same Draft transition before publication because
manual routing has no worker preflight.

An owner orchestration channel with the successful Reviewer response can also
complete the same idempotent transition directly:

```js
import { continueAfterChangeRequest } from './src/pr-lifecycle.mjs';
await continueAfterChangeRequest(reviewerPublicationResult, writerAdapter);
```

Writer's `begin-remediation` accepts only the PR number, native review ID and
exact head. It re-reads the current executable CR, canonical Task, Step and
trusted Reviewer Bot identity, reserves the transition in an atomic lifecycle
receipt keyed by that native review, converts the PR to Draft and verifies the
exact target again. This grants no launch, push, Outcome, review, merge or closure
permission. Failure/uncertainty stops remediation continuation; replay reconciles
that same current CR/head. An admission-time lifecycle failure leaves the ready
command and execution reservation untouched. A lost mutation response is
reconciled by exact native readback; an unavailable readback retains the lifecycle
intent for replay without republishing review authority or launching a worker.
Admission replay for an existing execution does not draft a completed candidate;
its protected attempt journal and normal preflight govern continuation.
Reviewer publishes review authority and projections,
never the Draft mutation. Preflight also verifies Draft before worker execution.
Draft is a valid remediation starting state, and publication recovery of the
same CR remains supported after Writer drafts it. Fresh review still requires
Ready. No new routing event, credential or App permission is introduced.

Manual results use the narrow `submit_manual_outcome` Writer capability or the
retained schema `3.0` owner-authorized `manual-outcome` protocol.
An open PR requires the successful exact Git candidate and durable successful
Outcome before its verified Ready transition; blocked results draft it. Replay
reuses that Outcome. Disposed manual qualification artifacts retain their state.
No-PR results keep the canonical Outcome and existing notification path; they
create no additional completion signal.

Successful publication remains `IMPLEMENTED_PENDING_FRESH_REVIEW` independently
of integration readiness. Writer reports `readiness.status`: `PENDING` for
null/unavailable mergeability, `BLOCKED` for a proven conflict, or `READY` for
observed mergeability. Pending/conflicting candidates can be native Ready after
successful execution handoff. Checks, base movement and review/integration
problems do not draft a completed candidate. Further source work starts through
a new independent `REQUEST_CHANGES` and its verified Draft transition.

The bounded Writer `observe-readiness` operation revalidates the completed exact
candidate and current authority, observes mergeability/base and updates the same
Outcome's integration snapshot. It never mutates Draft/Ready, executes a worker,
pushes, polls, rebases or merges. Candidate validation and independent review
remain bound to the candidate commit, rather than a synthetic merge commit.
Public consumers retain `pull_request_target` label routing under the
[owner Actions event-policy procedure](../deploy/README.md#actions-event-policy-for-public-repositories).

## Pre-dispatch admission finalization

A failed first label-routing run can stop after its immutable Step reservation
before `admit` returns, or after ready consumption but before the controller
reserves its runner journal. The bounded `predispatch-state` /
`finalize-predispatch` Writer operations reconcile only the exact supported
original records below. They are explicit operator recovery, never ordinary
admission replay. They do not execute Codex, publish a Task Outcome, consume a
ready command, project labels, push Git, change a PR, or fabricate a terminal
runner journal.

The proof is the protected write ordering: before a successful automatic label
`admit` returns, Writer durably stores `readyConsumption` and `readyConsumed`.
An exact partial record with neither field, no completed projection, no other
execution/publication effects and its original active lifecycle could not have
returned normally to the controller. This is stronger than merely finding no
process. Current automatic label admissions retain `predispatchPending` after
the durable `readyConsumed` receipt. Once consumption is complete, that marker
alone does not prove that no controller received its envelope: the resource
remains held until trusted controller completion verifies the matching terminal
runner journal and clears the marker. A successful DELETE or an absent journal
does not release this consumed reservation or authorize ordinary admission
replay.

Finalization requires the completed original native routing run
(first attempt only, failure), unchanged native event, authority and exact
branch/PR head, no original journal or checkout, and exclusive acquisition of
the original controller lock under the Writer mutex. A rerun, ambiguous state,
changed configuration, pending mutation or any contradictory evidence fails
closed. Current source does not reinterpret retained schema-v3 executions.

For a newer pending record with an interrupted ready-label DELETE, the same
operator route can also reconcile the original attempt when the native timeline
proves the original command was removed, no later ready transition or ready
label exists. Inspection binds the observed removal event and the complete
record digest; finalization rechecks that evidence and never repeats the DELETE.
The same route accepts an exact record retaining both `readyConsumed: true` and
`predispatchPending`, with no original runner journal. In addition to the
original-run, lock, absent journal/checkout and unchanged live authority/ref
checks above, its native
removal event must exactly match the retained `readyConsumption.removalEventId`.
No later ready transition or ready label may exist. This explicit retirement
preserves the consumed receipt and original Step/event; it does not infer
containment from missing execution evidence. A stale controller cannot obtain
worker dispatch through preflight after the recovery receipt is committed.
If a BLOCKED Outcome comment was attempted, reconciliation additionally requires
the exact retained comment body or seal and a unique native read-back from the
configured Writer bot, including its immutable identity. The binding records the
comment identity and body digest; it never repeats the POST or changes the
original record. Missing, ambiguous or contradictory evidence remains blocked.

When the failed first routing run instead retained READY_EVENT_REPLACED, the
next successfully admitted owner ready event for the same canonical Task can
retire that no-worker reservation automatically. Writer proves the original
owner event and every recorded later transition ID, confirms the
original ready label is no longer live (or is the exact new command being
admitted on the same target), and reads back one unedited BLOCKED Outcome from
the configured Writer bot. The new command must be a later owner event after
that Outcome, resolve to a higher Step, and have an exact current native event
and durable admission record. The original run must be its first completed
failure with no journal or checkout. Writer stores a version-4 administrative
receipt bound to both immutable records and the Outcome identity under the
existing Writer lock. It performs no extra label deletion, comment publication,
or Step projection during retirement; it appends only the receipt and leaves the
original event, Outcome and Step unchanged. Missing,
ambiguous or contradictory evidence keeps the old attempt unresolved. If a
final recheck fails after the new admission record is stored, that attempt stays
pending without worker authority and the old reservation continues to block
drain until a later valid admission completes reconciliation.

This receipt does not make an older runtime that ignores it safe to activate or
replay. Retained older partial and uncertain-DELETE records keep their existing
proof and recovery rules; a historical consumed record without the retained
pending marker does not acquire this new finalization path.

Inspection returns the exact public-safe binding and `authorizationBody`.
The owner posts those exact bytes as a fresh unedited native comment on the
original target after the original run completed. Finalize takes that comment
ID and revalidates its owner, target, time, run identity, authority and evidence.
One atomic update appends `predispatchRecovery` with the complete original record
digest and native authorization ID. Every historical field remains unchanged,
including its active lifecycle. The separate administrative receipt retires the
reservation; it is not a successful execution or worker containment assertion.
Lost responses are reconciled by inspecting or repeating that same authorized
operation; the stored receipt is returned without another mutation. A different
authorization or modified original record is rejected.

Inventory recognizes only a verified receipt with no contradictory journal.
Old `admit` and publication operations then reject that attempt. The original
ready-event identity remains reserved, so it cannot launch again. A fresh owner
command allocates the next Step, including when the display label still matches
the original `stepProjectionFrom`; no manual label repair is needed. This narrow
exception cannot conceal an unrelated stale numbering position.

### Deployment-operator entrypoint before an upgrade

An unresolved reservation may itself prevent lifecycle drain. A retained old
Writer can replay that attempt even with admission quiesced. Do not finalize
the reservation while `current` still selects that incompatible Writer.
After independent exact-source acceptance, the existing authorized deployment
operator may stage a verified root-owned copy of that accepted source and run
`controller/src/predispatch-recovery-entrypoint.mjs` with the unchanged protected
consumer configuration. This source-controlled root-only entrypoint selects only
a configured repository, bounds stdin to 4096 bytes, acquires the installation's
existing `publication-v2.lock`, and invokes the same protected Writer broker.
It uses the configured Writer credential on the host and an existing
Actions-read credential supplied only through its bounded stdin request. No
runner-UID override, new sudo grant or permission repair is required for this
inspection. Operator source acceptance and host authority still apply. Besides the
repository, operation, runId, attemptId and (for finalization) authorizationId,
the request contains `workflowReadToken`; it accepts no caller path, slot, head
or executable. The credential is not put in the broker request or stored in the
record. Use an existing credential with Actions-read access to that repository.

```sh
# On a workstation with the existing authenticated gh session and a configured
# root SSH host with a verified known_hosts key, use the accepted source copy:
python3 scripts/predispatch-ssh.py --host root@relay-host \
  --source /root/verified-accepted-source --consumer /etc/codex-relay/consumer.json \
  --repository example-org/example-repository --run-id 99 --operation predispatch-state
```

The example paths and host must be replaced with the verified deployment's
actual values. The helper reads `gh auth token` into memory and sends it in the
SSH stdin payload; it does not print it, place it in arguments or environment,
or write a token file. It requires strict host-key checking and uses the
operator's existing SSH configuration. Do not enable shell tracing or capture
the input stream; do not paste a credential into a shell command or history.
The host must trust the operator and protect the root process and SSH transport.
An unavailable or insufficient Actions-read credential fails the operation.

After posting the exact returned authorizationBody, use the crash-safe public
install bridge described in [deployment](../deploy/README.md#lifecycle-upgrade-and-rollback)
when the installed Writer is incompatible. The bridge validates that native
authorization, preserves the first service snapshot and installs a verified
compatible Writer before finalizing the exact original reservation. It retains
the same operation and closed gate on a failure. Once a compatible Writer is
already installed, the same entrypoint may finalize with the matching native
authorization ID; Writer verifies the installed fence before its atomic receipt.
Read back the original state and admission inventory. No terminal Outcome or
worker execution is fabricated.

After a compatible accepted/qualified installation, the existing recovery
entrypoint also accepts `inspect-predispatch` and `finalize-predispatch` JSON.
The generated recovery workflow exposes those choices with original run/attempt,
optional original slot, and authorization_id only for finalization; candidate_head
must be empty. Consumer adoption of that generated workflow remains separate.
The portable Task/Decision/Outcome authoring flow is unchanged; this expert
component recovery contract owns the additional transport rather than a second
Skill authoring procedure.

## Writer publication recovery

### Partial admission before worker dispatch

An admission reservation is durable before Step projection and ready-command
consumption. An exception during projection can therefore leave a reserved Step,
old display labels and an unconsumed owner event. These are separate facts.
Writer retains a bounded, redacted exception in the protected attempt record;
the helper reports typed projection, HTTP and retry observations when available.
For a fresh automatic reservation that fails Step projection, the failure report
identifies the admitted attempt and records that its Codex child did not start.
A failed diagnostic write is reported as unverified retention. New native automatic label attempts have the durable
pre-dispatch marker described above; diagnostic retention is not its proof.
Neither the marker nor a projection diagnostic proves containment of an older
attempt that predates the marker.

The read-only `publication-state` response includes `admissionState`: reserved
Step, projection receipt/previous labels, original ready-event ID, consumption
status, controller lifecycle and safe failure diagnostic. Private exception text
and stack are not returned. Historical records without these receipts remain
unknown; the projection does not manufacture negative execution evidence.

For an older automatic label admission without the marker that has not begun
ready consumption, replay checks the original protected runner journal and its envelope binding
before changing Step/PR metadata or consuming the event. A missing or invalid
journal stops with `JOURNAL_MISSING_EXECUTION_UNKNOWN`; a mismatched envelope
stops with `JOURNAL_BINDING_CHANGED`. This moves the existing execution replay
check ahead of native mutations. An uncertain prior ready DELETE retains its
existing publication-only reconciliation and is never repeated.

Inspect the exact original attempt and slot before recovery. Publication recovery
requires an existing publication intent; prepublication recovery requires its
contained returned-worker evidence. Neither can release an active pre-dispatch
reservation with no terminal journal. A `terminal-outcome` can report a truthful
BLOCKED result but does not supply the missing completion evidence. Do not turn
an absent journal/process/checkout into a completed-containment receipt. Preserve
the original Step/event and obtain original-operation reconciliation through the
authorized deployment operator before a potentially duplicating owner launch.

Ordinary `publish-progress` replay reconciles the exact task ref against
Writer’s reserved candidate or prior publication. An intervening change to
main does not invalidate an observed push. A different task ref leaves a
pending push uncertain and preserves its intent. Recovery is a
separate owner operation. It never prepares a checkout or launches Codex.

## Operator procedure

The consumer supplies the owner identity, recovery workflow, installed command
and configuration path. Inspect the preserved attempt, post its exact generated
authorization as a new unedited owner comment on the admitted target, then use
a fresh recovery invocation. The helper accepts bounded JSON on stdin and never
accepts caller-selected executable, checkout, credential or remote paths. Its
read-only workflow token and separate Writer credential boundary remain intact.
In a parallel projection, `execution_slot` selects the original slot recorded
by the Outcome or protected `inspect` result; historical unbound attempts use
`primary`. The projected choice list and unique repository/namespace/slot runner
label target the correct runner, and the fixed guard verifies slot, runner name
and UID. A mismatched ordinary recovery stops before accessing its private
journal. Inspection can return the original slot from any qualified slot;
root-owned prepublication recovery retains its separately authorized original
journal access. Ordinary recovery takes the same per-run journal lock as the
controller, so an overlapping replay/recovery cannot alter its retained receipt.

## Authority and receipts

The generated comment binds repository, target kind/number, canonical Issue,
branch, original run/attempt, admitted authority digest, previous remote SHA,
candidate SHA, and the previous consumed recovery authorization (or `null`).
Writer retrieves the comment directly from GitHub, verifies its owner, target,
native creation/edit timestamps and exact body, and checks that the admitted
owner routing run is completed. Recovery also binds the original
transport and Task/Step/phase/PR title; current label-run receipts retain the
consumed native event identity without requiring the command label to survive. The durable attempt identity remains
unchanged if that workflow was rerun; authorization must postdate its latest
completion. No label, workflow rerun,
free-form approval or caller-provided assertion substitutes for that comment.

Before reserving a push, Writer revalidates live Issue/PR/Reviewer authority,
checks the candidate through the same bundle importer and commit validator as
ordinary publication, proves the task's first-parent chain from the admitted and
previous heads (with only the bounded base reconciliation above), and observes
the remote again at exactly `publicationIntent.previous`.
Wrong or missing candidates, changed authority/heads, unsafe paths/modes,
incorrect commit identity or secret-bearing commits cause zero recovery pushes.

Under the existing root Writer lock, `publicationRecoveries` adds one bounded
intent/receipt per native comment to the existing atomic attempt record. The
reservation precedes the sole ordinary, non-force push. Space for bounded
failure diagnostics is reserved before mutation. The immediately following
remote observation determines publication; even a nonzero push exit is success
if the remote is observed at the exact candidate. A successful atomic write sets
`publishedHead`, clears `publicationIntent` and records the recovery receipt.

Replaying a consumed authorization returns its stored receipt (or fails closed
for an unfinished reservation) without another push. Failed receipts remain
durable. Another push needs a new owner comment, created after the preceding
recovery and explicitly naming its authorization ID. Prewritten approvals cannot
form a retry queue. There are no retry counters, loops, timers or schedulers.
If a push/observation or receipt write is ambiguous, stop and inspect the saved
intent, receipt and remote before a new owner decision. A remote other than the
recorded previous head blocks a new recovery push.

## Readiness and diagnostics

Writer creates PRs with `Related to #Task` because execution success alone does
not establish whole-Task completion. Before fresh automatic work or a manual
handoff on an existing PR, Writer replaces its canonical closing reference with
that neutral relationship, preserving other PR text. It also neutralizes a
newly discovered or delayed manual PR before publishing its initial result.
The existing relationship intent reserves the exact PR/head/body before a
fresh read and mutation; readback verifies the same branch, head and body.
Uncertain writes reconcile through that intent without inventing an execution
or changing admitted authority. Replaying a completed result preserves a later
trusted owner closing designation and the original Outcome body hash.

After independent native exact-head acceptance, the trusted owner continuation
may designate only the genuinely completing `close-authorized` PR with native
`Closes #Task` linkage immediately before a protected default-branch merge.
Intermediate and abandoned result PRs remain non-closing; an unmerged PR never
establishes Task completion or Issue closure. The owner verifies effective Task
authority, completion evidence, no remaining work and
no explicit hold, then reads back the native link, exact head and merge result.
`keep-open` retains a neutral relationship; a preauthorized later human condition
may be verified through the existing trusted continuation without converting
the policy or adding a redundant Decision. The canonical
[owner continuation contract](../contracts/README.md#authorized-continuation-after-independent-acceptance)
owns that verification and conditional closure. Neither Writer nor workers
merge, close Issues, infer completion from a keyword or alter repository
auto-closing settings.

Successful recovery can continue the existing `finish` path without replaying
the original routing workflow. It retains the original execution receipt, checks
the exact checkout head and worktree state, observes the PR head, publishes and verifies its
successful Outcome before the protected execution handoff makes it Ready, and updates
the original Writer-owned blocked Outcome comment in place. A partially failed
finish can be resumed using the same successful publication receipt; it cannot
push again. Unresolved integration stays pending; proven conflict blocks
readiness while retaining successful publication. Writer cannot use a blocked/unknown execution as proof of successful handoff.
Owner Ready for a confirmed exact terminal candidate follows the separate path
above. Known
successful execution with residue retains the same actionable warning as normal
completion; collection failures remain red. Native exact-head validation, independent review, merge, deployment
and Issue closure retain their separate gates.

The durable recovery receipt preserves the trusted Git layer's sanitized push
and observation diagnostics, including classification, operation, exit/signal,
UTF-8-bounded preview, byte count and truncation flag. When both fail, the failed
push preview remains the primary recovery diagnostic and the observation failure
is retained separately; this does not assert that the remote stayed unchanged.
The helper wire and terminal JSON preserve that safe primary preview in
`diagnostic.publicationRecovery`. Raw stderr and protected diagnostics are never
copied.

## Terminal prepublication recovery

The separate opt-in `inspect-prepublication` / `recover-prepublication` operations
cover only a native Issue Task attempt with a terminal BLOCKED collector failure
at `progress`, no collection/progress receipt, no publication intent or published
head, and no original PR. Ordinary replay and the existing `inspect` / `recover`
publication recovery behavior are unchanged. This is neither a generic terminal
salvage operation nor permission to rerun a worker.

Use the same accepted installed `relay-publication-recovery.mjs` entrypoint and
consumer-owned recovery workflow. Supply the original `run_id`, `attempt_id` and
exact `candidate_head`; select `inspect-prepublication`. The read-only inspection
returns the exact authorization body after checking the protected original
journal, live authority, completed original owner run and native Writer BLOCKED
Outcome. Post that body as a new unedited owner comment on the original Issue.
Schema-v4 inspection verifies the exact protected native body digest. New terminal
Outcomes retain it directly; older four-field Outcomes use only the original
`commentBodies.outcome` seal bound to that Issue. Missing or changed proof stops
inspection; the historical Outcome and journal are never backfilled.
Then select `recover-prepublication` with the same candidate and the new
`authorization_id`. The direct entrypoint's bounded stdin forms are:

```json
{"operation":"inspect-prepublication","runId":123,"attemptId":"run-123","head":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"}
```

```json
{"operation":"recover-prepublication","runId":123,"attemptId":"run-123","head":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","authorizationId":456}
```

These synthetic values do not authorize an incident recovery. Additional paths,
bundles, executables or credential selections are rejected. The generated native
comment binds the original Task/Step, admission/native source references and authority digest,
run/attempt, branch and fixed remote, starting/previous/candidate heads,
configuration digest, Writer Git identity and native Bot ID, full protected
journal digest, original controller receipt digest and original BLOCKED Outcome
ID/body digest/timestamps. It must postdate both the latest original run
completion and that Outcome. The Writer verifies the owner's native User ID;
labels, lookalike comments, prewritten approvals and copied SHAs grant no recovery.
The native run must still be its originally admitted first attempt; a later
Actions rerun is changed evidence and is refused.

The fixed root helper verifies successful returned execution, `started` child
and `reaped` containment before reading the configured exact attempt. It reads
bounded retained regular Git object bytes and worktree state through the trusted
collector, using its own credential only for remote observations. It imports
objects into an isolated trusted repository and applies the ordinary first-parent,
identity, safe path/mode and every introduced/transient blob secret gates. The
candidate must exactly match authorization. Complete clean observation is
required here: unreadable bytes, concurrent changes, missing objects and
non-ignored residue all stop before publication. Nothing repairs permissions,
commits residue, cleans evidence or runs Git against worker metadata.

One new `prepublicationRecovery` intent is reserved in the original bounded
Writer record under `publication-v2.lock` before any publication or PR/Outcome
side effect. Authority, original journal/Outcome, authorization and the exact
previous remote ref are checked again before reservation. Writer performs one
ordinary non-force push and immediately observes the exact remote candidate.
The reservation consumes authorization even if a process crashes or receipt
storage is ambiguous. An unfinished/uncertain reservation never pushes again,
even with another comment; inspect its preserved intent/remote and obtain a
separately admitted disposition. There is no generic retry queue.

A verified publication receipt can resume native PR/Outcome/Ready reconciliation
without recollection or another push. The original protected admission and attempt bind
the PR, and a distinct typed successor Outcome on that PR links the original
BLOCKED Outcome. Both native publications must have the bound Writer Bot ID.
The historic Issue Outcome, runner journal, collection failure,
publication fields and controller receipt remain unchanged. New independently
verified handoff evidence permits Ready; the old completed BLOCKED receipt alone
does not. Drain treats pending/uncertain recovery as unknown. Completed replay
returns its durable receipt after original evidence/authority revalidation.
Independent exact-head review and checks remain mandatory; no merge, deployment,
release, Task retry or Issue closure follows automatically.

### Collector identity and separate host qualification

Automatic routing requests `collect-progress` through the existing fixed root
Writer. Writer reads the exact admitted runner journal and requires returned,
contained execution, matching admission and no terminal result before reading
the checkout derived from that admission. An existing publication intent permits
read-only recollection; publication still reconciles it without another push. Caller
paths, identity overrides and containment assertions are rejected. This reuses
the bounded retained-source collector rather than adding a privileged command
or modifying worker permissions. The runner receives a bounded bundle and
observation; ordinary publication still validates every introduced blob.
The observer copies non-ignored regular bytes into its own temporary snapshot
and only runs trusted Git there. Ignore syntax and attributes use that snapshot,
never worker config, hooks, index or filters. Ignored artifacts remain excluded;
an incomplete read still fails rather than claiming a clean/dirty result.
Linux acquisition pins directories and regular reads without following worker
symlinks; source permissions and ownership are unchanged. Snapshot traversal
and object import have explicit byte/entry/depth bounds. Paths in diagnostics
remain bounded and sanitized, not raw protected evidence for publication.

For worker UID 983 and collector UID 985 sharing GID 979, a worker-owned 0640 file
is readable through group access; 0600 is not. Git mode 100644 says nothing about
filesystem readability. This source adds no chmod/chown/ACL or world-readable
shortcut. Both automatic collection and explicitly authorized retained recovery
use the existing fixed root Writer as a bounded read-only observer, so it can
read 0600 files, 0700 directories and ACL-restricted task source without
transferring permissions or trusting a worker observation claim. Recovery keeps
its separate authorization and historical-attempt guards.

For new source work, the shared-group umask is insufficient when a tool writes
an explicit private mode. VibeVM's `.vibe-slot.toml` is one observed example:
its Git mode `100644` can coexist with worker-owned filesystem mode `0600`.
Private filesystem mode alone does not block authorized task-source collection.
Never skip tracked/non-ignored source or broaden its access. Symlinks are
observed without dereferencing their targets, hard links and cross-device reads
are rejected, and no worker-selected path can direct Writer to host credentials.
Ignored private caches remain excluded when they contain no tracked content.

Group inheritance also has a boundary: a package tree staged outside a setgid
parent and renamed into the checkout retains its original group. Slot workers
therefore launch with their configured work group as primary through the fixed
sudo interface, so ordinary new public inodes use the collector-readable group
even outside a setgid directory. Serial installations can select top-level
`workGroup` through the deployment contract. This does not override explicit
`0600`/`0700`, imported ownership or a tool's explicit group change. Those cases
are handled by bounded Writer reads; collection never changes their metadata.

Filesystem acquisition failures retain `TRUSTED_GIT_FAILED` /
`GIT_LOCAL_FAILURE`, plus allowlisted OS `diagnosticCode` and `syscall`. The
protected diagnostic preview distinguishes source reads, source directories,
Git-object acquisition and trusted snapshot writes, with the collector's
effective UID/GID. It contains no worker path or raw error message. The terminal
Outcome shows the operation, syscall and OS code; a collector error is never
presented as a Codex launcher observation. Snapshot write failures do not claim
that checkout reads failed. Missing historical detail stays unknown rather than
being reconstructed as a new fact about the original execution.

Local unprivileged checks do not qualify that protected access on an installed
consumer. Before incident use, separately admit exact accepted source installation
and disposable Linux qualification of the fixed wrapper/root lock, actual
983/985/979 separation, descriptor confinement, unavailable reads, successful
process containment, credential isolation and unchanged evidence permissions.
Qualification must also establish preservation and integrity of the original
retained attempt; historical inode continuity is not claimed by the source
journal. If safe access requires a live-host permission/helper change, stop for
that separate owner admission. This source Step does not inspect, alter or
publish the Task 97 retained candidate or mutate its original authority.

After a worktree acquisition failure, the protected preview also retains the
already imported `observed-head-unaccepted` and bounded numeric source facts
(UID/GID, mode, device/inode, tracked category and SHA-256 of the relative path).
The fingerprint lets an authorized host investigator locate the object without
publishing its path or contents. This is a diagnostic lead, not a clean-tree,
candidate-validation or recovery authorization. Public Outcome projections keep
excluding the preview. Original historical records are never backfilled.

For a durable successful manual Outcome, and automatic `complete-handoff`,
readiness revalidates authentic authority and exact artifact pins independently
of amended scope, validation and approval constraints. Such amendments still
govern source publication and independent acceptance. A Deliberative approval
hold therefore does not prevent preparing the already published result for
review. Changed starting pins, wrong target/head, sibling publication, altered
authority sources and superseded Steps retain their existing stops. BLOCKED
results remain Draft; replay retains the same Outcome bytes and result.
Manual Issue-based continuation also verifies the existing exact PR/head is
Draft before publishing its executable handoff. It cannot rely on worker
preflight, which the manual route does not run. Completed and superseded
attempts do not redraft a newer result on handoff replay.

## Runtime diagnostic retention

Primary diagnostic writes and oldest-record eviction share a short Linux kernel
lock for their configured store, including independent processes. The bounded
thirty-second acquisition wait covers persistence only; no model call runs under
this lock. Unique exclusive temporary filenames preserve complete records during
interleaving writes. Slots and separately configured repository installations
use their own diagnostic roots. A lock/store failure remains visible through the
independent fallback capsule and does not authorize another inference.

Governed runtime attempts reserve an independent diagnostic capsule under
`paths.attemptRoot/runtime-diagnostics` before launching the dispatcher. It is
outside the runtime user's mutable checkout and separate from the root-owned
primary diagnostic store. File and directory synchronization precede the stored
reference. Each protected capsule retains bounded execution/lifecycle fields, OS codes and
syscalls, categorical path context, protected sandbox inode identity, sanitized
store references and compact redacted original/secondary/recorder causal evidence.
Causal text is private; public reference projections and shareable qualification
snapshots omit it. Primary bundles may additionally retain
bounded redacted path context; Outcomes never include those paths or raw streams.

The automatic terminal Outcome projects the existing launcher diagnostic code,
bounded categorical primary cause, inner Codex started state/exit code/signal,
observed stderr byte count and truncation, and diagnostic-store availability.
Missing values stay explicitly unavailable. Launcher, dispatcher and Git exits
or signals never substitute for inner Codex observations. Diagnostic previews
and stream contents remain protected; this projection creates no new store.
Normal primary bundles separately retain bounded, redacted top-level native
JSONL error observations as described in the [runtime contract](../runtime/README.md#durable-diagnostics-and-sandbox-finalization).
They are not exposed by the public projection or qualification snapshot and
do not reinterpret the observed child exit or establish a causal attribution.
Automatic Outcomes also preserve bounded native token counters from the original
execution through replay/recovery. Their
[native session-total semantics and limitations](../docs/codex/cli-integration.md#retained-automatic-cli-evidence)
are independent of worker semantic claims and billing.

There are eight atomically reserved active capsules. Unknown execution, failed
persistence are never evicted to make room. A contained terminal run releases
active diagnostic capacity independently of semantic success or failure. A
retained resource or failed result first archives the complete safe final capsule,
including its inode and primary diagnostic pointer, in the existing protected
diagnostic store. Its actual cleanup/retention state remains visible; only launch
capacity becomes reclaimable under the existing exclusive claim. Ordinary clean
success needs no extra archive. Missing or invalid final archive proof retains
the active capsule. Interrupted writes and reclamation remain fail-closed.

A bounded cleanup failure after a proven semantic result preserves that result
with `RUNTIME_CLEANUP_FAILED` only when the cleanup process is also reaped and
diagnostics remain durable. The affected resource stays retained and must be inspected before reuse. Its
active diagnostic slot may retire only after independently stored final evidence
and proof that execution and any cleanup process are contained. Unknown cleanup containment or failed diagnostic
persistence remains an execution failure. Completion, resource status and retained
diagnostics are separate facts; no warning authorizes a duplicate invocation or
arbitrary deletion.

Physical failures during checkout preparation, attempt journaling, collection and
terminal publication also use this independent evidence path. An existing runtime
cause is preserved while a bounded controller cause is appended. Primary-store
failure is itself recorded in the capsule; if the fallback filesystem is also
unavailable, terminal evidence reports both unavailable stores explicitly without
replacing the original exception or deleting attempt artifacts.

Run focused regressions from the repository root with:

```sh
node --import ./consumer/test-support/consumer-env.mjs --test controller/test/publication-recovery.test.mjs
```

The complete local candidate checks are in [development guidance](../AGENTS.md).
Consumer workflows supply native exact-head and installed-runtime checks.


## Owner-local non-routing smoke

The existing root-only `relay-general-runner-smoke --approved-head SHA` helper
qualifies the installed dispatcher and launcher against an exclusive local
`event-N` scratch checkout. Its internal `owner-smoke` request contains only the
repository/consumer binding, event identity and approved installed head. It
contains no Task, Issue number, Step, route, admission, prompt or model override.
The dispatcher verifies the exact installed producer, approved-head arguments,
current release, configured scratch path and exact root-owned `runuser`
parent command/transition. The root-only helper already verifies the protected
release manifest before that transition; the runner reuses this proof without
reading private installation metadata before using its fixed probe prompt/profile. Native Task
execution still requires the unchanged schema-v4 admission validator.

The internal dispatcher/launcher mode uses the same diagnostic reservation,
lifetime pipes, containment acknowledgement and finalization as ordinary
execution. It does not enter Writer, publish, allocate a Step or authorize Task
work. The existing two-minute probe bound includes native termination and
bounded cleanup allowances; the child sees the remaining execution budget.
The owner-facing command and required privileges are unchanged. Local fixture
success proves only the installed behavior actually exercised, not a native
admission, independent acceptance or production authorization.

### Prior execution context at continuation

Fresh admission may append the exact verified prior Writer Outcome as context-only
claims and diagnostics; it does not amend authority or change the admission
snapshot fields. Same-CR continuation reuses its existing native readback. Other
continuations read only the protected prior comment ID and verify its Writer,
parent, body hash and original admission/lineage, without another history scan.
Missing optional context warns rather than creating a new launch gate. The
secret-redacted projection retains at most 64 KiB of body text, preserving its
start and final diagnostics when clipping is necessary; clipping is explicit in
the input and execution warning. Original native bytes and source hashes remain
unchanged, and current Task scope, holds and publication boundaries still govern.


## Causal evidence before admission and at Writer boundaries

A handled domain rejection is separate from execution and Task completion.
Routing emits an Actions `::error` annotation and exits **1** for every terminal
`BLOCKED`, including quiesce and a rejected owner run. A safely completed domain
operation keeps its native `orchestration: COMPLETED` classification; the red job
means the requested execution did not complete. Successful implementation/handoff
continues to exit 0. No rerun is authorized by this convention: reservation,
ready-event consumption, mutation intents and replay guards are unchanged. The
projected routing wrapper directly propagates this exit without `continue-on-error`.
Existing consumers must inspect the semantic JSON/Outcome rather than equate the
job conclusion with worker admission, execution or Task completion.

Native run guards retain the fixed `OWNER_RUN_NOT_ADMITTED` code and predicate
reason from Task #243. When an automatic ready-label job reaches a runner while
GitHub still reports its matching first run as queued, Writer briefly rereads
that same run before admission. Subsequent reads and their transport retries
share a ten-second budget. Each read rechecks native authority, and only an
in-progress observation permits admission, under the normal ready-event and
Task checks. If the status remains queued or authority changes, the run stops
before reservation, Step allocation or ready-label consumption.

The failed observation (expected and observed run/actor/status/workflow/title/
target fields) enters the protected normal-mode diagnostic bundle. Ready-event checks preserve their exact failed
field and available timeline values. An unavailable response is recorded as
unavailable; no later API read becomes a historical observation. Nothing here
diagnoses or replays Shared Governance Task #96.

The protected Writer records original causes at its admission/publication
boundary, including domain stops before a worker exists. These records use the
existing bounded diagnostic store and independent capsule implementation, **not**
the attempt/publication store as a new reservation. Host-only fallback capsules
use `paths.claimRoot/runtime-diagnostics`; runner capsules continue under
`paths.attemptRoot/runtime-diagnostics`. A rejected unbound target receives no
Writer Outcome, label mutation or execution reservation. Actions and bound
Outcomes explain the failed operation, observed cause, recovery attempts,
verified progress and the next supported action. They use fixed endpoint and
operation names, typed status and predicate values, and diagnostic references.
Raw URLs, credentials, response text, host paths and configuration values
stay in the protected channel.

Normal primary bundles expose protected `causalEvidence`: operation/phase,
exception cause chain, observed OS/HTTP code and native response, bounded original
stdout/stderr, availability, byte counts and truncation. Those are observations,
not proof that any particular stderr line caused a nonzero exit. Original causes
survive Git/helper/dispatcher wrapping. A later controller, publication or
recorder failure is retained separately. An invalid store receipt does not prove
durability. Failure of the primary recorder retains the original and recorder
cause in an independent protected capsule where possible. If configuration,
both stores, or the process output surface are unavailable, the independent
`RELAY_DIAGNOSTIC_UNAVAILABLE` summary identifies the recorder boundary/code and
explicitly marks original evidence as observed but not retained. It does not
claim durable bytes after host/power loss.

Routing emits fixed `RELAY_RUNTIME_PROGRESS` records on stderr when admission,
checkout preparation, governed runtime, collection and Writer operations start,
complete or fail, and every 30 seconds while the current operation remains
pending. Records contain only the operation, state and elapsed milliseconds;
they carry no model narration, task claims, native output or credentials. A
completed operation is a transport/orchestration observation, not Task acceptance.
The semantic result remains the final JSON/Outcome. The diagnostic-store helper
has a 60-second invocation bound, including its existing 30-second retention-lock
wait, so a quiet recorder cannot indefinitely prevent the independent fallback
from retaining the original failure. Clipped helper output is an incomplete
receipt and never proves durable storage.

An authorized host operator uses the existing approved shell/SSH/admin route:
read the selected consumer's `paths.diagnosticsRoot`, then inspect the exact
`<executionId>.json` identified by the run/Outcome reference. For a fallback
reference, inspect that identity in its reported slot beneath the appropriate
`runtime-diagnostics` root; a released capsule's original pointer leads to the
primary finalization archive. Keep the read in the protected session and inspect
`causalEvidence`, `secondaryEvidence`, `recorderFailure`, lifecycle and native
availability/truncation fields together. Use the configured repository/slot
paths, never a path supplied by an untrusted event. The qualification snapshot
remains a sanitized shareable projection and intentionally omits causal text;
it is not the full diagnostic reader. An App's absence does not itself remove
an already authorized host shell route. No new reader credential, ACL, mandatory
operator command or debug-mode switch is introduced.

### Actionable terminal failures and safe request recovery

The original routing job emits a `Relay admission` notice when Writer returns
the admitted attempt. It carries the run, attempt, Task, Step, launch target
and route, plus the ready-event ID when the admission used a label command.
App Server routing emits `Relay Developer activity` with that binding and
the native thread and root turn IDs after the controller verifies the
original assignment and observes attributable model activity. On the team path
the notice includes the Developer thread and turn supplying that activity. These notices
are diagnostic evidence. The job, Writer handoff or Outcome, and protected
original-attempt inspection retain their respective lifecycle authority.

Read the Actions error first. An ordinary terminal result identifies the
original run and its trusted target when available. The Outcome carries the
same cause on a bound target. If delivery itself fails, Actions identifies
delivery as a separate failure and states whether publication is confirmed.

| Boundary | Ordinary evidence and recovery |
| --- | --- |
| Event and owner admission | Failed predicate and safe expected/observed values where available. Use the original run and trusted owner command to correct the failed check. A reserved but partially projected Step is visible separately. |
| Writer API and checkout | Named preflight or checkout operation, GitHub method and endpoint category or recognized OS cause, observed HTTP status and exact request attempts. If no Codex child started, the report says so. |
| Child and runtime | Available child start, exit or signal and the failed runtime boundary. Invalid results are distinguishable from transport failure and from unverified containment. Use the original attempt to reconcile retained work. |
| Trusted Git and finalization | The verified collected or published head when available, an unresolved external effect or receipt when applicable, and a separate report of any later Outcome or recorder failure. Use **inspect** in the **Writer publication recovery** workflow for the original run and attempt before any authorized recovery. |
| Apply and lifecycle | The CLI explains the last verified lifecycle boundary, dependency failure and available installation, activation and admission evidence. See [deployment diagnostics](../deploy/README.md#owner-lifecycle-failure-diagnostics). |

Safe GitHub GETs can make up to three attempts within a 48-second request
budget, with each attempt limited to 15 seconds. Relay backs off with jitter
between transient network errors, timeouts and retryable server responses.
When present, provider retry guidance takes precedence over the shorter
local backoff. If the wait would overrun the budget, Relay stops and reports
why. Cancellation stops additional request attempts. A failed authority or
permission check stops promptly. Provider policy is documented in
[GitHub REST API rate limits](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api).

The retry stays within the original operation. It does not allocate another
Step or restart Codex. Writer reads back uncertain writes against the reserved
target and exact expected effect. A matching comment, PR, label or readiness
state can confirm a lost acknowledgement. An inconclusive readback leaves
the original intent for supported recovery. The request helper never retries
a mutation.

Writer installation-token requests make one POST. HTTP 429 and HTTP 403
responses that indicate rate limiting tell the operator how long to wait
before recovering the original run. Relay uses GitHub's `Retry-After` or
rate-limit reset when available and defaults to one minute when neither is
available. Delays over a day direct the host operator to verify the reset.
An authorization refusal directs the operator to verify the Writer App
installation and token access. A server or
network failure can leave token issuance unconfirmed and directs the operator
to check GitHub API availability from the runner.
If an admitted attempt stops at token acquisition, Relay retains its terminal
diagnostic and defers Outcome delivery. The Actions failure reports the
deferral because delivery would require another installation-token POST.
Use **inspect** in **Writer publication recovery** for the original run once
GitHub access is available. Admission completion still requires its existing
verified receipt.

For a synthetic admission rejection, ordinary output can show
`Expected GitHub run.status in_progress, observed queued` and say that no
Codex child started and no target-bound Outcome was authorized. An absent or
unsupported status is identified as such. This example supplies no historical
run status.

For a synthetic checkout preflight failure after three HTTP 504 responses,
the Actions error and BLOCKED Outcome can show `GitHub GET (Issues) returned
HTTP 504 Gateway Timeout`, `3 request attempts (2 retries)` and the observed
absence of a Codex child. The host operator verifies the runner can reach the
selected GitHub API before pursuing recovery for the original run. The HTTP
status by itself supplies no evidence of a service-wide outage. Use the
authorized protected read path above only if more detail is needed.


A later dirty-checkout or incomplete-observation result does not replace an
already observed execution failure. Terminal Outcomes retain the original
execution code, child state and causal pointer, while reporting
`UNCOMMITTED_WORK_REMAINS` or `WORKTREE_OBSERVATION_INCOMPLETE` separately in the
readable warning summary and canonical warning fields. Incomplete observation
is unknown residue, not proof of uncommitted files. These cases remain failed
handoffs pending reconciliation; replay publishes no second Outcome and never
restarts execution.
