# Installation, selection and rollback

Install only after reviewing the selected source/package and under the owner's
authority for that scope. VibeVM **1.0.12** is the qualified development tool.
Use an exact reviewed version and retain the consumer's manifest, lock, slots
and activation state for rollback. There are no package dependencies. The
package uses ordinary VibeVM resolution and Skill projection; no installer,
background process or new registry is required.

## Project

Before public distribution, use the reviewed source export as a local-directory
registry at `REGISTRY/org.jresearch.ai/notification-dispatcher/v2.0.2/`. Obtain
the export from the exact accepted Git source using the existing Shared
Publisher's tree-v1 exporter. Do not copy an ambient personal Skill as an export.
For isolated candidate tests, use a disposable consumer and settings/home.

In a consumer's `vibe.toml`, deliberately add this requirement and local registry
alongside its existing configuration, substituting the actual export registry
path. Preserve unrelated requirements, registries and project overlays.

```toml
[requires.packages]
"org.jresearch.ai/notification-dispatcher" = "=2.0.2"

[[registry]]
name = "reviewed-notification-dispatcher"
url = "file:///ABSOLUTE/REGISTRY"
auth = "none"
```

```sh
vibe --json install --no-default-registry --assume-yes
vibe --offline --json skill list
vibe --offline --json skill install --skill notification-dispatcher --agent codex --scope project --yes
```

The Codex project destination is `.agents/skills/notification-dispatcher/`.
Read `SKILL.md` there explicitly and load only its sibling helper and session facade, with both digests
embedded in that selected Skill. Native install/lock/slot evidence identifies the
package bytes; a successful projection alone does not establish client loading.
Public Git/registry acquisition can replace the temporary local registry only
after a separately authorized release is verified. Use the actual immutable
published tag/revision and receipt, never an assumed future URL or moving latest.

## Personal

Use a dedicated ordinary VibeVM consumer directory retaining the reviewed
requirement, registry and lock above. Resolve it with `vibe install`, then:

```sh
vibe --offline --json skill install --skill notification-dispatcher --agent codex --scope user --yes
```

VibeVM chooses the Codex user Skill directory. Version 1.0.12 projects to
`~/.agents/skills/notification-dispatcher/` in the qualified Linux fixture,
whereas the legacy personal pilot used `~/.codex/skills/notification-dispatcher/`.
Read back the actual target and activation receipt. On Windows this command
uses the native OS user profile; VibeVM 1.0.12 has no `skill install` destination
override. Setting HOME/USERPROFILE/CODEX_HOME or Vibe settings locations does not
establish isolation there. `--path` selects the source consumer, not a user
destination. Preview with `--scope user --dry-run` before an authorized install.
This is a user projection of the selected consumer's package;
it does not require adopting personal boot policy or changing any project roles.
Keep that consumer as the owner of the projection for later update/uninstall.
Do not install over the existing unmanaged working personal Skill. A collision
requires preserving it and choosing a genuinely isolated OS profile for evaluation, or an
explicitly authorized migration later. This Task leaves that installation intact.

For split qualification, `-ProofMode split` defaults to previewing both native
scopes and actually installs/repeats only the guarded project scope. A native
USER preview can itself refuse existing locally modified USER files, even when
HOME points at a disposable fixture. Preserve that refusal and installation.
When explicitly selecting qualification independent of live USER state, use
`-ProofMode split -PreviewScope project`: this previews/writes/repeats only the
contained project target and never requests a native USER preview or write.
The report records that narrower boundary and a null USER dry-run path. There
is no automatic fallback after a failed both-scope preview. `-ProofMode both`
still requires the default both-scope preview and containment of both targets;
combining it with project-only preview is rejected before native calls.

