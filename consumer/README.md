# Native installation configuration

One selected Relay installation serves explicitly configured repositories and
Native infrastructure. The [deployment interface](../deploy/README.md) owns the
public configuration, validation, protected installation and lifecycle contract.
Use its reviewed synthetic examples; sample IDs and paths grant no access.

Consumer-owned policy includes repository/base identities, expected GitHub App
actors and installation IDs, protected credential references, Codex version and
profile, Standard/Privileged targets, Project Root/worktree paths, runner capacity
and workflow restrictions. A consumer's role, language and review preferences
remain its own. Relay development defaults and candidate #413 guidance do not
silently replace them.

## Runtime boundaries

Both Writer and Reviewer GitHub Apps survive retirement of Controller and Rust
Reviewer MCP. [Native Broker](../deploy/native-github/README.md) configuration
explicitly enables the selected instance and authorized repositories, uses
separate protected App keys, and controls client groups, adoption, leases and
revocation. The Broker authenticates operations; it grants no Task, publication,
independence, verdict or merge authority. Preserve explicit selection and no
fallback across repositories or installation namespaces.

[Standard and Privileged App Server targets](../deploy/app-server.md) retain
separate homes, sockets, effective permissions and saved Project Roots. Managed
worktree identity is distinct from Project Root and Git common/admin identity.
Native maintenance must account for active assignments on both targets and
preserve unrelated worktrees. A managed Standard idle observation does not
establish owner Privileged inactivity.

General runners retain owner-maintenance transport. Automatic paired-root
refresh is a [separate per-repository opt-in](../deploy/project-root-refresh.md)
using a refresh-only identity/group/helper; missing opt-in or consumer workflow
affects only automatic refresh, independently of lifecycle Preflight/Apply. Production
Runner activation must prove the real surviving runner boundary independently
of retired Rust health. Capacity and performance work are deferred; removal of
execution routing alone does not resize registrations or desired pool capacity.

## Product transition

Current configuration and checks must not depend on Controller ready/admission,
legacy publication/Outcome machinery, machine authority/CR transport or Rust
Reviewer MCP. Do not synthesize their responses or introduce an execution ledger.
Existing installed state is not reinterpreted automatically. Identify exact
legacy attempts and unresolved operations and settle them under their frozen
contracts before shared withdrawal; [transition guidance](../docs/legacy-retirement.md)
keeps that boundary explicit. Old open PRs alone do not prove active execution.

Apply, workflow projection/ACL transition, consumer role migration under #367,
Broker adoption and live paired refresh qualification retain their separate
owner authority. Preserve shared TLS/nginx and other consumers; removing a
listener does not authorize removal of a shared certificate or key. Use existing
GitHub and protected deployment records rather than another registry.
