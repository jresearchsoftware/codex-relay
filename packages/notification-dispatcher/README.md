# Notification Dispatcher 1.1.0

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

Version **1.1.0** adds compatible automatic recovery of transient native wait
failures to the initial stable 1.0.0 package. Its wire protocol remains **1**:
the existing unversioned WATCH, UNWATCH and LIST JSON messages work without a
handshake. Package SemVer describes the complete delivered contract; it is not
a required message field. The working personal dispatcher can continue serving
old clients while a consumer independently evaluates this package. No migration
of its files or thread is required. Only two watch modes exist: exact terminal
status of one turn, and exact case-sensitive full-line markers in the last final
assistant answer, starting at an anchor turn inclusively.

WATCH and UNWATCH are silent. LIST is sender-scoped. Events are one-shot and
clients send no ACK. Unknown send effects stay paused until reconciled against
native evidence. Native sender metadata supplies the return route; message
content never supplies an executable or arbitrary return address. Registrations
are volatile: loss is acceptable, and PMs check original assignments and register
again on request. Volatility does not impose a time limit: normal timeouts,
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

The source package adds explicit selected-directory loading, command shape
validation, refusal of incomplete item pages, an executable continuous
observation pump with bounded backoff and modeled send-state transitions.
The Skill supplies copyable launch/wait cells: normal slice returns stay inside
the pump, while a confirmed native inbox interruption or new provider-native
current-turn delegation permits command handling. Bound self-read checkpoints
follow native item pagination incrementally with a completed history-item
frontier, preserving pending commands and explicit per-item handling/receipts.
LIST attempt/outcome guards prevent blind duplicate replies, while malformed
native JSON is rejected without watch mutation. Ordinary idle self-reads are
throttled; visible cancellation still precedes ready delivery. Outer yields
cannot guarantee when provider-queued input first becomes visible or promise
indefinite background execution.
The client must keep waiting for a running cell instead of finalizing its turn.
The helper performs only reads; the caller retains permission, native sender
verification, inbox/cancellation reconciliation and the actual send.
The [MIT license](LICENSE) and metadata apply to the complete package.

## Source checks and release boundary

From a Relay checkout:

```sh
node --test packages/notification-dispatcher/test/*.test.mjs
python3 scripts/qualify-notification-dispatcher.py
python3 scripts/qualify-notification-dispatcher.py --vibe /absolute/path/to/verified/vibe --publisher /absolute/path/to/accepted/shared-governance
```

Use the development tool pin `toolchain/vibevm-development.json` (1.0.12),
independently of the Relay product builder pin. The native check exports the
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

Before a separately authorized first public release, reconcile the proposed
coordinate and version with the then-current public destination, independently
accept/integrate the frozen source, and use the accepted Shared Publisher under
its source/CI/rights/immutable-tag contract. A public lookup finding no repository
does not prove a name is unreserved. Publication authority, credentials and any
workflow hookup remain separate. Frozen 1.0.0 remains historical; do not edit
frozen 1.1.0 after its first accepted
main integration; later payload changes require a new appropriate version.
The codex-relay product version, Controller, Apply and consumer role adoption are
independent.