Both split variants require the same verified Linux USER projection archive,
complete source/export linkage, file inventory, both runtime digests and selected
loader checks. Linux separately performs native USER install/repeat in its
isolated test home. Its exact verified
Skill bytes and source/hash provenance are transported unchanged into a Windows
disposable fixture for selected-helper loading alongside the project copy.
This is qualification transport, not an alternative installer. Native Windows
USER writing is not exercised or claimed; normal personal adoption retains the
native command above and its separate owner authority. Project-only preview
also supplies no native Windows USER preview evidence. Neither split variant
establishes live Desktop discovery or callbacks.

## Coexistence and explicit selection

User and project projections occupy separate directories. Do not rely on an
agent's same-name precedence to choose one. Explicitly read the intended full
`SKILL.md` path and verify its version, runtime directory and both embedded digests at
each selection. The loader in that Skill takes the selected directory; it never
searches HOME or falls back to another copy. Clear cached code (`nd.open`, `nd.code`, `nd.session`) and reload when
switching, after reconciling outstanding state and effects. A mismatched or unavailable helper stops that load.

Automatic name-only selection between different copies is outside this
contract. To make ordinary name discovery deterministic, keep only the chosen
projection visible to the client or use an isolated Codex home/project. Do not
remove a working copy without authorization. Same-name ambiguity is a visible
selection issue, not permission to silently use a different installation.
Neither projection chooses the owner-designated dispatcher thread.
CLI projection/listing does not prove Desktop discovery or precedence; qualify
the actual Windows client and explicitly loaded path separately.

## Update and rollback

Before updating, reconcile active/unknown sends and outstanding watches against
original native records. Registrations and session state remain volatile; never
introduce a subscription file. Native runtime code is cached as strings once per
functions runtime, not regenerated for each command or stored as live functions.
The facade loads one complete `nd.state` snapshot per cell and preserves it after
operations. Event keys remain bound to their original verified rows; callbacks
and sender-scoped LIST rows keep their existing public shape.

Run only the selected Skill's exact short cells. Direct model-translated
subscribe/cancel/reject operations record handling before their local receipts;
LIST takes a sender-scoped snapshot and receipts only after outcome/pause. Several
explicit commands may share one arrival-ordered cell. Delivery and settlement
select the same stable key/ID from the same once-loaded rows in each cell, including
copy-on-load state. A cancelled event never selects another recipient. Only the
narrow delivery method gets a send callback and records the attempt before sending.
Unknown effects stay paused; only actual native/recipient evidence permits
settlement or positive non-delivery reconciliation. No guessed success schema.

Active sources retain long held observation cells and immediate canonical native
interruption. Continue functions.wait on the actual running cell; no background
execution is promised. Exact interruption saves state and ends the cell without
a subsequent read or sleep. The next model cell drains actual pending native
items. Timeouts, nonmatches and ordinary internal slices do not expire watches.
The final delivery method owns the fresh pre-send inbox check; normal scans are
throttled and identical source pages are shared only within one observation pass.

Inactive-only observation deliberately returns `inactive` to the model after
45 seconds of detected inactivity, including an active-to-inactive transition
inside a long cell. Internal slices and retry backoff cannot renew this budget;
clock rollback returns rather than extending it. The next actual pump invocation
starts a fresh window and reads actual now-visible input. This owner-authorized
30–60 s target is a provider-visibility refresh, not an inbox event, watch expiry,
a guarantee about 1.1.0 or a delivery SLA. Inactive source rechecks use 5/10/15 s
and independent inbox checks normally use 15 s. Those polls cannot expose a
provider-invisible queue. The earlier five-second polling schedule did not prove
responsiveness. Native call completion, host scheduling, model latency and later
provider materialization remain outside the code scheduling bound. Periodic model
re-entry is limited to this inactive-only phase; active-only native waits cap at
120 s and mixed waits at 10 s inside the long cell.

