# Architecture

New Relay work uses the [local Native workflow](codex/native-workflow.md) by
default: current Issue prose, direct App assignments, ordinary Writer publication,
independent review and PM guarded integration/completion. It supports inquiries,
no-PR research/operational results and multiple PRs. Runtime retirement and
consumer migration are later increments; the Controller implementation below
continues to serve retained assignments and installed consumers unchanged.

Relay connects GitHub task authority to a contained Codex worker and back to
an exact PR head. One configured Writer installation serves an explicit
repository allowlist through the same App/installation and shared settings.
Each operation process selects one configured repository before loading its
repository-bound modules. The
[consumer contract](../consumer/README.md) supplies repository identities,
workflow names, runtime paths, model and explicit effort overrides. Omitted
execution fields use the [shared contract resolver](../contracts/README.md),
with applicable native CR overrides, trusted Decisions, project defaults and
supported system defaults resolved once at admission. Consumer policy remains
owner-controlled; publication does not infer actual runtime model/effort.

New installations and executions use one managed General Runner pool and the
current github-native-v1/schema-v4 model. Capacity one uses the same pool.
Fresh SERIAL installation, migration and scheduling paths are retired.

This document describes the Controller source design. The Relay-local
[Native workflow](codex/native-workflow.md) runs directly in Codex App
and uses ordinary GitHub evidence with explicitly selected App identities.
It does not enter the Controller flow below. Native Privileged TEST thread
preparation binds the approved server/project/thread/workspace and reads effective
settings on an idle thread. Authorized target selection and assignment remain
with Project Manager; project guidance and Task Coordinator own team organization. Child
readiness, ancestry and spawn evidence are not settings-selection gates.
Independent result review and publication keep their existing owners.
The [Native credential broker](../deploy/native-github/README.md) is installed
at the same exact release for each installation namespace. Explicit enablement,
per-App repository restrictions and isolated socket/groups/state govern access.
A stable host dispatcher resolves an explicit instance or its owner-configured
default without fallback; Standard selects its own installation. Ordinary Apply
owns provisioning, graceful credential retirement and loaded revision verification,
including adoption of the known separate installation. Controller admission,
credential leases and independent review remain separate boundaries.
Managed broker identities remain namespaced during adoption and legacy-runtime
rollback; explicit retained ownership is distinct from lexical path overlap.
The single public registry uses a `.d` path outside the namespace alphabet.
Its executable authentication implementation belongs to
`deploy/native-github/github-app-auth.mjs`; retained Controller consumers use a
compatibility re-export. Historical separate-broker file identities keep their
original Controller path for verified adoption and rollback.

### Native infrastructure transition

