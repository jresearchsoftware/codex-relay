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

Current Native operations need trusted owner lifecycle transport and paired
Project Root refresh. Controller routing and legacy publication recovery
workflows retire with their runtime. Before withdrawing an existing installation,
settle its [historical operations](legacy-retirement.md), coordinate consumer
migration and publish the complete reviewed projection/ACL transition. An old
open PR does not establish an active attempt.

One refresh job updates Standard then Privileged through the protected helper,
using primary transport and per-root locks. Verify both roots and recover a
failed job through the same supported workflow/maintenance path; do not replay
merge. Preserve existing ACLs until their old maintenance consumer is no longer
needed. Source acceptance does not change those shared permissions.

Public exact-head candidate CI remains on disposable GitHub-hosted runners and
uses read-only repository access. Do not run PR/fork source on a persistent
privileged runner. Installed App credentials, private configuration and deployment
remain outside candidate CI. Required checks and exact-result independent
review retain their normal acceptance role.
