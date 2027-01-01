# Architecture

Relay's current execution route is [Native](codex/native-workflow.md). An
explicit owner assignment reaches a Codex App managed worktree. Task Coordinator
coordinates Developer and independent Reviewer; Developer publishes an exact
candidate using the Writer GitHub App, Reviewer publishes ordinary exact-head
review using the Reviewer App, and PM performs authorized guarded integration.
GitHub and the original private assignment retain the evidence. There is no
Controller execution state machine or replacement execution ledger.

The accepted [portable Skill](../packages/codex-relay/skill/SKILL.md) owns the
single Native workflow and six roles. [Local role guides](codex/role-cards.md) add
Relay-only authority and validation; package installation adopts no local policy.

## Components and responsibility

| Component | Owns | Boundary |
| --- | --- | --- |
| Owner and PM | Goal, attributable material choices, delegated work and guarded integration/completion | An Issue alone does not launch work; source acceptance grants no deployment |
| Task Coordinator | One explicit assignment, Developer/corrections and fresh independent review | Cannot select unrelated Tasks or override Reviewer judgment |
| Developer | Assigned source, useful commits, validation, CI and verified PR handoff | No self-approval or implicit merge/PROD authority |
| Independent Reviewer | Complete exact-result assessment, findings and ordinary GitHub verdict | Different assignment and judgment from implementation; credentials alone do not prove independence |
| Native Broker | Explicit per-App/per-repository short-lived GitHub access, revocation and protected key handling | Authentication does not grant Task, publication, verdict or integration authority |
| Standard App Server | Pinned Codex daemon, own account/home, private socket and managed permissions | Separate from owner-operated Privileged home/socket and policy |
| Privileged App Server proxy | Access to the approved existing owner daemon | Proxy maintenance does not own or replace the external daemon |
| General runners | Protected Deployment owner-maintenance transport | Exact workflow/ref restriction; consumer refresh is independent |
| Refresh-only runner/helper | Explicit per-repository paired-main refresh | Separate Unix identity/group; repository token and protected configuration bound operation only |
| Deployment and refresh | Exact source/config installation, maintenance/recovery and both Project Roots | No merge-triggered Apply or cross-project credential authority |

The [Native GitHub client](../deploy/native-github/README.md) explicitly selects
`writer` or `reviewer` and one authorized repository. The Apps remain separate.
The Broker is installed per namespace at the exact selected product revision,
with isolated socket/groups/state and a stable host dispatcher. Explicit
instance/default selection has no fallback. Known separate-Broker adoption
preserves exact legacy files, ownership and rollback identity until verified.
Stopping the Rust MCP listener neither removes the Reviewer App nor authorizes
revocation of still-used credentials.

## App Servers and worktrees

The managed Standard service runs pinned Codex directly. Privileged preparation
uses [the approved idle-thread procedure](codex/native-workflow.md#launch-on-privileged-test).
Its reusable connection implementation lives in `deploy/app-server-connection.mjs`,
outside retired Controller code. Validate exact server/home/project/thread and
workspace identity through supported Native operations; roles and settings do
not create work authority. Keep Project Root, App-managed worktree, Git admin
and common directory identities distinct. Preserve unrelated worktrees.

Maintenance must account for active Native assignments. Managed Standard thread,
pending-input and goal inspection is a point-in-time observation; it does not
establish Privileged inactivity or atomically exclude new work. Hold new affected
work and coordinate the independently operated daemon under its existing owner
boundary. Installed unit readiness is not execution admission.

## Maintenance, runners and refresh

[Deployment](../deploy/README.md) owns the public `deploy/relay-deploy.py`
interface and exact installed source verification. Consumers own configuration,
App references, target properties, workflow/ACL policy and protected actions.
Private Git configuration and public product source are selected independently;
source integration alone deploys neither. Keep configuration and credentials
outside model-writable workspaces. Reconcile interrupted operation evidence
before another cutover; do not claim readiness with an invented legacy response.

General runners provide owner lifecycle transport. Explicitly enabled consumer
refresh uses a separate owner-provisioned refresh-only runner, Unix identity and
narrow installed helper; see [configuration and ACL modes](../deploy/project-root-refresh.md).
Lifecycle Preflight/Apply do not depend on consumer workflow publication or
refresh readiness. New installation
and activation require no dedicated Production Runner. Legacy runner input and
manifests remain readable as migration/recovery evidence; source integration does
not retire an existing host runner or reduce a shared pool. The
[staged retirement runbook](dedicated-runner-retirement.md) separates consumer
migration, original-operation settlement, reversible stop and later removal.
Independent host administration remains available when no runner accepts work.

One [paired Project Root refresh](../deploy/app-server.md#project-root-refresh)
job updates Standard then Privileged through the separate protected helper and
ephemeral repository read token bound to the configured enabled repository. It uses per-root locks, isolated transport and
ordinary workflow recovery; it calls no Controller or Rust service. Verify both
roots and failed-job recovery. Updating consumer workflow/event permissions is a
separate owner-controlled transition; preserve shared services and other users.

## Retirement and evidence

[#414](https://github.com/jresearchsoftware/codex-relay/issues/414) removes old
execution, publication, machine authority and Reviewer MCP together. Historical
operations retain their exact frozen contract until settled; see [withdrawal
obligations](legacy-retirement.md). Old open PRs are not activity evidence.
Historical reports and releases remain immutable.

Qualify clean install, direct upgrade from the historical Apply 61.1 product plus
separate Broker, repeated Apply and interrupted upgrade/recovery in disposable
TEST. Test host effects and access boundaries separately from modeled fixtures.
Surviving CLI, services, Broker identities, runners and paired refresh require
their applicable evidence. [CONTRIBUTING](../CONTRIBUTING.md) owns source checks;
independent review and protected deployment remain distinct boundaries.
