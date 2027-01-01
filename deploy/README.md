# Native Relay infrastructure

Relay installs Codex CLI, the independent Writer and Reviewer GitHub Apps through
the Native Broker, optional Standard App Server and owner App Server proxy,
and the configured shared General Runner pool. No dedicated Production Runner is required. New work uses
Native conversations, independent source review and Git worktrees. This major
version withdraws Controller execution and the Rust Reviewer MCP service.
[Withdrawal and rollout obligations](../docs/legacy-retirement.md) apply before
removing an existing installation's legacy endpoints.

## Installation and maintenance

Use a clean checkout of the exact reviewed product commit and an owner-held
configuration matching [example.json](example.json). The target is Debian 12.
The local transport requires root; SSH retains the configured owner identity and
host fingerprint checks. Python 3.11, Ansible, Node 22 and Git are installer
prerequisites. Target package acquisition verifies signed Debian metadata and
package hashes before changing running services. The installer uses the pinned
official Codex standalone distribution and the Actions Runner distribution.
Rust and Cargo are absent from the Native installation and checks.

```sh
python3 deploy/relay-deploy.py --config /owner/relay.json --phase validate
python3 deploy/relay-deploy.py --config /owner/relay.json --phase install
python3 deploy/relay-deploy.py --config /owner/relay.json --phase inventory
python3 deploy/relay-deploy.py --config /owner/relay.json --phase post-check
```

`install` converges a fresh or existing installation to the selected source and
configuration. `apply` converges the same installed product revision; use
`upgrade --authorize-upgrade` or `install` to change it. `bootstrap
--authorize-bootstrap` uses the same Native installation composition. Set
`--connection local` for an explicitly authorized local target. Installation
source selection and target authority remain separate: cloning or generating a
candidate does not authorize applying it to a shared installation.

The existing host deployment lock and physical pool lock serialize mutations.
The installer stages the complete protected Git tree, qualifies the actual
runner-group policy, inspects owning App Servers for active threads, queued
inputs and running goals, then records original service intent and drains the
physical pool. It preserves registrations, capacity and running owner transport.
The final readback checks exact source identity, actual official CLI package,
Broker installation and live managed App Server inputs when active before
restoring runner eligibility. No synthetic admission or Task execution record is
created. An inactive prepared Standard service stays inactive until its owner's
independent authentication and activation.

New installations create no dedicated Production Runner account, package,
registration, unit, local-Apply helper or exclusive sudoers rule. New Native
manifests contain `nativeServices: {}`. Optional legacy `environment.runner`
input and old `nativeServices.productionRunner` manifests remain readable;
they do not request new runner creation or activation. Inventory reports legacy
resources as absent, retained-active, retained-inactive, partially-retired or
unproven. It never completes retirement or repairs them.

Existing resources and frozen original recovery evidence are left in place.
They require the [staged operator transition](../docs/dedicated-runner-retirement.md)
before removing rights, registrations or reducing real capacity. General
capacity 1–32 remains supported; a single member has the explicit limits in
that runbook. The independent owner lifecycle installs its own protected
acquisition/staging and narrow General authorization without a Production unit.

## Recovery and original operations

An interrupted mutation retains `/var/lib/<namespace>-production-operation.json`
with its original UUID, target product SHA, configuration SHA256, previous
revision, configuration and service activity. Recovery cannot replace these with
a new desired pair or a new operation. Inspect the original protected deployment
log and record before choosing recovery. Unknown or historical records are
preserved and block a new Native operation; settle them through their original
accepted release and authority.

```sh
python3 deploy/relay-deploy.py --config /owner/original-relay.json --phase install \
  --authorize-install-recovery --install-recovery-operation ORIGINAL_UUID \
  --install-recovery-target ORIGINAL_FULL_PRODUCT_SHA
```

Use the exact original product source and raw desired configuration. Recovery
repeats source staging, package and pool qualification and the interrupted
composition, preserving original service intent. The record is removed only
after the complete installation and surviving runtime are verified. A failed
backend or unknown transport result never means that its target effects were
rolled back. Protected logs retain bounded original causal details; public
output contains fixed failure predicates and safe evidence references.
The fixed owner helper selects the protected staged Native recovery code even
when `current` still points to the original product, retaining a separate
original-installed-source binding for Git and non-Git recovery. Fresh owner,
configuration and workflow authority are checked independently of the frozen
operation. Advancing product `main` under unchanged main-selector intent keeps
the original target and pair; changed configuration or protected evidence stops
that continuation.

