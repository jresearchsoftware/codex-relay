# Task workflow

The canonical Relay user manual is maintained in the
[Codex Relay Skill](../packages/codex-relay/skill/SKILL.md). Read its
[workflow](../packages/codex-relay/skill/references/workflow.md) and only the
conditional references needed for the current action. The separately packaged
manual is guidance, not proof that a consumer installation or connected App is
qualified. [Guidance maintenance](relay-guidance.md) covers source assembly and
provenance; product contracts remain the implementation references below.

## New Relay work

Use the [local Native workflow](codex/native-workflow.md) and
[Native Skill](../.agents/skills/codex-relay-native/SKILL.md) for new work in this
repository. The Issue holds current agreed requirements in ordinary prose;
PM maintains it, launches clear owner assignments and verifies integration and
completion. No service fields, formal Decisions, Step, admission, machine
Outcome or executable CR are required. Short inquiries can stay in conversation;
substantive no-PR results and multi-PR Tasks use actual artifacts and independent
assessment. [Role guides](codex/role-cards.md) own responsibilities and the
[Issue template](../.github/ISSUE_TEMPLATE/codex-task.md) is an authoring aid.

The following product references describe installed consumers and retained
Controller/standalone assignments under their original terms. They do not
supply a fresh Controller route for Relay development or override Native rules.

## Owner acceptance and execution routes

See the manual's [owner acceptance and execution routes](../packages/codex-relay/skill/references/workflow.md#owner-acceptance-and-execution-routes)
for verified owner acceptance by merge, expressly authorized standalone/manual
work and the distinction from Relay-admitted results. The supported direct GitHub owner
sequence lives in the [continuation contract](../contracts/README.md#authorized-continuation-after-independent-acceptance).

## From Task to completion through Relay

Follow the manual's [authoring and admission](../packages/codex-relay/skill/references/workflow.md#author-and-admit-current-work),
[result publication](../packages/codex-relay/skill/references/workflow.md#one-canonical-outcome)
and [independent acceptance and continuation](../packages/codex-relay/skill/references/workflow.md#independent-acceptance-and-authorized-continuation).
Implementers use the [authority](../contracts/README.md#github-native-task-authority),
[routing](../controller/README.md) and [Reviewer capability](../reviewer/README.md#current-protocol-capabilities)
contracts. The [Issue template](../.github/ISSUE_TEMPLATE/codex-task.md) remains
the repository authoring baseline.

For another Issue Step after the preceding result PR merges, apply the usual
ready command to the Issue. Writer can start at the authorized base with the
task branch absent or already pointing to that commit. An existing continuation
can instead use the exact head authorized by the Task or retained by Writer.
A different branch tip or conflicting open PR needs reconciliation. See the
[Writer branch contract](../controller/README.md#issue-authorized-implementation-continuation).

After an automatic no-change Issue Outcome with no published Task branch or
PR, apply the ordinary automatic ready command for a new Step. When Writer
verifies the protected admission and publication history and confirms the ref
is absent, execution starts from the current authorized base. This requires no
manual branch creation, dummy commit or charter edit. If the branch lookup
fails, verify GitHub read access and resolve the lookup failure before
retrying. For `TASK_BRANCH_HISTORY_UNVERIFIED`, a missing previously published
branch, or an unexpected ref, inspect the original Writer publication record
and the exact native branch and PR before issuing another command.

### Governed App Server with a Coordinator

After an owner adopts the [team target](../deploy/README.md#app-server-execution-targets),
use the ordinary `codex-ready-app-server` command on the agreed target.
Open the Task/Step thread to follow the Coordinator's assignment and
disposition. Its native Developer uses the same admitted attempt at the
resolved implementation profile. Codex wakes the Coordinator for the
Developer's return. The original routing run and Writer Outcome carry the
durable result after the Coordinator returns its disposition and the controller
verifies that work in the attempt has settled. Use the
[Task Coordinator guide](codex/task-coordinator.md#enter-an-admitted-app-server-attempt)
for role behavior and the [controller contract](../controller/README.md#lifecycle-admission-and-drain)
for the original-attempt recovery path.

## Relay development model recommendations

For this repository's Task budget recommendations and their evidence, follow
[root model guidance](../AGENTS.md#model-recommendation-references) to the locked
passive Landscape flow. This is a project development reference, not part of
the standalone Relay Skill. Owner selection, explicit Task/CR profiles and
consumer settings retain authority; the existing project defaults remain
`gpt-6.1-sol / xhigh / Subagents On`. Reading recommendations cannot change an
admitted profile. The [subagent binding](codex/SUBAGENTS.md) routes the separately
adopted delegation policy and retains Relay-specific boundaries.

## Decisions, closure and subsequent work

See the manual's [decisions and closure](../packages/codex-relay/skill/references/workflow.md#decisions-closure-and-subsequent-work).
Internal definitions live in [Task authority](../contracts/README.md#github-native-task-authority)
and [closure authoring](../contracts/README.md#closure-policy-authoring).

## Native PR Change Requests

See the manual's [Change Requests and remediation](../packages/codex-relay/skill/references/workflow.md#change-request-and-remediation).
The [controller contract](../controller/README.md#same-cr-continuation-at-a-published-result)
defines same-CR continuation at a verified published result. The
[Reviewer contract](../reviewer/README.md#independent-review-and-finding-provenance)
defines independent finding provenance.

## Visible evidence, warnings and recovery

See the manual's [warning evidence and recovery](../packages/codex-relay/skill/references/diagnostics.md)
and [canonical Outcome](../packages/codex-relay/skill/references/workflow.md#one-canonical-outcome).
Repository development retains its [execution policy](execution-policy.md),
[warning disposition](execution-policy.md#execution-warning-disposition) and
[TEST Environment Authority](execution-policy.md#test-environment-authority).

## Installed and in-flight compatibility

See the manual's [installed protocol and retained-attempt compatibility](../packages/codex-relay/skill/references/compatibility.md).
Internal v4 and retained-v3 definitions remain in the
[authority contract](../contracts/README.md#github-native-task-authority).
Repository [AGENTS.md](../AGENTS.md) and
[CONTRIBUTING.md](../CONTRIBUTING.md#keep-workflow-documentation-current) retain
local development instructions and documentation-maintenance obligations.