Version 1.2.0 retains #409 transient wait recovery, verified sender/source/anchor/
history identity and affected-cursor clearing. Retry delays remain 5/10/20/40/60 s,
with source/inbox checks about every five seconds during backoff. An already-running
inactive deadline may return first without losing retry state. Denied/invalid or
cancelled requests, unavailable tools, malformed results, failed reads and
unverifiable history retain their manual reconciliation paths. Observation retries
never replay unknown callback/LIST delivery or the original work. Lost state uses
the Skill Client procedure: verify original PM/Coordinator histories, cancellation,
delivery evidence and current authority before recovery from the original sender.
A completed handoff is read directly, never registered or notified again. Do not
initialize empty state merely because code was reloaded or a cell returned.
Version 2.0.0 adds Native PM automatic bounded LIST verification and explicit
stopped-turn inbox reconciliation, retaining all PMs and protocol 1. Follow the
Skill `reconcile`/`bind` transition before delivery; unknown attempts remain
blocked. Ready LIST snapshots retain their original causal identity and recipient.
Adopt this changed rebind procedure deliberately; generic clients retain WATCH-only
wire use and may opt into the enhanced Client verification procedure.

Version 2.0.1 repairs permission refresh at the model-owned command decision.
A direct owner instruction in the originating PM conversation for an identifiable
assignment covers ordinary WATCH, sender-scoped LIST and its return callback.
Before a scope refusal, verify the latest relevant instructions there; check later
restrictions and withdrawal before delivery. No second Dispatcher-chat grant or
new wire field is required. Earlier refusals do not permanently exclude a sender.
An unverifiable operation remains unconfirmed with its actual evidence gap.

Version 2.0.2 makes fresh WATCH/LIST the normal cold-start trigger. With no
actual live pump, load missing selected runtime code through its digest-checked
loader, retaining `nd.state`. If state is genuinely absent, bind only the freshly
verified current native turn and read its actual inbox. Do not reconstruct a
blank inbox from old history or replay historical notifications. An original PM
reconciles its own lost watch separately; unrelated fresh authorized work can
proceed. Fresh LIST snapshots attest only verified current sender rows. No extra
reload instruction, persistent store or automatic wake is introduced.

A projection update does not restart the dispatcher or grant
send permission. Choose the new reviewed package version, intentionally update
the consumer's requirement and native lock with `vibe update`, inspect selected
slot/version/content hash, and repeat explicit `skill install` in the same scope.
Confirm the complete projected inventory and both runtime digests, then reload the selected cached code. Existing protocol-1
clients need no handshake.

For rollback, restore the previous accepted consumer requirement, lock and
complete slots together, then repeat offline `skill install` in the same scope.
Read back the version, complete inventory and digests declared by that selected
previous version: 1.2.0 has both runtime scripts, while 1.1.0 has only dispatcher.js.
Native projection must remove obsolete owned files such as session.js when
rolling back to a version that does not declare them. Preserve unrelated files and overlays.
VibeVM refuses unsafe drift/collisions; diagnose the actual output rather than
forcing an overwrite. `vibe skill uninstall --skill notification-dispatcher
--agent codex --scope project --yes` (or `--scope user`) removes only the owned
projection. Keep the corresponding consumer/receipt available. Removing a
package or projection does not roll back an already running conversation: load
the chosen Skill explicitly in that chat under normal owner authority. Do not
replace a live dispatcher as part of a candidate test.

## Relay development opt-in

In an accepted Relay checkout the supported development opt-in selects the
package's own manifest:

```sh
vibe --offline --json skill install --path packages/notification-dispatcher --skill notification-dispatcher --agent codex --scope project --yes
```

Read `packages/notification-dispatcher/.agents/skills/notification-dispatcher/SKILL.md`
explicitly, or read the canonical `packages/notification-dispatcher/skill/SKILL.md`
directly. The former is a projection relative to the selected package, not the
repository root's Skill directory. Do not assume root-wide name discovery.
VibeVM 1.0.12 rejects a `[[skill]]` declaration on a `[project]` manifest without
`[package]`; the Relay root retains its existing graph and boot. This opt-in does
not activate notifications in Native PM/Coordinator roles. Such integration is
separate work. Candidate qualification projects only in disposable copies;
it never activates this candidate in its own implementing/reviewing session.
