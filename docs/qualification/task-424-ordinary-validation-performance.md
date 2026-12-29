# F1.1 ordinary deployment feedback

References #424 and the owner decisions in #301. Accepted source and guidance:
`8e6bf0ccf439dc15c8e23c2693812f3615807244` (#26/#423). Scope is Relay source,
tests, guidance and ordinary public CI. No shared or Privileged TEST, PROD,
settings, permission, Apply, consumer installation, merge, closure or release
operation belongs to this result. #119 and #417 retain their separate worktrees,
resources and scope. Requested profile: `gpt-6.1-sol / xhigh / Subagents On`;
actual Developer model/effort telemetry: `UNAVAILABLE`.

## Decision and method

Retain two isolated ordinary pytest processes in the existing Deployment job,
one per deployment tree. Keep bounded PR execution focused, paired Project Root
refresh separate, all six named checks and full ordinary main coverage. Keep the
normal full single-invocation zero-skip Privileged contract unchanged. No timing
gate, extra hosted job, runner redesign or recurring benchmark is introduced.

[FPF OPS.9](https://github.com/ailev/FPF/blob/a2f5bb3e788518b996f6b48e4c57fa5e7ad63c15/DPFs/Management%20DPF%20Suite/OPERATIONS-MANAGEMENT-PRINCIPLES-FRAMEWORK.md)
informed the comparison: preserve the accepted case inventory and actual
boundaries, measure the complete feedback path and runner occupancy, and compare
the smallest wait/fixture correction before adding concurrency. Local profiling
alone does not establish hosted latency or steady-state performance.

## Primary comparison

Historical full-main [run 52534404390](https://github.com/jresearchsoftware/codex-relay/actions/runs/52534404390),
attempt 1, exact `8e6bf0c`, recorded 1,163 passes, 465 attributable Standard
skips, pytest 101.22 s, paired refresh 8 passes in 9.38 s, Deployment occupancy
134 s, total six-job occupancy 337 runner-seconds and critical path 141 s.
Critical path means run creation to the latest job completion, not `updated_at`;
occupancy sums each job's completed-minus-started time, including the aggregate.
The six job durations are Source 68 + Deployment 134 + CLI 68 + Installed 52 +
Publisher 12 + aggregate 3 = 337 runner-seconds. An earlier handoff arithmetic
total of 437 was incorrect and was corrected during independent review.
API timestamps have one-second precision. Earliest job start was 2 s after run
creation; Deployment preparation used about 15 s, the ordinary step 106 s
including dependency installation, and paired refresh about 10 s. No case-report
artifact existed, so historical per-case phase numbers are unavailable.

The one-time [hosted experiment](https://github.com/jresearchsoftware/codex-relay/actions/runs/52536981846)
used immutable `f595f5af675beb8bfecf13e7d117f3056f95237d`, the same Ubuntu 24.04
four-CPU runner and resolved Node 22.20.0 / Python 3.11.16 / pytest 8.3.5 /
Ansible Core 2.17.14. A used accepted source with only the candidate's reporting
entrypoint overlay; B and C used the same candidate tests. Its temporary script
and workflow block remain readable at that commit and are removed from the final
result. [Safe structured observations](../evidence/task-424-hosted-arrangements.json)
preserve the public log measurements and inventory digests.

| Observation | A: accepted sequential | B: candidate sequential | C: candidate two processes |
| --- | ---: | ---: | ---: |
| Cases | 1,628 | 1,649 | 1,649 |
| Pass / attributable skip | 1,163 / 465 | 1,184 / 465 | 1,184 / 465 |
| Pytest process elapsed, seconds | 96.09 | 73.70 | 40.04 and 36.03 |
| Collection + execution + reconciliation wall, seconds | 98.20 | 75.80 | 42.08 |
| Phase setup / call / teardown, summed seconds | 2.364 / 91.555 / 0.223 | 2.321 / 69.267 / 0.214 | 2.503 / 71.248 / 0.229 |
| Direct Ansible / Bash / Git / Node launches | 32 / 284 / 389 / 356 | 32 / 284 / 389 / 305 | 32 / 284 / 389 / 305 |
| Derived child CPU-seconds | 77.38 | 74.37 | 77.14 |

B and C have identical selected node IDs, outcomes, skip reasons and inventory
digest `2843a48ca210a67cdd82c9e59c761b46f668219c0775994d7567721a71a1626a`.
Their two reports are disjoint and reconcile with fresh whole-tree collection.
No A case was removed; 21 reporting, supervisor and production-default tests were
added. The shared A cases retained their phase outcomes and skip reasons.
The experimental CPU field was cumulative `RUSAGE_CHILDREN`; the table and
structured observations subtract the preceding snapshot. The final supervisor
records per-arrangement deltas directly. C's extra `other` launch (6 versus 5)
is included in the observed cost; executable arguments and descendant work were
not retained by the instrumentation.

C saved 33.72 s (44.5%) versus B on this runner, with about 3.7% more child CPU
time, and occupies only one hosted job. This supports the chosen arrangement
without paying for a second runner. One ordered A/B/C observation is not a
confidence interval: warmed caches, order and runner variability limit causal
precision. The pre-experiment candidate pytest was 76.61 s, versus B's 73.70 s
on the same runner, illustrating that variation. The 217 s experiment step is
excluded from final ordinary latency and occupancy comparisons.

## Avoidable work and retained integration

- The inherited-pipe and stopped-backend tests measured 10.553 s and 10.460 s in
  A. Only their test-process grace periods are shorter. Real threads, pipes,
  SIGTERM, SIGKILL escalation, stopped backend and descendant cleanup remain.
  Final inherited-pipe synchronization waits until the descendant installs
  SIG_IGN and records actual TERM then KILL. Separate assertions retain the
  production 5 s reader/cleanup and 10 s backend waits; production files do not
  change. Local lifecycle plus entrypoint checks passed 45 cases in 4.92 s;
  the later synchronized lifecycle suite passed 30 cases in 2.52 s.
- Workflow profiling found 265 renders used only 0.257 s. Do not cache production
  projection or copy mutable workflow results. In the managed workflow fixture,
  67 physical configuration loads repeated only 16 distinct inputs. Test-local
  exact serialized-input caching plus a deep copy per caller removes 51 repeated
  real Node validation calls. All 122 real Bash/Node transport scenarios remain;
  the already synthetic identity helper uses a shell instead of a Python launch.
  Profiled 61-case local runs were 12.25 to 9.03 s; normal candidate execution
  was 7.16 s. These are diagnostic local observations, with profiling overhead.
- Managed-pool check-mode keeps all 13 distinct real Ansible invocations:
  missing/empty/complete/partial state, unsafe roots, extraction faults and retained
  native versions. A's four call groups summed to about 17.48 s; B about 17.28 s.
  Consolidating these into one check-mode setting would remove distinct CLI and
  failure boundaries. No production or test assertion was removed for that gain.
- The 256 compliant-log fixture keeps check/apply/check as three actual passes:
  A 2.955 s, B 2.980 s. Unknown-owner and excess-mode repair remain separate.
  These assertions establish nonmutation, convergence and repair selection;
  fewer log files or a single pass would weaken their stated proof.
- Installed archive mode/idempotence keeps two real Ansible invocations and the
  full archive: A 4.065 s, B 4.109 s. The first call repairs modes; the second
  independently proves unchanged publication. Root trust and real installed
  recovery assertions remain in their original capability scopes. A separate
  ordinary diagnostic of archive/pool/log cases passed 16 cases in 30.18 s,
  recording 20 Ansible launches; it is not Privileged qualification.
- Public workflow projection and other workflow renders remain real and
  unchanged. The costly work was repeated configuration validation rather than
  rendering. The complete final profile logs per-file phase totals so future
  investigations need not infer file cost from only the twenty slowest groups.

## Evidence integrity and final revision

Every full ordinary CI execution first collects both trees. Two fresh entrypoint
processes retain their own private TMPDIR, Ansible directories, cache and normal
preflight. CPU, memory, `/tmp` and `/dev/shm` remain shared. Both exit statuses and
reports must succeed; missing/malformed reports, duplicate/missing IDs,
deselection, collection issues, missing/failed/xfail phases or unattributed skips
fail. Cancellation interrupts and waits for both direct children; the supervisor
does not claim ownership of separate sessions created by a test. Actual fixture
cleanup owns those. The Standard supervisor refuses root and does not replace
or split `--disposable`.

Real supervisor fixtures exercise both child exits, partial launch failure and
SIGTERM cancellation of two live children. Modeled entrypoint fixtures exercise
the complete collection-to-both-reports join under each missing/malformed/failure
condition. Existing aggregate, selector and exact-revision reuse fixtures retain
the #26 fail-closed and non-equivalent-proof contracts.

The real bounded command (the four role/workflow/selector/reuse files in CI)
passed 69 cases in 1.03 s on Standard. A recording executor around the extracted
workflow branch additionally exercises success, missing report, failed report,
missing phase and command failure. This is representative modeled branch
selection plus actual focused execution, not a hosted bounded PR or installed
qualification. This PR itself correctly selects full ordinary coverage.

After the experiment the final source adds the explicit signal-ready handshake,
observed TERM/KILL assertions, five bounded-branch and eight complete-supervisor
failure scenarios, CPU delta correction, per-file summaries and guidance. These
are new final inputs, not an assertion that the old experiment ran the final
test hash. Final ordinary CI supplies current-head proof; the unchanged tree
partition, scratch/preflight boundaries and B/C inventory observation support
reuse of the arrangement comparison without rerunning a benchmark.

Final CI results and exact-head handoff are recorded in the PR body and native
check records. The remaining performance bottlenecks are genuine Ansible
integration, ordinary source/delivery qualification, tool setup and separately
required paired refresh. Timing aims are exploratory, never acceptance gates.

## Limits, warnings and follow-through

Standard's 465 capability skips remain attributable and do not prove root-owned
filesystem, namespace, live service or full Privileged performance. The changed
guarantees are test-only waits/fixtures and Standard reporting/orchestration;
their available Standard, actual hosted and failure-path evidence is sufficient
without changing or claiming the full Privileged qualification. F1.2 owns the
later full Privileged performance review. No missing Privileged proof is used
to support a claim about this Standard result.

The experimental official CLI and installed Standard probes warn that a
temporary CODEX_HOME under `/tmp` cannot receive PATH helper aliases. Their
direct/absolute executable paths and required installed identity/policy probes
passed; temporary helper-alias creation is not used as proof. Final job logs and
annotations must retain any repeated warning and its disposition in the PR.
Public CI models its documented external responses and does not establish paid
model access, shared installation readiness or PROD operation.

Small-improvement discovery found #314 and #330. Their broad role/workflow FPF
changes and fresh representative model qualification are not bounded source
corrections alongside this performance task. They remain open for their ordinary
authorized workflow/guidance opportunity. No tracker state was changed.

PM retains integration, post-merge full-main CI and paired Project Root refresh
verification, then any authorized closure. This PR uses non-closing references.
