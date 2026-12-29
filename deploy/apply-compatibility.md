# Apply compatibility and the first Native transition

Ordinary compatible updates **Apply the accepted product/configuration pair
first, then reconcile workflow proposals**. Product SHA changes, comments and
template byte drift alone require no advance deployment PR. Invocation or result
ABI incompatibility is different: qualify and publish its specific prerequisite
before protected installation or pool changes. A successful host mutation with
an unreadable result is not a successful transition.

Relay owns projection, fixed helper, target installer and this public evidence
contract. Deployment owns its reviewed configuration, published workflow,
historical v4 interpretation, reconciliation and operational permissions.
Public examples contain representative values; they disclose no private receiver
configuration. Source qualification grants no helper bootstrap or shared Apply.

## The actual boundaries

| Boundary | Controlling source and observation |
| --- | --- |
| Published caller | The exact workflow at the dispatch configuration commit chooses jobs, primary/peer reservations, helper argument and result parser. Its GitHub run/attempt is authoritative transport context. |
| Fixed wrapper/helper | The installed wrapper, or separately bootstrapped accepted helper, validates the one bounded argument. `git-result-v1:ACTION:INSTALLED:CONFIG:RUN:ATTEMPT` selects the receipt ABI. The helper validates the protected original anchor and uses `git_intent.resolve_pair` to verify repository, owner, workflow, current configuration main, run and current attempt. Attempt mismatch refuses before target staging. |
| Target selection | The helper freezes accepted public main/ancestor and private configuration commit/blob/raw digest. Recover retains the original target and exact inputs; it cannot select a replacement operation. Source acquisition writes temporary protected staging. Missing `native-infrastructure-v1` or `native-installation-result-v1` refuses before invoking the installer; temporary staging is cleaned and the old installation remains usable. |
| Installer and pool | The selected target owns locks, package preflight and installation. The stage backend writes protected release files before the operation's durable UUID/input snapshot and pool pause/drain. Runtime Apply follows. GitHub/Runner reservation proof belongs to the actual new run/attempt, including Recover. |
| Completion | The target reports the original UUID internally only after runtime verification, pool restart/resume/reconciliation and deployment-record completion. The outer helper suppresses that internal success, verifies the exact installed product and raw configuration, then emits one terminal receipt. Child failure or absent/duplicate/malformed completion provides no public success. |
| Consumer | The projected caller validates one receipt against its actual action, repository, configuration head, run and attempt. Deployment additionally combines it with authoritative attempt-specific GitHub evidence before proposing reconciliation. Exit zero, summary text or a changed `current` link alone is insufficient. |

Bootstrap intentionally changes the fixed transport, not product/runtime/service
state. It is an owner-authorized operation under the host deployment lock: fresh
accepted source, recognized exact previous helper, immutable helper acquisition,
atomic replacement and readback. The original installed-source anchor stays
separate. It is not an ordinary Apply or implicit release installation.

## Compatibility matrix

Names below describe actual contracts, not only `relay-workflows-v5` labels:

- **V4**: Apply 61.1 product `e75fe9a1bee20cdac82d573949ad0d89afbb4c42`,
  `git:` request, `component_apply`/`full_required`, default-model capability,
  reservation sequence and `OPEN` result.
- **N0**: accepted Native source `ea2e041f6b25cffd7d6ac17ec56da446d85493b1`,
  `git:` request, Apply/Recover reservations and four-revision semicolon `VERIFIED`.
- **N1**: Native receipt-v1 contract in this source: explicit `git-result-v1`
  request with attempt, `native-installation-result-v1` target capability and
  the JSON receipt below.
- **N2**: the optional `native-available-apply-v1` invocation. Apply uses
  `git-available-v1:apply` on the primary without peer holders; Recover retains
  N1. Receipt-v1 and its 17 fields are unchanged. Existing N1 calls remain valid.

