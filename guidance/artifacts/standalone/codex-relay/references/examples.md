# Human authoring and walkthroughs

All repositories, numbers and activities below are synthetic. These examples
illustrate decisions and visible meaning, not live admission or complete API
payloads. Use the compatible connected tool and, after assembly, read the
bundled exact v4 schema `product/github-authority-v4.json` for typed records. Do not paste
fictional native IDs, hashes or result evidence into a real request.

## Normal Task

An owner creates Issue #42 in `example-org/sample-project`:

```text
Authority model: github-native-v1

Problem: Export retry can duplicate a completed record.
Goal: A repeated export preserves exactly one completed record.
Scope: Correct retry bookkeeping and test the affected export behavior.
Boundaries: No deployment, credentials, settings or consumer repository changes.

Issue closure policy: keep-open
After source merge, close after verified development, independent exact-head source
acceptance, merge and explicitly authorized read-only representative consumer
qualification, with no remaining work or hold. No consumer mutation is authorized.
```

Issue creation supplies no Step and starts no worker. If the owner accepts a
durable scope clarification, publish a trusted v4 Task Decision expressing that
delta. Do not rewrite the stable charter or duplicate it in a public Request.
When the owner says “start Task 42” for this agreed work, the orchestration
client can send `codex-ready-app-server` on Issue #42 through supported GitHub access
authenticated as the configured owner. For the authorized manual route, send
`codex-ready-manual` instead. Writer allocates Step and binds the starting state
at admission. Follow the original attempt to verified worker start, the
complete admitted manual handoff or an actual terminal diagnostic. Reconcile
any uncertain submission against that attempt before another command.

A manual handoff can remain short while preserving the actual admitted prompt:

```text
Task 42 — Step 1 — Correct export retry bookkeeping
Canonical authority: https://github.com/example-org/sample-project/issues/42
Use the supplied Writer admission/handoff and its exact source references.
Implement and validate within its scope; preserve useful work and report limits.
```

Here Step 1 represents an assumed successfully admitted first execution, not an
author-assigned future Step. Copy the real identity/profile from the actual
handoff. Client naming/readback follows supported consumer instructions;
successful text generation alone does not prove a persisted rename. The manual
executor works in the supplied suitable session; it does not create, relocate
or verify its own chat as a launch requirement.

### App Server launch

The deployment owner binds the dedicated Relay App Server’s private Unix
socket and a task checkout parent for `example-org/sample-project`. The owner
chooses a saved Remote Project folder on the paired connection. The following
example adds that folder to the deployment target before normal Apply.

```json
{
  "repositoryAppServerTargets": {
    "example-org/sample-project": {
      "socketPath": "/run/relay-app-server/control.sock",
      "workspaceRoot": "/srv/relay/checkouts/sample-project",
      "projectRoot": "/srv/projects/sample-project"
    }
  }
}
```

