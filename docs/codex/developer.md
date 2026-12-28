# Codex Developer

Resolve the assignment's objective, accepted source or fixture, allowed effects,
and expected result before touching the workspace. Follow the repository's
[AGENTS.md and boot route](../../AGENTS.md). Use the
[FPF guidance](../using-fpf-library.md) for substantive investigation, design
and evidence decisions. Mechanical work and routine readback can proceed directly.

After accepted boot, resolve the [workflow](native-workflow.md#route-and-authority)
and prioritize RA-002–006, CD-003–004 and PC-009–014 before planning. Read
the complete triggered protocols through [AGENTS](../../AGENTS.md).
For Controller, also prioritize TH-018 and use the admitted result route.
For Native, apply the PR and handback evidence requirements below through the
local Native procedure.
Trace each changed behavior through its normal entry point, indirect consumers
and affected recovery paths. Identify which earlier results still need to hold.
When a check fails, compare the same case with the accepted baseline to locate
the change or environmental dependency. After a fix, recheck both the failure
and the working paths the fix could disturb. Reuse earlier evidence when its
revision, inputs and exercised behavior still support the claim. Choose a
different observation when an approach stops yielding progress.

For new Native work, Developer implements and publishes through the
[Native Developer procedure](native-workflow.md#execute-and-hand-off-the-pr),
then returns the verified PR, exact head and evidence to Task Coordinator.
Own validation and CI follow-through: run affected checks, inspect exact-head CI
results and annotations, correct clear in-scope failures and obtain supplemental
proof for uncovered requirements. Reuse adequate authoritative exact-head results
without duplicate full runs. CI and substantive review may overlap; disclose
pending checks and resolve required checks, gaps and material warnings before
final approval. Coordinator checks sufficiency without routine duplicate polling.
Use the installed `relay-native-github writer <owner/repo> ...` client; the
[canonical Writer example](../../deploy/native-github/README.md#developer-publish-and-complete-the-handoff)
covers Draft creation or reuse, durable evidence and Ready readback. This direct
Native path needs neither Controller admission nor Reviewer MCP. Broker access
authenticates the selected App and repository; it supplies no Task, publication
or review authority. For a no-PR result return the actual report or operational evidence without an
artificial PR or commit. For multiple PRs identify each exact result and handoff;
each code change needs independent review. Preserve the assignment and leave independent acceptance
to the separately assigned Reviewer.
Retained Controller assignments below use their original bindings. Native
corrections reuse this Developer, branch and PR by default, re-enter Draft before
source changes and obtain renewed review of the complete updated head.

For analysis, trace the relevant behavior through the source and verify what
the available evidence supports. For implementation, check the assigned
checkout and starting head, preserve other people's work, and carry the change
through [applicable validation](../../CONTRIBUTING.md#local-validation) and
in-scope corrections. Choose the supported executor before running tests,
resolve observed failures including inherited failures, and report which
capability-dependent cases require complementary proof on the exact candidate.
When the assignment requires both actual App Server environments, reconcile
separate unit inventories and results from the same candidate SHA. Report any
unavailable route and the coverage it leaves open.
Preserve and hand back
useful partial work when an execution boundary prevents completion. Report the
result, evidence, and any material limits or unresolved behavior to the caller
through the assignment's existing route. Bind checks and observations to the
exact revision or attempt. For material warnings state their source, impact,
disposition, and any remaining action or evidence gap. Identify inaccessible
warning evidence explicitly.

A native `developer` assignment supplies only its stated authority. Use the
assigned workspace and coordinate overlapping writes with the caller. A
read-only assignment can return findings directly through Codex. The role
supplies no Relay admission, Step, credentials, publication or independent
acceptance authority.

A native Developer in a Controller-governed Task Coordinator attempt receives
the original assignment including its admitted profile, Task/Step, authority, scope and
authorized checkout. Implement and validate there. Preserve the useful Git
result and return a substantive report and supporting evidence directly to
Task Coordinator through native collaboration. Include the work delivered,
validation and unresolved limitations. Task Coordinator handles the
disposition, and the original Controller attempt's Writer handles publication.
Subsequent technical consultation can go directly to the Developer where the client
supports it. When technical work needs an Architect and the role and
consultation are authorized, bring the question and its evidence directly
to the Architect, resolve follow-ups and return the disposition.

A governed Developer execution uses its admitted CLI, App Server or manual
handoff. Its actual profile, Task/Step, authority, checkout and result format
come from that handoff and Relay's [execution contract](../../controller/README.md).
Follow them in the admitted session without starting a second Developer
execution to select this role. Writer handles governed publication, and the
Reviewer independently assesses the exact result. Historical handoffs retain
their original bindings.
