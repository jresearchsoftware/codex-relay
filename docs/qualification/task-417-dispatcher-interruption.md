# Task #417: interruptible hybrid Dispatcher

[Issue #417](https://github.com/jresearchsoftware/codex-relay/issues/417) prepares
`org.jresearch.ai/notification-dispatcher@1.2.0`, protocol 1. Original execution
guidance was `5ba1b9651132285c4e692dcfe13623c94704e89c`. The owner subsequently
authorized an ordinary, non-force merge of accepted `main` into the existing
task branch. This integration uses independently accepted source and guidance
`ea2e041f6b25cffd7d6ac17ec56da446d85493b1`; merging the PR into `main` remains
outside the assignment. The surviving Native candidate checks replace retired
Controller/Rust checks. Earlier receipts retain their original source identities;
the combined candidate receives fresh checks and source-bound archives. Concurrent
accepted `ed79d2e3ea7cf93f17f67edbf060b674b46abb7a` (#420) is also integrated
under that authority. Its VibeVM 1.0.15 pin and pin-derived qualification checks
are retained alongside 1.2.0/session integrity checks. Shipped runtime and Skill
bytes are unchanged; the package README now refers to the selected source pin
instead of a stale fixed development version. That README correction changes
the exported payload and receives fresh source-bound archives and hashes.
The continuation keeps its frozen ea2e041 execution guidance
and Shared 12.5.2 adoption; newly accepted Shared 13.0.0 files are integration
data for this assignment. Windows observations
below belong to candidate `613939aa39110f00de9d109375c5b946fdb62aff`; the revised
head, checks, archive hashes and repeat Windows result belong to the PR.
The 29 December correction cycle retained 1.2.0 before its first accepted main
integration; current acceptance/publication state belongs to the Issue/PR.
Source acceptance, distribution and live adoption remain distinct.

## Windows findings and authorized correction

The 29 December owner amendment directs all three corrections in the same PR.
Windows split projection at 613939aa passed. Active interruption, sender isolation
after permission verification, fresh-anchor duplicate suppression and 247 seconds
of quiet observation across multiple waits were observed. They do not qualify
the revised runtime; its mandatory Windows repeat remains pending.

1. The shipped event cell loaded rows twice. With copy-on-load its selected row
   belonged to a different array; the helper correctly refused `Event is not ready`
   before send. Actual delivery required model adaptation. Independent reproduction
   of the exact old fenced block/trailing invocation confirmed reference storage
   sends once, while copy storage sends zero and hits the guard. The correction
   retains that guard and selects/settles by a stable local key inside one loaded
   state, including separate copy-loaded cells.
2. Inactive-only LIST at +33 s and UNWATCH at +76 s stayed invisible in self-reads
   through +623 s, first appeared at +628 after outer yield, and LIST arrived at
   +645 (612 s latency), with 265 thread reads in 652 s. Queue invisibility was
   inherited; 613939aa enlarged shipped outer yield from accepted 60 s to 600 s
   and replaced inactive native waits with sleep, materially exposing the limit.
   There is no like Windows baseline proving a numerical regression versus 1.1.0.
   The explicit amendment now authorizes an inactive-only 30–60 s model-return
   target. The revised whole pump/cell returns after 45 s of detected inactivity,
   including active→inactive and recovery, without fabricating a command.
3. Windows output was 24,419 tokens for project and 11,493 for transported USER,
   versus ND8-E's 943, with different histories, workloads and recovery. Those
   totals do not establish comparative savings. Repeated read/pump/delivery JS,
   separate receipt work and model adaptation are concrete source cost drivers.
   A reusable verified facade/cache and short fixed cells reduce routine scaffolding;
   like traces below also disclose the deliberate inactive model-return cost.

## Responsibilities and compatibility

Skill/model owns wire interpretation, permission and provider-response judgment.
Read-only `dispatcher.js` owns verified native bindings, history, matching,
volatile operations and waiting. `session.js` receives a read callback and volatile
load/store; only `deliver(selection, send)` receives a narrow send callback.
Neither file parses wire commands. No router/service or persistent queue is added.

The facade loads `nd.state` once per cell. Its local monotonic event key never
rebinds after cancel/completion/empty rows/reload, and is omitted from LIST rows
and callbacks. Selection A disappearing never chooses B. Attempt state is saved
before native send; separate settlement selects the same key in its freshly loaded
array. Unknown effects pause; only native-attempt/recipient evidence permits
settlement or positively verified `not-sent`. A pending LIST reconciled `not-sent`
stays ready/pending until its later outcome/pause, rather than being receipted early.

Explicit model-translated operations may be batched in arrival order. Successful
subscribe/cancel/reject receipt only actually handled IDs. LIST preserves its
handling-time sender snapshot and receipts only after outcome/pause. Delivery owns
the sole forced fresh pre-send inbox check. Normal scans are throttled; identical
source pages share a cache only within one pass, never across passes or for inbox.
Native interruption still returns immediately with only synchronous checkpoint/
summary work before cell completion. #409 error/backoff/recovery boundaries remain.

Client spelling/protocol, both modes, source identity, callback payloads, LIST
shape, consent, unknown-effect protection and ordinary install path remain. The
proposed MINOR classification discloses an internal tradeoff: inactive-only refresh
periodically re-enters the model, while active quiet behavior stays in long native
waits. It adds no mandatory human installation step, personal migration or service.
Independent whole-package classification remains part of review. CLI maintenance
requiring Relay Apply is inapplicable to this independent Skill update.

## Deterministic regressions and like comparisons

```sh
node --test packages/notification-dispatcher/test/*.test.mjs
node scripts/measure-notification-dispatcher.mjs
python3 scripts/qualify-notification-dispatcher.py
```

Session tests execute the actual shipped loader, observe, delivery including its
trailing invocation, and separate settlement cells in fresh VMs with deep-copy
load **and** store. They cover correct recipient, saved attempts, opaque/unknown
responses, no blind resend, A cancellation without B fallback, key high-water,
LIST shape/progress and direct non-delivery reconciliation. Native read forms/
aliases and transient/manual error boundaries remain covered. Core regressions
retain both modes, pagination, exact marker lines, two senders, fresh anchors with
old matching history, cancellation, recovery and idle exit.

An exact observe-cell trace transitions active→inactive at 20 s, ends the entire
pump/cell at 65 s and sees queued +33 s input only in the next cell. No input is
invented by `inactive`. A 60 s recovery delay is capped by the 45 s boundary;
retry/history state survives and a match at 50 s is found before another wait.
Clock rollback ends the current inactive invocation; the next gets a fresh window
without a hot loop. Active quiet observation lasts 300 s across three waits in
one test cell. These scheduling tests are not live provider/model latency proof.

The comparison script reads committed test-only exact 613939aa fixtures with
Git/blob/SHA provenance, avoiding historical-object/network dependencies. Both
helpers receive the same two watches on one source, one-page history, 315 s quiet
window and zero modeled read/model latency. A test-only checkpoint exception
cuts off the window without expiring watches. Calls at/after the endpoint are
excluded; natural pump returns before cutoff are counted.

| Same modeled window | 613939aa | Revised |
| --- | ---: | ---: |
| Active source reads / unique source reads | 6 / 3 | 3 / 3 |
| Active inbox reads / native waits / pump returns | 3 / 3 / 0 | 3 / 3 / 0 |
| Inactive source reads / inbox reads | 68 / 63 | 22 / 21 |
| Inactive native waits / pump returns | 0 / 0 | 0 / 6 |

Inactive returns at 45/90/135/180/225/270 s are deliberate extra model-handoff
opportunities, not free savings. A separate hidden-input correctness fixture
queues LIST at 33 s and exposes it after pump/model completion or a modeled 600 s
outer boundary: old input appears at 600 s, revised at the 45 s return/next entry.
This is a provider model, not an observed Windows delay or a successful full-
workload token benchmark; old exact copy-loaded delivery also fails separately.

UTF-8 bytes of documented complete code cells, including formatting: cold loader
386→1742, observation 1269→121, handling 1238→390 and delivery 2037→183. Old handling/
delivery include their read adapter; setup is separate. These are mechanical
source bytes, **not actual model output tokens**, with no fixed acceptance threshold.
Actual new model/cache usage is unavailable without telemetry. Repeat Windows proof
must report available usage with comparable workload/history/recovery context.

## Fresh isolated Skill-only spelling proof

The earlier 613939aa canonical/OBSERVE probes are historical only. Revised API/
receipt flow and both runtime JS files need fresh paired model probes.
`scripts/notification-skill-probe.mjs prepare /absolute/disposable/probe` creates
canonical and test-only standalone WATCH→OBSERVE Skills with identical helper
**and session** bytes. This changes no shipped spelling or wire protocol.

Each fresh model receives only its selected Skill and minimal harness API,
without a supplied command/operation mapping. `openProbe` exposes copy-stored
sessions through `probe.open()`, synthetic actual pending wrappers, and
`probe.send` with an explicit modeled confirmation contract. The model performs
direct Skill operations and LIST delivery/settlement through the real facade,
not a reply bypass. `verifyProbe` automatically checks nine records/receipts,
duplicates, sender isolation, three LIST snapshots, cancellation/rejection and
one exact remote ALPHA callback/anchor/result followed by idle. Keep model-authored
scripts/results, both JS hashes, Skill hashes, requested/exposed actual profiles
and limits in PR evidence. Logical p.open stages in Node are simulated cells,
not measured native model re-entries. No live send occurs in either probe.

Two fresh model contexts actually completed the revised canonical and alternate
probes on 29 December 2026: both returned PASS, Node exit 0 and empty stderr.
Coordinator inspected both model-authored scripts: literal typed operations,
three LIST deliveries/settlements through fresh copy-loaded facade instances,
no generic wire parser or reply bypass. The event check in verifyProbe is
**automatic**, not an additional model-interpreted event workflow. Requested
profile was gpt-6.1-sol/xhigh; actual model/effort and token/cache telemetry were
UNAVAILABLE. Logical open stages inside Node are modeled cells only.

| Probe identity | SHA-256 |
| --- | --- |
| Both helpers | `47c44131a745b14bb8df2112715a1b9bfe4f38ba8c2982ae459f99e36daa39eb` |
| Both session facades | `090dc024955d833a320851d680f17cbb5262a4a57be161bc3d4f755b2694b6f1` |
| Canonical Skill | `c1c2ede869ee64fa851acd1b3e32a6c91757ecfcf03ab8044971c0051ac405cb` |
| Alternate Skill | `fdb54204c8b8445876d6b2c8419297ad63dabff7a2b99c8241a3454454522966` |

Two bounded corrections followed those actual model interpretations. A reconciled
stopped cell can bind the next verified turn on the same dispatcher without
losing watches/keys/counter/recovery; pending input, unsettled replies, a running
cell or another dispatcher still refuse. Separately, the cross-realm Error
serializer preserves **all** enumerable nested evidence alongside nonenumerable
name/message/cause fields. Thus a named plain/native error with denial/invalid
in transport.details remains a manual boundary, not a transient retry. Both
changed paths have explicit regressions and independent source rereview.

Protocol interpretation, typed operations, receipts and delivery did not change.
Both original model-authored scripts were deterministically replayed on the final
canonical/alternate fixtures, changing only selected paths/hash assertions; both
replays passed with exit 0/empty stderr. This reuses actual model interpretation
only for unchanged semantics; replay is not a new model run or token measurement.
Final helper is `7f6b324898e4f6e81cb9b41ad35d49e65773a5f0ee624142b286e9bac65b7046`;
final session is `2ac2af4a8f2b3d0020c06aa46214951237986a2955367f671da333a414c2eb20`.
Final canonical/alternate Skill hashes are respectively
`da85ad8a20b4a06858c500f9181236250385d6ed6a68f717bf89ba8787f27350` and
`03da80b0d76f9ca156a6541cc8921eebe6a2b5348bd0e830d69fb9eb4cb0e422`.

## Exact-candidate projections and Windows preparation

Earlier correction receipts use hash-verified VibeVM 1.0.12. The candidate
integrated with #420 uses the reviewed development pin, VibeVM 1.0.15, and accepted Shared Publisher
`7c83caaf9157d4cecac145477177203871205128` against the exact committed candidate.
Both JS files, Skill, inventory/license/empty dependency closure and project/USER
projections are checked. Synthetic 1.2.1 adds an inert projection file so update/
rollback verifies removal of obsolete owned files too. Selected facade observation,
delivery and cross-copy unknown settlement use synthetic reads/modeled delivery.
Retain exact source-bound archives and the provenance report:

```sh
python3 scripts/qualify-notification-dispatcher.py --vibe /absolute/verified/vibe --publisher /absolute/accepted/publisher --revision EXACT_FULL_HEAD --archive-to /absolute/disposable/notification-dispatcher.zip --user-projection-archive-to /absolute/disposable/user-projection.zip --report /absolute/disposable/report.json
```

PM verifies exact source and handed-off archive/helper/session/Skill/script
hashes. For this integrated candidate, use task-local Windows VibeVM 1.0.15 and
its verified official platform digest, matching `toolchain/vibevm-development.json`.
This changes no personal tool or frozen package installation guidance.
One PowerShell 7 action yields one private JSON report:

```powershell
& pwsh -NoLogo -NoProfile -File ./scripts/qualify-notification-dispatcher.ps1 `
  -Vibe 'VERIFIED_WINDOWS_VIBE_PATH' -ExpectedVibeSha256 'VERIFIED_ASSET_SHA256' `
  -ExportArchive 'CANDIDATE_ZIP' -ExpectedArchiveSha256 'HANDOFF_ARCHIVE_SHA256' `
  -SourceRevision 'EXACT_FULL_HEAD' -ExpectedHelperSha256 'HANDOFF_HELPER_SHA256' `
  -ExpectedSessionSha256 'HANDOFF_SESSION_SHA256' `
  -ProofMode split -PreviewScope project `
  -UserProjectionArchive 'VERIFIED_LINUX_USER_ZIP' `
  -ExpectedUserProjectionSha256 'HANDOFF_USER_ZIP_SHA256'
```

Expect exact export/native-content/USER provenance, native project preview/write/
repeat inside the fixture and unchanged transported USER bytes. Both USER preview/
write flags remain false, native_preview_scope project and native USER dry-run path
null. No fallback after refusal and no live personal target. Linux PowerShell
modeled/native process evidence does not establish Windows proof.

## Repeat isolated Windows Desktop qualification

After projection/loader proof verifies, Windows PM owns the authorized live repeat
in disposable conversations/the previously isolated history. Preserve permission
for every sender/recipient/purpose and actual local/remote identities. Never create
a competing canonical dispatcher in shared history, use/reload the working one or
change personal installs. Read each exact selected project/transported USER Skill;
hash-check/cache both siblings once. Native routes/histories/paths stay private.

1. Use the exact shipped delivery invocation and separate settlement in different
   cells, without adapting selection/load code. Match sender/source/anchor/actual
   result and recipient history; record no guard failure or unexpected duplicate.
2. Repeat ND8-E with long active outer interval: original A remains active; LIST
   around +25 s and dynamic PM-B WATCH around +35 s are handled before outer yield,
   B completes/callbacks, LIST around +120 s still shows A, then at least three quiet
   minutes span multiple internal waits without periodic model cells. A later
   completes/callbacks. Verify both histories/anchors and send no ACK.
3. Start continuation C after the old matching result, register from its actual
   fresh work anchor, repeat the identical active watch, and verify only its later
   result triggers one callback with no old-result replay.
4. Separately test inactive-only LIST/UNWATCH and active→inactive inside an already
   held long cell. Keep a nonmatching completed source watched. Queue commands
   while potentially invisible; verify a real `inactive` whole-cell return around
   45 s after detected inactivity, actual pending input in the next cell, cancellation
   and idle without fabricated commands. Distinguish scheduling from native/host/
   model/provider delay. Verify a fresh next window, not an expired-deadline loop.
   If live recovery is unavailable, state that deterministic #409 proof is not a
   new live wait-failure experiment.

Return one coherent report: exact candidate, private selected paths/versions,
source/export/both-runtime hashes, requested/exposed actual profile, timestamped
requests/interruption/return/visibility/handling/reply/callback, model cells/
re-entries, native read/wait/send counts, elapsed/native-wait share and available
uncached-input/cached-input/output usage. Separate cold bootstrap from warm routine
work. Compare like histories/workload/recovery where possible; preserve different
workload observations without universal savings claims. State unavailable metrics
or live proof. Unknown effects require original native/recipient reconciliation,
never blind retry. Qualification stays separate from adoption.

Rollback only the isolated fixture after reconciling pending/unknown effects.
Restore its prior manifest/lock/complete slots and re-project that same scope,
or discard that owned disposable fixture. Verify complete inventory and selected
runtime digests, then clear/reload cached code. Working Dispatcher/personal installs
keep their existing owner authority and remain untouched.

Developer owns source/Standard validation, CI and exact-head Writer handoff;
fresh Reviewer assesses it independently. Windows PM supplies the mandatory live
repeat before full acceptance. The Small Improvements scan still defers #314/#330:
source routing is integrated; remaining actual role/client instruction qualification
needs the respective owners/clients. Preserve existing
[provenance/discoverability](task-409-notification-recovery.md#small-improvements-reconciliation).
