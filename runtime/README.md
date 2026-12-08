# Governed Codex runtime and Issue authority

[The controller](../controller/README.md) owns ordinary Issue/remediation
orchestration. This component provides the governed Codex runtime, semantic
result schema, Issue parser and a small adapter for isolated runtime probes.
Run `npm test` here for the runtime contract tests.

The body-field Issue parser is the legacy authority path. Migrated Tasks receive
the complete trusted schema-v3 Request and explicitly selected evidence from
the controller; the worker does not rebuild authority from Issue discussion.
See the [Task workflow guide](../docs/task-workflow.md) and
[authority contract](../contracts/README.md#github-native-task-authority).

The [governed CLI integration](../docs/codex/cli-integration.md) records the exact
0.160.0 baseline, native event/usage semantics, compatibility decisions and
qualification limits.

The runtime uses the deployment-owned [consumer contract](../consumer/README.md)
for the model, explicit effort overrides, commit identities, runtime user and
paths. Omitted effort/Subagents uses the [shared contract resolver](../contracts/README.md).
The worker receives the exact resolved effort/Subagents from immutable admission.
Every governed invocation receives the shared
[progress-bounded policy](../docs/execution-policy.md); it can make evidence-based
corrections within the admitted goal without a fixed correction count. This
never authorizes a duplicate execution or broadens publication/credential scope.

When the consumer enables execution slots, each fixed launcher runs its Codex
child through Bubblewrap with private user/PID/IPC/UTS namespaces, private
`/proc`, `/dev`, `/tmp` and `/run`, read-only operating-system/managed toolchain
and pinned CLI files, and one writable admitted checkout. Network access remains
available for the model and task dependency downloads. Host credential directories,
other checkout roots and host sockets are not mounted. Managed General Runner
pool instances may share one trusted runner UID and one non-root runtime UID;
each attempt still has its own checkout, HOME/CODEX_HOME, XDG directories, cache,
temporary files, journal, diagnostics and process lifetime. Namespace boundaries
isolate concurrent workers even when their host UID is the same. Runner journals
and primary diagnostics live outside the worker checkout. Protected consumer
configuration binds a repository to its runtime user; Task and PR content cannot
select that identity or a launcher. The launcher marks an inner child
as unknown when Bubblewrap started but Codex execution has not been observed.
Legacy configurations retain their existing launcher behavior. Installed UID,
sudo, namespace, process containment and concurrent isolation require separate
host qualification; local source tests alone do not prove those properties.

New automatic invocations use native `--sandbox danger-full-access`; the
noninteractive approval policy remains `never`. This removes the inner native
filesystem/network sandbox, including its workspace-root `.agents` restriction.
It does not change the selected Unix UID/GID, outer Bubblewrap, isolated homes,
credentials, publication or TEST/PROD authority. Serial/legacy launchers without
slots have no outer Bubblewrap: their remaining host boundary is the existing
Unix permissions, not a checkout-only filesystem guarantee. Managed/admin
restrictions remain effective. Source acceptance alone does not install this
default; existing admitted attempts retain their captured launch identity.

Previously installed `workspace-write` launchers still protect root `.agents`
even when the outer namespace binds the checkout writable. Keep that distinction
when diagnosing `EROFS`; it is separate from a collector UID's `EACCES` reading
private worker-created source. See the
[native filesystem probe](../docs/codex/cli-integration.md#native-filesystem-probe)
and [collector contract](../controller/README.md#collector-identity-and-separate-host-qualification).

The fixed launcher uses the configured slot work group as the process primary
group, including through the user namespace. Serial installations may configure
top-level `workGroup`; old serial configurations without it retain their launch
ABI. The launcher checks the configured group's actual numeric identity before
reading the token or starting a child; `WORK_GROUP_UNAVAILABLE` and
`WORK_GROUP_MISMATCH` identify an incomplete or incorrect installed launch binding.
The credential-free runtime probe and bounded cleanup remain available before
that execution check. Execution and cleanup share one fixed sudo argument builder.
This changes process credentials only, without changing account settings or
repairing source metadata. Explicit private modes remain private.

Automatic CLI execution passes the admitted native tier through the fixed
launcher's optional `--service-tier default|priority` argument. The launcher
sets Codex `service_tier` only when Relay has an explicit speed selection.
An observed Codex warning that the model dropped the requested Fast tier
blocks result acceptance, even when Codex exits successfully. See [automatic
execution speed](../deploy/README.md#automatic-execution-speed).

## App Server execution

The trusted controller selects the App Server adapter from the admitted
backend. It prepares the admitted task branch and uses the shared Writer
collection interface. New direct and team admissions bind
`appServerTarget.handoffContract: "native-report-v1"` in the protected target.
Their native turn uses an assignment prompt for a substantive report. The
legacy CLI semantic schema remains in use for CLI workers and retained App
Server admissions under the earlier contract. The native thread
receives a local attempt workspace, the resolved profile, a task-scoped
permission profile and a best-effort Task/Step title. When the repository target
includes `projectRoot`, the thread starts inside the checkout’s existing
`.git/relay-runtime` directory. Codex loads the checkout’s instructions and
project configuration. The first `turn/start` sends the saved Desktop folder
as the thread cwd and supplies the checkout again as its local environment and
only runtime workspace root. Starting in a distinct directory also preserves
the explicit writable roots on cold resume.

The adapter checks the original assignment, thread, turn and workspace during
reconciliation. Desktop grouping is independent of those checks. Unloaded
history can omit its environment. On Codex 0.172.0 and 0.173.0 an explicit cold
native resume can select the saved folder as its primary cwd and reload its
project configuration while preserving attempt-only writable roots. Relay uses
read-only reconciliation to observe the original execution, including completed
history.

On a repository target with `teamWorkflow: "coordinator-developer-v1"` and
Subagents On, the adapter initializes the root through native
`thread/start.developerInstructions`. The root selects `gpt-6-luna / high`
for the Coordinator pilot. Native V2 uses the admitted implementation profile
as the Developer spawn default and the Coordinator supplies that profile
explicitly. Relay checks causal attribution and an observed Developer profile
against the admission. The direct path, including an opted-in target with
Subagents Off, uses the admitted implementation profile.

Both roles share the original execution boundary. A Coordinator turn can
finish while the Developer is still working. Native Codex delivers Developer
returns and wakes the Coordinator. The Coordinator owns substantive
disposition and uses commentary for progress and the normal final answer for
the handoff. The adapter follows the root and attributable descendant work
through the original native assignment. It needs settlement evidence for
that work and an attributable final report for the regular handoff. An idle
root, one completed turn or a quiet interval alone supplies insufficient
evidence. The attempt remains reserved for original-attempt readback or
interruption while the boundary is uncertain.

One persistent non-root App Server serves the admitted Relay tasks. It has
a separate home, native authentication, session history and private control
socket. The deployment supplies its native `relay-developer` profile. Codex
resolves that profile against the attempt’s checkout. The Developer can use
the network, retrieve public packages and write task source, including
`.agents` and Git metadata. The checkout supplies the Developer’s shell home,
caches and temporary files. The service supplies public system configuration
for DNS, TLS and build tools. When present, the installed launcher’s managed
Rust toolchain is available on the Developer’s PATH.

The adapter selects approval policy `never` and applies the admitted
Subagents setting. Other checkouts, service authentication and control sockets
are outside the Developer’s filesystem view. Writer owns authenticated
source publication. The [deployment contract](../deploy/README.md#app-server-execution-targets)
describes instance setup, pairing and repository binding.

When speed is specified, the adapter sets native `serviceTier` on both
`thread/start` and `turn/start`. The latter persists the selection for native
goal continuations. Relay verifies the server's thread-start readback before
dispatch. A null readback is valid for explicit Standard when the Codex tier
feature is disabled. In the V2 team route Codex shares the requested tier and
filters it against each model. For Fast, the adapter rejects an admitted
Developer model whose native catalog entry explicitly lacks priority.
Outcome telemetry labels the root readback as the server's initial selection.
The Developer's selected tier and per-request backend processing remain
unavailable in the production protocol evidence used by Relay.

The adapter records the assignment identity and thread/turn checkpoints in
the controller journal around native start operations. On disconnect it
reopens the configured Unix socket and checks the recorded thread, turn and
original user message. It follows native goal continuations rooted in that
assignment. The adapter imposes no execution deadline. The shared
[routing job](../docs/concurrency-scheduling.md) allows up to five days.
Cancellation pauses an active goal and interrupts its current work.
The new handoff carries the bounded final report as executor claims alongside
native execution facts. The common Writer collects the candidate only after
the required settlement and uses its existing protected Git and publication
checks. Native failure, cancellation, unresolved goal state and uncertainty
remain visible even when the report describes useful progress. Incomplete
observations retain the attempt for reconciliation on its original target.
Historical App Server checkpoints retain their original contract. The CLI
dispatcher's process-group termination and reaping rules apply to CLI work.


## Task capabilities and bounded output

The automatic worker chooses ordinary local task-owned commits, accepted-upstream
integration and conflict resolution. It can organize its own unpublished work
with amend, squash, cherry-pick, rebase or reset while preserving the admitted
published frontier and other work. Existing authorship is retained as provenance;
the supplied bot identity is a default for newly authored commits. Trusted Writer
owns authenticated non-force publication and scans every newly introduced
reachable object, including intermediate content absent from the final tree.
Manual and standalone execution retain their actual owner-authorized publication
routes; automatic worker instructions do not grant those credentials or rights.

The launcher forwards JSONL one complete record at a time, redacting the access
token before forwarding. Each record is bounded to 16 MiB; a long stream of valid
bounded tool events does not exhaust a lifetime output cap. Runtime parsing keeps
bounded semantic, usage and event state separately from the diagnostic capture.
Summary, blocked-reason and validation string limits use Unicode codepoints, as
JSON Schema `maxLength` does. A malformed or oversized record remains a failure,
even after an earlier valid result. Diagnostic capture clipping is reported and
does not invalidate an otherwise complete independently parsed result or usage.

The CLI prompt discloses the resolved execution budget. Automatic CLI dispatch
uses a 90-minute worker budget and a 100-minute outer deadline, reserving ten
minutes for containment and terminal routing. The scrubbed dispatch environment
does not forward `CODEX_RUNTIME_TIMEOUT_MS`; setting it on the controller does
not change either automatic deadline. Direct trusted runtime callers retain
bounded overrides from one second through two hours and must arrange their own
outer deadline. This does not increase native workflow or external deadlines.

On Debian, the namespace reconstructs only the fixed public `cc`, `c++` and
`awk` alternative aliases when their resolved targets are under the already
read-only `/usr` mount. It does not mount `/etc/alternatives`. OpenSSL receives a
task-local neutral request configuration through `OPENSSL_CONF`, so ordinary
key/CSR fixtures work without exposing host configuration includes, private keys
or custom providers. A task may use its own configuration inside the checkout.
Task dependency caches and downloads remain local to the attempt.

The owner-local smoke uses a separate internal `owner-smoke` dispatcher and
launcher operation with a fixed prompt/profile and no synthetic Task or Issue
number. It shares containment and diagnostics, while the installed producer and
root `runuser` transition supply its qualification authority. Its fixed probe
input is not supplemented with Task-implementation instructions. The external
root-only smoke helper command is unchanged; native Task admission remains
mandatory for all Task executions.

## Durable diagnostics and sandbox finalization

The dispatcher reserves a protected, bounded diagnostic capsule before launching
the governed runtime. The runtime records each operation before crossing it,
including preflight, launcher spawn, result parsing and diagnostic persistence.
It records child observations separately from the outer dispatcher's exit.
Failures retain the original exception and bounded cause chain, native HTTP/OS
fields, stack and available process output in protected causal evidence. Each
observation identifies its attempt, phase and operation, distinguishes unavailable
data from observed empty output, and reports clipping. Filesystem preflight,
process/stream errors, JSON/result parsing, dispatch, diagnostic persistence and
cleanup preserve their causes before finalization can remove artifacts. Writer
receives only safe codes, lifecycle states and references; exception text,
native response bodies and process output do not enter the public result.

Normal primary diagnostics also retain, independently of diagnostic capture clipping, the first and three most recent observed top-level Codex
JSONL `error` and `turn.failed` messages and their bounded native error fields,
each redacted and bounded to 4096 UTF-8 bytes, with message clipping,
omitted-event count and stdout-capture truncation explicit. Native errors without
a message also remain observable. Agent/tool event fields are excluded. These private
observations survive sandbox cleanup alongside bounded causal output capture;
they do not establish that an incidental stderr message caused the child exit,
or that every observed `error` was fatal. Public Outcomes and diagnostic
snapshots omit this text. A truncated diagnostic capture alone cannot establish the final event; the streaming parser separately observes the complete bounded event stream.

The capsule lives under the configured runner-owned `attemptRoot`, outside the
mutable checkout and Codex sandbox. File and directory fsync establish a durable
frontier before runtime mutation or cleanup. Primary capture/store failure leaves
its own cause independently of the original failure in this protected capsule.
Original causal evidence is bounded to 6 KiB, a later boundary to 4 KiB and
recorder failure to 2 KiB within the existing 16 KiB capsule limit; the primary
causal record is bounded to 64 KiB. Known credentials and credential patterns
are redacted before clipping. If an update itself fails, the
preceding operation remains inspectable and destructive cleanup is prohibited.
The initial reservation must succeed before a child can start; a full or
unavailable fallback store blocks admission rather than launching without it.

`runGovernedCodexTask()` never deletes the sandbox. It captures the sandbox's
device/inode before child launch and prepares diagnostic state. The outer
dispatcher then reaps its owned process group and invokes
`finalizeRuntimeArtifacts()`. The model-UID launcher separately reaps its own
child process group and reports bounded native containment evidence. A launcher
exit or a successful runner-UID group signal alone is insufficient containment.
Direct runtime probes must also arrange containment before using the finalizer.
Existing sandboxes are retained, never adopted or permission-repaired as part
of a new invocation.

Native cancellation reaches the routing controller directly through the workflow's
`exec` launch. The controller holds SIGINT/SIGTERM through terminal Writer routing;
its separate fd3 lifetime pipe aborts a detached dispatcher if that caller dies.
The runtime keeps launcher stdin open across sudo as a second lifetime pipe;
the task input still comes from the admitted file. EOF or a cancellation signal
asks the model-UID launcher to terminate its group, escalating to SIGKILL after
one second. Only the inner acknowledgement plus disappearance of the outer group
permits `reaped`. Missing acknowledgement stays `unknown` and retains artifacts.
Forced controller death can prevent its terminal journal/Writer receipt even
when these lifetime pipes clean up the model. That original attempt remains
unresolved; cleanup does not authorize a replay or historical record repair.

The fixed launcher cleanup ABI is
`cleanup --cwd CHECKOUT --sandbox-identity DEVICE:INODE`. It runs as the same
runtime user through the existing sudo rule and reads no credentials. Its fixed
Python helper permits only the `.codex-sandbox` of a direct `run-N`/`event-N`
checkout under the configured work root, matching the pre-child identity.
Plural installations select only the fixed repository roots and runtime users
from protected installation configuration, as execution does; flat legacy roots
retain their existing behavior, including retained flat attempts after plural
installation. Cleanup never adds a caller-selected root.
Descriptor-relative traversal uses `O_NOFOLLOW`, rejects filesystem transitions,
and unlinks symlinks without following them. It neither changes private modes nor
grants root or arbitrary-path deletion. Cleanup is bounded to 100,000 entries,
depth 128 and 30 seconds (with a bounded outer helper timeout).

Primary diagnostic failure, unknown containment or missing identity leaves the
attempt artifacts in place. Cleanup failure may have removed some entries; its
retained pointer means inspect the remaining artifacts, not that every original
byte survived. The pre-cleanup capsule is already durable, and cleanup errors
record operation, syscall, bounded path context and store status independently.
The final archive keeps the original runtime causal evidence primary and the
later cleanup observation in its separate lifecycle `secondaryEvidence` field.
An ordinary successful run removes the sandbox and releases its fallback slot.
A contained failed or resource-retaining run first archives its complete safe final
capsule through the existing diagnostic store, then releases diagnostic capacity
without deleting the retained resource. Unknown execution/cleanup or missing
archive proof retains the active capsule. The returned archive and released
fallback references identify these separate facts.
See the [controller retention contract](../controller/README.md#runtime-diagnostic-retention)
for the bounded inspection and disposal policy. These local contracts do not
claim production qualification or authorize a deployment.
