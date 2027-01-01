# Retire the dedicated Production Runner and qualify one General Runner

This staged runbook accompanies [Relay #426](https://github.com/jresearchsoftware/codex-relay/issues/426).
It grants no operational authority. Source qualification and live retirement are
separate results; no live lifecycle command here was performed for this source PR.

The contract baseline is Relay `d1c8a997a0aafcf7c3aca5d91959cee744356be5`,
including #119/#425, #262/#422 and F2.1/#428. The product change and its disposable
TEST evidence do not authorize a live Apply, Recover, Repair, bootstrap,
decommissioning, runner-capacity change, access change, consumer migration or
release. Deployment owns private configuration, receiving automation and the
separately authorized live operations. Reuse an existing authorization when it
covers the exact effects; do not infer new authority from root access or a
successful source PR.

New Native manifests contain `nativeServices: {}`. Optional legacy
`environment.runner` input remains readable as migration data, without creating
or managing a dedicated service. The distribution supplies no dedicated account,
package, registration/activation phase, unit, local-Apply helper or exclusive
sudoers/drop-in. Existing host copies remain untouched until the separate staged
transition below; their presence is not current product ownership.
The same artifact manifest retains an optional `legacyProductionRunner` audit
identity inherited from the verified old manifest, including the instance-qualified
default name. It grants no service ownership and remains readable after `current`
moves; fresh installations record null. Repair of an original record that owns
a dedicated service refuses with `REPAIR_LEGACY_PRODUCTION_REQUIRES_FROZEN_INSTALLER`
before staging: settle it through the exact original compatible source first.

## Published baseline and facts still needed

The [final outcome of Deployment #77](https://github.com/jresearchsoftware/codex-relay-deployment/issues/77#issuecomment-8266238184),
published on 2026-12-31, records real production Apply 64.1, attempt 1,
[run 53038535409](https://github.com/jresearchsoftware/codex-relay-deployment/actions/runs/53038535409).
It verified Relay `88067cb7b5acec5f7a2cacf907c26e470a264e72` with Deployment
configuration `361b16be25ab03051bccb0d0966e921d78d5518f`, matching installed pair
and raw configuration digest, and no pending operation for that completion.
The Production Runner and six General Runners returned online and idle. Six
allowed workflow refs and five repository assignments were read back after the
authorized ACL transition. Both Apps, Broker, both App Servers and paired
Project Roots were verified. Subsequent
[reconciliation 53043460824](https://github.com/jresearchsoftware/codex-relay-deployment/actions/runs/53043460824)
authenticated that original Apply/attempt and returned no-op projections.

That is dated operational evidence. It does not establish today's inventory,
organization-wide caller coverage, migration of every consumer, absence of every
outstanding operation, adoption of N2, or safe single-runner operation. The
earlier count of 23 workflows in five repositories and idle service history are
also insufficient for retirement.

The [F2.1 review](https://github.com/jresearchsoftware/codex-relay/pull/428#pullrequestreview-6547955082)
accepted the unchanged-pool ordinary Apply path. Its GitHub/Runner SDK scheduling
was modeled; actual dispatch, queue delay and Runner job acceptance were not
measured. Keep these limits when referring to its timings or service-continuity
proof. The [real six-holder Recover A/B qualification](https://github.com/jresearchsoftware/codex-relay-deployment/issues/77#issuecomment-8215456506)
does not establish the corresponding single-runner path.

## Roles, inputs and usable administrative access

The Deployment operator uses the approved host/session and exact installation
namespace. The configuration owner supplies the reviewed raw configuration and
its provenance; the repository/workflow owner supplies receiving adoption and
published-caller evidence; the organization administrator supplies authoritative
runner-group and registration/access readback. The existing owner accepts the
protected live effects. The administrator performing recovery or Runner
maintenance must have a working root session outside every affected General
Runner, independent of the sole Runner's ability to accept a job.

Keep private configuration, credentials, bearer tokens, raw service logs and
private routing identities in existing protected operator evidence. Put concise
safe identities, result references and remaining obligations in the existing
Deployment Task/PR. Do not create another registry of executions or copy secret
values into a runbook or terminal transcript.

Use full reviewed source SHAs and existing private configuration provenance.
Names such as `NAMESPACE`, `SOURCE`, `INSTALLED_FULL_SHA` and
`/owner/reviewed-relay.json` below are placeholders obtained from the inventory;
they are not shell variables initialized by this document. Never derive a unit,
account or path solely from its historical default name.

## 1. Inventory, settle dependencies and approve the target

Complete the following readback before choosing the live cutover window. Record
the time and source of observations that can change; refresh affected facts
immediately before their mutation boundary.

| Surface | Required readback and decision |
| --- | --- |
| Installation and configuration | Actual `current` target, installed manifest/schema/source tree and raw configuration digest; selected accepted candidate; exact configuration repository/commit/path/blob where applicable; fixed wrapper/helper source and separate Broker revision. Identify old manifests that the candidate will migrate without assuming a missing field means no old resource. |
| Organization runner access | Enumerate all applicable organization runner groups and their complete runner membership, repository selection, workflow restrictions/enforcement and exact allowed refs. Include inherited/shared access and any caller outside the previously named five repositories. An inaccessible or incomplete administration read is an explicit gap, not an empty inventory. |
| Callers | Search the complete governed repository set, reusable workflows and external/manual/host automation for the dedicated runner's group/name/labels, registration identity, local helper, sudo rule, old `--local-reconcile` invocation and owner lifecycle. Include disabled or rarely scheduled workflows when they remain supported, pinned old refs, manual scripts and installation/recovery callers. Establish the owner and supported replacement of every affected caller. |
| Work and reservations | Inspect active and queued jobs/run attempts, pending Native operations and retained inputs, pending Repair/correction archives, same-run-v1 fences/holder bindings/labels, uncertain prior publication or installation results, active Native Standard and Privileged assignments, pending inputs and goals. Confirm actual settlement under the original operation's contract. A failed workflow, exited claim PID, old timestamp, historical PR or database `RESERVED` row alone proves neither live work nor safe settlement. |
| Accounts and paths | Map the Production and General service identities, numeric UIDs/groups, registrations, work/cache/log/staging paths, mount/drop-in effects, helper/sudoers owners, installation roots and shared peers. Identify every other service/user relying on each account, group, file, path, sudoers entry or distribution/cache. Preserve Broker/App credentials, owner App Server resources, shared TLS/nginx and other namespaces. |
| Resource intent | Classify each resource from protected prior intent plus actual state: genuinely never created, intentionally inactive/unregistered, previously active, or partially retired/unknown. Preserve active/enabled intent and registration identity independently. Absence of one file is not proof of first creation; offline is not proof of intentional shutdown. |
| Restoration | Establish the exact still-working source/configuration/helper, original unit/drop-in/sudoers bytes and metadata, existing registration identity, required distributions and administrative access. Verify that restoration covers every already affected resource; a previous `current` symlink alone is insufficient. Determine the last reversible boundary and what will require re-registration after unregister. |
| Proposed topology | Obtain the configuration owner's explicit approved final capacity and intended workflow access. One General Runner is conditional on the actual candidate qualification and acceptable queue/recovery limits. Keep another supported pool size where those conditions fail. Source support for one member does not authorize reducing a real pool. |

Use the candidate's existing `validate`, `inventory` and `post-check` phases for
the installation facts they actually establish. Accepted baseline examples are:

```sh
python3 SOURCE/deploy/relay-deploy.py --config /owner/reviewed-relay.json --connection local --phase validate
python3 SOURCE/deploy/relay-deploy.py --config /owner/reviewed-relay.json --connection local --phase inventory
python3 SOURCE/deploy/relay-deploy.py --config /owner/reviewed-relay.json --connection local --phase post-check
```

These commands do not replace organization-admin access, workflow/queue
inspection or actual service/provenance observations. Current inventory adds `legacyProduction.state`, `resources`, `service` and
`managed: false`. States are `absent`, `retained-active`, `retained-inactive`,
`partially-retired` and `unproven`; this readback neither retires a resource nor
infers first-creation permission from a missing file.

Settle an affected pending operation before unrelated source/topology cutover.
The original pending-operation guard is a boundary, not a record to clear. Use
its exact frozen installer/helper, UUID, product and raw desired configuration,
or the independently authorized supported administrative correction when the
original target cannot finish.
For `prepare-reservation-recovery`, select a qualified frozen helper/target pair
for a legacy-owned Production operation, or current helper/current target for
the no-dedicated contract. The current helper refuses the legacy-owned pair
before pool/backend effects with
`RESERVATION_RECOVERY_LEGACY_PRODUCTION_REQUIRES_FROZEN_HELPER`. Neither a Native
label nor newer/older helper ordering proves cross-version compatibility. Preserve its logs, payloads, inputs and receipts.
If settlement or an actually working frozen route cannot be established, stop
the dependent withdrawal and keep the current transport supported. Other safe
preparation can continue.

## 2. Migrate callers and prove the surviving owner lifecycle

Inventory the two retired local-helper input policies separately:

* **`checkout`** accepted the exact admitted consumer commit, read the
  runner-controlled Git repository only as its fixed runner user, exported that
  tree into protected staging, and selected its configured configuration leaf.
  It executed the protected currently installed product with
  `--phase apply --local-reconcile`, binding the admitted consumer revision.
* **`installed`** accepted the projected product/consumer pair, checked the
  actual installed product, and used its protected installed raw configuration.
  It also executed the currently installed product's `--local-reconcile` path.

Both old wrappers resolve `/opt/NAMESPACE/current` at invocation time. Keeping
the old helper file or sudoers entry after source cutover does **not** preserve
the removed execution route: the new source refuses that retired invocation before backend execution.
An old host file is restoration evidence unless its exact frozen execution and
recovery route has independently been established. Do not advertise a preserved
wrapper as compatible recovery or bypass its checks with hand-edited paths.

Separately preserve and verify the owner-lifecycle wrapper, its General Runner
authorization, protected acquisition/staging and installed-source/recovery
anchor. In the accepted baseline, non-Git owner-lifecycle `checkout` acquires
the exact dispatch consumer revision and its configuration; `installed` retains
the protected raw configuration. It independently acquires the selected accepted
product. Its `production-apply` staging directory also serves Native owner
lifecycle work, including installed mode: the name does not make it exclusive
to the retired helper. A replacement invocation is not automatically equivalent
to the old same-installed-product local reconcile; verify selected product and
input/result semantics before adopting it.

For Git-driven N1/N2, preserve repository, owner, workflow, current attempt and
exact raw configuration provenance checks. An unchanged 17-field success receipt
does not prove receiver compatibility. The accepted compatibility contract found
that the N1 Deployment recognizer did not accept the conditional N2 Apply/N1
Recover expression. Keep the selected compatible N1 caller/helper until the
receiving owner independently reviews, qualifies and publishes the required N2
receiving/reconciliation change. Qualify any additional candidate contract
change before relying on it; ordinary compatible updates still Apply first and
reconcile proposals afterwards.

Source retirement and compatibility are reconciled by deployment preconditions:
no caller or unresolved operation may still require the removed local route at
live cutover. Settle or migrate those dependencies first. The candidate must
continue to accept old manifests for supported migration; this does not restore
a removed command. Host file cleanup may remain deferred until ownership and
restoration obligations are proven. If a necessary old dependency remains, defer
the affected live cutover/removal with its exact reason rather than declaring
all consumers migrated or silently dropping recovery.

Independently verify these surviving functions through their supported accepted
interfaces: owner lifecycle diagnosis, protected accepted-source acquisition and
staging, exact installed/raw-configuration readback, both enabled Apps and Broker,
Standard/Privileged App Servers, ordinary Apply, original Recover, separate
administrative Runner maintenance and explicitly authorized linked Repair.
The baseline fixed diagnosis and maintenance interfaces include:

```sh
/usr/local/sbin/NAMESPACE-owner-lifecycle diagnose:INSTALLED_FULL_SHA
/opt/NAMESPACE/relay-native-maintenance verify
/opt/NAMESPACE/relay-native-maintenance idle
```

The three commands above are read-only supported observations;
`verify` and `idle` do not authorize a lifecycle mutation. No mutation should be dispatched
merely to discover whether a mismatched caller/helper works. Bootstrap, if
actually required by the reviewed compatibility path, retains its separate
authority and accepted public entrypoint; it is not an implicit runtime Apply.

## Single General Runner limits

### Establish the one-General operating limits in TEST

Attach the actual #426 qualification evidence before recommending one member.
Identify exact source/configuration, installed components, pool ownership,
eligible workflow refs, shared peers and serialization. Distinguish real
systemd/filesystem/CLI/App/Broker effects from modeled GitHub/SDK/registration
responses; do not describe a process or scheduler fixture as live job acceptance.

For the accepted candidate demonstrate or explicitly bound:

1. A sole General Runner can execute ordinary unchanged-pool Apply without
   restarting/unregistering itself or waiting for peer holder jobs. Conflicting
   direct pool writers cannot race activation/readback under the existing
   namespace/physical-pool locks and pool mutex. A job that cannot safely overlap
   is serialized or refused through the established boundary.
2. The real workflow/concurrency arrangement admits paired Project Root refresh
   after Apply. For the new [isolated refresh route](../deploy/project-root-refresh.md),
   qualify the separate refresh-only runner's queue and identity independently
   of the General member. For retained legacy General refresh, record what queues
   while the sole General member is occupied and what
   happens to multiple push events, concurrency replacement/cancellation, failure
   and retry. Verify both configured roots reach the intended commit. A queued
   refresh is not already applied, and a merge must not be replayed to repair it.
3. There is no spare execution capacity while that Runner is busy or stopped.
   Record queue time/utilization and any scheduling conflict actually observed;
   do not promise a latency bound from a single modeled observation. Long or
   indefinitely blocked jobs can delay that pool's eligible workflows. They delay
   refresh only on the retained legacy shared route; migrated refresh has its
   own runner/queue and does not add spare General lifecycle capacity.
4. A stopped/offline sole Runner can be serviced and the original operation
   recovered from the independent administrator session. Routine Runner
   maintenance uses the accepted installer path outside every affected Runner,
   without `--ordinary-apply`; incident Repair remains a separate operation.
5. Same-run-v1/original Recover still has an effective compatible route where
   supported or outstanding callers require it. Do not equate omission of
   holders on F2.1 ordinary Apply with removal of all reservation obligations.
6. First provision is positively established from ownership, local/remote
   registration and process evidence. Existing intentionally stopped members
   retain that intent. An interrupted creation/retirement is recognized through
   its owning exact operation and resources; unknown state is a bounded stop.

The live operator must accept the observed single-member limits before reducing
the real pool. If source qualification only models queue/dispatch, leave actual
organization scheduling and receiving adoption as explicit deployment-only proof
obligations. Keep a supported larger topology when the limits are unacceptable.

## 4. Reversible stop/disable in the approved window

With affected dispatch excluded by the existing owner-controlled mechanism,
refresh the actual active/queued operations and Native activity. Workflow
concurrency by itself does not exclude other callers. Settle or explicitly
reschedule queued work before withdrawing its only eligible target; do not
blindly cancel an uncertain Apply/Recover to clear the queue.

Save the exact prior active/enabled and registration state of each affected
resource in the existing protected operational evidence. Use the approved
installation's supported retirement/maintenance operation if the accepted
candidate provides one. Otherwise, the separately authorized host operator may
perform the scoped reversible service stop/disable procedure for the exact
inventoried unit. The current product does not stop or disable that legacy unit. The qualified
operator sequence uses the already inventoried exact unit:

```sh
systemctl stop EXACT_INVENTORIED_UNIT
systemctl disable EXACT_INVENTORIED_UNIT
systemctl show EXACT_INVENTORIED_UNIT --property=LoadState,ActiveState,MainPID,ControlPID,UnitFileState
```

Require stopped processes and the intended disabled state. Preserve the previous
unit bytes, registration and activity/enablement separately. Restore only that
verified previous intent under the same scoped authority if the trial fails.
Do not invoke a registration, enable or restart phase as a generic repair for an
intentionally inactive or absent resource.

At this stage retain the registration identity and restorable, exclusively
owned files. Verify the unit/process has actually stopped, no descendant or
holder remains, and other namespaces, General services, Broker, Apps and App
Servers preserve their intended behavior. If service intent or ownership is
unknown, preserve evidence and stop before irreversible changes.

## 5. Verify the surviving topology or restore the proven prior state

Through the exact reviewed candidate/configuration and existing supported
installation path, verify absence of an unexpected Production registration or
restart; actual surviving service intent; installed pair/raw provenance;
General registration identity/labels/group/readiness; both App/Broker access;
both App Servers; owner-lifecycle diagnosis/acquisition/recovery; and both Project
Roots. An installer exit code, unchanged PID or old receipt is insufficient.

Run the separately authorized scheduling/refresh observations through the
qualified entrypoints and retain their actual run/attempt evidence. If that
proof cannot be completed, preserve the current bounded state and report the
specific unavailable capability; do not claim that TEST source proof established
live access.

If the reversible trial fails, exclude affected dispatch while inspecting actual
effects. Restore only the previously verified source/configuration, original
unit/helper/sudoers bytes and registration/service intent through their supported
owner route. Demonstrate all affected resources restored before reopening
dispatch. A source pointer switch alone is not rollback. Unknown resource,
registration, provenance or partial-operation state requires supported original
Recover or explicitly authorized linked Repair and its actual checks; do not
clear records, edit manifests, or run an unrelated second Apply.

## 6. Separately authorize unregister and verify its exact result

Only after caller/operation settlement, surviving-path verification and the
reversible trial have passed, obtain the separate operational authority for the
exact inventoried Production registration removal. Confirm that registration
is exclusively owned, not busy, and has no supported caller or recovery duty.
Do not delete an entire runner group or change shared repository/workflow access
as a shortcut for unregistering one runner.

The product supplies no dedicated unregister command. Use the organization's
already authorized administration interface for the exact registration ID;
GitHub's [organization runner API](https://docs.github.com/en/rest/actions/self-hosted-runners#delete-a-self-hosted-runner-from-an-organization)
provides `DELETE /orgs/{org}/actions/runners/{runner_id}` and exact-ID readback.
This needs that administrator's existing access, separately from Native Writer
or Reviewer. Reconcile deletion with exact-ID absence and the complete paginated
organization/group inventory. No real unregister/API mutation was performed in
source qualification; actual removal and verification remain Deployment work. Verify absence of the exact registration
and no surviving listener/Worker. After this boundary, restoration may require
a separately authorized re-registration: retained unit files alone cannot
recreate the former registration identity. Keep its prerequisites explicit.

## 7. Remove exclusively owned obsolete rights and resources

After the preceding boundary, remove only artifacts whose exact ownership,
managed bytes and lack of surviving consumers are established. Candidate-specific
automatic cleanup must be documented and qualified at its real mutation stage;
do not imply that these files stay available if the candidate already removes
them during installation.

The old dedicated boundary included the following classes; derive exact paths
from protected installation/configuration evidence:

* `/opt/NAMESPACE/relay-production-local-apply` and its exclusive
  `/etc/sudoers.d/NAMESPACE-production-apply` rule;
* the exact Production unit's `production-local-apply.conf` drop-in, which granted
  write access to its scoped staging path;
* an obsolete Production service unit/registration metadata and its work files,
  but only after remaining restoration/evidence obligations are satisfied;
* exclusively owned packages/cache/account/group resources, only if complete
  dependency readback proves no General, owner-lifecycle, App Server, Broker,
  other namespace or external operator still uses them.

Preserve `/usr/local/sbin/NAMESPACE-owner-lifecycle`, its separate General Runner
sudoers rule, protected source acquisition/staging, original-installed-source
and recovery anchors, original operation inputs/archives and required owner
administrative access. Preserve shared state and credentials. Do not recursively
delete a staging root or account merely because its name contains `production`.
Validate the resulting sudo configuration and effective unit configuration via
the owning tools after the scoped cleanup. Any daemon reload/service effect
remains part of the authorized operation and must preserve unrelated users.

Do not delete releases, operation archives, raw input snapshots, retired-runtime
evidence or private credential stores as incidental runner cleanup. Retained
old helper/unit bytes are historical/restoration material, not proof the old
command is executable against the new source.

## 8. Interrupted retirement and completion

At any interruption, first read back the original operation, installed/selected
pair, raw inputs, current registration identity, actual processes/service intent,
files already removed and pending external calls. Reconcile an uncertain
unregister or mutation through its original authoritative readback before
retrying. Do not infer completion from an absent terminal response or repeat a
destructive operation to obtain evidence.

| Last verified boundary | Next permitted continuation |
| --- | --- |
| Inventory only; no effects | Refresh changed facts and authority, then resume preparation. |
| Stopped/disabled; registration retained | Verify no foreign work or input drift. Continue the same approved operation or restore the exact proven prior state; preserve original service intent. |
| Installation/pointer or managed files partly changed | Use the candidate's qualified same-operation continuation for that exact state. An existing pending UUID blocks an unrelated cutover. If that route cannot establish provenance/ownership, retain evidence and stop for the owning administrator; no manual record repair. |
| Unregister delivery uncertain | Read the exact registration and original admin request result. Establish whether it exists before any retry or restoration. |
| Registration absent; exclusive cleanup partly done | Complete only the still-authorized exact cleanup after dependency readback. Restoration now needs its independently authorized registration prerequisites; do not auto-register. |
| Unknown/shared identity or unexpected caller found | Stop the dependent withdrawal, preserve usable surviving routes and evidence, and return the exact missing decision/capability to its owner. |

The disposable driver interrupts reversible stop/disable, observes retained
registration, checks that current Apply does not restart it, and restores the
original unit/activity. It also withdraws the exact TEST unit while retaining
its package/registration, observes partial retirement, checks Apply cannot
recreate the unit, and restores the saved bytes. These are explicit TEST
operator steps, not an automatic retirement/resume product API. Unregister and
external caller/ACL changes remain outside that proof.

Complete the existing Deployment record with exact accepted/installed product
and configuration identities, actual service/registration/topology readbacks,
sole-runner limits, surviving administrative recovery, receipt distinctions,
actual versus modeled qualification, cleanup performed/deferred and its reason,
and any remaining receiving/consumer obligation with its owner. Reopen normal
dispatch only after the actual intended topology and required recovery/refresh
paths verify. Product integration, live retirement, receiver publication and
consumer adoption remain separate results.

## Accepted contract references

* [#426 scope](https://github.com/jresearchsoftware/codex-relay/issues/426)
* [#119 / accepted Repair result #425](https://github.com/jresearchsoftware/codex-relay/pull/425)
* [#262 / receipt and compatibility result #422](https://github.com/jresearchsoftware/codex-relay/pull/422)
* [F2.1 result #428](https://github.com/jresearchsoftware/codex-relay/pull/428)
* [Recovery, Repair, ordinary Apply and maintenance](https://github.com/jresearchsoftware/codex-relay/blob/d1c8a997a0aafcf7c3aca5d91959cee744356be5/deploy/README.md)
* [Caller/helper/receiver compatibility and receipt contract](https://github.com/jresearchsoftware/codex-relay/blob/d1c8a997a0aafcf7c3aca5d91959cee744356be5/deploy/apply-compatibility.md)
* [Original-operation and shared withdrawal obligations](https://github.com/jresearchsoftware/codex-relay/blob/d1c8a997a0aafcf7c3aca5d91959cee744356be5/docs/legacy-retirement.md)

Method contribution: FPF OPS.6, fully read edition
`de15024943881132b766518167456654e7b1f59d`, distinguishes a dated observed
installation state, selected/performed work, present authority and the next
responsible continuation. It supplies no operational permission or new gate.

## Coverage retained and retired

| Removed surface | Disposition and surviving proof |
| --- | --- |
| Dedicated registration/activation wrapper, unit and transport | Retired with their product behavior. General registration, native-update layout, service identity and process proofs remain in managed-pool tests and installed drivers. Exact original source remains in Git/releases. |
| Dedicated package/probe/diagnostic cases | Their dedicated namespace and automatic normalization are retired. General archive acquisition/validation, owning-UID extraction and native version retention are exercised in `test_general_package_identity.py`, `test_general_runner.py`, managed-pool/native-update suites and actual installed qualification. |
| Exclusive local-Apply sandbox/sudo/helper tests | Retired with the helper. Checkout/installed/Git provenance, protected imports, root staging and original Recover remain in owner-lifecycle/repository-source/installed-config/recovery tests and installed drivers. |
| Old runtime-access fixture | Retired Controller/Writer and dedicated-helper grants are no longer provisioned. Current CLI token isolation, App Server private sockets, separate App identities and General owner-lifecycle grants retain their owning tests and installed proof. |
| Production readiness in current manifests | Removed. Current service selection/activation and preserved-intent tests need no dedicated unit. Old-manifest service intent/registration/readiness compatibility cases remain for frozen operations. |
| Repair and receipts | Failed-operation lineage, pending/input hashes, first creation versus stopped existing pool, interrupted continuation, archive-only readback, both App checks and distinct administrative/ordinary results retain their existing owners and drivers. |

Use the #426 qualification report for actual revisions, commands, complete
zero-skip inventories, installed effects, modeled boundaries and cleanup. An old
suite count or collection-only case is not substitute evidence.

## Frozen preparation evidence and its limits

The accepted [Deployment #77 recovery record](https://github.com/jresearchsoftware/codex-relay-deployment/issues/77#issuecomment-8215456506)
and [independent corroboration](https://github.com/jresearchsoftware/codex-relay-deployment/issues/77#issuecomment-8215634927)
identify the tested root preparation helper
`c9f82e46b6cd73491cec1e9f6a7eb62066c57419` with retained target
`9961e2dbb10c261c3bc43e34ccded9f54bb53609`. B's retained configuration commit was
`5f6fcc6d36021b7845d3114e10e9262b31ef7009`, raw SHA256
`aa5f869dd0e9f4bd8269018c47cefd2fa95b680210fd61bc26b1806b3b13dae4`, with
accepted-ancestor source policy. That exact frozen preparation returned
`RUNTIME_PREPARED`, restored six labels and preserved pending record/inputs
byte-for-byte. The subsequent original-target Recover completed, but its fixed
terminal Git-helper SHA is UNAVAILABLE in the published evidence. Do not infer
that it equals the preparation helper or target.

This unchanged-source evidence applies to that frozen preparation contract and
its original inputs. It does not prove a current helper can compose an old
compiler/backend, a single-member topology, actual new queue behavior or a new
consumer migration. The current legacy-owned refusal and current no-dedicated
continuation have their separate #426 proof. Keep the old source/distributions,
original inputs and qualified helper selection usable until the operation is
settled; source preservation alone is not a terminal success observation.

The [#426 qualification report](qualification/task-426-single-general.md) records
the exact source, complete suites, installed effects, explicit models and cleanup.
