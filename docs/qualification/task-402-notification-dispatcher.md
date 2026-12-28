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

The helper now owns `next(rows)`: `observe`, `deliver` or `idle`. Budget yields,
normal timeouts, source attention, empty/no-change reads and intermediate finals
never by themselves pause or expire a watch. Quick unproductive wakes back off
for up to five seconds before yielding for inbox work; actual read/evidence
errors and unknown sends keep their separate pause/reconciliation behavior.
The caller drains incoming commands and follows `next` in the same dispatcher
turn. This is volatile in-turn observation, with no store, daemon or restart.

Deterministic regressions advance a virtual clock through 33 minutes of active
timeouts/budget yields and 28 minutes of idle/no-change reads after an
intermediate final, through eventual one-shot delivery. Another regression
checks 400 immediate empty, timeout and stale-completion wakes per shape with
bounded backoff and later cancellation/replacement. This is simulated elapsed
time, not a claim of a live Windows soak.

## Linux

Use the hash-checked development VibeVM 1.0.12 binary and accepted Shared Publisher
source `7c83caaf9157d4cecac145477177203871205128` in disposable storage. From the
exact committed candidate, run:

```sh
node --test packages/notification-dispatcher/test/*.test.mjs
python3 scripts/qualify-notification-dispatcher.py --vibe /absolute/path/to/verified/vibe --publisher /absolute/path/to/accepted/shared-governance --export-to /absolute/disposable/export --archive-to /absolute/disposable/notification-dispatcher.zip --report /absolute/disposable/report.json
```

The qualifier invokes the existing Shared Publisher tree-v1 exporter against
exact Git blobs. It does not publish. It checks the public inventory, license,
helper digest and empty closure; native install, listing, both scopes, repeat
projection, a synthetic future patch update and rollback, selected-copy drift
refusal, uninstall and Relay's package-path projection. Synthetic 1.0.1 is only a
local fixture, never a proposed or published release. The deterministic ZIP and
receipt identify the candidate for a separate Windows check.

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
single PowerShell 7 invocation and return its one JSON report privately:

```powershell
& pwsh -NoLogo -NoProfile -File ./scripts/qualify-notification-dispatcher.ps1 `
  -Vibe 'VERIFIED_WINDOWS_VIBE_PATH' -ExpectedVibeSha256 'VERIFIED_WINDOWS_ASSET_SHA256' `
  -ExportArchive 'CANDIDATE_ZIP_PATH' -ExpectedArchiveSha256 'CANDIDATE_ZIP_SHA256' `
  -SourceRevision 'EXACT_FULL_PR_HEAD' -ExpectedHelperSha256 'HANDOFF_HELPER_SHA256'
```

The script checks tool/archive hashes, exact source receipt and all exported
bytes. It gives native processes an isolated HOME, settings and consumer, then
checks a dry-run's actual target paths before applying project/user projections.
If the native user target escapes that isolation it refuses before projection.
It verifies selected sibling hashes and executes the PowerShell hash/read loader
boundary, and keeps the disposable fixture for the next authorized observation.
It changes neither the current client environment nor the working personal
installation. Return the report privately: its temporary paths are not public
evidence. The public handoff needs artifact/source identities, actual destination
shape, result and limitations only.

VibeVM 1.0.12's Linux user target is `~/.agents/skills`, whereas the legacy pilot
uses `~/.codex/skills`. Read back Windows's actual target. Native projection and
listing prove neither Desktop discovery/precedence nor helper execution inside
a Codex functions runtime. Linux pwsh proves only script mechanics.

## Windows Desktop callback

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
Use the two installation forms' selected files for helper execution; a native
callback through each form can reuse the same bounded fixture sequence.
Exercise ordinary no-event wait/budget yields for an active source and
idle/no-change yields after an intermediate final. Verify `next: observe` and
`state: watching`, continue the same watch and then verify its eventual callback.
Do not pause because of wait count or elapsed time. Record actual observed
durations; the deterministic long-duration cases do not substitute for the
Desktop helper/native sender boundary and do not claim a live 28-minute soak.

Report which selected path/version actually executed, exact source/registration
and result correlation, send count, native receiver wake and absent ACKs.
Transport response alone proves no wake. Preserve uncertain effects for
reconciliation; no new crash/restart or deliberately uncertain-send live test is
required. Existing delivery-boundary evidence and deterministic transition tests
cover the unchanged no-blind-retry rule. No real work launch, acceptance,
integration, Task closure, package release, Apply or service change follows.
