# Task 419: development tool and local Shared adoption

This qualification belongs to [#419](https://github.com/jresearchsoftware/codex-relay/issues/419).
Execution and independent review remain bound to accepted Relay
`ea2e041f6b25cffd7d6ac17ec56da446d85493b1`, separately from candidate instructions.
The requested profile is `gpt-6.1-sol / xhigh / Subagents On`; Developer actual
model/effort telemetry is unavailable. Source work uses the assigned clean
App-managed Standard checkout and the trusted Native Writer client.

## First logical commit: VibeVM 1.0.15 with Shared 12.5.2

This isolated result is commit `bfc79ec38625be872ce386d0f7a39c010ad4fec5`.

The development pin matches [Shared's reviewed pin](https://github.com/jresearchsoftware/shared-governance/blob/b117bae263402b4b62ab676ae96a057b5504dce9/toolchain/vibevm.json).
The public tag resolves to source `399df2babfabc586bfb1070aa972a7d6d78b81a6`;
release `471678890` reports `immutable: false`, so immutable provenance relies
on the reviewed source and digests, not that mutable release record.

| Artifact | Verified SHA-256 |
| --- | --- |
| `DISTRIBUTIONS.json` | `a13c30069579404719b0003cd49df1f31b9bbd3204093e4f0bdff6087577ecac` |
| Linux x86_64 musl bootstrap / manifest `vibe` component | `a58c03fc47609112544f214e77ef69a7af30d44ccf334c5b6146e2de85ce21a8` |

The hash-checked executable reports `vibe 1.0.15`. Manifest source, version,
platform/component identity and release asset IDs agree with the pin. The
historical 1.0.11 publication pin remains unchanged.

Native generation ran with isolated HOME/settings/cache and anonymous sources,
first in a disposable copy and then in the actual Standard worktree. Shared
remained **12.5.2**, Relay **13.0.0**, Landscape flows **1.1.0**. Schema 7,
package hashes, slots, generated boot/agent blocks, all 17 Skill files and six
roles remained identical. Only lock generator, timestamp and the generating
checkout's local registry URL changed. The thin Relay tree remains
`sha256:6d6619ed5125014834aac4d08dda5b2fc23e059a23f0269a4e0157c77ccf94a7`.

The existing native probe passed all **35** cases, including cold acquisition,
repeat generation, offline reads/reinstall, relocation and fresh resolution,
portable seed migration, overlays, corruption, collision refusal and recovery.
The clean non-Relay delivery qualifier passed **31** lifecycle cases, including
all six roles, drift/missing-file refusal, update/rollback, exact #366 migration
and removal. These are file/lifecycle observations; they do not prove a fresh
client's role discovery or model behavior. Existing accepted #367/#414 runtime
evidence retains its original scope.

Two measured tool differences required bounded qualifier updates:

- 1.0.15 intentionally [projects Unix shebang scripts as `0755`](https://github.com/vibevm/vibevm/blob/399df2babfabc586bfb1070aa972a7d6d78b81a6/crates/vibe-agent-projection/src/pkgskill/exec_mode.rs).
  An isolated, hash-checked 1.0.12 comparison leaves `scripts/roles.py`
  nonexecutable and reports `unchanged`; 1.0.15 heals that projected mode and
  reports `updated`, then `unchanged` on repeat. All bytes match. Only that
  known projected script may have the expected executable mode; passive public
  export/registry/slot guards remain strict. Frozen public and committed modes
  are unchanged.
- Native `check` now rejects a missing boot INDEX. It still accepts a missing
  passive protocol file; the existing whole-package verifier rejects that
  corruption. No upstream success is treated as accepted-source verification.

The tool's `unresolved_references` diagnostic lists `.codex/config.toml` and
declarative protocol paths in the unchanged Skill. Those paths are interpreted
through the consumer's selected lock, rather than as sibling Skill files.
Whole-package, lock and actual selected-route checks pass. This diagnostic
adds no fallback and requires no frozen-package rewrite; preserve it in native
reports. Initial qualifier failures on the changed mode/status/INDEX behavior
are superseded by the passing corrected probe and narrow counterexamples.

Dispatcher **1.1.0**, protocol 1, stayed at the accepted package bytes. Native
Python qualification passed project/USER install-repeat, selected helper,
synthetic update/rollback, drift isolation, uninstall and explicit package-path
projection. Real Linux PowerShell **7.6.10** passed both-scope projection and
project-only split proof, with transported verified Linux USER bytes. Its
modeled-native regression suite passed **57** cases, including retained USER
conflict/containment guards and wrong executable-version/USER-tool evidence
rejection. This is Linux PowerShell evidence, not Windows Desktop delivery.

Reproduce the tool-specific checks with the hash-checked development binary and
the accepted Publisher revision named by the Dispatcher qualifier:

```sh
python3 scripts/test-download-vibevm.py
python3 scripts/test-qualify-vibevm.py
python3 scripts/qualify-vibevm.py --vibe /absolute/path/to/verified/vibe
python3 scripts/qualify-relay-guidance-vpm.py --vibe /absolute/path/to/verified/vibe
node --test packages/notification-dispatcher/test/*.test.mjs
python3 scripts/qualify-notification-dispatcher.py --vibe /absolute/path/to/verified/vibe --publisher /absolute/path/to/accepted/publisher
```

## Concurrent work and boundaries

#417/#418 remains separate and unaccepted. Its Dispatcher 1.2.0 candidate and
Windows corrections are not imported. Concrete compatibility intersections are
`scripts/qualify-notification-dispatcher.py`, its PowerShell counterpart and
`packages/notification-dispatcher/test/qualification.test.mjs`: retain the other
change's behavior/version/helper fixtures and this change's pin-derived actual
tool evidence and mismatch checks at integration. Reconcile again against then
accepted source; this report grants no merge authority.

The complete open `small-improvement` scan found #314 and #330. Their remaining
role/client instruction-access qualification is separately governed and needs
installed evidence outside this tooling/local-adoption assignment; preserve
their existing accepted source work and open remainders for that route.

Package impact is **NONE**. No release, live Apply, dispatcher reload, personal
installation, shared TEST/PROD, ACL, merge, closure or other-consumer change is
performed. Standard remains unprivileged. Python validation dependencies are
task-local; no host packages or permissions change.

## Second logical commit: active Shared 13.0.0

The root manifest deliberately selects distribution
`057baca7d0c9859d5d2fdd68e1797e294577ce1b` from accepted producer
`b117bae263402b4b62ab676ae96a057b5504dce9`. The annotated `v13.0.0` tag object
`a13b443dec9d113176808dde92bc04b1cd7d2621` peels to that distribution. All
21 receipt payload hashes and exact source/distribution bytes agree.

| Identity | Verified value |
| --- | --- |
| Receipt payload SHA-256 | `8f02eeb3c2da645898242fe2fe47a9c51528933daaebc8cc7fa9bc6c030f98e0` |
| `DISTRIBUTION.json` SHA-256 | `948f3e817725f64835c1a1934d019f47b06ed7cc4a4775698da37acb70e94e7e` |
| Native lock/slot tree | `sha256:3cb32916b8d32dd5d47f2b8295127549a6d3b9f6de6e70a21be36aa7b8899447` |

Scoped update retains the old locked source/constraints; source reselection
therefore refused the old `=12.5.2` constraint against the new source. A supported
fresh native solve from the exact reviewed manifest, with the old lock preserved,
generated the new lock/23-file slot/boot route and pruned the old active root
slot. No dependency file was hand-edited. Relay and both Landscape package
identities and all local overlays remained unchanged. The source-time 12.5.2
closure under `guidance` remains immutable and is checked separately.

All eleven topics were compared in the [compatibility assessment](../relay-skill-compatibility.md#task-419-shared-1300-local-adoption).
CL, GH and SA protocols are byte-identical. No prior rule address is removed;
TH-001–029 remain, with consolidation aliases. The active root now uses Native
handoff principles and client-wide RA-007 routing. Older generated ChatGPT tools,
structured closure fields and lifecycle machinery have no new-work authority.
Original assignments and unresolved operations retain frozen source and recovery.

The 22-file public Relay export was compared against published distribution
`3d64267e2f61033111cbd57f24575fb2b971952b`: inventory, every byte and every Git
mode match (`100644` throughout). The public receipt also matches all payload
hashes. The entire `packages/codex-relay`, `guidance`, first-party registry,
projected Skill/six roles/receipts and historical publication pin have no change
against accepted Relay. VibeVM's projection-only shebang mode is separate.

An isolated Git rehearsal restored the complete staged candidate to accepted
baseline `ea2e041f6b25cffd7d6ac17ec56da446d85493b1` and back, checking exact
Git trees (tracked bytes and modes), authored inputs, lock, slots, boot, Skill,
roles and receipts together. The accepted rollback tree is
`ea343819db9ef1683a9f04968ffb38ae9e4ddcc3`. Offline structural reading passes
for both states without a network or materializer. The combined native probe
also passes repeat generation, offline reinstall and collision/drift recovery.
The source directory and every original worktree remain untouched by the
rehearsal. Final-head read/rollback evidence is recorded in the PR handoff.

## Representative Native scenario qualification

An Architect compatibility helper independently walked these source scenarios
under accepted `ea2e041`, treating Shared 13.0.0 as candidate data. The Developer
reconciled its results with the actual local binding. These are semantic traces,
not observed App/GitHub transitions or independent final-head acceptance;
`A` and `B` denote symbolic heads.

| Scenario | Exercised disposition and owning rules |
| --- | --- |
| New bounded source assignment | Plain Issue plus attributable owner instruction establishes scope; Developer/Writer scans/publishes the actual Draft result, verifies repository/base/branch/author/head/report and the same Ready head. Review may overlap pending CI, while approval waits for required proof and warning disposition. Ready/CI supplies no integration authority. TH-001/002/010/018/028/021/026; IR-003–008. |
| Correction from A to B | A real pin-mismatch defect stays with original participants/branch/PR. Verify Draft before edits, correct and qualify affected behavior/full candidate, publish B and reassess the complete changed result and prior findings. A's approval stays historical; native review must name full B and be read back. A proposed permanent ledger is optional until owner ratification. TH-010/021/028; IR-012–016/020; RA-002/005/006. |
| Integration followed by failed refresh | Only authorized PM may perform guarded integration after refreshed head/check/hold review. A successful merge followed by failed Project Root refresh needs recovery of that follow-through, with no replayed merge or premature closure. Keep non-closing traceability until all actual conditions verify. This assignment forbids merge/closure; the actual next owner is PM. TH-008/018/026; RA-006; IR-014. |
| Prior uncertain operation or active child | Retain original source, authority, holds, participants and supported recovery; read back the original publication/activity before retry. No duplicate redispatch, relabeling or migration follows from installing the candidate. Missing access/uncertain effect stops dependent mutation while safe independent work continues. An ordinary test failure remains a correction. TH-001/008/010/018; RA-003/005/006; IR-014/018. |

For a Deliberative or reserved-choice subcase, return substantive non-approving
assessment first, preserve the owner's disposition and reassess before APPROVE;
a discussion hold is not a fabricated defect (TH-022; IR-019; RA-005/006).
No contradiction with the unchanged Skill's consumer-binding extension was found.

## Combined Standard evidence and limits

The combined implementation passed the 35-case native probe, 31-case delivery
qualifier resolving actual Shared 13.0.0, 39 structural counterexamples, 9 guidance
tests, 96 Node cases, 27 deployment Node cases and all three Native consumers.
Node runs had no skips. All tooling reports verify the actual executable against
the reviewed development pin. Dispatcher native and PowerShell qualifications
retain the first-stage accepted package behavior; final exact-head reports and
archive identities belong to the PR handoff.

The initial complete Standard pytest run selected 1516 cases: 1050 passed,
465 had explicit capability skips and one Git-tree verification failed because
the newly generated slot/deletions were not staged yet. Staging those intended
outputs resolved the targeted source-tree case. The final complete run and
exact-head CI results are recorded in the PR; the initial staging failure is
not a remaining implementation defect. Skips retain native root/cross-UID,
protected filesystem/mount/Docker/NSS and explicit upstream-download limits.
They supply no privileged installed proof. No permission or host repair was
used. Process-only `OPENSSL_CONF=/dev/null` provides the synthetic TLS fixtures'
configuration; task-local Python dependencies leave system installations alone.

Fresh-fixture Codex discovery/model behavior and Windows 1.0.15 Desktop delivery
were not observed. Linux PowerShell and deterministic fixtures cover the changed
tool-compatibility checks; the published Skill's Windows 1.0.12 instructions and
prior #367/#414 evidence remain unchanged. No new Windows runtime gate is
inferred from this Linux development-pin update. Complementary isolated Windows
project-only qualification can use the exact exported candidate and verified
transported Linux USER archive, with an explicit candidate `-DevelopmentPin`.
It must leave personal tools and the working dispatcher untouched.

At the concurrent published #418 head `d1135270cd095fede325513cb06399f34c545bd8`,
read-only three-input merge simulation against this tool change found a textual
conflict in `packages/notification-dispatcher/test/qualification.test.mjs`.
Both qualifiers also overlap semantically despite automatic textual merging.
PM must reconcile the final actual heads at integration, preserving Dispatcher
corrections and pin-driven compatibility evidence; no foreign candidate is
merged into this branch.