Increment C in [#411](https://github.com/jresearchsoftware/codex-relay/issues/411)
separates Broker authentication and automatic Project Root refresh under the
[owner choices in #301](https://github.com/jresearchsoftware/codex-relay/issues/301).
Controller and the Rust Reviewer service remain installed until D/E; F owns
broader Apply redesign. Source independence does not attest installed state.

| Surviving function | Runtime and remaining maintenance dependencies |
| --- | --- |
| Standard App Server | Its [service](../deploy/ansible/roles/relay_codex_runtime/templates/relay-app-server.service.j2) directly runs pinned Codex and depends on accounts, not Controller/Rust services. Apply health/idle checks still use `controller/src/app-server-connection.mjs` through [upgrade tasks](../deploy/ansible/tasks/upgrade-app-server.yml) and [Native idle checks](../deploy/ansible/tasks/upgrade-native-idle.yml). |
| Privileged App Server | The owner daemon keeps its own lifecycle. Relay's [proxy](../deploy/ansible/roles/relay_codex_runtime/templates/relay-owner-app-server-proxy.service.j2) forwards to its existing socket; a managed Standard idle observation does not establish Privileged idle. |
| Codex CLI | The pinned package serves App Server and standalone owner smoke. The [smoke dispatch artifact](../deploy/ansible/roles/relay_artifacts/tasks/main.yml) still comes from `controller/src/codex-dispatch-entrypoint.mjs`. Move or retire that function before deleting its source. |
| Native Broker | Node, the installed Native closure, two existing App identities, allowed repositories and protected key references. Reviewer App identity is separate from the Rust Reviewer daemon. Retained deployment roles still provision shared credential references. |
| Project Root refresh | The [protected owner helper](../deploy/ansible/roles/relay_runner/templates/relay-owner-lifecycle.j2), installed consumer configuration, Git and the workflow's ephemeral repository read token. [Refresh](../deploy/project_root_refresh.py) invokes no Controller/Rust service and reports Standard then Privileged in one job. |
| Apply | The [site traversal](../deploy/ansible/site.yml) still installs Controller and Rust artifacts. [Lifecycle](../deploy/relay-deploy.py) consults admission, drains retained Writer/Reviewer activity and preserves the separately gated [Production Runner](../deploy/ansible/roles/relay_runner/templates/relay-runner.service.j2). |
| General Runners | The [pool service](../deploy/ansible/roles/relay_runner/templates/relay-managed-pool.service.j2) has no Reviewer unit dependency. [Pool maintenance](../deploy/managed_pool.py) still binds admission and Rust readiness. D/E must dispose of or move those maintenance functions. |

Capacity one already uses the managed-pool model. One refresh job handles both
roots sequentially, with per-root locks; every repository's refresh uses primary.
Direct Native App Server assignments do not occupy one Actions runner each.
After retained routing/recovery jobs retire, one General runner is a plausible
minimum for refresh and owner lifecycle transport, subject to owner acceptance
of serialized maintenance, refresh queueing and no spare transport. Future load
and availability requirements remain unmeasured. C keeps the existing pool.

A future reduction must reconcile desired capacity, protected pool state,
registrations and the reviewed lifecycle projection together: same-run Apply
reserves the other configured members while primary runs lifecycle. The
[generator](../deploy/workflow_projection.py) omits reservations when capacity is
one. Refresh cannot run while its sole transport is occupied or offline.
[Native runner self-update](runner-self-updates.md) is independent of
Controller/Rust, but ordinary Apply does not migrate `disableUpdate`. Verify
persisted settings and actual server negotiation/job acceptance. Stopped-only
migration of the sole runner needs authorized out-of-band administration or
another available transport; a maintenance job cannot mutate its own runner.

The last known historical baseline is Deployment
[Apply Run 61.1](https://github.com/jresearchsoftware/codex-relay-deployment/actions/runs/51865491968),
25 December 2026: it reports OPEN with requested/installed product
`e75fe9a1bee20cdac82d573949ad0d89afbb4c42`, configuration
`2f604cfa2415ccd7f539ce1356fa129deee18b54`, one lifecycle job and five successful
peer reservation jobs. That frozen configuration declares six General runners,
same-run reservations, five Standard/Privileged pairs, managed Standard and owner
proxy, and no `environment.nativeGithub` selection. The four historical e75
separate-broker file hashes match the recognized legacy closure. These are
source/run facts, not a current host inventory or proof of actual legacy bytes.

Migration needs a separately authorized Deployment handoff. Reconcile actual
installed/configuration revisions, active Native and legacy assignments,
credentialed commands and pending retirement first. Controller drain does not
account for direct Native users. [Managed Standard idle inspection](../deploy/app_server_adoption.py)
checks loaded threads, pending input and goals but remains a point-in-time
observation: hold new Native work during maintenance and account separately for
the external Privileged daemon. Adopt the separate broker through full Apply
with owner-selected enablement/default/adoption/users, identical App/repository/key
references and every legacy member. Retain pending state, exact old files and
rollback identity; verify Standard registry exposure, effective groups/accounts,
both App identities and the loaded revision before releasing work.

A separate intermediate C Apply is not inherently required. The historical
Git [owner bootstrap](../deploy/owner_lifecycle.py) acquires the frozen selected
product and executes its installer; [pool preflight](../deploy/managed_pool_transport.py)
transports that selected source's recognizer. A later combined accepted target
containing C can be the first upgrade if its actual old-to-new bridge is
qualified; C does not prove a future D/E result. C-first Apply is useful when C
is needed earlier or a concrete bridge/rollback finding justifies it.

One usable sequence is target Apply/adoption while old routing/recovery ACLs
remain valid, then the exact dedicated-refresh runner-group/event permissions,
then one complete reviewed projection update, then both-root readback and failed-job
recovery. Updating ACLs earlier can make maintenance that actually executes old
recognizer bytes fail `GROUP_UNTRUSTED_WORKFLOW_REF`. The refresh helper ABI is
unchanged and itself does not inspect workflow refs. See
[refresh transition and recovery](../deploy/app-server.md#project-root-refresh).
Source acceptance changes no external ACL, installation or consumer workflow.

Source support does not establish
that an existing paired runtime was upgraded or qualified. Already-admitted native
schema-v3 or legacy attempts retain exact completion, publication and recovery
through their frozen original source. A paired, qualified v4 installation gates fresh
execution and new durable Decision/CR publication to the current v4 path;
unmarked Tasks require explicit migration, and a current decisive remediation CR
must be schema v4. Historical Request bytes supply no fresh execution authority.
Reserved old Decision publication and exact old admitted-result acceptance keep
their historical contract.

Task 115 Step 1 was initially admitted through exact schema-v3 Request
6109630038 and its current installed manual handoff. Implementing the future
contract did not replace that admission or authorize a paired live runtime
upgrade. Source implementation, checks and permitted disposable TEST qualification
remain one admitted manual Step. Installation, credentials/ingress, release,
production mutation, product merge and closure outside disposable TEST remain
separate protected permissions. Operational control over owned
disposable TEST effects follows
[TEST Environment Authority](execution-policy.md#test-environment-authority).

## Components and flow

Tasks explicitly migrated to `Authority model: github-native-v1` use the stable
original Issue charter plus the trusted, active, non-superseded Decision chain.
The shared
[authority contract](../contracts/README.md#github-native-task-authority) defines
native identity, publisher Bot identity, version, target binding, verified
source references and explicit deterministic supersession. Decisions can amend
durable semantics while the Task is in backlog without allocating a Step.
Selected ordinary comments are contextual evidence. The trusted controller/Writer
resolves effective authority at admission and stores one immutable execution
snapshot in existing protected records. New public complete Task Requests are
unnecessary; the worker never reconstructs authority from discussion history.
The current Node runtime accepts only v4 admissions and has no legacy Issue,
Request or CR2 execution parser. Exact older operations use their frozen original
source. Historical v3 Requests/CRs remain opaque to current admission. A selected
trusted v3 Decision may remain a native provenance reference: exact admitted v4
result recovery verifies its original bytes, and fresh admission requires later
active v4 Decisions to replace every effective historical field. Existing fully
shadowed fields need no extra Decision or formal supersession; unhandled effective
v3 semantics stop with `CURRENT_PROTOCOL_REQUIRED`.
The [product user manual](../packages/codex-relay/skill/references/workflow.md)
explains the current human path.

| Component | Owns | Does not own |
| --- | --- | --- |
| Consumer/owner | Task scope, model/effort policy, launch commands, deployment, merge and release decisions | Reviewer verdict identity |
| Codex Project Manager | Owner-facing roadmap, feasible Task framing, authorized routing and follow-through | Task Developer or Reviewer dispatch, Writer publication or independent review |
| Codex Task Coordinator | Execution and recovery of one explicit assignment, including Developer and independent review coordination | Selecting Tasks, expanding authority or independent review |
| Routing controller | Event binding, one execution reservation, attempt journal and terminal handoff | New task authority or retry permission |
| Lifecycle admission | Durable automatic admission gate and full controller drain under the Writer lock | Task authority, new executions, deployment acceptance or implicit resume |
| Codex runtime/worker | Isolated task checkout, local commits, route-specific report or semantic result and validation claims | GitHub credentials, publication or review acceptance |
| Trusted Writer | Current authority resolution/revalidation, immutable admission snapshot/Step, imported Git objects, publication intents, PR execution Draft/Ready lifecycle and canonical Outcome | Worker execution lifecycle or Reviewer verdicts |
| External ChatGPT review/caller | Reads the diff/result, authors substantive verdict/findings and supplies structured authority records | Writer implementation identity or independent launch authority |
| Rust Reviewer publication service | Bounded exact-head GitHub evidence reads, trusted Decision/native review/check publication and duplicate recovery; narrow enabled manual-result transport to Writer | Substantive review authorship, implementation, Step allocation, launch commands, Writer credentials, merge or closure |

An App Server target in disposable TEST can opt into
[Developer publication](../deploy/app-server.md#developer-publication-in-disposable-test).
Developer pushes and creates or updates the Task PR directly. Writer observes
published GitHub history and exact task/PR/head identity, and binds its Outcome
to the protected attempt and attributable report. Admission freezes the
publication mode. Independent Reviewer and owner actions retain their role
boundaries even when the Developer uses the same GitHub App identity as Writer.

The owner or an explicitly owner-authorized orchestration client submits
`codex-ready-app-server` or `codex-ready-manual` on the canonical Issue or
remediation PR through GitHub as the configured owner. See the
[admission workflow](../vibevm/vibepacks/org.jresearch.ai/codex-relay/v12.1.0/skill/references/workflow.md#author-and-admit-current-work).
The trusted workflow uses the configured base branch,
not PR-controlled code. For fresh execution, Writer checks native owner/event/run
identity, current v4 charter/Decision authority with any applicable v4 CR,
selected route/profile and exact branch/PR/head/base. The native ready command
does not require a public Request copy. Under the existing publication lock,
Writer binds exact source digests, route/profile, scope/boundaries, run/attempt,
lineage and admitted Step in its protected execution snapshot. It consumes the
ready event after reservation. `step-N` is a display projection in the new path,
never launch permission or an independent execution authority.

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

Only admission of a genuinely new execution allocates the next Step. Issue
creation, Decision/review publication, ready-label application and Actions
routing allocate none. Iterative local corrections stay in the active attempt.
A new execution after terminal BLOCKED has a new Step; same-attempt publication
recovery/replay retains its Step and cannot execute again. Actions run names use
available bounded Task/PR/route purpose without preallocating Step. New native
CRs carry exact-head findings and bounded overrides; admission projects the
resulting execution Step/title. The native review body remains CR authority,
linked to the canonical Issue, without a competing full public Request.

For schema-v4 same-CR continuation after `BLOCKED`, the native CR keeps its
immutable reviewed head A. With unchanged effective authority and a reconciled contained result, no repeated
technical-continuation Decision is needed; a fresh native owner ready event admits the next Step at exact Writer-proven B.
Writer joins the prior protected admission/journal and authentic canonical native
Writer Outcome to the same Task/PR/CR, branch/base and attempt lineage, then
verifies live refs and ancestry. Automatic provenance requires verified
`publishedHead`; manual provenance requires protected `manualSubmission` and its
original admission/claim digest. Neither arbitrary PR movement nor caller JSON
supplies B. Unknown prior attempts, stale/tampered authority or publication,
changed branch/base and replayed events fail closed. Original CR, journal and
Outcome bytes remain unchanged; no new CR is needed solely for the published
blocked head. This path does not change retained v3/legacy admission semantics.

Exact older executions retain their original Step and authority under the frozen
runtime; no current owner new-phase helper or old Request selector creates a new
execution. Native Reviewer recovery remains independent: a reserved old review
keeps its original publication body, native ID and Step/projection anchor. A
missing historical anchor may return `LEGACY_STEP_BINDING_REQUIRED`; reconcile
that same operation under its original authority before replaying the original
Reviewer payload. Recovery grants no launch or Step increment.

The Reviewer returns verified Review and Check effects independently of its
bounded continuation decision. An identical request reads those original
effects from GitHub and evaluates current authority again. The owner channel
uses the fresh decision with the guarded GitHub integration path.

Current charter semantics and trusted Decision starting facts can authorize
implementation continuation from an existing task branch at one exact head,
binding its current PR when one exists under the
[controller contract](../controller/README.md#issue-authorized-implementation-continuation).
Writer can retain its proven prior published head when the same current branch
continues and no new trusted starting pin replaces it. After its PR merges,
a new Step can reuse the branch name at the authorized base whether the ref is
absent or already points there. Admission checks the live
ref and unique open PR, including repository, base, Task, exact head and compatible
metadata, then pins the PR number and projects the new admitted Step/title. This
remains Issue implementation with Writer identity, needs no Reviewer CR and grants
no remediation integration merge. Each genuinely new execution receives a fresh
Step; exact replay/recovery retains the original admission.
Writer requires the admitted starting head, or its own later published head, as
the exact previous remote ref and reobserves it before continuation's non-force
push. Ref observations and the push do not provide atomic compare-and-swap against
external ref changes.

For automatic work, the runner creates the checkout, reserves execution once,
and invokes the fixed credential-free launcher. Codex makes ordinary task
commits and returns semantic status, summary, validation claims and a blocked
reason. Within that single invocation it follows the
[progress-bounded policy](execution-policy.md).

The App Server command uses the automatic controller with an explicit backend
in the immutable admission. Writer selects the socket and workspace parent
for the exact repository from deployment configuration. That parent locates
one fresh checkout per attempt. The [deployment binding](../deploy/README.md#app-server-execution-targets)
describes checkout access and the pilot's first-operational-use Desktop
placement observation. Desktop grouping helps users locate a thread. The socket,
checkout and native IDs bind the execution.

[Project Manager](codex/project-manager.md) resolves the original
event, routing run, admitted attempt and Writer comment from native records.
An ordinary project chat can be replaced without affecting these identities.
Within an authorized Codex session, [Task Coordinator](codex/task-coordinator.md) can assign bounded work
to a Developer in its native agent tree and use the returned result directly.
The [native delivery investigation](qualification/task-315-native-thread-delivery.md)
records this hosted exchange and the earlier independent-thread queue experiments.
The existing owner, controller and Writer paths perform governed launch,
execution and publication. Recovery uses the original native bindings and
Writer reservations. A repeated observation can return the same Writer
comment without repeating any effect. Owner-requested same-chat scheduling,
where available, supplies interim readback.

The standard target remains the default. A deployment can register a
privileged target with a distinct socket, checkout parent and Project Root.
An explicit owner command selects it; the same App Server adapter and
Coordinator–Developer workflow run against either selected target. The
admission seals its configuration. The privileged target supplies its effective
native permissions, and the authorized Controller uses its configured existing
control socket. The protected Project Root operation
fast-forwards every registered root after an update to shared `main`
and operates independently of admitted attempt checkouts and sessions.

Relay’s dedicated persistent App Server runs under a non-root identity with
its own authentication and session history. Its native permissions bind each
Developer’s filesystem access to the admitted workspace and public system
resources. The controller reaches its private socket through the trusted
runner endpoint. An authorized Seamless Apply retains the dedicated server's
activation intent under the existing admission snapshot. After drain it adopts
the selected shared Codex release and service inputs, and verifies the running
instance before resuming admission. The personal App Server has its own lifecycle.

The trusted controller connects to the selected App Server, gives the
new root thread a best-effort Task/Step title and sends the admitted assignment
once. A participating repository with Subagents On gets native Coordinator
instructions in the root. The Coordinator delegates within that same attempt,
and the native Developer uses the admitted implementation profile. A direct
Developer root uses that profile itself.
Native goals may continue that assignment across turns. The controller checks
the original user message, native thread and causal root on reconnect. A naming
warning leaves that identity intact. In a team attempt, Codex delivers native
returns and the Coordinator owns assignments, evidence, error handling and
the final result. The controller accepts the attributable root disposition
after verifying that task-owned activity has settled. A missing reply or an
unattributable turn keeps the original reservation for reconciliation.
Cancellation pauses active goals and interrupts bound work. The daemon can
keep serving unrelated sessions throughout completion, collection and
publication. Apply includes the reservation in its usual drain. With direct
Developer publication, Writer observes the exact remote ref and PR before
delivering the canonical Outcome. On an App Server configuration that
delegates Git publication to Writer, Writer uses its bounded Git importer.

For Developer publication, the protected Writer issuer owns repository scope,
token lifetime and revocation. The controller owns the Unix socket in the
admitted checkout and binds its helper locations to the native thread. Each
lease is checked against the protected admission and original runner journal.
This keeps credential renewal available during long turns without holding the
Writer invocation lock for the lifetime of the attempt. Apply verifies the
managed permission profile using the same Git and GitHub CLI helpers before
installing the desired publication mode.

After containment, the routing controller asks the fixed root Writer to collect
the admission-derived checkout. Writer independently reads the matching runner
journal before source access. This grants bounded reads of task-owned private-mode
source without chmod/chown, worker elevation or a new sudo command. Symlinks,
hard links, devices and traversal outside the checkout retain their existing
guards. Publication, source scanning and independent acceptance stay separate.
Trusted code imports only bounded regular Git object bytes
and the admitted ref into a fresh repository. It never uses the worker's Git
config, hooks, filters, index, replacement refs or alternates. Writer validates
the task chain, expected identity, safe paths and regular modes, scans all
introduced blobs (including later-deleted secrets), rechecks live authority,
and performs an ordinary non-force push.

Useful task commits can be published even if execution returned blocked or a
later readiness check failed. The protected runner journal records the
launcher-accepted result before collection. The canonical Writer Outcome
publishes [bounded worker claims](../controller/README.md#automatic-outcome-size-and-worker-claims)
alongside trusted execution observations. A successful contained result, complete worktree
observation, verified publication and observed exact PR head permit one successful terminal Outcome. After the protected controller
receipt proves execution handoff, Writer verifies native Ready for that exact
PR/head. Writer's Draft/Ready transitions follow the execution handoff.
After a settled stop, the authorized owner can make a verified exact candidate
Ready in GitHub once the reason for stopping has been disposed of. GitHub owns
the PR state, and Reviewer owns the independent exact-head verdict. Successful native Change Request publication supplies a bounded
Writer action that verifies Draft before remediation continuation. Production
routing consumes the same action from the verified current native CR during
admission, before execution reservation or ready-command consumption. Manual
handoff verifies it again before publication. A failed/uncertain transition
retains exact-CR/head lifecycle recovery without starting Codex or republishing
review authority. Same-CR BLOCKED continuation uses a separate run-ID-keyed
admission lifecycle intent at proven B; the public review-ID action remains
bound to reviewed A. Remaining uncommitted/non-ignored residue
alone yields a successful handoff with `UNCOMMITTED_WORK_REMAINS`, retained in
the terminal receipt and Outcome and emitted as a workflow warning. Codex must
first reconcile task-owned work where safe. The controller never assumes residue
is disposable or cleans, commits, publishes or retries it. Unknown execution,
incomplete collection and failed/uncertain publication or evidence retention
remain automation failures. Material warnings must inform the next owner/review
decision. Candidate-head CI, mergeability and independent exact-head review
remain separate gates. Publication completion records a READY, PENDING or
BLOCKED integration observation without a second push or infrastructure failure.
The base SHA is an observation, never permission to rebase or test a synthetic
merge. A later bounded readiness observation updates the same Outcome.

Task authority remains independent of the result artifact. Writer
publishes a typed Outcome on the unique durably bound PR, or the Issue when no
PR exists. Known PR publication uncertainty prevents Issue fallback. Contained
no-change completion needs neither an empty commit nor an artificial PR.
Genuine implementation PR acceptance is native and bound to the exact head;
it does not require an extra Task Approval. Independent no-PR acceptance uses
one trusted Issue Task Approval bound to current authority/admission, the exact
Writer Outcome and identical immutable results, including when a disposable
artifact PR was closed. Task findings are review evidence; further execution
requires owner-authorized direction and a new admission, not a duplicate public
Request. Native acceptance of an already-admitted v3 result still binds its unchanged
Request/Outcome; it does not admit new old-schema work.

Manual routing publishes a copyable handoff and ends automatic ownership. The
owner-launched session follows its live authority. Preserve the
`MANUAL_CODEX_HANDOFF_READY` header, identifiers, thread/profile, authority
reference and full prompt bytes. Fold only the existing copyable code fence when
real GitHub expansion/copy is convenient; otherwise leave it open. Handoffs do
not allocate a future Step. Writer availability is not a manual execution
prerequisite; a qualified result publication still precedes typed acceptance.

For the new manual-result path, an enabled narrow owner-connected MCP capability
passes structured result JSON to protected Writer. It is not a generic Writer
endpoint and does not accept caller assertions of privileged capability. Writer
checks admitted manual route/Task/Step, current effective authority/admission,
exact PR/head or immutable qualification identities, target, warnings/limitations
and replay state, then publishes one canonical Writer-Bot Outcome. It does not
require a preceding owner-authored `relay-manual-result` transport comment.
Claims and verified bindings remain separate from independent proof of the
claimed operations. The worker's ordinary broker cannot invoke this capability;
Reviewer never obtains Writer private credentials. Exact old transport recovery
uses the retained original runtime, and native Reviewer reserved publication and
result acceptance preserve old owner/Bot records without rewriting them.

Explicitly owner-authorized standalone source PRs use native source/review
binding instead of the admitted manual-result transport. Reviewer binds the
verified owner-created PR and exact current Task sources in its native approval;
owner orchestration verifies standalone permission,
non-admitted provenance and warning disposition before exact-head squash.
Native authorship and missing Outcomes alone do not establish these facts.
No admission, Writer Outcome, Step, service or ordinary-comment authority is
invented. Admitted executions and no-PR Task acceptance keep their original
Writer and independent acceptance requirements.

Schema-v4 result reporting verifies the original immutable admission and its
native source integrity independently of current Task semantics. Valid later
trusted Decisions are recorded as authority drift in the same Writer Outcome;
they do not rewrite the execution or imply newly required work was performed.
Added boundary prose and validation requirements do not terminate useful automatic source
execution or collection/publication merely because their bytes changed. Existing
structured holds, removed admitted scope, changed source pins and native
identity/effect guards still stop active effects. Bounded contained collection
can preserve source even when publication is held; it grants no new external
effect. Writer reports drift for current exact-head review rather than attempting
to classify arbitrary prose as a revocation. The immutable worker input/profile
is not live-steered by Decision arrival. Task boundaries and acceptance
requirements define work and assessment. Manual owner stop/control goes directly
to the active Codex session; automatic execution control uses native Actions
cancellation of the active run and its existing signal/containment path. A
cancelled run alone does not prove child containment or resolve uncertain
effects. Admission quiescence stops only new admissions. Structured holds remain
internal safety guards, not the ordinary owner execution-control interface.
Execution actions retain admitted/current permission boundaries. Independent
PR or no-PR acceptance compares the delivered result with current authority,
and later Task changes invalidate stale continuation acceptance. Historical
schema-v3 currentness remains strict.

Necessary native records show human-visible English substance, findings,
boundaries, warning disposition/evidence gaps, limitations and the next
acceptance boundary before one collapsed canonical JSON fence. Safe deterministic
presentation cannot inject HTML/Markdown/links or change canonical JSON bytes.
Size/integrity/copyability constraints may require an explicitly visible JSON
fallback. Renderer versions are publication intent, not new Task authority.
Typed Reviewer publication can resume a partially published authority operation
through its original review, metadata and exact-operation SHA-bound check.
Verified complete GitHub readback supplies the receipt, including when local
completion data is stale or missing. SQLite retains decisive-POST reservations,
original body/authority/legacy Step bindings and one bounded Check recovery
grant; it no longer mirrors native IDs, URLs, actors or completion events.
Recovery revalidates native identity/body/head and current Task before mutations.
A lost decisive response cannot authorize another Review. An absent auxiliary
Check permits one identical recovery send after complete `filter=all` readback;
two identical late checks are visible warning evidence, while conflicting or
excessive duplicates fail closed. See the [state and recovery contract](../reviewer/README.md#native-authority-and-publication).

## Durable state

Fresh schema-v4 source/research admissions allocate a unique monotonic Step
without a prior-Outcome dependency. The bounded Writer lock protects immutable
admission/event allocation and exact publication operations, not the model call.
Independent attempts may overlap; physical slots, checkouts, exclusive environments
and unresolved external effects retain their own holds. A verified contained
execution with a preserved collection can release its physical slot while its
publication remains pending. A fresh same-Task admission after an App Server
attempt checks its protected containment and outstanding Writer effects.
Full lifecycle drain still verifies all ownership
and operations. Missing/corrupt evidence is scoped by trusted repository/resource
identity; genuinely unknown ownership remains an explicit blocking conflict.

The latest successful admission owns current Step/title projections. Sibling
candidates contend at their exact ref predecessor under Writer serialization;
non-force publication, original mutation intents and readback recovery remain
binding. Late original Outcomes preserve their admission and claims without
changing a newer Step's Draft/Ready state or granting current-head acceptance.
Historical unknown manual execution stays unknown: owner withdrawal revokes future
permission and does not create a cancellation or negative-execution receipt.
Lifecycle eligibility checks current operational effects rather than the old
Task's completion. An untouched manual handoff with no matching runner journal
or pending trusted effect is nonblocking, including after a consumer change;
this proves neither cancellation nor execution completion. Completed trusted
controller receipts remain usable without reopening old Task history. Pending
publication/recovery, unknown children and conflicting ownership still hold the
affected resources and full lifecycle drain. Historical Task-disposition readers, acknowledgement caches and their diagnostic
ports have been removed. Admission and idle upgrade inspect current effects
without rereading historical GitHub Task authority. See the
[effect inventory contract](git-managed-installation.md#strategy-compatibility-and-recovery).

| Owner | Record | Purpose |
| --- | --- | --- |
| GitHub/Git | Original Issue charter, trusted Decisions/CR, owner event/run, Step display labels, commits/ref/PR, checks, reviews and Outcome; retained v3 Requests | Authority, durable progress and acceptance truth |
| Runner | Configured primary or immutable execution-slot `paths.attemptRoot/<run-id>.json` | Execution reservation, returned result, containment and causal diagnostic; repository binding and per-run controller lock |
| Writer | Configured `paths.claimRoot/publication-v2/<run-id>.json` | Immutable effective-authority/execution snapshot and Step lineage, controller reservation/completion, manual submission binding, frozen publication body/version, verified head and recovery receipts |
| Writer | Configured `paths.claimRoot/pr-lifecycle-v1/<review-id>.json` | Exact native CR/head Draft intent and reconciliation before an execution run exists; no Task or launch authority |
| Writer | Configured `paths.claimRoot/pr-lifecycle-admission-v1/<run-id>.json` | Draft intent for verified same-CR continuation at its Writer-proven starting head. Retains the original review-ID receipt. |
| Root lifecycle admission | Configured `paths.claimRoot/admission-v1.json` | Automatic admission phase, operation/target/configuration binding, original service activity intent and verified installed revision |
| Reviewer | Configured SQLite database | Atomic decisive-POST reservation, frozen original meaning, legacy projection anchor and bounded auxiliary Check recovery; GitHub owns completed publication receipts |

Plural Writer configurations namespace each protected publication/PR store as
`<store>/repositories/<owner>/<repository>/<id>.json`. Runner work, journals and
diagnostics use the corresponding selected repository roots. The installation
lock, lifecycle gate and pool slot inventory stay shared across every configured
target. Singleton records keep their original paths and digests; changing the
configuration cannot hide or rebind those retained records.

Configuration is validated once and frozen. A digest accompanies admission;
another configuration cannot resume the same attempt. Configuration/state
migrations require reconciliation under the original qualified revision.

An optional managed General Runner pool has one owner-controlled physical
capacity shared across eligible repository installations. Its registrations,
services and instance state are separate from repository-specific execution
resources. General Runner and non-root Codex identities may be reused across
attempts; checkout, environment, diagnostics, journal and process lifecycles
remain attempt-specific. Protected consumer configuration supplies each
repository's runtime identity; Task/PR content cannot select it. Writer and
Reviewer remain separate. A Writer invocation selects one configured repository
while pool capacity and controller settings belong to the whole installation.

Managed capacity is an operational setting: changing only desired capacity
preserves the execution digest and fixed internal resource-slot layout.
Identity/path/security changes retain the ordinary mismatch rule. Pool Apply
uses its protected binding and mutation intents to reconcile App-derived
registration/removal and idle retirement without terminating busy attempts.
Retained recovery chooses the original evidence slot from its immutable claim
and can run through another active pool member after physical retirement.
See the [pool contract](../deploy/README.md#shared-managed-general-runner-pool).

The automatic gate and admission reservation share the root Writer lock.
Quiesce prevents new automatic Issue/CR execution while admitted controllers
finish through containment, collection, publication and durable terminal
receipts. Drain checks those existing attempt records and matching protected
runner journals; a model exit or an idle runner is insufficient. Its bounded
polls release the lock so active controllers can finish. Unknown execution,
missing containment or ambiguous publication fails closed and preserves
quiesce. The worker cannot write gate or Writer state. This lifecycle state
does not replace GitHub Task authority or add a task ledger.

Starting/reviewed head, local progress head, observed remote head and head
declared ready are distinct. A worker's claims do not establish any of these
Git facts or prove that CI passed.

## Failure and continuation

A reserved execution with no returned evidence is unknown and cannot relaunch.
A same-run replay may verify or publish an already returned execution; it
cannot repeat a model call. Progress inside one worker and Relay-level replay
are separate mechanisms.

Writer persists mutation intent before push or non-idempotent GitHub POST.
After an ambiguous push, observation of the exact candidate reconciles the
intent. Otherwise it stops. An uncertain comment/PR creation must be matched
to its exact native marker/binding before continuation. No force push or
automatic blind retry is provided.

Native publication recovery freezes intended body/renderer bytes separately
from its stable operation identity. Historical reservations without new
presentation metadata retain their original body; a newer renderer cannot
republish a retained result or change its native body hash. Direct manual-result
delivery shares these immutable target/replay barriers and cannot authorize Git,
execution, review, merge or deployment operations.

Effective Task closure starts with the original charter and applies trusted,
owner-authorized Task Decisions. A native PR CR cannot change it. Writer keeps
execution PR linkage neutral; successful execution alone cannot designate Task
completion. After independent exact-head acceptance/checks, trusted owner
continuation verifies current authority, completion evidence, actual remaining
work and holds. Only the genuinely completing `close-authorized` PR receives a
native closing link; GitHub closes on its successful default-branch merge.
Intermediate, unmerged and abandoned PRs do not complete the Task.

For `keep-open`, neutral linkage preserves post-merge obligations. Once the
adjacent preauthorized condition, acceptance/integration and absence of remaining
work/protected holds verify, the owner channel closes and reads back the Issue
through its existing connector. No redundant policy Decision or conversion is
needed. Missing intent requires reconciliation, not unsafe closure or an invented
permanent hold. No-PR and already-admitted historical results retain their
qualified completion paths and immutable identities. Neither Reviewer nor worker
merges or closes Issues; no duplicate closure engine is introduced.

[Pre-dispatch finalization](../controller/README.md#pre-dispatch-admission-finalization)
can retire a strictly proven first-run partial label admission through a fresh
native owner authorization and a separate protected administrative receipt.
It preserves the original record, event and Step without fabricating worker
execution, containment or a terminal Task Outcome. The root deployment-operator
entrypoint can run independently accepted source against unchanged protected
configuration before an otherwise blocked lifecycle drain; it does not replace
services or bypass deployment acceptance.

[Publication recovery](../controller/README.md#writer-publication-recovery)
is a separate owner-authorized operation bound to the original attempt,
authority digest, previous/candidate heads and a fresh native authorization
comment. It never launches Codex. Unknown/uncontained execution cannot be
converted into success by recovering publication.

An additional, opt-in [terminal prepublication recovery](../controller/README.md#terminal-prepublication-recovery)
handles a native Task attempt that ended BLOCKED during collection, before any
collection receipt or publication intent. The fixed root Writer reads the
original protected journal and observes retained bytes only after a fresh native
owner authorization binds the exact attempt, original schema-v4 authority and
admission (or retained schema-v3 Request), candidate, configuration,
Writer identity and historical terminal evidence. Successful contained execution
is mandatory. The original native Writer identity, canonical Outcome binding,
terminal marker and persisted body digest survive the rendering cutover;
accepting a human-first header cannot relax that provenance. The ordinary
collector continues using its separate identity;
neither path changes worker permissions. Trusted Git observes a collector-owned
snapshot of readable worktree bytes rather than opening worker paths through
Git. Unreadable non-ignored bytes and incomplete observations fail closed.

The new recovery reservation and receipt live in the original Writer attempt
under its existing root lock. One non-force push requires the exact previous
remote head and the ordinary isolated object importer and validation gates.
The original journal, blocked Outcome and controller receipt remain unchanged;
a separately bound successor Outcome and recovery handoff receipt record the
result. Admission drain treats any unfinished recovery as unknown even if the
historic BLOCKED controller receipt was complete. No terminal replay launches
this operation. An ambiguous publication cannot authorize another push.
Installed root helper access, actual UID separation and containment of preserved
attempts require separately admitted host qualification and installation.

One exact admitted-base integration merge is allowed for applicable remediation
under the [Git reconciliation contract](../controller/README.md#reviewed-base-reconciliation).
That constraint protects commit provenance; it does not limit the number of
local diagnose/fix/validate iterations.

## Trust and deployment

The consumer supplies runner policy, App/ingress references and owner lifecycle
decisions and reviews the installed workflow projection. Relay owns canonical
workflow templates, deterministic projection and workflow concurrency, as well
as the root Writer
lock, fixed wrappers/sudo policy, worker isolation and deployment lifecycle.
Caller JSON may select a configured repository target; it cannot select a
credential, executable, configuration or unconfigured repository.
Keep root-owned configuration and separate consumer state outside worker-writable
paths. Never execute PR/fork-controlled code on a persistent privileged runner.

Default routing and publication recovery share the existing control group with native
`queue: max` and cancellation disabled. This preserves up to 100 waiting control
invocations while keeping SERIAL execution; the current one-general-runner
layout supplies no parallel speedup. See [control scheduling](concurrency-scheduling.md)
for runtime bounds, authority while waiting and the explicit NOT QUALIFIED
parallel/many-repository boundary. Root locks and lifecycle drain remain intact.

The optional parallel source candidate keeps one immutable consumer
configuration while resolving isolated runner/model identities and resource
paths from a protected execution-slot binding. Admission rejects occupied slots;
root drain reads each retained journal through the original protected envelope.
Per-run kernel locks exclude duplicate controller inference, and a short store
lock serializes diagnostic retention. Separate repository installations keep
their own namespaces and Writer locks. A candidate parallel workflow ABI and
finite runner pool do not prove actual worker overlap or external access policy.
Additional slots reuse the public registration and activation phases with an
allowlisted slot selector. Inventory, upgrade activity preservation and clean
reinstall use the same finite topology; drain retains every original attempt
binding. Ordinary publication recovery selects the original slot and shares
the controller's per-run journal lock. Source support still requires installed
identity/containment proof and actual automatic worker overlap before a host
can be considered qualified for parallel operation.

Relay owns the [deployment interface](../deploy/README.md), source/build/install
mechanics, layout, wrappers, users/services, upgrade/rollback and verification.
Consumers own configuration, secret references, target properties, policy and
channel/revision selection. Ansible is the configured target execution transport
behind the public deployment entrypoint, including inventory, guards and protected
helpers; internal playbooks are not a consumer API. Target-local Python owns pool
reconciliation and GitHub App authorization using the existing protected target PEM.
Keys and installation/runner tokens stay on the target; only bounded nonsecret
receipts return to the controller. Qualified SSH and Debian local connections
preserve their respective host identity and root authorization checks.
A selector resolves once and the exact installed identity
is reported. Selecting a version does not grant deployment authority.

Git-managed installation separates read-only compatibility, isolated real
artifact preparation, locked final revalidation, controlled cutover and actual
installed verification. Private stage/old-state receipts are disposable
evidence under the existing host/pool/Writer locks, not another task or
deployment authority. The root Writer holder is verified against its kernel
lock before reuse. Only an unchanged, proven old installation can have its
original open gate restored before cutover; later failures retain the original
operation's qualified recovery boundary. The
[installation contract](git-managed-installation.md#preparation-before-cutover)
owns the applicable checks, fresh prerequisite preparation and remaining gates.

Product source revision, installed product revision, desired private-config
revision, consumer authority revision and latest accepted product revision are
independent. Routing and recovery use
the exact installed revision with the reviewed workflow compatibility contract; advancing
either repository does not upgrade or invalidate it. An owner selects one exact
accepted product/config pair and uses the public intent-driven installation
composition to choose fresh install, reconciliation, compatible lifecycle upgrade
or protected replacement. In private Git mode the workflow dispatch SHA belongs
to reviewed configuration main; the public product revision is frozen
independently. Installed snapshots attest the result rather than selecting
desired configuration. The existing host/pool and Writer publication locks bind
the operation and any consumer-digest transition to its exact UUID. A bounded
same-product default-model transition uses the Writer admission mutex to publish
a complete policy while preserving admitted execution digests and an open gate;
its scoped result does not attest full installation health. Current same-run
workflows select that ordinary Apply before scheduling native reservations.
The full coordinator withdraws native routing eligibility and drains the managed
General pool before quiescing admission. Where the
owner invocation itself is running on that pool, its proven transport stays
alive. On resume, verified runtime readiness and an open gate precede
restoration of scheduling labels. Relay reconnects an originally active,
drained runner after restoring those labels so GitHub can see eligible capacity.
GitHub retains the waiting jobs. Only explicit
same-operation verification of the installed revision permits resume; a
restart, failed or unknown transition retains quiesce and recovery evidence.
Graceful stop retains quiesced admission without stopping registered runners.
Manual handoff and publication-only recovery keep their existing authority.
Without authoritative latest-release information no update note is
emitted, and availability of a newer revision is never itself a warning or gate.

Ordinary installation derives complete repository integration directories from
the same product/config pair, including a separate private owner-lifecycle tree
in Git mode. Publishing those files follows the receiving repository's normal
change process after installation and needs no second installer run. Existing
managed drift remains an integrity failure; compatible stale workflows can
continue and incompatible invocations fail with an outdated-integration
diagnostic. Expert projection-bound primitives keep their retained behavior.
Read-only inventory distinguishes reusable
protected state, missing ephemeral inputs, invalid state and unavailable admin
verification. An authorized clean reinstall may retire a proven pre-current
runtime while retaining runner registrations, protected credentials and durable
publication/review state. Retirement, fresh apply and post-check share the host
deployment lock; uncertain transitions retain recovery evidence. Service
activation and external consumer qualification keep their separate authority.
The [Git-managed installation contract](git-managed-installation.md) owns
source selection, scoped token transport, compatibility metadata, protected
receipt/history handling, failure/recovery and safe private PROD cutover.
That source interface does not prove adoption of the private workflow or
authorize a live PROD Apply; the working public entrypoint remains until the
replacement is independently qualified and the owner completes cutover.

The [Reviewer](../reviewer/README.md) is a narrow MCP HTTP service behind a
trusted mTLS terminator. It verifies forwarded client identity and binds every
GitHub request, review and check to an explicitly selected configured repository,
the shared App/installation and the exact head.
Writer and Reviewer credentials are separate. Raw credentials and diagnostic
streams never belong in an Outcome.

Current MCP tool schemas advertise v4 authority inputs and the separately enabled
manual Writer transport. The caller must stop if its connected App lacks a
required current tool/schema; server-side installed capability gates reject
unsupported publication. Neither side substitutes a legacy/v3 launch or
publication path. Server checks cannot establish what an inaccessible App or
stale client-side tool cache exposes. See the
[capability contract](../reviewer/README.md#current-protocol-capabilities).

The evidence reader uses a read-only installation token and binds applicable
execution checks through exact-head Writer Outcomes on the reviewed PR and
canonical linked Issue. Mandatory completeness covers execution-time warnings
available through supported check/job/runtime APIs; unavailable, denied or
truncated required evidence prevents an absence claim. UI-only service-level or
pre-execution annotations/platform banners are explicitly excluded from that
automated contract and do not alone block review. No HTML or browser-session
fallback is used. Supported API completeness cannot prove absence of UI-only
warnings or replace independent warning disposition. See the
[evidence contract and API limitation](../reviewer/README.md).

Local qualification tests real modules/handlers against synthetic Git and
loopback GitHub. It does not test a consumer's installed wrappers, reverse proxy,
GitHub App permissions, paid model execution or production deployment.

The [integration reference](integration-reference.md) specifies launcher/sudo
environment recreation, public dogfood trust assumptions, configuration, App
permissions and bounded scan-policy differences. The Node directories and the
shared Rust/Node CR schema form one qualified product tree, not separate packages.
