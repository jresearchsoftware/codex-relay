# Task 333 native report qualification

The new App Server handoff separates the Coordinator's report from native
settlement and Writer's collection and publication observations. Task #328
supplies the previous native team, profile and idle-wake evidence. This record
covers the retained incident and the changed report boundary. [Task #333](https://github.com/jresearchsoftware/codex-relay/issues/333), [Task #328 qualification](task-328-governed-app-server-team.md)

## Retained Task 331 attempt

Actions run `47710465462`, attempt `run-47710465462`, reported
`APP_SERVER_TEAM_RESULT_UNVERIFIED` with checkout as the last verified boundary,
a started child and no published head in its terminal result. The original
runner slot's protected finalization archive and fallback capsule agree on
the execution boundary, retained cleanup and unknown containment. Their native
causal evidence is marked unavailable. They preserve the controller exception
without recording which disposition or descendant predicate failed.
[Original routing job](https://github.com/jresearchsoftware/codex-relay/actions/runs/47710465462/job/146274716275)

Read-only history from the bound native endpoint returned exactly two
completed Coordinator turns in thread `01a24d7b-2689-7870-a550-1c8fb6c0d5c1`,
both attributed to the original turn
`01a24d7b-3238-7b43-a2c8-884eebb5fbef`. The original turn retained its client
assignment marker. The sole descendant, Developer thread
`01a24d7b-f965-7ae3-b6a1-6d04ff1fe6eb`, had two completed turns under that
causal root.

| Coordinator turn | Native item order and timing |
| --- | --- |
| Original turn `01a24d7b-3238-7b43-a2c8-884eebb5fbef` | Progress recorded as `final_answer` started at `1796596308404` ms and completed at `1796596309709` ms. The completion activity for Developer turn `01a24d7b-fa73-75d1-9790-0982de5fa0b6` was subsequently recorded on the original turn at `1796597389156` ms. |
| Later turn `01a24d7e-7083-7cd1-9384-8cfd2735bdac` | This turn began before the first Developer turn completed. The Coordinator interacted with the same Developer at `1796597400322` ms. The completion activity for follow-up Developer turn `01a24d8c-c302-78e0-93f2-cfcb8f6afb96` completed at `1796597444883` ms, before the final answer started at `1796597451864` ms and completed at `1796597459499` ms. |

The exact final item was 3,854 UTF-8 bytes and parsed as JSON with
`status: "success"` and `blockedReason: null`. Feeding those bytes through the
accepted semantic normalizer produced `CODEX_RESULT_BLOCKEDREASON_INVALID`.
The format rejection is reproduced on retained native bytes. The historical
runtime evidence still leaves other contemporaneous predicates unknown.
The report's implementation and validation claims remain executor claims.
[Accepted normalizer](https://github.com/jresearchsoftware/codex-relay/blob/e927dfcbc72b3168f8895199c3c4781279e3db48/runtime/src/codex-result-schema.mjs)

At readback the Coordinator was idle and the Developer was unloaded. Both goal
queries returned null and both user queues were empty. The Coordinator's
background-terminal inventory was empty. The Developer's inventory request
returned `-32600` with the exact native thread-not-found error for that
Developer ID. These observations describe the readback snapshot. The
inspection sent no new turn or message and made no retained-attempt,
checkout or publication changes.

## Disposable native loopback

An isolated native Codex 0.173.0 daemon ran each scenario against a
deterministic local Responses provider using the pinned catalog with direct
fixture tool exposure. The provider observed four requests per scenario,
including the Luna Coordinator, the Sol Developer and the Coordinator's
disposition. Each run used a fresh native home and no execution environment.
The fixture reused the repository's native stdio client, held the Developer
response until the intermediate root state was observable, and restarted the
daemon to verify persisted history without a further provider request.
[Native stdio probe](../../scripts/research/probe-codex-thread-queue.py), [Pinned model catalog](https://github.com/openai/codex/blob/rust-v0.173.0/codex-rs/models-manager/models.json)

| Scenario | Persisted root and Developer turn identities | Native item times in milliseconds |
| --- | --- | --- |
| Commentary followed by automatic wake | Root dispatch `01a254a5-3498-7202-859c-d8a3ecd91d21`, Developer `01a254a5-34d7-7f12-af55-3167fdbf44e1`, root wake `01a254a5-3500-75b3-bee9-bfc6142efef4` | Dispatch commentary completed at `1796716442865`. The root became idle while the Developer stayed active. The completion activity was appended to the dispatch at `1796716442879`. The wake's prose final started at `1796716442901`. |
| Progress labeled as a final answer | Root dispatch `01a254a5-389d-7b12-8b70-24a764d76258`, Developer `01a254a5-38db-71e0-8e9f-1300db5d1cb4`, root wake `01a254a5-3903-7500-910f-d8cb1a70cf78` | Dispatch `final_answer` started at `1796716443892`, the child completion item completed at `1796716443907`, and the wake's prose final started at `1796716443929`. |
| Same-turn report | Root `01a254a5-3c7c-7a31-be2e-c0111a4101df`, Developer `01a254a5-3cbd-7523-bc5b-6f9f6e1a9d40` | Native collaboration wait kept the root active. The completion activity completed at `1796716444896` and the prose final started at `1796716444917`, both in the original root turn. |
| Fast failed Developer and same-turn limitation | Root `01a254a5-405e-77d0-975f-49f386d065de`, Developer `01a254a5-40a4-7a73-8151-15e799e36d6c` | A synthetic HTTP 500 failed the Developer turn at native whole second `1796716445`. The Coordinator received the failure and its prose final started at `1796716445914`. There was no successful completion activity and the native wait item did not expose a child-specific receipt. |

Calling the candidate report inspector with the persisted native pages
accepted the prose final in the first three scenarios. Both wake cases also
withheld the dispatch report when evaluated with only that turn and its later
appended child completion activity. The measured successful return boundary
uses the native completion item's `completedAtMs` and the final text item's
`startedAtMs`. The failed-child timing is ambiguous from persisted App Server
items alone. The fixture provider confirms it received the error, while that
provider-level evidence is unavailable to the Controller. The candidate
inspector preserved the fourth report and marked its timing partial. The
Controller and Writer fixtures exercise `APP_SERVER_REPORT_TIMING_UNVERIFIED`
after settlement and preserve the report excerpt in the blocked Outcome
without inventing a PR or marking one Ready. A separate verified native blocker
fixture preserves useful collected work in a Draft PR.

In the pinned source a successful child completion emits
`subagent-completed-<child-turn-id>` on the initiating turn before delivering
native inter-agent communication. A failed turn can deliver a result without
that successful completion item. A cold read of the known unloaded root or
child consistently returned `-32600 thread not found` for the
background-terminal request. The endpoint requires a loaded thread handle
to report the session's tracked terminal inventory. Normal idle unload waits
for shutdown before removing that handle, and native session shutdown drains
tracked terminal processes. The observation applies to this native inventory.
[Pinned completion path](https://github.com/openai/codex/blob/rust-v0.173.0/codex-rs/core/src/agent/control/completion.rs#L51-L127), [Pinned terminal listing](https://github.com/openai/codex/blob/rust-v0.173.0/codex-rs/app-server/src/request_processors/thread_processor.rs#L2668-L2695), [Pinned idle unload](https://github.com/openai/codex/blob/rust-v0.173.0/codex-rs/app-server/src/request_processors/thread_lifecycle.rs#L927-L980), [Pinned terminal shutdown](https://github.com/openai/codex/blob/rust-v0.173.0/codex-rs/core/src/session/handlers.rs#L390-L410)

The Controller tests exercise native readback, missing and conflicting
evidence, continuation, cancellation, report formatting and recovery. The
publication fixture combines real local Git collection with a synthetic
GitHub API and checks the report, candidate and original attempt through
publication recovery. The loopback runs establish native delivery and history
behavior in isolation. Hosted execution of the changed contract, managed
workspace inheritance, independent review and deployed Writer publication
remain unobserved by these probes.
[Controller tests](../../controller/test/app-server.test.mjs), [Publication tests](../../controller/test/app-server-team-publication.test.mjs)
