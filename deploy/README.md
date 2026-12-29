# Native Relay infrastructure

Relay installs Codex CLI, the independent Writer and Reviewer GitHub Apps through
the Native Broker, optional Standard App Server and owner App Server proxy,
Production Runner, and the configured shared General Runner pool. New work uses
Native conversations, independent source review and Git worktrees. This major
version withdraws Controller execution and the Rust Reviewer MCP service.
[Withdrawal and rollout obligations](../docs/legacy-retirement.md) apply before
removing an existing installation's legacy endpoints.

## Installation and maintenance

Use a clean checkout of the exact reviewed product commit and an owner-held
configuration matching [example.json](example.json). The target is Debian 12.
The local transport requires root; SSH retains the configured owner identity and
host fingerprint checks. Python 3.11, Ansible, Node 22 and Git are installer
prerequisites. Target package acquisition verifies signed Debian metadata and
package hashes before changing running services. The installer uses the pinned
official Codex standalone distribution and the Actions Runner distribution.
Rust and Cargo are absent from the Native installation and checks.

```sh
python3 deploy/relay-deploy.py --config /owner/relay.json --phase validate
python3 deploy/relay-deploy.py --config /owner/relay.json --phase install
python3 deploy/relay-deploy.py --config /owner/relay.json --phase inventory
python3 deploy/relay-deploy.py --config /owner/relay.json --phase post-check
```

`install` converges a fresh or existing installation to the selected source and
configuration. `apply` converges the same installed product revision; use
`upgrade --authorize-upgrade` or `install` to change it. `bootstrap
--authorize-bootstrap` uses the same Native installation composition. Set
`--connection local` for an explicitly authorized local target. Installation
source selection and target authority remain separate: cloning or generating a
candidate does not authorize applying it to a shared installation.

The existing host deployment lock and physical pool lock serialize mutations.
The installer stages the complete protected Git tree, qualifies the actual
runner-group policy, inspects owning App Servers for active threads, queued
inputs and running goals, then records original service intent and drains the
physical pool. It preserves registrations, capacity and running owner transport.
The final readback checks exact source identity, actual official CLI package,
Broker installation and live managed App Server inputs when active before
restoring runner eligibility. No synthetic admission or Task execution record is
created. An inactive prepared Standard service stays inactive until its owner's
independent authentication and activation.

Fresh default installations use `relay-runner.service`; additional Native
namespaces use `<namespace>-runner.service`. An upgrade selects the original
Production unit from the protected installed configuration or Native manifest,
including the historical instance-qualified default. It preserves that identity.
Pool membership remains independent
of the consumer namespace. Required runner sizing and performance changes are
outside this withdrawal.

## Recovery and original operations

An interrupted mutation retains `/var/lib/<namespace>-production-operation.json`
with its original UUID, target product SHA, configuration SHA256, previous
revision, configuration and service activity. Recovery cannot replace these with
a new desired pair or a new operation. Inspect the original protected deployment
log and record before choosing recovery. Unknown or historical records are
preserved and block a new Native operation; settle them through their original
accepted release and authority.

```sh
python3 deploy/relay-deploy.py --config /owner/original-relay.json --phase install \
  --authorize-install-recovery --install-recovery-operation ORIGINAL_UUID \
  --install-recovery-target ORIGINAL_FULL_PRODUCT_SHA
```

Use the exact original product source and raw desired configuration. Recovery
repeats source staging, package and pool qualification and the interrupted
composition, preserving original service intent. The record is removed only
after the complete installation and surviving runtime are verified. A failed
backend or unknown transport result never means that its target effects were
rolled back. Protected logs retain bounded original causal details; public
output contains fixed failure predicates and safe evidence references.
The fixed owner helper selects the protected staged Native recovery code even
when `current` still points to the original product, retaining a separate
original-installed-source binding for Git and non-Git recovery. Fresh owner,
configuration and workflow authority are checked independently of the frozen
operation. Advancing product `main` under unchanged main-selector intent keeps
the original target and pair; changed configuration or protected evidence stops
that continuation.
The fixed owner lifecycle stores its Native logs in the separate root-only
`/var/lib/<namespace>/owner-lifecycle-logs` directory within the protected
installation state. This avoids other namespaces' log roots. The historical service-owned
`/var/log/<namespace>` is retained during staging and becomes root-only after
the original runtime is contained; its existing log files are preserved.

## Direct historical upgrade

The supported direct baseline is Apply 61.1 product
`e75fe9a1bee20cdac82d573949ad0d89afbb4c42`, with its separate Native Broker.
No intermediate product release is required by this composition. For Git-driven
maintenance, refresh the fixed owner lifecycle helper from the newly accepted
Native source **before** dispatching the migration:

```sh
python3 deploy/relay-deploy.py --config /owner/relay.json --connection local \
  --phase owner-lifecycle-bootstrap --authorize-owner-lifecycle-bootstrap
```

This supported bootstrap preserves the original installed-source binding while
selecting the accepted Native lifecycle for Git Apply/recover. Already-running
historical Apply callers must settle before endpoint withdrawal. The new
installer uses the original protected release only to inspect and drain its
actual outstanding obligations and Reviewer requests; it does not offer fresh
legacy execution. An old open PR alone is not an active attempt.

The old full release tree, deployment snapshot, credentials and historical
operation/publication evidence remain available for identified settlement. The
root-only `/var/lib/<namespace>/retired-runtime/<original-product-SHA>` archive
preserves the original settings and unit bytes with their hashes and metadata.
The original SQLite database, WAL and credential paths remain in place.

