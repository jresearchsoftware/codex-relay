# Notification Dispatcher 2.0.2

`org.jresearch.ai/notification-dispatcher` is an independently versioned VibeVM
flow containing the `notification-dispatcher` Codex Skill. One owner-designated
Windows Local conversation observes authorized work and sends advisory callbacks
to the original local sender. Project and personal delivery use the same authored
`skill/` tree. It has no package dependencies, installation hooks, persistent
subscription store, daemon or automatic restart.

The [Skill](skill/SKILL.md) owns the protocol and operation instructions.
[Installation](skill/references/installation.md) covers explicit selection,
personal/project projection, updates and rollback. Availability never grants
permission to send, launch work, accept a result, merge or close a Task.

## Compatibility

Version **2.0.2** repairs fresh-command cold startup. After a fresh native WATCH
or LIST wakes the designated Dispatcher, inspect the actual pump and volatile
cache, load missing code only from this selected Skill's digest-verified siblings,
and bind the verified current native inbox when state is genuinely absent.
Retained state follows the existing stopped-turn reconciliation without losing
rows or unknown attempts. A fresh authorized watch can proceed independently of
an unrelated lost historical watch; historical sends and subscriptions are never
replayed. LIST describes only the sender's verified current rows, not lost-watch
completion/cancellation. This **PATCH** preserves protocol **1**, both modes,
permission refresh from 2.0.1 and the one-pump design, without an operator reload,
persistent recovery or a promise to wake without new input. The JavaScript
runtime files are unchanged; the canonical Skill owns this startup decision.

Version **2.0.1** repairs the model-owned permission decision: before refusing
WATCH/LIST for unconfirmed scope, verify the latest applicable direct owner
instructions in the originating PM conversation. A direct instruction to use
Notification Dispatcher for an identifiable assignment covers ordinary WATCH,
sender-scoped LIST and its return callback without a second Dispatcher-chat
grant. Verify actual native origin, recipient, route and source anchor; preserve
later restrictions and withdrawals before delivery. Earlier refusals do not
permanently exclude a PM/project. Unverifiable operations remain unconfirmed
with the actual gap. This **PATCH** preserves protocol **1**, consent boundaries,
runtime bytes and supported operator steps. Frozen 2.0.0 remains historical.

Version **2.0.0** adds Native PM automatic bounded sender-scoped LIST after WATCH and
reconciliation of a stopped Dispatcher turn before binding its current turn.
It preserves all PMs' senders, anchors, one-shot events and known unattempted
LIST snapshots. Unknown delivery still needs positive native reconciliation.
Genuine volatile loss uses verified original PM/Coordinator histories and current
notification authority: only outstanding observation may be re-registered by its
original sender; an already completed handoff is read directly without replay.
Client verification and recovery use existing protocol **1** commands; existing
client wire messages and callback payloads remain compatible. This is a **major
package change** because a stopped-turn rebind now requires the explicit
`reconcile()` operation before `bind()`. Relay Native PMs adopt mandatory automatic
LIST/causal verification under #431; other authorized clients retain WATCH-only
use or may opt into that procedure. Existing 1.2.0 Dispatcher operators must
deliberately adopt the new rebind procedure; unchanged wire protocol does not
imply workflow compatibility. This authored version is prepared separately from
publication or installation/adoption.

