# Git-managed installation and Apply

The ordinary public entrypoint is `deploy/relay-deploy.py --phase install`.
It selects the supported installation strategy from observed host state and
performs its internal phases under the existing deployment locks. Expert
`inventory`, `bootstrap`, `upgrade`, `reinstall`, `post-check`, credential,
registration and diagnostic primitives remain available through the
[deployment contract](../deploy/README.md).

From a clean, explicitly selected accepted product checkout:

```sh
python3 deploy/relay-deploy.py --phase install \
  --resolved-revision <exact-product-SHA> \
  --config /path/to/owner/relay.json \
  --consumer-root /path/to/consumer
```

Other consumers may retain their supported owner-file/checkout configuration.
This owner's private deployment repository is not a prerequisite for every Relay
installation. Required credentials and external access must already be supplied
within the operation's authority; the command does not acquire new privileges.

## Private owner lifecycle

For self-dogfood PROD, reviewed private Git is the sole source of desired
configuration. The selected configuration uses:

```json
"localApply": {
  "source": "git",
  "repository": "jresearchsoftware/codex-relay-deployment",
  "configPath": "prod/relay.json"
}
```

The private repository contains that nonsecret configuration and one generated
`manual-main-production-deploy.yml`, offering owner-triggered `apply`, `stop`
and `resume`, plus the explicit bounded `recover` action described below.
Neither product nor configuration merge deploys automatically.
`GITHUB_SHA` identifies the reviewed private configuration commit. Product source
is resolved independently from the configured public repository: omitted/main
selects its frozen accepted main; an exact SHA must be proven on that accepted
lineage. PR refs and arbitrary workflow source/revision inputs are excluded.
An exact development candidate is permitted only through the separately
provisioned protected isolated-TEST qualification binding, not a workflow input.

The workflow passes its ephemeral repository-scoped token through the fixed
sudo helper's standard input. Its native permissions are `contents: read` and
`actions: read`, needed to retrieve the private config and attest the actual
owner `workflow_dispatch` run. The privileged child receives no token in argv
or its environment. Public product acquisition is anonymous. There is no new
static private-config credential or access granted to candidate CI/workers.
The coordinator verifies private repository identity/visibility, main, workflow
path, run/head identity and original/triggering owner before using the bytes.
If the consumer repository is private, its configured Writer App supplies a
separate short-lived token scoped to that one repository with read permissions.
The protected key stays within the installation namespace; the token is revoked
after acquisition. The private configuration token is not reused for this read.

Both exact commits, the config blob/content hash and dispatch provenance are
frozen together. A code-only, config-only or combined change uses the same
Apply. `consumer.defaultProfile` and Reviewer target changes are ordinary Git
intent; old installed values are not retained merely because they differ.
Manual host config edits are overwritten by the next Apply. The protected
deployment snapshot and `gitConfigReceipt` in the artifact manifest attest the
result and support diagnosis/recovery; they never select desired values.
An unchanged exact Git pair with equivalent installed configuration takes the
read-only verification path. It retains the original installation attestation
and does not restart services merely because a new workflow run requested it.
Its protected manifest's consumer revision records the receiving repository at
installation time. Read-only verification retains that historical revision under
the host and pool locks; a later receiving HEAD, including publication of the
generated integration, remains a separate compatibility observation and does
not require installation or rewriting the original receipt.

The protected `deployment-source.json` is a fixed source locator and owner
binding. It is not another configuration store. Actual target identity,
protected paths, schema, credentials, runtime permissions and external access
still require validation. Routine desired changes have no installed-intent
equality precondition or separate config-reconciliation ceremony.
An isolated TEST qualification pin survives Apply verification, unchanged-pair
replay and resume only when the trusted frozen receipt proves that exact
candidate and configuration. Resume retains the original verified installation
receipt; Git configuration and workflow inputs cannot introduce a pin.

## Preparation before cutover

For a Git-managed install, the existing host/pool locks cover a read-only
compatibility phase and real isolated candidate preparation before admission
quiesces. The installer validates the frozen source/configuration pair, old
resource and service bindings, Unix identities and destinations, retained
current execution/publication effects, configured credential material, App
access and applicable runner policy. A changed desired consumer requires the
same idle-effect proof as drain. Old completed Task history or a clean manual
handoff without result progress is not another installation prerequisite.
Original attempt bindings remain unchanged by a consumer transition.

