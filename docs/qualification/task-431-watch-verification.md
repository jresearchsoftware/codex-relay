# Task #431 — WATCH verification and observation recovery

Task: [#431](https://github.com/jresearchsoftware/codex-relay/issues/431).
Execution/review guidance is frozen at accepted source
`c9f82e46b6cd73491cec1e9f6a7eb62066c57419`. This is source preparation under
Native Standard. It performs no installation, live Dispatcher interaction,
existing-watch change, merge, rollout or Issue closure.

## Candidate contract

The candidate authors `org.jresearch.ai/notification-dispatcher@2.0.0`, with
protocol **1** unchanged. Native PM clients send WATCH followed automatically by
sender-scoped LIST. Verification distinguishes sent, confirmed observation at a
causally verified snapshot, already completed handoff and unavailable/unconfirmed
monitoring. It permits at most two LISTs and one reconciled recovery WATCH within
one 60-second active verification episode, including recovery's LIST in that
two-request budget. Native completion/provider latency is outside the budget;
silence never starts a new retry episode or proves non-delivery.

Other clients retain WATCH-only use; adopting enhanced verification is their
choice. The major version reflects the changed Dispatcher rebind procedure:
`reconcile()` must drain the terminal old inbox before `bind()` accepts the
verified current turn. Unknown sends block that transition. Known unattempted
LIST snapshots retain their original recipient and content across it. This
supersedes the provisional minor-version forecast; wire compatibility alone did
not account for the whole model/operator contract. Source version, package
publication, installation and live adoption are separate facts.

LIST has no request ID in protocol 1. A verified clean single-outstanding cycle
can establish causality. With unresolved older replies, inspect the native LIST
request item, its explicit `snapshot` handling after WATCH and the exact reply
selection/native send to the original PM. Correct origin, matching rows or late
arrival alone cannot establish freshness.

The implementation reuses the existing read-only helper and copy-loaded volatile
session, with explicit model-owned wire translation and authority decisions. It
adds no wire parser, persistent store or notification service. A fresh empty
runtime cannot reconstruct old registrations. Recovery requires verified original
histories/current permission, while matching completed work is read directly.
Unknown event delivery cannot be erased by cancelling: UNWATCH stays pending
until the attempt is reconciled, then cancellation precedes any retry.

## Deterministic evidence and limits

Run the selected candidate, without activation:

```sh
node --test packages/notification-dispatcher/test/*.test.mjs
python3 scripts/qualify-notification-dispatcher.py
git diff --check
```

`session.test.mjs` executes the actual Skill's cached loader, client WATCH/LIST,
observation, delivery and settlement cells in fresh VMs with copied load/store.
Its added cases exercise:

| Case | Executed boundary |
| --- | --- |
| WATCH transport succeeds or throws | Actual shipped client cell issues WATCH then sole-shape protocol-1 LIST; no WATCH replay or observation claim |
| PM A confirmed; PM B WATCH unprocessed during binding change | Old inbox drained; A retained; B handled under original native sender; old empty B snapshot preserved; fresh B LIST contains B only |
| Marker during recovery and current UNWATCH | Ready event keeps source/registration identity; fresh current-turn inbox checkpoint processes cancellation before any send |
| Old turn/item pagination, missing history or wrong identities | Complete stopped inbox read; invalid history leaves stored state unchanged and blocks transition |
| More than one elapsed Dispatcher turn | Drain all intervening terminal turns in chronological order across turn/item pagination; retain WATCH/LIST sender isolation and honour UNWATCH before callback |
| Unknown callback or LIST send | Attempt saved before send, stays unknown, blocks rebind and replay |
| Genuine volatile deletion | Entire runtime deleted; source B completed result read directly; only verified outstanding A is freshly registered; sender spoof rejected and no callback replay |
| UNWATCH with unknown callback | Unknown evidence retained; pending cancellation wins after positive non-delivery settlement |

Existing package tests retain exact marker/final/source identity, idempotency,
sender isolation, cancellation, revocation/permission decisions, transient wait
recovery and inactive visibility behavior. Permission probes use synthetic
histories; their deterministic scorer checks the delivered callback/recipient.

Native reads, owner directions and sends in these fixtures are synthetic or
modeled. The loss test really deletes the volatile runtime, but its driver supplies
the policy decision that the original histories/authority are verified. It does
not establish that an actual model will infer permission, recover history or
classify stale replies correctly. Package structural checks prove selected bytes
and hashes, not installed behavior or recipient wake. PowerShell package fixtures
use disposable modeled Vibe responses, without touching an installation.

Full ordinary exact-published-head CI is required because the local Native
workflow guidance changes. The PR records the full result head and reconstructible
run/job evidence, selected scope, skip reasons, warnings and remaining gaps. This
document does not assert a check result before that evidence exists.

## Exact-head isolated Native qualification packet

PM uses the final full head from the published PR and verifies the same head
before qualification and before returning evidence. If it changes, reconcile
affected proof. Read these exact candidate files as test data under accepted
execution authority, without installing or activating them in the working client:

- `packages/notification-dispatcher/skill/SKILL.md`
- Its sibling `scripts/dispatcher.js` and `scripts/session.js`
- `docs/codex/native-workflow.md`

Record SHA-256 for all three selected Skill files from that exact head; the
structural qualifier above reports them and checks both runtime hashes against
the Skill loader. The PR/handoff supplies the full immutable head alongside these
digests. No real private routing IDs or native transcripts enter public evidence.

The required contour is an actually isolated Windows Local client visibility
domain with one explicitly designated test `Notification Dispatcher`, two
independent native PM threads and synthetic Coordinator sources. Discovery must
find the unique designated test Dispatcher through the supported Skill path.
An extra identically titled thread visible beside the owner's working Dispatcher
would create ambiguity; do not bypass discovery or rename/change the working
one. If the supported App cannot supply genuine isolation, report that gap and
stop that portion. No working Dispatcher traffic or installation change is
authorized by this packet. No new direct RPC/CLI transport substitutes for an
unavailable supported native create/send operation.

Keep actual routes privately in those isolated test conversations. Public labels:

| Role | Synthetic label |
| --- | --- |
| Original requester A / B | `pm-a` / `pm-b` |
| Dispatcher old/current turns | `dispatcher-old` / `dispatcher-current` |
| Source A / B and starting work turns | `source-a` / `source-b`, `work-a` / `work-b` |
| Matching result | `handoff-a` / `handoff-b`, final standalone `RELAY_HANDOFF` |

Exercise the actual candidate Skill/client/model path in this contour:

1. Both PMs read the exact selected Skill and current authority covering their
   own synthetic sender/recipient/source/purpose. PM A sends WATCH; verify it
   automatically sends LIST, receives a causally fresh sender-scoped snapshot
   and reports confirmed observation while original work proceeds independently.
2. Leave PM B's WATCH unprocessed across a real Dispatcher binding change.
   Include an old ready or delayed/empty LIST reply. Reconcile the original cell,
   drain its stopped native inbox, explicitly handle pending items, bind current
   turn and prove A survives with original sender/anchor. B uses its bounded
   follow-up LIST and confirms B, without duplicate WATCH or cross-PM rows.
3. Materialize the exact matching marker during reconciliation. Read the actual
   completed result; no replacement registration or callback replay. Independently
   introduce a current-turn UNWATCH before ready event delivery and prove the
   fresh pre-send checkpoint gives cancellation precedence.
4. In the isolated test Dispatcher, genuinely lose its volatile runtime with A
   outstanding and B already completed. Preserve original native histories. A
   recovers only after positive attempt/authority/cancellation reconciliation,
   from its own original sender/anchor, then verifies by LIST. B directly reads
   its completed source result without registration or duplicate callback.
5. Exercise ambiguous WATCH and callback/LIST outcomes, explicit cancellation and
   notification revocation, missing/unverifiable history, a stale matching LIST
   and forged/other-PM sender evidence. Observe explicit gaps, bounded effort and
   no blind resend, resurrection, task redispatch or inferred authority.

Return one coherent report with exact head/Skill hashes, actual supported client
operations, requested versus observable runtime profile, each scenario's actual
native inputs/outputs and attempt/recipient/result counts, causal LIST evidence,
limits and cleanup. Publish only synthetic labels and aggregate observations.
Keep private history references in the original PM conversation for attributable
readback. Dispose only of owned isolated test threads/state; do not cancel or
migrate real watches.

The present Debian execution exposes native read/list/wait but no supported native
create-thread/send-message interface. It also cannot establish an isolated
Windows visibility domain. Actual two-PM Native client/model qualification and
Windows recipient wake therefore remain **unperformed**, requiring PM's supported
isolated contour. Deterministic regressions and CI do not close this gap. Required
qualification gaps remain visible for independent non-approving assessment.

## Independent-review correction

The initial source head `8bfc3a65a46d7a3a15659962fcf1b8caca971013` drained only
the originally bound terminal turn. Independent review reproduced an unprocessed
UNWATCH in an intervening terminal turn being skipped before binding the newest
turn, allowing an unwanted callback (P1; #431 required behavior 2/3). The corrected
reader drains the old tail and every intervening terminal turn, oldest first,
with complete item pagination, sender/identity checks and receipt reuse. Missing
or active intermediate history stops transition. A three-turn regression includes
intermediate WATCH/LIST/UNWATCH, repeated reconciliation and separate PM replies;
cancelled A receives no event while B remains independently deliverable.
