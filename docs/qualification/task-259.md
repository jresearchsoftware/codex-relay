# Task 259 Apply timing evidence

All timestamps are UTC. GitHub run durations include scheduling and teardown. Backend wall time includes Ansible startup and transport. Task wall times include loops, and role spans include gaps and can overlap. The original November configuration reconciliation, the successful December product upgrade and subsequent configuration reconciliation, the failed December upgrade attempt, and the timing qualification in TEST are separate cases. [Task #259](https://github.com/jresearchsoftware/codex-relay/issues/259) · [Owner Decision](https://github.com/jresearchsoftware/codex-relay/issues/259#issuecomment-7512121087)

## November 15 PROD configuration reconciliation

The product stayed at `a5174b29fc5e46f6492d5a919a557ee12ac49b10`. The configuration revision advanced from `dc17d8b9f904f6536d9d76568b94514ffd5afe87` to `5853d221aa9e05c296fd777caa9e0b09ffd1c15f`. The plan logged `reconcile` in phase `apply`. The workflow was created at 14:04:24 and completed at 14:14:17, a GitHub duration of 593 seconds. The protected wrapper reported 577 seconds. [Run and lifecycle log](https://github.com/jresearchsoftware/codex-relay-deployment/actions/runs/43722333477/job/132836809806)

| Observation | UTC | Elapsed from preceding observation |
| --- | --- | ---: |
| Frozen Git pair | 14:04:32.007 | |
| Install plan | 14:04:34.576 | 2.569 s |
| Prepared preflight | 14:06:38.756 | 124.180 s |
| QUIESCE | 14:06:39.826 | 1.070 s |
| DRAIN | 14:06:40.026 | 0.200 s |
| APPLY | 14:06:48.381 | 8.355 s |
| Managed pool ready | 14:14:12.512 | 444.131 s |
| ACTIVATE/VERIFY | 14:14:12.515 | 0.003 s |
| RESUME | 14:14:12.718 | 0.203 s |
| OPEN | 14:14:12.954 | 0.236 s |
| Frozen pair verified | 14:14:13.788 | 0.834 s |

Preflight backend heartbeats at 14:05:56.673 and 14:06:26.678 reported 30 and 60 seconds. This establishes a backend contribution of at least 60 seconds to the 124.180-second window. The available log predates the accepted task timing and leaves the individual operation costs, activity check count, and wrapper or transport split unresolved for this exact run. The later instrumented upgrade and TEST breakdowns below identify actual costs on those paths. [November lifecycle log](https://github.com/jresearchsoftware/codex-relay-deployment/actions/runs/43722333477/job/132836809806) · [Timing integration](https://github.com/jresearchsoftware/codex-relay/pull/293)

### Why the policy change selected broad reconciliation

For an unchanged product, the [installer plan](../../deploy/intent_install.py) can use read-only verification for the same verified pair or provenance-only verification for byte-identical effective input, with installed equivalence evidence. Real policy changes miss both paths and select `reconcile`. The existing deployment inputs have separate owners. [Input compiler](../../deploy/config.py)

| Effective input changed in November | Deployment consumers |
| --- | --- |
| `consumer.repositories` added `jresearchsoftware/codex-relay-deployment` | Compiled consumer policy and Writer App qualification, plus repository-specific launcher and cleanup setup. A Writer-only update would miss these execution inputs. |
| `environment.reviewerRepositories` added the same repository | Reviewer runtime configuration and Reviewer App qualification. The explicit list takes precedence over the consumer-derived default. |
| `consumer.defaultProfile.cliModelId` changed from `gpt-6.1-terra` to `gpt-6.1-sol` | Compiled consumer defaults used for new admissions. The generated Reviewer runtime configuration has no corresponding model input. |

See the [consumer template](../../deploy/ansible/roles/relay_controller/templates/consumer.json.j2), [Writer qualification](../../deploy/ansible/roles/relay_controller/templates/relay-writer-app-qualification.j2), [launcher setup](../../deploy/ansible/roles/relay_codex_runtime/tasks/launcher.yml), [cleanup policy](../../deploy/ansible/roles/relay_codex_runtime/templates/relay-codex-cleanup.py.j2), [Reviewer configuration](../../deploy/ansible/roles/relay_runtime/templates/reviewer-mcp.json.j2), and [Reviewer qualification](../../deploy/ansible/roles/relay_runtime/templates/relay-reviewer-app-qualification.j2).

## December 6 PROD successful runs

The 17:20 UTC run performed an upgrade to product `e927dfcbc72b3168f8895199c3c4781279e3db48` on configuration `8c364654396b9e8867fb9e6695df350c2a4ddfe5`. It was dispatched at 17:20:02 and verified the installed pair at 17:33:53.408. Target preparation took 229.954 seconds, with four Ansible backends of 15.721, 13.526, 4.715 and 157.491 seconds. Intake pause took 37.135 seconds and drain took 10.638 seconds, preserving six listeners. QUIESCE began at 17:25:13.648, APPLY at 17:26:02.895, and ACTIVATE/VERIFY at 17:32:56.394. The main backend took 413.311 seconds. RESUME began at 17:33:20.444 and OPEN at 17:33:52.311. [Product-upgrade run and lifecycle log](https://github.com/jresearchsoftware/codex-relay-deployment/actions/runs/47678465983/job/146173683949)

The subsequent configuration reconcile was created at 19:01:04 and ended at 19:14:28. It verified and opened on product `e927dfcbc72b3168f8895199c3c4781279e3db48` and configuration `d8de2333ce9f946835df630ea3d93f4197a91a4e`. Target preparation took 154.375 seconds. Its four Ansible backends took 17.421, 14.374, 4.765 and 75.285 seconds. Intake pause completed at 19:04:20.950 after 30.001 seconds. Runner drain took 10.752 seconds and preserved all six listeners. Two subsequent verification boundaries preceded QUIESCE at 19:04:54.079. APPLY started at 19:05:43.354 and the main backend took 437.511 seconds. ACTIVATE/VERIFY started at 19:13:00.935, RESUME at 19:13:23.398, OPEN at 19:13:53.295, and final verification completed at 19:13:54.295. The public backend marker reports phase `apply`, and the two verified records from December 6 establish the same installed product with different frozen configuration bytes. This records a completed configuration reconcile on the same desired configuration as December 8. [Configuration-reconcile run and lifecycle log](https://github.com/jresearchsoftware/codex-relay-deployment/actions/runs/47688775297/job/146206247379)

The 19:01 reconcile spent 111.845 seconds in preparation backends and 18.452 seconds in the logged host-prerequisite operation, leaving 24.078 seconds between the measured operations and preparation boundaries. The preflight service-activity loop took 5.729 seconds. The lifecycle snapshot repeated it in 4.928 seconds and validation checked activity again in 4.953 seconds. The candidate stage still spent 18.093 seconds sealing source and Reviewer bytes, 12.809 seconds extracting the staged Runner archive and 10.345 seconds installing the staged Codex package. The main backend spent 16.729 seconds consuming sealed source and Reviewer bytes and 8.388 seconds consuming the sealed Codex distribution. Runner and Codex role spans overlapped and covered 361.128 and 355.934 seconds of the 437.511-second main backend. The target host-prerequisite operation also ran again between lifecycle DRAIN and APPLY, with 18.805 seconds between its logged boundaries. This instrumented configuration reconcile establishes that the ordinary path carries artifact, Runner and Codex work even when the product SHA stays fixed. The exact November policy change remains a separate baseline. [Configuration-reconcile log](https://github.com/jresearchsoftware/codex-relay-deployment/actions/runs/47688775297/job/146206247379)

## December 8 PROD product-upgrade attempt

The run was dispatched at 08:53:43 and ended in failure at 09:29:03, 35 minutes 20 seconds later. The previous successful installed-product readback was `e927dfcbc72b3168f8895199c3c4781279e3db48` on December 6. The frozen requested product was `ac9cfa275693c164c4ca33f5f44d050294e3f119`, with configuration revision `d8de2333ce9f946835df630ea3d93f4197a91a4e` and configuration blob `47fbe3daf522d0ecfd897b90621b5c44ec74c0b8`. The protected backend log marker reports phase `upgrade`. The observed preparation ran the full upgrade stage and preflight, then native pool maintenance. The public log does not forward the original install-plan record. [December 6 verified predecessor](https://github.com/jresearchsoftware/codex-relay-deployment/actions/runs/47688775297/job/146206247379) · [December 8 run and lifecycle log](https://github.com/jresearchsoftware/codex-relay-deployment/actions/runs/48023927707/job/147331689237)

| Observation | UTC | Measured wall time |
| --- | --- | ---: |
| Lifecycle job starts | 08:53:47 | 4 s from dispatch |
| Owner preflight starts | 08:53:49.184 | |
| Frozen Git pair and source staging | 08:53:52.484 | |
| Owner preparation completes | 08:53:56.269 | 7.086 s |
| Source-only Ansible stage | 08:53:58.344–08:54:14.917 | 16.571 s backend |
| Host-policy Ansible preflight | 08:54:20.078–08:54:33.465 | 13.378 s backend |
| Target host-prerequisite operation | 08:54:33.466–08:54:53.750 | 20.284 s between log boundaries |
| Isolated APT Ansible preflight | 08:54:53.752–08:54:58.519 | 4.765 s backend |
| Candidate Ansible stage | 08:54:59.475–08:57:20.499 | 141.021 s backend |
| Target preparation completes | 08:57:31.254 | 214.922 s overall |
| Pool intake pause completes | 08:58:02.436 | 31.181 s, six paused |
| Pool rollback completes | 09:28:36.458 | 1,834.022 s from pause completion, six ready and zero stopped |
| Lifecycle reports blocked | 09:28:36.772 | |
| Lifecycle job ends | 09:28:40 | |
| Last pool reservation job ends | 09:29:03 | |

The four backends account for 175.735 seconds. Together with the 20.284-second host-prerequisite interval they explain 196.019 seconds of target preparation. The remaining 18.903 seconds include gaps between observable boundaries. The source places locked inventory readback, pool and App checks, protected stage creation and verification, and installed-state or history checks in preparation. The forwarded timing has no separate wall time for each of those operations. [Preparation source](../../deploy/relay-deploy.py) · [Lifecycle log](https://github.com/jresearchsoftware/codex-relay-deployment/actions/runs/48023927707/job/147331689237)

Task identifiers resolve to checked-in source locations using the [accepted timing callback](../../deploy/ansible/callback_plugins/relay_timing.py). The largest individual task was building the locked Rust Reviewer release, 84.204 seconds within the 141.021-second candidate stage. Extracting the staged Runner archive took 12.744 seconds, inspecting Codex package destinations took 8.378 seconds, and installing the pinned Codex package into the isolated stage took 7.103 seconds. The source-only stage spent 12.667 seconds on bounded Git-tree validation and materialization. The isolated signed-repository and package-hash verification task took 4.363 seconds. The managed service activity observation ran once in host-policy preflight and took 4.946 seconds as a loop, including Ansible overhead. It enumerates the Reviewer, Production Runner, General Runner, manual Outcome socket, extra execution slot services, and optional App Server units. The public task timing does not expose per-unit counts or durations for this loop. In a completed upgrade the same observation runs again when retaining the lifecycle snapshot. [Artifact build](../../deploy/ansible/roles/relay_artifacts/tasks/main.yml#L174) · [Signed APT verification](../../deploy/ansible/relay-intent-apt-preflight.yml#L7) · [Activity observation](../../deploy/ansible/tasks/upgrade-lifecycle-observe.yml#L4) · [Lifecycle snapshot](../../deploy/ansible/tasks/upgrade-lifecycle-snapshot.yml)

The lifecycle returned from pool pause and entered native runner drain. No runner-drain completion record or QUIESCE, APPLY, activation, or final installed-state readback appeared. In the native-reservation path, drain first checks each participating admission endpoint for empty active and unknown sets, then verifies reservation and listener bindings and checks admission idle again. The default drain deadline is 1,800 seconds. The observed 1,834.022 seconds include waiting and rollback. The log does not establish which admission predicate, endpoint, or transport operation delayed completion, or how often status was polled. The operator-facing error is `input-or-io`. A protected journal submission was reported without readback. The primary evidence establishes the failed stage and rollback result without exposing the protected status or its payload. [Pool maintenance implementation](../../deploy/managed_pool.py) · [Lifecycle log](https://github.com/jresearchsoftware/codex-relay-deployment/actions/runs/48023927707/job/147331689237)

The lifecycle job occupied one General runner and five reservation jobs occupied the rest. The reservation jobs started at 08:53:47 and ended at 09:29:02–03. The Task #259 handoff workflow was created at 08:57:19. Its route job started at 09:28:42 after 31 minutes 23 seconds in queue and ended at 09:29:04. This measures a capacity delay during preparation and drain, before the protected admission gate ever reached QUIESCE. Pool reservation jobs occupied General runners before the actual pool pause boundary. [Deployment run](https://github.com/jresearchsoftware/codex-relay-deployment/actions/runs/48023927707) · [Task routing job](https://github.com/jresearchsoftware/codex-relay/actions/runs/48024491974/job/147333610675)

## Installed TEST and existing baselines

Task #234 independently qualified #258 timing on TEST with product `b465a1127274c595516836af110bd592812c959e` and configuration `7dbe558a49cf8e2317d9a2a2945e80f7a923337b`. GitHub took 703 seconds from dispatch to workflow completion. Owner preparation was 9.736 seconds and target preparation 204.435 seconds. The four preparation backends took 13.718, 14.325, 4.966 and 148.097 seconds. The same managed-service activity task took 4.869 seconds, the isolated APT task 4.500 seconds, and the Reviewer build 93.684 seconds. Pool pause and actual drain took 14.163 and 4.259 seconds respectively. The main backend took 378.483 seconds from APPLY to backend result. The subsequent path reached OPEN and native readback. These measurements establish the availability and meaning of the timing markers in installed TEST. [TEST lifecycle log](https://github.com/jresearchsoftware/codex-relay-deployment-testbed/actions/runs/45505885322/job/138840891857) · [#258 completion record](https://github.com/jresearchsoftware/codex-relay/issues/258#issuecomment-7155405559)

Task #253 measured 95.960 seconds for eligible code-only Apply against a representative 643.395-second baseline, 31.584 seconds for an identical pair, 27.341 seconds for a README-only configuration commit, 511.479 seconds for a real configuration policy change and 519.826 seconds for restoring the original JSON. The configuration cases illustrate the scope of the existing fast paths. The original 124.180-second November preparation remains only coarsely attributed at its exact revision. Likewise, the December 8 drain wait and capacity delay are failed-attempt evidence, separate from the cost of successful configuration Apply or successful upgrade. [Task #253 qualification](task-253.md)

## Candidate source preparation

The frozen December 8 product produced a 32,000,000-byte Git tar and a 9,204,817-byte gzip at the native transport's compression level. The old 24 MiB raw bound selected the Ansible preparation path before submission. With the new raw bound and the old accepted extractor, the exact archive completed one native submission in 3.604 seconds in a local disposable directory. This check validated the staged tar and consumer with the actual Node loader, using synthetic configuration. The gzip and JSON transport limits remain intact. [Native source preparation](../../deploy/source_stage.py)

The extractor now syncs directory topology once after the new private tree is complete. Its individual files still receive their own data syncs. In three pairs of scratch-directory runs on the same host and exact Git archive, the old extractor took 9.366, 18.678 and 28.273 seconds. The candidate took 7.576, 12.390 and 22.194 seconds. Other validation was running on the host. The timings describe a source-materialization microbenchmark and vary with host I/O. They cannot establish an installed Apply speedup. [Frozen archive extractor](../../deploy/ansible/roles/relay_artifacts/files/relay-intent-stage.py)

The candidate measures the existing preparation calls and records failed intake and drain durations through the accepted timing channel. The December 8 source work and capacity wait justify separate phase measurements. The candidate keeps the existing host, pool and Writer checks and adds no remote probes. Those checks guard different effects, and the published evidence cannot establish equivalence for dropping an entire phase. [Deployment timing contract](../../deploy/README.md#ansible-controller-evidence-and-interrupted-transport) · [FPF C.11.DUA at the owner-selected edition](https://github.com/ailev/FPF/blob/4d41bbdc142b072a3c0d57bd3ada09f3f6e63333/FPF-Spec.md#c11dua---make-advice-and-evidence-demands-worth-their-burden)

Component-aware configuration cutover and equal-capacity installed before/after measurements remain outstanding. Configuration changes still take full reconciliation. The evidence supports improving shared preparation first while retaining recovery, protected App and admission proofs.
