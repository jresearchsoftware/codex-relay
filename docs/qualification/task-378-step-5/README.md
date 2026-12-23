# Task 378 Step 5 Standard App Server qualification

[Task #378](https://github.com/jresearchsoftware/codex-relay/issues/378) ·
[Draft PR #380](https://github.com/jresearchsoftware/codex-relay/pull/380)

The governed Standard App Server attempt was `run-51343385589`. The admitted
product head was `30e3ac2d6a8ce31d2625f2ce5dc1118a6a8463d1`. The integrated
code candidate for this evidence is `4903cfa146abe9b6c3a36a7e685ee05b4e4f935f`,
which includes accepted `main` at `24d7a4baf32b68c7876e9f37cb118068517f6208`.
The original checkout stayed at its previous candidate while the earlier
diagnostic run finished. The integrated candidate was tested in a separate
Git worktree under the same Standard App Server sandbox.

Standard ran as ordinary UID 983 on Linux 6.1.0-40-amd64 with Node 22.23.5,
npm 10.9.9, Python 3.11.2, pytest 8.3.5, PyYAML 6.0, Jinja2 3.1.2,
Ansible Core 2.17.14, Bubblewrap 0.12.0 and Rust/Cargo 1.90.0. `TMPDIR`
was private scratch under the assigned checkout. No credentials were
needed for the local test commands.

The full pytest and Deployment Node commands returned 2 during prerequisite
checks. Creating a Python POSIX semaphore returned `EROFS` in `/dev/shm`.
A real localhost Ansible invocation with one fork returned 1 and reported
the same multiprocessing error. `/tmp` was unavailable for the offline
systemd analyzer. The real Bubblewrap launch returned 1 before its payload
with `Failed to mount tmpfs: No such file or directory`. The Node focused
command preserves the native argument-construction check and the ordinary
launcher and diagnostic checks.

## Reproduce

Run from the candidate root. Set `TMPDIR` to an absolute, writable scratch
directory and install the dependencies in [local validation](../../../CONTRIBUTING.md#local-validation).
Run the commands independently and retain each exit status.

```bash
git rev-parse HEAD
npm test
npm run test:deployment
python3 scripts/test-deployment.py --case-report "$TMPDIR/collection.json" -- --collect-only
python3 scripts/test-deployment.py
cargo fmt --manifest-path reviewer/Cargo.toml --check
cargo test --manifest-path reviewer/Cargo.toml --locked -- --list
cargo test --manifest-path reviewer/Cargo.toml --locked
python3 scripts/qualify.py
python3 scripts/check-candidate.py
git diff --check
```

The diagnostic run passed explicit file paths through the focused pytest
interface so the individual results and error messages remain observable.
Keep each command's exit status and compare the union of case IDs with the
collection report.

```bash
files=(deploy/tests/test_*.py deploy/ansible/tests/test_*.py)
for shard in 0 1 2 3; do
  selected=()
  for ((i=shard; i < ${#files[@]}; i+=4)); do
    selected+=("${files[i]}")
  done
  if python3 scripts/test-deployment.py --case-report "$TMPDIR/shard-$shard.json" -- \
    -vv --tb=short "${selected[@]}" > "$TMPDIR/shard-$shard.log" 2>&1; then
    rc=0
  else
    rc=$?
  fi
  printf '%s\n' "$rc" > "$TMPDIR/shard-$shard.status"
done
```

For the Deployment Node diagnostic, run the underlying test command for
`test:deployment` in [package.json](../../../package.json) directly. For the
focused pass, run the launcher, diagnostics and diagnostic snapshot files
together. Run the isolation-tools file separately with
`--test-name-pattern='isolated namespace reconstructs'` before the file name.

The pytest entrypoint regression injects a failing test assertion and checks
both exit status 1 and the failed call phase in the case report. Its
prerequisite regression checks exit status 2 and verifies that the fixture
was never collected.

## Standard case evidence

| Suite | Collected | Passed | Failed | Skipped | Evidence |
| --- | ---: | ---: | ---: | ---: | --- |
| Node | 1,605 | 1,595 | 0 | 10 | [TAP case inventory](standard-node.tsv) |
| Deployment Node diagnostic | 44 | 43 | 1 | 0 | [Direct and focused case results](standard-deployment-node.tsv) |
| Deployment pytest diagnostic | 3,867 | 2,611 | 152 | 1,104 | [Collection and phase results](standard-deployment-pytest.tsv) |
| Locked Reviewer Rust | 204 | 204 | 0 | 0 | [Locked list and case results](standard-reviewer.tsv) |

The Deployment Node focused run passed 43 cases. Its full direct run exited 1
on the native Bubblewrap case. The four pytest diagnostic commands each
exited 1. Their union has exactly the collected case IDs, with a recorded
teardown phase for every case and no setup or teardown errors. Of the 152
failures, 113 report the semaphore problem directly. Each of the remaining
39 traces to a native Ansible invocation whose stderr was discarded or
projected into a higher-level failure. The dependent call is recorded per case.
Of the 1,104 skips, 796 occurred during setup and 308 during calls. The table
records every skip reason, including the three offline systemd cases.
The Node skips require root or workspace ancestry supported by the native
checkout guard. The two ancestry cases could not use this checkout's shared
scratch path.

The earlier complete diagnostic pytest run at
`996afd883005097718156806696c915913fc1ea0` had the same totals. The accepted
upstream profile change replaced the workspace-profile test with the
dedicated service mounts and identity test. The replacement passed on the
integrated code candidate. The integrated focused pytest command passed 64
cases across the test entrypoint, consumer workflows, transport evidence, App
Server adoption and native service boundary. The three-consumer qualification,
Reviewer format check, candidate scanner and whitespace checks passed.

The [source-candidate Public CI run](https://github.com/jresearchsoftware/codex-relay/actions/runs/51345961577)
records the native qualification of the integrated code candidate. The
[earlier CLI job](https://github.com/jresearchsoftware/codex-relay/actions/runs/51344525354/job/158624046163)
failed while deleting a fixture `.git` directory after emitting its old pass
marker. The fixed entrypoint waits for its private PID namespace to exit,
deletes the fixture, and then emits the marker.

## Remaining qualification

F2 remains open. The actual privileged App Server unit run and full owned
disposable TEST coverage were unavailable in this execution. Native hosted
CI uses separate disposable fixtures for required protected checks. Reconcile
these case inventories with executions on both actual App Servers at one
candidate SHA. Only complete executed and passing unit coverage on both
satisfies that part of the Task. Run deferred integration and system coverage
on capable disposable TEST with its [documented entrypoints](../../../deploy/README.md#qualification).