New operations durably capture the exact raw desired configuration, original
resolution receipt and deployment metadata in the root-owned 0600 sibling
`/var/lib/<namespace>-production-operation.json.inputs.json` before the existing
v2 record is committed. This is one installation's input snapshot, not an
execution ledger. It distinguishes a same-product-SHA configuration change
from the still-installed previous configuration. Recovery never rewrites those
original inputs; matching completion removes them. A fully validated input
with no record is pre-mutation/completed residue and can be reclaimed under the
existing mutex for a fresh UUID. Unsafe, malformed or foreign input holds;
legacy records can use their protected release snapshot only when its raw
hash matches. Missing original provenance is never reconstructed.
The fixed owner lifecycle stores its Native logs in the separate root-only
`/var/lib/<namespace>/owner-lifecycle-logs` directory within the protected
installation state. This avoids other namespaces' log roots. The historical service-owned
`/var/log/<namespace>` is retained during staging and becomes root-only after
the original runtime is contained; its existing log files are preserved.

### Recovering a same-run General pool in a fresh workflow

Select a qualified compatible helper/target pair for root preparation. The
current no-dedicated helper supports current no-dedicated retained targets;
legacy-owned Production targets/records refuse before pool/backend effects with
`RESERVATION_RECOVERY_LEGACY_PRODUCTION_REQUIRES_FROZEN_HELPER`. Use the exact
qualified frozen helper and original target for that operation. A Native label
or a newer helper SHA is not cross-version compatibility, and an old helper is
not promised to understand a new target. Original UUID/raw inputs/fence remain
unchanged by the refusal. Git and non-Git owner-lifecycle Recover acquire and
execute the original target in a separate process; that distinct safe route is
not the in-process preparation adapter.

Before pool maintenance starts, a fresh authorized `recover` workflow reserves
its primary and every configured peer in that new run/attempt. It continues the
existing deployment UUID, target and raw configuration, using fresh job/process
proof. It does not reuse an earlier run's reservation proof.

This also supplies the conservative recovery path for an interrupted ordinary
Apply that never withdrew the pool. Recover keeps the original UUID, target and
raw input snapshot; its exceptional full path may temporarily reserve the pool.
It does not reinterpret an administrative Repair or clear `RUNTIME_PREPARED`.

After reservation-backed maintenance has withdrawn routing labels, a fresh
workflow cannot schedule its primary or holders yet. Inspect the original
operation and confirm its original GitHub jobs have ended. Use the existing
host-administrator route from a root session **outside every General Runner**.
Do not run pool recovery inside a runner or rebind its saved proof to a new PID.

The root-only installer preparation below repairs the original runtime while
the pool remains fenced. It requires the existing install-recovery authority
and exact original operation/pair. `HELPER_SHA` identifies separately acquired,
reviewed maintenance code from the supported owner bootstrap; `CURRENT_SHA` is
the actual installed revision, and `TARGET_SHA` is the unchanged operation target.
They may differ. The protected target snapshot identifies the installation;
its immutable operation-input snapshot supplies desired bytes when the installed
same-SHA snapshot still contains the previous configuration. Do not edit either:

```sh
python3 /var/lib/NAMESPACE/owner-lifecycle-controllers/HELPER_SHA/deploy/relay-deploy.py \
  --phase prepare-reservation-recovery --connection local \
  --config /opt/NAMESPACE/releases/TARGET_SHA/deployment-config.json \
  --expected-installed-head CURRENT_SHA --resolved-revision TARGET_SHA \
  --authorize-install-recovery --install-recovery-operation ORIGINAL_UUID \
  --install-recovery-target TARGET_SHA
```

This explicit installer operation validates the protected original record,
source/configuration, current previous-or-target revision and original pool
intent under the existing host/pool locks. It refuses live old holder processes,
foreign/busy runners and invocation from a General Runner. It briefly freezes
each listener for a bounded read of its complete cgroup tree, refusing any
Worker, unknown child, changed or incomplete observation, and thaws it on exit. Released old proof
is settlement evidence, never authority or a fresh reservation. It preserves
registrations/listeners, completes label fencing, observes original legacy and
Native inactivity, and converges the **original target** under that fence.
Backend pool reconciliation cannot restore eligibility during maintenance.

Only after actual Native activation and runtime verification does the existing
pool recovery restore saved labels and reconnect an idle listener. The result
is `RELAY_RESERVATION_RECOVERY=RUNTIME_PREPARED` with `deployment=pending`;
it is not a completed Apply. The original deployment record remains byte-identical.
If runtime/identity/idle verification fails, the pool stays fenced and that same
operation remains pending; inspect its protected log and continue the bounded
root recovery. There is no generic Ansible or skip-verification escape route.