On a proven fresh target with no current installation, the owning base-package
task first prepares its product prerequisites. It creates no Relay accounts,
helpers, configuration or service units. This preserves public first-install
bootstrap; missing product-managed compiler/Node packages do not become a new
owner credential or private-backend requirement. Actual candidate loader and
runtime qualification still follow; package presence does not prove Node 22.
An absent release pointer alone is insufficient: active orphan namespace
services or retained admission/publication/execution history require diagnosis
of the original installation. Provisioned credentials and empty state roots
remain valid fresh-install inputs. No protected history is removed to make the
target appear fresh.

The candidate source, pinned Reviewer build/toolchain, Runner and Codex packages
are prepared and sealed in a private operation directory. Preparation executes
the real build, package validators and loaders; it does not change `current`,
active configuration, installed helpers, service units, registrations or shared
toolchain/package prefixes. Protected replacement stages beside the old install
root so retiring that root cannot retire its candidate. No new public phase or
extra workflow approval is required.
The shared artifact role creates both stable public aliases,
`bin/relay-routing.mjs` and `bin/relay-publication-recovery.mjs`, for ordinary
and staged installations. The private seal requires every fixed runtime alias,
its contained target and public payload read/traversal bits. After consumption
and consumer publication, the controller imports both aliases with the actual
General Runner identity and a clean environment, without invoking admission or
recovery. A missing alias or unreadable import closure fails installation;
root-only source imports do not establish runner readability. This preserves
the private stage's `0700` parent and existing runner privileges.
Retrying the same operation preserves its prior private stage before creating a
new one; a live or unproven Writer holder prevents that preservation step.

A prerequisite or build failure reports a bounded cause and supported next
action while retaining the old entrypoint. Correct the prerequisite through
the existing version's supported owner procedure, then retry the same selected
Git inputs. Do not resolve missing terminal history by editing protected attempt
files, writing a fictional Outcome or clearing admission state. If the old
version cannot perform the required correction, the installer stops for a
separately qualified owner transition.

After the bounded drain, the installer revalidates the relevant host/policy,
frozen Git, old consumer and sealed payload evidence. Ordinary consumer
publication and active installation share the existing Writer kernel mutex;
the private lease is verified against that actual mutex, process and frozen
target. A new manual attempt during drain is rechecked before active writes.
If this final proof fails before active cutover, the original open admission
bytes can be restored only with proof that the old consumer, source, helpers,
units, services and protected inputs remain valid. Attempt and journal records
are retained, including the new attempt that caused the abort.

The initial SERIAL-to-pool transition keeps its separately authenticated old
history and existing retirement protocol. Protected replacement temporarily
releases the Writer lease for its owning retirement helper, then reacquires it
before candidate installation. Replacement that also changes the consumer
digest currently stops before retirement: its fresh-install consumer path
cannot safely rebind a retained gate. Use a compatible lifecycle transition
where supported, or a separately qualified replacement preserving that history.

Real activation, process identity, socket/mTLS readiness, runner readiness and
installed Git-pair verification remain post-installation checks. A failure
after the active mutation boundary retains the original operation and its
specific forward-recovery evidence. Preparation does not certify those future
results or provide a generic rollback of a partially installed system.

### Default-model changes

A Git-managed local Apply can select `strategy=default-model` when only
`consumer.defaultProfile.cliModelId` changes at one installed product revision.
The protected Writer mutex serializes policy publication with admission.
The installed consumer retains its original execution digest through a
Writer-managed model anchor. Each admission reads a complete policy. Existing
attempts keep their frozen model and execution binding. The transition leaves
the gate open and does not drain work, restart services or reconcile packages.
Repository allowlists, model effort, credentials and mixed changes continue
through the full installer. A missing or inconsistent component prerequisite
requires the established full path or refusal.