| Caller / fixed helper / selected target | Result and required action | Evidence |
| --- | --- | --- |
| V4 / V4 / original compatible V4 | Retain original supported path and historical receipt interpretation. `full_required` is a component handoff, not full installation success. | [Apply 61.1](https://github.com/jresearchsoftware/codex-relay-deployment/actions/runs/51865491968); frozen V4 caller fixture in [compatibility tests](tests/test_apply_compatibility.py). |
| V4 / V4 / Native | Baseline same-run helper compares the published workflow blob with the selected target projection and can refuse `GIT_INTENT_WORKFLOW_PROJECTION_MISMATCH` before installer invocation. This historical full-byte check is not a generic ABI guarantee. Other old paths cannot acquire new guards; exclude all incompatible dispatches during the transition. | [Original helper](https://github.com/jresearchsoftware/codex-relay/blob/e75fe9a1bee20cdac82d573949ad0d89afbb4c42/deploy/owner_lifecycle.py), retained Git-intent boundary replay in compatibility tests. |
| V4 or N0 / N1 / any | Old `git:` request fails wrapper argument validation before protected source/installer work. Coordinate the reviewed caller and helper. | Both action directions in compatibility tests. |
| N1 / V4 or N0 / any | New argument fails the older wrapper before installed-source inspection. Bootstrap the accepted matching helper in the authorized window. | Exact frozen public wrappers in compatibility tests. |
| N1 / N1 / V4 or N0 | Target lacks required Native/result capability. Refuse before installer/pool mutation; preserve the old installation. Select a qualified accepted target. | [Helper tests](tests/test_apply_result.py). |
| N0 / N0 / N0, including an original interrupted N0 operation | Use original accepted contract and original recovery route. Its result is not receipt-v1 evidence. Settle this operation before N1 bootstrap or preserve its actual working route; never replace the target/UUID just to satisfy the new capability. | [Accepted #415 review](https://github.com/jresearchsoftware/codex-relay/pull/415#pullrequestreview-6544190706). |
| N0 / N0 / N1 | No receipt-v1 handshake. An older reader/helper pair cannot establish the new evidence contract even if installation completes. Exclude dispatch while coordinating the transition. | Frozen old reader tests distinguish semicolon and JSON; no claim of a live mixed install. |
| N1 / N1 / N1; unchanged invocation, new compatible SHA or cosmetic target templates | Supported. No target workflow-byte equality gate. Apply first, then reconcile proposals. | Generated caller plus actual helper receipt fixture, cosmetic-target fixture and [projection tests](tests/test_git_install_projection.py). |
| N1 / N1 / N1; same product SHA with configuration-only change | Receipt binds the actual installed configuration commit/blob and exact raw digest, including formatting. Semantic equality alone cannot verify a different raw configuration. | Exact raw readback regression in helper tests. |
| N1 / N1 / original N1 Recover | Fresh workflow authority/attempt/reservations; original UUID, target and inputs. `RUNTIME_PREPARED;deployment=pending` cannot authorize reconciliation. | Helper/observer tests plus accepted #415 recovery evidence. |
| N2 caller / N1 helper, or N2 helper / target without N2 capability | Refuse before installer invocation. Coordinate the optional caller/helper upgrade through its owner; keep the existing N1 route available. No workflow-byte equality gate. | [Available Apply tests](tests/test_native_apply_plan.py). |
| N2 / N2 / N2, unchanged General resources | Supported ordinary Apply without pool holders, label withdrawal or runner restarts. Fresh installed readback emits the same receipt-v1. Runner drift requires explicit administrative maintenance. | Available Apply and its separately reported installed qualification. |

N2 adoption also includes the receiving reconciliation implementation. An
unchanged 17-field receipt does not prove that a receiver recognizes the caller's
invocation. The receiver inspected at
[Deployment receiver](https://github.com/jresearchsoftware/codex-relay-deployment/blob/4e1d55c474f1f759bcd37d9fe6d25d5da087733c/scripts/reconcile_workflows.py#L78),
head `4e1d55c474f1f759bcd37d9fe6d25d5da087733c`, recognizes N1 through the literal
`git-result-v1:${action}:${installed}:${sha}:${run}:${attempt}` expression. The
new conditional N2 Apply/N1 Recover expression does not match that recognizer.
Deployment must separately review and qualify its receiving/reconciliation
adoption before publishing the N2 caller. Preserve the selected N1 workflow and
helper until then. Relay's isolated fixed-helper/receipt proof is not receiver
end-to-end qualification and changes no Deployment source or workflow.

Keep the first Native-only transition in
[Deployment #77](https://github.com/jresearchsoftware/codex-relay-deployment/issues/77)
bound to its separately selected accepted product, workflow, fixed helper and
reviewed configuration. A fixed caller/helper producer does not freeze a
configuration whose product selector is still `main`; that selector resolves
current accepted product main. Defer F2.1 integration until the first transition
is verified unless Deployment separately establishes a compatible immutable
tuple through supported selection. Source work may proceed during that hold.

The fixtures execute Bash/Node/Python and modeled installed/API boundaries on
Standard. They do not prove private workflow publication, shared permissions or
live rollout. #415 separately accepted both fresh Recover windows, including
partial same-SHA configuration publication, old-holder settlement, original
inputs and fresh six-member reservations. GitHub APIs and Runner SDK dispatch
were modeled there. Reuse that proof; no intermediate product release is
currently justified. An unfinishable original target uses the separately
owner-authorized [administrative Repair](README.md#explicit-administrative-repair).
Its new correction UUID preserves the failed operation and exact evidence;
ordinary Recover never selects that correction implicitly.

## Terminal success receipt

Git-driven Apply/Recover emits exactly one complete newline-terminated record:

`RELAY_OWNER_LIFECYCLE_RESULT=` followed by compact JSON, schema version 1.
The [positive fixture](tests/fixtures/owner-lifecycle-result-v1.json) shows its
public-safe fields (serialize compactly on the wire). The existing non-Git
installed/owner-file interface retains its semicolon result; it is not evidence
for this Git reconciliation contract. Diagnose and runtime preparation emit
their distinct read-only/pending records and cannot masquerade as success.

| Fields | Producer and meaning | Consumer obligation |
| --- | --- | --- |
| `schema_version`, `status`, `verification` | Fixed helper: `1`, `VERIFIED`, `native-installation`, only after full completion and installed readback. | Accept this schema/status/scope and no extra or absent members. |
| `action` | Reviewed workflow input becomes the fixed request and helper action (`apply` or `recover`). | Bind to that workflow's actual requested action. REST workflow-run metadata does not expose dispatch inputs; do not invent an API `inputs` proof. |
| `operation_id` | Original durable Native deployment UUID, returned internally by the target installer after completion. Recover retains it. | Treat it as operation identity; do not substitute a new UUID/target for interrupted work. |
| `workflow_run_id`, `workflow_run_attempt` | Helper compares requested run/attempt with GitHub-verified current transport. | Match the exact run and attempt being consumed, not the latest attempt by guess. |
| `product_repository`, `product_sha`, `source_policy` | Git resolution: exact public repository and accepted-main/accepted-ancestor selection (or explicitly TEST-qualified exact source). | Match reviewed source policy and selected pair; shared reconciliation must not treat a TEST qualification pin as production acceptance. |
| `config_repository`, `config_path`, `config_sha`, `config_blob_sha`, `config_sha256` | Git resolution verifies exact private commit, literal file, Git blob and SHA256 of raw bytes. | Match the reviewed configuration source and verify commit→path→blob/raw digest through authorized receiving access. Never publish raw configuration or credentials. |
| `installed_product_sha`, `installed_config_sha` | Protected manifest/current readback; actual raw installed digest must also equal `config_sha256`. | Require equality with selected product/config SHA. A same-SHA configuration update still needs its exact raw digest. |

Authoritative GitHub context supplies the repository ID/full name, workflow
identity/path and reviewed workflow commit, run ID/attempt/URL, event, main
head, actors, actual lifecycle job/step logs and successful conclusions. Obtain
the specific attempt's jobs/logs through the supported API. Check the expected
repository and workflow, reviewed source/config selection and owner-authorized
dispatch. A copied receipt is not authoritative GitHub context. The helper
already validates its protected request; the receiver owns reconciliation.

For Recover, `config_sha` and product selection identify the immutable original
pair while run/attempt/action identify the fresh transport. Changed raw Git
configuration refuses recovery; a main-selector's later product main does not
retarget the original operation. Its retained `source_policy` describes original
selection: `accepted-main` does not demand equality with today's moving main.
Do not equate transport identity with a new
deployment operation.

Require exactly one receipt from the bounded protected-helper output in the
selected lifecycle job/step and successful helper/job completion. Reject missing,
duplicate, contradictory, malformed, truncated, stale, cross-repository,
cross-run or cross-attempt evidence before proposals. Compact JSON round-trip
validation rejects duplicate members, including escaped duplicate spellings.
The [negative fixtures](tests/test_lifecycle_summary.py) cover those cases,
wrong action/config/product, mixed legacy markers, child/transport failure and
pending runtime preparation. A failed result after any possible effect requires
inspection of the original operation, not a second Apply to recover evidence.
[Deployment #77](https://github.com/jresearchsoftware/codex-relay-deployment/issues/77) owns full receiver tests and isolated published-workflow
qualification; this product does not reinterpret its historical v4 receipts.

Administrative Repair reuses the terminal channel with a distinct
`native-administrative-repair-result` payload, `action: repair` and
`transport: owner-local`, without fabricated GitHub context. It is not this
17-field Apply/Recover ABI and authorizes no ordinary reconciliation. The
[public-safe Repair fixture](tests/fixtures/native-administrative-repair-result-v1.json)
is rejected by both supported Apply/Recover readers. Deployment must not infer
an administrative receipt contract from the Apply format.

## First-transition runbook

Follow the [owner's #301 order](https://github.com/jresearchsoftware/codex-relay/issues/301).
The PMs coordinate readiness; only the separately authorized host/deployment
operators activate shared workflows, permissions, bootstrap and Apply.

1. **Accept source and recovery.** Independently review and integrate Relay's
   qualified N1 result and required #119 preflight/Repair result. Reuse accepted #415 proof and disclose its modeled
   external boundaries. No new release or installation follows from acceptance.
2. **Prepare the receiver in parallel.** Deployment generates its final workflow
   from that accepted source and reviewed configuration, reviews its N1 parser,
   positive/negative evidence tests and post-Apply proposals, and qualifies its
   published interface in isolation. Keep historical V4 interpretation readable.
3. **Verify actual readiness.** The responsible operators verify the selected
   source/config and actual installed pair, separate Broker adoption and both
   Apps/access after restart, each consumer's migration and workflow permissions,
   paired Project Root refresh, runner access/capacity, active Native work and
   unsettled legacy or Native operations/publications. Settle original operations
   under their frozen contracts or retain their actual recovery capability and
   defer withdrawal. An open historical PR alone is not activity evidence.
4. **Exclude incompatible dispatches in the authorized maintenance window.**
   Deployment's operator pauses dispatch/scheduling through its existing
   owner-controlled mechanisms, accounts for queued/running runs and attempts,
   and prevents other callers from invoking the old route. Workflow concurrency
   alone is not exclusion. Publish the compatible reviewed workflow/receiver,
   then obtain the **separate owner authorization for helper bootstrap** and use
   the supported README command at the exact accepted Native source. Verify the
   fixed helper's exact accepted binding, unchanged original installed revision,
   matching N1 Apply/Recover argument routes, primary/peer reservation scheduling
   and permissions. Do not dispatch merely to test mismatched sides.
5. **Stop safely on drift or partial preparation.** Keep incompatible dispatch
   excluded. Before installer invocation, the old installation remains usable;
   repair/complete the reviewed workflow or supported bootstrap and repeat its
   readback. Do not hand-edit protected helper, installed configuration or
   operation records. A rollback is a separately authorized operator action;
   this runbook requires no speculative rollback command. If installation may
   have started, inspect the original record/log and use its original recovery
   path. An N0 target cannot be silently upgraded to satisfy N1 recovery.
6. **Dispatch only the separately authorized first Apply.** Verify its exact
   selected/installed pair and sole receipt with authoritative attempt evidence,
   service intent, CLI/App Servers, Broker/App access, pool readiness, paired
   refresh and receiver reconciliation. Inspect before Recover on interruption.
   Retire obsolete permissions/integrations only after dependencies settle and
   verify the surviving maintenance route. Restore normal dispatch after those
   checks. Future compatible updates return to Apply first, proposals afterward.
