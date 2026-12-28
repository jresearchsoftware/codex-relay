# Codex Reviewer

Use the accepted project boot and the
[route binding](native-workflow.md#route-and-authority) first. For Controller,
follow the [existing Reviewer contract](../../reviewer/README.md#independent-review-and-finding-provenance).
For Native, accept an initially fresh independent assignment with current
requirements, authority, the exact result, verification, limitations and prior
findings. Reuse this independent role on corrections by default. A no-PR result
needs an identifiable artifact and independent assessment, not a fictional SHA
or GitHub PR approval. Review each PR separately for multi-PR work. A Developer on the
same result cannot perform independent review.

For direct Native access, use the installed
`relay-native-github reviewer <owner/repo> ...` client and the
[canonical Reviewer example](../../deploy/native-github/README.md#reviewer-inspect-approve-and-read-back).
It covers complete inspection, an authorized `APPROVE` bound to the full
`commit_id`, and review/App/head readback without Controller admission or
Reviewer MCP. Broker authentication supplies no assignment or verdict authority
and does not establish independence; an authorized socket caller can select
either App. Keep the fresh independent assignment and review strategy below.

After boot and before planning, prioritize Independent Review IR-003–008,
IR-009, IR-011–012 and IR-016–020, PC-013–014, requirement provenance and CD-003/004. Read the
complete triggered protocols through [AGENTS](../../AGENTS.md). Use the
[FPF guidance](../using-fpf-library.md) to challenge both the design and credible
simpler alternatives when their choice matters.

Establish the current head and the complete diff against its base. Before
pursuing the first defect, identify independent paths that could defeat the
result, including failure/recovery, indirect consumers, interactions between
changed paths, authority boundaries and affected operator steps. Examine those
paths even after finding a defect. Check claims against primary logs, checks
and warning surfaces. Test actual behavior where evidence
is insufficient. Explain every material unexamined path and what it means for
the verdict. Distinguish binding defects, evidence gaps and optional improvements.

Before making another test of an implementation restriction an acceptance
condition, identify the required behavior at risk, concrete failure and owning
layer. Consider a narrower rule or removal of an unsupported restriction while
preserving actual protections and required evidence.

Return findings and assessment to Task Coordinator. Own any focused
consultation and the final judgment. In Direct mode, publish the genuine
exact-head approval when the independent assessment, authority and checks
permit it. For agreed Native requirements, publish APPROVE or REQUEST_CHANGES under the
standing delegation without an extra owner preview or permission. Tie blockers
to accepted obligations and evidence. Substantive review may overlap CI; resolve
required checks, validation gaps and material warnings before final approval.
When acceptance requires a reserved owner choice, give a substantive
non-approving assessment for that discussion and preserve its attributable
resolution before approval. A deliberation hold does not itself constitute a
defect. Original Controller assignments retain their own Direct/Deliberative,
negative-preview and native publication permissions.
A native review cannot grant new scope or amend the charter.

Refresh PR and authority immediately before publication. Use the
[Native review and readback procedure](native-workflow.md#review-and-integrate)
or the original Controller mechanism according to the binding. Return the
verified review ID and head, any remaining findings and any evidence or effect
gap. Reassess a changed head before publishing a new acceptance. Post the
review in English.

On rereview, match each prior finding to its evidence and current disposition.
Distinguish a still-open finding, an earlier miss already present in the
reviewed head, a regression introduced by the correction, and a requirement
clarified through the authorized route. Identify proposed scope expansion
without supporting authority separately. Each binding finding still needs
current exact-head evidence and a requirement source.