Version **1.2.0** introduced C2/ND8-E operation and the owner-authorized Windows
corrections in [#417](https://github.com/jresearchsoftware/codex-relay/issues/417)
to 1.1.0, retaining protocol **1**, its unversioned WATCH/UNWATCH/LIST messages
and #409 transient wait recovery. The Windows findings were observed at source
`613939aa39110f00de9d109375c5b946fdb62aff`; this version includes their corrections.
The ordinary client/install path, permissions, source identity, two watch modes,
callback payloads and sender-scoped LIST shape remain. Periodic inactive-only
model returns are a deliberate owner-authorized responsiveness/cost tradeoff;
active quiet observation retains long internal waits. See the scheduling limits
below. No personal migration, new service or persistent store is required.

Notification consent is independent of execution, merge, Apply and PROD authority.
The model resolves the latest applicable verified owner direction for the native
sender, original requester/recipient, route and purpose, including source/anchor
for callbacks where applicable. A work or merge hold does not revoke a scoped
callback grant by itself; an applicable notification prohibition still blocks it.
Native thread requests alone cannot grant consent. LIST retains its sender-scoped
reply purpose, including empty snapshots, without a single source/anchor or a
required PM title. Missing or ambiguous consent pauses the exact pending delivery.

WATCH and UNWATCH are silent. LIST is sender-scoped. Events are one-shot and
clients send no ACK. Unknown send effects stay paused until reconciled against
native evidence. Native sender metadata supplies the return route; message
content never supplies an executable or arbitrary return address. Registrations
are volatile: Native PMs automatically verify WATCH with LIST (at most two LISTs and
60 seconds active verification per episode, excluding native completion delays).
LIST has no request ID; matching origin/rows alone cannot confirm a stale snapshot.
Use a reconciled single-outstanding cycle or native handled-request/reply evidence.
An early/empty/missing reply leaves monitoring unconfirmed, without duplicating
WATCH or delaying work. Recovery permits one fresh WATCH only after original
attempts, current permission and absence of matching handoff/cancellation are
verified. Missing evidence, revocation and unknown sends remain explicit gaps.
Volatility does not impose a time limit: normal timeouts,
budget yields, idle/no-change reads and nonmatching intermediate finals retain
the watch. Code-owned `next(rows)` decisions and bounded backoff keep observation
continuing without hot loops. Transient wait failures retain watches and verified
history, discard affected wait cursors, and retry after 5/10/20/40/60 seconds
with source/inbox checks about every five seconds during backoff. Successful
waits reset the sequence. Denials, invalid requests, unavailable tools, malformed
results and failed or unverifiable source/inbox reads keep their existing error
and reconciliation paths. Observation retries never replay uncertain sends.
Existing transport observations and installed behavior are
recorded in [Task #395](https://github.com/jresearchsoftware/codex-relay/issues/395#issuecomment-8143229693).
Those observations are bounded evidence, not delivery or latency guarantees.

## Source and public inventory

The stable authoring root is `packages/notification-dispatcher` in the source
repository. `publisher.json` is an inert prepared **tree-v1** binding for the
existing Shared Publisher, with an explicit public file inventory. It is not
connected to the Relay automatic release workflow. The package root manifest,
README, MIT licenses/metadata and complete declared Skill are exported; tests,
binding, host paths and transcripts are excluded. Shared Publisher adds its
ordinary `DISTRIBUTION.json` receipt from the exact selected Git source.

The source contribution derives from three owner-supplied files. Input SHA-256:

| File in the original Skill | Digest |
| --- | --- |
| `SKILL.md` | `4bd3986f794b231b6e0cca4133bf3d9bd8d1f1322385e3058e625f5004525b78` |
| `agents/openai.yaml` | `f30426ae8af0f5a5e530ddfad0b98fa7ee18b8052dad3e0831a32c26b3638b4f` |
| `scripts/dispatcher.js` | `b06ecaaeae1de875bc68573bba4601e16178bcf1f2e04f0c4595138ab0148e86` |

The Skill/model owns wire interpretation, field/permission checks and explicit
arrival-ordered translation to constrained operations. Neither JavaScript file
contains a wire parser. `scripts/dispatcher.js` remains read-only. The selected,
hash-verified `scripts/session.js` loads one volatile state snapshot per cell,
batches direct operations with handling-before-receipt, and uses stable local
event keys for selection and cross-cell settlement. Those keys never appear in
callbacks or LIST rows. Its delivery method alone receives a send callback,
checks actual pending input, binds the chosen sender/payload, and records the
attempt before sending. Cancelling event A never falls back to ready event B.
Unknown effects remain paused for reconciliation.

The runtime and read bootstrap are cached once as **code text**. Routine Skill
cells are short fixed calls instead of regenerated read/pump/delivery machinery.
Actual native responses retain model verification; no invented success schema.
Inbox pagination/frontiers, pending native IDs and recovery records remain
volatile. Ordinary timeout/nonmatch loops stay inside active observation.
Canonical native interruption checkpoints synchronously and ends the cell
immediately; actual input is drained only in the next model cell.

All-inactive observation instead returns to the model after **45 seconds of
detected inactivity**, including an active-to-inactive transition within a long
cell. This is the owner-authorized 30–60 s scheduling target, not a delivery SLA.
Source rechecks adapt through 5/10/15 s and normal inbox checks use 15 s, with
identical source pages shared only within one pass. Polls cannot expose a
provider-invisible queue. The earlier five-second polling schedule did not prove
responsiveness. Internal slices/recovery cannot renew the current inactive budget;
after actual model return a new pump starts a new window. Native call completion,
host/model delay and provider materialization remain outside that bound.
Active-only waits cap at 120 s and mixed waits at 10 s; active quiet sources do
not cause periodic 45-second model returns. Recovery retains its five-second
source/inbox checks and 5/10/20/40/60 s retry schedule without replaying sends.

The [source qualification guide](https://github.com/jresearchsoftware/codex-relay/blob/main/docs/qualification/task-417-dispatcher-interruption.md)
separates deterministic traces, actual isolated model translation, native Linux
projections and still-required Windows proof. The same 315-second modeled quiet
window with two same-source watches reduced active source reads 6→3 (no pump
returns), and inactive source/inbox reads 68/63→22/21 with six deliberate inactive
pump returns before cutoff. These are zero-latency scripted observations, not
model tokens, billing or live Windows claims. Documented routine code cells also
shrink, while one-time bootstrap setup grows. New Windows cost/timing remains to
be measured against comparable workloads.
The [MIT license](LICENSE) and metadata apply to the complete package.

## Source checks and release boundary

From a Relay checkout:

```sh
node --test packages/notification-dispatcher/test/*.test.mjs
node scripts/measure-notification-dispatcher.mjs
python3 scripts/qualify-notification-dispatcher.py
python3 scripts/qualify-notification-dispatcher.py --vibe /absolute/path/to/verified/vibe --publisher /absolute/path/to/accepted/shared-governance
```

Use `toolchain/vibevm-development.json` from the selected source revision as the
development tool pin, independently of the Relay product builder pin. The native check exports the
exact committed candidate with the existing Shared Publisher and exercises both
projections using disposable settings, HOME and consumers. Results and
Windows-specific evidence belong to the exact candidate's PR; source checks do
not establish live adoption or recipient wake.
The PowerShell qualification regression uses the real qualifier with modeled
Vibe responses in disposable Linux fixtures when PowerShell is available;
otherwise it reports the unavailable capability. It checks explicit
project-only split independence from USER drift, provenance and containment,
and the retained both-scope conflict guards. This modeled process evidence
does not replace native Windows qualification.
The isolated model fixture in `scripts/notification-skill-probe.mjs` supports
paired canonical/alternate Skill probes through the selected session facade. Its test-only alternate spelling is
`OBSERVE` in place of `WATCH`, with identical helper **and session** bytes; it changes no shipped
protocol. Reports distinguish model translation, deterministic helper checks,
native projections and live Desktop behavior.

The separate `scripts/notification-permission-probe.mjs` fixture exercises actual
selected-Skill/model delivery decisions with synthetic native owner/PM/source
history and real copy-loaded session operations. Its actor reads the selected
Skill and neutral interface, with no supplied permission classification or
expected answer matrix. An offline scorer checks actual attempts, callback
payloads, normalized modeled recipient history, revocation and cancellation.
Seeded ready registrations exercise the delivery boundary, not model registration
or real provider/client wake. Deterministic fixture/scorer tests complement those
model runs. See the [permission qualification protocol](https://github.com/jresearchsoftware/codex-relay/blob/main/docs/qualification/task-417-dispatcher-interruption.md#notification-permission-decision-qualification).

Its `prepare-authority`, `serve-authority` and `verify-authority` modes separately
exercise the earlier command decision. A fresh actor receives the selected Skill,
neutral API, actual synthetic WATCH/LIST input and an earlier history/refusal.
Current originating-PM history is available only through explicit modeled native
reads. The trace links those reads to model-chosen session operations, fresh
sender-scoped LIST snapshots and recipient history. It includes a new direct
assignment grant, absent/quoted and ambiguous authority, later withdrawal,
completed handoff and unavailable history while preserving another project's
subscription. The offline scorer and deterministic reference operations test
fixture integrity; they are not themselves evidence of a model decision.

Before a separately authorized first public release, reconcile the proposed
coordinate and version with the then-current public destination, independently
accept/integrate the frozen source, and use the accepted Shared Publisher under
its source/CI/rights/immutable-tag contract. A public lookup finding no repository
does not prove a name is unreserved. Publication authority, credentials and any
workflow hookup remain separate. Frozen 1.0.0 remains historical; do not edit
frozen 2.0.2 after its first accepted
main integration; later payload changes require a new appropriate version.
The codex-relay product version, Controller, Apply and consumer role adoption are
independent.
