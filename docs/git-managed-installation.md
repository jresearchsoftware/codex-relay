# Git-managed installation and Apply

The public entrypoint remains `python3 deploy/relay-deploy.py --phase install`.
Use an exact accepted product checkout, explicit owner configuration and the
[deployment interface](../deploy/README.md). Internal Ansible playbooks and raw
protected-state edits are not consumer APIs.

```sh
python3 deploy/relay-deploy.py --phase install \
  --resolved-revision <exact-product-SHA> \
  --config /path/to/owner/relay.json \
  --consumer-root /path/to/consumer
```

This selects no new privilege. Consumer-owned credentials/external access and
actual protected effects require their existing authority. Source acceptance
and configuration merge deploy neither. Disposable TEST may qualify a candidate
within its separately established authority.

## Private owner lifecycle

For this owner's self-dogfood installation, reviewed private Git supplies desired
configuration and an owner-triggered lifecycle workflow. Product source is
selected independently from accepted public source; the workflow dispatch SHA
binds reviewed configuration. The protected owner helper validates repository,
owner, run/head and workflow provenance before using bytes. Its ephemeral
repository read token is passed over the supported bounded transport, not argv
or candidate environment. Public product acquisition is anonymous; separate
consumer reads use their scoped existing App identity. Keys stay protected.

Freeze the product/config pair and source evidence for the operation. Installed
snapshots attest what happened; they do not choose desired configuration.
Unchanged-pair verification reuses adequate existing evidence and preserves
historical install identity rather than restarting healthy services solely for
a new workflow run. Ordinary owner-file/checkout consumers retain their own
supported configuration; the private repository is not a universal prerequisite.

## Preparation before cutover

Under the existing host/pool/install locks, inspect exact current resources,
source/configuration, services, accounts, Broker ownership and credentials,
runner transport, active Native work and unresolved operations. Prepare the real
selected artifacts before switching live pointers. Preserve registered runners,
other consumers, shared TLS/nginx and the external owner Privileged daemon.
A missing `current` pointer is not proof of a fresh host when namespace services
or historical protected operation state remain.

Native work is not accounted for by a historical Controller drain. Hold new
affected work, inspect Standard through its supported App Server interface, and
account separately for the owner-operated Privileged target. A point-in-time
idle observation does not atomically exclude new work. Protect the transport
carrying maintenance. Readiness is an actual installed identity/service/runner
observation, never a fake admission response or new execution ledger.

Controller, legacy Writer and Rust Reviewer MCP artifacts/checks retire together.
Both Apps and the Native Broker survive. Adopt a recognized separate Broker
through the selected target's supported exact-identity path, retaining old files,
ownership, pending/revocation state and rollback evidence until verified. Removing
a listener grants no authority to revoke still-used App keys or delete shared
TLS material. [Withdrawal obligations](legacy-retirement.md) gate removal of an
existing shared runtime serving unresolved old work.

## Recovery and final verification

If installation is interrupted, reconcile the original operation, exact source/
configuration and actual effects before another mutation. Use the supported
owner lifecycle/install recovery interface with its retained operation evidence;
do not clear protected history, synthesize readiness, reset an old execution or
blindly repeat ambiguous publication. A corrected accepted source may repair a
safe in-scope defect through that interface without inventing a new execution
ledger. An unresolved original operation or active Native assignment blocks the
affected withdrawal, while independent authorized work may continue.

Verify the actual selected source closure and loaded surviving services,
Standard and Privileged access, CLI smoke, Native Broker identities/revocation,
General readiness and original-operation service intent as applicable. New
installations require no Production Runner; use the [staged retirement
runbook](dedicated-runner-retirement.md) for existing resources. Preserve real
runner capacity and registrations until their separately authorized transition. No Rust health or deleted Controller import
may stand in for these observations. Verify paired Project Root refresh and its
failed-job recovery through the existing protected helper and workflow.

Projection publishing and exact runner-group/event ACL transition remain
consumer-owned actions. Coordinate them after target support is present and
before retiring old maintenance eligibility. Source installation, workflow
publication, consumer migration, access changes and PROD cutover are distinct.

D+E qualification uses clean install, direct upgrade from historical Apply 61.1
product plus separate Broker, repeated Apply and interruption/recovery in owned
disposable TEST. Report exercised versus simulated effects and concrete missing
proof. An intermediate upgrade requires demonstrated need. F retains performance
and runner resizing. Historical procedures and original recovery identities
remain in [the accepted pre-retirement source](https://github.com/jresearchsoftware/codex-relay/blob/c7460990234cd046b95fe33218a1c0fcc4d83c17/docs/git-managed-installation.md),
not as active current endpoints.
