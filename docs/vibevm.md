# Pinned development guidance and first-party Skill consumption

Relay selects Shared Governance **13.0.0** for project-wide adoption under
[Task #419](https://github.com/jresearchsoftware/codex-relay/issues/419).
Human-owned [AGENTS](../AGENTS.md) adopts all eleven complete topics and the
[ownership mapping](relay-guidance-ownership.md) retains native actors, trust
boundaries, local-only SI adoption and the qualified legacy transition.
Relay **13.0.0** is the accepted, published Native, VibeVM-only distribution,
originally classified from frozen 12.1.0,
with a native Shared floor of **`>=12.1.0`**. Source-time Publisher proof selects
exact Shared 12.5.2 and is excluded from the public package; standalone 12.1.0
and older registry snapshots remain historical. The
[compatibility assessment](relay-skill-compatibility.md#task-419-shared-1300-local-adoption)
explains that development dependency update. The [increment B assessment](relay-skill-compatibility.md#task-367-native-vibevm-only-delivery)
describes the new delivery, migration and capability boundaries. Candidate
guidance remains proposal data until independently accepted.

## Native route and conditional reading

Relay also authors the independent
[Notification Dispatcher package](../packages/notification-dispatcher/README.md).
Its package manifest makes the canonical source available for explicit
development projection using the package path. Follow its
[installation/selection procedure](../packages/notification-dispatcher/skill/references/installation.md#relay-development-opt-in)
after source acceptance. The qualified development tool requires `[[skill]]` on a package, so
the project root keeps its existing manifest. This adds no dependency, boot entry or Native role
adoption. Candidate tests project only in isolated consumers. The package's
version, wire protocol, personal installation and future publication are separate
from the codex-relay product and Apply.
Optional Native notifications use that separately selected Skill with the
consumer's permission; the Relay package bundles no Dispatcher runtime and
requires no delivery channel. Concurrent Dispatcher work retains its own
package/version and source ownership.

```text
AGENTS.md                         human adoption and Relay-specific bindings
CLAUDE.md / GEMINI.md              native managed routes
                  |
                  v
vibevm/vibespecs/boot/INDEX.md      native generated index
                  |
                  +--> 00-core.md       Relay authority boundary
                  +--> Shared boot      complete relevant protocols, on demand
                  +--> Relay boot       product Skill, on relevant work
                  +--> Landscape model  recommendation/evidence, on selection work
                  +--> Landscape agents adopted policy, on permitted substantial work
                  +--> 90-user.md       local adoption and component routing
```

The Shared boot pointer routes proportional controls, requirement authority,
package versioning, Task handoff, producer self-adoption, GitHub repository
governance, independent review, contract/decision maintenance, context
loading, Small Improvements and human command interaction. Read each complete topic when its trigger applies; unrelated work
skips it. Shared meanings have one canonical owner. New Native work adopts
Shared 13.0.0 Task Handoff principles. The unchanged portable Skill's local-binding
extension preserves this selection; its workflow and roles combine with Relay's
local actors, delegated authority, holds, correction loop and repository policy.
Retained Controller Task/Decision/CR, admission and result mechanisms keep their
original bindings. Writer/Reviewer separation, exact-result identity and
protected operations retain their owners.

VibeVM 1.0.15 emits `kind = "static"` for these short package pointers,
including packages that declare `boot_snippet.link = "dynamic"`. The pointers
route full-policy reading conditionally. Each root entrypoint preserves the
authored project-only scope over the generated optional personal, override and
memory routes, lane receipts and quiet clause. CLAUDE/GEMINI follow
[00-core](../vibevm/vibespecs/boot/00-core.md) to human AGENTS once. The authored
[user boot file](../vibevm/vibespecs/boot/90-user.md) carries product boundaries
and validation/handoff rules alongside local routing, keeping required policy
readable within the default Codex root instruction budget.

Ordinary manual Codex and automatic workers read committed plain files offline.
No VibeVM binary, registry, cache, network or new owner command is required.
The [native first-party route](self-adoption.md) consumes the same reviewed
distribution as other consumers. Native `references/shared-protocols.md` routes
to the reviewed consumer lock and its selected Shared slot. Historical
standalone snapshots are not an active route or fallback. New versions do not
build or verify standalone. File-route checks prove reachability and content,
not effective role discovery, model traversal or compliance.

VibeVM **1.0.15**, pinned source
`399df2babfabc586bfb1070aa972a7d6d78b81a6`, projects the native Skill to
`.agents/skills/codex-relay` but does not project `.codex/agents`. The supported
bundled `scripts/roles.py` from that actual resolved/projected Skill fills this
specific gap. Its `install`, `status` and `remove` plan or inspect by default;
`--apply` manages only six known role TOMLs and
`.codex/.codex-relay-roles.json`. Role maintenance requires Python **3.11 or
newer**, standard library only, with the platform's equivalent of `python3`.
The helper needs no separate Relay checkout, Node, Broker or administrative
access. Ordinary reading of committed ready files does not execute it.
Config, AGENTS, profiles, additional roles and
local policy remain owner-controlled. The role receipt is bounded ownership
state, not a workflow ledger or authorization service. Use the [installation
and lifecycle procedure](relay-guidance.md#native-installation-and-lifecycle)
and [migration order](relay-skill-compatibility.md#upgrade-order-and-recovery).

Use the correct trusted Project Root and actual checkout in a fresh Codex
session to verify all six roles, bounded Developer delegation and attributable
return with the requested profile, independent Reviewer capability and PM
handoff. Files, parsed TOML and status output do not prove role discovery or
spawn. A runtime without clean-fixture discovery/verification leaves a concrete
evidence gap; do not infer fixture loading from existing-session capabilities.

## Landscape flows and local adoption

Root [AGENTS](../AGENTS.md#shared-subagent-workflow) explicitly adopts the passive
`org.jresearch.ai/landscape-subagents@1.1.0` flow for Relay's own development.
Its [complete installed policy](../vibevm/vibedeps/org.jresearch.ai.landscape-subagents/1.1.0/vibevm/vibespecs/protocols/subagents.md)
replaces the reusable text formerly maintained in `docs/codex/SUBAGENTS.md`.
That [local binding](codex/SUBAGENTS.md) now records the semantic migration and
only Relay-specific authority. Useful proactive delegation remains recommended
at every supported parent effort, with no helper quota or Ultra requirement.
The November 17 revision updates the advisory child matrix and retains the
criteria for useful parallel work, reassessment and zero-helper cases. The
existing permission, override and review boundaries continue to govern.

Native INDEX includes both short package boot pointers as `static`; conditional
Markdown reading supplies the relevant detail, not an executable loader:

| Work | Detail to read |
| --- | --- |
| Unrelated session or Subagents Off/prohibited | Short boot pointers only; skip delegation policy and detailed model evidence |
| Substantial Relay work, Subagents On, Task/runtime permit delegation | Complete adopted subagent policy before substantial work; setup/runtime notes only when assessing adoption/client support |
| Task model/effort recommendation or evidence assessment | [Selection guidance](../vibevm/vibedeps/org.jresearch.ai.landscape-model-guidance/1.1.0/vibevm/vibespecs/protocols/model-selection.md), then [dated evidence](../vibevm/vibedeps/org.jresearch.ai.landscape-model-guidance/1.1.0/vibevm/vibespecs/reference/evidence.md) when the factual basis matters |

The [task authoring route](../AGENTS.md#model-recommendation-references)
and root model reference make `landscape-model-guidance@1.1.0` available as
recommendation/evidence reading. This does not adopt new recommendations or change
`gpt-6.1-sol / xhigh / Subagents On`, explicit Task/CR profiles, allowlists,
consumer configuration or runtime selection. Actual policy/default changes need
distinct explicit owner authority. Neither package is a ChatGPT Skill, client
configuration, autonomous model router or service. Installation/presence alone
never activates delegation or reselects an admitted parent or child. Relay keeps
immutable admission, GitHub authority and owner/worker/Writer/Reviewer separation.

Both flows use an exact root constraint (`=1.1.0`),
with anonymous public Git sources pinned to the commits below. This is a reviewed
snapshot/reproducibility choice under PV-014, not evidence that earlier versions
are functionally incompatible or a promise about future releases. Both are frozen,
MIT-licensed flows with empty dependency closures. Their `publish = false`
producer manifests disable automatic enumeration; they do not invalidate the
explicit published annotated tags. Native VibeVM installed the full payloads,
including public `DISTRIBUTION.json` receipts and `.vibe-slot.toml` metadata.

| Published identity | Exact value |
| --- | --- |
| Model distribution repository | `jrs-vibevm/org.jresearch.ai.landscape-model-guidance` |
| Model `v1.1.0` annotated tag object | `230ed86a504fee3bac065958dc2e3ee18aefd1cf` |
| Model peeled distribution commit / root `rev` | `a810317f87fb4378be19edb04506444553f60148` |
| Model complete native tree hash | `sha256:f7245df4142fe6d9651f1050edc493dfe0b7078e0075211e7190440ff04cbd5d` |
| Subagents distribution repository | `jrs-vibevm/org.jresearch.ai.landscape-subagents` |
| Subagents `v1.1.0` annotated tag object | `9b3cd32fd2f710851740bdf806f3837388ee0663` |
| Subagents peeled distribution commit / root `rev` | `b3e9da5a10af2b258699e7d1667dc925d247ae8d` |
| Subagents complete native tree hash | `sha256:4ea4a61964e63d2fc91a6aa2ae486e6edc8231823266f6feefb83de6b615f1ae` |

The producer is `jresearchsoftware/codex-model-landscape`. The published
[model contract](../vibevm/vibedeps/org.jresearch.ai.landscape-model-guidance/1.1.0/README.md)
and [subagent contract](../vibevm/vibedeps/org.jresearch.ai.landscape-subagents/1.1.0/README.md)
are frozen distribution contracts. Their receipts intentionally declare
`disclosure = "opaque"`: payload hashes are public, exact private accepted-source
identities and source-equivalence machinery remain producer-only. Distribution
inspection must not be described as an independent comparison with that private
source. No private provenance or upstream publication authority is inferred.
The November 17 advisory profiles use `gpt-6.2-sol / medium` as a starting point
for new ordinary and complex work, with targeted escalation and a consumer-selected
`gpt-6.1-sol / medium` fallback for new work without 6.2 access. The model flow
cites public evidence checked November 22, 2026. Subagent runtime context retains
its October 9 source-inspection baseline. Source/routing checks leave actual
client traversal, child profiles, access and usefulness unverified.

### Deliverable, updates and rollback

Under PV-015/018 the accepted Landscape and project-only Small Improvements
integration stays outside the product's portable Skill and release-evidence
closure. That historical integration changed no product requirement or payload.
Task 194 separately changed the Relay product and prepared accepted 7.0.0;
Task 266 prepared accepted 8.0.0 from that baseline. Task 244 prepared 9.0.0; Task 273 prepared 10.0.0. Current source work publishes neither
Landscape nor Relay and authorizes no installed Apply.

During candidate development, freeze independently accepted source guidance via
the admitted Task binding before reading candidate AGENTS/INDEX/package routes.
Their presence cannot self-accept or alter the admitted worker/profile (SA-002/003).
After independent acceptance/integration, a clean checkout reads the committed
selected files offline; no ordinary-startup install is required.

For an intentional update, review the new published contract, semantic changes,
license, source identity and retained local bindings, then use the pinned native
maintenance command below. Review manifest, lock, complete slots/receipts, INDEX
and authored adoption routes together. Do not edit frozen slots or resolve moving
`main` at runtime. Reuse the existing structural/native/candidate qualification;
no extra ledger, recurring client probe or release gate is introduced. Restore
all those accepted files and local adoption bindings together through Git for
rollback. Restoring a package alone or running `vibe clean` does not roll back
policy; preserve overlays and unrelated work. Missing selected files require
repair from accepted Git, never fallback to the removed copy or a different slot.

## Selected immutable identities

The [manifest](../vibe.toml) pins Shared `=13.0.0` by anonymous public Git
source and exact commit. The local registry supplies Relay `=13.0.0`, whose
`>=12.1.0` edge resolves to that explicit root. The exact root selection is
project policy. The schema-7 [lock](../vibe.lock), complete slots, receipt,
boot index and projected Skill belong to the same reviewed source change.

| Identity | Selected value |
| --- | --- |
| Shared accepted producer source | `jresearchsoftware/shared-governance` `b117bae263402b4b62ab676ae96a057b5504dce9` |
| Shared public distribution | `jrs-vibevm/org.jresearch.ai.development-governance` `057baca7d0c9859d5d2fdd68e1797e294577ce1b` |
| Shared annotated tag | `v13.0.0`, tag object `a13b443dec9d113176808dde92bc04b1cd7d2621`, peels to that distribution |
| Complete native distribution tree hash | `sha256:3cb32916b8d32dd5d47f2b8295127549a6d3b9f6de6e70a21be36aa7b8899447` |
| Relay release provenance baseline | `aab3981e762ee5188041f4cc836076df5c1ed5cb`; authored input hashes are in `skill/PROVENANCE.json` |

The public receipt's payload digest and native tree hash use different recipes.
The native tree also covers the receipt. Verify the complete file set and all
payload bytes against the accepted producer path
`packages/development-governance`. The enclosing accepted Relay commit identifies
its guidance release. Frozen versioned registry payloads through 13.0.0 and the
historical Git revision preserve reproducible rollback. The project version
`0.0.0` identifies the VibeVM consumer, while the release package has its own
version.

Another consumer can deliberately select a compatible Shared version
with its own exact source root and reviewed lock. Assess changes to used
protocol semantics, applicability, exceptions and Relay bindings on intentional
updates. Compatible or irrelevant updates need no new Relay version or unrelated
producer release gate; material Relay behavior/interface/packaging changes do.
See the [compatibility assessment](relay-skill-compatibility.md). Native execution
reads locked committed files without resolving `latest`; an open-ended lower
bound does not guarantee arbitrary future compatibility.

The historical assessments in [compatibility](relay-skill-compatibility.md)
retain earlier migration evidence. Task 273 changed the product snapshot,
release-evidence lock, requirement and payload as well as root project policy.
Task 367 increment B accepted and published 13.0.0 without rewriting that
history. Task #414 retains its identical 22-file public export and six roles;
its [continuation impact](relay-guidance.md#task-414-continuation-against-published-1300)
is NONE relative to accepted and published B. Accepted source, external publication and installed runtime qualification
remain separate.

The [development tool pin](../toolchain/vibevm-development.json) selects
VibeVM **1.0.15**. It records the tag's resolved source, mutable release ID,
distribution manifest and Linux x86_64 musl bootstrap asset. At adoption the
Git tag, verified manifest, platform bootstrap/component digests, release API
and actual binary agreed. This Linux bootstrap is the artifact used in Relay
development CI and the supported Native delivery qualification. The
[historical publication pin](../toolchain/vibevm.json) identifies the separately
qualified 1.0.11 tool retained for frozen release evidence. Use the development
pin for current development compatibility; frozen Relay 13.0.0 installation
guidance and its original 1.0.12 qualification remain unchanged.

The [#419 qualification](qualification/task-419-vibevm-shared.md) isolates the
1.0.15 tool change with Shared still at 12.5.2 before root policy adoption.
It preserves lock schema 7, all selected package bytes, boot, Skill and six roles.
On Unix the new tool deliberately projects shebang scripts as `0755`; the
first portable-seed projection therefore reports `updated` for `scripts/roles.py`
despite identical bytes, followed by `unchanged` on repeat. This is projection
state only: public exports, registry/slot modes and committed ready files retain
their frozen identity. Native `unresolved_references` lists declarative
consumer-lock paths in the frozen Skill; the structural verifier checks their
actual selected-slot reachability separately. It is not a fallback to a bundled
snapshot. Development qualifiers derive expected versions from the reviewed pin
and verify the actual executable; historical fixtures retain their own versions.

Public CI uses [the credential-free download helper](../scripts/download-vibevm.py).
It uses bounded retries for transient transport errors and falls back to the
pinned public asset ID when the browser download is unavailable. It checks the
exact digest before writing an executable. The distribution manifest anchors
the selected asset at deliberate adoption. Routine CI uses the pinned digest.

The root graph remains in lock schema 7 and the passive flows remain at epoch 1.
Native generation records exact requirements on all four root edges and
`resolved_commit` for each Git package. The first-party development registry
contains the thin **22-file** public export; the installed slot adds native
metadata. Its **17-file** Skill follows the consumer's selected Shared slot and
the bundled helper projects six project roles. Neither that public package nor
the current first-party slot includes a Shared bundle or source-time closure
lock/slot. The 1.0.12 tool adoption preserved
then-current Skill content and portable receipt; 13.0.0 changes the reviewed
distribution and projection together. The tool migrates the portable seed to
ignored schema-4 project activation state when explicitly projecting the Skill.
Producer maintenance uses `prepare-relay-self-adoption.py --seed` only after
verifying native projection to retain the portable seed in Git. Consumers use
ordinary native installation and need no seed-generation step.

The selected manifests use no `[hooks]` and Relay's qualification readers use
status and their actual report fields, so removal of the lifecycle JSON
`hooks` member needs no adapter. The tool also normalizes VibeVM-owned Git data
checkouts independently of user EOL settings. The selected LF bytes were
compared with native Linux acquisition. Windows and macOS were outside this
local qualification. Shared Governance's independent implementation report
supplies upstream context for the lock format, router, Skill migration, hooks
and Git normalization. [Shared Governance Task 139 qualification](https://github.com/jresearchsoftware/shared-governance/blob/b102245bcd99e8f20c8f3cce9487705c3fbe19cf/docs/task-139/step-1/README.md)

## Admitted maintenance and qualification

For an authorized update, acquire and hash-check the pinned tool and exact
producer/distribution revisions in disposable storage. Install in a disposable
consumer copy with isolated HOME/settings/cache and no inherited credentials:

```sh
/absolute/disposable/path/vibe --json install --no-default-registry --assume-yes
```

Native VibeVM generates the lock, slots, metadata and index; do not hand-edit
those outputs. Review them together with the manifest, authored routes and
native Skill and roles, preserving human overlays. The file-specific
[Git attribute](../.gitattributes) preserves the index serializer's blank EOF
line. Ignored `.vibe/` state and the persistent boot transaction lock are not
runtime authority. Follow [self-adoption](self-adoption.md) for the first-party
export and projection commands.

The canonical `guidance/dependency-closure` retains native-generated Shared
**12.5.2** at the [frozen release identities](relay-guidance.md#version-and-provenance),
separately from the root selection above. The VPM-only
`build-relay-guidance.py` copies that lock and complete slot beneath
`guidance/artifacts/vpm` as source-time Publisher readiness proof.
[vibe-publisher.json](../vibe-publisher.json) excludes them from its explicit
public inventory; `prepare-relay-self-adoption.py` stages only the thin public
export through `qualify-vibevm.py`'s `public_export`. Current provenance records
the source-time identity without making it a consumer protocol source. The
generated consumer example selects reviewed Shared 12.5.2; the manifest's
justified semantic floor stays `>=12.1.0`.

The verifier separately checks source-time closure, thin public
export/registry/slot equality and active consumer routing. New source does not
build or verify standalone; its frozen 12.1.0 copy and prior registry snapshots
remain history. None of those historical snapshots or source-time inputs is a
runtime/policy fallback. Report actual native warnings and their impact.

Task #199 retains the exact accepted 7.0.0 slot, and Task #194 retains the
previous 7.0.1 slot, at their original paths as inactive history. They are absent from the root lock and generated boot;
native readers must
use selected 13.0.0. The verifier accepts only those exact historical bytes when
present and rejects a missing selected slot. Native `install` prunes inactive
slots in disposable copies; preserving this source evidence does not require
rewriting native output or making the historical slot a fallback. Preserve the
committed historical slot when importing deliberate maintenance outputs. Native
`check` may report these retained slots as orphaned; that warning describes inactive
evidence, not a second selected dependency. Do not suppress unrelated warnings.

Stage intended additions before structural qualification:

```sh
python3 scripts/qualify-vibevm.py
python3 scripts/qualify-vibevm.py --vibe /absolute/disposable/path/vibe \
  --source-dir /disposable/accepted-source/packages/development-governance \
  --distribution-dir /disposable/public-distribution
python3 scripts/test-qualify-vibevm.py
```

Structural mode reads committed inputs without a network or VibeVM. Optional
tool mode rechecks the binary digest and uses isolated projects to exercise
native clean/repeat install, relocation with the original source absent,
existing-slot offline reinstall, generated routes and human-overlay behavior.
Repeat install preserves the resolved graph, source locations, content hashes and
materialized slots. A relocated fixture exercises offline reinstall from retained
slots and then a fresh native solve for maintenance. Lock comparisons permit
generation timestamp and local location metadata changes where applicable. The
probe also exercises migration and repeat projection of the portable Skill seed.
See the [maintenance binding](self-adoption.md#deliberate-source-maintenance). Supplied
source/distribution directories must first be acquired at the selected immutable
identities. These commands describe the
qualification contract; actual candidate results and warnings belong in its
PR and native checks. Retained Controller results use their original Outcome
binding. The delivery qualifier's optional `--keep-fixture <new-dir>` retains
the actual resolved/projected Git fixture, local provider, lock and requested
profile for a supported fresh-session observation. File/status checks and a
retained requested profile do not establish effective role discovery, actual
profile, delegation/return, independent review or PM handoff. These checks do
not qualify a model or Relay installation.
Use the existing complete candidate checks rather than new per-topic rituals.

Run mode/symlink probes on a Linux filesystem. Windows-mounted files can expose
executable bits through projection; copy Git bytes and modes into isolated
Linux storage instead of weakening passive-payload checks. The historical
[routing comparison](../scripts/qualify-vibevm-routing.py) and
[earlier adoption assessment](vibevm-adoption-assessment.md) remain bounded
historical evidence, not proof for this new candidate.

## Drift, missing files and rollback

The verifier compares the exact four-package graph, lock/tree identities, complete
Shared and Landscape slots/receipts, source-time 12.5.2 closure, public export/registry
equality, the first-party native slot, projected Skill and six roles, local adoption
boundaries and generated routing.
Restore missing authored entrypoint bytes from the accepted Git revision. Native
reinstall can restore the generated router and INDEX. A refused marker collision
can leave native boot transaction files. After restoring the intended authored
entrypoint, native reinstall completes recovery and clears them. Upstream
`vibe check` alone does not establish Relay's content and reachability invariants.

Committed ready files support offline reads and bounded existing-slot
reinstall. Cold offline acquisition of a remote dependency without a slot/cache
is not promised. Normal startup never resolves or upgrades packages.

Rollback restores the previous accepted manifest, lock, slot, authored routing,
first-party registry, projected Skill, six roles and matching ownership receipts
as one reviewed Git change. Frozen
previous registry versions, including 2.0.1, are preserved. Restore the
corresponding accepted local bindings along with those files. Preserve the
[retirement of Relay's own generated ChatGPT Instructions](../chatgpt/README.md)
and distinguish historical desired text from current project entrypoints.
Continuing consumers retain their own adopted settings procedures. `vibe clean`
alone is not policy rollback.
Preserve human overlays and unrelated work. This maintenance path performs no
external publication, service deployment, client-settings change or protected
consumer operation.

## Retired ChatGPT control interface

The [#407 owner amendment](https://github.com/jresearchsoftware/codex-relay/issues/407#issuecomment-8154821178)
retires Relay's own generated Project Instructions, local inputs/outputs and
consumer-specific checks/tests. The [retirement record](../chatgpt/README.md)
links the accepted historical source. After acceptance, this own integration
has no TH-029 live Settings reconciliation obligation; retirement changes no
live Settings, projects or histories and claims no former client qualification.

Increment B [#367](https://github.com/jresearchsoftware/codex-relay/issues/367)
retires ChatGPT Projects as a supported Relay control interface for new releases,
including product bootstrap instructions and Settings dependencies. Shared 13.0.0
also removes its former ChatGPT generator; older editions and other projects'
files, settings and histories retain their owners. Earlier assignments retain their frozen applicable obligations;
no Settings reconciliation or former-client qualification is claimed here.
Codex native boot and the single versioned portable Skill retain their owners.
Runtime Broker, refresh workflow and deployment separation belong to increment
C; this delivery change performs none of those operations or external rollout.
