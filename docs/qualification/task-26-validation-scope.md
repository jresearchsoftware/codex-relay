# Task #26: Native validation scope and reuse

Authority: [#26](https://github.com/jresearchsoftware/codex-relay/issues/26), the
29 December 2026 owner decisions in [#301](https://github.com/jresearchsoftware/codex-relay/issues/301).
Accepted source and execution guidance: `9961e2dbb10c261c3bc43e34ccded9f54bb53609`
(#421 and #422). Standard source/ordinary CI only; integration, closure, Apply,
release and shared TEST remain outside this execution assignment.

## Design and dependencies

The smallest sufficient change is an explicit path allowlist and ordinary Actions
step/job evidence. Keeping every full check for every PR was adequate but repeated
unaffected installed/runtime and deployment work. A general dependency engine,
new validation service or result registry would add maintenance and recovery cost.
The conservative fallback keeps uncertainty on the established full path.
Straightforward Git comparisons, dependency tracing and negative fixtures settle
this bounded design; no additional FPF method lookup adds a necessary operation.
Independent review still challenges scope and evidence allocation.

All six existing check names remain. The aggregate now covers all five executing
jobs, their completed matching scopes and actual required step outcomes. Source,
governance, boot/role projection, package delivery, scanner diagnostics and three
Native consumer coverage remain common. The Dispatcher structural qualifier is
explicitly retained alongside its existing Node tests. Local roles have real
consumers in `deploy/tests/test_local_codex_roles.py`; every narrow selection runs
that file plus workflow and selector regressions through the normal entrypoint.
Only bounded PRs exclude the remaining deployment/paired refresh and installed
CLI/runtime probes. All main pushes and this validation PR use full scope.

There is no production/runtime code or published package byte change. The normal
full disposable deployment enforcement is unchanged: no collection skip,
deselection, missing phase, skipped/xfail or failed phase can establish a complete
Privileged invocation. Relevant installation/upgrade/Apply/Recover/Repair/runtime/
runner work and explicit tasks, including #119, retain that single zero-skip run.
Host availability alone does not choose scope. No shared or Privileged TEST was
used by this assignment. Ordinary public CI retains its existing disposable
privileged probes and documented modeled external effects.

## Representative scenarios

The checked fixtures use disposable local Git repositories and supplied Actions
outcomes; they exercise failure paths without failing a live CI run deliberately.

| Scenario | Result and proof boundary |
| --- | --- |
| README/evidence Markdown PR | Documentation; common checks and deployment-tree dependencies retained |
| Developer guide plus Reviewer role definition | Roles; actual role contracts under `deploy/tests` retained |
| Isolated Dispatcher Skill/helper/tests | Dispatcher; full Node suite, structural integrity and delivery retained |
| Mixed docs/roles, Dispatcher plus runtime, unknown path | Full ordinary coverage |
| Selector/workflow/validation script, governance/boot/AGENTS changes | Full ordinary coverage |
| Two commits plus advanced main | Entire PR from merge base; unrelated main input excluded |
| Rename from README into unknown path; deletion | Both old/new paths and removed inputs inspected; full when unknown |
| Invalid/missing base, wrong checkout SHA, shallow history | No narrow selection; full fallback |
| Any main push | Full ordinary coverage, even for narrow-looking paths |
| Success summary with missing/failed/cancelled/skipped required work | Job evidence and aggregate reject the misleading green result |
| Valid required outcomes on corrected current result | Same job can complete; independent acceptance remains a separate decision |

Evidence reuse examples use the [ordinary workflow rules](../validation.md).
An exact published head's authoritative Public CI job can satisfy its equivalent
ordinary obligation once; there is no second full local run after that pass.
Equal totals alone do not suffice. A Standard result with privileged skips leaves
the required capability uncovered. A new revision needs its own current checks
and complete-head independent reassessment. Missing required proof continues to
prevent final approval. The test-only role replay in
`deploy/tests/test_validation_evidence_reuse.py` observes a modeled authoritative
B result, makes zero second-full-local requests, requests only a missing
root-filesystem supplement, leaves assessment pending until modeled B proof
exists, then requires current ordinary C proof and a complete-C reassessment
after correction. The root guarantee for C remains pending without C proof.
Wrong producer, base/configuration/command/head and absent phases reject reuse.
This replay and step/aggregate fixtures exercise refusal and correction; they do not simulate independent Reviewer judgment or
claim live privileged qualification.

## Validation and timing

Initial focused command:

```sh
PYTHONPATH=/tmp/relay-task26-python python3 scripts/test-deployment.py -- \
  deploy/tests/test_validation_scope.py \
  deploy/tests/test_consumer_workflows.py deploy/tests/test_local_codex_roles.py
```

Observed: **55 passed in 0.98 seconds**. The private dependency scratch supplies
pytest 8.3.5, PyYAML 6.0.2 and Jinja2 3.1.6; Ansible Core is 2.17.14. Actual local
tools are Node 22.23.5 and Python 3.11.2. Exact pinned Node 22.20.0 and hosted
Python 3.11.16 coverage comes from CI and is complementary environment proof.
The accepted pre-change full Standard requirements govern this PR itself.
The full local Standard invocation passed **1,149 pytest cases with 465 skips**
in **135.68 seconds** (136.23 s command wall time). Node passed 96 cases in 9.17 s;
deployment Node passed 27 cases in 3.66 s. Three-consumer qualification, scanner
and its regression cases, whitespace, guidance build/prepare checks, guidance
regressions, VibeVM regressions and Dispatcher structural checks all passed.
Of the 465 skips, 463 require protected root/identity/filesystem/namespace/installed
capabilities, and two require explicit checksum-bound upstream shell-download
qualification. No skipped case is counted as executed privileged proof.

The evidence-reuse fixture was added after the full local inventory had been
collected. The final affected set (the four role/workflow/selection/reuse files)
passed **62 cases in 1.01 seconds**. Its printed `MODELED_REUSE_TRACE` confirms no
full-local executor call for equivalent B evidence, only the root supplement
request, current-C execution after correction and pending assessment for C's
unresolved root requirement. The entire current published revision receives
full CI; no second full local run is inferred or needed solely to duplicate it.
Full commands, exact published head and CI are recorded in the durable PR body;
pre-commit observations alone do not prove that published head.

Use the existing #422 [CI run](https://github.com/jresearchsoftware/codex-relay/actions/runs/52524495218)
for context: ordinary pytest had 1,105 passes and 465 skips in 132.20 seconds.
This is a different revision/inventory and cannot substitute for #26 proof.
The narrow focused measurement is not a controlled benchmark or a measured
end-to-end CI speedup. Avoided work is the explicitly excluded commands; no
runner-cost or production/Apply saving is inferred. No repeat benchmark was run.

## Other obligations

The once-per-cycle CLI policy was assessed: repository-local validation and
instruction changes need no Apply or CLI bump. Pin 0.180.0 stays selected; this is
not a new upstream compatibility qualification.

The complete `small-improvement` discovery returned #314 and #330. Their source
guidance already exists; their remaining role/client live FPF-access/application
qualification needs its own representative context and proof, beyond this
Standard selector assignment. Preserve those Issues and their existing accepted
evidence; do not claim their completion from these source checks. Parallel #119
and #417 worktrees, requirements and qualifications remain independently owned.
