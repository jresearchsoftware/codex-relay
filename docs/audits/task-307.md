# Task 307 result and continuation boundary assessment

[Task #305 Step 1](https://github.com/jresearchsoftware/codex-relay/pull/306#issuecomment-7220366350)
published exact candidate `a43314fb5835aea53c0d07f43ef34cd2ffd76602` with a
truthful BLOCKED Outcome. A [trusted Task Decision](https://github.com/jresearchsoftware/codex-relay/issues/305#issuecomment-7272764108)
removed a repeated TEST Desktop observation from source acceptance. Reviewer
still required a successful Outcome status, and a second execution was admitted
for the same candidate. [Task #147](https://github.com/jresearchsoftware/codex-relay/issues/147)
concerns mistaken terminal classification. This correction assumes the original
classification is accurate. It extends [Task #283's](https://github.com/jresearchsoftware/codex-relay/issues/283)
PC-014 assessment to the acceptance and continuation boundaries.

| Transition or check | Owning guarantee and disposition |
| --- | --- |
| Issue or PR launch | GitHub identifies the authenticated native event and target. Writer verifies the configured owner, current Task/CR, exact admitted target and replay identity, then reserves execution and allocates Step. A user with label access or a copied event can otherwise start protected work. Keep checks for exact native source, owner and launch consumption. |
| Fresh launch after App Server settlement | Writer's protected original lifecycle proves containment, and publication receipts distinguish no send from an unresolved push, PR creation, ready-label mutation, handoff, or Outcome write. GitHub's completed workflow and current ref cannot prove that the original controller and descendants settled. Missing Outcome by itself does not hold a fresh launch. Original execution, recovery and replay keep their admitted identity. |
| Same-CR continuation at a changed head | The reviewed head remains the source of the CR's findings. A new admission at a different head under that CR requires the existing protected Writer publication, exact native terminal Outcome, and current ref and ancestry checks. GitHub's current PR head alone supplies no link to the original admission. A consistent terminal status supplies historical evidence in either branch of the path. |
| Existing or ambiguous work and publication | Writer checks protected reservations, exact PR/branch and unresolved publication. GitHub allows concurrent actions and cannot correlate them with one admission. Keep uncertainty handling and original-attempt recovery. Before owner Ready, confirm the prior attempt settled and no active work or publication ambiguity affects the candidate. Keep a Draft on active or unconfirmed work. |
| Executor handoff | Writer owns contained execution, trusted object import and its bound result. GitHub's push/PR responses do not establish which admission produced the candidate or whether Writer verified its publication. Keep the durable exact-result and intended transition readbacks, duplicate suppression and original Outcome. The documented Ready path uses the settled result. It needs no new worker, Step, Outcome, or Draft/Ready endpoint. |
| Manual session | Checkout location, obtainable tools and permission are execution prerequisites when the Task requires them. The connected client and owner choose the suitable session and navigation. Chat creation, relocation and display placement supply no execution authority. |
| PR preview and review | Reviewer verifies configured native actor, canonical Task/current Decisions, authentic Writer provenance, relevant terminal result, unique current exact head and PR target. GitHub accepts commit-specific reviews but does not bind them to Relay's Task or Writer result. Remove status-as-eligibility filters. Preserve current authority drift confirmation on the same review call, exact native body/digest, freshness, pre-POST revalidation and replay. A Draft can receive an independent negative finding. Native positive acceptance requires Ready under Relay's rule. |
| No-PR result | Reviewer reads back the selected native Writer result, exact admission or retained Request, effective authority, findings and warning/limitation disposition. Remove the terminal status filter. The independent evaluator decides whether the bounded result satisfies current criteria. An open source PR still uses its native review path. |
| Integration, closure and continuation | The trusted owner channel verifies native approval, effective policy, explicit holds, closure target, required evidence and applicable checks. GitHub executes the guarded squash merge and enforces its protections, serves exact effect readback and closes the designated Issue when supported. GitHub alone cannot decide whether a given Task criterion is satisfied or whether the approved bounded result completes the whole Task. Keep a guarded full reviewed SHA and approval provenance. Keep rejection of unsafe closing links before posting a decisive approval, which can satisfy a GitHub integration prerequisite even though the Task did not authorize the closing effect. Mergeability estimates remain observations, and provider refusals govern the attempted protected action. |

The old status filters treated execution success as evidence of artifact
readiness. Relabeling the Outcome would lose accurate history. Rerunning Codex
for the same artifact would add effects without resolving any requirement.
The selected route reuses the established authenticated Ready action,
independent review and guarded continuation. The existing Writer format
distinguishes a reported starting SHA with `Durable/published head: NONE PUBLISHED`
from a published candidate. A terminal receipt for the former remains available
as execution evidence.

CR-307-001 used FPF C.11.DUA and SYSE.6 at edition
`4d41bbdc142b072a3c0d57bd3ada09f3f6e63333` to compare keeping the historical
Outcome gate, recovering an Outcome before every new admission, and using the
existing settlement and Writer effect checks. The status gate adds a recovery
demand without reducing concurrent-work or write ambiguity once those checks
are satisfied. Original-attempt recovery still has value when a protected
effect remains uncertain or an exact result needs recovery for assessment.
Direct admission reuses the established containment, effect, ref and authority
checks under the Writer mutex. The regression tests exercise both branches
without changing the original attempt record into a replacement result.
[C.11.DUA](https://github.com/ailev/FPF/blob/4d41bbdc142b072a3c0d57bd3ada09f3f6e63333/FPF-Spec.md)
and [SYSE.6](https://github.com/ailev/FPF/blob/4d41bbdc142b072a3c0d57bd3ada09f3f6e63333/DPFs/Engineering%20DPF%20Suite/SYSTEMS-ENGINEERING-PRINCIPLES-FRAMEWORK.md).

## Shared Governance proposal

Offer the following change to
[Shared Governance](https://github.com/jresearchsoftware/shared-governance)
through its own project context. Target TH-028 in the adopted edition
`d17349760d881bad43d7e50f313ef8e53920b797`.

Preserve the executor's default Draft handoff for active, blocked, failed,
incomplete or uncertain work and its verified Ready handoff for successful
delivery. Clarify that after a verified settled terminal handoff, an authorized
owner or delegate may mark the exact durably published candidate Ready through
the project's ordinary channel after disposition of the stopping reason.
Retain the original execution result and existing checks and holds. The
independent evaluator assesses the candidate against effective authority and
the owner verifies any separate integration and completion conditions.
A material change to requirements uses TH-003. The native Ready action by itself
requires no fresh execution, replacement Outcome, Step or additional Decision.
TH-006/007/008 reserve a new Step for a new execution cycle. Clarify that an
owning product may use trusted technical settlement and reconciled external
effects to bound a newly authorized cycle when a historical Outcome is absent.
The original absence remains historical evidence and provides no acceptance or
authority for recovery. TH-009 already treats thread titles as navigation.

Relay's owner-admitted Task #307 supplies the local authorization recorded in
the [Relay binding](../relay-guidance-ownership.md#result-and-acceptance-bindings).
The producer's acceptance, release and any later consumer adoption belong to
their respective project contexts.

## Qualification scope

The local Reviewer loopback tests call the actual MCP handlers, typed
Decision publication, exact-head native review publication/readback and
continuation receipt. The fixture provides GitHub's Draft/Ready state and
Reviewer App responses, so it establishes the Relay decisions around those
interfaces. A separate local fixture drives Writer's native-label admission and
the App Server settlement entrypoint against a synthetic completed workflow
and native terminal observation. It preserves the same original admission,
journal, unpublished commit and missing Outcome, consumes one fresh owner
event and allocates one Step. Active or unverified containment and incomplete
publication retain their holds. An independent native result and authorized
continuation still require the owning channels. The governing Developer checkout
has no authorized native TEST
GitHub actor or integration channel. Verification of an actual owner Ready
action, independent native GitHub APPROVE and guarded continuation remains
native qualification for the owning actors after publication.
