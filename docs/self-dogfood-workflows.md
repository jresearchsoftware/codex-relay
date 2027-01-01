# Self-dogfood workflow ownership

This repository's `.github/workflows/` files are consumer-owned CI and accepted
installed projections. Managed product behavior originates in
`deploy/workflows/*.yml.in`; use the [public projection interface](../deploy/README.md#workflow-projection-and-pinned-runtime)
from an exact accepted product revision. Candidate product source does not
silently update an active consumer projection or its runner-group/event ACLs.

The [private Git-managed lifecycle](git-managed-installation.md) retains the
owner-controlled configuration/product selection and trusted Apply, diagnose
and supported recovery interface. A source/configuration merge does not
perform Apply. Never enable competing privileged lifecycle entrypoints.

Current Native operations retain trusted owner lifecycle transport. Automatic
Project Root refresh is a [separate per-repository opt-in](../deploy/project-root-refresh.md),
independent of lifecycle Preflight/Apply. Controller routing and legacy publication recovery
workflows retire with their runtime. Before withdrawing an existing installation,
settle its [historical operations](legacy-retirement.md), coordinate consumer
migration and publish the complete reviewed projection/ACL transition. An old
open PR does not establish an active attempt.

The new product route updates Standard then Privileged through the isolated
refresh-only identity/helper and per-root locks. Existing installed consumer
projections may still use the old General primary transport until their
separately owned adoption and original-operation/ACL transition are complete.
Source acceptance changes no installed projection. Verify both roots and recover a
failed job through the same supported workflow/maintenance path; do not replay
merge. Preserve existing ACLs until their old maintenance consumer is no longer
needed. Source acceptance does not change those shared permissions.

Public exact-head candidate CI remains on disposable GitHub-hosted runners and
uses read-only repository access. Do not run PR/fork source on a persistent
privileged runner. Installed App credentials, private configuration and deployment
remain outside candidate CI. Required checks and exact-result independent
review retain their normal acceptance role.
