# Contributing

Ordinary human contributions do not require Relay installation, GitHub Apps,
Codex, owner task admission or production credentials. Open a bug/question Issue
for unclear behavior, or propose a focused PR with the problem, resulting
behavior and commands/results you checked. Use synthetic reproduction data.
See [SECURITY.md](SECURITY.md) for sensitive findings.

Work on a normal branch (or fork when the public repository exists). Keep
unrelated changes separate. Add regression coverage for changed behavior;
documentation corrections only need relevant consistency checks. The maintainer
reviews scope and trust boundaries before merge. `AGENTS.md` describes the
owner's Codex workflow, not human contribution gates.

## Keep workflow documentation current

For governed Relay changes, the complete adopted shared
[Contract/Decision Maintenance](vibevm/vibedeps/org.jresearch.ai.development-governance/12.5.2/vibevm/vibespecs/protocols/contract-and-decision-maintenance.md)
owns same-change human guidance (CD-007). Keep the authored
[product manual](packages/codex-relay/skill/references/workflow.md) and its
examples aligned with affected native Task/Decision/CR/Outcome/continuation
contracts, including retained compatibility. [Developer navigation](docs/task-workflow.md)
points to these owners rather than carrying a second user workflow.

## Execution environment and shell routing

Use syntax native to the environment where the command actually executes. Prefer
the shortest qualified transport that preserves the required implementation
language and authority: native Windows PowerShell for Windows-local work;
`wsl.exe --distribution <distro> --exec` with the Linux executable and arguments
when Linux execution is needed from Windows; direct execution when already in
Debian/WSL/Linux; and a source-controlled `.sh` entrypoint when Bash-specific
behavior is the implementation boundary. Use native Linux paths inside Linux and
do not add an unnecessary WSL or shell hop.

Use PowerShell Core (`pwsh`) for PowerShell-oriented work on Windows or Linux
when Bash is not required. Prefer direct argument passing, structured tool
arguments, stdin, or a script file (`pwsh -File` / `bash <script>`) over nested
command strings. Do not carry non-trivial JSON, patches, Markdown or commands
through multiple shells for reinterpretation.

A transport choice does not replace a source-controlled protected entrypoint or
authorize another credential/security boundary. For material PowerShell-to-native
calls, propagate failure immediately before dependent work:
`$ErrorActionPreference = 'Stop'` alone does not establish native fail-fast
behavior; use supported native error propagation or inspect `$LASTEXITCODE`
immediately and throw/exit on unexpected nonzero results. Handle intentionally
expected nonzero results explicitly so a later successful command cannot hide
the material failure.

Runtime/filesystem boundary checks require the native Linux filesystem described
below. A Windows-mounted checkout is not evidence for those Linux
filesystem/security invariants.

## Local validation

Run from the repository root on a native Linux filesystem, including WSL.
Node's declared minimum is 22; the checked toolchain is Node 22.20.0,
Rust/Cargo 1.90.0, Python 3.11.2, Git 2.39.5 and OpenSSL 3.0.18 on Linux x86_64.
Other version combinations are not qualified by that evidence. Cargo uses the
locked dependencies; Node uses built-in modules, with no npm install step.
The scan-policy test also uses Python 3. Consumer JSON must have POSIX permissions
that are not group/world writable. Node tests use a private copy of the bundled
consumer fixture when no configuration path is supplied. A Windows-mounted
checkout is insufficient for the Linux filesystem/security tests; use a native
Linux checkout.

The positive App Server checkout preparation test requires a writable temporary
directory with trusted ancestors. Native Linux CI uses its ordinary temporary
directory. A shared checkout used as `TMPDIR` can lack that capability, in which
case the test reports a skip. The unprivileged publication, reconciliation and
unsafe-workspace rejection tests still run.

The deployment suites require pytest, PyYAML, Jinja2 and Ansible Core. Install
them into the Python environment used to run the test command. The public CI
versions are pytest 8.3.5, PyYAML 6.0.2, Jinja2 3.1.6 and Ansible Core 2.17.14.
Run the standard commands as an ordinary Linux user. On restricted workers
set `TMPDIR` to an allowed writable directory. The deployment entrypoint
creates private scratch with no inherited setgid and uses umask `022`.
Run native systemd verification with `systemd-analyze` and writable `/tmp`
for its offline manager scratch, including when `TMPDIR` points elsewhere.
When the sandbox mounts `/tmp` read-only, run the three offline cases with
the same candidate and ordinary UID on a native Linux executor with writable
`/tmp`.

