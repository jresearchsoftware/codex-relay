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
[Contract/Decision Maintenance](vibevm/vibedeps/org.jresearch.ai.development-governance/13.0.0/vibevm/vibespecs/protocols/contract-and-decision-maintenance.md)
owns same-change human guidance (CD-007). Keep the authored
[product manual](packages/codex-relay/skill/references/workflow.md) and its
examples aligned with affected Native assignment, PR/review and maintenance
contracts, including historical withdrawal obligations. [Developer navigation](docs/task-workflow.md)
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

Use [validation scope and evidence](docs/validation.md) for affected coverage,
trusted exact-revision CI reuse and complementary capabilities. Developer owns
coverage and remediation; independent review may overlap CI, with final approval
held until all applicable proof and material warnings resolve.

Run from the repository root on a native Linux filesystem, including WSL.
Node's declared minimum is 22; the checked toolchain is Node 22.20.0,
Python 3.11.2, Git 2.39.5 and OpenSSL 3.0.18 on Linux x86_64.
Other version combinations are not qualified by that evidence. Node uses built-in modules, with no npm install step.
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
Group-sensitive fixtures arrange the identities needed by the surviving interface;
an ordinary caller lacking that transition gets a reasoned skip.

Before a whole-tree run the deployment entrypoint checks the actual POSIX semaphore
operation Ansible needs in `/dev/shm` and the offline systemd prerequisites. It
also checks that installed recovery fixtures can reach `ansible-playbook` on
their fixed `/usr/local/bin:/usr/bin:/bin` path. Disposable TEST requires
`/usr/bin/ansible-playbook` for the installed root bridge. Expose the qualified
Ansible installation on the relevant fixed path in the test environment.
The Deployment Node command requires Node 22 and runs the surviving Native
Broker and App Server connection suites. Real CLI installation, managed policy,
service, Unix identity and mount behavior have separate installed qualifiers;
Node fixtures do not establish those host effects. Debian `build-essential`
supplies the toolchain for tests that actually invoke compilation. Missing
prerequisites exit with status 2.
Reporting options passed after `--` keep the default pytest scope.
For collection or a focused run, pass pytest options after `--` and name the
trees, files or cases to run. Focused runs retain their own case requirements.

```sh
python3 scripts/test-deployment.py --case-report collection.json -- --collect-only
python3 scripts/test-deployment.py --case-report results.json -- -vv
python3 scripts/test-deployment.py -- deploy/tests/test_transport_causal_evidence.py
python3 scripts/test-deployment.py -- \
  deploy/tests/test_app_server_service.py::test_rendered_native_daemon_proxy_units_are_accepted_by_systemd \
  deploy/tests/test_app_server_service.py::test_rendered_native_daemon_proxy_units_are_accepted_by_systemd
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
JSON and Node TAP with per-test output alongside the
revision, environment, commands and exit statuses. Each executed pytest phase
records its duration in seconds, so fixture setup, test calls and teardown can
be profiled without another run. Reports also include elapsed pytest time,
inclusive fixture setup counts/time and direct subprocess launch counts by fixed
executable category. Nested fixture timings overlap; subprocess counts do not
measure descendant work or subprocess duration. Do not add these to phase totals.
`python3 scripts/deployment-profile.py results.json` produces a public-safe
summary without parameter IDs, skip/failure diagnostics, caller identity or
subprocess arguments. The ordinary CI log retains attributable skip reasons.
Use pytest collection on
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
Qualification uses temporary fixtures/keys and loopback mock GitHub. No model calls or live GitHub writes occur.

The [Public CI workflow](.github/workflows/relay-exact-head-validation.yml) runs
source, deployment, CLI, installed-runtime and publisher checks in parallel for
`main` and its PRs. Every main push retains full ordinary coverage. PRs use the
[explicit conservative rules](docs/validation.md#conservative-public-ci-rules)
for documentation, local roles and isolated Notification Dispatcher changes.
Known component/documentation combinations retain their complete check union.
All other inputs, incomplete comparisons and unsafe mixtures retain full ordinary
coverage, including changes to shared validation and selection itself.

Common checks retain Node, consumer, governance/boot, role/package delivery,
scanner diagnostics, candidate scanning and whitespace coverage. Narrow PRs keep
actual deployment-tree role, workflow and selector tests. Full scope retains both
pytest trees in two isolated ordinary entrypoint processes on the same hosted
runner, reconciled against a fresh collection inventory. Each process retains
its own scratch, Ansible temporary directories, cache and whole-tree preflight.
The paired Project Root refresh proof runs separately afterward. This arrangement
is specific to Standard CI: full disposable qualification still uses its single
normal `--disposable` invocation with the zero-skip guard.
Each job logs its selection and exclusions and verifies required step outcomes.
The stable `Candidate checks` aggregate requires every named job's success and
matching completed scope; missing, cancelled, failed or unexpectedly skipped
required work prevents a pass. Jobs check out the exact published PR head or
pushed commit. Whitespace also checks the committed diff against the PR base or
prior main head. Standard skip reasons remain attributable and do not replace
required full disposable qualification.

CI uses GitHub-hosted Ubuntu 24.04 with Node 22.20.0 and Python 3.11.16. It records
resolved tools and candidate SHA, uses commit-pinned Actions, does not persist
checkout credentials and grants read-only repository contents. No consumer
credentials, model calls, installed shared Relay state or deployment authority
are required. Rust/Cargo, Controller and Reviewer MCP checks have retired.

`Codex CLI compatibility` qualifies the official pinned package with temporary
storage, synthetic site policy and loopback external responses. It retains the
actual upstream CLI's filesystem prerequisites, including Ubuntu's Bubblewrap
AppArmor profile where necessary. It runs the surviving Native Node suites and
CLI contracts as an ordinary user. A second real-systemd probe prepares and
starts Standard through its owning install tasks, then verifies loaded policy,
separate identity and command execution. Neither deterministic response fixtures
nor an authenticated version check establish access to a paid model.

`Installed runtime proof` uses disposable Debian and private filesystem/PID/network
namespaces. Actual Ansible, identities, key/token access boundaries, protected
source verification, fixed smoke wrapper and deployment-record recovery execute
there. Its external CLI distribution and deterministic response are explicitly
modeled; service activation is covered separately. No persistent host accounts,
services, protected files or credentials change. Full Task qualification retains
its actual clean/direct/repeat/interrupted installation and surviving-interface
requirements. See [disposable TEST qualification](deploy/README.md#qualification).

The repository's separate [self-dogfood control workflows](docs/self-dogfood-workflows.md)
use an accepted installed Relay revision. Their presence does not qualify public
runner activation or permit candidate code on persistent privileged runners.

For focused runs, name the affected current suite and preserve the ordinary
consumer preload where required. Select tests by the exercised boundary:
Broker changes need its per-App/repository/revocation tests; App Server changes
need connection, managed-service and identity tests; deployment changes need
Python/Ansible integration and relevant installed effects. Guidance changes need
regeneration, provenance and local route/compatibility checks.

Controller/runtime/authority and Rust MCP suites retire with those functions;
their deletion supplies no evidence for surviving Native boundaries. Preserve
historical evidence and frozen releases. Check [transition obligations](docs/legacy-retirement.md)
for required installed-to-target qualification and keep actual effects distinct
from synthetic fixtures. Compare remaining inventory/timing with existing CI
without adding an arbitrary performance threshold.

Local checks do not qualify installed protected helpers, App permissions,
runner restrictions, shared ingress or live App Server access. Prove required
installed effects in separately authorized disposable TEST or the actual
owner-authorized target. Source acceptance does not grant deployment or PROD.
