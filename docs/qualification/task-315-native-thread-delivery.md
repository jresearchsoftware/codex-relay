# Task 315 native Coordinator–Developer exchange

[Task #315](https://github.com/jresearchsoftware/codex-relay/issues/315) uses
native Codex agent conversations for bounded Developer assignments and their
results. The earlier App Server queue experiments addressed independent
top-level threads. The [Step 6 owner observations](#step-6-owner-remote-project-observations)
cover the ordinary Remote Project chat and native wake path.

## Step 4 hosted role exchange

In the governed Debian App Server Task #315 Step 4 session, a fresh Coordinator agent loaded the accepted project and Coordinator instructions from commit `e4f1d191f9d7fc428a6d123df7a0c1861f09262e`. From its own context it used native collaboration to start a fresh Developer, wait for the return and read the completed agent's result. The native tool identified the two contexts as `/root/coordinator_probe` and `/root/coordinator_probe/developer_probe`. The requests selected `gpt-6.2-sol / medium` for both. The tool exposed agent identities and completion, with no raw App Server thread/turn UUIDs or actual backend profile telemetry. These role names described the assignments. The hosted trace and the owner's December 5 exchange did not establish the selected native types or TOML instruction injection.

The Developer examined the accepted App Server admission fixture and the controller's activity detection. It counted 11 test entries in [the admission suite](../../controller/test/app-server-admission.test.mjs). It found that unknown turn state prevented collection and publication, and that reconciliation used the original attempt. It also found that a foreign turn and a matching user item alone could not prove attributable Developer activity. The Coordinator matched those findings to the accepted controller source. It concluded that an attributable activity notice supports reporting the original thread and turn, then readback of that attempt for a Writer result. If the result remains unavailable, the Coordinator reports the last verified boundary and next read for the same attempt. An agent's returned result can inform that decision before external publication. The hosted exchange used Codex's own collaboration messages, without Desktop, Writer, GitHub, a Relay launch or a human transferring the assignment or result.

In a native follow-up to the same Developer identity, the Coordinator asked it to run the accepted admission fixture from an isolated source snapshot. It received 5 passing and 6 failing test entries. Five App Server cases stopped at `APP_SERVER_WORKSPACE_UNQUALIFIED` before their assertions, which also failed the enclosing test. The Coordinator traced the refusal to the scratch path's shared checkout ancestors and identified a qualified scratch path as the prerequisite for exercising those assertions. This return established that the same agent could do another assignment and report an actionable test result.

For [#314](https://github.com/jresearchsoftware/codex-relay/issues/314), the fresh Coordinator followed the accepted [FPF route](../using-fpf-library.md), retrieved the complete SYSE.38 pattern at edition `86d0ecef4dd67d3a92fc560b358f856908f72501`, and used it to distinguish acknowledgement, attributable execution, publication and delivery. The earlier Developer context had retrieved and applied SYSE.38 and CMP.14. These observations cover hosted project contexts. Instruction loading, pattern retrieval and application from the owner's ordinary Remote Project Coordinator chat remain to be observed.

Native agent scope supplied the identity, substantive result and evidence the Coordinator needed to decide its next action. These observations satisfy the in-session exchange identified using CMP.14. The experimental queue adapter had no installed producer. The Step 4 candidate removes it and restores the standalone Step 2 probe. Evidence for the hosted role exchange covers an active agent tree, with a separate Developer conversation in the same project. The queue research below covers its own top-level thread transport.

## Step 5 pinned native role initialization

An isolated App Server stdio run on the installed `codex-cli 0.173.0`
binary used a disposable Git project with the candidate `.codex/agents/`
files, a disposable Codex home, and a credential-free loopback Responses
fixture. The trusted project advertised both custom types in
`multi_agent_v1.spawn_agent`. An otherwise equivalent explicitly untrusted
project did not advertise them.

Root `thread/start` accepted an extra `agentType: "coordinator"` field
without selecting the role. Its returned source was `vscode`, the role was
null, and the request to the loopback provider contained neither role's
`developer_instructions`. The pinned `ThreadStartParams` schema has no
custom role field. A client can supply root `developerInstructions` as text,
which is a separate interface from selecting a named TOML role. The pinned
spawn tool supports `agent_type`, and the tested fresh-fork requests used
`fork_context: false`. Use a fresh fork to select either type explicitly.
[Root parameter contract](https://github.com/openai/codex/blob/rust-v0.173.0/codex-rs/app-server-protocol/src/protocol/v2/thread.rs)
[Child role and profile resolution](https://github.com/openai/codex/blob/rust-v0.173.0/codex-rs/core/src/agent/child_config.rs)

The trusted run allowed two delegation levels. Both spawn calls omitted
model and effort overrides. Native spawn events and the seven local
Responses requests reported the fixture profile `gpt-5.2 / medium` from the
root. That is a request to the fixture and does not establish a hosted
backend profile. The native tool exposed no separate task-name argument.
The assignment text went in `message`. Thread names were unset, and
`thread/read` exposed separate nicknames and native role metadata.

| Turn | Native thread and selection | Assignment |
| --- | --- | --- |
| Root, `01a247a0-7f4e-76d0-91af-bfab78b4c66b` | `01a247a0-7f26-7e11-89b6-a502ac83871a`, ordinary root | Native role probe. Read-only fixture. |
| Coordinator, `01a247a0-806e-70d2-8830-897c6c98605e` | `01a247a0-800a-7c40-8883-b962d1873f2a`, `coordinator` at depth 1 | Coordinator fixture: reconcile synthetic attempt R1 with attributable Developer start observed and Writer result pending. Ask a Developer to inspect that evidence. Read-only. |
| Developer | `01a247a0-80f1-7d02-bc2b-ebbdeeae1289`, `developer` at depth 2 | Developer fixture: inspect synthetic attempt R1 with attributable Developer start observed and Writer result pending. Report the evidence boundary. Read-only. |

Native readback matched both parent IDs and role types. The first provider
request for each child contained that role's TOML instruction text. The
Developer request contained its own assignment and omitted the Coordinator's
assignment. The Developer's scripted result established R1 activity within
the fixture and left publication pending. Native wait completion delivered
that result to Coordinator, which returned the next read for the same
attempt to the root. Both children used the same project cwd. No GitHub,
Writer, Desktop, hosted provider or manual transfer participated.

The first run with the normal workspace environment failed during AGENTS
load, before model access, with a Bubblewrap command-build error
(`No such file or directory`). The successful run used
`thread/start.environments: []`. It establishes configuration discovery,
TOML instruction injection and native return in isolation. It leaves
automatic AGENTS inclusion, explicit Markdown reads and autonomous model
application in the actual Remote Project to owner qualification. App Server
returned public thread metadata and collaboration items. It did not expose a
complete effective prompt. Instruction evidence here came directly from the
disposable loopback provider's inputs.

### FPF application and remaining evidence

The admitted investigation followed the standing [FPF route](../using-fpf-library.md)
and retrieved the complete SYSE.38 and CMP.14 patterns at the guide's pinned
edition. SYSE.38 led to testing the next reachable boundary after the
workspace helper refusal, with the environment-free run preserving the
distinction between TOML injection and project guidance reads. CMP.14 led to
checking the role type and parent ID against the captured instruction and
result for each native thread. Two successful spawns on their own would leave
the Coordinator's ability to receive and use the exact Developer result
unresolved. Prior hosted model application remains in the Step 4 record.
The scripted Step 5 roles supply no new model application evidence for
[#314](https://github.com/jresearchsoftware/codex-relay/issues/314).

### Qualify in the owner Remote Project

This is the Step 5 explicit role-selection probe. For ordinary use of the
Step 6 role guidance, use the [follow-up below](#qualify-ordinary-follow-through).
To repeat the role-selection probe, open a fresh chat in the existing trusted
Remote Project on the accepted checkout and send the following read-only assignment.
Use the normal connection and existing scope. The nested exchange requires
two delegation levels. A missing role, missing tool or depth refusal is a
qualification result to return with the visible evidence.

> Act as Coordinator for this project. For a read-only role qualification,
> explicitly select native agent type `coordinator` with a fresh context.
> Ask it to explicitly select native agent type `developer` with a fresh
> context and inspect the App Server admission fixture for what verifies
> Developer activity after a lost launch acknowledgement. Have each child
> follow its own native instructions and project guidance. Ask the Coordinator
> to reconcile the Developer's findings with what could establish Writer
> publication for the same attempt, using a complete relevant FPF method if
> needed. Return through Codex. Include the exact tool arguments and native
> role metadata you can observe, the files actually read, any method retrieved
> and applied, what the returned evidence supports, and any refusal or missing
> observation. Keep the exercise read-only and use fixture evidence.

Compare the role metadata and call arguments with the returned findings. The
owner can supply the chat link and its visible role/result trace together as
the qualification record.

## Step 6 owner Remote Project observations

The owner reported the following December 5–6, 2026 observations and remote
chat results in the [trusted Task Decision](https://github.com/jresearchsoftware/codex-relay/issues/315#issuecomment-7447360555).
The UI observations and chat reports are owner-supplied evidence. The
independently inspected pinned source and loopback fixtures are described
above and linked below.

- The owner advanced the Debian Project Root at
  `/var/lib/codex-relay/app-server-work/projects/codex-relay` from `fc654ce`
  to `80eeccd` using Git pull. An existing chat exposed a generic
  `collaboration.spawn_agent` without `agent_type`. A fresh chat exposed
  `coordinator`, `developer`, `default`, `explorer` and `worker`.
  The remote chat reported
  `collaboration.spawn_agent(agent_type=coordinator, fork_turns=none, task_name=coordinator)`
  and `/root/coordinator`. The owner saw the child as a subagent in the
  root's UI. The root reused the child through `collaboration.followup_task`,
  and the child spawned its native Developer and returned the result.
  A nested follow-up addresses that agent, within the root conversation's
  tree.
- A fresh ordinary root chat followed the Coordinator project guide and
  directly delegated to the native Developer. This observed ordinary root
  entry by role prompt and native child selection. The effective root prompt
  was unavailable, and the root's Coordinator role came from project guidance.
- In the lost-launch-acknowledgement investigation the native Developer
  reported running 88 local tests. The root Coordinator checked four
  additional scenarios and distinguished attributable Developer activity
  from Writer Outcome publication. The exercise used fixtures and created
  no Relay admission or Writer result. Both roles reported reading the FPF
  guidance. Neither reported retrieving or applying a complete specific method.
- In a subsequent read-only investigation, the Developer continued after the
  Coordinator finished its dispatch turn and the owner could keep talking to
  the Coordinator. With the original configuration the Developer completed
  and no autonomous Coordinator turn was visible. The next owner message
  recovered the report. The research distinguished mail processing during
  an active turn from waking an idle root.

The owner then added project-local `.codex/config.toml` with
`[features]` and `wake_on_agent_messages = true` directly in the Project
Root after the agent could not write there. The owner started a fresh root
Coordinator chat without restarting the server or changing global settings.

| Prague time | First wake trial as reported by the remote chat |
| --- | --- |
| 23:16:49 | The Coordinator finished the dispatch turn. |
| 23:19:36 | The Developer completed and its full report reached a separate automatic Coordinator turn. |
| 23:19:38 | The automatic turn finished with an empty final response. |
| 23:21:43 | A user-triggered turn inspected both histories and reported the sequence. |

The effective feature value was unavailable. The project configuration and
observed automatic turn support the inference that native wake was enabled.
In the follow-up experiment the Coordinator assigned a new investigation to
the same Developer and returned control. The Developer's result woke the
Coordinator, which evaluated the report and gave the owner a recommendation
without another owner message. That trial included an explicit follow-through
instruction. It established useful continuation on native delivery under
that condition. Ordinary instruction-led follow-through with the finalized
guidance remains to be observed. A result arriving while the owner discusses
a different Task remains unqualified.

The Step 6 design used the complete CMP.14 pattern from FPF edition
`36dfaa5ca9a938db2e62bcd6253bc5d1f2426264`. Its observation and progress
steps separate the Developer's completion, report delivery, automatic turn
and useful owner-visible response. The first wake trial got through delivery
and the automatic turn. The change addresses the missing useful response
by having the Coordinator assess and act on the return in the receiving
turn. The demonstrated native transport suffices for this path.

A fresh native Developer in the governed Step 6 session investigated the
accepted project routes for [#314](https://github.com/jresearchsoftware/codex-relay/issues/314).
The assignment supplied no pattern ID. The Developer reported following the
standing guidance, retrieving complete SYSE.46 and SYSE.38 at the accepted
guide's edition `86d0ecef4dd67d3a92fc560b358f856908f72501`, and applying them
to the evidence required for qualification. It distinguished discoverable
instructions, complete retrieval in the actual context, and a method changing
a judgment about the case. That informed the neutral ordinary-investigation
prompt below and the separate record of remaining owner-project evidence.
This was a hosted child result received during the active Step 6 turn.

The root AGENTS, native role TOMLs, authored Claude and Gemini routes, and
the ChatGPT projection already route to the canonical FPF guide. The local
ChatGPT projection check reported no instruction content change and disabled
Sources. The live settings remained unverified. These source updates require
no regeneration or new ChatGPT settings reconciliation.

### Project configuration and reconciliation

The tracked [project configuration](../../.codex/config.toml) requests the
setting in the trusted Project Root. Codex 0.173.0 marks it
`UnderDevelopment` and defaults it to off. A managed feature requirement can
constrain the effective setting. Use the existing trusted Remote Project
and a fresh root chat to load the updated configuration.
[Pinned feature declaration](https://github.com/openai/codex/blob/rust-v0.173.0/codex-rs/features/src/lib.rs#L1750-L1755)
[Pinned managed feature resolution](https://github.com/openai/codex/blob/rust-v0.173.0/codex-rs/core/src/config/managed_features.rs)

If the earlier untracked experiment file is still in the Project Root,
move it to a backup before updating the checkout to current shared `main`.
Compare the backup with the tracked file after the update. Keep the tracked
wake setting and reconcile any additional project settings from the backup
in the existing configuration, preserving their table structure. An
identical backup requires no merge of settings. Use a fresh session to
load the configuration. The Project Root follows shared `main`, including
other accepted merges. The setting and role guides load from the repository
checkout and require no Relay Apply.
[Project Root policy](https://github.com/jresearchsoftware/codex-relay/issues/301#issuecomment-7445619015)

For guidance-only updates, the owner-tested investigation recommended
explicitly rereading the current Coordinator guide and applicable AGENTS
and boot guidance when changed. This retains the existing root conversation
and history. The investigation reported loaded-session AGENTS caching and
AGENTS reload on cold restore in the inspected version. The feature
configuration is session-scoped. Reload of injected TOML
`developer_instructions` in an existing child remains unestablished. See
the [Coordinator refresh instructions](../codex/coordinator.md#refresh-an-existing-coordinator-chat).

### Qualify ordinary follow-through

After integration, update the saved Project Root to current shared `main`
and open a fresh ordinary chat in that project. Use the shipped guidance by
sending an ordinary read-only request such as this one.

> Act as Coordinator for this project. Investigate what we can tell the
> owner when a Task's App Server launch acknowledgement is lost but its
> routing job still exists. Use the existing fixtures and source, and keep
> the investigation read-only.

Observe whether the Coordinator delegates to the native Developer, returns
control while the work runs, and autonomously gives a useful, evidence-based
result after the Developer returns. Use the chat link and visible dispatch,
return and owner-facing result as one record. If the flow stops earlier,
include the last observed event and any diagnostic. No real Task launch
is needed for this exercise. Independent source acceptance and integration
remain separate from this owner-project observation.

[#314](https://github.com/jresearchsoftware/codex-relay/issues/314) retains
the remaining ordinary Remote Project FPF application and live ChatGPT
instruction reconciliation evidence. The hosted Step 4 record already
supplies substantive method application. The same ordinary investigation can
supply additional evidence if either role retrieves and applies a complete
relevant method and the visible record shows how it informed the work.

## Step 2 queue observations

Run the [disposable probe](../../scripts/research/probe-codex-thread-queue.py) with the pinned Codex binary.

```sh
python3 scripts/research/probe-codex-thread-queue.py /path/to/codex
```

The Step 2 probe started two top-level threads with distinct IDs in a fresh App Server home. The recipient completed its first turn and reported `idle`. A loopback model fixture produced a tool call in the sender thread. Its App Server client handled that call by submitting one `thread/queue/add` to the bound recipient. The client ignored the submission response. Native events showed a new turn in the same recipient thread, a user item with the exact submitted text and client message ID, and a completed recipient response. The loopback provider saw the message, and the sender then completed. Four provider requests covered the first recipient turn, the sender tool call, the woken recipient, and the sender's final response. No GitHub service, Desktop client, hosted model, scheduled model invocation or running Relay installation participated. [Accepted Step 2 probe](https://github.com/jresearchsoftware/codex-relay/blob/e4f1d191f9d7fc428a6d123df7a0c1861f09262e/scripts/research/probe-codex-thread-queue.py)

After restarting the isolated App Server, a replacement client recovered both recipient turns and exactly one matching delivered item from native history. Readback required no transcript transfer, new turn or repeat submission. The client then submitted a different message to the now-unloaded recipient. It observed that input in the pending queue and no model call. The attempted `thread/resume` failed while loading project instructions, with a Bubblewrap command-build error before provider access. Readback confirmed the pending item remained. This environment established cold persistence and the exact local resume boundary. Upstream's pinned integration test exercises successful cold resume. [Pinned idle and cold queue tests](https://github.com/openai/codex/blob/rust-v0.173.0/codex-rs/app-server/tests/suite/v2/thread_queue.rs#L450-L642)

The App Server, native queue, notifications and stored history were real. The model's tool call and replies were deterministic fixtures, and the local probe disabled workspace environments for its first two threads. The results establish protocol behavior for an ordinary completed, loaded recipient and readback after restart. Model tool selection, project instruction loading and visible Desktop delivery require their own observations.

## Integration implications

- The experimental native queue accepts saved thread IDs and works for independent top-level chats using the compatible App Server. Codex also exposes the owner-facing `codex queue --resume` command, which can return success when resume failed. A producer needs native queue and turn readback to establish what happened. [CLI reference](https://learn.chatgpt.com/docs/developer-commands#codex-queue) [Pinned queue target rules](https://github.com/openai/codex/blob/rust-v0.173.0/codex-rs/app-server/src/request_processors/thread_queue_processor.rs#L267-L328)
- A caller-supplied client message ID correlates the queued entry with a consumed user item. Native enqueue allocates a fresh item on each call. If acknowledgement is lost, inspect the original recipient's pending entries and consumed items for the expected ID and content, then check the turn outcome. An accepted dispatch can leave the queue before completion. If readback cannot settle the effect, report uncertainty and preserve the original operation. [Pinned storage](https://github.com/openai/codex/blob/rust-v0.173.0/codex-rs/state/src/runtime/queued_items.rs#L79-L106) [Pinned dispatch](https://github.com/openai/codex/blob/rust-v0.173.0/codex-rs/ext/queue/src/service.rs#L474-L521)
- Queue input enters at user authority. A trusted producer can use a fixed wake message with a bounded source reference. The recipient must verify the Task and lifecycle evidence independently before acting. Generic payload text from a worker needs an appropriately scoped channel. App Server also accepts tool-role data via `turn/start.toolOutput`, which can steer an active turn. Subagent messaging targets its agent scope, and the embedded message board's notifications do not start a turn. These APIs need separate qualification if used. [Pinned turn processor](https://github.com/openai/codex/blob/rust-v0.173.0/codex-rs/app-server/src/request_processors/turn_processor.rs#L665-L745) [Pinned message board](https://github.com/openai/codex/blob/rust-v0.173.0/codex-rs/agent-message-board-host/src/lib.rs#L245-L295)

## Step 3 adapter evidence

Before Step 4, the [retained Step 3 candidate](https://github.com/jresearchsoftware/codex-relay/commit/fc02488397ce9f0aa0fe7374c684a0c516e19f9a) exercised a bound recipient on the real 0.173.0 Unix socket with a deterministic loopback model. A wrong project was rejected before enqueue. The disposable fixture observed one matching input after it discarded the enqueue response, then recovered it across a daemon restart with no resubmission. It also resumed an unloaded recipient in that environment, delivered synthetic pre-start and manual-handoff references, and delivered a synthetic Writer reference to a fixture-selected replacement. Its [historical Writer Outcome](https://github.com/jresearchsoftware/codex-relay/pull/321#issuecomment-7421719215) records the qualification and terminal boundary. This remains evidence about the transport and the prototype; the role exchange above uses native agent collaboration.