A same-SHA interruption can occur between the source-owned configuration write
and the following manifest write. The explicit preparation reader accepts only
that known pair: exact desired leaf from the original protected input plus the
previous manifest bound to `previousConfig`, the same product tree/namespace and
original UUID. It uses the previous context only for inactivity observation.
Ordinary inventory, owner anchors and final runtime verification stay strict;
unknown bytes, foreign manifests or missing provenance still hold. The original
target backend completes the interrupted publication before eligibility returns.

The helper need not have been acquired before that interruption. If the normal
owner bootstrap's strict installed anchor cannot read the known partial pair,
the same root administrator can acquire a fresh reviewed source checkout in a
root-only directory through the ordinary source acquisition route, then invoke
the preparation phase above. Use the approved **full** helper SHA, independently
of the immutable operation target; do not edit the installed record or files:

```sh
umask 077
recovery_dir=$(mktemp -d /root/relay-native-recovery.XXXXXXXX)
export GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null GIT_TERMINAL_PROMPT=0
git -c core.hooksPath=/dev/null -c core.fsmonitor=false clone --template= \
  --no-checkout --no-hardlinks https://github.com/jresearchsoftware/codex-relay.git \
  "$recovery_dir/source"
git -c core.hooksPath=/dev/null -c core.fsmonitor=false -C "$recovery_dir/source" \
  fetch --no-tags origin APPROVED_HELPER_FULL_SHA
git -c core.hooksPath=/dev/null -c core.fsmonitor=false -C "$recovery_dir/source" \
  checkout --detach APPROVED_HELPER_FULL_SHA
test "$(git -C "$recovery_dir/source" rev-parse HEAD)" = APPROVED_HELPER_FULL_SHA
```

Substitute that checkout's `deploy/relay-deploy.py` for the helper path in the
preparation command. Fresh Git administration belongs to root and contains no
borrowed worktree metadata or hooks. Before privileged source validation the
entrypoint checks all helper/Git parents, ownership, ordinary inode types and
write permissions; it then checks clean tracked bytes and the source identity.
No General Runner can select this root-only phase through its sudo interface.

Then dispatch the ordinary fresh `recover` workflow. Its new primary/peer
reservation proof permits continuation of the same original operation. Only
successful installation, real runtime verification and complete pool resumption
allow deployment completion/removal of the original record. The pool-only
`/opt/<namespace>/relay-managed-pool <installed-sha> --recover-reservation <uuid>`
remains an eligibility-restoration command; it does not implicitly perform a
product Apply or repair an unhealthy pre-current runtime.

## Preflight and an unfinishable target

The installer prepares the exact source, configuration and available dependencies
before it quiesces the old installation or withdraws runner eligibility. The
existing host and physical-pool locks cover preparation and mutation. Protected
release/cache staging can remain after an early refusal; active helper,
configuration, unit and `current` selection changes have not started in that
invocation. A previous interrupted operation can already have partial effects;
an early refusal does not establish that the earlier installation is healthy.

| Boundary | Checks and effects |
| --- | --- |
| Input and inventory | Validate the selected source/configuration, trusted transport, current release, protected paths, unit ownership and any original pending UUID/pair. A competing or unknown operation holds. |
| Package and release preparation | Verify signed Debian package acquisition; stage the sealed Git tree and private desired snapshot. Qualify an existing CLI package or acquire and verify the pinned official package into protected cache. Acquire/check a missing runner bootstrap archive at the namespace-specific path the role consumes. Active runtime/configuration is untouched. |
| Preflight | Check credential metadata without disclosing values, Broker ownership/adoption through its read-only check, original Native/legacy inactivity and unresolved work, pool ownership, workflow/group access and original recovery evidence. Existing installations also run the normal Apply roles in Ansible check-mode. Fresh installations use syntax validation plus the explicit owner preflights, without pretending that planned users/directories/helpers already exist. |
| Prepare and drain | Recheck dynamic original work, service activity and operation binding under the locks. Persist exact inputs and original service intent, then quiesce/drain the frozen legacy interface and physical pool. This is the first active-installation boundary. |
| Apply and selection | Consume prepared artifacts, converge active runtime/helpers/configuration/units and select `current`. A partial failure retains the protected operation and inputs. A pointer alone is no completion proof. |
| Activation and completion | Verify the actual installed pair, CLI, Broker, configured App Servers and preserved service intent; restore and verify the pool. Activation, external access after restart and runner reconnection are runtime facts, not promises made by the earlier preview. |

Preflight reuses the owning checks; it does not reserve future GitHub or network
availability. Inspect the failed stage, selected and last observed installed
identities and original protected log. Correct a refused prerequisite while
preserving the old installation. After possible active effects, continue the
original Recover only with its original exact UUID/product/raw configuration.
`RUNTIME_PREPARED;deployment=pending` keeps its existing meaning. An intrinsically
broken target needs the separate explicitly authorized Repair below.