This path currently requires root on the configured local Linux target and
validated Git desired-state authority. It is selected under the existing host
lock before broad inventory, consumer integration, pool locks or service work.
The component route uses the ordinary installation admission gate. An installation
with retained SERIAL-to-pool compatibility state keeps its owning full transition
and historical gate bindings. Other transports and broader changes retain the full route. On the current
same-run deployment projection, a primary `component_apply` job executes this
ordinary Apply first. Only an authenticated pre-mutation full-path result lets
the lifecycle and reservation jobs start. Its scoped success skips those jobs;
already running work and the remaining native runner capacity stay available.
The helper verifies the exact reviewed projection and same-run/attempt job
ordering; the actual installer revalidates component eligibility under its lock.
The intact legacy projection remains accepted for full-route installation of
the compatible runtime before the new projection is published. See the
[rollout procedure](../deploy/README.md#standalone-private-deployment-projection).

Before policy publication the installer binds the old snapshot, original and
intended manifests, Git receipt and operation UUID in the existing protected
production operation record. Ordinary Apply for the same frozen pair can finish
that operation after interruption, including when the new snapshot and old
manifest coexist. The original dispatch receipt remains the attestation.
A conflicting pair or unexpected file identity stops the transition. A
subsequent dispatch of a completed pair can verify the scope recorded in the
manifest. Completed replay requires the prepared consumer to remain installed.
Restoring the original backup under a completed manifest causes refusal. Git
Stop/Resume uses the installed model anchor to verify the effective consumer
against the desired policy and the protected admission digest before reopening.
`verification=default-model-and-admission-policy` covers the model
policy and its necessary admission and installation bindings. It carries no
fresh attestation for unrelated services or drift.

### Configuration provenance without reinstalling unchanged inputs

When only the configuration Git commit changes, `install` may select
`strategy=provenance`. This requires the same exact product, configuration
repository/path/blob and validated input-byte digest, source policy, equivalent
protected deployment snapshot and consumer, and proof of a ready installed pair.
A matching JSON blob alone is insufficient. Missing or uncertain proof takes
ordinary reconciliation; pending operations retain their original recovery route.

The installer holds the existing host and pool locks and proves current readiness
and drift against the original receipt. A qualified same-product installation can
use the source-owned native catalogue, complete installed source/package checks,
all namespace probes and current host/pool/loaded-process evidence described in
the [deployment contract](../deploy/README.md). A fresh operation-only official
Codex reference supplies independent expected payload bytes; no admission or
quiesce is needed for this read-only proof. The identical Git-pair no-op uses the
same verifier. An older capability or insufficient native evidence retains the
complete ordinary read-only post-check. Both routes refuse drift or unhealthy
runtime/dependencies and check the running Reviewer's private loaded-input
proof and active Production Runner inputs against that exact installed target.
An unavailable or mismatched loaded proof selects one ordinary reconciliation;
lost locks or a changing target stop the operation. Only after sufficient loaded
proof does it atomically replace the existing manifest's
Git receipt and any existing ready pair digest, preserving the deployment
snapshot, artifact identity, consumer provenance and running processes. There is
no release staging, live package installation, service restart, second receipt
store or new operator action on this path. The native verifier removes only its
own exclusively created reference stage. Proven manifest/snapshot/source hashes
and filesystem identities are fenced again immediately before atomic promotion.
Final inventory and the outer Git-pair verification
attest the new pair.
An interruption before the atomic replacement leaves the original receipt;
after replacement the next identical invocation verifies the new pair normally.
Lost locks, changed inputs or a third receipt refuse promotion.

Successful historical upgrades may have no `installationState` marker. This
absence permits only strategy nomination; the same sufficient locked proof
must prove readiness and the protected manifest/snapshot/source checks still
bind promotion. The provenance update preserves an absent marker rather than
inventing a fresh-completion state. A present pending, malformed or mismatched
marker refuses this path.

## Strategy, compatibility and recovery

The installer distinguishes absent state, same-product reconciliation,
compatible lifecycle upgrade and supported protected replacement. A known
unfinished fresh installation can continue only with the same proven frozen
pair and its retained pending marker. A failed lifecycle operation can continue
through the same ordinary command when the installed reader proves its original
UUID, the same frozen product target, authentic current consumer and empty
active/unknown inventory. The installer rechecks source, physical resources and
any matching backend record under the existing host and pool locks, then uses
the existing recovery engine with that UUID. It never silently retargets the
operation or clears a gate. Other uncertain or unsupported recovery
states stop with preserved evidence and one supported next action; a blocker
string or repeated invocation alone is not proof that replay is safe.

The same-target classifier reads the retained normal installation snapshot with
the existing 32 MiB installation-snapshot bound. A complete protected-state
snapshot may exceed 64 KiB even without a pre-dispatch bridge. This does not
increase the 64 KiB limit for legacy retirement evidence, receipts, journals or
admission records; private-file identity, link, ownership and change checks
still apply before classification.

### Bounded recovery with a separately accepted controller

#### Continuing the consumer-publication frontier

If an already reserved bounded operation stopped after publishing the desired
release/consumer but before its admission digest and running Reviewer advanced,
use the same public `--phase install --authorize-install-recovery` command and
original operation/retained-target arguments with `--continue-install-recovery`.
`--resolved-revision` identifies the independently accepted corrected controller;
the protected reservation retains the exact desired product/configuration pair.
The new controller does not rewrite that pair or the prior controller identity.
Use the original frozen configuration bytes. This flag grants no PROD authority.

The supported frontier requires the desired release already installed, an
`applying` same-operation gate with the old or desired digest, an unchanged
`reserved` continuation and original backend, and authentic consumer-before and
desired staging files. Protected identity/credential/source evidence and native
Task/live-effect eligibility are revalidated. Changed evidence, an interrupted
archive, another operation or unrelated installation-template changes refuse
before further installation effects. This is not a generic partial-upgrade
engine.

The controller stages its corrected reader, completes only the missing consumer
digest transition under the Writer mutex, and continues the existing controller
role and installation tail. It skips completed prerequisite/runtime/artifact
installation and release switching. The standard final checks prove the actual
Reviewer executable, services and frozen Git pair before archiving the original
backend. The old Reviewer PID/start identity and original executable must still
be proven. An already advanced runtime, or equal original/desired executable
bytes without configuration-reload proof, receives a precise refusal before
effects rather than a duplicate restart or an assumed activation. Verified
same-operation admission and continuation
completion precede resume. Failures before verified resume keep admission closed;
an interruption afterward requires current readback, with evidence preserved.

Consumer-transition diagnostics contain bounded elapsed-time, original-reader
and composite-inventory counters. Historical envelopes are structurally
validated in bounded batches with one composite snapshot per locked action.
Normal inventory performs no historical Task reads. Pending/live effects remain
blockers; reopening a completed Task does not reactivate an old local effect.
The controller observation ceiling is 180 seconds, matching preflight. Cancellation
kills its process group, including original-reader descendants. This ceiling
does not substitute for a short measured transition or establish recovery.

#### Starting bounded recovery

When a failed Git Apply has already installed its original product target but
retains the same closed admission UUID, a corrected accepted product may continue
that operation. A matching `apply / RECOVERY_REQUIRED` backend record may remain;
the lifecycle gate may also retain recovery after the backend already completed:

```sh
python3 deploy/relay-deploy.py --phase install \
  --resolved-revision <accepted-controller-and-final-product-SHA> \
  --config /path/to/accepted-config-checkout/prod/relay.json \
  --consumer-root /path/to/consumer \
  --authorize-install-recovery \
  --install-recovery-operation <original-UUID> \
  --install-recovery-target <original-product-target-SHA>
```

The flag explicitly selects continuation to the independently authenticated
final Git pair; it does not make a candidate accepted or authorize a PROD
operation. The retained target, controller revision and final product/config
pair remain distinct evidence fields. This bounded route requires the original
installed product to be the retained target and supports the known deployment
epoch/capabilities without changing physical consumers, credential bindings or
service intent. The controller and final product revision coincide in this
route. Other target combinations require their own supported classification;
they are not inferred from a flag or a moving branch.

The complete retained source graph is verified within its existing 64 MiB and
10,000-entry bounds, including source blobs larger than 512 KiB. The separate
512 KiB metadata/receipt limit does not cap individual public source blobs.
Source ownership, link, path and change checks remain mandatory.

Before any transition, the installer proves the protected original manifest,
Git-config receipt, configuration snapshot, current consumer, source graph,
credentials and exact backend/gate identity under the deployment locks. A missing
consumer-before backup is not itself a blocker when these original/current
contexts are authenticated. The corrected staged controller checks current
live/publication effects under the real Writer mutex. It never replays Codex or
invents native completion receipts. The corrected effect inventory does not
require a closed Task or historical withdrawal acknowledgement for an otherwise
idle manual handoff. Existing disposition evidence is retained for diagnostics,
without creating an execution or cancellation receipt.

One protected operation-specific continuation receipt preserves the original
gate/backend bytes and binds the selected controller/final pair. The existing
same-UUID recovery target transition is explicit; the original backend record's
target and bytes remain unchanged. Backend validation consumes that exact
receipt, rather than treating two different source identities as equal. Reopened
Tasks, changed authority, source/config/credential drift, unknown live effects,
conflicting operations and incompatible transitions still fail closed.

For a gate-only retained operation, the same receipt proves and retains the
original backend's absence. It does not fabricate old record or archive bytes.
Before Apply, an unexpectedly appearing record refuses. The ordinary Ansible
Begin boundary may then create only its exact desired-target apply record under
the existing locks. Final installed verification removes that matching record
and records completion through the same receipt; the original gate UUID and
first snapshot remain unchanged throughout.

The ordinary staged installation, service-intent preservation and runtime checks
remain mandatory. Only successful installed-pair verification permits the backend
to archive its original record byte for byte and remove the active record name.
The installer independently reads back the final Git pair, verifies the same
admission operation and final continuation receipt, then resumes admission.
An interruption preserves closed admission and evidence. An exact reserved
gate-only continuation may be revalidated after Begin creates the exact
desired-target `apply / RECOVERY_REQUIRED` backend, provided the same UUID's
gate has selected that desired target and all original evidence still matches.
The receipt continues to retain original absence; it is not rewritten to claim
that the derived backend existed originally. Foreign/malformed records, changed
bindings and interrupted receipt/archive writes refuse. An exact reserved
continuation may be revalidated; partial receipt/archive completion requires
diagnosis and is not permission to repeat installation or reset a journal.

#### Already restored registered runners

An original inactive service snapshot remains immutable after the owner repairs
and restarts an existing registered Runner outside the failed operation. Current
activity alone is not new activation authority. For this diagnosed case the
bounded recovery command above additionally accepts
`--retained-runner-maintenance /path/to/owner-declaration.json`:

```json
{
  "operationId": "12345678-1234-1234-1234-123456789abc",
  "retainedTarget": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "runners": {
    "production": {"runnerId": 55, "runnerName": "example-production-runner"},
    "slot-pool-2": {"runnerId": 75, "runnerName": "example-general-runner-pool-2"}
  }
}
```

The owner explicitly attests the original IDs/names and completed maintenance;
do not generate this declaration from whatever services happen to be active.
The installer binds it to the existing operation-specific continuation receipt
and frozen final Git pair. It introduces no second journal and never changes
the original `previousActive`, backend bytes or historical attempts. The
declaration must cover exactly the newly active components. Only already loaded,
enabled Production or configured existing managed-pool runners are eligible;
new, foreign, unregistered, renamed or ambiguously active components refuse.

Before reconciliation and again before final acceptance, the controller proves
the original UUID, empty active/unknown work, exact service/Unix identity,
preserved managed-pool IDs, consistent effective native-update settings, a valid
local version, and matching online/idle GitHub registration/group eligibility.
Unavailable GitHub or Reviewer evidence refuses closed. Original transport
checks extend to the restored pool members and Production process.

The unchanged-runtime maintenance route preserves the live Reviewer and Runner processes. It is deliberately
limited to a correction whose staged Reviewer executable, configuration and unit
remain identical to the running installation. A required Reviewer restart,
configuration/unit change, lost listener, changed process or changed declaration
refuses instead of stopping repaired healthy runners. Ordinary upgrades can
independently preserve processes through their current loaded-input proof;
unavailable or changed evidence retains the ordinary restart behavior.
Continue maintenance recovery only through a separately authorized
owner operation with an independently accepted controller; this declaration does
not authorize PROD work, admission reset, re-registration or deployment retry.
The post-consumer-publication continuation flag never accepts a changed maintenance
declaration. An interrupted maintained recovery must use the exact declaration
already preserved in its receipt, with current live proof before any further effect.

An explicit retained continuation also supports the narrow case where Apply wrote
the frozen desired Reviewer configuration but the maintained-runtime path left its
old process running. Both releases must contain the identical Reviewer executable;
the exact production-rendered configuration may differ only in `artifact.commit`
and `artifact.sha256`, bound to their protected release manifests. Policy, bind,
environment, unit, credentials and all other configuration changes refuse. The
controller proves the existing Reviewer, Production and General processes and all
Runner registrations under the existing locks, then uses the guarded Reviewer
operation restart. Its normal `PartOf` dependency deliberately replaces the
Production process as well. Both replacement processes must be independently
proved healthy; every General process and all Runner IDs, names, groups, users,
work roots and native-update settings stay fixed. An unchanged PID, no-op helper,
foreign configuration or lost transport cannot become successful adoption.
Before activation, effective General dependencies (including drop-ins) must not
propagate the Reviewer/Production restart to those transports. Explicit stop
propagation outside the two authorized services also refuses. This is a read-only
eligibility check; it does not normalize or rewrite retained units.

At the already-installed post-Apply frontier this continuation skips completed
package, runtime, artifact and Runner reconciliation. It preserves the original
UUID, receipt, backend evidence, first activation snapshot and frozen Git pair,
then completes the existing final runtime/backend/admission sequence. It does not
claim that an old process loaded newly written configuration. A failed or
interrupted activation keeps admission closed and requires fresh readback before
another explicitly authorized continuation; there is no automatic restart retry.

`DRAIN` waits for admitted work and closes admission; it does not stop a Runner.
An explicit owner-selected `recover` can also restore its declared existing
Production Runner from a proved inactive/dead, process-free state. Historical
stop attribution is not a prerequisite and no historical liveness is claimed.
The controller first proves all maintained General transports, exact existing
registration/settings/group, empty active/unknown work, unchanged live Reviewer,
protected unit/Unix identity and the same applying operation. It then holds the
existing production-operation lock and starts only that Production service
through its normal readiness gate. Current online/idle registration and the new
live process are proved before continuing. Failed/ambiguous state, busy or changed
registrations, lost General transport or Reviewer still refuse. No General or
Reviewer restart, reset-failed, re-registration or original snapshot edit occurs.
The final proof compares the actual post-restoration PID/start identity; it never
compares a nonexistent old process or restarts a lost process a second time.

#### Interrupted Begin before product/consumer publication

If APT fails after Begin while `current` still selects the retained product and
the original consumer is unchanged, use the same explicit
`--continue-install-recovery` authorization with an independently accepted
corrected controller. The exact original config bytes, maintenance declaration,
reserved receipt, desired-target backend and UUID must match. The controller
proves its accepted public ancestry and the bounded installation-tail relationship,
then obtains product bytes from the receipt's **original desired Git object**.
Its corrected observation/orchestration code runs independently; the original
receipt/controller, desired product/config pair and source history are never
silently rebound. Full staging, live preflight, Writer locking, same-operation
Apply, installed-pair verification and admission completion remain mandatory.
The later consumer-publication frontier retains its own stricter proof and does
not accept a new maintenance declaration.

The fixed private `recover` route detects an existing protected reservation and
selects this continuation while retaining the original final-pair readback. A new
owner dispatch authenticates this invocation; it does not replace the original
dispatch evidence in that receipt. Completing this old pair does not claim that
the corrected controller was installed as the product. A subsequent separately
authorized ordinary Apply can adopt the accepted correction as desired product.

Before admission cutover, ordinary intent installation verifies signed APT
metadata and prerequisite package acquisition using disposable lists/cache and
download-only semantics. It neither installs packages nor changes live APT lists.
A failed acquisition leaves the known-good runtime and original gate available;
an already closed recovery gate stays closed. APT signatures/hashes remain
mandatory during actual Apply as well. A later repository failure retains the
same operation and known runtime for guarded continuation, never an automatic
gate reset or blind retry.

This differs from expert `reinstall-recover`, which dispositions a separate
decommissioned clean-reinstall journal and does not install or activate its
controller revision. Neither interface permits raw protected-history edits.

#### Protected private recovery transport and older installed helpers

The generated private owner workflow's `recover` action transports the same
bounded operation through the existing fixed sudo helper and ephemeral workflow
token. It reads the explicit owner maintenance declaration from the fixed sibling
`<localApply.configPath>.runner-maintenance.json` in the **same reviewed private
configuration commit** as the desired config. For example, `prod/relay.json` uses
`prod/relay.json.runner-maintenance.json`, with exactly the declaration shape
above. The owner attests the original operation/retained target and exact repaired
IDs/names; neither workflow nor coordinator derives intent from current activity.
Publish the declaration and generated workflow through the private repository's
normal review/merge process. A file's presence does not affect ordinary Apply,
stop or resume and does not authorize a recovery dispatch.

For a managed pool, only `recover` selects the existing primary's exact pool and
slot labels, with a matching runtime guard. The restored peers must stay idle;
running the lifecycle job on a declared restored peer would itself invalidate
that proof. Ordinary actions retain their pool selector. This requires the
original primary transport to be healthy and outside the maintenance declaration;
if it too needs maintained-activation proof, use a separately qualified external
owner transport rather than weakening the idle check or dispatching repeatedly.

`recover` authenticates the native owner dispatch and both Git sources before
staging the declaration as private temporary data. It invokes public `install`
with all four explicit recovery arguments, using the declared original UUID and
retained target and the independently frozen accepted final product/config pair.
The installer owns locks, protected preflight, immutable continuation evidence,
activation checks and verified admission reopening. The transport never resets
admission, synthesizes a backend record, stops healthy runners or replays work.
Missing/invalid Git attestation, changed identities or unavailable live proof
refuse rather than falling back to Apply or resume. `recover` reports the same
verified Git-pair completion only after the public installer succeeds.

An older installed helper cannot execute its own new grammar. After independent
source acceptance and separate owner authorization, the supported **local root**
bootstrap from a clean exact accepted product checkout is:

```sh
python3 deploy/relay-deploy.py --phase owner-lifecycle-bootstrap \
  --authorize-owner-lifecycle-bootstrap --connection local \
  --resolved-revision <accepted-public-main-SHA> \
  --config /path/to/owner-held/relay.json
```

This refreshes only the existing fixed helper under the installation's deployment
lock. It proves the protected current release/source locator, owner and Git source,
fetches a fresh anonymous exact accepted-main controller into root-protected
`/var/lib/<namespace>/owner-lifecycle-controllers/<SHA>`, and atomically publishes
and reads back the helper. The owner-held config supplies the existing locator
binding; it cannot replace private Git desired state. No token, new sudoers rule,
privilege grant, service mutation, release switch, admission change or history
edit is part of bootstrap. Ordinary commands keep using installed code; only
`git:recover` uses the accepted bootstrap controller and separately proves the
original installed release. Normal successful installation replaces the helper
with its ordinary installed-source implementation.

An unrecognized existing helper, unsafe code/path, changed source, busy lock or
interrupted unpublished controller refuses with retained evidence for diagnosis.
Existing-helper recognition accepts the exact Ansible template projection and
the historical bootstrap projection from freshly acquired accepted source;
it does not normalize whitespace or accept edited helper bytes.
An already published identical controller/helper is verified and reused. This
command is not an unqualified direct-root deployment fallback: bootstrap and the
later genuine owner-triggered recovery each require their own existing protected
authority. Source/TEST success does not grant either PROD operation.

[Installation metadata](../deploy/installation-contract.json) declares a strict
deployment epoch and known capabilities, retained in installed manifests.
Pre-metadata revisions use one bounded legacy lifecycle boundary,
`e1f00e828242c794c013ce8f555578d03564a441`, with proven Git ancestry; there is no
table of every source/target SHA pair. Unknown metadata, unproven lineage and
unsupported transitions fail closed. Historical SERIAL v3 consumers remain
compatible when a target adds the recognized optional parallel v4 capability.
The target-aware interpreter validates that known shape; it does not ask an old
installed parser to understand future fields or ignore arbitrary extra keys.

Desired consumer changes transition the admission digest under the same
publication lock and lifecycle UUID after complete drain proof. Existing
envelopes, original source, native result receipts and recovery identities stay
unchanged. Migrated SERIAL installations retain their original compatibility
receipt and a hash-bound frozen target consumer snapshot; the live consumer
and current pool gate are checked separately. Older pool records remain readable
under their structurally verified original identity for lineage and effect checks.
Reading does not establish terminal completion. New Writer mutations
must use the current digest. Known legacy runtime-directory hardening runs
before admission; it preserves the proven lock inode and rejects other shapes.

The digest-transition inventory classifies current effects, including those
retained under an older consumer digest. An untouched structurally valid manual
handoff, with no matching runner journal or pending result/publication effect,
does not reserve an installer resource. Its unknown historical execution stays
unknown: no Outcome, cancellation, acknowledgement, admission or journal is
created or rewritten. A complete trusted controller receipt supplies its own
terminal containment/handoff proof. Earlier automatic records without that
proof still need their original matching journal; missing evidence cannot prove
an unknown child stopped.

Pending native publication, incomplete ready consumption, ambiguous PR creation,
result submission without complete receipts, interrupted recovery, real worker
journals and conflicting ownership still block. An exited worker or closed Task
does not resolve those effects. Physical-slot release remains separate from
publication completion, and every exact ref/PR keeps its publication isolation.
Old records remain read-only under a newer consumer digest. Replay/recovery
still uses their original source, consumer, authority and operation identity.

Historical Task-disposition readers, withdrawal acknowledgement APIs and their
cache have been removed. Existing protected cache bytes, if present, are inert
historical evidence; installation does not mutate or consult them. Admission,
status, preflight and consumer transition inspect only execution and publication
effects. They require no historical Task reclassification to install an unrelated
selected version.

GitHub remains the Task/Decision/PR/Outcome history. Installation keeps its own
bounded same-operation state, and execution keeps only the existing coordination
and recovery evidence needed to protect concrete effects. No historical records
are deleted as part of this simplification.

Fresh installation composes supported protected credential/TLS preparation,
installation, activation, runner readiness and final verification when their
inputs are available. App installation/permissions, runner-group repository and
exact workflow/ref ACLs, DNS/ingress authority and missing external credentials
remain real external handoffs. A successful source test or runner registration
does not prove those policies.

Failure output reports the exact target, proven prior revision, chosen strategy,
failing stage, known mutation/recovery state, retry disposition and retained log
path when available. Unknown mutation is reported as unknown. Recovery records
are not erased and admission is not reopened on unproven success.

Git consumer publication failures retain their existing `error_code` and may
also include `controller_diagnostic`: a fixed action, failure category, exit
code and, when available, the controller's bounded error code. For example,
`consumer-transition-check` / `ADMISSION_NOT_DRAINED` identifies unresolved
history before consumer publication. Raw child output, arguments and private
paths are not included. An error after consumer replacement retains the
recovery-required classification and its original operation; its diagnostic
does not authorize a blind retry or reopening admission.

## Repository integration output

Installation generates a complete repository-relative integration directory.
The result identifies its `directory`, managed `files` and compatibility status.
Git mode also returns a separate `deploymentDirectory` for the private
lifecycle workflow. Publish each directory's contents in its receiving
repository through that repository's normal change process. The completed host
installation needs no second installer run merely because publication followed
installation. The contract is the tree, not a fixed workflow count.

Existing managed bytes must match their recorded drift baseline. Compatible
older workflows can continue; stale-compatible output identifies an available
repository update. An incompatible workflow fails at execution with an explicit
outdated-integration diagnostic until the generated integration is published.
The installer does not silently rewrite or publish consumer-owned workflows.
Publication and external prerequisites remain separate from host installation.

The supported [public projection interfaces](../deploy/README.md#machine-readable-consumer-projection-result)
can regenerate these artifacts later from the successful Apply's exact product
commit and config bytes. `workflow-project` reports the receiving consumer's
pre-write compatibility; `workflow-deployment-project` renders the separate
private lifecycle workflow into a proposal directory without host access or
another Apply. Installation and retained recovery still generate their existing
integration output and retain managed-drift/binding validation.

## Reviewed PROD cutover

This source interface does not establish that PROD has adopted it. Until a
qualified owner cutover, the existing public owner lifecycle entrypoint remains
the installed operation surface. Do not delete that working entrypoint merely
because a replacement template exists.

Prepare/review the private config and replacement workflow, inspect the actual
runner registrations and selected repository/workflow-ref policies, qualify
the private entrypoint and installed helper binding, then retire the public
owner workflow and stale projections/policy entries through their authorized
reviewed paths. Do not leave two active privileged Apply entrypoints or an
unqualified replacement. Reuse a proven runner/helper topology; a file move,
runner label or successful YAML run does not qualify external ACL isolation.

Task #63 source work and disposable TEST proof authorize no live PROD Apply,
PROD/shared policy change, product merge, release or Issue closure. PROD Apply
requires the separately owner-triggered qualified private workflow and exact
pair readback. TEST stays isolated and disposable; it acquires no permanent
configuration repository, lifecycle workflow or final-state requirement.
