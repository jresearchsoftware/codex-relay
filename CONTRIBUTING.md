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

The deployment suite exercises real Ansible templates and projection boundaries.
Use private writable Ansible temporary directories and a test temporary directory
outside the candidate checkout. A restricted runner can use sibling directories
for an exact candidate checkout and its fixtures under the same allowed root.
Use the ordinary test umask `022` and a temporary root without inherited setgid
for the synthetic file-mode tests. Run native systemd verification on Linux with
`systemd-analyze` and its offline manager scratch under `/tmp`.

```sh
npm test
python3 -m pytest -q deploy/tests deploy/ansible/tests
cargo fmt --manifest-path reviewer/Cargo.toml --check
cargo test --manifest-path reviewer/Cargo.toml --locked
python3 scripts/qualify.py
python3 scripts/check-candidate.py
git diff --check
```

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
workflow runs the credential-free probe of the exact official Codex release and
targeted workflow, launcher and diagnostic tests under an ordinary UID. The probe
mounts synthetic site policy and temporary storage in a private mount namespace.
Codex starts as the ordinary runner user and creates its native sandbox there. It uses
hosted disposable infrastructure and mock transport. A second probe on that
runner uses the Standard App Server install tasks and real systemd, then checks
the loaded service, native managed profile and matching command UID. Both use
the pinned official binary without consumer credentials or model calls. The full
deployment suite and [disposable installed-runtime proof](deploy/README.md#qualification)
retain their separate validation scope and execution requirements.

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
| Task/Decision/CR authority or validation policy | `contracts/README.md`, Node authority/CR tests, Reviewer tests and `scripts/qualify.py` |
| Reviewer config/transport/publication | `reviewer/README.md`, Cargo fmt/tests and qualification |
| Consumer config/examples/docs | `consumer/README.md`, portability tests, qualification, candidate scan |

Local contract qualification does not qualify installed sudoers, wrappers,
process containment, App permissions, workflow runner restrictions or mTLS
ingress. Those require a separately authorized consumer deployment validation.
