# Task 315 native thread delivery

[Task #315](https://github.com/jresearchsoftware/codex-relay/issues/315) asks whether independent chats can exchange messages and wake an idle recipient without GitHub participation or scheduled model polling. Step 2 established the client-mediated path on the pinned Codex App Server 0.173.0. Step 3 implements the trusted sender for an explicitly bound recipient. Installed event delivery remains open.

## Step 2 observations

The Step 2 probe started two top-level threads with distinct IDs in a fresh App Server home. The recipient completed its first turn and reported `idle`. A loopback model fixture produced a tool call in the sender thread. Its App Server client handled that call by submitting one `thread/queue/add` to the bound recipient. The client ignored the submission response. Native events showed a new turn in the same recipient thread, a user item with the exact submitted text and client message ID, and a completed recipient response. The loopback provider saw the message, and the sender then completed. Four provider requests covered the first recipient turn, the sender tool call, the woken recipient, and the sender's final response. No GitHub service, Desktop client, hosted model, scheduled model invocation or running Relay installation participated. [Accepted Step 2 probe](https://github.com/jresearchsoftware/codex-relay/blob/e4f1d191f9d7fc428a6d123df7a0c1861f09262e/scripts/research/probe-codex-thread-queue.py)

After restarting the isolated App Server, a replacement client recovered both recipient turns and exactly one matching delivered item from native history. Readback required no transcript transfer, new turn or repeat submission. The client then submitted a different message to the now-unloaded recipient. It observed that input in the pending queue and no model call. The attempted `thread/resume` failed while loading project instructions, with a Bubblewrap command-build error before provider access. Readback confirmed the pending item remained. This environment established cold persistence and the exact local resume boundary. Upstream's pinned integration test exercises successful cold resume. [Pinned idle and cold queue tests](https://github.com/openai/codex/blob/rust-v0.173.0/codex-rs/app-server/tests/suite/v2/thread_queue.rs#L450-L642)

The App Server, native queue, notifications and stored history were real. The model's tool call and replies were deterministic fixtures, and the local probe disabled workspace environments for its first two threads. The results establish protocol behavior for an ordinary completed, loaded recipient and readback after restart. Model tool selection, project instruction loading and visible Desktop delivery require their own observations.

## Integration implications

- The experimental native queue accepts saved thread IDs and works for independent top-level chats using the compatible App Server. Codex also exposes the owner-facing `codex queue --resume` command, which can return success when resume failed. A producer needs native queue and turn readback to establish what happened. [CLI reference](https://learn.chatgpt.com/docs/developer-commands#codex-queue) [Pinned queue target rules](https://github.com/openai/codex/blob/rust-v0.173.0/codex-rs/app-server/src/request_processors/thread_queue_processor.rs#L267-L328)
- A caller-supplied client message ID correlates the queued entry with a consumed user item. Native enqueue allocates a fresh item on each call. If acknowledgement is lost, inspect the original recipient's pending entries and consumed items for the expected ID and content, then check the turn outcome. An accepted dispatch can leave the queue before completion. If readback cannot settle the effect, report uncertainty and preserve the original operation. [Pinned storage](https://github.com/openai/codex/blob/rust-v0.173.0/codex-rs/state/src/runtime/queued_items.rs#L79-L106) [Pinned dispatch](https://github.com/openai/codex/blob/rust-v0.173.0/codex-rs/ext/queue/src/service.rs#L474-L521)
- Queue input enters at user authority. A trusted producer can use a fixed wake message with a bounded source reference. The recipient must verify the Task and lifecycle evidence independently before acting. Generic payload text from a worker needs an appropriately scoped channel. App Server also accepts tool-role data via `turn/start.toolOutput`, which can steer an active turn. Subagent messaging targets its agent scope, and the embedded message board's notifications do not start a turn. These APIs need separate qualification if used. [Pinned turn processor](https://github.com/openai/codex/blob/rust-v0.173.0/codex-rs/app-server/src/request_processors/turn_processor.rs#L665-L745) [Pinned message board](https://github.com/openai/codex/blob/rust-v0.173.0/codex-rs/agent-message-board-host/src/lib.rs#L245-L295)
- The probe's client bridge demonstrates the transport without assuming a model or role can access the service socket. Keep the existing worker isolation. An installed event producer needs a supported trusted route to the selected recipient. Bind delivery to the intended conversation and original attempt. On replacement, verify the new destination and recover from existing Task and attempt records. Keep Developer activity, pre-start failure and Writer publication distinct. A Writer result wake should follow confirmed publication, with the original result available for readback. A wake confers no launch, review or publication authority. GitHub continues to own Task and result records independently of native chat delivery.

## Trusted delivery adapter

The controller's [App Server sender](../../controller/src/app-server-coordinator.mjs)
uses the same private Unix transport as Developer execution. Its trusted caller
supplies the selected socket, configured project folder, exact receiver UUID
and verified lifecycle reference. The adapter checks native thread identity,
folder, durable storage and top-level status before sending. Developer threads
can share the same displayed project path. The path and visible title do not
authenticate recipient selection.

The fixed wake text carries only structured references. Its message ID binds
that content to the receiving thread. Pending and consumed readback checks both
ID and content. The caller must persist the unique delivery intent before the
first submission, using its existing trusted state. The sender does not
repeat an enqueue under an existing intent. When the original recipient is
unloaded and its matching queue entry is observed, a trusted caller can resume
it by exact native ID using its saved configuration. A readback-only caller
cannot enqueue or resume. A pending item, accepted request, consumed item and
attributable answer are separate observations. If readback cannot settle an
uncertain write, keep the intent and inspect the original recipient later.
A replacement chat follows the same Task and attempt. Its new binding applies
to future signals. Keep an existing or uncertain submission bound to the
original thread. The replacement can recover an already published result
from Writer without forwarding that submission or restarting the Developer.

The following are producer boundaries for the four supported wake references.
The source adapter accepts these references from a trusted caller. Automatic
invocation from these producers is still outstanding.

| Wake reference | Evidence the producer must establish |
| --- | --- |
| Developer activity | The controller's verified original assignment and attributable native thread and turn. |
| Pre-start stop | Original run and target, with evidence of a stop before Developer activity. The routing controller can report failures after it starts. Queue overflow, cancellation or runner unavailability before that point need an independent native Actions event source. |
| Manual handoff | The exact Writer handoff comment and its target. The Coordinator reads both complete blocks from Writer. |
| Writer Outcome | Exact confirmed Writer comment and its canonical target, including publication found by recovery. A thrown error or missing routing acknowledgement does not settle publication. |

The reported Remote Project attempt stopped at access to the private socket
with `EACCES`; no queue request reached Codex. The disposable test can use the
trusted Unix path without changing worker access. The ordinary chat can
expose a native thread ID. No qualified surface was found that carries the
owner's selection of that thread to the trusted producer or replaces the
destination for active work. A prompt, a thread name, analytics metadata or a
shared folder does not authenticate that selection. Agree the owner-authenticated
binding and replacement path before activating a producer. Use the existing
General Runner control access for the native send. Determine how the deployment
receives original Actions events that occur before the runner exists. Reuse
native readback for exact Writer and attempt evidence after a wake.

This boundary analysis followed the accepted [FPF route](../using-fpf-library.md)
and the complete SYSE.38 pattern at edition
`86d0ecef4dd67d3a92fc560b358f856908f72501`. It distinguishes the reported
access failure, actual queue dispatch, recipient re-entry and owner-visible
result. It also distinguishes a lost acknowledgement from failed execution,
so absence during native queue dispatch does not authorize another send.
CMP.14 guided the reservation and readback design. Competing producers for
the same delivery share one reservation. The App Server does not atomically
commit that reservation with its enqueue. A stop between the two can leave
an unresolved delivery without a provable effect or permission to send again.

## Step 3 observations

Run the [disposable probe](../../scripts/research/probe-codex-thread-queue.py)
with Node 22 and the pinned Codex binary on Linux with a usable `/tmp` and
native sandbox. Use `--scratch-dir` if the default scratch path is too long
for a Unix socket.

```sh
python3 scripts/research/probe-codex-thread-queue.py /path/to/codex
```

In an unprivileged user and mount namespace with a disposable `/tmp`, the
0.173.0 daemon and Relay's adapter used the real native Unix socket and native
saved thread records. A mismatched project was refused before reservation or
enqueue. The original receiver had already completed its initial turn. After
one enqueue whose acknowledgement was discarded, a native turn in that
receiver recorded exactly one matching user item and an attributable response.
Distinct pre-start stop and manual handoff signals each woke that same thread.

A new client recovered the exact original delivery after the daemon restarted,
with zero further submissions or model calls. The adapter then resumed the
saved unloaded recipient and observed its new turn. A fresh independent
recipient was selected by the fixture and received the Writer Outcome
reference for the original attempt. The adapter observed no corresponding
input in the old recipient. The fixture used eight provider calls for the
initial chats and the intended wakes. It used the real transport, actual
native history, a deterministic loopback model, disposable reservation files
and synthetic lifecycle references. It did not create an authentic Writer
comment, read a real manual prompt, or connect to a paired Desktop.

## Remaining operational qualification

Use the existing normal Remote Project and an owned disposable TEST route. The admitted Developer had no owner-connected Desktop or authorized installation control. Local checks and the loopback probe exercise parts of these flows without establishing their installed behavior.

| Exercise | Needed capability and expected observation |
| --- | --- |
| Fresh invocation and replacement | Open a fresh chat from the project folder with accepted instructions and say “Act as Coordinator for this project. Follow Task #N.” With an active TEST attempt or undelivered result, repeat in a replacement chat. Both must recover the same event, run and attempt without a copied transcript or another execution. |
| Event-driven re-entry | Bind an authorized native sender and the chosen receiving Remote Project chat. Observe the completed receiver turn, submit one synthetic event, and observe a new recipient turn under the same native thread ID and a visible response in Desktop. Exercise both an idle loaded recipient and a saved unloaded recipient through supported resume. After replacement, verify delivery targets the selected chat. This requires a trusted producer route and a host that can resume the recipient with its actual sandbox and instructions. |
| Automatic start and manual prompt | Use authorized TEST launch fixtures with the owner-connected GitHub read path. Observe the original automatic model activity and its thread/turn in the Coordinator chat. On the manual route, compare the full exact prompt and Manual Outcome binding displayed in chat with the authentic Writer handoff. |
| Pre-start stop and confirmed result | Observe an original TEST run fail before Developer activity and reach the Coordinator with its last verified boundary, cause and next action. Observe a separate verified Writer result reach the owner with its comment, result head and material warnings. A native wake alone establishes neither result. |
| Uncertain acknowledgement or result | Withhold a TEST acknowledgement or interrupt the client after publication. Recover the original ready event, run, attempt and native Writer comment. For a lost wake acknowledgement, compare native pending entries and consumed history. Verify one Developer execution and one Writer publication from the original identities. |
| Included [#314](https://github.com/jresearchsoftware/codex-relay/issues/314) | On fresh Developer and Remote Project Coordinator paths, observe the standing FPF instruction route, retrieve a complete relevant pattern, and apply it to a substantive decision without a prompt-supplied excerpt. The current Developer execution retrieved the pinned complete patterns and applied them to the probe design and interpretation. Verify applicable generated and live guidance separately, including the owner-controlled ChatGPT Instructions through the [existing reconciliation procedure](../../chatgpt/README.md#acceptance-and-owner-settings-handoff). |

Independent acceptance covers this bounded source and investigation result. Integration and any needed installed candidate or owner participation have separate authority. Keep #315 open pending the required installed Coordinator behavior and event-driven delivery, or a later owner disposition of that target. Keep the unresolved #314 evidence discoverable in its existing Issue.
