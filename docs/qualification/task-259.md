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

Preflight backend heartbeats at 14:05:56.673 and 14:06:26.678 reported 30 and 60 seconds. This establishes a backend contribution of at least 60 seconds to the 124.180-second window. The 116-line log predates the accepted task timing and has no timing artifacts. The frozen play and configuration select one read-only activity loop before the prepared marker: four fixed units and 31 configured additional slots, or 35 planned individual systemctl invocations. These are execution-slot identities, separate from the six physical pool workers. The log cannot verify each invocation, its duration, or the individual operation and wrapper/transport split for this exact run. The later instrumented upgrade and TEST breakdowns below identify actual costs on those paths. [November lifecycle log](https://github.com/jresearchsoftware/codex-relay-deployment/actions/runs/43722333477/job/132836809806) · [Timing integration](https://github.com/jresearchsoftware/codex-relay/pull/293)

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

The 19:01 reconcile spent 111.845 seconds in preparation backends and 18.452 seconds in the logged host-prerequisite operation, leaving 24.078 seconds between the measured operations and preparation boundaries. The preflight service-activity loop took 5.729 seconds. Its frozen configuration adds an App Server and control socket to the four fixed units and 31 additional slots, or 37 planned systemctl invocations per loop. The lifecycle snapshot repeated it in 4.928 seconds and validation checked activity again in 4.953 seconds. The candidate stage still spent 18.093 seconds sealing source and Reviewer bytes, 12.809 seconds extracting the staged Runner archive and 10.345 seconds installing the staged Codex package. The main backend spent 16.729 seconds consuming sealed source and Reviewer bytes and 8.388 seconds consuming the sealed Codex distribution. Runner and Codex role spans overlapped and covered 361.128 and 355.934 seconds of the 437.511-second main backend. The target host-prerequisite operation also ran again between lifecycle DRAIN and APPLY, with 18.805 seconds between its logged boundaries. This instrumented configuration reconcile establishes that the ordinary path carries artifact, Runner and Codex work even when the product SHA stays fixed. The exact November policy change remains a separate baseline. [Configuration-reconcile log](https://github.com/jresearchsoftware/codex-relay-deployment/actions/runs/47688775297/job/146206247379)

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

Task identifiers resolve to checked-in source locations using the [accepted timing callback](../../deploy/ansible/callback_plugins/relay_timing.py). The largest individual task was building the locked Rust Reviewer release, 84.204 seconds within the 141.021-second candidate stage. Extracting the staged Runner archive took 12.744 seconds, inspecting Codex package destinations took 8.378 seconds, and installing the pinned Codex package into the isolated stage took 7.103 seconds. The source-only stage spent 12.667 seconds on bounded Git-tree validation and materialization. The isolated signed-repository and package-hash verification task took 4.363 seconds. The managed service activity observation ran once in host-policy preflight and took 4.946 seconds as a loop, including Ansible overhead. It enumerates the Reviewer, Production Runner, General Runner, manual Outcome socket, extra execution slot services, and optional App Server units. The resolved slot and App Server configuration again yields 37 planned invocations. Public task timing exposes the aggregate loop wall time, with per-unit execution and duration unavailable. In a completed upgrade the same observation runs again when retaining the lifecycle snapshot. [Artifact build](../../deploy/ansible/roles/relay_artifacts/tasks/main.yml#L174) · [Signed APT verification](../../deploy/ansible/relay-intent-apt-preflight.yml#L7) · [Activity observation](../../deploy/ansible/tasks/upgrade-lifecycle-observe.yml#L4) · [Lifecycle snapshot](../../deploy/ansible/tasks/upgrade-lifecycle-snapshot.yml)

The lifecycle returned from pool pause and entered native runner drain. No runner-drain completion record or QUIESCE, APPLY, activation, or final installed-state readback appeared. In the native-reservation path, drain first checks each participating admission endpoint for empty active and unknown sets, then verifies reservation and listener bindings and checks admission idle again. The default drain deadline is 1,800 seconds. The observed 1,834.022 seconds include waiting and rollback. The log does not establish which admission predicate, endpoint, or transport operation delayed completion, or how often status was polled. The operator-facing error is `input-or-io`. A protected journal submission was reported without readback. The primary evidence establishes the failed stage and rollback result without exposing the protected status or its payload. [Pool maintenance implementation](../../deploy/managed_pool.py) · [Lifecycle log](https://github.com/jresearchsoftware/codex-relay-deployment/actions/runs/48023927707/job/147331689237)

The lifecycle job occupied one General runner and five reservation jobs occupied the rest. The reservation jobs started at 08:53:47 and ended at 09:29:02–03. The Task #259 handoff workflow was created at 08:57:19. Its route job started at 09:28:42 after 31 minutes 23 seconds in queue and ended at 09:29:04. This measures a capacity delay during preparation and drain, before the protected admission gate ever reached QUIESCE. Pool reservation jobs occupied General runners before the actual pool pause boundary. [Deployment run](https://github.com/jresearchsoftware/codex-relay-deployment/actions/runs/48023927707) · [Task routing job](https://github.com/jresearchsoftware/codex-relay/actions/runs/48024491974/job/147333610675)

## Installed TEST and existing baselines

Task #234 independently qualified #258 timing on TEST with product `b465a1127274c595516836af110bd592812c959e` and configuration `7dbe558a49cf8e2317d9a2a2945e80f7a923337b`. GitHub took 703 seconds from dispatch to workflow completion. Owner preparation was 9.736 seconds and target preparation 204.435 seconds. The four preparation backends took 13.718, 14.325, 4.966 and 148.097 seconds. The same managed-service activity task took 4.869 seconds, the isolated APT task 4.500 seconds, and the Reviewer build 93.684 seconds. Pool pause and actual drain took 14.163 and 4.259 seconds respectively. The main backend took 378.483 seconds from APPLY to backend result. The subsequent path reached OPEN and native readback. These measurements establish the availability and meaning of the timing markers in installed TEST. [TEST lifecycle log](https://github.com/jresearchsoftware/codex-relay-deployment-testbed/actions/runs/45505885322/job/138840891857) · [#258 completion record](https://github.com/jresearchsoftware/codex-relay/issues/258#issuecomment-7155405559)

Task #253 measured 95.960 seconds for eligible code-only Apply against a representative 643.395-second baseline, 31.584 seconds for an identical pair, 27.341 seconds for a README-only configuration commit, 511.479 seconds for a real configuration policy change and 519.826 seconds for restoring the original JSON. The configuration cases illustrate the scope of the existing fast paths. The original 124.180-second November preparation remains only coarsely attributed at its exact revision. Likewise, the December 8 drain wait and capacity delay are failed-attempt evidence, separate from the cost of successful configuration Apply or successful upgrade. [Task #253 qualification](task-253.md)

## Candidate source preparation

The frozen December 8 product produced a 32,000,000-byte Git tar and a 9,204,817-byte gzip at the native transport's compression level. The old 24 MiB raw bound selected the Ansible preparation path before submission. With the new raw bound and the old accepted extractor, the exact archive completed one native submission in 3.604 seconds in a local disposable directory. This check validated the staged tar and consumer with the actual Node loader, using synthetic configuration. The gzip and JSON transport limits remain intact. [Native source preparation](../../deploy/source_stage.py)

The extractor now syncs directory topology once after the new private tree is complete. Its individual files still receive their own data syncs. In three pairs of scratch-directory runs on the same host and exact Git archive, the old extractor took 9.366, 18.678 and 28.273 seconds. The candidate took 7.576, 12.390 and 22.194 seconds. Other validation was running on the host. The timings describe a source-materialization microbenchmark and vary with host I/O. They cannot establish an installed Apply speedup. [Frozen archive extractor](../../deploy/ansible/roles/relay_artifacts/files/relay-intent-stage.py)

The candidate measures the existing preparation calls and records failed intake and drain durations through the accepted timing channel. The December 8 source work and capacity wait justify separate phase measurements. The candidate keeps the existing host, pool and Writer checks and adds no remote probes. Those checks guard different effects, and the published evidence cannot establish equivalence for dropping an entire phase. [Deployment timing contract](../../deploy/README.md#ansible-controller-evidence-and-interrupted-transport) · [FPF C.11.DUA at the owner-selected edition](https://github.com/ailev/FPF/blob/4d41bbdc142b072a3c0d57bd3ada09f3f6e63333/FPF-Spec.md#c11dua---make-advice-and-evidence-demands-worth-their-burden)

The admitted base rejected its own CLI-only source-upgrade catalogue as `INSTALLED_RECIPE_NOT_SUPPORTED`. Since the previous fingerprint, the two changed Ansible templates gained the accepted execution-speed behavior. Their existing task owners still render the files in the catalogue. The refreshed fingerprint covers those exact template changes and the private source extractor update. Source-only upgrade still compares the old and new recipe files before nomination and proves canonical bytes, all 32 route checks, installed package inputs and the loaded runtime before preserving it. The first upgrade across changed recipe bytes retains full reconciliation. [Accepted execution-speed change](https://github.com/jresearchsoftware/codex-relay/pull/313) · [Catalogue](../../deploy/installed_state.py) · [Upgrade recipe and runtime proof](../../deploy/source_upgrade_proof.py)

Component-aware configuration cutover and equal-capacity installed before/after measurements remain outstanding. Configuration changes still take full reconciliation. The evidence supports improving shared preparation first while retaining recovery, protected App and admission proofs.

## Step 2 preparation and admission changes

The preparation and snapshot activity observations still query each managed unit separately and keep its exit code, PID, start timestamp, and systemd state. Each observation now uses one Ansible target call. The final activity validation retains its own observation after cutover. The existing timing channel also measures locked inventory, stage allocation, the original recovery snapshot, and final revalidation. Those measurements include transport and can contain other backend work.

The sealed release consumer compares protected regular reviewed-source files with the sealed bytes. It retains a file when the bytes, mode, ordinary new-file group and absence of extended metadata are proven. Each covered directory is synced once, bottom-up, including on an interrupted-operation retry. Other files use the existing protected replacement. This only removes duplicate file writes during consumption of an already materialized release. Package, App, ingress, runtime and original-operation checks still apply.

Apply reports pool admission and runner state while the original operation is in progress. The owning #336 classifier distinguishes active execution from unresolved containment and settled execution awaiting an Outcome. An unresolved preflight can refuse before withdrawing member routing labels. A native same-run workflow already occupies its reservation jobs at that point. All observed runner counts come from verified listener observations, and unavailable inventory remains explicit. [Accepted #336 review](https://github.com/jresearchsoftware/codex-relay/pull/337#pullrequestreview-6243443101)

Accepted TEST evidence from a prior full Apply restored the default profile on the same product at capacity two. The workflow took 598 seconds, target preparation took 117.287 seconds, and the main backend took 372.866 seconds. The preparation, snapshot, and final activity observations took 4.614, 4.629, and 4.761 seconds respectively. The Reviewer retained its process and listener identity. This is a comparable profile-change example on its historical revision. [TEST run](https://github.com/jresearchsoftware/codex-relay-deployment-testbed/actions/runs/45633395926) · [Independent review](https://github.com/jresearchsoftware/codex-relay/pull/299#pullrequestreview-6085347773)

In three paired runs on the same host, consuming the already materialized 2,122-file source tree of integration point `65115bd4bfb212fc9674b852867304776705b213` took 14.373, 13.193, and 11.663 seconds with the previous copy and 3.118, 2.264, and 1.707 seconds with the candidate. The second pair ran in reverse order, and other validation shared the host's I/O. Every pair compared the resulting regular file bytes against the same source. The measurement covers the file-copy portion in a disposable directory and supplies no installed Apply or PROD timing claim.

Routine CLI maintenance compared 0.173.0 with official stable 0.175.0. The official installer selected 0.175.0 in a disposable home under an ordinary UID. The existing loopback qualifier failed its native `approval_policy=never` assertion. The selected CLI remains 0.173.0. [Official release](https://github.com/openai/codex/releases/tag/rust-v0.175.0)

The shared capacity-two TEST fixture was claimed for `run-48252630048`. Its installed baseline remained `017bd3462e70578c4c0caa1af493f1af724d437b`, with the exact TEST locator pinned to that revision, an open gate with zero active or unknown attempts, and four healthy Reviewer/Production/pool services. The same-run reservation route requires a genuine matching owner Actions run and its ephemeral receipt. The claim was released after the same health and gate observations. No installed candidate comparison was completed. Component-aware cutover still needs an exact loaded-input delta proof, a leased consumer transition when the model or Writer digest changes, and a maintenance-aware pool proof. The managed pool keeps its existing lifecycle, and policy changes still use complete reconciliation.

## Step 3 shared preparation and cutover findings

The model-only case changes the validated consumer default profile and the
admission digest. It does not change the loaded Reviewer configuration.
Publishing the consumer still needs its existing Writer lease, old digest and
same-operation gate transition. The Reviewer allowlist has a different owner.
It changes the loaded Reviewer configuration and access checks. The current
maintained recovery adapter may adopt only its frozen artifact metadata, so its
permission to restart Reviewer and the dependent Production Runner does not
authorize a repository-policy change. Changing the Writer allowlist also
affects launcher and cleanup policy, repository work directories and managed
pool eligibility. With no explicit Reviewer allowlist it also changes Reviewer
input. [Consumer transition](../../deploy/ansible/scripts/publish_git_consumer.py)
· [Reviewer adoption](../../deploy/retained_activation.py)
· [Pool reconcile](../../deploy/managed_pool.py)

The source-only catalogue covers CLI installs. It refuses a managed App
Server. Its pool predicate requires the same idle listeners with routing
labels; that predicate does not describe the native reservation phase, where
same-run jobs hold the listeners with labels withdrawn. A same-product
configuration transition also needs recovery bound to the exact original
configuration pair through consumer publication, snapshot and manifest
updates. This candidate keeps full reconciliation for changed effective
policy. Separate component cutover and installed before/after qualification
remain outstanding.

| Preparation work | Before | Candidate | Evidence |
| --- | ---: | ---: | --- |
| App qualification for four repositories under one role | 20 API requests and 4 JWT signatures | 14 requests and 1 signature | Deterministic qualification fixture |
| Host prerequisite observation for two repositories under each role | 20 API requests and 4 helper invocations | 16 requests and 2 helper invocations | Same repository-specific token and readback checks |
| Construct a Git-owned pool preflight request for a synthetic changed default model | 1,042–1,251 ms | 2–3 ms | Three local paired calls, excluding network and target execution |
| Verify the ordinary sealed stage | 4 target calls | 1 target call | Real artifact, Runner, Codex and destination checks in the isolated test fixture |
| Stage a Runner archive already present with the pinned SHA | 1 archive download | No download | Real Ansible fixture with an unavailable download endpoint and a separate verified stage copy |
| Observe final service activity in the instrumented December topology | 37 Ansible target calls | 1 target call with 37 systemctl reads | Same ordered per-unit result and activation assertions |

These are request counts and local preparation measurements. The limits that
remain include current App and repository access, exact protected source and
package inputs, admission settlement, native runner maintenance, activation
and installed Git-pair readback. The measurements neither allocate the gaps in
the November run nor establish a new end-to-end time.

The historical capacity-two native TEST run for the default-profile change took
598 seconds from dispatch to workflow completion, with 9.985 seconds of owner
preparation, 117.287 seconds of target preparation, 11.672 seconds of label
pause, 4.647 seconds of runner drain and 425.437 seconds from QUIESCE to OPEN.
The change used product `017bd3462e70578c4c0caa1af493f1af724d437b` and
configuration `26f72545c743791232f991dfcc032e932fddd9df`. The two actual
reservation jobs overlapped for about 587 seconds. That measures capacity
occupancy. There was no correlated delayed new Task in this run.
[TEST lifecycle log](https://github.com/jresearchsoftware/codex-relay-deployment-testbed/actions/runs/45633395926/job/139272331802)

Runtime qualification used separate disposable filesystem, process and network
boundaries with synthetic records. The installed Writer trust smoke exercised
actual Ansible rendering, sudo routing and refusal of unsafe installed source
or drifted runner-parent metadata. Both starting and candidate sources passed
after aligning two private harness expectations with the installed diagnostic
format. This does not exercise a live configuration cutover. The shared TEST
contour is co-hosted and ordinary full Apply still performs host-level package
work. The native TEST workflow requires its genuine matching dispatch and
reservation plus an independently frozen TEST product/config pair. No candidate
native reservation, installed equal-capacity Apply comparison or PROD timing
was measured in this step.

The official stable CLI remains 0.175.0. Step 2's version-bound loopback result
for that release failed the native `approval_policy=never` assertion, so this
candidate retains qualified 0.173.0. [Official release](https://github.com/openai/codex/releases/tag/rust-v0.175.0)

[Small Improvement #338](https://github.com/jresearchsoftware/codex-relay/issues/338)
is included under the [Step 3 Decision](https://github.com/jresearchsoftware/codex-relay/issues/259#issuecomment-7545259836).
The temporary executor-facing TH-013 text reaches manual, CLI and direct and
team App Server assignments. Existing status mappings and historical reports
remain valid. The focused tests exercise the delivery and compatibility
contracts without calling a model.

## Step 4 source preparation and default-model transition

The complete artifact stage previously repeated archive transfer, consumer
rendering and six remote Node syntax checks after the native source-only pass.
It now compares the current consumer render with the first-pass digest and
verifies the protected archive, consumer and Git tree already staged for that
operation. The subsequent package, Reviewer loader, import and seal checks
still run. Fallback callers without the same-invocation source evidence take
the ordinary staging route. Changed archive, consumer bytes or mode, and
missing or altered source refuse before cutover.
[Installer contract](../../deploy/README.md#lifecycle-upgrade-and-rollback)

The installed-input catalogue fingerprint covers the changed preparation
recipe. Upgrades across recipe versions use full reconciliation. Later
operations on this recipe can use the existing native equivalence checks.

Three paired local Ansible runs reused the same 32,122,880-byte archive from
`5b2b6b54969fb5799fba7754ea64f280e55dcb21`. The repeated source work took
6.276, 7.100 and 7.170 seconds before the change and 3.105, 3.245 and
3.632 seconds with reuse, including the controller's comparison render.
The second pair ran in reverse order. The staged archive and consumer bytes
matched in every run. These figures measure the source portion of the second
stage with local Ansible transport and private filesystem state.

A catalogue comparison with the same product and synthetic configuration found
one serving-file change for a default-model change: the protected
`consumer.json`. New admissions use the new default. The leased publisher
rebinds the gate digest, so existing admission and publication effects still
require the native transition checks. Reviewer repository access and the
running Reviewer configuration have their own inputs. Writer repository changes
also affect execution roots, cleanup and runner eligibility.

The isolated component fixture changed the default model from `gpt-6.1-sol`
to `gpt-6.1-terra` in 1.275 seconds at the publisher and gate boundary. It
loaded the new model and digest using the actual consumer parser as an
unprivileged runtime UID. The interruption case stopped the publisher after
the durable consumer rename and before gate publication. Installed status
refused the mismatched digest. An explicit replay of the publisher with the
same operation UUID repaired that pair and retained the original backup. The
interruption, recovery and replay took 2.848 seconds in one run.
[Component fixture](../../deploy/ansible/tests/test_publish_git_consumer.py)

The standalone installed path still needs a qualified way to identify this
interruption before ordinary recovery attempts installed admission status.
It also needs exact recovery across private deployment snapshot and manifest
publication, plus loaded App Server and reservation-aware pool proof. Full
reconciliation remains the ordinary path for changed effective configuration.
The historical capacity-two run above supplies baseline context. An installed
same-capacity comparison for real model, repository policy and product changes,
and native admission-impact measurement, remain outstanding. Compare each
inherited check with the state it protects before extending the component path.
[Owner Decision](https://github.com/jresearchsoftware/codex-relay/issues/259#issuecomment-7549377393)

Step 4 confirms official stable `0.175.0`. The previous version-bound
compatibility result still applies, so the qualified pin remains `0.173.0`.
[Official release](https://github.com/openai/codex/releases/tag/rust-v0.175.0)

[Small Improvement #338](https://github.com/jresearchsoftware/codex-relay/issues/338)
now describes concrete execution impediments and how to report partial or
negative results for assessment. Historical prompt and publication recovery
retain their exact bytes. The manual Writer still projects a non-implemented
claim to BLOCKED, which leaves this PR in Draft. The guidance records this
mapping limit pending the existing work in
[Relay #307](https://github.com/jresearchsoftware/codex-relay/issues/307) and
[Shared Governance #157](https://github.com/jresearchsoftware/shared-governance/issues/157).

## Step 6 preparation and qualification boundaries

Native staging now returns the validated admission digest in its source receipt.
The target still executes the frozen consumer parser against the staged bytes.
The Ansible fallback retains the separate parser call. A real archive with
32,870,400 bytes from product `880f24d328756da008af564c7679751d83b27c0b`
produced the same admission digest on both paths in an isolated Debian target.
In two paired trials the original source preparation took 25.767 and 19.760 s,
and the candidate took 27.727 and 26.334 s, with the second pair run in reverse
order. Other isolated test suites ran concurrently. The native target call
count fell from two to one. Batching the parser alone showed no wall-time improvement for the
whole stage. Timed independently on local transport, the three separate parser
calls took 0.261, 0.107 and 0.104 s, versus 0.108, 0.071 and 0.075 s for the
parser inside the target process. These are preparation measurements with
synthetic configuration and identical source, excluding reservation, cutover
and readback.

The second change overlaps the per-file fsyncs while materializing a new
private source tree. With both changes enabled, the same paired measurement
took 24.998 and 15.146 s on the original code and 18.796 and 7.464 s on the
candidate. Each pair used the same committed archive and consumer bytes.
The directory topology and source identity were published only after all
files were durable. Changing the product or the effective configuration
still requires the later checks specific to that strategy.

With a 256 MiB address-space limit the original extractor failed even on a
small file because it requested a 2 GiB buffer. Sizing the read from the
protected file's observed size preserved the limit, length and final identity
checks. In a separate Debian 12 VM the same 32,870,400-byte archive extracted
in 1.398 s and reverified in 0.708 s under the limit. The baseline failed
before materialization. A failure supplies no comparable baseline duration.

### Measured component work

| Operation and scope | Admitted base | Candidate |
| --- | --- | --- |
| Ordinary leased Writer publication, default model only | 427, 450 ms | 367, 368 ms |
| Ordinary leased Writer publication, one repository added | 444, 402 ms | 407, 375 ms |
| Rust toolchain consumption after consuming an exact 2,175-file staged release with the compiler already installed | 685, 618 ms | 46, 47 ms |
| Shared diagnostic helper, a local Ansible run over 31 additional slots | 31 copies, 9.700 s | 2 copies, 1.756 s |

The first three measurements used a separate offline Debian VM. The two
publisher cases ran before/after/after/before with two desired pool members,
32 fixed routes, an actual Writer lease, Node admission code, unprivileged
consumer readback and replay. Native digest process launches fell from three
to two. The toolchain case used a fixture Reviewer binary and verified the
complete returned receipts and live prefix. The launcher case used separate
private namespaces. Changing the helper's contents and mode before the last
slot caused that slot to repair both in a 3.836 s run. No case measured
dispatch-to-readback or the occupancy of registered GitHub runners.

### Model-only cutover experiment

An isolated prototype used the real publisher and updated the deployment
snapshot and release manifest for a single product SHA. A process termination
between the snapshot and manifest writes left the new snapshot, the old
manifest and the original operation in the applying phase. The component
publisher can repair its own interrupted consumer/gate transition under the
original lease. The ordinary recovery entrypoint first needs a coherent
installed binding and admission status. The prototype did not demonstrate
recovery from this split through that entrypoint. A narrow switch is absent
from this candidate. Actual default-model and repository changes still take
the full reconciliation route, with the bounded reductions above. A separate
experiment using inode metadata alone to reuse package hashes also missed
same-size content changes on the test filesystem. Package comparison retains
its content checks.

The original capacity-two TEST measurement above remains a baseline for full
reconciliation. The offline VM supplied neither a registered pool nor a native
same-run reservation. It cannot establish the remaining admission impact,
loaded App access, complete installed before/after time or irreducible
end-to-end floor. The original November interval still has the evidence limits
recorded above.

Reviewer-only repository policy has a different dependency set from the default
model. It changes both the loaded Reviewer configuration and the qualification
wrapper. Checking the new policy requires the loaded Reviewer identity, its
actual rejection of removed targets, and a scoped token and repository read for
each allowed target. Revoking the App installation's broader grants would affect
other consumers. A Writer repository change also affects launcher and cleanup
paths. The publisher's consumer digest alone cannot establish equivalence for
either policy change.

The official stable Codex release for this cycle was 0.175.0. The previously
observed native approval-policy incompatibility on that exact release still
applies, so the qualified pin remains 0.173.0. [Release notes](https://github.com/openai/codex/releases/tag/rust-v0.175.0)

## Step 7 default-model Apply and original-operation recovery

The isolated Debian 12 qualification used a new offline Docker target with
real systemd, a private cgroup namespace and a private network namespace
containing only `lo`. No shared TEST installation or PROD resource was used.
The ordinary public `relay-deploy.py --phase install` subprocess received a
protected frozen Git-pair receipt and selected `strategy: default-model`.
The fixture supplied synthetic installed metadata and synthetic GitHub
identities. The actual consumer parser, root-protected source files, Writer
publication mutex and lease, durable writes and deployment entrypoint ran.
This establishes the component transition through the public entrypoint; it
is not native Actions reservation, external App, full installation or service
qualification.

The clean published source commit
`6cf183c41277ea3a3a78cb8f169b19a205652dbd`, tree
`0b6a67f4717ae305a3e65caf5515f97309327d59`, included the bounded installed
Writer source proof. The fixture copied the complete source graph and rendered
the actual fixed Writer template at its configured path as root:root `0750`.
The ordinary Apply took 1.728 seconds; repeating the identical command took
0.918 seconds. Other baseline compilation and validation shared the host, so
these observations supply no isolated speed ratio or PROD savings claim.
The admission gate and synthetic frozen active-attempt bytes remained
unchanged, a separate fixture process continued, and no synthetic GitHub
request was made. The result explicitly reported
`verification: default-model-and-admission-policy` and
`installationHealth: not-revalidated`.

A separate one-time fixture observer wrapped the existing calls without changing
product code. That public process took 1.854 seconds: 1.707 seconds inside the
entrypoint and 0.148 seconds of interpreter/observer setup. The non-overlapping
observations were target identity 0.115 s, host-lock acquisition 0.0003 s,
installed Writer/source/wrapper proof 0.352 s, Writer preflight and readback
0.438 s, durable original intent 0.007 s, Writer publication and readback
0.486 s, snapshot 0.008 s and manifest 0.006 s. The remaining entrypoint work
was 0.294 s. Six Node calls took 0.725 s within those Writer categories; the
consumer's durable write took 0.005 s within publication. The observer counted
zero QUIESCE, DRAIN, Ansible backend, pool preflight, pool maintenance,
reservation maintenance and pool reconcile calls. These counts describe the
observed local route, not native runner occupancy. Host contention and this
partial fixture prevent a universal latency-floor claim.

A fault wrapper terminated the actual public CLI process with SIGKILL after
each completed, fsynced atomic write: original operation intent, consumer,
deployment snapshot and release manifest. Each original operation recovered
through the ordinary public CLI and then replayed again successfully. A changed
Git configuration pair was refused without changing the retained operation.
The snapshot fault reproduced Step 6's new-snapshot/old-manifest split; recovery
retained the original operation UUID and finished both publications. Separate
public-CLI negative cases refused a drifted Writer wrapper and changed installed
consumer-parser bytes without creating an operation or changing consumer bytes.
A mixed model/credential-policy delta selected full reconciliation and refused
its missing full recovery evidence in this deliberately partial fixture. These
are process-interruption tests, not power-loss or native workflow proofs.
[Transaction regression](../../deploy/tests/test_model_transition.py) ·
[Actual Writer and parser regression](../../deploy/tests/test_model_consumer.py)

The earlier 598-second native capacity-two full reconciliation remains historical
context. It is separate from the installed local comparison below. Native
admission/reservation impact remains unmeasured here. Repository-policy and
changed-product qualification remain deferred under the Step 7 Decision.

### Installed comparison at capacity two

The same isolated host then completed an ordinary full installation of the
admitted base, including actual Reviewer activation, Production Runner and two
General Runner services. The synthetic Runner was corrected to block in bash
`read` on a private FIFO without a `sleep` child. The synthetic HTTPS provider
derived online/offline from actual service state. This corrected a fixture
shape that the unmodified idle-process guard properly refused. Initial setup
also required explicit activation and owning pool reconciliation after deferred
fresh pool setup left no pool lock. Those setup refusals and a manually stopped
setup attempt are excluded from the measurements. The clean measured baseline
and candidate transitions used automatic owning drain where selected, without
manual service intervention. External registration, App access and Runner
business execution remain synthetic.

| Observed public model-change Apply | Admitted base | Candidate |
| --- | ---: | ---: |
| Product, unchanged within each operation | `e655e5d8063b0bc2404c2550a8b46fc21cb3648c` | `853fa6999bacccdac5a19d95166f397b74cdfd47` |
| Requested effective delta | `gpt-6.1-sol` to `gpt-6.1-terra` | `gpt-6.1-sol` to `gpt-6.1-terra` |
| Strategy | `reconcile` | `default-model` |
| Whole public subprocess | 337.685 s | 1.116 s |
| Pool intake pause / automatic drain | 1.744 / 1.293 s | Not invoked |
| Local admission gate | Closed through reconciliation | Open, unchanged bytes/inode/timestamps |
| Reviewer, Production and two pool process identities | Replaced | Preserved |

The baseline preparation interval was 37.584 seconds. Its gate's recorded
`applying`-file timestamp to `open` timestamp spanned 278.065 seconds, a lower
bound on the closed interval. The read-only observer began after QUIESCE and
does not establish the earlier boundary or genuine queued Task delay. Candidate
configuration commit `8ebc7b7011dbde3b7cbfa9dc26c616ba303f808e` selected the
bounded scoped result; the full gate hash, inode, modification and change
timestamps remained identical. The actual Reviewer, Production, both pool
services and external ingress retained their PID/start identities. An independent
periodic recovery oneshot completed normally; it caused no core process change.

An initial reverse-direction candidate transition took 1.066 seconds. Installing
the candidate product itself took 342.480 seconds through `upgrade`; that setup
is excluded from the model-only comparison. Replaying the matching-direction
frozen Git pair through the same public command passed in 0.685 seconds,
retained original operation `ad5c0235-915f-4b18-b8b0-25172487434c`, created no
new backup and left no active operation record. The real runtime UID loaded the
requested `gpt-6.1-terra` through the actual consumer parser. The actual admission
helper reported an open gate with zero active and unknown attempts, and its
digest matched that runtime readback.

These are individual local observations with the same configured capacity and
corrected external fixture, not a universal latency target or PROD savings
claim. Full native dispatch-to-readback wait, registered-runner occupancy and
native admission-delay qualification remain outstanding. The earlier component
timing and SIGKILL series use their separately identified frozen source.
[Structured observations](task-259-step-7-evidence/summary.json)

### Previously unresolved deployment tests

Step 6 left 18 test IDs without a passing rerun. Step 7 reran all 18 on the
admitted base and the candidate in two identically prepared Debian test
containers. The legacy issued-TLS readiness case passed on both. The same
17 IDs failed on both. Ten were serial-pool transport diagnostic or native
fixture expectations. Three were credential or TLS failure-report expectations.
The other four covered the consumer-history diagnostic, the archived owner
bootstrap, the host-preflight diagnostic and a predispatch fixture module
import. In the consumer-history case the caller still refused the transition,
but its diagnostic lacked the expected `ADMISSION_NOT_DRAINED` code. These
are observed paired failures and remain open test debt.

### Step 7 candidate validation

The full Linux deployment suite on `853fa6999bacccdac5a19d95166f397b74cdfd47`
finished with 3,643 passed, 134 skipped and 18 failed. The complete base run
on `e655e5d8063b0bc2404c2550a8b46fc21cb3648c` recorded 3,496 passed, 106
skipped and 133 failed. The containers differed in executable temporary
mounts and available host facilities, so the aggregate difference does not
measure an improvement. All 18 candidate failure IDs also failed on the base.
Rerunning those exact IDs on each revision in the same disposable systemd
container with executable temporary storage and local hostname resolution
reproduced all 18 on each. Sixteen overlap the Step 6 cases above. The other
two exercise real process mappings for SQLite and post-start general software.
Both revisions refused at the mapped file's device/inode check. The full
candidate run also emitted a Python dependency deprecation warning for
`crypt`. The deployment suite remains red.

The full Node suite recorded 1,544 passed and six skipped. Rust formatting
and all 204 locked Rust tests passed. Three-consumer qualification, tracked
candidate checks, whitespace checks and actionlint on the rendered owner
workflow passed. Earlier full runs exposed a stale publication-recipe hash in
the installed-state catalogue. The corrected hash passed all 197 focused
catalogue and related regressions and the catalogue failures disappeared from
the subsequent full run. The native source checks are recorded in
[GitHub Actions](https://github.com/jresearchsoftware/codex-relay/actions/runs/48627096341).

## Step 8 remediation evidence

Step 8 reproduced all 18 Step 7 deployment failures at its admitted starting
revision `e9091bb6071d41b67f157ce3c13cb992334dfd33` in a fresh Debian 12
container with executable temporary storage. The grouped entries below give
the pytest node IDs (file prefix plus test name), failure, cause and disposition.

| File and class prefix | Test name or parameterized test | Diagnosis and correction |
| --- | --- | --- |
| `deploy/ansible/tests/test_git_consumer_history_recovery.py::GitConsumerHistoryRecoveryTests` | `test_full_history_blocks_ten_unknown_handoffs_but_code_only_apply_preserves_them` | Product diagnostic. The native CLI refused the transition, but its operator prose invalidated the publisher's bounded error envelope. The publisher now explicitly requests a machine receipt, which preserves the native `ADMISSION_NOT_DRAINED` code and the independent diagnostic recorder. Ordinary CLI errors retain their actionable text. |
| `deploy/ansible/tests/test_owner_lifecycle_installation.py` | `test_real_archive_install_reconcile_and_fixed_root_bootstrap` | Stale test. The negative archive already stops before Python with exit 64 and `INSTALLED_CODE_UNSAFE`. Assert the shell refusal and the accepted source path's current protected receipt, operator message and bounded code. |
| `deploy/tests/test_deployment.py::EntrypointTests` | `test_public_reviewer_credentials_retries_its_interrupted_publication_without_cleanup`, `test_public_tls_issue_retries_its_interrupted_publication_without_cleanup`, `test_public_writer_credentials_recovers_without_touching_reviewer_or_codex` | Stale tests. The injected backend exits 73. The public report gives the operation in its text and terminates with `RELAY_DEPLOYMENT_BLOCKED=BACKEND_FAILED`. Assert both fields, the backend exit and the existing durable recovery properties. |
| `deploy/tests/test_predispatch_bridge.py` | `test_leased_node_transport_imports_real_helper_without_reentering_main` | Incomplete fixture. The real helper now imports outcome and failure-report modules. Added their two inert fixture exports so the test reaches the intended Writer lease, Node dispatch and read-only API call. |
| `deploy/tests/test_serial_pool_transport.py` | `test_native_script_f1_denial_precedes_original_read_and_private_exception_is_hidden`, `test_noncompleted_cutover_cannot_be_reported_as_current_pool_preflight[proof0]`, `[proof1]`, `test_retired_migration_actions_are_rejected_before_authorization[begin]`, `[finish]` | Stale tests expected a single error line. Assert the typed failure-evidence record followed by the case-specific refusal and verify the private token stays out of output. |
| `deploy/tests/test_serial_pool_transport.py` | `test_target_reconciliation_keeps_authorization_on_host_and_bounds_the_installed_helper_receipt[capacity]`, `[foreign-member]`, `[interrupted]`, `[malformed]`, `[private-field]` | Invalid test adapter. Replacing the complete subprocess module removed the exception types and reporting operations used on failure. Intercept only the selected helper command and verify each bounded refusal. All 49 serial transport tests passed. |
| `deploy/tests/test_process_adoption.py` | `test_real_sqlite_wal_mapping_is_mutable_state_not_an_executable_dependency` | Filesystem mismatch in the Docker fixture. The real Python mapping used backing device 09:02 while stat of the same inode through overlayfs returned device 0:60. Both kernel mapping tests passed in a fresh container with its own image's /usr copied onto a native filesystem and bind-mounted there. |
| `deploy/tests/test_source_upgrade_general.py` | `test_real_post_start_kernel_mapping_is_current_general_input_but_not_production_history` | Same overlayfs mismatch. The native mount preserved the production device/inode check, including the distinction between current General inputs and Production startup history. |

The separate Step 6 host-preflight case exposed a valid private-file fallback
when a journal was unavailable. The test now checks the private receipt, mode
and causal evidence. It is additional to the 18 failures listed above.

### Retained installed interruption series

The Step 7 installed series used the same two-runner isolated Debian/systemd
fixture described above, namespace `t230-259-s7`, at product revision
`853fa6999bacccdac5a19d95166f397b74cdfd47`. The retained original JSON
(SHA-256 `0b2e9d123f20cf336d368c3929cc2df470494b609e83bbc987244b8d3c33cc06`)
agrees with the per-case report and captured durable-write markers. The
[installed observations](task-259-step-7-evidence/installed-faults.json)
include the four original operation UUIDs, frozen configuration revisions,
split states, refused changed pairs and recovery/replay timings. The snapshot
interruption retained `eb81084b-4a6d-4b33-96aa-708b747bdf81` through the
0.691 s recovery and 0.642 s replay. Across the four interruptions, recovery
and replay took 0.639–0.691 s. The separate partial-fixture series above
remains bound to its own measurements. External provider and runner inventory
were synthetic. Native GitHub runner reservation/occupancy, the retention impact of Step 4's
synthetic diagnostic records and journal submission, production latency,
complete installed health and actual manual client model/speed remain unverified.

The official 0.176.0 installer succeeded in a disposable ordinary-UID
environment. The credential-free loopback qualification then failed the
required native `approval_policy == "never"` assertion. The qualified CLI
pin remains 0.173.0. The installer reported its known temporary-directory
PATH-alias warning before the policy check.

### Step 8 candidate validation

At `0a9b3242893fa126dd0e714e10f026e02c13e2ad`, the full deployment suite
ran in four independent Debian 12 containers. The 3,797 distinct test IDs
included all 18 original failures. All 18 passed. In total 3,663 passed,
134 skipped and none failed. Each shard reported the same upstream passlib
warning about Python's deprecated `crypt` module. The frozen product and
the isolated systemd qualification both use this implementation revision.

Commit `6b5e1c71bc5ca5a51701498418e8d6e6514d7b5d` added a native Ansible
check-mode regression. Both affected suites passed (62 tests), including the
real leased publisher, gate, effective-model readback and Ansible consumer
task. With Node 22.23.5 and a synthetic ED25519 host key, supplemental runs
exercised 113 previously skipped cases. All 85 recovery cases passed.
Of 28 host-key transport cases, 27 passed in the group. The descendant EOF
test observed its parent process still running after a fixed 50 ms delay
under parallel load. That exact test passed when run alone after the other
groups finished. These supplemental results are separate from the totals
above.

Node (1,544 passed, six skipped), Rust formatting and 204 locked Rust tests,
the three-consumer qualifier, actionlint on the rendered owner workflow, the
candidate scanner and whitespace checks passed. The [native checks at the
regression-test revision](https://github.com/jresearchsoftware/codex-relay/actions/runs/48657389847)
also exercised the qualified CLI pin.

### Installed Git Apply, Stop and Resume

A fresh Debian 12 systemd installation at `0a9b3242893fa126dd0e714e10f026e02c13e2ad`
ran the installed owner commands against loopback HTTPS Git and a synthetic
GitHub provider. The ready installation had two physical General runners and
32 logical execution slots. Apply changed the effective model from
`gpt-6.1-terra` to `gpt-6.2-sol`. Stop drained operation
`c8d4b797-587a-4028-a131-7ff3f3df2c87`. Resume ran the full Ansible
post-check (1,009 ok, zero changed, unreachable or failed, 517 skipped) and
returned OPEN. The service user's loaded model and digest matched the
protected admission state throughout. The final gate had zero active and
zero unknown attempts. The [installed lifecycle observations](task-259-step-8-owner-lifecycle.json)
identify the frozen pair, synthetic dispatches, operation UUIDs and log hashes.

During setup, the bootstrap refused an unsafe Rust prefix in the fixture image.
Its permissions and offline tooling were corrected inside the isolated container.
The first owner Resume reached a separate offline prerequisite failure and
entered recovery-required. Restoring the same prerequisite inputs used for
installation allowed the original operation to pass its full post-check and
reopen. The successful sequence above then used a fresh Git change and three
new ordinary owner dispatches.
