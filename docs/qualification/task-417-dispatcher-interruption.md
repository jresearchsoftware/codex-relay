# Task #417: interruptible hybrid Dispatcher

[Issue #417](https://github.com/jresearchsoftware/codex-relay/issues/417) prepares
`org.jresearch.ai/notification-dispatcher@1.2.0`, protocol 1. Its source baseline
is `5ba1b9651132285c4e692dcfe13623c94704e89c`. The exact result head, checks,
archive hashes and remaining Windows evidence belong to the PR handoff. This
document is the reusable qualification procedure, not a live installation claim.

## Responsibilities and compatibility

The Skill/model owns native command interpretation and permission. The helper
owns constrained operations, verified native item/sender bindings, volatile
state/receipts, paginated history, matching and read-only observation. A narrow
Skill adapter owns one authorized delivery attempt from helper-derived state;
the model verifies the actual native response before settling it. The adapter
does not guess a success schema. An error/unknown response remains paused for
native-attempt/recipient-history reconciliation. No recovery loop resends it.

This responsibility/state-machine analysis was sufficient to choose the smallest
change: retain the existing #409 pump and history logic, remove its wire parser,
and return immediately at the already recognized native interruption. Another
service, persistent queue, parser or model polling loop would add recovery work
without fixing the delayed return from the running cell. The Architect separately
challenged those alternatives and the source/inbox scheduling bounds. This used
familiar adequate methods under the FPF applicability guidance; no unverified
pattern or edition is claimed.

MINOR classification preserves WATCH/UNWATCH/LIST, protocol 1, both watch modes,
source host identity, sender-scoped replies, silent registrations/cancellation,
permission and unknown-effect boundaries. The internal helper API is used only
through the selected version's Skill; never mix a cached older helper with this
Skill. There is no client migration or required personal installation update.
CLI maintenance requiring a Relay Apply is inapplicable to this independent
Skill change, which needs no Relay runtime Apply.

## Source and deterministic evidence

Run the package suite and structural check:

```sh
node --test packages/notification-dispatcher/test/*.test.mjs
python3 scripts/qualify-notification-dispatcher.py
```

The package regressions exercise exact active interruption versus ordinary
timeouts/malformed signals; a synchronous checkpoint and no native call or sleep
after interruption; independent inbox detection; adaptive inactive-only and
mixed observation; quiet loops without model handoff; paginated source/inbox
history; two senders, both modes, sender isolation and cancellation before send;
fresh re-registration after an earlier delivered handoff with old matching
history still present; transient recovery/backoff and a match during recovery;
unknown event/LIST outcomes; and idle exit. Recovery retains verified history
and discards only affected wait cursors. Inactive history rechecks use 1/2/5/10
seconds, with sleep bounded by the next five-second inbox deadline. Mixed waits
cap at 10 seconds, active-only waits at 120 seconds. Native call completion time
and input absent from provider history are outside those scheduling bounds.

The extracted actual Skill delivery cell has separate tests for derived local
recipients, attempt state saved before send, opaque/plain-text/error responses,
unknown-effect refusal, cancellation at the final checkpoint and several handled
pending LISTs. The latter must progress without mutual blocking while retaining
their earlier sender-scoped snapshots. Synthetic sends in these tests prove the
adapter boundary, not the Windows provider's success schema or recipient wake.

## Isolated Skill-only spelling probe

`scripts/notification-skill-probe.mjs` prepares canonical and alternate selected
Skills outside the checkout. The alternate replaces standalone `WATCH` with
`OBSERVE` only in its test Skill and synthetic messages; helper bytes are identical.
The shipped protocol remains WATCH. The harness has synthetic native reads and
modeled delivery only. It exposes no live send or other native capability.

```sh
node scripts/notification-skill-probe.mjs prepare /absolute/disposable/probe
```

Give each fresh model context only its selected Skill path and the harness API,
without a supplied command/operation mapping. It imports `openProbe` and
`verifyProbe`, opens its selected directory, reads actual `inbox.pending` items,
and applies the Skill's constrained operations in arrival order. `probe.reply(id)`
models a LIST reply; `verifyProbe(probe)` asserts nine handling records/receipts,
duplicate registration, sender isolation, three LIST snapshots, cancellation,
rejection of forged routing/malformed JSON, and the exact remote ALPHA callback
with the original anchor and actual result turn. It asserts idle after one
modeled confirmed event. Keep the model-authored operation script and result.

Two fresh contexts actually executed this probe on 29 December 2026: canonical
and alternate both returned PASS, exit 0, empty stderr. Both used literal
constrained calls, not a reusable wire parser. Requested profile was
`gpt-6.1-sol / xhigh`; actual model/effort was `UNAVAILABLE` from runtime evidence.
Their identical helper SHA-256 is
`8706d7f949c1e293b5126c6729bd301f91d86b00b7aa58eddc2ce4ecf2e8b5f8`.
Canonical probe Skill SHA-256 is
`edfe71d4f76b868ec8f3026be7cb0f6918672d399b0a5428bdb3cef3674fab66`;
alternate is `1d91d6166acc4494c36178d78fcc8778cc75d925b7cf3b894d0270dd90c69703`.
The final Skill differs only in the separately tested delivery adapter and its
disposition instructions: pending LIST progress and explicit model settlement
of the actual provider response. Protocol translation, constrained operations,
helper bytes and receipt semantics tested by the probes are unchanged. Reuse
is limited to those unchanged facts. The probes do not qualify the actual
delivery adapter or Windows Desktop; use their distinct evidence.

## Exact-candidate projections and Windows preparation

Use the [existing split qualification](task-409-notification-recovery.md#disposable-package-qualification)
with the updated qualifiers. Linux's hash-verified VibeVM 1.0.12 and accepted
Shared Publisher `7c83caaf9157d4cecac145477177203871205128` export the exact
committed candidate. Native project and USER install/repeat, selected helper,
synthetic 1.2.1 update/rollback, uninstall and package-path projection run only
in disposable storage. Retain the package ZIP, actual verified Linux USER ZIP
with `PROJECTION.json`, and JSON report:

```sh
python3 scripts/qualify-notification-dispatcher.py --vibe /absolute/verified/vibe --publisher /absolute/accepted/publisher --revision EXACT_FULL_HEAD --archive-to /absolute/disposable/notification-dispatcher.zip --user-projection-archive-to /absolute/disposable/user-projection.zip --report /absolute/disposable/report.json
```

PM obtains those exact archives plus this candidate's PowerShell qualifier by
an authorized transport. First verify source head and the handed-off archive,
helper and script hashes. Use the reviewed Windows VibeVM 1.0.12 asset with its
official platform digest. One PowerShell 7 action produces one private JSON
report, with no native USER preview/write and no live Dispatcher reload:

```powershell
& pwsh -NoLogo -NoProfile -File ./scripts/qualify-notification-dispatcher.ps1 `
  -Vibe 'VERIFIED_WINDOWS_VIBE_PATH' -ExpectedVibeSha256 'VERIFIED_ASSET_SHA256' `
  -ExportArchive 'CANDIDATE_ZIP' -ExpectedArchiveSha256 'HANDOFF_ARCHIVE_SHA256' `
  -SourceRevision 'EXACT_FULL_HEAD' -ExpectedHelperSha256 'HANDOFF_HELPER_SHA256' `
  -ProofMode split -PreviewScope project `
  -UserProjectionArchive 'VERIFIED_LINUX_USER_ZIP' `
  -ExpectedUserProjectionSha256 'HANDOFF_USER_ZIP_SHA256'
```

Expect source/export/helper linkage, native project preview/write/repeat inside
the fixture, unchanged transported USER bytes, `native_preview_scope: project`,
both USER preview/write flags false and `native_user_dry_run_path: null`. A
refusal is evidence to diagnose, not permission to fall back to a live profile.
Linux PowerShell modeled process tests do not establish this Windows proof.

## Isolated Windows Desktop sequence

After the projection/loader report is verified, Windows PM owns the authorized
isolated Desktop qualification. Keep the real routing, native histories and
temporary paths private. Use only disposable test conversations and explicit
owner permission covering every test sender/recipient. Do not discover/create
a competing canonical dispatcher in shared live history; use the previously
isolated history or explicitly selected test destination. Never reload or send
to the working dispatcher. Load each exact selected project/transported USER
Skill by full path with its sibling digest, clearing cached code when switching.

1. Bind the real test dispatcher current thread/turn and its inbox. Start source
   A as a long-running authorized task, and take its actual work anchor from
   launch/readback. PM-A sends its marker WATCH. Start the Skill's single pump
   with the long 600-second outer interval and continue waiting on that same
   cell. Record its start time, returned cell identity and native call counts.
2. Around second 25 PM-A sends LIST. Confirm a native interruption returns the
   running cell immediately, then actual pending LIST is read/handled and its
   reply reaches PM-A before the outer yield while A remains active. Around
   second 35 PM-B dynamically WATCHes separate source B with its actual anchor;
   let B complete with its marker. Verify its single callback against source
   and PM-B recipient histories. No ACK. Resume A's original watch unchanged.
3. Around second 120 request a second LIST. Verify A is still present, B is
   absent after confirmed delivery, and PMs' LISTs remain sender-scoped. Leave
   A quiet for at least three minutes spanning multiple internal native waits;
   show no new model-driven cell during that interval. Let A complete around
   second 310 with the exact last-final marker. Verify one callback to PM-A,
   original registration anchor, actual result turn, source host and idle exit.
4. On that same source, start actual continuation C with a **fresh verified work
   anchor after A's result**. Register from C, repeat the identical active WATCH
   once, and retain A's old matching result in history. Read LIST and then let C
   produce its later marker. Verify no replay of A, exactly one callback whose
   registrationTurn is C and whose turnId is the later result, and correct
   sender. Check recipient history for unexpected duplicates, not just sends.
5. Separately exercise inactive-only observation: use a completed nonmatching
   anchor, no active source, and hold the pump with the same long outer interval.
   Send LIST and UNWATCH during adaptive sleep. Measure visibility-to-handling
   against the five-second inbox scheduling bound plus native read completion;
   report provider-invisible delay separately. Confirm cancellation, no callback
   and idle. An active-wait interruption does not prove sleep interruption.

Return one coherent report across these scenarios: exact candidate and selected
paths/versions privately, source/export/helper hashes, tool/profile requested and
observable actual values, timestamped request/interruption/return/handling/reply
and callback observations, outer yields and model re-entries, native read/wait/send
counts, elapsed time/native-wait share, and available uncached-input/cached-input/
output usage with workload/history context. Include unavailable metrics and
missing evidence explicitly. Compare only like workloads; there is no universal
latency or billing claim. Preserve original attempts/recipient history when an
outcome is uncertain; pause it instead of rerunning sends. Qualification is
separate from deployment and independent acceptance.

For rollback, stop only the isolated test conversation after reconciling its
pending/unknown effects. Restore the fixture consumer's prior manifest/lock/
slots and re-project that same fixture scope, or discard that owned disposable
fixture. Clear cached helper bytes and read the selected prior digest before
any further test. Personal installs and the working dispatcher remain under
their existing owner authority; this procedure changes neither.

## Outstanding ownership and small improvements

Developer owns source, package/Relay validation, CI and exact-head Writer
handoff. Fresh Reviewer owns substantive independent assessment. PM owns
Windows projection/Desktop evidence, reserved continuation, integration and
completion. Without that Windows evidence, full Issue acceptance remains
pending; source fixtures cannot substitute for it.

The complete open Small Improvements scan returned only #314 and #330. Their
source routing is already integrated; remaining work is actual role/client
instruction qualification with the relevant owners and clients, outside this
Dispatcher change's effects. Preserve their discovery and existing provenance
in the [#409 reconciliation](task-409-notification-recovery.md#small-improvements-reconciliation).
No additional launch, rollout or source correction is implied here.
