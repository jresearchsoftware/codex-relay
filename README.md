# Codex Relay

For **development of this repository**, new owner-assigned work follows the
[local Native workflow](docs/codex/native-workflow.md): current Issue prose,
direct Codex App execution, independent exact-head review and authorized PM
integration/completion. Existing Controller assignments and installed consumers
retain their original contracts. The product/runtime description below does
not change those installations or authorize their removal.

Codex Relay coordinates owner-authorized Codex work and independent review
through GitHub Issues and pull requests. It turns an admitted task or native
Change Request into an isolated implementation run, preserves useful commits,
and returns an exact result for independent review and authorized completion.

It addresses the handoff between coding agents, reviewers and repository
owners: what may run, which commit was reviewed, what work survived a failure,
and whether publication actually happened. GitHub is the durable authority;
Relay supplies execution and publication mechanics.

For practical human examples and an independently installable native Codex
Skill, start with the [product user manual](packages/codex-relay/skill/SKILL.md).
Its [standalone and VibeVM delivery forms](packages/codex-relay/skill/references/installation.md)
share one source; ordinary use reads committed files offline.

It is for a **single human owner of a GitHub repository** who wants explicitly
launched Codex implementation, an external ChatGPT review conversation, and an
owner-governed merge decision. The owner chooses scope and launches work; the Codex
worker implements it; the Writer GitHub App publishes validated commits.
The external reviewer reads the diff and authors findings. The Rust **Reviewer
publication service** validates and publishes the supplied verdict or Change
Request; it does not perform substantive review or start a review model.

Here, independent review means a separate review session, identity and
credentials from the implementation worker/Writer, bound to an exact commit.
It does not mean a different vendor or an automatically provided human review.
Current Reviewer ingress authenticates the **OpenAI connector mTLS identity**;
arbitrary MCP clients are not supported.

```mermaid
flowchart LR
    A[Owner charter and trusted Request or PR Change Request] --> B[Trusted routing and Writer admission]
    B --> C[Isolated Codex worker]
    C --> D[Writer validates and publishes commits]
    D --> R[External ChatGPT review and caller]
    R --> E[Rust Reviewer validates and publishes verdict]
    D --> V[Consumer exact-head validation]
    E --> F[Authorized owner continuation]
    V --> F
    E --> G[Change Request]
    G --> A
```

A worker can diagnose, correct and validate repeatedly within one admitted
goal while each next action is justified by evidence. Unknown execution state,
ambiguous external mutation, missing authority or repetition without new
evidence stops the run. This is [progress-bounded execution](docs/execution-policy.md);
it does not enable automatic blind retries or nested workers.

## Status and scope

This is a pre-release product candidate with **no public release yet**. The repository contains the routing
controller, governed Codex runtime, trusted Writer publication code and Rust
Reviewer MCP service and the Relay-owned deployment implementation. Product
tests qualify local contracts; each installed consumer still needs independent
qualification of its configuration, Apps, workflows, ingress and runtime.