Signed APT acquisition also covers the normal Ansible apt module's implicit
`python3-apt` binding. The later role preview leaves package management to that
owning preflight, so it remains read-only on a fresh Debian host lacking the
binding; actual Apply retains normal automatic apt setup. No extra manual
`python3-apt` installation step is required by this preview.
Package pins are interpreted by the controller's existing YAML dependency and
passed as public JSON values; the target's fixed system Python needs no PyYAML.
Artifact acquisition uses the owning Ansible-compatible HTTP agent, not a new
target curl prerequisite. The official installer supports curl or wget. When
both are absent on a genuine fresh host, CLI materialization explicitly remains
pending normal base-package setup; normal Apply installs curl before its existing
official CLI installation. No preverified CLI payload is claimed in that case.
An existing installation's unavailable required acquisition tool is an actionable
early prerequisite refusal, with its old runtime retained.

### Explicit administrative Repair

Repair is a root/local operation from a clean, protected standalone checkout of
the **exact accepted corrected product**. Use the root source-acquisition route
above; a model-writable worktree or its linked Git metadata is unsuitable. Repair
requires explicit owner authorization for the failed UUID and exact corrected
product/raw configuration digest. Root access alone is no work authorization.
Accepted-main/ancestor verification is separate from checkout integrity. No
General Runner, new runner reservation, delegated sudo route or workflow dispatch
is needed; actual GitHub access for accepted source, Apps and pool proof remains
an external prerequisite.

```sh
python3 /root/accepted-correction/deploy/relay-deploy.py \
  --phase repair --connection local --authorize-repair \
  --config /root/corrected-relay.json \
  --repair-failed-operation FAILED_OPERATION_UUID \
  --repair-target ACCEPTED_CORRECTED_FULL_PRODUCT_SHA \
  --repair-config-sha256 EXACT_RAW_CORRECTED_CONFIG_SHA256 \
  --expected-installed-head ACTUAL_CURRENT_FULL_PRODUCT_SHA
```

The corrected file is root-owned 0600 under protected parents. For Git-selected
configuration, use its reviewed clean private checkout or the existing protected
`--git-config-receipt`; retain the exact configuration commit/blob/raw provenance.
Product, configuration or both may be corrected. Identity, installation/target,
credential/access and physical-pool ownership must remain compatible. A correction
that changes those resources refuses with the named boundary for a separately
authorized migration; it never silently broadens existing access.

After preflight, one atomic schema-3 deployment record starts a **new correction
UUID**. It embeds the failed record/input bytes and exact corrected inputs,
inherits the original `previousRevision`, `previousConfig` and `previousActive`,
and links the original pool/legacy settlement UUID. The failed input inode stays
untouched. This is retained installation evidence, not another execution ledger.
The failed UUID is never reported as successful. Original historical quiesce and
pool fences keep their UUID; only the new correction owns installation completion.

Before pool effects, Repair excludes a live old owner/holder, foreign work,
changed registrations, conflicting labels and ambiguous service/cgroup state.
A stopped/offline General listener is permissible only with positive stopped
process evidence and exact idle remote registration; an active listener needs
the existing complete frozen-cgroup idle proof. The original saved-active intent
controls later restarts. Runtime and **both enabled Apps** must pass their owning
verification before eligibility returns: actual installed Writer and Reviewer
clients perform read-only access for their configured repositories, including
Broker token issuance, permission checks and successful retirement. A deliberately
disabled Broker makes no functional App-access claim. Final exact installed/raw
configuration, App Server and runner proof precedes terminal success.
For an original old manifest that owns Production, its original service/registration
intent and readiness remain part of that frozen operation. Current manifests
own no Production service: Repair neither registers nor restarts a dedicated
runner and cannot migrate ownership, identities, access or topology. Archive-only
readback still verifies the owning Standard, proxy and General pool intent.
An already configured owner proxy preserves its observed active/enabled intent;
first provision retains the normal enabled/active setup behavior. When that
managed proxy was deliberately stopped, root maintenance observes its exact
existing owner-daemon upstream with the configured home. This verifies owner-daemon
health and preserved proxy state, without claiming that the stopped proxy is available.
An active or foreign endpoint keeps its configured transport and cannot fall back.

A genuinely absent General pool retains an exact first-provision disposition
inside the linked correction before any creation. Existing ownership checks,
local/remote registration absence and positively stopped processes must all
agree; a missing state file alone grants nothing. Only those proven new members
use the configured capacity's normal active intent. Registered intentionally
inactive members retain their original intent. If interrupted after pool creation,
the same correction can resume the owning reconciliation only with the exact
installed pair, a complete zero-change Apply preview and runtime/App proof.
It does not rerun backend Apply around newly created live listeners. Resource or
target drift, or unknown post-creation origin, requires inspection and preserves
the pending evidence instead of guessing that provisioning was complete.

