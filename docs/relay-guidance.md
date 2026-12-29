# Relay guidance source and delivery contract

The authored user manual is the
[Codex Relay Skill](../packages/codex-relay/skill/SKILL.md). Its
[workflow](../packages/codex-relay/skill/references/workflow.md),
[examples](../packages/codex-relay/skill/references/examples.md) and
[installation instructions](../packages/codex-relay/skill/references/installation.md)
own user actions. This document owns source maintenance and provenance;
[task-workflow.md](task-workflow.md) retains internal contract navigation.

## Version and provenance

Guidance **13.0.0** was accepted in increment B (#413) at
`5ba1b9651132285c4e692dcfe13623c94704e89c` and published as the
immutable Native distribution. Its original classification was **MAJOR** from
independently accepted **12.1.0**.
[Task #367](https://github.com/jresearchsoftware/codex-relay/issues/367), increment B,
delivers the owner-selected Native workflow through one versioned
`org.jresearch.ai/codex-relay` package using VibeVM. It supplies one portable
Skill and six model-neutral Codex roles: `project_manager`, `coordinator`,
`developer`, `reviewer`, `architect` and `bigboss`. The roles point to that same
Skill; Architect and BigBoss participate on demand. Relay consumes that same
distribution with its development policy kept in a local overlay.

New releases have no standalone delivery or ChatGPT Projects control interface.
Removing those supported paths and replacing the Controller-oriented portable
workflow determines MAJOR under PV-002. Earlier immutable releases, standalone
12.1.0, original attempts and consumer-owned files/settings/history retain their
identities and original authority. The guidance release performed no consumer rollout. Runtime Broker, refresh
workflow and deployment separation belong to increment C; Controller, legacy
Writer and Rust Reviewer MCP retirement belongs to #414. Optional notifications use the separately
selected Dispatcher Skill and local permission; Relay bundles no Dispatcher
runtime and requires no notification channel.

Version labels and generated files do not establish acceptance, publication,
effective client role loading or rollout. The exact candidate results belong in
its PR and checks. Before integration, reconcile the package version against the
then-current accepted baseline; concurrent Dispatcher work has its own package
identity. See [compatibility and migration](relay-skill-compatibility.md#task-367-native-vibevm-only-delivery)
and the [installation reference](../packages/codex-relay/skill/references/installation.md).

### Task #414 continuation against published 13.0.0

The continuation integrates accepted B while retaining its single Native Skill
and six roles. Its public export has the same 22 paths, bytes and modes as the
accepted package and published `v13.0.0`: annotated tag object
`7225b673bda3afac5da4b1122ad502b5f4c3255b`, distribution commit
`3d64267e2f61033111cbd57f24575fb2b971952b`, tree
`0edd1948fdef4e7c1483572ec265aa565b099089`. Publisher's additional
`DISTRIBUTION.json` is release metadata, with payload digest
`f2a5f178a3f6fa7497e8af44cca6916cf1c31083aba03f76f3bab473612b3435`.

The package impact relative to that accepted, published baseline is **NONE**:
#414 changes local retirement, implementation, installation and qualification
outside the unchanged portable export. Retain 13.0.0 and its original provenance;
do not republish altered bytes under that identity. The earlier #414 MAJOR
forecast compared against 12.1.0 and is superseded by this actual comparison.
A later export change requires a fresh impact assessment and compatible version.
The existing main-CI publication workflow remains unchanged; source approval
alone authorizes no merge, release or consumer adoption.

### Earlier version-scoped classification

The following assessments describe their original releases. Their delivery,
Controller and ChatGPT directions are historical; they do not offer those paths
for a new 13.x release.

Guidance **12.1.0** was a **MINOR** from independently accepted **12.0.0**.
[Task #351](https://github.com/jresearchsoftware/codex-relay/issues/351) adds an
optional second App Server target and Project Root refresh for paired
configurations. Adoption uses reviewed configuration and workflow projection.
Existing standard, manual and retained-attempt recovery retain their authority
and execution contracts. The Shared floor and bundled snapshot retain their
existing versions. The published 12.0.0 payload remains frozen.

Guidance **12.0.0** was a **MAJOR** from independently accepted **11.4.0**.
[Task #21](https://github.com/jresearchsoftware/codex-relay/issues/21) removes
fresh automatic CLI admission. Configure App Server for fresh automatic work
and review the generated routing projection before adopting the updated runtime.
Manual handoff and original admitted recovery retain their bindings. The 11.4.0
registry payload is frozen. The Shared floor and bundled snapshot retain their
existing versions.


Guidance **11.4.0** was a **MINOR** from independently accepted **11.3.0**.
[Task #307](https://github.com/jresearchsoftware/codex-relay/issues/307) adds
ordinary owner Ready for a settled candidate from a stopped attempt and
assesses its exact original Outcome under current Task authority. Writer also
supports a fresh owner launch after verified App Server settlement and
reconciled effects when the original attempt produced no Outcome. Qualified
Writer and Reviewer support is needed for the changed paths. Existing
successful result and historical recovery routes keep their authority and identities. The same
commands, actor boundaries, Shared floor and standalone Shared snapshot apply.

Guidance **11.3.0** was a **MINOR** from independently accepted **11.2.0**.
[Task #333](https://github.com/jresearchsoftware/codex-relay/issues/333) adds
native reports for new direct and team App Server admissions on a compatible
Writer and Reviewer pair. The updated v4 schema supports the new delivered
Outcome. Earlier consumers keep their supported CLI and manual contracts, and
in-flight App Server attempts keep their original result and recovery binding.
The product release does not impose a new report format or launch action on
those consumers. Its native Shared dependency floor and standalone Shared
snapshot retain their existing versions.

Guidance **11.2.0** was a **MINOR** from independently accepted **11.1.1**.
[Task #310](https://github.com/jresearchsoftware/codex-relay/issues/310) adds
optional saved Desktop Remote Project placement to the existing App Server
target and native App Server execution telemetry to Writer Outcomes. Repositories
that choose saved placement reuse their paired connection and supply the
selected folder through the existing deployment map and normal Apply. Existing
App Server, CLI and manual consumers can keep their configuration and commands.
The native Shared requirement remains `>=12.1.0`, with exact Shared 12.1.0
in standalone and publisher closure evidence. The 11.1.1 registry payload
is frozen at `9df7cd70e8b863a377c02c12c89668679502f8cc` (PR #309).

Guidance **11.1.1** was a **PATCH** from independently accepted **11.1.0**.
Task #242 clarifies schema lookup at the accepted revision, the publication
wrapper and Decision record, caller correction after input rejection, and
waiting for the original manual handoff. Operators use the existing commands
and recovery paths with no additional required work.

Guidance **11.1.0** was a **MINOR** from independently accepted **11.0.1**.
[Task #305](https://github.com/jresearchsoftware/codex-relay/issues/305) adds
an optional App Server route while keeping the CLI and manual commands and
shared admission, Writer result and independent review. Only repositories
adopting the new route need its deployment binding and qualified projection.
The native Shared requirement stays `>=12.1.0` with exact Shared 12.1.0
for standalone and publisher closure evidence. The accepted 11.0.1 registry
payload is frozen at `275892d8c79469974259e48583ca1bd60f881970` (PR #304).

Guidance **11.0.1** was a **PATCH** from independently accepted **11.0.0**.
[Task #303](https://github.com/jresearchsoftware/codex-relay/issues/303)
clarifies dispatch of the owner's agreed ready command through the configured
owner's supported GitHub connection and verification of the original launch.
This adds no mandatory operator work and preserves the authority, admission and
review contract. The native Shared floor is `>=12.1.0`, with exact Shared
12.1.0 retained for standalone and publisher closure evidence. The accepted
11.0.0 registry payload is frozen at `3bf9998937ed8397d72b45a68e287a39b0667c08`.

Guidance **11.0.0** was a **MAJOR** change from independently accepted and
published **10.0.0**. [Issue #297](https://github.com/jresearchsoftware/codex-relay/issues/297)
changes the supported disposable TEST workflow in Task #234. Within established
TEST authority, the executor may integrate routine TEST changes without the
previously required independent review, exact-head and squash merge procedure.
Executors may expand TEST resources, including TEST-specific configuration of
shared services, while protecting PROD, other users and other Tasks. Removing
those previously guaranteed steps determines the major classification under
PV-002/009/018. This release adds no mandatory operator action. Actual product
acceptance, protected Relay operations and consumer-owned policy retain their
requirements. The native Shared floor remains `>=12.1.0`, with exact Shared
12.1.0 in the standalone and publisher closure evidence.

Guidance **10.0.0** was a **MAJOR** change from independently accepted and
published **9.0.0**, with accepted Relay baseline
`95b374b9a575810b4253db46adbe1618b82afd89`. Task #273 adds mandatory GH-014
owner choices at applicable repository settings decisions and adopts HC-001–003
in product interactions. It removes a supported Reviewer response field
(`post_review_continuation.execution_supported`) and changes the manual
handoff display while preserving its prompt/binding bytes. Under PV-002/009/018
the settings step and field removal determine the major classification.
The product's native floor becomes `>=12.1.0`, and standalone and publisher
closure evidence select exact Shared 12.1.0. The
[compatibility assessment](relay-skill-compatibility.md#task-273-shared-1000-through-1210)
details the scope, old-attempt compatibility and verification boundaries. The
root's standing Small Improvements delegation is a separate local adoption
and would not require a product release by itself.

Guidance **9.0.0** was a **MAJOR** change from independently accepted **8.0.0**
at `7f95a60c485ccf40025dae78f652adc8df3b19ea`. Task #244 adds protected causal
evidence, live owner lifecycle progress and failed Actions status for terminal
`BLOCKED` results. It retained the `>=10.0.0` native Shared floor and exact
10.0.0 standalone and publisher closure evidence. Its registry payload remains
frozen along with earlier accepted releases.

Guidance **8.0.0** was a **MAJOR** change from independently accepted **7.0.0**
at `c8e990bef9aabefe9ec0bd74141afdba7d2dfde1`. Task #266 changes supported
automatic execution behavior: trusted boundary prose or acceptance/validation requirements
no longer terminate admitted automatic source progress, contained collection or
safe Writer publication merely by arriving. Admission remains immutable;
current requirements govern independent exact-head acceptance. Already-admitted
manual handoffs retain conservative predispatch boundary/validation checks,
while their result reporting records valid later Decision drift.

Task boundaries and acceptance requirements define the work and its evaluation.
Manual owner stop/control goes directly to the active Codex session; automatic
execution control uses native Actions cancellation and its existing containment
path. Structured holds remain internal safety guards, alongside actual scope,
permission, source/pin and protected-effect checks. Bounded contained collection
may preserve useful progress when publication must stop. No live steering,
new stop command, protected permission or installed activation is introduced.

Task #194's independently accepted 7.0.0 supplies the closure workflow and
Shared 10.0.0 baseline below. Its accepted registry bytes and all earlier frozen
versions remain unchanged; the former parallel 7.0.0 proposals are reconciled
sequentially under PV-009. Relay 8.0.0 retained the `>=10.0.0` native floor and
exact 10.0.0 standalone snapshot and publisher closure evidence.

Guidance **7.0.0** was a **MAJOR** change from independently accepted **6.1.0**
at `4f0990c4b676a45f7e37d37ecb10fecc871b7a25`. It changes closure timing and
owner continuation: only a verified genuinely completing PR uses native closing
linkage under `close-authorized`; `keep-open` remains neutral until its adjacent
preauthorized condition is verified and then closes without a policy-release
Decision. Independent exact-head acceptance, protected merge/closure authority,
explicit holds, missing-metadata safety and exact already-admitted old paths
remain intact. Shared 8/9 bounded-result, residual-defect and operational-evidence
duties and Shared 10's project-context boundary are adopted. These mandatory
semantic and supported workflow changes require MAJOR, independently of Shared's
version arithmetic. No second closure field, new engine or extra approval gate
is introduced.

The native Shared floor becomes **`>=10.0.0`** because current product guidance
requires RA-007 and TH/CL project ownership semantics absent from 9.0.0, alongside
new TH/IR duties. Layout remains compatible with earlier versions; the semantic
minimum, not resolver refusal or upstream major numbering, justifies the floor.
Standalone and publisher closure evidence update to exact Shared 10.0.0. The
[compatibility assessment](relay-skill-compatibility.md#task-194-current-migration-through-1000)
records the complete 7/8/9/10 reconciliation and version-specific evidence.
Frozen 6.1.0 and all earlier registry payloads remain unchanged. The current
source-tree artifact binds its actual inputs and independently accepted baseline;
generation proves neither independent source acceptance, publication nor installed
qualification. Legacy fallback remains bounded to previously qualified combinations
and its separately recorded verified-publication window.

Guidance **6.1.0** was a **MINOR** change from independently accepted **6.0.0**.
It adds compatible engineering-autonomy methods, unchanged-authority technical
continuation, meaningful evidence-only/no-change results and findings on stopped
or Draft results. It preserves authenticated owner launch, protected actor
separation, non-force publication, independent exact-head acceptance and unknown-
effect reconciliation. It adds no mandatory consumer action or automatic policy
adoption. The complete native and standalone exports retain their respective
Shared dependency routes and immutable standalone snapshot. Accepted 6.0.0 and
earlier registry bytes remain unchanged. Candidate generation establishes neither
source acceptance, external publication nor installed activation.


Guidance `6.0.0` was a `MAJOR` change from independently accepted
`5.0.0`; the earlier `5.1.0` candidate was never accepted and is replaced in this
PR. It adds mandatory owner work to the existing `codex-ready-manual` route: wait
for trusted Writer to publish the complete admitted handoff or a verified terminal
routing error, and reconcile the original event if publication is ambiguous.
This keeps the existing command, actors, permissions and routes while treating
the new owner wait as a material contract change under PV-002. It does not claim
external publication, installation or deployment.

Guidance **5.0.0** is a **MAJOR** from independently accepted **4.1.1**
at source `512b2b5ea2867b92958580f17f6aee24c23b1fba`. It removes the unused
post-review continuation API, owner adapter/CLI and merge journal, and historical
Task-disposition readers/cache. Ordinary authorized owner orchestration now uses
the GitHub connector directly. Fresh routed Step numbering incorporates the
canonical Issue's valid position, including standalone iterations; Writer also
projects already admitted manual result PR metadata. These are deliberate
supported workflow/API changes, so a compatible MINOR label is insufficient.
Both delivery forms retain their standalone Shared 5.0.0 snapshot, native
dependency floor and immutable contract pins. The project deliberately selects
Shared 7.0.1 independently. The prior 4.2.0 branch candidate was never accepted;
5.0.0 replaced it and remains the frozen accepted baseline for 6.0.0. Frozen 4.1.1, 5.0.0 and earlier registry bytes remain unchanged.
Generation does not publish, install or activate the candidate, reconcile live
client settings, merge the product PR or authorize PROD Apply.

Guidance **4.1.1** is a **PATCH** from independently accepted **4.1.0**
(source main `6fb8fc447fe56d9e5d67dd539d8aad289faf0666`). It corrects the
manual and example to describe the existing qualified automatic remediation
route: the owner's PR `codex-ready-auto` command goes through Writer, which
executes and verifies Draft preparation before admission/worker execution.
Reviewer publication returns an action, not evidence of its execution. This
adds no command, mandatory owner operation, protocol or runtime mechanism and
preserves Relay-admitted manual and genuinely standalone/direct manual paths.
The classification covers both delivery forms and their unchanged included
Shared snapshot, installer and dependency contract.

Frozen accepted **4.1.0** and earlier registry bytes remain unchanged. The
bundled Task authority schemas and SERIAL/parallel workflow identities retain
their exact accepted `61bfe2be5bdf5632449cd7f544c6c5ba4d4146d4` contract pin;
this clarification needs no protocol change. Native source self-adoption uses
5.0.0 without publishing a package or activating a service.

Accepted **4.1.0** added compatible Task #63 intent-driven installation and
private Git-pair Apply guidance, retaining expert phases and other consumers'
owner-file/checkout paths. Source support still requires separately accepted
compatible product installation and qualification; neither that release nor
4.1.1 establishes private PROD cutover.

Guidance **4.0.0** ships the immutable Shared Governance 5.0.0 standalone
snapshot and clarifies the existing
[manual result PR Step-label procedure](https://github.com/jresearchsoftware/codex-relay/blob/aab3981e762ee5188041f4cc836076df5c1ed5cb/packages/codex-relay/skill/references/workflow.md#manual-result-pr-step-labels).
Under PV-002/PV-004 the whole package is **MAJOR** against frozen 3.1.0:
the shipped `references/shared/tools/chatgpt/project.py` no longer writes or
uses ownership receipts, changes its status schema from 2 to 4 and replaces
the old refusal of edited generated outputs with source-reviewed regeneration.
Those documented bundled helper interfaces change even though native Relay
protocol consumption remains compatible. This classification follows the actual
payload contract, not Shared's major number. The optional helper's
[upstream instructions](../guidance/artifacts/standalone/codex-relay/references/shared/tools/chatgpt/README.md)
describe its changed maintenance path. Relay's own standalone installer and
native Skill receipts retain their contracts; no live settings are applied.

The Step-label clarification itself is a patch: it carries the accepted interim
manual executor responsibility into the canonical manual without a runtime gate,
new permission or materially new mandatory operator work. Automatic Step/title
projection remains Task #177's separate work. Native Shared compatibility stays
`>=2.5.0` with consumer-owned exact selection. The standalone snapshot and nested
publisher closure evidence use Shared 5.0.0. Frozen accepted 3.1.0 and earlier
payloads remain unchanged; the unaccepted 3.1.1 candidate is replaced by 4.0.0.

Guidance **3.1.0** added the compatible explicit v4 manual publication path: no
PR-body admission digest or unrelated-PR scan. This is a minor expansion of the
supported workflow, with no new mandatory owner action. The accepted 3.0.0
registry remains immutable. Source acceptance does not deploy Writer.

Guidance **3.0.0** changed the native packaging contract: it removes the
bundled `references/shared` protocol tree and routes to the consuming project's
resolved Shared dependency instead. This removed path and changed routing make
it a major Relay release; the Shared package's major number does not determine
Relay's version. That release's standalone form retains its immutable Shared
4.0.0 snapshot. Both forms retain the same Relay product behavior.

The historical independently accepted Relay product-contract baseline was
`61bfe2be5bdf5632449cd7f544c6c5ba4d4146d4`. Guidance 11.4.0 uses
`contract_source: source-tree` with Task #307's accepted baseline
`ccab46f17685ff558a8ed957447543dbffd9e819`. Guidance 11.3.0 uses
`contract_source: source-tree` with Task #333's independently accepted
baseline `e927dfcbc72b3168f8895199c3c4781279e3db48`. Guidance 11.2.0 uses
`contract_source: source-tree` with the accepted 11.1.1 baseline
`9df7cd70e8b863a377c02c12c89668679502f8cc`. Guidance 11.1.1 used that mode
with the accepted 11.1.0 baseline
`0360d70bcbff957b3d1eff8bb4855687181d9a27`. Guidance 11.1.0 used that mode
with the accepted 11.0.1 baseline `275892d8c79469974259e48583ca1bd60f881970`.
Guidance 11.0.1 recorded the independently accepted Task #303 execution
baseline `057219dbe733bbdc76baed703d2aad46c0af388e`, which also governs
Task #305's execution.
Guidance 11.0.0 recorded the accepted Task #234 Step 5 baseline
`45fd525d8e040b1235858001c0eb2bd573286c10`. The actual schema, workflow and tool input bytes are frozen by
`source_files` hashes in provenance and, after acceptance, the enclosing source
commit. The accepted-baseline revision is context, not a claim that candidate
contract changes are accepted. Historical artifacts retain their Git-revision
pins. Source-tree mode keeps clean offline generation valid after squash merge
without requiring an unmerged branch commit object. Managed
pool ABI remains `relay-workflows-v4`; SERIAL remains `relay-workflows-v3`.
Current authority v4 and retained admitted v3/legacy attempts stay distinct.
The guidance build and source acceptance do not activate the runtime changes.

Those historical source releases do not establish acceptance of later changes. Native
source self-adoption travels with an accepted commit; it is neither external
package publication nor another consumer's adoption. Frozen accepted registry
payloads through 13.0.0 remain unchanged. New output does not rewrite historical
admission, Outcome, review or publication identities.

[guidance/source.json](../guidance/source.json) records the current version,
independently accepted development baseline, native Shared requirement and the
exact Shared identity used for source-time Publisher closure proof. The builder
records authored input hashes in `skill/PROVENANCE.json`. Current source-time
evidence has these immutable identities:

| Identity | Selected value |
| --- | --- |
| Source-time Shared coordinate/version | `org.jresearch.ai/development-governance` `12.5.2` |
| Accepted producer source | `d17349760d881bad43d7e50f313ef8e53920b797` |
| Frozen distribution commit | `ba48b4cd587c4d42a3241d7b85a115964964bb39` |
| Complete native distribution tree | `sha256:7a12844e5fe394ab4f0b747922fc4849ef95f0674e6b20b81c716a131f27819a` |
| Native Shared requirement | `>=12.1.0`; consumer lock supplies the selected instance |

[AGENTS](../AGENTS.md) adopts all eleven applicable complete topics;
[ownership bindings](relay-guidance-ownership.md) retain Native actors,
permissions, trusted Writer/Reviewer clients, exact-result acceptance and protected
operations, with original recovery for earlier assignments. Shared protocol presence alone does not adopt them for another
consumer. Package versioning and frozen distribution meaning belong to the
pinned [Package Versioning protocol](../vibevm/vibedeps/org.jresearch.ai.development-governance/13.0.0/vibevm/vibespecs/protocols/package-versioning.md).
Native release and qualification mechanisms remain here and in
[self-adoption](self-adoption.md).

The single new delivery is the thin native VibeVM package. Its
`references/shared-protocols.md` routes readers through the consumer's reviewed
`vibe.lock` and matching selected Shared slot. Source-time Publisher lock/slots
are excluded from its public inventory; an old standalone snapshot is not an
active route or fallback. Applicable
adopted Shared principles retain their owners. Relay's local adoption now uses
Shared 13.0.0 Native Task Handoff principles through the frozen Skill's existing
consumer-binding extension. Other consumers retain their own selection and local
authority. Do not reconstruct numbered Steps, admission, machine Outcomes,
executable CRs or closure service fields for new Native work.

`PROVENANCE.json` binds the delivery identity, authored Skill/input hashes and
the source-time Shared identity. Its `protocol_source` is `consumer-vibe-lock`;
the source-time identity does not select every consumer's dependency. The
consumer's native lock and installed metadata identify its actual
selection. Preserve its AGENTS, language, validation, profiles, additional roles,
protected operations and merge, closure and privilege choices. Installation
does not automatically adopt Relay development policy for the consumer.

## Native installation and lifecycle

The [portable installation reference](../packages/codex-relay/skill/references/installation.md)
owns consumer commands. Select a reviewed immutable package revision and
compatible explicit Shared source, then review the manifest, native lock,
complete slots and generated routes. VibeVM owns resolution and Skill projection:

```sh
vibe --json install --no-default-registry --assume-yes
vibe --offline --json skill install --skill codex-relay --agent codex --scope project --dry-run
vibe --offline --json skill install --skill codex-relay --agent codex --scope project --yes
python3 .agents/skills/codex-relay/scripts/roles.py install --project . --diff
python3 .agents/skills/codex-relay/scripts/roles.py install --project . --apply
python3 .agents/skills/codex-relay/scripts/roles.py status --project .
```

Use the hash-checked VibeVM **1.0.15** in the [development pin](../toolchain/vibevm-development.json),
source `399df2babfabc586bfb1070aa972a7d6d78b81a6`, for the qualified path.
That native version projects Skills into `.agents/skills/codex-relay` but does
not project `.codex/agents`. The bundled `scripts/roles.py` is the supported
bounded response to this upstream gap. Invoke the helper from the actual
resolved/projected Skill, so roles and guidance come from the same package.
Role maintenance requires Python **3.11 or newer** with its standard library;
`python3` in these examples may be replaced by the equivalent platform command. No Relay
source checkout, Node, Broker or administrative access is required by this
project-local helper. Ordinary reading of committed ready files needs no Python.
The default is a plan. `--apply` manages only the six named role TOMLs and
`.codex/.codex-relay-roles.json`; it does not edit config, AGENTS, profiles or
additional roles. Its receipt tracks file ownership, not Task authority.

Repeat the install plan/apply and status for a repeat install. For update,
select the reviewed new package and Shared revisions first, reconcile native
Skill drift, resolve/project with VibeVM, then plan/apply the matching roles.
Rollback restores the previous reviewed package/lock/slots/Skill/roles and
ownership receipts together, preserving local policy. Version control keeps the
original state available; do not overwrite changed managed files to force an
update. A partial failure is not activation: inspect actual native receipts and
role status, preserve local bytes and finish or roll back the supported sequence.

Remove roles while the matching helper is still available, then remove the
native Skill and reconcile the package graph and generated routes through the
consumer's ordinary reviewed maintenance path:

```sh
python3 .agents/skills/codex-relay/scripts/roles.py remove --project . --diff
python3 .agents/skills/codex-relay/scripts/roles.py remove --project . --apply
vibe --offline --json skill uninstall --skill codex-relay --agent codex --scope project --yes
```

Remove/update preserves changed owned files and conflicting unowned paths for
reconciliation; additional roles remain local. Existing standalone copies use their
frozen helper only for conservative migration/removal of the existing copy
before native projection takes ownership. `--migrate-366` imports only the exact
accepted two-role kit; `--migrate-relay` imports only the exact accepted local
six-role definitions. Both are explicit options on the role install plan/apply.
Modified files refuse mutation and retain their bytes. Neither option adopts
another project's files or authority. See the [migration order](relay-skill-compatibility.md#upgrade-order-and-recovery).

Use the correct trusted Project Root and actual checkout, then start a fresh
Codex session. Verify effective discovery of all six roles, bounded Developer
delegation with attributable return and the requested profile, independent
Reviewer capability and the PM handoff through the actual client. Role file
presence, TOML parsing and helper status do not prove discovery or successful
spawn. Report unavailable discovery, runtime or permission evidence as a concrete
gap. Files and a callable capability confer no merge, closure, privileged or
publication authority.

## Authoring and qualification

Edit `packages/codex-relay/skill` for user wording and `guidance/source.json` for
selected versions/identities and native compatibility requirement. The
deterministic builder stages the new package under `guidance/artifacts/vpm`,
including the portable Skill, six thin roles and bundled role projector. It
also copies the native-generated 12.5.2 `vibe.lock` and complete Shared slot
from `guidance/dependency-closure` into that staging root for source-time
Publisher readiness. [vibe-publisher.json](../vibe-publisher.json) exports only
the **22-file** thin package, excluding that lock/slot. Self-adoption stages the
same public inventory in its local registry and projects its **17-file** Skill
and six project roles. The generated `vpm-consumer.toml.in` example selects
reviewed Shared 12.5.2 while the package's semantic floor remains `>=12.1.0`.
The builder does not build or verify a new standalone artifact. Keep frozen
`guidance/artifacts/standalone/codex-relay` 12.1.0 and older versioned registry
payloads as historical evidence. Do not hand-edit generated outputs. Native
VibeVM remains the resolver and Skill projector; the bounded role helper does
not replace either function.

Producer/candidate governance follows the pinned complete
[Self Adoption protocol](../vibevm/vibedeps/org.jresearch.ai.development-governance/13.0.0/vibevm/vibespecs/protocols/self-adoption.md)
and [native accepted-source binding](self-adoption.md#accepted-source-binding-and-ordinary-use).
Use the existing Task/PR and checks:

```sh
python3 scripts/build-relay-guidance.py
python3 scripts/build-relay-guidance.py --check
python3 scripts/test-relay-guidance.py
python3 scripts/qualify-vibevm.py
python3 scripts/test-qualify-vibevm.py
python3 scripts/download-vibevm.py /absolute/path/to/verified/vibe
python3 scripts/qualify-relay-guidance-vpm.py --vibe /absolute/path/to/verified/vibe
```

Also use native self-adoption qualification and the applicable complete candidate
checks. The builder is deterministic and offline; native VPM qualification uses
isolated fixtures and immutable acquisition with explicit update/rollback,
without publication. Optional `--keep-fixture <new-dir>` retains the actual
resolved/projected Git fixture, local provider, lock and requested profile for
later supported runtime observation. Fixture retention and static role status
are not effective role discovery, actual-profile or delegation/return evidence.
The [client contract](relay-skill-client-qualification.md)
distinguishes discovery/parser checks and bounded behavioral evaluation from
model compliance. Retained standalone client reports describe their original
versions; they are not new-release qualification. Candidate results belong in
its native checks and PR.
Unsupported clients, missing actual projection and installed-runtime behavior
remain evidence gaps until qualified; source acceptance supplies no deployed
runtime or external publication proof.

## Deliberate Shared dependency updates

The [compatibility assessment](relay-skill-compatibility.md) justifies the native
lower bound from required protocol semantics and their accepted history, not a
package major number. The supported VibeVM SemVer
requirement permits one resolved dependency to satisfy the consumer and Relay.
It does not silently adopt topics or guarantee compatibility with unknown
future releases. Relay's root development policy, current source-time closure
proof and generated consumer example select Shared 12.5.2. The public package
contains no Shared bundle and keeps the justified `>=12.1.0` semantic floor.
Other consumers retain their own deliberate selections.

On an intentional Shared update, assess changes in actually used protocols,
including applicability, exceptions and Relay bindings. A compatible or
irrelevant change updates the consumer's manifest/lock as needed; it does not
require a new Relay Skill version or a release decision in the Shared producer.
A material change requiring different Relay behavior, guidance, interfaces or
packaging needs a corresponding Relay correction and version. Keep exact
source/lock/slot identity for rollback and read committed files during execution.
Do not resolve `latest`. Old standalone snapshots remain frozen; a future
standalone offering requires a separate product decision.

## Shared Publisher and immutable publication

Tasks #169, #174 and #179 retain their historical integration, release and
qualification evidence. Task #184 migrates the current publisher integration;
it changes no frozen package bytes, selected Shared protocols or package version
and does not itself produce a Relay release.

`vibe-publisher.json` binds the explicit public export inventory, MIT rights
reference, source repository ID, Public CI workflow and sole destination
`https://github.com/jrs-vibevm/org.jresearch.ai.codex-relay.git`.
The thin `Publish accepted Relay guidance` caller invokes
`jresearchsoftware/shared-governance/.github/workflows/vibe-publisher.yml@main`
after successful Public CI for the exact main push. The
[accepted Shared Publisher contract](https://github.com/jresearchsoftware/shared-governance/blob/7c83caaf9157d4cecac145477177203871205128/docs/shared-publisher.md)
distinguishes the independently selected producer source from the executing
publisher. Pass only the triggering accepted source SHA, binding and coordinate;
there is no caller publisher-selection input. Each execution uses
`job.workflow_repository` and `job.workflow_sha` to check out its own exact
publisher implementation, checks out the producer independently at `source_sha`,
and reports both immutable identities. Moving publisher main does not change
the producer source being released. Unprivileged Public CI checks exact candidate
source with an independently identified accepted publisher checkout.

For an owner-authorized manual run, open **Actions → Publish accepted Relay
guidance → Run workflow**, select **main**, and leave `source_sha` blank to use
that dispatch event's exact `github.sha`. The caller captures this immutable
commit; it does not resolve a later moving main. For historical/same-source
recovery, enter the full lowercase 40-character accepted source SHA instead.
Branch names, tags, abbreviated SHAs, whitespace and malformed input are rejected;
an invalid explicit value never falls back to the dispatch commit. Dispatches
from branches or tags other than main cannot publish.

The read-only source-resolution job reports the resolved SHA and its origin in
the log and run summary. Its single output supplies both the reusable workflow
input and the publication concurrency key. Automatic runs retain the triggering
`workflow_run.head_sha`, with successful push/main/same-repository gates.
Resolution does not prove acceptance: Shared Publisher must still verify
accepted-main ancestry, the exact successful completed Public CI push run and
eligible frozen-package identity before any destination write. Failed or missing
matching CI blocks publication; it does not select another commit. Read the
shared publisher's per-package result and publisher/producer identities in the
summary before deciding whether to retry. Pending recovery retains the original
frozen package's `source_sha` and receipt; `trigger_sha` identifies the resolved
dispatch commit whose exact push CI qualified that recovery.

Public CI validates Relay's prepared export inventory and redistribution metadata,
then runs the publisher's credential-free `check` command against the exact
candidate and base. Shared Publisher owns its staging, acceptance checks,
publication and retry behavior. Its workflow reports the actual result. The
[local native fixture](../scripts/qualify-relay-guidance-vpm.py) exercises installation
of Relay’s prepared package with the selected dependency.

The named `DEVELOPMENT_GOVERNANCE_PUBLISH_TOKEN` is supplied only to isolated
shared-publisher finalization, never through `secrets: inherit`. No local release
engine or duplicate publisher is installed. Public-file approval, redistribution
rights and the producer binding remain source-owned. The publisher rechecks
exact source-main membership, matching successful completed push CI and the
triggering run where applicable. It stages without publication credentials and
publishes main and a new version tag with one atomic non-force push; existing
tags stay immutable.

A reviewed, owner-authorized merge uses the existing successful-main source
transition path. `initial_publication` is not selected for ordinary new releases.
An unchanged/non-package transition without an eligible publisher-bound frozen
package remains `NO_PACKAGE_CHANGE`. The accepted Shared Publisher can recover
an eligible pending publication, including from a later accepted commit retaining
its exact frozen identity. Manual dispatch supports both the default dispatch
commit and an explicit historical source. This does not relax source ancestry,
exact push-CI, rights, inventory, destination or immutable-tag checks.
A consumer-only Shared update creates no Relay release or new publisher gate.

The current tree-v1 contract qualifies required direct/transitive dependency
closure from a native schema-7 `vibe.lock` and complete frozen versioned Shared
slots committed beneath the package root at the exact producer source SHA.
These source-time qualification inputs need not appear in the export inventory
or public payload. Only explicitly approved files are exported. Deliberate
vendoring remains supported, but exported slots must include their complete
shipped inventories; unexported files cannot complete a partial export.

Earlier frozen Relay payloads through 12.1.0 deliberately included their
then-selected lock and Shared slot as nested public release evidence. Those
inventories and bytes remain immutable. Under #367, **13.0.0 deliberately
exports a thin 22-file package**: its explicit `vibe-publisher.json` inventory
omits the source-time `vibe.lock` and Shared slot staged beneath
`guidance/artifacts/vpm`. The same public inventory is used for Relay's local
registry and self-adoption. This is the authorized current packaging change,
not deferred future work. The projected 17-file Skill contains no Shared
protocol tree or source-time lock and reads the consumer's selected dependency.

Current canonical closure inputs under `guidance/dependency-closure` were
generated by pinned VibeVM **1.0.12** from
`guidance/dependency-closure.toml.in` in isolated storage with
`vibe --json install --no-default-registry --assume-yes`. They select exact
Shared **12.5.2** with the source, distribution and tree identities above.
For deliberate maintenance, use that template as the isolated project's
`vibe.toml`, inspect the resolved source/hash and complete slot, then import
only native-generated `vibe.lock` and `vibevm/vibedeps` into the canonical
closure input. Review the inputs, generated staging proof and public inventory
together. Native timestamps remain provenance; offline builds copy committed
input bytes reproducibly. Publisher inspects this source-time proof without
resolving or repairing it. Earlier 1.0.7 generation and bundled 12.1.0 snapshots
remain facts of their original releases, not the current generation path.
A thin package's consumer resolves its own requirements through configured
registries or explicit Git roots. Offline acquisition requires retained native
consumer evidence/cache or a supported local source; thin publication promises
no self-contained offline bundle. Historical standalone/native parity evidence
continues to describe the original frozen releases; new versions have only the
native delivery contract above.

For an actual new release, verify its exact main-push CI and publisher run,
immutable version tag, public `DISTRIBUTION.json`, package files/digests and
native external acquisition using `vpm-consumer.toml.in` with the confirmed URL
and immutable distribution commit. Historical `v3.0.0` qualification remains
historical evidence. Source acceptance and local fixture success do not prove
publication, token write permission or external acquisition; completion follows
the actual Task's authorized conditions.

For a failed release, preserve the exact failed accepted source SHA and recorded
publisher identity. Prefer rerunning the failed job or a specific job to retain
the original reusable-workflow commit. Rerunning all jobs or a new same-source
dispatch may resolve newer accepted publisher main. Each execution records its
resolved implementation and repeats source/CI/export qualification; reports
staged by a different implementation cannot be finalized. The caller's retry
input pins the accepted producer SHA for recovery; leaving it blank deliberately
selects the new dispatch event's exact main commit. An existing
tag is a safe no-op, not proof a different source was published; compare its
files/receipt before claiming recovery. Never rewrite a version tag. Missing
destination access/rights remains an owner setup boundary; never create tokens,
broaden permissions or select another repository. Consumer installation,
update, rollback, drift and removal retain the Skill's existing paths.

Relay 5.0.0 recovery remains tracked by
[Shared Governance Task #94](https://github.com/jresearchsoftware/shared-governance/issues/94).
Accepting this caller correction or obtaining a green workflow does not prove
publication. A separately authorized producer dispatch/continuation must confirm
the public `v5.0.0` tag and exact source/payload receipt and file readback at
the [distribution repository](https://github.com/jrs-vibevm/org.jresearch.ai.codex-relay),
then link the evidence to that Task. Keep the producer Task open pending accepted
integration and the owner-controlled publication/recovery disposition.
