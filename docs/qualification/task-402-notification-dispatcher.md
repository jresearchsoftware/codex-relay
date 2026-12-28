# Notification Dispatcher candidate qualification

This procedure supports [Task #402](https://github.com/jresearchsoftware/codex-relay/issues/402).
Use the exact PR head, exported receipt and artifact hashes from its durable
handoff. Current execution status, actual results and outstanding evidence belong
to that PR. Candidate instructions remain test subjects under independently
accepted Relay guidance. The working personal Skill and dispatcher stay intact.

## Design and responsibility

The smallest sufficient design retains one read-only helper and protocol-1
messages, with one authored Skill under the independent package. Native VibeVM
owns resolution/projection, the caller owns permission and native sends, and the
PM owns verification of the original work. No custom installer, return-address
registry, durable subscription store, daemon or automatic restart is introduced.
Ordinary boundary allocation and counterexample tests settle this choice; an
additional FPF method lookup would not change the selected mechanism or evidence.

The package-path development opt-in keeps the Relay root graph and Native roles
unchanged. VibeVM 1.0.12 rejects package-role `[[skill]]` on a project-only
manifest; use the supported package manifest instead. Versioned distribution,
source acceptance, public release and live consumer adoption are distinct.
The prepared tree-v1 binding is inert and the dependency closure is empty.

## Continuing observation correction

The owner reported two premature live suspensions: an active source was paused
after two ordinary long no-event waits, and an intermediate completed turn
without the marker was followed by idle/no-change reads that led to a pause and
a missed marker more than 27 minutes later. These are reported live failures,
not evidence that the baseline helper itself expired a watch. At `33f0261`,
helper-only timelines retained `watching`, but the Skill explicitly told the
model to pause unresolved watches after repeated immediate empty returns. Such
returns also lacked code-owned backoff. That prose/continuation boundary is
corrected rather than claiming a nonexistent helper timeout-to-pause transition.

The first correction supplied `next(rows)` and backoff. The owner then observed
both selected forms at `41e05a3` end dispatcher turns with active marker watches
after two/three normal resume slices. An active exact-turn source sleeping for
120 seconds also outlived the project dispatcher's three slices (52 seconds),
with no callback. A separate USER exact-turn callback succeeded, but did not
qualify the failing continuation boundary or that complete candidate.

The correction moves routine continuation above `run` into one awaited,
executable `pump`. Budget yields, timeouts, source attention, empty/no-change
reads and intermediate finals remain inside that call, with bounded backoff.
It returns only for delivery, a real error, a genuine native inbox interruption,
or no observing/ready rows. No TTL or count-based expiry is added. The Skill
supplies complete copyable functions.exec and functions.wait cells and forbids
assistant finalization while a pump cell or observing watch remains. Executable
suppression of routine slice returns is testable in code; compliance with the
running-cell wait protocol remains a model/client boundary requiring Windows
observation. Actual read/evidence errors and unknown sends retain their separate
pause/reconciliation behavior. All registrations remain volatile.

The Windows PM confirmed that a native incoming UNWATCH interrupts wait_threads
with the parsed response `{"message":"Wait interrupted by new input.","timedOut":false}`
and no wake/polls fields, followed by the actual delegation in model context.
That typed control response preserves the working active-source path. At
`1151fc8`, active UNWATCH worked in both selected forms, but idle waits returned
in 24–70 ms even with afterCursor. LIST/UNWATCH delegations were visible in the
current dispatcher turn while no wait interruption arrived, including a LIST
pending more than 40 seconds. An event release later allowed cancellation, but
did not recover that missed LIST. Wait interruption alone is insufficient.

Later `387eec5` Windows observation found a different provider boundary: LIST
sent around +35 seconds and UNWATCH around +100 seconds were absent even from
external full-pagination thread reads for more than 220 seconds. They appeared
around the first 300-second outer exec/wait yield, without a source event. The
USER fixture processed both correctly. The PROJECT fixture replied twice to
one LIST; its actual outbound UNWATCH JSON was malformed, so its later event
does **not** prove a valid cancellation regression. These facts supersede any
earlier interpretation of that particular fixture as ignoring a valid cancel.
Previous separate valid-cancel observations retain only their own scope.

Repeated full self-reads also grew to 646–694 scanned items after 27 idle waits.
The pump now reads its explicitly bound current dispatcher turn with
includeOutputs:true, throttling ordinary idle/backoff reads to five-second
intervals. Entry, genuine native interruption, ready return and explicit
pre-send checks force a fresh read. It follows the actual native
turn.nextItemCursor and flat threadId/turnId/items/nextItemCursor continuation
shape, checking the binding and complete delegation outputs throughout. Only
provider-native functionCallOutput items with codex_app/send_message_to_thread,
stable item IDs and the complete native delegation wrapper are returned as
pending inbox. Ordinary tool results and source/assistant content are not commands.
After the initial complete scan it stops older pagination at a known stable
history item frontier. The frontier advances across completed dynamicToolCall
self-read items as well as native delegation outputs. Newest chunks contain
chronological items; older new chunks are merged before newer ones. Immutable
ID/type/provider/tool identity is distinct from mutable lifecycle metadata.
The retained pending-command queue and receipts are independent of this
frontier: advancing reads never acknowledges or forgets an unhandled command.
Only exhaustion of the actual older pages without the known frontier, or
conflicting identity, reports true history loss for reconciliation.
The helper returns all pending items; reading never acknowledges processing.
The model verifies each actual outer sender and uses per-item handleInbox for
the exact native JSON input. Malformed JSON is recorded as rejected without
watch mutation. Repeated handling returns the same record; LIST snapshots and
beginReply/settleReply guard the one native reply attempt before send. Unknown
reply effects require reconciliation, never blind replay. Only then may the
model receipt that ID, including initially visible commands. These receipts
are local cache bookkeeping, not protocol ACKs. Duplicate IDs deduplicate only identical
evidence; conflicting IDs, truncation and incomplete pagination fail visibly.
Source marker reads use the complete latest final in the newest item chunk;
an older-item cursor alone does not make that final incomplete. If no final is
present, they follow supported older item pages with source thread/turn identity
and cursor/completeness checks until the latest final is found or items are
exhausted. A newer nonmatching or truncated final never falls back to an older
matching final. Native JSON is data; watched histories
never become a command channel. No callback address is inferred from payloads,
and the cache is not a live channel between running cells.

Pending cancellation visible at the checkpoint precedes ready delivery. There
is no atomicity claim for arrivals after the last check. Both launch and wait
cells request a bounded 60000 ms yield, while the
poll/backoff checkpoints stay short. A host may cap/yield earlier; the model
must continue waiting for that exact running cell. This is not a guarantee of
indefinite execution or an input-delivery SLA. Provider-invisible queued input
cannot be discovered by a source helper; observed yield-time materialization
does not establish a guaranteed timing contract. One earlier PROJECT retry finalized around 131 seconds and
also had a failed native wait later reported as App read failed; causal ordering
is unknown. A separate USER callback/wake succeeded after 185 seconds. Preserve
these as scoped observations, not proof that the failed wait was normal or that
the complete candidate passed. Real read failures require error disposition and
reconciliation; they are never converted to routine resume or silent expiry.

Deterministic regressions keep a single pump pending through three ordinary
slices of a 120-second exact-turn source, through 33 minutes of active waits,
and through 28 minutes of idle/no-change reads after an intermediate final, all
through eventual one-shot delivery. Active and idle inbox interruption cases
exercise cancellation/replacement and resumed delivery. Existing regressions
also cover 400 immediate empty, timeout and stale-completion wakes per shape.
These are simulated elapsed times, not claims of a live Windows soak. Temporal
counterexamples and responsibility allocation settle this bounded choice;
additional FPF method retrieval would not change it.
Additional regressions cover immediate idle waits with LIST and UNWATCH arriving
during backoff after 45 seconds, active registration between waits, all-item
processing/explicit receipts, real item pagination, truncation/identity errors,
visible cancellation against ready delivery, and failed native waits without
duplicate callback or automatic retry.
The growing-history regression advances 200 checkpoints through thousands of
completed tool items: after the initial six-page scan, ordinary checkpoints
take one page and a 250-item burst takes three. Pending LIST/UNWATCH order is
retained across those frontier advances; true loss exhausts older pagination
and preserves pending state. Separate tests reject malformed cancel JSON with
no mutation and guard duplicate/unknown LIST reply effects.

## Linux

Use the hash-checked development VibeVM 1.0.12 binary and accepted Shared Publisher
source `7c83caaf9157d4cecac145477177203871205128` in disposable storage. From the
exact committed candidate, run:

```sh
node --test packages/notification-dispatcher/test/*.test.mjs
python3 scripts/qualify-notification-dispatcher.py --vibe /absolute/path/to/verified/vibe --publisher /absolute/path/to/accepted/shared-governance --export-to /absolute/disposable/export --archive-to /absolute/disposable/notification-dispatcher.zip --user-projection-archive-to /absolute/disposable/user-projection.zip --report /absolute/disposable/report.json
```

The qualifier invokes the existing Shared Publisher tree-v1 exporter against
exact Git blobs. It does not publish. It checks the public inventory, license,
helper digest and empty closure; native install, listing, both scopes, repeat
projection, a synthetic future patch update and rollback, selected-copy drift
refusal, uninstall and Relay's package-path projection. Synthetic 1.0.1 is only a
local fixture, never a proposed or published release. The deterministic ZIP and
receipt identify the candidate for a separate Windows check.
The second ZIP contains the actual verified Linux native USER projection plus
`PROJECTION.json`: exact source/export/native-content identity, pinned tool
digest, observed user install/repeat and every copied Skill file hash. It
contains no host paths or native activation state. It is a verified transport
copy for a disposable Windows fixture, not a Windows user installer.

Run all applicable complete Relay candidate checks under CONTRIBUTING. For
ordinary Standard runs, retain the exact skip inventory and obtain mandatory
complementary coverage on a capable authorized executor; do not call skips PASS.
The eight native-root Node cases can be selected in a disposable Linux source
copy with Node 22 using this one command **as an already authorized root user**:

```sh
node --import ./consumer/test-support/consumer-env.mjs --test --test-name-pattern='App Server settlement shares the deployed Writer mutex|generated package staging and atomic replacement|root Writer collects worker-private|private-mode source survives failed publication|declared aliases require the protected root owner|distinct Linux UIDs preserve private|a read-only trusted scratch filesystem' controller/test/admission-control.test.mjs controller/test/generated-package-collection.test.mjs controller/test/privileged-collection.test.mjs controller/test/serial-pool-compatibility.test.mjs controller/test/worktree-observation.test.mjs
```

These cases exercise existing Controller mutex/collection/recovery/alias and
cross-UID/mount boundaries. This package changes none of those implementations
or deployment inputs. Its new installation/selection behavior runs without root
in the native package fixture above. Judge complementary coverage by the actual
changed boundary under CONTRIBUTING; a skipped root case is not a dispatcher
PASS or an automatic new package gate. Existing exact-head CI separately runs
the numeric-UID sandbox-cleanup proof, paired Project Root refresh and the
disposable installed-runtime proof. Those exercise their stated boundaries;
do not equate them with literal execution of the eight selected Node cases.

The first observed Standard run lacked `/etc/ssl/openssl.cnf`; its public
`/usr/lib/ssl/openssl.cnf` symlink was dangling. The synthetic certificate tests
explicitly provide their subjects, algorithms and extensions. An isolated
`OPENSSL_CONF=/dev/null` process configuration can exercise those fixtures
without host changes. Record the initial failure, reproduction, configured rerun
and actual result. This proves these explicit synthetic cases, not a system
OpenSSL configuration or production TLS installation.

## Windows native projection and loader

The Windows PM obtains the exact candidate ZIP and source-controlled script
through its authorized transport. Verify the Windows VibeVM **1.0.12** asset
against that platform's official distribution-manifest digest, independently of
the Linux musl pin. Substitute actual verified values from the handoff in this
single PowerShell 7 invocation and return its one JSON report privately. This
owner-selected split proof keeps all actual Windows writes inside the fixture:

```powershell
& pwsh -NoLogo -NoProfile -File ./scripts/qualify-notification-dispatcher.ps1 `
  -Vibe 'VERIFIED_WINDOWS_VIBE_PATH' -ExpectedVibeSha256 'VERIFIED_WINDOWS_ASSET_SHA256' `
  -ExportArchive 'CANDIDATE_ZIP_PATH' -ExpectedArchiveSha256 'CANDIDATE_ZIP_SHA256' `
  -SourceRevision 'EXACT_FULL_PR_HEAD' -ExpectedHelperSha256 'HANDOFF_HELPER_SHA256' `
  -ProofMode split -UserProjectionArchive 'VERIFIED_LINUX_USER_PROJECTION_ZIP' `
  -ExpectedUserProjectionSha256 'HANDOFF_USER_PROJECTION_ZIP_SHA256'
```

The script checks tool/archive hashes, exact source receipt and all exported
bytes, including the separate USER projection provenance and its byte equality
with the candidate's declared Skill. Native VibeVM previews both Windows scopes,
then performs and repeats **project-only** installation after checking that
target remains inside the disposable consumer. The actual verified Linux USER
projection is extracted unchanged into a separate disposable fixture and its
selected sibling is checked/read there. This is Desktop execution material from
a real user projection, not a native Windows USER write or receipt. The report
explicitly states `native_windows_user_write_performed: false`.

`-ProofMode both` requires **both native preview destinations inside this
script's actual generated taskRoot**. An isolated OS account/profile alone is
not sufficient. It refuses before applying either scope when any native target
is outside that exact root. The guard is not relaxed and split mode
never calls native user apply. Both modes keep the fixture for the next
authorized observation and leave the current client environment and working
personal installation intact. Return the report privately: its temporary paths
and real user dry-run target are not public evidence. Publish only source/hash
identities, destination shape, actual proof boundaries and limitations.

### Pinned native user-target limitation

Windows testing found that `HOME`, `USERPROFILE`, `CODEX_HOME`, `VIBE_SETTINGS`,
`VIBEVM_HOME` and `VIBEVM_SHELL_HOME` did not redirect the native user target.
This agrees with VibeVM 1.0.12 source
[`98a9716d93ec9a9f3ea07084c0f9a370df38466e`](https://github.com/vibevm/vibevm/tree/98a9716d93ec9a9f3ea07084c0f9a370df38466e):
[`SkillInstallArgs`](https://github.com/vibevm/vibevm/blob/98a9716d93ec9a9f3ea07084c0f9a370df38466e/crates/vibe-cli/src/cli/skill.rs)
offers source `--path` and `--scope`, without a destination/home override;
[`install`](https://github.com/vibevm/vibevm/blob/98a9716d93ec9a9f3ea07084c0f9a370df38466e/crates/vibe-agent-projection/src/pkgskill/projection/operations.rs)
uses ambient
[`Agent::skills_root`](https://github.com/vibevm/vibevm/blob/98a9716d93ec9a9f3ea07084c0f9a370df38466e/crates/vibe-agent-projection/src/agents/ambient_paths.rs),
whose Codex user case calls `dirs::home_dir()` and appends `.agents/skills`.
Injected-home helpers belong to the separate lifecycle deploy lane, not this
CLI's supported options. A distinguishing safe probe is `--scope both --dry-run`:
changing `--path` changes the project destination, not the OS user destination.
Do not bypass the guard or write to the real profile to complete a candidate
test. Native Windows USER installation remains unperformed in split proof.

VibeVM 1.0.12's Linux user target is `~/.agents/skills`, whereas the legacy pilot
uses `~/.codex/skills`. Read back Windows's actual target. Native projection and
listing prove neither Desktop discovery/precedence nor helper execution inside
a Codex functions runtime. Linux pwsh proves only script mechanics.

## Windows Desktop callback

### Read-only source-pagination correction check

Independent review of `b4fd479` reproduced F1: 99 ordinary tool items plus a
complete newest final with an older-item cursor falsely paused a marker watch.
That was normal pagination, not true answer truncation. This correction changes
only source-final inspection/item paging and its digest/tests/guidance; pump,
inbox/frontier, command/reply/send and wire behavior retain their prior bodies.
The four assisted `b4fd479` callback observations qualify only that unchanged
transport; they are not renamed as new-head callback attempts.

For each new selected installation, first use its exact Skill loader and digest
to populate nd.code in the authorized Windows PM runtime. Then run this cell
with private real host/thread/anchor/marker/sender values from native context.
It uses the existing bounded run API for one observation pass, permits only
read_thread, creates no thread, binds no PM inbox and sends nothing:

```js
const calls=[]
const nd=(0,eval)(load('nd.code'))(async(name,args)=>{
  if(name!=='read_thread') throw Error('Read-only source probe')
  const call=tools.mcp__codex_app__read_thread??tools.codex_app__read_thread
  if(typeof call!=='function') throw Error('Native source read unavailable')
  const raw=await call(args)
  const result=typeof raw==='string'?JSON.parse(raw):raw
  if(result.isError) throw Error('App source read failed')
  const value=result.content?JSON.parse(result.content[0].text):result
  calls.push({threadId:args.threadId,turnCursor:args.cursor??null,itemCursor:args.itemCursor??null,
    turnId:value.turnId??null,itemCount:value.items?.length??null,
    turns:value.turns?.map(t=>({id:t.id,status:t.status,itemCount:t.items?.length,
      olderItems:!!t.nextItemCursor}))??null})
  return value
})
const rows=[]
nd.command(rows,'VERIFIED_LOCAL_SENDER_ID',{action:'WATCH',hostId:'SOURCE_HOST',
  threadId:'SOURCE_THREAD',turnId:'ANCHOR_TURN',mode:'marker',markers:['EXACT_MARKER']})
const reason=await nd.run(rows,0)
text({reason,rows,sourceCalls:calls.length,itemPages:calls.filter(c=>c.itemCursor!==null).length,calls})
```

First choose an already completed real source turn with more than 100 items and
the exact marker in its complete last final. Expect deliver/ready and the actual
event/source/registration correlation, not an Incomplete answer pause caused by
its older cursor. A complete final in the newest chunk needs no older item read;
otherwise record the actual item-page calls/identity checks. Second choose an
existing nonmatching paginated intermediate: with no later matching turn visible
expect resume/watching and .last advancement; when an existing later exact-marker
turn is visible, expect that later event while preserving the original anchor.
Use available historical turns; do not write source messages to manufacture a
fixture. Return results and call counts privately. Older-matching/newer-nonmatching
finals, true clipping, missing continuation and conflicting thread/turn/cursor
failures retain deterministic coverage when no existing live fixture supplies
them. Status-only exact-turn observation does not need item-history reads.

Historical loader clarification: the earlier W2 Unexpected identifier 'output'
after a matching file hash has unknown cause and unknown failing output budget.
The PM independently repeated the same `b4fd479` selected sibling loader at the
default command budget: 16433 characters/4109 tokens, no truncation, eval returned
a function. A default-loader defect is not established; no loader code change
is part of this source-pagination correction.

After the projection/loader check, the authorized Windows PM owns the fresh
Desktop proof. Use separate synthetic source/receiver/dispatcher fixtures and
the candidate's exact full Skill path. Keep private native IDs and histories
outside source/GitHub. Never send these probes to the working dispatcher.

Do not create a second canonical `Notification Dispatcher` in a shared live
history: it would make existing clients' unique discovery ambiguous. With a
separate isolated history, canonical naming/discovery can be exercised normally.
Otherwise use a uniquely titled test dispatcher and an explicit native fixture
binding solely for the callback probe. Record that limitation. Unchanged unique
paginated discovery remains supported by the exact #395 observations and the
automated helper tests; this probe does not claim a fresh global-discovery check.

Explicitly load the selected projected Skill and verified sibling in the
fixture's functions runtime. With permission covering these synthetic routes,
use the existing unversioned commands and native sender metadata. Check silent
WATCH/UNWATCH, a sender-scoped LIST, cancellation, one exact-turn terminal event
and one exact final-line marker event after an intermediate/partial line. Let
the receiver's previous turn finish; verify the fresh native callback against
the actual source and original local sender, with no PM-to-dispatcher ACK.
Use the native Windows project projection and transported verified Linux USER
projection as the two explicitly selected inputs for helper execution; a native
callback through each can reuse the same bounded fixture sequence. Identify the
USER input as transported bytes, not a native Windows user installation.
Use the complete pump launch cell and functions.wait protocol from the selected
Skill. Exercise an active exact-turn source across multiple ordinary slices
(including the prior 120-second/three-slice counterexample), and idle/no-change
observation after an intermediate final before a later exact marker. The pump
must remain running through routine slices; the dispatcher must not finalize
before eventual delivery. Interrupt both active and idle observation with native
UNWATCH, inspect the genuine inbox return, then cancel/replace and resume the
pump. Check bounded backoff and no duplicate callback. Do not pause because of
wait count or elapsed time. Record actual durations and running-cell lifecycle;
the deterministic long-duration cases do not substitute for this Desktop
helper/native sender proof or claim a live 28-minute soak.
The copyable adapters normalize a raw JSON string before handling MCP content
or a direct object. This matches the observed codex_app__read_thread return
form as well as the existing mcp__codex_app__ alias. Their regression executes
both actual Skill snippets with both aliases and all three result forms,
including native error propagation. Do not equate an available tool name with
a particular return wrapper.
Include LIST followed by UNWATCH while an idle wait returns immediately, and a
registration during active backoff/between waits. Read back the current native
turn binding, pending stable item IDs and explicit post-processing receipts;
check that every command is handled once and that a visible cancellation blocks
the pending callback. Keep actual read failures distinct from ordinary timeout.
Generate fixture commands with JSON.stringify and privately inspect the actual
emitted native JSON, not a reconstruction, before scoring cancellation. Inspect
frontier progress across completed self-tool items and read/page counts over
multiple idle cycles; preserve pending command IDs/handling/reply states across
outer 60-second yields. Verify one reply per LIST item ID and no blind repeat
after an uncertain effect. A malformed cancel tests rejection, not cancellation.
Record delayed provider materialization separately from visible-item processing;
do not infer an inbox SLA or background guarantee from a successful probe.

Report which selected path/version actually executed, exact source/registration
and result correlation, send count, native receiver wake and absent ACKs.
Transport response alone proves no wake. Preserve uncertain effects for
reconciliation; no new crash/restart or deliberately uncertain-send live test is
required. Existing delivery-boundary evidence and deterministic transition tests
cover the unchanged no-blind-retry rule. No real work launch, acceptance,
integration, Task closure, package release, Apply or service change follows.