The paths are examples. Derive `projectRoot` from the exact remote folder saved
in Desktop. Reuse the same target for later launches.
[Deployment configuration](https://github.com/jresearchsoftware/codex-relay/blob/main/deploy/README.md#app-server-execution-targets)

For an authorized App Server execution on Issue #42, the orchestration client
sends `codex-ready-app-server` using the configured owner's supported GitHub
connection. Follow the original Actions run to its bound Developer turn. In
Desktop, use the same connection and project folder to find its Task/Step title.
On a new team attempt using `native-report-v1`, the Coordinator can say in
commentary that the Developer is still testing. A completed progress turn
supplies no handoff. After the Developer returns and the work has settled, the
Coordinator can give an ordinary final answer:

> I preserved the fix for duplicate exports in a task commit. The focused
> retry test passed locally. The end-to-end export needs a service the
> checkout could not reach, so that case is still unverified.

Writer's Outcome provides the bounded report, native thread UUID, available
runtime telemetry and, when there is a source PR, the exact published head.
`DELIVERED_PENDING_FRESH_REVIEW` means the result is available for assessment.
Review the exact head and check the evidence for the reported test and its
limitation. If the connection drops, inspect the original attempt and its
Writer result.

## CR and the next execution

An independent review of exact PR #43 head finds that retry failure clears the
completed-record marker. Record the candidate and comparison SHAs, triggering
case, impact, evidence, provenance, bounded correction and acceptance evidence.
Publish a native v4 `REQUEST_CHANGES`/`change-request` bound to that PR/head.

The CR carries no future Step and creates no replacement Task Request. If the
owner instructed the client to publish the agreed CR and start automatic
remediation, after CR publication the client sends `codex-ready-app-server` to PR #43
through the owner-authenticated GitHub connection. Qualified routing sends it
through Writer, which derives and executes `begin-remediation`
from the current native CR and verifies the exact CR/head is Draft before
admission or worker reservation. The Reviewer response alone is not proof of
that transition; a failed or uncertain transition stops execution. No second
manual Draft action is required. Writer admits the next execution and supplies
its Step. Standalone/direct manual work follows its separately authorized
channel, without assuming this automatic Writer preparation. Keep the branch,
PR and starting-head binding. Inner corrections and
tests stay in that execution. A new candidate requires fresh exact-head review.

If the suggested correction instead changes the authorized export workflow,
surface the material owner choice in canonical authority before implementing
it. A review finding cannot enlarge Task scope by itself.

## Source result and one Outcome

The executor preserves a substantive candidate commit on the admitted branch,
reports affected checks and distinguishes local test claims from native CI.
A Relay-admitted manual session submits the complete Outcome claim using
`submit_manual_outcome`; automatic workers hand commits/claims to Writer.

Useful visible result prose says what changed, identifies the exact full head,
describes evidence and limitations, discloses warnings/residue and requests the
independent review boundary. Writer publishes the single canonical Outcome on
the uniquely bound PR. Do not add a second Issue result-copy comment or a
PASS-only CI update. The protected binding and machine block come from the
compatible publisher, not a hand-maintained example.

## Legitimate no-PR qualification

Suppose separately admitted manual work qualifies the accepted export behavior
without changing source. Its result can identify an immutable qualification run
and bounded native check/result IDs. Do not create an empty commit, invent a Git
head or keep an artificial PR open merely to obtain a review surface.

Writer publishes one Issue Outcome, or preserves its exact already-bound
disposed qualification artifact according to the admitted contract. Independent
Issue `task-approval` accepts the exact Writer Outcome, authority/admission and
immutable result, preserving warnings and limitations. It grants no PR merge
permission. Unavailable installation/production evidence remains unavailable.

## Explicitly authorized standalone source PR

Suppose Issue #42 explicitly authorizes standalone manual implementation and
its owner-created PR #43, and no Relay attempt was admitted for that result.
The executor publishes the exact source head, validation evidence, ordinary
owner Outcome and limitations through the authorized owner channel. It invents
no admission, Step, ready event or Writer receipt.

An independent evaluator reviews the full candidate against current canonical
authority and warning evidence. The qualified Reviewer publishes native
exact-head `APPROVE`, binding the verified owner-created source PR and current
authority. An owner-account review or copied assessment does not replace that
native proof. The trusted owner channel verifies explicit standalone permission,
absence of an admitted attempt for this result, warnings, passing required
checks, mergeability, holds and a non-closing reference, then can perform the
already-authorized squash without another confirmation. It uses neutral merge
text and verifies the native merged result. No ordinary owner result becomes a
Writer Outcome or Task Approval.

If execution markers instead show that PR #43 is a Relay-admitted result, retain
its original Writer publication/recovery requirements. Missing automation does
not turn it into standalone work. If the merge response is uncertain, reconcile
the reserved action with native readback before dependent work. Do not repeat
the merge or launch another execution. Issue #42 remains open while its stated
qualification work remains.

## Review, continuation and closure

An independent evaluator reviews the complete PR #43 candidate against current
Task authority, relevant behavior and warning evidence. Native exact-head
approval is distinct from both the evaluator's judgment and the owner's
authorized continuation. A copied owner-account assessment cannot replace
Relay's native Reviewer identity. Do not approve your own implementation.

After acceptance the owner path verifies live head, required checks, readiness,
holds, current authority and protected boundaries before any already-authorized
integration. A source merge does not complete the consumer qualification in
Issue #42's remaining-work condition. Keep it open.

After the specified qualification and all other completion conditions pass,
the existing owner continuation verifies acceptance, no remaining work/hold
and protected boundaries, then closes under the charter's preauthorized `keep-open` condition.
No second closure permission or redundant Decision is needed. A CR, Outcome,
Step completion or merge alone cannot establish Task completion.

For a Task completed by source integration alone, choose `close-authorized`.
After native exact-head approval and completion verification, the owner path
designates only its final completing PR with `Closes #42`, reads back the native
closing link/head/default base, performs the guarded squash and verifies native
merge and Issue closure. Earlier PRs use `Related to #42`. If publication or
Apply remains after merge, use `keep-open` with that actual condition instead.

Verification of an already authorized condition needs no policy-release Decision
or conversion to `close-authorized`. A genuine later deferral, cancellation or
changed qualification/Apply still needs a trusted Task-scoped Decision; preserve
the original charter and never claim an omitted action occurred. Missing metadata
prevents automatic closure but does not establish an indefinite owner hold.

## Capability mismatch and retained history

If a new Relay-admitted manual v4 session cannot see `submit_manual_outcome`, preserve its work
and report the missing connected capability and qualified installation needed.
Do not substitute an owner result comment or a new v3 Request.

An already-admitted v3 attempt is different: use its exact original complete
Request, references, Step, result transport and recovery contract. Leave those
historical bytes intact. Neither that retained path nor installing this Skill
authorizes a fresh old-style execution on a qualified v4 installation.

## TEST setup and genuine review qualification

An owner designates `example-org/relay-testbed` and grants standing authority
for its disposable TEST effects. The owning execution can integrate a fixture
configuration change directly or through a PR, and can add a TEST route to a
shared nginx instance when the change and reload preserve non-TEST users. Claim
shared TEST before use. If another execution holds the claim, continue work in
an independent authorized environment or wait for handback.

To qualify genuine native review and remediation, the executor uses a fixture
with real admission and independently published TEST review, then inspects the
exact original receipts and replay result. It can use resettable fixture data
for setup and report that evidence as fixture evidence. The actual product PR
still follows its independent acceptance and native publication requirements.
