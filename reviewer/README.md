<!-- The service contract below remains unchanged for installed consumers and
retained Controller work. New Relay development uses the local Native workflow. -->

# Reviewer MCP service

This is a deliberately minimal custom Streamable HTTP transport, using pinned `axum 0.7.9` rather than an MCP crate because the required wire protocol is small and version-sensitive. It implements the narrow request/response subset of the [MCP Streamable HTTP transport](https://modelcontextprotocol.io/specification/2025-06-18/basic/transports): JSON-RPC POST, JSON/SSE `Accept` negotiation, origin rejection, and no SSE GET session. It exposes `check_pr_review_target`, `submit_pr_review`, `read_pr_review_evidence` and `publish_task_authority`, plus the separately enabled `submit_manual_outcome` Writer handoff capability.

It reads the admitted bind, repositories, base branch, check name and App settings
from `reviewer-mcp.json`. It publishes verdicts/findings authored by an external
ChatGPT review conversation; it does not perform the review itself. Current
ingress supports the OpenAI connector mTLS identity only. See the complete
[integration contract](../docs/integration-reference.md#reviewer-runtime-contract)
and [plain config](../examples/reviewer-mcp.json).

For credential-free local evaluation from the repository root, use:

```sh
python3 scripts/qualify.py
```

It generates temporary client certificates, config and SQLite state and exercises
the real binary with publication disabled, plus enabled mock-GitHub handlers.
An installed service is invoked as `reviewer-mcp-http --config /absolute/reviewer-mcp.json`
only after the consumer has supplied and qualified all required environment and
ingress. The source-controlled [deployment interface](../deploy/README.md)
installs and qualifies the service; no public release artifact exists yet.

Environment: `REVIEWER_MCP_CONFIG` (CLI alternative), `REVIEWER_CLIENT_CA_FILE`,
`GITHUB_APP_ID`, `GITHUB_APP_INSTALLATION_ID`, `GITHUB_APP_PRIVATE_KEY_FILE`,
`REVIEWER_RELAY_DB`, and `REVIEWER_RELAY_ENABLED`. Only exact `true` for the last
variable enables review/check publication; startup logs `publication_mode`.
The obsolete `mutation` config field is rejected, rather than implying an
enabled publisher is read-only. Disabled instances can still read GitHub targets
and initialize SQLite; they reject Reviewer publication with `RELAY_DISABLED`.
The manual Writer submission capability has its own installed configuration gate.
App/installation credential IDs must agree with config. Keep durable DB/WAL state
private across restarts. `artifact.commit`/`artifact.sha256` are operator-recorded,
shape-validated metadata, not verification by the running binary. The consumer
owns TLS termination; the service also verifies the forwarded client certificate.
Do not bind this binary publicly.

Managed Linux deployments can set `REVIEWER_ADOPTION_SOCKET`,
`REVIEWER_ADOPTION_UNIT_FILE` and `REVIEWER_ADOPTION_ENV_FILES` for the private
loaded-input proof used by ordinary Apply. This is a read-only Unix socket in a
service-owned `0700` runtime directory, with socket mode `0600`. The same Reviewer
process answers only peers whose kernel `SO_PEERCRED` UID is root; the root
deployment client also checks the server's PID and dedicated service UID.
There is no additional service, HTTP route, MCP tool or credential. Existing
network mTLS, forwarded caller identity, origin validation and private bind
requirements remain unchanged.

Evidence contains hashes of the actual parsed startup configuration, consumed
CA bytes, environment, key and unit/environment-file inputs, plus the process
PID. It exposes no raw configuration, environment or key material. Only the
validated `artifact` provenance object is omitted from the configuration hash;
all other fields conservatively invalidate preservation. The snapshot is frozen
at startup rather than reread from disk for requests, so stale in-memory policy
or CA cannot match changed files. Apply separately proves loaded executable and
dependencies, exact service/process continuity, credentials, admission/locks and
Runner readiness. A missing socket or unproved input selects normal restart;
it never establishes readiness or publication authority by itself. The proof
schema must be revised if future runtime fields give artifact metadata effective
behavior.

### Planned Apply and accepted HTTP calls

Managed Linux installations retain the same private TCP ingress in
`reviewer-mcp.socket`. The Reviewer validates the single systemd-inherited
listener against its configured address and port. nginx continues to enforce
the same client-certificate authentication and forwarded identity; the service
does not gain a public bind or another HTTP/MCP administration endpoint.

The first migration from an active Reviewer that owns its listening port
and has neither a maintenance helper nor a socket unit is a bounded restart.
Relay verifies the original process, stops it to release the port, and starts
the socket-activated replacement. Accepted legacy requests may be interrupted.
Managed nginx returns HTTP 503 with Retry-After during the restart gap.
Publication with an uncertain response retains the original operation identity.

During a compatible planned replacement, keep the old service running while
staging the candidate, then perform one ordered service restart. SIGTERM closes
the old accept loop gracefully and lets its accepted calls finish, including
native publication and manual Writer submissions. Calls dispatched by the old
HTTP server can still enter the handler after readiness switches to draining.
The socket retains pending connections until the new process can serve them.
There is one serving process
at a time, so this change introduces no old/new overlap over SQLite or external
effects. SQLite reservations, frozen bodies, original identities and uncertain
POST recovery remain unchanged; historical unresolved rows alone do not describe
live process activity or prevent replacing an idle service.

This is bounded connection waiting, not an immediate response guarantee: the
socket backlog, nginx's existing request deadline and the caller's own deadline
still apply. nginx never retries an upstream mutation and translates upstream
connection failure/deadline errors to HTTP 503 with `Retry-After: 5`. An explicit
Reviewer pause returns the same controlled status. No automatic ChatGPT retry
is promised. If startup fails repeatedly, callers can time out while systemd
still retains the listener for another attempt. When systemd exhausts the
start limit and closes the listener, the owner Apply readiness check reports
that terminal failure once it verifies no replacement is pending. After any
uncertain result, recover using the exact original operation payload and its
existing native readback rules. Keep the same Review or Decision identity.

`relay-reviewer-maintenance` uses a service-private Unix socket and kernel peer
credentials to check the exact non-root systemd MainPID. `status` reports only
readiness, process/source identity and counts of accepted requests, mutations
and Writer operations. `pause-writer --operation UUID` atomically blocks fresh
manual Writer submissions; `wait --scope writer --timeout 300` waits for accepted
submissions before Writer replacement. Other Reviewer work remains available.
`pause` plus `wait --scope all` provides the controlled interruption boundary
when continuity is unsafe. Both pauses persist in one root-owned, operation-bound
configuration record and survive process replacement. Only the same operation
may `resume`, after the lifecycle caller verifies dependencies. The helper
records that intent before clearing the pause in memory, and removes the record
after the authenticated process acknowledges Writer readiness. A replacement
starts open if it reads that resume intent. If acknowledgement is uncertain,
the record retains the operation for recovery. The helper keeps the original
pause when the serving binary cannot read a durable resume intent. No SQLite
row, native reservation or publication receipt is cleared to satisfy drain.

The restart wrapper bounds its readiness wait and verifies a different MainPID
and expected configured source identity; the existing executable/process proof
still verifies actual installed bytes. A retained socket alone proves no service
readiness. Timeout leaves the draining process and pending connections intact;
inspect the exact process/activity and native uncertain operation before recovery.
The service never force-kills an accepted call to satisfy a maintenance deadline.
Stopping the service separately while its socket remains active can reactivate
it: retain the old serving process until the final ordered restart, or explicitly
close ingress and stop the socket for a separately controlled interruption.

The first migration from an older Reviewer without this activity/control and
graceful-shutdown boundary is not seamless. The guarded restart refuses an active
unsupported process with `REVIEWER_LEGACY_DRAIN_UNPROVEN`. A separately qualified
authenticated ingress pause and proof that old accepted connections have drained
must precede that migration; a TCP listening socket or apparent idle service is
insufficient. Preserve the old installation until that boundary is established.
Deterministic socket/transport tests do not prove real ChatGPT retry behavior or
the installed nginx/systemd handover; record those isolated-TEST observations
and any residual interruption separately.

`publish_task_authority` implements the opted-in
[`github-native-v1` authority contract](../contracts/README.md#github-native-task-authority). Its input is
`repository` and one structured `record`: Task Decision, independent exact-head
PR Change Request, no-PR Task Approval or Task review findings. New publication
uses schema `4.0`; historical schema `3.0` Task Requests, Decisions, CRs and
acceptance records remain readable and recoverable. New Task work and
continuation require no public full Task Request. The stable charter marker
remains `Authority model: github-native-v1`; callers cannot choose an API path,
credential, native author, arbitrary GitHub body, labels or PR title. Writer
Outcomes remain a separate trusted Writer responsibility and this tool rejects
their publication.
See the [Task workflow guide](../docs/task-workflow.md) and
[complete synthetic authoring examples](../examples/task-authority.md). Publish
typed PR remediation through `publish_task_authority` with a `change-request`
record; the retained legacy installation path uses the CR2 `change_request`
input to `submit_pr_review`. It is not a fallback for new v4 work.
Native exact-head PR `APPROVE` continues through `submit_pr_review` in either
model. Task Approval and Task review findings use typed Issue records and do
not substitute for a genuine PR verdict.

Typed publication requires both the enabled publication mode and runtime
`githubNativeAuthorityEnabled: true`; the latter defaults to false for existing
configurations and rejects publication before any GitHub access. Managed source
deployment enables it only with the paired controller/workflow contract. Install
and qualify that same release and reviewed workflow projection before adding
the exact `Authority model: github-native-v1` line to an owner-authored Issue.
An old binary cannot recognize a new charter marker; manual mixing of old and
new components is unsupported. With the qualified native capability enabled,
fresh legacy CR2 or v3 Decision/Task Request/CR publication fails with
`CURRENT_PROTOCOL_REQUIRED`; use the current v4 path or explicit owner-authorized
migration. Historical reads, already-reserved exact publication recovery and
safe completion/Outcome publication of old admitted attempts retain their
original contract. Native PR `APPROVE` remains available for a genuine exact-head PR.
Reserved v3 Decisions retain exact-operation recovery; schema-v3 result
acceptance for an old admitted attempt remains supported.

## Independent review and finding provenance

The complete assessment methodology is the adopted pinned
[Shared Governance 12.5.2 Independent Review protocol](../vibevm/vibedeps/org.jresearch.ai.development-governance/12.5.2/vibevm/vibespecs/protocols/independent-review.md).
Read it in full for independent assessment, including finding provenance,
binding-obligation evidence, defect/gap/debt/optional-change classification and
rereview. The shared protocol owns those rules; this component owns their native
publication and identity binding.

For Relay, the result is the complete exact PR head or admitted no-PR result;
canonical criteria come from the live Issue, applicable trusted Decisions and
Change Request, with retained old attempts preserving their original bindings.
Source acceptance requires the qualified independent native Reviewer and exact
SHA; no-PR acceptance uses Task Approval. Implementation helpers cannot supply
that actor or verdict. Apply the Task's Direct/Deliberative selection through
the [product workflow](../packages/codex-relay/skill/references/workflow.md).
An unauthorized material operator-contract delta remains
`OWNER_DECISION_REQUIRED` under the [Relay authority binding](../AGENTS.md#material-useroperator-contract-change-gate).
The shared method grants no native publication, admission, merge or closure
permission. Keep findings and their required evidence in the existing native
review/CR record; acquire Relay warning surfaces through the
[execution warning binding](../docs/execution-policy.md#execution-warning-disposition).
For required checks, deliberately enabled optional checks and unsolicited App
suites, apply the [Relay result and acceptance binding](../docs/relay-guidance-ownership.md#result-and-acceptance-bindings).

The [Relay-local Native workflow](../docs/codex/native-workflow.md#review-and-integrate)
is the route for new Relay work. It initially assigns a fresh independent role
and uses verified GitHub review via the explicitly selected Reviewer App. For
agreed requirements that independent role may publish APPROVE or REQUEST_CHANGES
without another owner preview. Coordinator manages in-scope corrections and
reuses the role by default; approval binds the complete current head. Native
no-PR results receive ordinary independent assessment. Service-specific typed
CR, Task Approval, formal Decision and receipt rules do not apply to that route. Its Writer-authored PR acceptance binding is separate
from the Reviewer service's owner-created standalone and admitted PR bindings.
The service capabilities below continue to apply on their existing routes.

## Current protocol capabilities

`tools/list` advertises the current schema-v4 authority input and the separately
enabled `submit_manual_outcome` tool. A caller needing current Task Decisions,
CR publication, independent review or a manual Writer Outcome must use the
required current connected App/Reviewer/Writer capability. If the tool is absent
or its exposed schema is outdated, stop the affected native operation before mutation, identify the missing
tool/schema and the qualified installation/connection needed, and ask the owner
to correct that mismatch within existing installation authority. Ordinary
owner-authorized standalone/manual work follows the
[route policy](../docs/task-workflow.md#owner-acceptance-and-execution-routes),
without fabricating native records or replacing admitted-attempt recovery.
This distinction does not add an installed service capability. Never substitute
a v3 Decision/Task Request/CR, legacy CR2, old owner-result comment transport or alternate
legacy routing. Historical exact-attempt completion/recovery uses its preserved
contract; it does not initiate fresh work.

The installed service enforces its own native publication and manual-transport
configuration. Missing current native publication capability returns
`CURRENT_PROTOCOL_CAPABILITY_REQUIRED` before publication; manual Writer
transport retains its bounded disabled/unavailable errors with actionable
installed-capability guidance.
These checks cannot observe inaccessible client tools or a stale connected App
cache. Client-visible tools/schema verification belongs to the caller; source
version, a charter marker and configuration alone do not prove that connection
was upgraded or qualified. No new client handshake or mandatory probe is added.

## Native authority and publication

The service re-reads the owner-authored Issue and hashes its entire UTF-8 body,
including the marker, as the stable charter. It resolves configured owner,
Reviewer and Writer logins through GitHub to native user IDs and types. Typed
Decisions and Requests must carry the trusted Reviewer Bot identity; Outcomes
must carry the separate trusted Writer Bot identity. The configured App ID and
slug are also verified. Every selected SourceRef is fetched again by its native
ID, checked against the selected configured repository and native parent URL,
and compared with its exact body digest. Sources may be the canonical Issue body,
Issue comments, native PR reviews or review comments on a PR linked to that
Issue. Caller text cannot establish native identity or source provenance.

For new work, the original charter plus trusted, active Task Decisions supplies
current authority. Decisions accumulate without a Step; exact supersession
references remove the replaced Decision, and the remaining Decisions apply in
ascending native comment-ID order. Ordinary comments cannot amend the Task.
A Task-scoped Decision can explicitly change effective closure policy; a
PR-scoped Decision or CR cannot. A v4 PR CR is an independent native exact-head
review with actionable findings and bounded profile/validation/boundary
overrides. It requires no replacement Task Request, carries no Step and changes
no Step labels or PR title. Writer allocates Step only when admitting execution.
Fresh v4 CR publication binds `base_sha` to the observed native PR base SHA;
recovery retains the reserved original body/base after base movement.
The old complete Request chain, Step projection and exact body recovery remain
supported for schema-v3 histories and already admitted executions.

A v4 Task Approval or Task review binds current charter/Decision sources, the
protected Writer admission digest and Step, one trusted native Writer Outcome,
and identical immutable result identities. A carried v3 Request and originating
CR remain exact source references when applicable. Completion/acceptance and
continuation follow the immutable compatibility selection: `null` remains `null`
despite historical v3 Requests, and a retained reference keeps its exact source
and currentness checks. A later independent native
APPROVE does not erase the originating CR from the accepted Outcome's lineage;
a different newer active CR still stops acceptance. Valid trusted Task
Decisions added during execution do not suppress the original Outcome. Review
compares its immutable admitted authority with the effective current Task;
acceptance binds that current authority and requires disposition of amended
requirements. Missing work needs actionable remediation, while an unused
permission expansion alone does not invalidate the result. Material Task
changes after acceptance require fresh acceptance before protected
continuation. Native PR approval retains its acceptance-time authority binding
in the review; a receipt cannot silently attach an old approval to newer Task
semantics. Retained v3 currentness and exact source bindings remain unchanged.
Git and PR no-change results bind an exact SHA; no-change remediation may explain
that a finding is rebutted, already satisfied or not reproducible without a
cosmetic commit. It remains subject to independent exact-head acceptance.
Deployment, qualification and evidence results bind immutable revisions or
native run/result identities. A trusted v4 Outcome's admission and latest bound
result supply execution identity for acceptance; incidental title/label drift
does not invalidate that identity or override deliberate owner Step numbering. Approval
preserves every Outcome warning's source and impact, records disposition and
evidence gaps, and retains all limitations. An open implementation PR needs a
native exact-head PR verdict, rather than an additional Task Approval. Genuine
no-PR work can be approved on the Issue; a closed disposable PR can supply
context and Outcome without reopening. Reviewer creates no PR, merges no PR and
closes no Issue. Missing or conflicting charter closure metadata remains
`keep-open` with a visible warning.

Validated records render human-readable English substance before one collapsed
`Machine-readable authority (JSON)` details block. Findings, corrections,
acceptance criteria, warning impact/disposition/next action/evidence gaps and
limitations remain visible. Untrusted HTML, Markdown, links, mentions and
fences render as literal text. Canonical JSON bytes remain unchanged. If the
complete summary would exceed native size limits, canonical JSON opens with a
visible presentation-limit explanation; material facts are never truncated.
The shared Node/Rust fixtures cover both schema generations and malicious text.
GitHub is authoritative for completed publication. SQLite retains only the
original publication intent and the coordination that GitHub cannot supply.
Fresh databases contain six operation fields:

| Local state | Before | Retained purpose or replacement |
| --- | --- | --- |
| `operation_id` | Publication/deduplication key | Keep the historical deterministic identity and atomic primary-key reservation; native operation markers bind GitHub readback to that same operation. |
| `status` | Reservation plus local completion stages | Keep `RESERVED` and `RETRYABLE_FAILURE` only as decisive-POST permission. No local completion transition establishes or negates publication. Historical completed statuses never permit another decisive POST. |
| `publication_body` | Frozen rendered body | Keep exact original bytes for unresolved intent, renderer drift and historical verification. A missing old body uses its original legacy renderer. |
| `authority_binding` | Original authority/acceptance snapshot | Keep the acceptance-time authority, admission/Outcome lineage and immutable compatibility selection where a public review cannot reconstruct them. Changed authority stops resumed mutations. |
| `step_binding` | Legacy/v3 metadata anchor | Keep original Issue/PR binding and initial PR title for partial legacy/v3 projection; v4 publication allocates no Step and projects no Step metadata. |
| `check_intent` | Irreversible one-POST guard | Keep only a bounded possible-send budget: `0` before the first send, `1` after its reservation, `2` after the recovery-send reservation. Historical `NULL` receives one prospective recovery send to `2`, without inventing an earlier observation. |
| Review/native/check IDs, URLs and actor receipt fields | Mirrored GitHub receipts used as recovery gates | Remove active receipt storage and its vetoes. Discover and verify native identity, author, body, parent, state, exact SHA and check properties on GitHub. |
| `finding_digest`, `created_at`, `events` | Unused digest/timestamp mirrors and append-only event history | Remove new diagnostic journal writes. Existing columns, values and event rows remain intact; old required INSERT columns receive inert compatibility defaults. |

The short SQLite transaction and primary key elect one decisive publisher
across concurrent processes and restarts. They never span a network request or
hold unrelated operations. Cancellation or timeout during pre-send validation or request preparation makes
that original reservation retryable only while no decisive send has begun. A
cancellation guard refunds the unspent reservation; it is disarmed immediately
before entering the send call. The original reservation survives an ambiguous
Review or authority-comment POST; neither missing readback nor a missing local
receipt authorizes another decisive POST. Complete, bounded native readback
must identify exactly one trusted original operation, including its body,
parent, actor and reviewed SHA. Re-read its native identity and current
authority before further mutations. Verified GitHub evidence recovers the
publication even when the local completion receipt is stale or absent.
Recovery with no local row retains an unknown Check history, allowing only one
prospective recovery send. Fresh v4 CR bodies carry the original effective
authority digest beside the operation marker. A historical CR missing both that
digest and its original protected authority binding may report already verified
Review/Check effects, but cannot create a missing Check using newer Decisions.

Acquire Check credentials and prepare its request before reserving a possible send.
A proven pre-POST failure or definite rejection atomically refunds exactly
that single-use send grant, preserving any concurrent sender; an already-sent request with an unknown outcome
retains its reservation and must reconcile against GitHub. Diagnostics identify
the failure phase without another durable event history. A local lock alone
does not replace the persistent decisive-POST reservation.

Native transport, parser, OS and SQLite errors retain a bounded original cause
in the existing `relay_failure_cause` host log, with public code, phase and source
location. GitHub rejection logs include status, request ID and a bounded native
response with explicit truncation/read gaps; successful credential responses and
key bytes are never logged. Request credentials and common credential patterns
are redacted. Mutation rejection status/request ID is logged immediately before
returning the existing retry classification; its bounded body capture runs
separately to avoid delaying a definite-rejection refund. A pending capture with
no later response record is an explicit body-evidence gap, including service exit
before capture completes. Writer helper stderr is drained concurrently, bounded and retained
even on cancellation; helper exit status and receipt failures remain attributable
to the submitted Task/run. Managed service stdout/stderr is retained by the
existing systemd journal; standalone process output is the corresponding surface,
whose actual host retention must be established before claiming durable evidence.
MCP output keeps its existing safe codes and bounded public
diagnostics, and no raw host cause enters a review, authority record or Outcome.
Helper stdin, stdout and stderr are processed concurrently, including diagnostics
emitted before the request is read; oversized stdout is drained with a bounded
capture and an explicit size warning. Startup and task panics use the same bounded,
redacted host cause record, retaining their panic location and normal failure
propagation. Retained review-body storage failures return the existing safe error
instead of panicking. Logging changes no reservation, retry budget or
uncertain-publication classification.

The auxiliary Check Run has a proportionate recovery policy. Bounded complete
paginated `filter=all` readback verifies the exact operation `external_id`, SHA,
configured App ID/slug, name, status and conclusion. Reuse an existing valid
check. When adequate readback finds none, allow at most the original possible
send and one identical recovery send, each reserved by the atomic budget. A late
first response may leave two distinct-ID identical checks: report that visible
duplicate warning and treat them as the same logical auxiliary effect. More
than two, conflicting properties, incomplete readback or exhausted send budget
fail safely with a concrete operator action. Check repair never republishes
the Review or typed authority record. Native publication is not a complete
review/check result while required check evidence remains unverified.

Partial legacy/v3 Step projection resumes the original native identity and
requires the reserved initial PR title or its canonical projection. Task
Request/CR Step labels and the bounded existing PR title remain deterministic
projections, preserving unrelated labels. Missing historical anchors retain
the existing bounded migration boundary. Recovery changes no original body or
authority, allocates no Step and launches no execution. Reviewer/Writer
identity separation, App authorization and exact-head/current-authority gates
remain binding. An unresolved operation holds only its own operation identity,
not independent Tasks, PRs or repositories.

The staged synthetic installation check is:

```sh
python3 scripts/qualify-reviewer-publication.py --handover
```

It builds the actual service main with the explicit `synthetic-github` feature,
stages disposable configuration, fake App RSA material and a test mTLS chain,
and exercises publication, two-process concurrency and crash/restart against
loopback GitHub. That feature accepts only an explicit loopback fixture URL,
emits `SYNTHETIC_GITHUB_ONLY`, and is not a deployment artifact. Default builds
do not read the fixture override. Use `--binary` and `--default-binary` to reuse
separately built artifacts. This qualifies the staged installation-to-operation
path; it does not qualify root/Ansible/systemd, real GitHub/App permissions,
shared TEST or PROD. The ordinary candidate/qualification checks remain required.

Each source response is limited to 256 KiB and five seconds. Comments, reviews
and branch/base-filtered PR artifacts share a complete collection reader. It
starts with 100 records per page and reduces an oversized page to 50, 25, 5,
then 1. Each smaller size divides the previous size, so the next fixed GitHub
page starts at the same unread offset without restarting or changing native
order. Already acquired records are retained; duplicate native IDs and invalid
pages fail closed rather than being silently deduplicated. Server Link URLs are
never followed; a short page advertising a next page is incomplete evidence.

Each collection admits up to 10,000 records with an empty completion read after
a full final page, bounded by 16 MiB of transferred response bodies including
oversized attempts. The 60-second deadline includes token acquisition; the
enclosing typed operation retains its own 60-second deadline. Selected context
remains limited to 250 KiB. Unrelated historical discussion no longer creates a
500-comment Task lifetime ceiling. These are internal acquisition limits, with
no new owner input or prerequisite.

An individual record that cannot fit a one-record response fails with
`AUTHORITY_SOURCE_TOO_LARGE`; more than 10,000 records or a contradictory completion
page fails with `AUTHORITY_SOURCE_TRUNCATED`. Aggregate transfer exhaustion is
`AUTHORITY_COLLECTION_BUDGET_EXCEEDED`, malformed/duplicate data is
`AUTHORITY_SOURCE_INVALID`, and API or response-stream failure remains
`AUTHORITY_SOURCE_UNAVAILABLE`. Collection deadline exhaustion is
`AUTHORITY_COLLECTION_TIMEOUT`. No partial collection is accepted. Histories
exceeding the record, transfer or operation-time budgets, and individual native
responses over 256 KiB, remain unsupported even if their records are otherwise
legitimate; publication cannot infer authority from incomplete acquisition.

A native exact-head PR `APPROVE` also returns the bounded
`native-approve-exact-head-squash-v1` continuation policy. It authorizes automatic
continuation only for that reviewed head, squash merge, passing native required
checks. The current v4 receipt sets `mergeability: enforced_by_github`.
The GitHub merge response governs mergeability. Retained continuation under
older contracts keeps its original receipt and requirements.
Interpret `unresolved_checks` using GH-011
and IR-007/008. Identify the actual unmet check or validation obligation
before treating the receipt as a check-specific blocker. Preserve native
refusals and required checks. An explicit hold blocks continuation. Incomplete
Task work or an unsatisfied completion condition blocks Issue closure.
Native next-request or selected Task
Decision references are re-read before publication. Use
`automatic_continuation_authorized` for the bounded policy decision and
`merge_performed` and `issue_closure_performed` for effect reporting. The Reviewer
returns both effect fields as false. Integration belongs to the separately
authorized trusted owner channel. `REQUEST_CHANGES` requires an owner-authorized
publication after review preview; a preview alone grants no mutation authority.
Task Approval is independent acceptance of the bound result, not PR approval.

#### Review publication deadlines and recovery

`submit_pr_review` uses one 60-second Reviewer budget across discovery,
decisive publication, native Review and Check verification, and continuation
evaluation. Individual GitHub requests retain their five-second timeout and
collection bounds. The shipped ingress sets a 3600-second upstream read and
send idle timeout and disables upstream retries. A calling connector may stop
waiting earlier. The public OpenAI documentation for direct remote MCP does
not specify a delivery deadline for this mTLS route.
[OpenAI remote MCP transport](https://developers.openai.com/plugins/build/mcp-server)

The service acquires one repository-restricted installation token per review
call. Each authority evaluation uses one native PR and Issue observation and
one copy of each corresponding comment collection for that evaluation. These
observations expire with that evaluation. Reviewer revalidates the live target
and bound authority before the decisive Review POST and any missing Check
send. Replay with a verified Check needs only fresh continuation evidence.

| Result | Verified effects and recovery |
| --- | --- |
| `REVIEW_DEADLINE_BEFORE_SEND` | `review_effect: not_sent`. This call began no decisive send. Any unspent reservation is normally retryable. Replay the identical input. |
| `PUBLICATION_UNCERTAIN` | No verified Review receipt. A decisive send may have occurred. Replay the identical input to reconcile native evidence. The durable reservation protects against another decisive POST. |
| `CHECK_DEADLINE_EXCEEDED` or another partial Check error | The receipt carries the verified Review ID and exact head, with `check_effect: unverified`. A Check may already exist. Follow the stage-specific operator action. The existing Check send budget applies. |
| `PUBLISHED` or `DUPLICATE_SUPPRESSED` | Both effects are verified. Each receipt carries the native IDs. For an approval, `post_review_continuation` reports a separate current decision. A deadline there gives `CONTINUATION_DEADLINE_EXCEEDED` and `automatic_continuation_authorized: false`, with both effects preserved. Replay the identical input for fresh continuation evidence. |
| Stale authority, a moved head, or a closed or merged target | The refusal preserves any effects verified for the original operation, including historical effects when its frozen meaning can still be verified. No missing Check send or integration is authorized against that stale or closed target. |

Use the effect fields and native IDs even when `isError` reports a live
refusal. Unknown effects remain unknown until read back. An explicit hold,
unavailable continuation decision, or missing required native check prevents
integration. If the response itself is lost, the same tool input reconciles
the original GitHub records and returns any effects it can verify. The
Reviewer records the failed stage and retained effects in its existing
diagnostics without logging credentials or private provider evidence in the
tool response.

#### Task authority and closure

The v4 continuation receipt carries effective closure permission, hold/next,
exact source/admission/Outcome identities and a requirement for trusted owner
canonical completion evidence. It does not infer Task completion from an
implemented Step or absence of a next direction. Owner orchestration verifies
remaining work and applicable qualification conditions before closure. The one
`Issue closure policy` selects its timing. For current v4 `close-authorized`
work, only the genuinely completing final PR may receive `Closes #N`; GitHub
closes the Task on the owner's guarded merge to the default branch. Intermediate,
unmerged and abandoned PRs do not complete the Task. Writer initially publishes
neutral linkage, and trusted owner continuation may designate the final PR after
independent exact-head acceptance without repeating approval for a link-only
change. Current-v4 approval rejects closing links to another Task/repository,
`keep-open` or unresolved closure intent, an explicit hold, or a same-Task next
direction, before reserving or posting a verdict. Valid trusted Task Decisions
can reconcile the charter's effective policy; malformed charter metadata remains
visible as a warning. These mechanical checks do not prove genuine completion.

For current v4 `keep-open` work, PR linkage stays `Related to #N`. Once the
human-readable preauthorized condition beside the single closure field is
verified, required acceptance/integration is complete and no work or protected
hold remains, the trusted owner continuation closes the Issue and records that
verification in its existing chronology. Satisfying that condition needs no
conversion to `close-authorized` or redundant owner Decision. The receipt keeps
the effective policy and canonical authority binding; Reviewer neither interprets
free-form condition text as executable permission nor closes the Issue. Genuine
no-PR work uses its existing completion path. Historical and already-admitted
attempts retain their original closure and recovery contract.

An owner-created standalone source PR can instead receive a `source_pr`
continuation binding without admission/Outcome. The service verifies native
owner ID/login/User type, repository, branch/head and current Task sources.
The native review includes the reserved
`jresearchsoftware-reviewer-source-pr:v1` marker alongside its authority digest;
callers cannot inject either marker. The existing review operation journal
retains this binding across retries. Exact retained manual Request acceptance
is supported without publishing a fresh v3 record; current v4 work needs no
Request or Step. Known same-result Writer evidence and execution markers retain
the admitted path, not source fallback.

`owner_authorization: explicit-standalone-required` makes the remaining trust
condition visible. The conditional `automatic_continuation_authorized` policy
does not assert that a missing Outcome proves no admission or that PR authorship
proves permission. The owner orchestration must verify those semantic facts
from canonical authority and actual execution evidence, together with warning
disposition, before any effect. There is no additional review input, owner
confirmation or public result transport. Ordinary result comments never become
Writer Outcomes or Task Approvals. See the
[owner continuation contract](../contracts/README.md#authorized-continuation-after-independent-acceptance).
The owner uses the supported GitHub connector directly with an exact-head
squash and authoritative readback; no local merge command or journal is needed.
Synthetic Reviewer publication tests do not qualify App permissions, an
installed service or an actual GitHub merge.

`submit_manual_outcome` accepts only `{repository, task, run_id, result}`;
`task` and `run_id` are positive safe integers, and `result` is the canonical
schema-v3 or schema-v4 Outcome claim for an already admitted manual attempt.
The optional installed `manualOutcomeEnabled` boolean defaults to false. When
false, the tool is not advertised and calls fail before contacting GitHub or
Writer. It is independent of Reviewer review-publication mode. The installed
`manualOutcomeClientPath` defaults to `/opt/codex-relay/relay-manual-outcome`;
it is a fixed absolute POSIX path with that basename, never a caller field.
Consumer deployment sets the namespace-specific protected client path.

The same qualified OpenAI mTLS route authenticates submission. Reviewer runs
the fixed nonprivileged client with a cleared environment, sending bounded JSON
on stdin and accepting only a normalized public Writer receipt. The client
uses the protected local UNIX socket and narrowly scoped root Writer service;
Reviewer retains `NoNewPrivileges`, receives no Writer GitHub credential and
cannot choose another Writer operation. Socket admission and Writer publication
are separate from Reviewer Bot credentials and SQLite review state. Foreign
repositories, invalid/currentness-changing authority, automatic/unadmitted
attempts, incorrect Step or result, duplicates and uncertain publication are
validated or recovered by Writer under its existing publication lock/journal.
For v4 the explicit `result.parent` PR needs no admission-digest body line or
PR-author identity. Writer validates repository, Task link, admitted branch,
configured base and exact result head, plus the existing PR number when pinned.
It reads that target's authority records without scanning unrelated branch PRs.
The `MANUAL_PR_*_MISMATCH` errors identify correctable target inputs and include
specific guidance; no replacement Step, PR or approval is needed. A reserved
claim remains immutable and uncertain effects require exact recovery.
There is no owner-authored manual-result precursor, identity-proof comment,
second dispatch transport or owner approval step for delivering the claim.

Submission arguments are limited to 60,000 UTF-8 JSON bytes within the existing
62,000-byte JSON-RPC body limit, public receipts to 32 KiB and the client wait to
60 seconds. Oversize input/response and unavailable or uncertain Writer state
remain explicit errors, without truncation, raw helper diagnostics or secret
output. A retry supplies the same admitted result and recovers its existing
Writer publication; it cannot launch another execution. The receipt names the
Writer actor, exact native Outcome ID/parent/body digest and URL. It records
Codex claims and verified binding, not proof that every claimed test ran or
independent acceptance. Old owner-authored manual-result and Writer Outcome
records remain immutable readable history. Source tests of this boundary do
not qualify an installed UNIX socket, service, mTLS ingress or credentials.
Late schema-v4 manual reports remain bound to their original immutable
admission. When a later Step owns current projections, an original hosted Git
commit may be reported on its bound PR without changing the current ref or
Draft/Ready state; it is historical evidence, not current-head acceptance.
Outcome bytes freeze before the original POST, so later Steps or Decisions
cannot change a lost-response readback into a different result. Retained
v3/legacy publication keeps its original bindings and cannot overwrite newer
native Step lifecycle projections.
Configure either the existing top-level `repository` string or a nonempty
`repositories` array of strings, never both. Both forms normalize to a repository
set; duplicate entries collapse. For example, replace the `repository` field in
the [plain config](../examples/reviewer-mcp.json) with:

```json
"repositories": ["example-org/sample-project", "example-org/second-project"]
```

All other settings remain shared, including owner, base branch, check name,
validation vocabulary, publication mode, database and App/installation identity.
One Reviewer installation can serve all configured repositories it already has
access to. Writer configuration remains single-repository and separate.

For the supported deployment interface, set the optional
[`environment.reviewerRepositories`](../deploy/README.md#inputs-and-invocation)
target list. Omission preserves the consumer's single repository. Deployment
renders the compatible runtime form and qualifies the same Reviewer
App/installation against every target.

Every tool requires an explicit `repository` target. Its schema uses `const`
for a singleton set and `enum` for multiple repositories. Calls must select an
exact member of that set before contacting GitHub; typed authority records must
also name the same selected repository. There is no repository default or
separate CLI/environment override. Configuration admission requires ASCII
`owner/repository`: owner length 1–39 with letters,
digits and single internal hyphens; repository length 1–100 with letters,
digits and `._-`, excluding `.` and `..`. Values are not trimmed, decoded or
case-normalized. Missing, wrongly typed, malformed or unconfigured caller values
fail closed.

The selected repository also reaches every installation-token request: its
repository name is the sole entry in GitHub's `repositories` restriction, and
the same `owner/repository` supplies subsequent GitHub API paths.

All GitHub REST requests use the shared stable `User-Agent: codex-relay-reviewer/0.1.0`.

`read_pr_review_evidence` accepts only `repository`, `pr_number` and
`expected_head_sha`. It works with publication disabled and makes no repository
mutation or model call. Its advertised output schema distinguishes `available`,
`absent`, `unavailable`, `permission_denied` and `truncated` for each source.
The reader verifies the PR binding before and after collection, returns native
check/suite/run identifiers and URLs, and projects exact-head Writer Outcomes
from the reviewed PR and canonical linked Issue, preserving the comment target
and native comment ID. An exact-head Writer Outcome's native
`Attempt: run-N` binds a relevant routing execution and its check-suite
annotations even when that workflow ran on the trusted base revision. Evidence
preserves the actual execution head separately from the reviewed candidate head.
Only allowlisted, bounded fields are returned;
raw logs, artifacts, annotation `raw_details` and protected diagnostics are
excluded. Text is bounded and known credential/protected-content markers are
redacted. Redaction is not proof that arbitrary private text is public.

The same sanitizer covers Outcome warning summaries, annotation paths, titles
and messages, and check/run names. It scans the full original and control-filtered
field before byte truncation, including the exact active Reader token/JWT, so
shortening cannot expose a credential fragment. Recognized secrets or protected
content suppress the whole field; mixed benign text does not exempt a secret.
Credential-shaped prefixes and assignment/header syntax remain protected,
while incidental word fragments such as `Task-authorized` and `task-local`
remain readable.

Plain references to `/etc/systemd/system/`, service unit filenames there, and
their `.service.d/*.conf` drop-in filenames remain readable. This narrow path
exception does not authorize returning unit contents: configuration sections,
assignment syntax and other protected markers still suppress the field.
Traversal, malformed paths and other `/etc/`, `/var/lib/`, `/run/` or `/home/`
references remain conservatively redacted. This deliberate limitation can still
hide a harmless protected-path description; treat it as an explicit evidence
gap for independent disposition, never as proof that no warning occurred. Do
not disclose configuration/diagnostics or add a second evidence channel to work
around it. Source tests do not establish adoption by an installed Reader.

Acquisition is limited to 256 KiB per response, 2 MiB aggregate transfer,
40 requests including authentication, three pages of 25 items per ordinary
check/run/annotation source, with Outcome history scanning within that shared
request budget and retaining at most 75 candidate-related Writer records,
250 annotations overall, five seconds per request and 30 seconds per read.
Every budget or source failure remains visible. No response URL, redirect,
caller-selected path or pagination cursor is followed.

Mandatory automated evidence covers warnings/annotations produced after actual
job, check or Relay/Reviewer runtime execution has begun and exposed through
supported GitHub/runtime APIs. The reader acquires supported
[check-run annotations](https://docs.github.com/en/rest/checks/runs#list-check-run-annotations),
exact-head check/run state, and bound Relay execution Outcome warning fields.
`required_surfaces_complete` reports completeness within that scope;
`warning_observation` is `observed`, `none_observed` or `unknown`.
A required in-scope source that is unavailable, permission-denied, redacted or
truncated prevents an absence claim. An empty successfully inspected source means absence
on that source; it does not establish absence on other sources.

GitHub service-level or pre-execution workflow annotations and platform policy
banners visible only in the UI are outside mandatory automated acquisition.
The `github_workflow_run_platform_annotations` source retains an explicit
`unavailable` limitation, native run links and `required_for_completeness=false`;
that excluded source alone does not make supported evidence incomplete or block
independent review. No rendered HTML scraping, browser cookies/session state or
public-repository fallback is used. API completeness or `none_observed` does not
prove that no UI-only warning exists. This exclusion can change only when GitHub
exposes a supported API suitable for public and private repositories. Evidence
completeness does not itself establish independent acceptance or warning disposition.

`submit_pr_review` has two action-specific inputs. `APPROVE` needs only the
target (`repository`, `pr_number`, `expected_head_sha`), action and a bounded
`review_body`; legacy non-executable `structured_findings` remain optional.
For schema-v4 work with a verified material difference between the delivered
Outcome's admitted Task and the current Task, or an unresolved comparison gap,
`APPROVE` additionally requires
`expected_task_authority_sha256` equal to the current authority digest exposed
by the review target. This binds the reviewer's current-requirement comparison
in the same review call; a stale or missing expectation stops before native
approval publication. Without it, the service could silently attach old review
prose to amended requirements the reviewer had not assessed. The conditional
digest adds no separate event or review phase; unchanged v4 and historical
v3 calls retain their existing inputs. New Writer Outcomes export bounded
`authority_resolution` captured under the original admission digest for their
actual resolver defaults; old admissions are never rewritten to add it.
For older Outcomes lacking it, unknown defaults are reported as comparison
gaps rather than a proven material change or an assumed profile.
`REQUEST_CHANGES` requires a structured `change_request` instead of either
`review_body` or `structured_findings`. The tool exposes ordinary top-level
properties with required `repository`, `pr_number`, `expected_head_sha` and
string-enum `action`, without a root conditional schema. Rust enforces the
action-specific requirements and rejects mixed payloads before GitHub access;
the nested executable CR schema retains v2 and binds its validation enum to the
configured vocabulary. Optional `validationNames` must match Node consumer
policy; undeclared names fail closed. Supply semantic findings,
remediation profile, Step, validation names,
starting-state requirements, completion requirements, boundaries and outcome
tokens/descriptions. Owner-policy reconciliation and finding evidence are
optional; omitted effort/Subagents use the shared execution defaults described
in the [CR contract](../contracts/README.md). No interactive ChatGPT model/effort
is required or recorded as governance metadata.

Reviewer validates the input before contacting GitHub, then renders a canonical
human-readable CR plus the version `2.0` execution data inside the same native
review. It checks the live PR binding and exact head, and verifies the returned
CR body and native review state. For a new executable CR, synchronized Issue/PR
Step N supplies N+1. After native publication, the same Reviewer operation
ensures the Step label, replaces both targets' Step labels while preserving
unrelated labels, updates the bounded canonical Task/Issue/Step/CR-ID PR title and
re-reads the binding, labels and title before reporting success. Partial failures
resume the same native review ID and authored Step through existing publication
recovery; approval changes no Step. Ordinary owner post-CR synchronization is
retired. Owner new-phase choice remains separate from this bounded projection.
The configured human owner must author the canonical linked Issue. Deployment
projects that identity from the existing consumer `owner`; no new owner input is
needed. The existing operation binding retains the exact initial PR title, and
recovery accepts only that title or the canonical projection of the same CR.
A historical published SQLite record without the pre-publication Step anchor or
its exact initial-title field may continue only when labels and canonical title
are already fully synchronized. An existing anchor's authority hashes must
still match before the same operation can acquire the title field.
Otherwise `LEGACY_STEP_BINDING_REQUIRED` preserves the existing review for
[explicit bounded owner migration recovery](../contracts/README.md#legacy-publication-migration-recovery),
then replay of the original payload and native review ID. That exception grants
no new review, Step, execution or normal owner post-CR writer.
Duplicate keys, unknown fields, malformed identifiers, duplicate finding IDs/validation,
invalid tokens/Step, unsafe text and payload/rendering overflow fail closed.
Operation identity binds the rendered body and all findings; repeated calls
retain existing duplicate suppression and uncertain-publication recovery.
Review operation IDs already include the selected repository, and typed
authority operation IDs bind the record's repository through its canonical
body. The shared SQLite journal and Step bindings therefore distinguish
overlapping Issue/PR numbers across repositories without changing existing IDs
or migrating retained publication state.

The minimum Reviewer installation permission set remains `metadata:read`,
`actions:read`, `issues:write`, `pull_requests:write` and `checks:write`:

| Permission | Supported purpose |
| --- | --- |
| `metadata:read` | Repository/installation identity and access qualification |
| `actions:read` | [List/get workflow runs](https://docs.github.com/en/rest/actions/workflow-runs), including run/check-suite/attempt binding for execution evidence in private repositories |
| `issues:write` | Typed Task authority comments and deterministic Issue/PR Step-label synchronization; read access also supplies linked Issue authority and Outcome comments |
| `pull_requests:write` | Native review publication and bounded PR-title synchronization; read access supplies PR/head and decisive-review binding |
| `checks:write` | Reviewer check publication; read access supplies check suites/runs and annotations |

Excluding UI-only warnings does not remove the supported Actions run-binding
requirement. No Actions write or additional permission is needed. Repository
tokens are restricted to the selected configured repository; the evidence
reader requests a separate token with only read permissions for `metadata`, `pull_requests`,
`checks`, `actions` and `issues`. The host-local App qualification checks the exact
installation permission set and uses a metadata-only probe token; it does not
prove live evidence endpoint access. Live App permission reconciliation and
deployment require separate owner authorization; source implementation does not
grant those actions.
The optional [direct Native broker](../deploy/native-github/README.md) uses the
same Reviewer installation for per-command review and evidence access. Its
token requests Pull requests write and Metadata, Issues, Actions and Checks
read. It uses the PR API or an available checkout for candidate files. The
caller owns review independence and exact-head verification.

The native review body remains sole executable PR CR authority, linked to the
canonical Issue for Task identity. Legacy native `1.0` read and `2.0` publication
remain compatible under the retained older installation/exact-operation
contract; fresh CR2 publication is refused by a qualified v4 installation.
Marked Issues use the shared `4.0` typed
envelope for new Decisions, CRs and acceptance, with retained `3.0` histories and
in-flight Request chains.

See the [producer/consumer contract and fixtures](../contracts/README.md)
for the semantic example, compatibility boundary and local checks. Cargo tests
invoke the real Node admission consumer against an intercepted mock publication.
Source implementation and CI do not deploy the Reviewer or authorize a canary.

The [Writer execution lifecycle](../controller/README.md#publication-execution-handoff-and-integration-readiness)
is separate from Reviewer publication. Successful native `REQUEST_CHANGES`
publication (including duplicate recovery) returns `structuredContent.pr_lifecycle`
with the bounded `begin-remediation` Writer action. Production routing derives
that same action from the verified current native CR and performs it during
Writer admission before automatic execution reservation or manual handoff.
Manual handoff revalidates the transition before publication. The owner
orchestration channel can also consume the returned action directly; a failed
or uncertain action stops continuation and retains same-CR/head recovery.
Reviewer performs no
Draft/Ready mutation and requires no new App permission. A substantive native CR may report findings on a stopped Draft candidate at its
exact bound head. This does not approve the result, integrate it or change its
Draft state. Native APPROVE still requires a Ready candidate. Recovery of an
already published CR preserves its original body and native identity.

Writer marks Ready only after durable exact-candidate publication, verified
Outcome readback and protected controller execution handoff. It revalidates
and reads back the same open PR/head and native state, retaining an idempotent
pending intent when mutation or readback fails. New `native-report-v1` App
Server handoffs publish v4 `delivered` Outcomes and require a compatible paired
Reviewer. The status records execution. An identifiable exact result can be assessed
under current Task authority for any supported terminal status. Review the
original Outcome by its native identity and body digest, including its status,
warnings and limitations. For admitted PRs, Reviewer requires a unique exact
source result at the latest applicable Writer Step. A terminal receipt that
only points to an unpublished starting SHA cannot supply PR result evidence.
An authorized owner can make a settled stopped candidate Ready through GitHub
after disposition of the stopping reason. Reviewers apply the same substantive
criteria and may report a genuine missing requirement on a Draft PR.

No-PR Task Approval binds and assesses the exact bounded result, including
qualification or evidence, without conferring native PR approval. Mergeability,
checks and base movement retain their existing review and continuation effects.

GitHub App endpoints (`GET /app` and installation-token creation) use the short-lived App JWT. Repository endpoints use only the installation access token. The Reviewer obtains a token for immediate use in a request or a bounded evidence session. GitHub enforces expiration, and the Reviewer reports authentication failures from the relevant request.

A consumer must expose only its trusted TLS terminator's exact `/mcp` location.
The consumer owns its reverse-proxy configuration. It must verify the OpenAI client certificate
chain, clear alternate caller-controlled client-certificate headers, overwrite
both `X-OpenAI-MTLS-Client-Cert` and `X-OpenAI-MTLS-Verified`, and forward to
the loopback Rust `/mcp` route. Rust requires exactly one verified marker and
one URL-encoded leaf certificate, then validates the exact SAN
`mtls.prod.connectors.openai.com` and client-auth EKU. Missing, duplicated,
malformed, spoofed, wrong-SAN, wrong-EKU, or oversized identity fails closed.
The Rust process accepts loopback or a deployment-validated private bridge
gateway (`private_gateway`, with `nexus_gateway` retained as a compatible mode
name). The network name is explicit configuration; public binds remain rejected.

The binary does not implement OAuth discovery, API-key authentication or
alternate public MCP routes. No secret or certificate material belongs in this
repository. The pinned client identity SAN above is a protocol boundary, not a
consumer hostname.

### Bounded history and Unicode

Authority history uses complete pagination within 10,000 native records, 16 MiB
of transferred bytes and the existing 60-second collection deadline. Reaching a
budget or incomplete page returns an explicit gap, never a complete prefix. This
replaces the 500-comment Task lifetime ceiling; exact selected SourceRefs still
require native identity, parent and body-hash readback.

Execution-warning acquisition scans Outcome history within the existing shared
40-request, 2 MiB and 30-second evidence budget. Only candidate-related Writer
records consume the 75-item retained Outcome budget; unrelated discussion can
precede a current result. Authority history and execution-warning acquisition
retry oversized comment pages at smaller sizes from the same unread offset.
The advertised per-surface page ceiling is 40 while
ordinary check/run/annotation listings retain their three-page limits. Exhausted
budget remains an explicit evidence gap and cannot establish absence of warnings.

Current typed authority string lengths count Unicode scalar values, matching
JSON Schema, while payload/body and transfer bounds count UTF-8 bytes. Retained
legacy executable-CR wire validation preserves its historical byte limits.