The automatic path supports same-repository PRs and explicit consumer
configuration. Fork code must never run on a persistent privileged consumer
runner. Ordinary public PR checks belong on GitHub-hosted runners; any future
dogfood installation needs a separately isolated, owner-controlled trusted
default-branch path. See the [public dogfood trust contract](docs/integration-reference.md#public-dogfood-trust).

Relay is not a replacement for Codex or CI, a hosted service, a deployment
framework, a model selector, a retry scheduler, or multi-owner/fork automation.

To install a consumer, supply a supported Linux target, trusted GitHub
routing/validation workflows, separate Writer and Reviewer Apps with their
owner-provisioned private keys, DNS and a supported ingress topology, plus
ChatGPT custom-connector access. Relay installs its users, fixed sudo wrappers,
runtime and services. Its [first-install bootstrap contract](deploy/README.md#first-install-bootstrap-and-reusable-state)
distinguishes reusable protected state, product-managed bootstrap such as the
OpenAI client CA and TLS issuance, and true external prerequisites.

The public deployment entrypoint exposes protected TLS source reuse, pinned
OpenAI client CA preparation, explicit shared-ingress HTTP-01 bootstrap and
Reviewer-only credential staging. Each mutation has a separate authorization
flag and requires the exact installed revision. See the deployment contract for
the supported topology and remaining live qualification requirements; private
backend invocation and arbitrary secret-path discovery are not consumer APIs.

Codex Relay is licensed under the [MIT License](LICENSE).

## Try the local qualification

Use a Linux development environment with Node.js 22 or newer, Python 3, Git,
OpenSSL, and a Rust toolchain supporting the locked dependencies. See
[tested versions](CONTRIBUTING.md#local-validation). The Node
components use built-in modules and need no npm dependency installation.
Use a native Linux filesystem (including inside WSL): consumer configuration
must have real POSIX permissions and must not be group/world-writable.
From the repository root:

```sh
npm test
cargo fmt --manifest-path reviewer/Cargo.toml --check
cargo test --manifest-path reviewer/Cargo.toml --locked
python3 scripts/qualify.py
```

Qualification uses generated temporary certificates, loopback mock GitHub,
temporary Git repositories and three synthetic consumers, including an inventory
API with its own Python/type/API validation names. It does not call
Codex or publish to GitHub. Cargo may download locked dependencies on the
first build. See [CONTRIBUTING](CONTRIBUTING.md) for ordinary human changes and
the complete local checks; no installed consumer, Apps or Codex account is
needed to contribute. [SECURITY](SECURITY.md) explains reporting boundaries.

## Integrate a consumer

1. Read the [architecture and trust boundaries](docs/architecture.md).
2. Start with the [consumer contract](consumer/README.md) and
   [synthetic configuration examples](examples/README.md). Select an accepted channel or explicit
   Relay revision and resolve the model/effort in consumer task authority.
3. Deploy the selected product using the
   [deployment interface](deploy/README.md), then follow the
   [integration/ABI reference](docs/integration-reference.md).
   Supply consumer configuration, trusted workflows, target properties and separate
   Writer/Reviewer App references. Relay installs the isolated runtime, fixed
   wrappers and services. Qualify the installed system before enabling launch commands.
4. Follow the [product user manual](packages/codex-relay/skill/references/workflow.md)
   for the current charter → trusted Decisions → Writer admission → Outcome →
   independent review → authorized continuation path, explicitly authorized
   standalone source PRs, remediation and retained-attempt compatibility.
   The [authority](contracts/README.md), [routing](controller/README.md) and
   [Reviewer](reviewer/README.md) contracts retain the detailed rules.

Local contract qualification exercises product code against controlled fixtures.
Deployment validation must separately prove installed identity, isolation,
credentials, workflow restrictions and ingress. Neither a local PASS nor a
published verdict grants merge, release or production authority.

## Repository map

| Path | Responsibility |
| --- | --- |
| `controller/` | Owner launch routing, attempt journal, trusted Git import, Writer admission/publication/recovery |
| `runtime/` | Governed Codex execution, Issue parsing and semantic worker results |
| `contracts/` | Typed Task/Decision/CR authority, legacy CR compatibility, governed post-review continuation and secret scan |
| `consumer/` | Explicit validated consumer configuration and portability fixtures |
| `reviewer/` | Rust MCP service, exact-head review/check publication and durable deduplication |
| `scripts/` | Credential-free local qualification and candidate checks |
| `deploy/` | Product deployment, revision reporting and internal replaceable backend |
| `examples/` | Plain synthetic configuration and secondary rendering examples |
| `.github/ISSUE_TEMPLATE/` | Human bug/question paths and owner Codex task baseline |

The [VibeVM governance distribution design](docs/vibevm-governance-design.md)
maps candidate shared context and specialist guidance while preserving Relay's
product contracts. Relay's [bounded native routing](docs/vibevm.md) uses generated
agent redirects and two short authored boot files, with no package dependencies
or VibeVM executable requirement for ordinary execution.
Package adoption remains a separately authorized experiment.

The Node directories form one qualified product tree, not independently
published npm packages. `contracts/` owns the shared authority protocols. The
legacy CR2 JSON definition stays in `reviewer/src/` for Rust inclusion; the
schema-v3 definition is in `contracts/src/`. Rust and Node use the same
respective definitions. Cross-directory imports are intentional; ship and
qualify the whole tree.