```sh
npm test
npm run test:deployment
python3 scripts/test-deployment.py
cargo fmt --manifest-path reviewer/Cargo.toml --check
cargo test --manifest-path reviewer/Cargo.toml --locked
python3 scripts/qualify.py
python3 scripts/check-candidate.py
git diff --check
```

The deployment entrypoint executes both pytest trees by default and reports
skip reasons. In authorized Privileged TEST, one normal full invocation of each
suite must execute its complete inventory with zero skips. Test fixtures arrange
real unprivileged children and primary groups automatically for identity and
permission assertions; keep using the normal commands without choosing UIDs or
combining complementary runs. The full `--disposable` pytest run fails on skipped
collection, deselection, missing execution phases, skipped/xfail cases or any
failed phase, including when `--case-report` is omitted. Both npm commands retain
Node TAP and fail root qualification on skipped, todo, cancelled, failed or empty
inventories. Missing required capabilities must be fixed in disposable TEST.
Standard execution stays unprivileged; unavailable privileged capabilities may
skip with their actual reasons and do not prove privileged coverage.
Permission fixtures preserve the ordinary caller's actual GID, including zero.
Selecting a compatible primary group belongs to the group-sensitive launcher
fixture; an ordinary caller lacking that transition gets a reasoned skip.

Before a whole-tree run the deployment entrypoint checks the actual POSIX semaphore
operation Ansible needs in `/dev/shm` and the offline systemd prerequisites. It
also checks that installed recovery fixtures can reach `ansible-playbook` on
their fixed `/usr/local/bin:/usr/bin:/bin` path. Disposable TEST requires
`/usr/bin/ansible-playbook` for the installed root bridge. Expose the qualified
Ansible installation on the relevant fixed path in the test environment.
The Deployment Node command probes Bubblewrap and exercises the C compiler,
linker, `awk` and OpenSSL inside the native sandbox before starting the suite.
On Debian, install `build-essential` for the C toolchain. A failed prerequisite
check exits with status 2. A whole-suite result requires an executor with
those capabilities.
Reporting options passed after `--` keep the default pytest scope.
For collection or a focused run, pass pytest options after `--` and name the
trees, files or cases to run. Focused runs retain their own case requirements.

```sh
python3 scripts/test-deployment.py --case-report collection.json -- --collect-only
python3 scripts/test-deployment.py --case-report results.json -- -vv
python3 scripts/test-deployment.py -- deploy/tests/test_transport_causal_evidence.py
node --import ./consumer/test-support/consumer-env.mjs --test \
  --test-name-pattern='isolated namespace reconstructs' deploy/ansible/tests/codex-isolation-tools.test.mjs
python3 scripts/test-deployment.py -- \
  deploy/tests/test_app_server_service.py::test_rendered_native_daemon_proxy_units_are_accepted_by_systemd \
  deploy/ansible/tests/test_reinstall_timer_continuation.py::test_rendered_timer_has_independent_start_anchor_and_valid_fixed_unit
```