Original Reviewer pause and `wait --scope all` contain in-process requests; they
do not prove that every external publication completed. Original successful
publications may retain `RESERVED` database rows, so those rows alone do not hold
an otherwise idle migration. Reconcile known unfinished assignments or uncertain
caller results under their original source, payloads and receipts. Keep their
actual recovery capability or hold endpoint withdrawal until they settle.
For an original SERIAL compatibility receipt, the frozen parser retains its
canonical configuration, adjacent receipts, source seals and original/pool
stores. A child-private read-only view supplies the exact original consumer
bytes at the canonical path; the parent configuration and original operation
stay unchanged. The original parser still rejects foreign or changed evidence.
If that protected context or the existing mount capability cannot be proved,
only the affected installation stops before withdrawal for original settlement.
Receipt history alone is not evidence that an operation remains unfinished.
Namespaced legacy units and helpers are withdrawn after drain and Native proof.
Only a source-matching Relay nginx fragment is removed, followed by real nginx
validation and reload; on failure its bytes are restored. Shared nginx/Docker,
foreign fragments, TLS certificates and other installations remain owned by
their existing operators. Native does not provision an MCP ingress.

## Apps, CLI and access

Writer and Reviewer remain separate GitHub Apps and credential boundaries.
Writer paths are fixed to `/etc/<namespace>/writer-credentials/github-app.env`
and `github-app-private-key.pem`. Reviewer credentials keep their separate
non-login identity. Explicit configuration may provision keys from existing
owner-held files; values are never workflow inputs or publication evidence.
Broker installation, per-user access, adoption, revocation and cleanup follow
[the Native Broker contract](native-github/README.md).

The fixed root-only `/opt/<namespace>/relay-native-maintenance verify` reads
actual source/package/Broker/service evidence; `idle` reads actual owning App
Server activity. These are maintenance observations, not work admission.
`/opt/<namespace>/relay-codex-smoke --check-runtime` verifies the installed CLI;
`--owner-smoke` runs one fixed prompt with the separate CLI identity and its
existing protected access token. It accepts a successful CLI turn containing
only the fixed expected message, retaining no Task/Outcome transport.

Production Runner registration and activation remain explicit owner actions:

```sh
python3 deploy/relay-deploy.py --config /owner/relay.json --phase runner-register \
  --authorize-runner-register
python3 deploy/relay-deploy.py --config /owner/relay.json --phase runner-enable \
  --authorize-runner-enable
```

For Git-selected input, invoke these commands from its reviewed private Git
checkout or supply its already attested `--git-config-receipt`. The owner
workflow supplies that receipt automatically.

Supply the temporary registration token through hidden terminal input or stdin.
The fixed helper verifies existing registration as the Runner identity before
requesting a fresh token. Activation verifies the actual registration and Native
runtime, then starts the real Production Runner unit. General members use the
existing physical pool reconciler, group policy and independent registration
credentials. Paired Project Root refresh retains the owning Standard and
Privileged servers' separate paths and recovery through the protected owner
helper. App Server connection code lives in [app-server-connection.mjs](app-server-connection.mjs).

## Workflow projection and pinned runtime

Projection produces reviewable workflow changes from one exact clean product
source and frozen raw configuration. It does not publish workflows, edit runner
ACLs or install the product.

```sh
python3 deploy/relay-deploy.py --config /owner/relay.json --phase workflow-project \
  --authorize-workflow-projection --consumer-root /work/consumer
python3 deploy/relay-deploy.py --config /owner/relay.json --phase workflow-verify \
  --consumer-root /work/consumer
python3 deploy/relay-deploy.py --config /owner/relay.json --phase workflow-deployment-project \
  --authorize-workflow-projection --projection-output /work/deployment-review
```

The JSON receipt binds repository, product SHA, raw configuration SHA256 and,
for consumers, their starting Git head. Existing managed bytes must match their
manifest before projection. Native workflows expose Apply, recover and diagnose;
paired refresh has its dedicated push workflow. Retired routing/recovery files
are removed only after verifying their previously managed bytes. Publish and
review that migration and reconcile selected-workflow ACLs before withdrawing
shared legacy services. Preserve other consumers until their own transition.

The fixed owner helper accepts `git:apply:<installed>:<config>:<run>` and the
corresponding `git:recover` using a transient authorized workflow token on stdin.
The non-Git installed interface accepts `apply:<installed>:<consumer-head>` and
`recover:<installed>:<consumer-head>`. `diagnose:<installed>` returns bounded
Native installation identity. The old stop/resume commands controlled Controller
admission and are withdrawn; they did not pause Native assignments.

## Qualification

Follow [CONTRIBUTING](../CONTRIBUTING.md#local-validation) for the full candidate
checks. `scripts/test-deployment.py` runs every surviving deployment test under
an ordinary UID. On an owned disposable Linux TEST, run it with `--disposable
--case-report /private/cases.json`; the complete invocation requires all
collected cases to run and pass. It requires executable private `/run` scratch,
namespace support and signed APT fixture tools. Docker is needed by the
separate container-based installed qualifiers, which require an explicitly
owned disposable container. Docker and Reviewer ELF/Cargo inputs are not
prerequisites of the surviving pytest inventory.

The exact candidate must additionally exercise fresh install, direct historical
upgrade plus separate Broker, repeated Apply and interrupted original-operation
recovery. Capture image/container/source/config identities, service and source
readbacks and cleanup. Official CLI/App Server protocol checks and installed
Unix boundaries remain required. External GitHub permission/registration or
model providers may use explicitly identified isolated fixtures; distinguish
those modeled responses and distributions from real Ansible, systemd,
filesystem, CLI and App Server effects. A component fixture does not establish a
live organization's App permissions or a production rollout. Compare the
surviving test inventory and timing with the accepted CI baseline without an
arbitrary performance target. Source approval, deployment, workflow/ACL rollout
and old-obligation settlement remain separate obligations.