`RELAY_REPAIR_PENDING` identifies the new correction UUID, failed UUID and exact
pair. After interruption, inspect it and repeat the same authorized command with
the actual current revision. The correction UUID/pair remains unchanged. Ordinary
Recover refuses a pending Repair. Reusing the original failed UUID with a
different correction also refuses; do not edit the manifest, journal or snapshot.
A further correction needs explicit authority naming the actually failed pending
correction, preserving the full failed chain and original service/pool intent.
This retained linkage does not promise arbitrary changed-target continuation
after first pool creation. That path requires the exact current converged pair;
changed targets or resource drift hold for owner inspection and qualification
through the owning resource boundary. Do not edit the journal to bypass it.

Completion durably archives the linked record at
`/var/lib/<namespace>-production-operation.json.repair-<correction-uuid>.json`
before clearing pending and its old input snapshot. If interrupted after the
archive write, reverify the still-pending exact correction before completion.
If the terminal result was lost after pending cleared, add
`--repair-operation EXACT_CORRECTION_UUID` to the same exact authorized command.
This performs installed/runtime/App/pool readback from the archive and refuses
competing pending work or drift; it does not start another Apply.

### Repair evidence and restoration limits

Repair reuses the terminal `RELAY_OWNER_LIFECYCLE_RESULT=` channel with the distinct
`native-administrative-repair-result` schema, `action: repair` and
`transport: owner-local`. The [public-safe example](tests/fixtures/native-administrative-repair-result-v1.json)
binds the failed/correction UUIDs, selected/installed product and exact raw
configuration digest. It contains no invented GitHub run or attempt. It is
**not** the [Apply/Recover receipt-v1 contract](apply-compatibility.md#terminal-success-receipt)
and cannot authorize ordinary workflow reconciliation/proposals. The accepted
Git consumer rejects it for both Apply and Recover, including when mixed with
other terminal evidence. Deployment owns any future administrative receiver.

A return to a proven previous working configuration on a Repair-capable product
can use this same explicit correction path, but must pass every affected
resource, compatibility, runtime and access check. There is no universal rollback,
pointer-only restoration, blind reinstall, record reset or manual manifest edit.
In particular, an old release pointer cannot prove restoration after legacy
withdrawal, changed external registrations or unknown resource/schema changes.
Preserve evidence and block an unproven restoration; use the actual supported
administrative recovery or a separately authorized migration.

Before the first Native-only PROD Apply,
[Deployment #77](https://github.com/jresearchsoftware/codex-relay-deployment/issues/77) must have the independently
accepted/integrated #119 and #262 product results, their isolated qualification,
the actual reviewed caller/helper/receiver, verified source/configuration and
both real App installations/access, runner/workflow readiness, original-operation
settlement and a usable administrator Repair route. Receiver preparation may run
in parallel. Private workflows, permissions, helper bootstrap, first Apply and
all live Repair effects retain their separate owners and explicit authority.

## Direct historical upgrade

The supported direct baseline is Apply 61.1 product
`e75fe9a1bee20cdac82d573949ad0d89afbb4c42`, with its separate Native Broker.
No intermediate product release is required by this composition. For Git-driven
maintenance, follow the [caller/helper compatibility matrix, receipt contract and
first-transition runbook](apply-compatibility.md) before dispatching the migration.
The first v4 to Native transition requires a coordinated reviewed workflow and
fixed-helper bootstrap. A new product SHA or cosmetic template change alone
does not: ordinary compatible updates Apply first and reconcile proposals afterward.
Refresh the fixed owner lifecycle helper from the newly accepted Native source
only inside the separately authorized transition window:

```sh
python3 deploy/relay-deploy.py --config /owner/relay.json --connection local \
  --phase owner-lifecycle-bootstrap --authorize-owner-lifecycle-bootstrap
```

This supported bootstrap preserves the original installed-source binding while
selecting the accepted Native lifecycle for Git Apply/recover. Already-running
historical Apply callers must settle before endpoint withdrawal. The new
installer uses the original protected release only to inspect and drain its
actual outstanding obligations and Reviewer requests; it does not offer fresh
legacy execution. An old open PR alone is not an active attempt.

The old full release tree, deployment snapshot, credentials and historical
operation/publication evidence remain available for identified settlement. The
root-only `/var/lib/<namespace>/retired-runtime/<original-product-SHA>` archive
preserves the original settings and unit bytes with their hashes and metadata.
The original SQLite database, WAL and credential paths remain in place.

Original Reviewer pause and `wait --scope all` contain in-process requests; they
do not prove that every external publication completed. Original successful
publications may retain `RESERVED` database rows, so those rows alone do not hold
an otherwise idle migration. Reconcile known unfinished assignments or uncertain
caller results under their original source, payloads and receipts. Keep their
actual recovery capability or hold endpoint withdrawal until they settle.
For an original SERIAL compatibility receipt, the frozen parser retains its
canonical configuration, adjacent receipts, source seals and original/pool
stores. A child-private read-only view supplies the exact original consumer
bytes at the canonical path; the parent configuration and original operation
stay unchanged. The original parser still rejects foreign or changed evidence.
If that protected context or the existing mount capability cannot be proved,
only the affected installation stops before withdrawal for original settlement.
Receipt history alone is not evidence that an operation remains unfinished.
Namespaced legacy units and helpers are withdrawn after drain and Native proof.
Only a source-matching Relay nginx fragment is removed. Docker withdrawal also
accepts the exact [bundled historical template](legacy-templates/README.md) from
`c0e0b5c`, including when the original release contains the later template; system
nginx still requires its original release's shape. Both use the same conservative
full-template placeholder comparison and namespace/file checks. Unknown shapes
refuse before removal. Removal is followed by real nginx validation and reload;
on failure its bytes and metadata are restored. Shared nginx/Docker,
foreign fragments, TLS certificates and other installations remain owned by
their existing operators. Native does not provision an MCP ingress.

## Apps, CLI and access

Writer and Reviewer remain separate GitHub Apps and credential boundaries.
Writer paths are fixed to `/etc/<namespace>/writer-credentials/github-app.env`
and `github-app-private-key.pem`. Reviewer credentials keep their separate
non-login identity. Explicit configuration may provision keys from existing
owner-held files; values are never workflow inputs or publication evidence.
Broker installation, per-user access, adoption, revocation and cleanup follow
[the Native Broker contract](native-github/README.md).

The fixed root-only `/opt/<namespace>/relay-native-maintenance verify` reads
actual source/package/Broker/service evidence; `idle` reads actual owning App
Server activity. These are maintenance observations, not work admission.
`/opt/<namespace>/relay-codex-smoke --check-runtime` verifies the installed CLI;
`--owner-smoke` runs one fixed prompt with the separate CLI identity and its
existing protected access token. It accepts a successful CLI turn containing
only the fixed expected message, retaining no Task/Outcome transport.

The dedicated `runner-register`/`runner-enable` phases and
`relay-production-local-apply` distribution are retired. General members use the
existing physical pool reconciler, group policy and independent registration
credentials. Paired Project Root refresh retains the owning Standard and
Privileged servers' separate paths and recovery through the protected owner
helper. App Server connection code lives in [app-server-connection.mjs](app-server-connection.mjs).
The [retirement runbook](../docs/dedicated-runner-retirement.md) explains old
caller compatibility and the independently available administrative path.

## Workflow projection and pinned runtime

Projection produces reviewable workflow changes from one exact clean product
source and frozen raw configuration. It does not publish workflows, edit runner
ACLs or install the product.

```sh
python3 deploy/relay-deploy.py --config /owner/relay.json --phase workflow-project \
  --authorize-workflow-projection --consumer-root /work/consumer
python3 deploy/relay-deploy.py --config /owner/relay.json --phase workflow-verify \
  --consumer-root /work/consumer
python3 deploy/relay-deploy.py --config /owner/relay.json --phase workflow-deployment-project \
  --authorize-workflow-projection --projection-output /work/deployment-review
```

The JSON receipt binds repository, product SHA, raw configuration SHA256 and,
for consumers, their starting Git head. Existing managed bytes must match their
manifest before projection. Native workflows expose Apply, recover and diagnose;
explicitly opted-in paired refresh has its dedicated push workflow on a separate
refresh-only identity/group. See [isolated refresh installation and ACL modes](project-root-refresh.md).
Lifecycle Preflight/Apply require no consumer refresh file or integration PR;
the privileged group can stay restricted to the Deployment lifecycle ref alone.
Retired routing/recovery files
are removed only after verifying their previously managed bytes. Publish and
review that migration and reconcile selected-workflow ACLs before withdrawing
shared legacy services. Preserve other consumers until their own transition.

### Ordinary Apply and separate Runner maintenance

The current Git projection schedules ordinary Apply on the primary General
member, without peer holder jobs. The fixed helper and selected target must
advertise `native-available-apply-v1`. Its
`git-available-v1:apply:<installed>:<config>:<run>:<attempt>` invocation keeps the
same verified 17-field receipt-v1 contract. An older wrapper or target refuses
this optional invocation before installation. Upgrade the helper through the
separately authorized compatible path before publishing this caller; no byte
equality with the target workflow is required. Existing `git-result-v1` callers
and original Recover reservations retain their supported behavior.

Ordinary Apply holds the namespace deployment lock, physical pool deployment
lock and the existing pool mutex through mutable readback, activation and final
verification. It proves unchanged package/unit/registration/capacity resources,
remote group/labels and live listeners, and refuses an outstanding maintenance
fence. The primary job is bound to the actual run/attempt and local transport;
unrelated peer jobs remain eligible and running. New automatic refresh jobs use
their separately provisioned refresh-only runner; legacy General refresh access
remains only for its original recovery obligations. Direct pool writers retain
their existing pool mutex.

Accepted Preflight compares verified installed and selected source/configuration
and checks current health. It selects affected roles; unknown shared inputs
retain the complete installation path, including Runner maintenance through the
administrator route. They cannot silently skip an indirect General member-template dependency. A changed Native consumer project setting is
published by that configuration's own task. An identical or provenance-only
change republishes the exact raw snapshot, locator and current operation's
receipt without reconfiguring unrelated services. Matching PIDs or earlier
receipts are insufficient. Unaffected Native work may continue; changing an
endpoint/runtime still requires its owning inactivity checks. Mutable selection
and health are checked again before the operation's durable effect boundary.

The existing artifact manifest records a retained Broker component revision
when its code and effective configuration remain unchanged. Product provenance
still advances to the selected SHA. The owning Broker verifier compares every
retained runtime byte and its live loaded-source/configuration/access binding
against the selected product; this is not a claim that the old process loaded
different bytes. Changed Broker code uses its normal drain/reconcile path.

If package, unit, registration, identity, capacity or another Runner resource
requires work, ordinary Apply refuses with
`ORDINARY_RUNNER_MAINTENANCE_REQUIRED_USE_ADMIN_INSTALL` or a specific unchanged
resource predicate while the installation remains usable. Use the existing
host-administrator `--phase install` route **without `--ordinary-apply`**, from
outside every affected General Runner, with the exact accepted product/raw
configuration and its required Git receipt. That separate maintenance path owns
the original pause/drain/reconcile/restart/resume primitives and service intent.
It remains available while the servicing runner cannot accept a job. This is
routine Runner maintenance; an unfinishable target still needs separately
authorized linked Repair. Capacity/topology changes remain their own owner
decision; source acceptance alone neither reduces an installed pool nor proves actual
GitHub queue/dispatch behavior for a single-member topology. See the
[single-member limits](../docs/dedicated-runner-retirement.md#single-general-runner-limits).

For an authorized local administrator, `--ordinary-apply` selects the same
unchanged-pool proof from the public installer. The workflow token and hidden
attempt argument are supplied only by the fixed helper. Source-only timing
records share a per-invocation correlation UUID, not deployment authority; their
phases and overlapping Ansible role/task intervals must not be added together.

The fixed owner helper accepts
`git-result-v1:apply:<installed>:<config>:<run>:<attempt>` and the corresponding
`git-result-v1:recover` using a transient authorized workflow token on stdin.
The prefix explicitly selects the [structured terminal result ABI](apply-compatibility.md#terminal-success-receipt).
Legacy `git:` calls and receipt-v1 calls to older wrappers refuse before helper
execution. An older Native v5 label alone does not establish this ABI.
Optional available-pool caller adoption also requires Deployment's separately
reviewed receiving/reconciliation support: an N1 recognizer may reject its new
invocation expression before reading the unchanged receipt. Keep the separately
selected N1 caller/helper until that adoption is qualified; see the
[compatibility prerequisites](apply-compatibility.md#compatibility-matrix).
The non-Git installed interface accepts `apply:<installed>:<consumer-head>` and
`recover:<installed>:<consumer-head>`. `diagnose:<installed>` returns bounded
Native installation identity. The old stop/resume commands controlled Controller
admission and are withdrawn; they did not pause Native assignments.

## Qualification

Follow [CONTRIBUTING](../CONTRIBUTING.md#local-validation) for the full candidate
checks. `scripts/test-deployment.py` runs every surviving deployment test under
an ordinary UID. On an owned disposable Linux TEST, run it with `--disposable
--case-report /private/cases.json`; the complete invocation requires all
collected cases to run and pass. It requires executable private `/run` scratch,
namespace support and signed APT fixture tools. Docker is needed by the
separate container-based installed qualifiers, which require an explicitly
owned disposable container. Docker and Reviewer ELF/Cargo inputs are not
prerequisites of the surviving pytest inventory.

The exact candidate must additionally exercise fresh install, direct historical
upgrade plus separate Broker, repeated Apply and interrupted original-operation
recovery. Capture image/container/source/config identities, service and source
readbacks and cleanup. Official CLI/App Server protocol checks and installed
Unix boundaries remain required. External GitHub permission/registration or
model providers may use explicitly identified isolated fixtures; distinguish
those modeled responses and distributions from real Ansible, systemd,
filesystem, CLI and App Server effects. A component fixture does not establish a
live organization's App permissions or a production rollout. Compare the
surviving test inventory and timing with the accepted CI baseline without an
arbitrary performance target. Source approval, deployment, workflow/ACL rollout
and old-obligation settlement remain separate obligations.

### Optional complete Privileged qualification supervisor

`scripts/run-privileged-qualification.py` runs three fixed, complete scopes in
three fresh disposable systemd containers: the ordinary source command union
from CONTRIBUTING (including one full `test-deployment.py --disposable`
invocation), `qualify_dedicated_retirement.py --action single`, and
`qualify_native_available_interruptions.py --action upgrade`. It preserves the
installed drivers' fresh-install, repeated-Apply, interruption/recovery and
historical-upgrade assertions. Official CLI/App Server execution and negative
Unix access probes still need their separate applicable qualifiers, such as the
exact-head Public CI CLI and installed-runtime jobs. This supervisor does not
replace that proof or any ordinary CI command.

The optional `overlap` mode runs installed-single alongside source, then starts
historical-upgrade after source finishes. The two installed scopes always have
different filesystems, processes, systemd managers and network namespaces; their
fixed installation names cannot share a container. At most two scopes execute
concurrently. `serial` uses the same containers, commands, import, export and
cleanup in sequence. Neither mode changes pytest selection, worker settings,
process deadlines or suite assertions.

The caller must hold the existing [TEST claim](../docs/test-environment-lock.md)
and supply a trusted, immutable prerequisite image with Debian/systemd, the
[qualified source tools](../CONTRIBUTING.md#local-validation), PowerShell and the
installed drivers' prerequisites. The image must have no `/qualified` checkout;
the supervisor imports the clean committed source and its reachable history
there from a private Git bundle. Image provisioning is separate from measurement.
Run on an authorized Linux Docker host with sufficient spare CPU, RAM and
disk. There are no host source/socket mounts, published ports or host PID/network
namespaces. Source has no network; installed containers have private bridge
networking for official downloads and their declared local models. Privileged
containers execute trusted TEST code; they do not sandbox hostile root code.

For a comparable measurement, freeze one full source head, image ID, base and
resource settings, then run both modes into different new private directories:

```sh
python3 scripts/run-privileged-qualification.py --disposable-test \
  --image "$QUALIFICATION_IMAGE" --base "$QUALIFICATION_BASE" \
  --cpus 3 --memory 8g --mode serial --output /private/qualification-serial
python3 scripts/run-privileged-qualification.py --disposable-test \
  --image "$QUALIFICATION_IMAGE" --base "$QUALIFICATION_BASE" \
  --cpus 3 --memory 8g --mode overlap --output /private/qualification-overlap
```

`QUALIFICATION_IMAGE` is the frozen image ID and `QUALIFICATION_BASE` the exact
accepted comparison-base SHA. The example resource limits are optional; choose
generous identical per-container bounds for both runs without changing host
settings. Fresh containers isolate writable caches; shared image/kernel caches,
external downloads and host load still vary and must be disclosed. The measured
`elapsed_seconds` spans setup/import through primary-artifact export and verified
container removal, using a monotonic clock. It is not the sum of overlapping
scope durations. The result also records phase times, complete command exits,
source/image/tool bindings, host load, per-container limits and cgroup metrics.

Success requires all three complete scopes, fresh source-bound primary reports,
successful export and confirmed cleanup. Nonzero children, cancellation, missing
or mismatched reports and cleanup failures return nonzero with partial evidence.
Cancellation first stops owned containers and reaps their clients, then exports
available diagnostics and removes those exact containers. Lost create responses
are reconciled using the unique name and run label; uncertainty is retained in
the result rather than treated as absence. Diagnostic export includes the fixed
drivers' nested installer/owner logs, checkpoints, pending operation/raw inputs
and upgrade archive/Broker metadata, even before a final report exists. Missing
optional paths are recorded as absent. A copy error gets one bounded retry; if
it persists, the affected owned container is retained for evidence recovery and
the result fails. Fixture keys, distributions and source clones are not exported.
The child keeps ordinary command creation permissions while evidence directories
are explicitly private. Keep the TEST claim if cleanup is
unconfirmed, and release only after verifying owned-resource cleanup and the
usability of the shared contour. The supervisor does not claim or release TEST.
