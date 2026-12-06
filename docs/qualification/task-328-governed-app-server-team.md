# Task 328 governed App Server team qualification

[Task #328](https://github.com/jresearchsoftware/codex-relay/issues/328)
adds a per-repository setting for the existing App Server command. The source
candidate starts from accepted `0b05f1bbde55758944ad959bd15f0904ceb8fc0b`.
It reuses the [Task #315 native return evidence](task-315-native-thread-delivery.md)
and the original Writer attempt. It keeps the independent review route.

## What the tests observed

- On a disposable native Codex 0.173.0 daemon with a deterministic Responses
  fixture, `thread/start.developerInstructions` reached the root provider
  request. The root selected Luna/High. The fresh `developer` spawn selected
  Sol/Medium, and its request contained the Developer instructions and
  assignment. The initial root turn finished while the child remained active.
  When released, the child returned through native collaboration. The first
  root turn gained a `subAgentActivity` completion item with the child's
  turn ID. A new root turn received the Developer report and emitted the
  structured disposition with the original causal root. No owner message
  triggered the wake. A separate native run interrupted the child by its
  original child turn ID. It reported `interrupted` and the root's dispatch
  remained its only turn in the readback.
- Controller fixtures cover scoped child activity, a short same-turn result,
  dispatch loss and reconnect during native continuation, a dispatch response
  that looks terminal, the idle gap before disposition, cancellation,
  unavailable wake, Developer profile substitution and the direct path.
- The Writer fixture uses real local Git object collection and a synthetic
  GitHub API. One admitted Step retains its reservation through interruption
  of the controller connection. A recovered result creates one non-closing
  Ready PR and one Outcome. A repeated observation recovers that Outcome.

| Native loopback observation | Identity and order |
| --- | --- |
| Initial Coordinator turn | `01a24b3b-433d-7100-972b-20746226a196`; progress at 166 ms past the second |
| Developer return | `01a24b3b-4468-72b1-a5d2-ec8dea5d69ba`; completion item on the initial Coordinator turn at 244 ms |
| Automatic Coordinator disposition | `01a24b3b-4523-7b83-95ee-6a675d583f75`; same causal root and final JSON at 324 ms |

The native probe above used no execution environment. A second attempt with
the local workspace environment and a bounded Git implementation command
stopped at root `thread/start`: Bubblewrap could not build the filesystem
helper for AGENTS loading. The loopback provider received no implementation
request in that run. Hosted role decisions, project guidance traversal,
managed workspace inheritance and live Writer publication need the installed
qualification below. The profile observations are native selections and fixture
requests. Actual hosted backend model and effort are unavailable here.

The [FPF CMP.14 pattern](https://fpf.tools/CMP.14?expected_snapshot=20261205T220251Z-4ee795ab02ac87f5)
at edition `36dfaa5ca9a938db2e62bcd6253bc5d1f2426264` informed the settlement
condition. The same causal root and native child turn connect dispatch to
completion and disposition. Parent history can gain completion evidence
after a dispatch turn finishes, so an idle root with an old final response
cannot release collection. Reconciliation reads the same attempt and leaves
effect deduplication to the original Writer reservation.

## Small improvements and installed follow-through

[Issue #327](https://github.com/jresearchsoftware/codex-relay/issues/327)
is addressed in the role handoff and Coordinator guidance. The Developer
owns technical work and its evidence. The Coordinator dispositions the
return and asks for consequential gaps to be resolved in the same assignment.
The installed exercise should observe that division on real work. The
[owner's earlier role experiment](https://github.com/jresearchsoftware/codex-relay/issues/327#issuecomment-7456527139)
reported independently selected profiles and a short same-turn return, with
some targeted technical rechecking still performed by the Coordinator.

[Issue #314](https://github.com/jresearchsoftware/codex-relay/issues/314)
keeps its existing [FPF guidance](../using-fpf-library.md). The new root
entry and native Developer instructions reach that guidance. Reuse the
[owner's ordinary Coordinator evidence](https://github.com/jresearchsoftware/codex-relay/issues/314#issuecomment-7456287331)
and accepted hosted Developer evidence from #315. Observe substantive use
and a simple case without extra ritual where the installed task naturally
supplies them. Future roles and separate unresolved client/access
qualification remain with #314.

After independent exact-head acceptance and separately authorized activation,
exercise one ordinary `codex-ready-app-server` launch on the adopted target in
authorized TEST. Use a bounded source change with an independently checkable
test. Observe the original ready event, admitted Step and checkout, the saved
project thread, the Developer's actual Git work and direct return, the
Coordinator's autonomous disposition and the original Writer Outcome. Compare
both selected profiles and the exact collected head. The existing direct
route can serve as the compatibility comparator. This Task stays open until
the installed qualification and the charter's other closure conditions are
verified or the owner dispositions the operational remainder.

## Compatibility and release impact

The installed product setting is a compatible additive interface. Consumers
opt in through the existing deployment map and review/Apply route. The
versioned 11.2.0 Skill and its self-adopted package continue to describe their
accepted release. A future Skill release that documents team adoption is a
MINOR change. Candidate source and tests confer no release authority.
The native runtime remains pinned at 0.173.0. Local managed-environment
qualification was unavailable for the relevant native path when checking
[upstream 0.174.0](https://github.com/openai/codex/releases/tag/rust-v0.174.0).