Treat every failure, setup error, unexpected pass or unqualified skip as
unresolved, including failures also seen on an earlier revision. Preserve
the test command's exit status when capturing logs. Record excluded coverage
by suite and capability for Standard checks. A full Privileged qualification
requires all cases to pass in that single invocation. See [disposable TEST qualification](deploy/README.md#qualification)
for root-owned filesystem, mount, Docker/systemd and installed-runtime work.

When a Task requires identical unit coverage on both App Server routes, run
the complete unit suite in each actual environment at the same candidate SHA
and reconcile their case inventories. Preserve pytest's `--case-report`
JSON, Node TAP and Cargo's locked test list and per-test output alongside the
revision, environment, commands and exit statuses. Use pytest collection on
each route even when preflight prevents execution. A selected case with no
execution phases is only a collection record. A local UID switch can exercise a
permission-dependent case. The Task still needs evidence from each App Server
route. Run integration and system cases in the environments that supply their
prerequisites.

Use the assertion and the exercised boundary to classify a case. A fixture
that calls real Ansible to compare deployment output still exercises Ansible
integration when its inventory, services and inputs are synthetic. A test of
routing logic can supply the caller identity at its lookup boundary and keep
the receipt and storage assertions intact. Tests that assert kernel access
denial, process identity or namespace setup need those actual OS effects.

The candidate scanner reads tracked working-tree files, so stage intended new
files before running it. It checks JSON syntax, local Markdown links and bounded
credential markers; it does not certify absence of private knowledge or secrets.
Qualification uses temporary fixtures/keys and loopback mock GitHub; Cargo can
download locked build dependencies. No model calls or live GitHub writes occur.

The [Public CI workflow](.github/workflows/relay-exact-head-validation.yml) runs the Node,
Cargo, qualification, candidate-scan and whitespace commands above for pull
requests targeting `main` and pushes to `main`. The complete deployment pytest
suite remains separate. The candidate job verifies the pinned VibeVM binary and governance/file-routing
probes, frozen product regeneration and focused regression suites. It also runs the root synthetic sandbox
cleanup and paired Project Root refresh qualification on its disposable hosted runner. Its stable
check name is `Candidate checks`. PR runs check out the exact PR head; push runs
check out the pushed commit. The whitespace step also checks the committed diff
against the PR base or the previous `main` head.

CI uses GitHub-hosted Ubuntu 24.04 with Node 22.20.0, Rust/Cargo 1.90.0 and
Python 3.11.16. Git and OpenSSL come from the runner image; the job records the
candidate SHA and resolved tool versions. Actions are pinned to full commit
SHAs, checkout credentials are not persisted, and workflow permissions are
limited to read-only repository contents. Public CI needs no configured secrets,
Relay installation or consumer state. Its candidate checks do not run the
consumer deployment. The Ubuntu compatibility runner uses its distribution's Bubblewrap package
and packaged AppArmor profile for the native App Server filesystem sandbox.
The `Codex CLI compatibility` job in the same exact-head
workflow runs the complete ordinary-UID `npm run test:deployment`, including
the real Bubblewrap C/awk/OpenSSL isolation case, on its prepared hosted runner.
This complements Standard App Server environments whose restricted filesystem
cannot execute that nested isolation probe; a partial local run is not equivalent.
The job also runs the credential-free probe of the exact official Codex release and
targeted workflow, launcher and diagnostic tests under an ordinary UID. The probe
mounts synthetic site policy and temporary storage in a private mount namespace.
Codex starts as the ordinary runner user and creates its native sandbox there. It uses
hosted disposable infrastructure and mock transport. A second probe on that
runner uses the Standard App Server install tasks and real systemd, then checks
the loaded service, native managed profile and matching command UID. Both use
the pinned official binary without consumer credentials or model calls. The
`Installed runtime proof` job runs
the installed-runtime script and its Node fixture for the exact candidate on
disposable GitHub-hosted infrastructure. The full deployment pytest suite
retains its separate qualification route and coverage requirements. See
[disposable TEST qualification](deploy/README.md#qualification).

The repository's separate [self-dogfood control workflows](docs/self-dogfood-workflows.md)
use an accepted installed Relay revision. Their presence does not qualify public
runner activation or permit candidate code on persistent privileged runners.

Historical SERIAL/pool recovery tests use committed exact-source
[fixtures](controller/test/fixtures/historical-runtime/README.md), verified against
their original Git commit/tree/blob identities before execution. Main-only and
shallow checkouts need no historical PR objects or test-time downloads.

For one focused suite, retain the test consumer preload:

```sh
node --import ./consumer/test-support/consumer-env.mjs --test controller/test/publication-recovery.test.mjs
node --import ./consumer/test-support/consumer-env.mjs --test consumer/test/security-contracts.test.mjs
```

| Change | Relevant contracts and checks |
| --- | --- |
| Routing, publication, recovery | `controller/README.md`, controller tests |
| Launcher/results/isolation | `runtime/README.md`, runtime and security-contract tests |
| Ansible recipes used by source-only upgrade | `deploy/tests/test_installed_state.py` and the reviewed recipe fingerprint in `deploy/installed_state.py` |
| Task/Decision/CR authority or validation policy | `contracts/README.md`, Node authority/CR tests, Reviewer tests and `scripts/qualify.py` |
| Reviewer config/transport/publication | `reviewer/README.md`, Cargo fmt/tests and qualification |
| Consumer config/examples/docs | `consumer/README.md`, portability tests, qualification, candidate scan |

Local contract qualification does not qualify installed sudoers, wrappers,
process containment, App permissions, workflow runner restrictions or mTLS
ingress. Those require a separately authorized consumer deployment validation.
