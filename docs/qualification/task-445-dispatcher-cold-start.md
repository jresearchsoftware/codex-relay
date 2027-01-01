# Task #445 — Fresh-command Dispatcher cold startup

Task: [#445](https://github.com/jresearchsoftware/codex-relay/issues/445).
Execution and review guidance is frozen at accepted source
`88c4eeb5ec682fea7c91e1e5841c659a364ecf6b`. The exact candidate head,
checks, warnings and independent review live in the PR. This document describes
the candidate and its qualification boundary, not a completed Windows result.

## Candidate behavior and compatibility

The package prepares **2.0.2**, a **PATCH** preserving protocol **1**, both watch
modes, sender isolation and the 2.0.1 permission-refresh procedure. No mandatory
operator step is added. A fresh provider-native WATCH/LIST routes through normal
Skill startup without an operator reload prompt. The selected loader reuses
complete cached code, loads missing code through the same digest-verified sibling
paths and never clears `nd.state`. An actual live pump is continued rather than
replaced. A stale guard requires reconciliation of the actual native cell.

Retained state uses the existing stopped-turn reconciliation. With genuinely
absent state, the model verifies the actual current in-progress native turn,
binds only that inbox and explicitly handles fresh commands in arrival order.
Historical quoted commands, WATCHes, LIST replies and callbacks are not replayed.
Unknown prior sends remain unresolved, and cancellation/withdrawal remains
binding. Original PMs separately reconcile lost observation; an unrelated lost
watch does not block eligible fresh work. LIST attests only verified current rows.
No subscription persistence, new command, service, polling schedule or automatic
App wake is introduced.

The smallest sufficient change is to the existing Skill startup and its selected
loader. A new runtime API or recovery service would duplicate existing binding,
observation and effect-settlement responsibilities. Both runtime JavaScript files
remain byte-identical to the accepted baseline; no new model-owned wire parser
or authority evaluator is embedded in code.

## Deterministic evidence

Run from the exact selected checkout:

```sh
node --test packages/notification-dispatcher/test/*.test.mjs
python3 scripts/qualify-notification-dispatcher.py
```

The session regressions execute the canonical Skill's actual loader, fresh bind,
observation, delivery and settlement cells in fresh VMs with copied load/store.
They delete all cached code and subscription state between turns, then process
synthetic native fresh WATCH/LIST input. Both modes invoke the selected helper's
wait boundary while the source is active, send fresh scoped LIST replies and one
callback, settle idle and preserve warm-cache reuse. Historical WATCH/LIST,
cancellation and unknown-attempt material remains outside the new inbox; quoted
assistant commands do not become native input. Code-only loss separately retains
rows, stable keys, unattempted LIST snapshots and unknown sends; those attempts
still prevent unsafe rebind/retry. Existing suites cover completed-result direct
readback, cancellation/withdrawal, permission refresh, pagination, sender isolation,
terminal matching and stopped-turn recovery.

These are actual selected-runtime executions with modeled native reads, waits,
permissions and sends. The fixture supplies explicit model translations and
permission decisions. It does not prove that a live model will choose startup,
load the Skill, resolve consent or wake a native recipient correctly. The real
PowerShell qualifier regression executes in disposable Linux fixtures with
modeled Vibe responses. It performs no personal activation or working Dispatcher
operation. Exact-head CI supplies the applicable conservative Dispatcher/common
check union; it excludes unrelated deployment and installed-runtime behavior.

## Exact-candidate isolated Windows packet

PM owns this remaining acceptance-3 proof. Use the full immutable PR head and
read back the same head before and after the probe. Record the SHA-256 values
reported by the structural qualifier for the selected `SKILL.md`,
`scripts/dispatcher.js` and `scripts/session.js`. Materialize those exact candidate
bytes only into an owned test-only directory, preserving relative paths. Read
the selected Skill explicitly as candidate test data under accepted authority;
leave personal projection and the operating Dispatcher unchanged.

Use a genuinely isolated Windows Local Dispatcher visibility domain with an
owner-designated test Dispatcher, an authorized test sender and synthetic active
source. If the supported client cannot supply isolation, report that capability
gap. Do not select or send traffic to the owner's working Dispatcher. Keep actual
thread/turn identifiers and native transcripts private; use synthetic labels in
public evidence.

1. Establish direct owner permission for the synthetic sender/recipient, source,
   registration anchor and notification purposes. Select the exact candidate
   Skill once as the test Dispatcher's normal operating instruction. Do not add a
   special cold-start/reload instruction to the trigger message.
2. Arrange an idle test Dispatcher with no actual pump and genuinely empty
   volatile code/state. A read-only native check records absence without loading,
   initializing or clearing anything. Keep any historical test commands/results
   as history, never feed them into a new blank inbox.
3. From the original authorized sender, send ordinary protocol-1 WATCH for the
   active source followed by LIST. The new native request alone must wake the
   test Dispatcher. Verify selected digest-checked runtime loading, actual current
   turn binding, native inbox handling and a causally fresh sender-scoped
   `watching` snapshot. An empty snapshot does not settle lost historical watches.
4. While the source remains active, record an actual native `wait_threads` call.
   Complete the source with the exact selected final-answer marker. Verify one
   unchanged helper callback to the original recipient with the actual matched
   result turn and original registration anchor, then settled idle.
5. Reconcile test recipient/Dispatcher histories and attempts: exactly one fresh
   LIST reply and one matching callback, no historical send or blind retry. State
   what historical test material was present and any limits of that observation.
   Clean up only the owned isolated test state/threads; preserve all real watches.

Return one coherent report with exact head and Skill hashes, actual client and
observable profile, startup/binding evidence, LIST causality, native wait,
recipient/result counts, no-replay evidence and cleanup. Source fixtures and the
prior thread-local live smoke cannot replace this exact-candidate evidence.
Until PM supplies it, Windows acceptance and final independent approval remain
pending. No merge, closure, release, rollout, shared infrastructure/ACL change,
consumer mutation or real notification is performed by Debian qualification.
