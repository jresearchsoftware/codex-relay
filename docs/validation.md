# Native validation scope and evidence

Developer owns coverage, focused feedback, CI observation and in-scope remediation.
Coordinator resolves gaps and arranges complementary evidence. Independent Reviewer
may start while CI runs and withholds final approval until required checks,
material warnings and evidence gaps resolve for the complete current head.
Use the [Native assignment and handoff](codex/native-workflow.md), current Issue
requirements and [validation commands](../CONTRIBUTING.md#local-validation).
Historical assignments retain their frozen requirements.

## Count adequate evidence once

Run focused checks while implementing, publish Draft through Native Writer and
observe the actual CI run. A trusted equivalent pass for the exact published
revision can satisfy the same ordinary checking obligation without another full
local run. Before reusing it, establish:

- The full head, required base/comparison, input configuration and relevant tool
  versions match the obligation. A pre-commit working-tree result alone cannot
  prove a published head. A new head requires current proof.
- The authoritative check producer, workflow path, event, run/attempt and check
  identity are the intended ones. Inspect commands, outcomes and diagnostics in
  native job logs; a green summary or matching test totals is insufficient.
- The command selection covers the affected guarantees, including indirect
  consumers. Record the selected scope and material exclusions.
- The executor supplied the required capabilities. Inspect skip reasons and
  missing execution phases. A Standard pass with privileged skips supplies no
  privileged proof; a collected case without phases did not execute.

Reuse reconstructible run/check records in the PR. Supplement the missing scope
or capability. Repeat for changed inputs, a material environment difference,
diagnosis, missing proof or an explicit independent requirement. Developer fixes
safe in-scope failures in the same assignment, updates the published revision and
evidence, and returns it for complete-head reassessment. No second CI feedback
service, extra Writer exchange, automated verdict or serial review-start barrier
is needed. An inaccessible required log or ambiguous check identity remains a gap.

For example, after exact-head Public CI executes the required ordinary Node,
pytest and source checks, a second equivalent full local invocation adds no proof.
If the same run skips root-owned filesystem tests required by the Task, obtain
that required capability on an authorized executor. If the head changes from A
to B, A's green run cannot prove B: observe B's current checks and reassess the
complete B result. Until missing required proof exists, Reviewer cannot approve.

## Conservative Public CI rules

[`scripts/validation-scope.py`](../scripts/validation-scope.py) is a small explicit
allowlist. Each job compares the entire PR from its merge base to the exact head
using complete Git history. Rename detection is disabled so both old and new
paths participate; deletions participate too. Missing/ambiguous history, invalid
revisions, shallow comparison, unsupported path/status, empty changes or unknown
dependencies select full ordinary coverage. Known bounded categories can combine:
all three retain the same source/delivery and focused deployment commands, so the
union is already covered. The `bounded` selection names that known union in logs.
There is no general dependency engine.

| Scope | Changed inputs | Retained coverage |
| --- | --- | --- |
| Documentation | `README.md`; Markdown under `docs/qualification/`, `docs/evidence/`, `docs/audits/` | Common source/delivery checks and focused deployment dependencies |
| Roles | The six `.codex/agents/*.toml` role definitions; their six `docs/codex/` guides and `role-cards.md` | Common source/delivery checks and actual `deploy/tests/test_local_codex_roles.py`, workflow and selector regressions |
| Dispatcher | `packages/notification-dispatcher/` and its four explicitly owned qualification/measurement/probe scripts below | Common Node package regressions, Dispatcher structural/integrity qualification, delivery checks and focused deployment dependencies |
| Bounded combination | Any union of the three known categories, such as Dispatcher plus its qualification report | The complete common source/delivery and focused deployment union; no component requirement is removed |
| Full | Every push to `main`; unknown, shared, ambiguous or sensitive changes and unsafe mixtures; all other paths | Full ordinary source, deployment, CLI, installed-runtime and publisher checks |

Common source checks remain whitespace (working tree and committed diff), full
`npm test`, pinned governance regeneration/provenance, VibeVM/role/delivery
qualification, Dispatcher structural qualification, three Native consumers and
candidate scanning. Scanner diagnostics run in the deployment job. Every narrow
scope also runs local-role, workflow, selector and evidence-reuse pytest files through the normal
deployment entrypoint. This retains deployment-tree dependencies of role documents.
Dispatcher ownership also covers these exact paths:

- `scripts/qualify-notification-dispatcher.py` and `.ps1` export/project and qualify
  only the independent package. Its Node package tests exercise the structural
  qualifier and actual PowerShell fixture path.
- `scripts/measure-notification-dispatcher.mjs` measures deterministic package
  behavior and is imported by the package work-comparison regression.
- `scripts/notification-skill-probe.mjs` creates an isolated Skill-translation
  fixture using the selected Dispatcher helper/session, without live API effects.

The measurement and probe scripts receive Node syntax checks when present.
Their introducing component revision must retain the applicable package tests;
explicit Windows/model-translation qualification remains separately required when
assigned. Generic Markdown reports under the listed evidence directories can
accompany any bounded component. No Task number or report-name match is used.

In narrow scopes only, the rest of deployment pytest, privileged paired Project
Root refresh, Codex CLI installation/service probes and the disposable Debian
installed-runtime probe are excluded. They exercise installation/runtime/runner
inputs outside these allowlists. The named jobs remain present, explain those
exclusions and execute their applicable work. No installed effect or privileged
capability is inferred from a scoped success. Sensitive instructions such as
`AGENTS.md`, governance/boot, Native workflow, validation guidance, selection rules,
workflows, shared validation scripts, deployment, runtime and runner changes use
full ordinary coverage. The four proven Dispatcher-specific scripts above are
component inputs; their shared toolchain, Publisher/provider and other unknown
inputs remain full. Different bounded categories alone do not force full scope.
An added common Native workflow or unknown dependency does.

Each job checks actual required step outcomes before exposing its completed scope.
Deployment CI summarizes its existing case report into setup/call/teardown,
inclusive fixture setup and direct subprocess counts. Paired Project Root refresh
has a separate report. Only safe aggregate timings and normalized case labels
reach the step summary; raw reports, arguments and failure diagnostics are not
uploaded as profiling artifacts. Timings are diagnostic and impose no threshold.
The paired refresh capability report requires all selected cases to pass, with
no skips; attributable Standard skips remain permitted in the ordinary trees.
Full ordinary CI runs the two deployment trees through separate Standard-only
entrypoint processes on the same runner. The supervisor first collects the full
inventory, then requires both successful reports, disjoint IDs, no deselection
or collection issues and the complete selected inventory with executed phases.
Standard skips require their original reason. Cancellation interrupts and waits
for both direct children; tests own any separate process groups they create.
Each entrypoint retains private scratch and its existing whole-tree preflight;
CPU, memory, `/tmp` and `/dev/shm` remain shared runner resources. This does not
split or replace the full single-invocation zero-skip Privileged contract.

`Candidate checks` retains its stable name and requires every named job to succeed
with the same valid completed scope. A missing, failed, cancelled or skipped
required command/job, a missing completion output or an inconsistent selection
fails the aggregate. Failure-path fixtures exercise misleading green conclusions
and missing proof without deliberately breaking live CI. Inspect source and logs
in review; outputs do not independently certify arbitrary candidate code.

To inspect a candidate comparison locally (full SHA values are required):

```sh
GITHUB_EVENT_NAME=pull_request BASE_SHA=<base-sha> HEAD_SHA=<published-head> \
  python3 scripts/validation-scope.py
```

The selector only reports scope. It does not replace explicit Task requirements,
grant acceptance or automatically launch privileged work. For local focused
feedback use the existing commands and named test paths. Unknown impact warrants
the full ordinary commands; explicit assignment requirements can add proof even
when public CI selects a bounded scope.

## Ordinary checks and full qualification

Choose qualification by affected guarantees and explicit Task requirements.
Selecting a Privileged host alone does not require full deployment qualification.
Relevant installation, upgrade, Apply/Recover/Repair, runtime and runner changes,
validation changes requiring privileged evidence, and explicit assignments retain
their full disposable qualification. Preserve the single complete zero-skip
invocation required by [CONTRIBUTING](../CONTRIBUTING.md#local-validation) and
[deployment qualification](../deploy/README.md#qualification); complementary partial
runs cannot be combined into that claim. #119 retains its own full qualification.

The optional [complete Privileged supervisor](../deploy/README.md#optional-complete-privileged-qualification-supervisor)
overlaps independent complete source and installed scopes in separate disposable
containers. It retains the full ordinary pytest invocation and installed-driver
assertions. Compare its serial and overlap modes on the same immutable head and
image, including their common setup/export/cleanup boundary; separate CLI and
installed Unix-boundary proof remains applicable. Changes to this shared
validation machinery retain full ordinary CI.

Public CI uses disposable hosted effects, with its documented modeled externals.
It does not prove shared installation, live credentials, paid-model access,
production readiness or all obligations of full Privileged TEST. Standard work
has no shared TEST claim. When necessary evidence is unavailable, complete safe
available work and return the exact missing proof and responsible next actor to
PM before acceptance. No source/CI result supplies Apply, merge, release, closure,
access or live-operation authority.
