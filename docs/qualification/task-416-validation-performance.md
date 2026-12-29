# Task #416 validation performance

Execution workflow: Native

Related to [#416](https://github.com/jresearchsoftware/codex-relay/issues/416).
The accepted baseline is `ea2e041f6b25cffd7d6ac17ec56da446d85493b1`.
This change concerns validation only. It changes no Apply, runner sizing,
access, installed runtime, package pin or published Skill bytes. Routine CLI
maintenance for a subsequent Apply is therefore not triggered.

## Baseline and conditions

The integrated [main run](https://github.com/jresearchsoftware/codex-relay/actions/runs/52512638221)
started its first jobs two seconds after creation. Its elapsed time from run
creation to the last job's completion was 172 seconds; summed job occupancy was
356 seconds. Candidate checks took 170 seconds: Node 10, governance 30,
deployment 98, paired Project Root refresh 9, with checkout, tool setup, scanning
and other work making up the rest. The deployment step included approximately
three seconds of dependency setup and **1051 passes / 465 attributable skips in
94.45 seconds**. CLI compatibility took 130 seconds, including an unusually long
68-second checkout; installed runtime proof took 47 seconds and publisher
readiness nine. These are job/step API times, not additive pytest phase times.

The prior five successful pre-integration samples ranged from 153 to 238 seconds
(median 197), with deployment steps of 82–132 seconds (median 113). Their older
1400-case inventory is not interchangeable with the integrated 1516 cases.
The [#415 handoff](https://github.com/jresearchsoftware/codex-relay/pull/415)
records the integrated full Privileged run: 1516 passes, zero skips, 516.35 seconds.

A fresh F1 baseline reran the complete inventory on the exact accepted revision:
**1516 passes, zero skips, 515.29 seconds pytest / 515.710883 seconds outer wall**.
All 4548 setup/call/teardown phases passed, with no collection issues or xfails.
Its case-report SHA256 is
`62c718d281ff7292909c5be81cb5ac61d42a68be924bc17ec6e0501124bd1ebf`, identical
to #415's final report. This establishes matching inventory and phase outcomes;
it does not transfer #415's separate installed proof to changed behavior.

Both local comparisons use owned disposable Debian containers from image
`sha256:589f2183335efe20bb428b190a9d7c42923b55c57b1c2a0792e96b1e98aabd29`,
based on the workflow's pinned Node 22.20.0 Bookworm image. They use Python
3.11.2, pytest 8.3.5, PyYAML 6.0.2, Jinja2 3.1.6 and Ansible Core 2.17.14;
root UID/GID 0; private namespaces; executable `/tmp` and `/run`; a synthetic
SSH host identity; and Ansible on the installed bridge's fixed path. System
packages and language dependencies are prepared before timing. Fixture directories
are new for each case; the image and OS package caches are reused. Image creation
and container boot are outside suite timings. They are separate from CI's Ubuntu
executor and Python 3.11.16. No shared installed service or actual Apply is timed.

The baseline's slowest 60 phases totalled 378.18 seconds, all in test calls.
The largest were the complete runner-role sequence (73.64 seconds), the native
software module's version/repair cases (136.87 seconds across its reported slow
calls), real runner-identity probes (30.02), and two actual process-cleanup
deadline cases (21.03). Fixture construction and teardown were below the
1.99-second cutoff of that report. Later case reports retain every phase's
`duration_seconds`, including shorter phases, without another profiling run.

## Retained guarantees and reduced repetition

The complete runner-role test previously traversed the role eleven times. Five
traversals now cover its composition question: fresh bootstrap, check-mode
metadata drift, actual metadata repair, registered-active unit reconciliation
with an older native version, and registered-inactive idempotence with a newer
native version. Listener inode/mtime/bytes, instance registration and credential
bytes/modes, no service lifecycle action and the final zero-change recap remain
asserted.

| Consolidated work | Retained actual proof |
| --- | --- |
| Four additional full-role old/new × active/inactive version traversals | The complete role retains older `2.335.0` active and newer `2.400.0` inactive, with exact listener preservation. `test_runner_native_software.py::test_registered_native_version_never_requests_replacement_or_active_transition` retains all six older/current/newer × check/apply cases, real Ansible task ordering, actual runner UID, no activity/cache effects and preserved software. |
| Two additional full-role corrupt-registered traversals | `test_registered_corruption_requires_explicit_repair_without_replacing_software` retains malformed, failed and missing software under the actual runner identity. The real Ansible assertion stops before archive/activity effects. The full role's later namespace, registration, service-state and unit tasks do not consume native version/layout/install-needed results; they retain their composition checks. |
| No other removed case or matrix | All native-link damage/repair variants, check/apply semantics, actual source sealing, kernel permissions, three runner transport modes, installed source/runtime proof and process cleanup deadlines remain. The only new collected case exercises the CI aggregate. |

The targeted comparison ran the changed full-role case and all fifteen entrypoint
cases after container boot settled: **16 passes in 37.39 seconds**, with the
full-role call **35.11 seconds versus 73.64** on the baseline, a 38.53-second
reduction. This is a focused observation on matching dependencies and fresh
fixtures, not a whole-suite estimate or a statistical variability claim.

The first candidate-focused launch began during container boot: tmpfiles setup
removed the just-created `/tmp` scratch, causing one failure and fifteen setup
errors in 0.50 seconds. Its original failure log is retained. The successful
comparison waited for tmpfiles setup and the system manager's jobs to finish.
Docker getty-only failures can leave the manager degraded; the required namespace,
filesystem, Unix identity and systemd-query capabilities remain separately
exercised. No product guard or shared host setting was changed to obtain a pass.

## CI arrangement and alternatives

Source and deployment checks are independent exact-revision jobs. They retain
all former Candidate commands. The governance command block and the separate
CLI compatibility, installed runtime and publisher jobs are unchanged. The
stable **Candidate checks** context depends on both moved jobs, runs with
`always()`, and succeeds only when each result is `success`. Its actual Bash is
tested against all 25 combinations of success/failure/cancellation/skip/missing
results. Source execution keeps exact PR/push checkout and read-only permissions,
does not persist credentials, and retains unconditional failure propagation.

The baseline predicts approximately 40–45 seconds of elapsed savings from this
split, at roughly 10–20 additional seconds of runner occupancy for duplicated
setup and aggregation. The final PR handoff records actual elapsed and summed
job times, including queue/setup variability, rather than treating this estimate
as a result. Other jobs can become the critical path, as the baseline's CLI
checkout illustrates. No timing threshold or new repository setting is added.

An initial fixture-only pipelining experiment reran six registered-version cases
and four ordinary pool-check cases on unchanged baseline source. Off/on took
28.482634/26.711615 seconds; native call totals were 22.61/21.01 and ordinary
pool calls 5.68/5.47 seconds. A single ordered pair cannot distinguish this
modest difference from cache/noise well enough to justify changing transport
conditions. No pipelining flag, product Ansible configuration, backend environment
or direct-checker replacement is introduced.

The two npm routes repeat 27 deployment Node assertions; the compatibility
job's five CLI source-contract assertions also occur in deployment pytest.
Their complete compatibility step cost about three seconds on the baseline.
The standalone commands and separate CLI qualification route are retained;
removing these short repetitions would not shorten Candidate's critical path.
Paired Project Root refresh retains the ordinary collection and the separate
privileged eight-case run: real NSS/ownership, fresh/existing managed ancestors,
dirty-root refusal, retry and active-worktree preservation are distinct guarantees.
Unchanged actual install/direct-upgrade/repeat/recovery evidence from #415 is
reused only for unchanged product behavior; no new Apply is performed for F1.

The full [SYSE.31 method](https://github.com/ailev/FPF/blob/a2f5bb3e788518b996f6b48e4c57fa5e7ad63c15/DPFs/Engineering%20DPF%20Suite/SYSTEMS-ENGINEERING-PRINCIPLES-FRAMEWORK.md)
at edition `a2f5bb3e788518b996f6b48e4c57fa5e7ad63c15` informed the choice:
map each expensive check to its question and conditions, retain distinct slower
integration proof, measure the complete feedback path, and exercise both real
failure propagation and missing feedback. [#26](https://github.com/jresearchsoftware/codex-relay/issues/26)
supplies evidence-reuse context and [#397](https://github.com/jresearchsoftware/codex-relay/issues/397)
supplies responsibility-placement context; neither is adopted or closed here.
The Small Improvements scan found #314 and #330, whose remaining FPF instruction
qualification is outside the explicit F1-only assignment and overlaps the
parallel guidance work; they remain open for their owning qualification work.

The PR's durable handoff identifies the final immutable head, complete Privileged
case/phase inventory and normalization, required CI, actual before/after timings,
warnings and owned TEST cleanup. Final measurements are recorded there without
changing the tested head merely to insert its own timing result.
