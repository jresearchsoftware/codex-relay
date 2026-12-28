# Task #409: Notification Dispatcher recovery

[Task #409](https://github.com/jresearchsoftware/codex-relay/issues/409) adds
compatible automatic wait recovery in `org.jresearch.ai/notification-dispatcher`
1.1.0. Protocol 1, the two modes, permission checks, silent WATCH/UNWATCH,
sender-scoped LIST and unknown-delivery reconciliation remain the contract.
Source acceptance, package publication and live adoption are separate events.
Exact result heads, checks and platform artifacts belong to the Task PR.

## Recovery and evidence boundary

The existing JavaScript pump owns retries of read-only `wait_threads` failures.
Recognized transport errors and MCP -32000 `Codex app tool request failed`
retain subscriptions, senders, source anchors and verified history positions.
Only affected wait cursors are discarded. Delays are 5, 10, 20, 40, then at most
60 seconds, reset by a successful wait. Source history and the native inbox are
checked about every five seconds during backoff. The bound volatile inbox
retains recovery timing across command handling and helper reloads.

Denied/invalid requests, explicit cancellation, unavailable tools, malformed
results, failed source/inbox reads and unverifiable history keep their existing
error paths. Native adapters preserve the original error evidence. No recovery
path sends messages, repeats assignments or resumes unknown callback/LIST
delivery. Truly lost volatile state still needs manual reconciliation.

The deterministic Node suite uses simulated time and native responses. It
exercises a normal timeout followed by a transport failure and a delayed marker,
the complete repeated-failure schedule/reset across observation slices, both
modes, history-only delivery during a wait gap, dynamic registration and
sender-isolated cancellation during backoff/helper reload, and non-retryable
errors. Independent watches across two senders verify LF/CRLF matching, first
matching answer line, full callback identity/routing, remaining unmatched rows
and no duplicate events. Existing tests retain final inbox cancellation
precedence, per-item command receipts and uncertain send/reply guards.

## Disposable package qualification

Use the existing [Task #402 split path](task-402-notification-dispatcher.md#linux)
with the updated source-controlled Python/PowerShell qualifiers. Linux uses the
hash-verified VibeVM 1.0.12 development pin and accepted Shared Publisher
`7c83caaf9157d4cecac145477177203871205128` tree-v1 export against the exact
committed candidate. The fixtures now select 1.1.0 and use synthetic 1.1.1 only
to exercise update/rollback. The package has an empty dependency closure.

The Python qualifier covers native project and USER install/repeat,
update/rollback, selected helper integrity, uninstall and the package-path
projection without changing Relay's consumer graph. Each selected helper also
executes a simulated repeated-wait-failure/multiline-marker probe. It retains
the exact export ZIP and actual verified Linux USER projection ZIP with
`PROJECTION.json`. The PR handoff supplies their source revision, SHA-256,
export payload digest, native content hash and qualifier script digest.

Windows PM first exercised `-ProofMode split` on candidate
`eb0c447c4e92dab5a8058e9eea39737edf94447a`. Native VibeVM 1.0.12's both-scope
dry-run resolved the real Windows USER directory despite isolated HOME and
refused a locally modified Vibe-owned Skill before projection writes. This is
an observed conflict refusal, not successful Windows split qualification. The
owner preserves that installation and selects the explicit project-only
preview variant below; there is no fallback that ignores a failed check.

Windows PM uses `-ProofMode split -PreviewScope project` with the exact new-head
artifacts. This performs native project preview/write/repeat with containment
checked before projection, and hash-checks/loads the same transported Linux
USER bytes with complete provenance and inventory. It requests no native USER
preview or write. The report states `native_preview_scope: project`, both USER
preview/write flags false, and `native_user_dry_run_path: null`.
The default `-ProofMode split` still previews both scopes and retains native
conflict refusal. `-ProofMode both` retains both previews and containment of
both targets; a project-only preview combined with it is invalid before any
native call. Neither split variant exercises live Desktop callbacks.

The Node qualification regression invokes the real PowerShell script against
modeled Vibe process responses and a disposable conflicting USER fixture. It
checks no USER requests in the explicit project-only variant, native project
preview/write/repeat, required matching Linux provenance, escaping project
refusal, and preserved default/full behavior and guards. This is modeled
Windows USER-resolution evidence on Linux, not native Windows proof. The actual
Linux package/export qualification remains separate. The private JSON report
includes paths; public evidence retains only source/hash identity and the
exercised boundary.

## Small Improvements reconciliation

The complete open `small-improvement` search at preparation returned only
[#314](https://github.com/jresearchsoftware/codex-relay/issues/314) and
[#330](https://github.com/jresearchsoftware/codex-relay/issues/330).
Their guidance is already integrated in the accepted root/role routes and
[Using FPF Library](../using-fpf-library.md). Reuse the
[accepted #328 record](task-328-governed-app-server-team.md#small-improvements-and-installed-follow-through),
the #315 Developer evidence and the prior ordinary Coordinator observation;
this change does not duplicate that implementation.

For this Native assignment, Developer retrieved the complete CMP.14 method at
FPF edition `e63a5140c4c2a88a604bbf739677adb742bd0ecc`, Library snapshot
`20261228T142419Z-a1512aa90c888f51`. Its request-versus-attempt and composed
observation analysis separated safe observation retries from forbidden replay
of uncertain sends, and required cancellation/history checks throughout the
retry gap. Keeping recovery in the existing pump preserves those observations
without shifting work to PM or adding a service. Routine branch/status and
digest readback used direct evidence without a forced method lookup.
Coordinator separately retrieved C.39.QR at that edition to separate source,
platform qualification and integration claims. Fresh independent Reviewer
reported complete CMP.14 retrieval and applied the observation/effect distinction
to its assessment criteria; its eventual exact-head verdict remains separate.
These are bounded Native role access/application observations for #314.
They do not qualify every role, client or future model response. Unobserved
PM, Architect/BigBoss and separate client paths remain discoverable in #314
for representative substantive/simple cases when actually exercised.

For #330, the applicability/challenge source correction is already accepted.
The historical #328 generated-instructions reconciliation was superseded by
the explicit [#407 retirement](../../chatgpt/README.md) of Relay's own generated
ChatGPT Instructions integration. Do not recreate that obsolete live-settings
obligation or infer any installed settings from source. Other consumers retain
their own applicable obligations. PM owns the source Issues' final disposition;
neither this reconciliation nor scheduling alone closes them.

## Remaining ownership

The Developer owns package/Relay checks, exact-head CI and Writer handoff.
Independent Reviewer owns source assessment. PM owns Windows split proof,
guarded integration, applicable post-merge workflows and Project Root refresh.
The PR remains non-closing (`Related to #409`). No package publication, live
installation/reload, consumer change, live messaging experiment or PROD effect
is part of this source result. CLI maintenance requiring an owner Apply is
inapplicable: this independent Skill change needs no Relay runtime Apply.
