# Native infrastructure integration reference

Use this reference with the [architecture](architecture.md), [deployment interface](../deploy/README.md),
[App Server guide](../deploy/app-server.md) and [Native GitHub contract](../deploy/native-github/README.md)
from the same selected exact product revision. Synthetic configuration is not
authority to access an installed host.

## Processes and identities

| Surface | Owning interface and boundary |
| --- | --- |
| Standard App Server | Pinned Codex service under its managed account/home and private control socket |
| Privileged App Server | Existing owner daemon and selected private proxy; independent home and permissions |
| Idle-thread preparation and maintenance | `scripts/native-privileged-test.mjs` and `deploy/app-server-connection.mjs`; supported App Server RPC with exact identity |
| Native GitHub operations | Installed `relay-native-github writer <owner/repo> ...` or `reviewer`; explicit App/repository selection through Broker |
| Installation and maintenance | `python3 deploy/relay-deploy.py`; exact accepted product/config pair, protected locks and bounded receipts |
| Owner lifecycle | `deploy/owner_lifecycle.py` through the configured trusted owner interface; no candidate-controlled protected code |
| Paired Project Root refresh | Explicit enabled repository through the separate refresh-only UID/group and protected helper; Standard then Privileged, per-root locks; [installation and ACL modes](../deploy/project-root-refresh.md) |
| General runners | Protected Deployment lifecycle workflow/ref and existing pool identity; consumer refresh is independent |
| Retained Production runners | Original frozen installation/recovery obligations until separately authorized withdrawal |

No routing Controller, worker import, legacy Writer helper, manual Outcome
socket, machine authority publisher or Rust Reviewer MCP listener remains in
the current ABI. Both App identities, their protected key references and the
Broker's adoption/revocation behavior remain. Old interfaces are available only
in their [frozen source](legacy-retirement.md), for unresolved historical obligations
before withdrawal rather than fresh execution.

## Credential and publication boundaries

The Broker owns short-lived credential leases and revocation. Explicit instance
selection and repository allowlists prevent implicit cross-installation or
cross-repository fallback. Writer and Reviewer use separate App credentials.
Authorized callers selecting either App does not establish assignment authority
or substantive independence. Keep keys, token files and private diagnostics out
of checkouts, argv, public records and model output. Use the supported installed
client; do not read protected configuration or keys to work around access denial.

Developer publishes normal non-force Git commits and a Draft PR after scanning
every introduced path/mode/blob. Verify expected Writer actor, repository/base,
branch and exact head. A durable completed PR handoff precedes Ready readback.
Reviewer independently inspects the full diff and primary evidence, publishes a
review bound to full `commit_id`, and verifies expected Reviewer actor, review
ID/state/commit and current head. A review does not grant merge or deployment.

## Public dogfood trust

Public PR CI runs on disposable GitHub-hosted infrastructure. Never run PR or
fork source on persistent privileged runners. Trusted maintenance workflows use
reviewed owner/default-branch code and the selected installed source. Keep
candidate validation separate from protected Apply, keys and runner access.
Workflow projection originates in `deploy/workflows/*.yml.in`; consuming a
projection requires its own normal review and exact workflow/event ACL transition.

## Installation and recovery

Installed source verification must check the actual surviving runtime closure.
Do not retain deleted-file checks or return fake Controller admission/readiness
to satisfy old callers. Maintenance accounts for direct Native work and the
separate owner Privileged daemon. General pool/Production activation, CLI smoke,
shared TLS/nginx use and paired refresh are verified through their real surviving
interfaces. Preserve shared services and unresolved operation evidence.

Source acceptance, installation, workflow publication, access changes, consumer
migration and live qualification are distinct. See [Git-managed installation](git-managed-installation.md)
and [withdrawal obligations](legacy-retirement.md). Runtime retirement does not
claim an installed upgrade or authorize PROD, release or shared access changes.
