# Codex Relay

Codex Relay supplies Native infrastructure for owner-authorized Codex work:
Standard and Privileged App Servers, a credential Broker for separate Writer
and Reviewer GitHub Apps, managed runners, worktrees, deployment maintenance
and paired Project Root refresh. GitHub Issues, PRs, checks and independent
reviews retain the durable work record.

For this repository, use the [Native workflow](docs/codex/native-workflow.md):
PM maintains current agreed Issue prose, Task Coordinator directs an explicit
assignment, Developer implements and publishes through the Writer App, and a
fresh independent Reviewer assesses the complete exact head through the
Reviewer App. PM performs authorized guarded integration and verifies completion.
The [role guides](docs/codex/role-cards.md) define those responsibilities.

The current product removes Controller execution, Step/admission machinery,
legacy Writer import/publication and Rust Reviewer MCP under [#414](https://github.com/jresearchsoftware/codex-relay/issues/414).
It provides no ready-label execution commands, machine authority/CR processing,
manual Outcome transport or legacy execution recovery endpoints. Existing
installations do not change merely because source changes. Identify and settle
unresolved historical operations before withdrawing their frozen runtime; see
[transition obligations](docs/legacy-retirement.md).

The independently installable [product Skill](packages/codex-relay/skill/SKILL.md)
supplies the accepted single Native workflow and six roles from increment B
#413. The [local binding](docs/codex/native-workflow.md) adds Relay authority and
protected-operation policy. External consumer migration under #367 remains
separately owned; source integration changes no other project's authority.

## Architecture and trust

```mermaid
flowchart LR
    O[Owner assignment] --> C[Native Codex App worktree]
    C --> W[Developer via Writer App]
    W --> P[Exact PR head and CI]
    P --> R[Independent Reviewer via Reviewer App]
    R --> M[Authorized PM integration]
    B[Native credential Broker] --> W
    B --> R
    M --> F[Paired Project Root refresh]
```

The Broker authenticates the explicit App and repository. It does not assign
work, establish independence, grant merge authority or create a new execution
ledger. App credentials remain on their protected host boundary. Shared services
and owner-operated Privileged daemons keep their separate ownership. Do not run
PR/fork code on a persistent privileged runner.

See [architecture](docs/architecture.md), the [Native GitHub contract](deploy/native-github/README.md),
[App Server setup](deploy/app-server.md) and [deployment interface](deploy/README.md).
A local check or source acceptance does not prove installation, live access,
workflow/ACL transition, consumer adoption, release or PROD readiness.

## Develop and validate

Use Node.js 22 or newer, Python 3 and Git on Linux for runtime/filesystem
boundaries. Node components use built-in modules. The deployment suites also
need their documented Python/system prerequisites. The Rust service and its
Cargo build are retired.

```sh
npm test
npm run test:deployment
python3 scripts/test-deployment.py
python3 scripts/qualify.py
python3 scripts/check-candidate.py
git diff --check
```

[CONTRIBUTING](CONTRIBUTING.md) owns the complete validation and capability
requirements. Ordinary human contributors need no installed Relay, Apps, Task
admission or Codex account to propose a change. Use synthetic fixtures and the
[security reporting policy](SECURITY.md). Codex Relay is [MIT licensed](LICENSE).

## Repository map

| Path | Responsibility |
| --- | --- |
| `deploy/` | Installation, Native Broker, App Servers, managed runners, maintenance and paired refresh |
| `consumer/` | Validated installation configuration and synthetic portability fixtures |
| `packages/codex-relay/skill/` | Authored product guidance |
| `docs/codex/` | Relay-local Native workflow and roles |
| `scripts/` | Candidate, deployment and guidance qualification |
| `.github/workflows/` | Consumer-owned CI and accepted installed projections |

Edit managed workflow behavior in `deploy/workflows/*.yml.in`, then project it
from an exact accepted product revision. Publication to a consumer follows that
consumer's ordinary review and deployment authority. Historical reports under
`docs/audits`, `docs/evidence` and `docs/qualification` retain their original scope;
prior product releases and accepted Git history remain immutable.
