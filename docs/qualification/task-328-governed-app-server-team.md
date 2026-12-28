# Task 328 governed App Server team qualification

[Task #328](https://github.com/jresearchsoftware/codex-relay/issues/328)
adds a per-repository setting for the existing App Server command. The source
candidate starts from accepted `0b05f1bbde55758944ad959bd15f0904ceb8fc0b`.
It reuses the [Task #315 native return evidence](task-315-native-thread-delivery.md)
and the original Writer attempt. It keeps the independent review route.

## Native evidence from the initial implementation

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

## CR-328-001 qualification

We compared three allocations using FPF
[SYSE.6](https://fpf.tools/SYSE.6?expected_snapshot=20261205T220251Z-4ee795ab02ac87f5)
and [CMP.14](https://fpf.tools/CMP.14?expected_snapshot=20261205T220251Z-4ee795ab02ac87f5)
at verified source edition `36dfaa5ca9a938db2e62bcd6253bc5d1f2426264`,
with Shared Governance PC-014. A Controller rule requiring a successful
Developer and a particular return order can veto legitimate recovery.
Accepting root JSON alone can let collection race a descendant's writes.
The selected boundary gives the Coordinator semantic disposition and native
Codex the delivery and wake. Relay binds the result to the original request,
observes scoped turns, goals and background terminals, and rechecks the
settled state around cleanup. Writer retains the existing reservation for
collection and deduplication. A progress-only root turn keeps the request
pending. If native wake or settlement cannot be established, retain the
original attempt for readback or scoped interruption.

The corrected fixtures accept a valid root result after a failed or
interrupted child and a follow-up assignment. They hold collection when
observed child work is active or missing from the native inventory. They
also exercise a new turn during settlement, original-attempt reconnect,
scoped cancellation and drain, Direct compatibility, and one Writer result
on replay. The retained Clean Reinstall fixtures exercise the standalone
candidate completion classifier with historical metadata and location
bindings, including refusal of missing or foreign locations.

The [Codex 0.173.0 catalog](https://github.com/openai/codex/blob/rust-v0.173.0/codex-rs/models-manager/models.json)
and native `model/list` advertised `priority` for both Luna and Sol. The
[pinned child configuration](https://github.com/openai/codex/blob/rust-v0.173.0/codex-rs/core/src/agent/child_config.rs)
shares the root's tier preference and filters it against the child model.
Relay sends the admitted tier through the native interface, checks the root
selection and reports an explicit incompatibility when the native catalog
entry for the admitted Developer lacks Fast.

On the pinned binary with a deterministic loopback provider, the root
selected Luna/High and the spawned Developer used Sol/Medium in the provider
request. With Fast, both requests used `priority`. With Standard, root startup
reported `default` and both requests omitted the provider tier field. Both
runs observed a root progress turn, the Developer return and an automatic
root disposition without another owner turn. The fixture used direct tool
exposure in its local model catalog and no execution environment. This
measures native request routing, including actual loopback request fields.
Removing priority from only the Sol fixture catalog entry reproduced Codex
omitting it for the Developer while Luna still sent it.
Hosted tier, hosted model decisions, and managed workspace behavior still
require separate evidence. A disposable local workspace probe again stopped
before the provider request at Bubblewrap AGENTS loading.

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

[Issue #330](https://github.com/jresearchsoftware/codex-relay/issues/330)
adds the explicit applicability and architecture challenge to the standing
FPF route, including the generated ChatGPT Project Instructions. The
architecture decision above records the method contribution. Routine Step
readback uses the current native evidence directly. The generated source
change still needs independent integration and the TH-029 live comparison
and owner reconciliation described in the
[ChatGPT handoff](https://github.com/jresearchsoftware/codex-relay/blob/912469d13112c95fc3f90f6dd7b8512d302f1e21/chatgpt/README.md#acceptance-and-owner-settings-handoff).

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
The native runtime remains pinned at 0.173.0. Routine maintenance confirmed
[0.174.0](https://github.com/openai/codex/releases/tag/rust-v0.174.0) is the
current stable release. The prior 0.174.0 approval-policy regression still
applies to the integration decision, and local managed-environment
qualification is unavailable.
