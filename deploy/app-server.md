# Dedicated persistent Codex App Server on Debian

This optional setup adds one long-running native Codex App Server for Relay
App Server Tasks alongside the owner's personal server. It reuses the installed
pinned Codex distribution and an installation-specific non-root system identity. The
personal server, its authentication and CLI worker launcher are separate.
The dedicated UID and a runner-owned traversal boundary prevent legacy CLI
Full Access workers from reading this server's authentication or checkouts.
Several repository target entries may select this same control endpoint.

Add `"appServer": true` under `environment` in the reviewed deployment JSON.
For a synthetic `example-relay` namespace, select these existing consumer fields:

```json
"repositoryAppServerTargets": {
  "example-org/sample-project": {
    "socketPath": "/run/example-relay-app-server/control.sock",
    "workspaceRoot": "/var/lib/example-relay/app-server-work/checkouts/sample-project",
    "projectRoot": "/srv/projects/sample-project"
  }
}
```

Use the normal [installation interface](README.md#inputs-and-invocation) with the
accepted product revision and reviewed configuration. `appServer` is optional:
omitting it or setting it to `false` leaves existing servers alone. It does not
uninstall an earlier configured server or change external target bindings.

The opt-in installation prepares these installation-owned resources:

| Resource | Purpose |
| --- | --- |
| `<namespace>-app-server.service` | Persistent native `codex app-server --listen unix:// --remote-control` under a dedicated namespaced non-root identity |
| `/var/lib/<namespace>/app-server/home` | Separate process HOME, mode `0700` |
| `/var/lib/<namespace>/app-server/codex-home` | Independent installation identity, configuration, state and device login, mode `0700` |
| `/var/lib/<namespace>/app-server-work` | Runner-owned traversal boundary, dedicated service primary group, mode `0750` |
| `/var/lib/<namespace>/app-server-work/checkouts` | Runner-owned checkout parent, existing shared work group, mode `2750` |
| `<namespace>-app-server-control.socket` and `.service` | Root-owned `0660` control listener for the General Runner group and standard `systemd-socket-proxyd` forwarding |
| `/etc/tmpfiles.d/<namespace>-app-server.conf` | Root-owned control directory after boot, mode `0750`, General Runner group |

Native Codex creates its default control alias beneath
`CODEX_HOME/app-server-control/app-server-control.sock`, pointing at its private
`0600` Unix socket. The proxy joins the server's private temporary namespace and
can access that native endpoint as the dedicated identity. The General Runner
uses the real socket under `/run`, without HOME traversal, shared authentication
files or a change to native socket permissions.

The service exposes the same public system configuration as the CLI route:
resolver, hosts, account lookup, dynamic linker cache, certificate stores,
native administrator requirements and public Debian `cc`, `c++` and `awk`
aliases. Its private `/etc` view excludes host and consumer private settings.
Installation resolves only `cc`, `c++` and `awk` to their selected public `/usr`
targets and projects real symlinks in a root-owned directory. Mounting that
directory preserves compiler installation paths and plugins; unrelated host
alternatives stay outside the service. Missing or non-public aliases remain
absent, matching the CLI route.
Standard uses the built-in native `:danger-full-access` permission profile
under the dedicated non-root service account. Codex adds no filesystem or
network sandbox. Commands, trusted hooks and project configuration can act on
anything the service account can access, including outside registered Project
Roots. This includes other accessible checkouts, common Git metadata, service
login files and session state owned by the same account. Treat projects and
hooks on this instance as trusted at the service-account level. The same UID
can reach the daemon's private endpoint and any accessible live attempt
credential socket. Existing Unix ownership, modes and groups, the private
systemd `/tmp` and reduced read-only `/etc`, and the denied CLI Codex home
still apply. Host credential paths protected by those controls remain outside
its access. Privileged selection uses its existing endpoint and policy.

The managed requirements and root-owned unit select `:danger-full-access`.
Installation preserves host approval and integration rules, including an empty
or restricted MCP allowlist. It reports a host policy conflict if the host
requires a different default, excludes full access, or mandates filesystem
read denials that full access cannot enforce. The old service-local restricted
profile and its filesystem denials are replaced on Apply. Codex retains its
own `CODEX_HOME/config.toml` and existing project trust entries. Loaded-state
verification checks the selected process, bound policy bytes, managed profile
and command UID before admission resumes.

### Developer capabilities on this route

If the routed Coordinator cannot select the native `developer` type, use
[this temporary manual recovery guide](examples/consumer-roles/README.md) to
check role loading in the admitted checkout.

The retired automatic CLI ran each task in a fresh Codex home without passing
`--trust`. The dedicated App Server shares one native
installation and account across attempts. A writable `cwd` in its
`thread/start` request can cause Codex to trust the checkout and load project
configuration, including trusted hooks and MCP declarations. The dedicated service
honors that choice. The CLI qualification exercised a command-line MCP server. See the [CLI trust
assessment](../docs/codex/cli-integration.md#task-243-routine-maintenance)
and the pinned [native thread-start
implementation](https://github.com/openai/codex/blob/rust-v0.172.0/codex-rs/app-server/src/request_processors/thread_processor.rs).

| Capability | Behavior in an admitted App Server thread |
| --- | --- |
| Shell, network and workspace | Standard commands use the dedicated service account's Unix and systemd access. The privileged target uses its existing request-scoped native full access. Relay starts them with a clean environment, task-local homes, temporary directories and caches, a development PATH and the CLI's noninteractive Git and OpenSSL settings. Native configuration can supply additional shell variables. Login shells and shell snapshots follow native settings. Snapshot capture uses the thread's filesystem policy. |
| Browser and computer tools | Relay leaves the native feature switches alone. Tool availability depends on the selected Linux target, integrations and client. The Relay client supplies no interactive tools or approvals. |
| Image generation | Native model, provider and account support determine availability. Input files go through the selected environment filesystem. Codex stores generated output under a thread-specific directory in the service's Codex home. Shell access to the output follows the service account's filesystem permissions. |
| Skill MCP dependencies | Codex applies its own eligibility check. Dependency installation follows native approval and administrator policy. |
| Agent message board | Codex scopes the board to the native agent tree. The existing Subagents admission still determines whether the Developer can launch agents. Relay leaves the message-board feature at its native setting. |
| Account Apps and plugins | The dedicated service uses native per-App and per-plugin enablement. Unselected integrations default to inactive. Explicitly enabled integrations use the service account's existing entitlements, subject to administrator policy. Configure only credentials and integrations approved for this service. The same account can serve several projects. |
| Hooks and legacy notifications | Codex honors native hook trust and the service's notification command. Project configuration cannot supply legacy `notify`. Eligible commands execute with the dedicated service identity. Choose commands whose effects are authorized for tasks on that service. |
| MCP servers | Trusted project and service MCP declarations follow native administrator policy. A stdio server runs as a child of the daemon. The selected service identity, approved integration and its credentials govern the operations it can perform. |
| Memories | When enabled in Codex, the service shares knowledge between its tasks. Its native background memory writer runs with service-wide checkout read access and writes to the shared memory directory. Unix and systemd permissions govern access to service state. The admitted checkout remains the Developer’s execution location. Remembered information supplies context. The current admission supplies authority. |
| Goals | Codex can schedule further turns in the admitted root thread to finish a goal. On a team target, native Developer returns can also wake the Coordinator. Relay follows the original execution until its work settles, with one Step and one Writer Outcome. Native Actions cancellation targets that execution. A lost connection preserves the reservation for recovery. |

The admission binds the model, reasoning effort, Subagents permission, local
workspace and original assignment. The App Server adapter has no execution
deadline. The shared GitHub Actions routing job allows 7,200 minutes, the
five-day platform limit for self-hosted jobs. After execution, the trusted
Writer obtains a fresh repository-scoped GitHub App installation token for
ordinary publication. The workflow read token can expire after 24 hours.
See [Actions limits](https://docs.github.com/en/actions/reference/limits) and
[job timeout and token lifetime](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#jobsjob_idtimeout-minutes).

A fresh governed checkout has an ordinary HTTPS `origin` for the assigned
repository. On an existing task branch, the checked-out branch tracks its
verified remote branch. A fresh task retains its admitted commit when the base
advances and records the newer base as a remote-tracking ref. During setup the
controller supplies the read token to the fetch process. The remote URL and
checkout configuration contain no credential.

### Direct Native GitHub App access

The optional [Native GitHub credential broker](native-github/README.md) serves
authorized direct Codex App sessions. Those callers select Writer or Reviewer
and an allowed repository per Git or gh command. Installation, qualification
and rollback are separate from Controller admission and its lease path.

### Developer publication in disposable TEST

A disposable TEST target can select `developerPublication: "github-native-v1"`
alongside `teamWorkflow: "coordinator-developer-v1"` in
`consumer.repositoryAppServerTargets`. The admitted profile must allow
Subagents so the Coordinator can assign the work and oversee the Developer.
The target and publication mode are bound at admission.

Enable this mode on an already running managed App Server using the reviewed
Git-backed deployment configuration. The managed host prerequisites install
`gh`. The existing protected Writer App installation needs access to each
selected repository. Developer tokens request Contents, Workflows and Pull
requests write and Metadata, Issues, Actions, Checks and Commit statuses read.
An App permission change uses the installation owner's ordinary GitHub
administration path.

Before installing the desired publication mode, Apply tests each enabled
App Server target using its existing route. Standard uses its managed
`:danger-full-access` profile and privileged uses the native full-access
sandbox selection. The check issues credentials through the protected Writer
App, exercises HTTPS Git (including an authenticated dry-run push) and GitHub
CLI access to PRs and CI, forces a fresh credential request, and revokes both
probe credentials. It verifies that a separate attempt has no lease of its
own and that the original endpoint becomes inaccessible after retirement.
Standard sessions share a Unix identity and can reach each other's live lease
when the underlying path permissions allow it. A failure reports a
`DEVELOPER_GITHUB_*` diagnostic before the publication mode changes.

Apply installs one root-owned Git and gh client per client revision. The
service proof and admitted commands use those same installed bytes. The client
has no credentials or login state. Each attempt receives the location of its
own socket and the authorized repository. Ordinary
`git fetch`, non-force `git push` and `gh` commands use it automatically.
Writer verifies the exact repository and permissions and keeps the private key
in its protected issuer. The native shell carries the helper location and
repository identity. Short-lived tokens travel through the attempt socket
to Git's credential protocol or the individual GitHub CLI process.
New commands obtain current credentials, and `gh run watch` and
`gh pr checks --watch` can reconnect before their credentials expire.
The controller closes the binding on cancellation and settlement and Writer
revokes its issued credentials. If the controller reconnects to an active
bound attempt, Writer retires the previous lease. The next Git or gh request
gets credentials on demand under the original admission. If cancellation was
already recorded, recovery revokes the outstanding lease and settles the
original turn without reopening access. An uncertain revocation can be retried
from the protected record. A host failure that prevents
revocation leaves the GitHub expiry as the outer validity limit until
protected reconciliation can resume.

The Developer uses normal non-force pushes for durable progress and creates or
updates the admitted PR. A new PR starts in Draft, links the Task using
`Related to #N`, and includes an `Attempt: run-ID` line. Observe the actual Git
ref and PR before retrying a rejected or uncertain operation. Use the supported
GitHub REST PR endpoint through `gh api` if an installed `gh pr edit` calls the
retired GraphQL Projects fields. The Coordinator
reports and escalates unauthorized effects. The App credential may technically
permit merges and other repository writes. Integration, acceptance, Task
closure, release and deployment remain owner or independent Reviewer actions.

At handoff, Writer reads the checkout's admitted branch ref and compares it
with the GitHub ref and PR head. It validates the already-published history
from the repository and delivers the attributable Coordinator report through
the existing Outcome path. An unpublished local commit remains local. A
divergent ref, missing PR for changed source or competing publication leaves the original
attempt available for reconciliation without publishing an Issue Outcome for
the unresolved artifact. Writer checks the branch ref and PR head again for
delivery and readiness. It does not import worker Git objects or push/create
the PR in this mode. Use the protected execution receipt and exact PR/head to
attribute the result when the Developer and Writer share an App actor. The
public comment's author alone supplies insufficient provenance. If a
branch-only continuation leaves its exact admitted remote ref unchanged and
has no open PR, Writer can deliver the unchanged-source report on the Issue.

Before enabling the mode in another installation, qualify its credential
provisioning and renewal, CI visibility, exact-result attribution and recovery.
Targets keep the publication mode selected by their installed configuration.
Fresh automatic launches use App Server. An old CLI projection cannot start a
new CLI attempt against the updated Writer. Before switching releases, use the
installed admission inventory to reconcile active or unknown CLI attempts.
The current routing release preserves a retained unstarted CLI reservation and
reports `LEGACY_CLI_EXECUTION_RETIRED` on replay. Resolve that reservation
under its original runtime or the documented [pre-dispatch finalization
procedure](../controller/README.md#pre-dispatch-admission-finalization).
Already-contained attempts retain their exact publication recovery. Keep
the original attempt state and runtime available until reconciliation is complete.

The adapter declines interactive approval requests. The thread request opts
out of optional Daybreak program propagation. The admitted model and effort
carry no separate access-program selection.

Codex records a causal root on native goal turns. Reconnecting to a live
daemon lets Relay verify the original assignment and follow that root. After
a daemon restart, Codex 0.172.0 can report a different root. Relay keeps that
attempt open for reconciliation if it cannot attribute the new turn. A native
V2 child can also refuse a direct request to pause its goal. An unconfirmed
stop keeps the attempt in drain accounting.

Native memory summaries and retrieval remain available to admitted Developers.
Service-account ownership governs access to shared memory, configuration and
state.

## Authenticate and pair the selected instance

On first installation, Relay prepares the units and leaves the daemon inactive.
An authorized owner starts the selected daemon, then performs its
independent device login inside that daemon's mount namespace in a private
terminal, where its native managed profile is available. Substitute the actual
namespace in this one command; complete the native device authorization there. Keep codes,
tokens and authentication files out of chat, logs, Issues and source control.

```sh
sudo bash -euo pipefail <<'RELAY_APP_SERVER_LOGIN'
relay_setup_namespace=example-relay
relay_setup_state=/var/lib/$relay_setup_namespace/app-server
relay_setup_binary=/opt/$relay_setup_namespace/codex-runtime/bin/codex
systemctl daemon-reload
systemctl enable --now "$relay_setup_namespace-app-server.service"
relay_setup_pid=$(systemctl show "$relay_setup_namespace-app-server.service" --property=MainPID --value)
relay_setup_user=$(systemctl show "$relay_setup_namespace-app-server.service" --property=User --value)
relay_setup_group=$(systemctl show "$relay_setup_namespace-app-server.service" --property=Group --value)
relay_setup_uid=$(id -u "$relay_setup_user")
relay_setup_gid=$(getent group "$relay_setup_group" | cut -d: -f3)
[[ "$relay_setup_pid" =~ ^[1-9][0-9]*$ && "$relay_setup_uid" =~ ^[1-9][0-9]*$ && "$relay_setup_gid" =~ ^[1-9][0-9]*$ ]] || exit 1
nsenter --target "$relay_setup_pid" --mount -- \
  /usr/bin/setpriv --reuid="$relay_setup_uid" --regid="$relay_setup_gid" --clear-groups -- \
  /usr/bin/env -i HOME="$relay_setup_state/home" CODEX_HOME="$relay_setup_state/codex-home" \
  PATH=/usr/local/bin:/usr/bin:/bin "$relay_setup_binary" login --device-auth
RELAY_APP_SERVER_LOGIN
```

After login succeeds, activate the private Relay listener.
This reports only identity, service and socket metadata; it reads no
authentication file. The automatic route can use this endpoint independently
of Desktop pairing.

```sh
sudo bash -eu <<'RELAY_APP_SERVER_CONTROL'
relay_setup_namespace=example-relay
systemctl daemon-reload
systemd-tmpfiles --create "/etc/tmpfiles.d/$relay_setup_namespace-app-server.conf"
systemctl enable --now "$relay_setup_namespace-app-server-control.socket"
systemctl is-active "$relay_setup_namespace-app-server.service" "$relay_setup_namespace-app-server-control.socket"
systemctl show "$relay_setup_namespace-app-server.service" --property=User,Group,MainPID
stat -c '%F %U %G %a %n' "/run/$relay_setup_namespace-app-server" "/run/$relay_setup_namespace-app-server/control.sock"
RELAY_APP_SERVER_CONTROL
```

For Desktop access, invoke native Remote Control pairing inside the selected
service's mount namespace. Native pairing resolves
the default socket from this instance's CODEX_HOME; running it in another
namespace or home could select another server. This Bash action uses only
the installation-owned service and prints the manual code in the owner's
terminal:

```sh
sudo bash -euo pipefail <<'RELAY_APP_SERVER_SETUP'
relay_setup_namespace=example-relay
relay_setup_state=/var/lib/$relay_setup_namespace/app-server
relay_setup_binary=/opt/$relay_setup_namespace/codex-runtime/bin/codex
relay_setup_pid=$(systemctl show "$relay_setup_namespace-app-server.service" --property=MainPID --value)
relay_setup_user=$(systemctl show "$relay_setup_namespace-app-server.service" --property=User --value)
relay_setup_group=$(systemctl show "$relay_setup_namespace-app-server.service" --property=Group --value)
relay_setup_uid=$(id -u "$relay_setup_user")
relay_setup_gid=$(getent group "$relay_setup_group" | cut -d: -f3)
[[ "$relay_setup_pid" =~ ^[1-9][0-9]*$ && "$relay_setup_uid" =~ ^[1-9][0-9]*$ && "$relay_setup_gid" =~ ^[1-9][0-9]*$ ]] || exit 1
nsenter --target "$relay_setup_pid" --mount -- \
  /usr/bin/setpriv --reuid="$relay_setup_uid" --regid="$relay_setup_gid" --clear-groups -- /usr/bin/env -i \
  HOME="$relay_setup_state/home" CODEX_HOME="$relay_setup_state/codex-home" \
  PATH=/usr/local/bin:/usr/bin:/bin "$relay_setup_binary" remote-control pair
RELAY_APP_SERVER_SETUP
```

Enter the displayed manual code in Codex Desktop's remote connection pairing
flow. The owner has already demonstrated simultaneous same-hostname personal
and dedicated connections with separate authentication on Debian; no distinct
hostname, TCP port or VM is needed. Select the repository folder on the paired
connection as described in the [execution-target contract](README.md#app-server-execution-targets).

## Desktop project and thread navigation

The setup below serves Controller's admitted task threads. For explicit Native
selection in codex-relay, see the [local source-PR workflow](../docs/codex/native-workflow.md#start-and-follow-one-assignment)
and its [Windows-to-Debian TEST walkthrough](../docs/codex/native-workflow-test.md#managed-app-worktrees-and-cross-client-delivery-386).

1. Complete initial service setup, login and Remote Control pairing once. For
   an existing installation, use the same paired connection in Desktop.
2. Select or add a distinct stable Remote Project folder for each repository
   on that connection. If the existing project points to a shared folder,
   update its registration once to the repository-specific folder and keep the
   user-chosen label. Copy the absolute folder path from Desktop. The App
   Server needs access to the saved folder on the same host.
3. Set `projectRoot` in that repository's existing `consumer.repositoryAppServerTargets`
   entry. Preserve the `socketPath` for the existing server. Set
   `workspaceRoot` to an appropriate protected checkout parent for that
   repository. The two roots can coincide or use independent directory
   trees. Apply the accepted product and reviewed configuration through
   normal Seamless Apply.
4. Launch an automatic App Server Task normally. Open the saved project on
   this connection and look for the Task/Step title. The Writer Outcome carries
   the original native thread UUID. A display-name change needs no new pairing,
   registration or configuration. Recheck the binding if the path or host changes.

The first turn supplies the saved folder as the native thread cwd for Desktop
grouping. Relay settles and recovers the original execution using its native
identity and execution evidence independently of that grouping. At launch,
Codex loads instructions and project configuration from the independent checkout
at `workspaceRoot/<attempt>`. The original turn uses that checkout for its local
execution environment, workspace permissions, Git metadata and collection. No server-side
Project object, native Project ID or linked Git worktree is required. Historical
threads retain their original location. On the qualified 0.172.0 instance,
Desktop could group a chat under a saved folder while `project/list` was empty.

### Git metadata in Desktop-created worktrees

The native Codex App creates and registers the worktree. Its `.git` pointer
leads to a worktree-specific administrative directory under the common Git
directory of the Project Root. With full access, Git resolves and updates those
paths using the Unix permissions of the selected service identity. New worktree
paths require no profile entry or pre-registration with Relay. Git hooks,
shared configuration and main checkout files are accessible when the service
identity has the relevant Unix permissions. Concurrent worktrees have separate
HEADs and indexes and share refs, objects and other common metadata.

The earlier restricted profile could resolve shared metadata with static grants
but still failed branch creation at `HEAD.lock` in dynamically created worktrees.
Explicit grants for pre-existing administration paths succeeded only for those
paths. [Task #343's Option B decision](https://github.com/jresearchsoftware/codex-relay/issues/343#issuecomment-7992270783)
selects the service account as the Standard access boundary.

For [Task #343 disposable TEST qualification](https://github.com/jresearchsoftware/codex-relay/issues/343#issuecomment-7993415167),
create two linked Git worktrees on each of the Standard and privileged App
Servers after they start. In each worktree run
`git rev-parse --path-format=absolute --show-toplevel --absolute-git-dir --git-common-dir HEAD`,
then create a distinct branch, stage and commit a distinct file and fetch from
an authorized remote. Confirm separate HEADs and indexes and compare the main
checkout's branch, index and tracked files before and after the operations.
The native RPC fixture uses synthetic Git worktrees and a local remote. Public
CI separately installs the Standard systemd units with the App Server installer
tasks on a disposable runner. It verifies the loaded service, its requirements
and effective `:danger-full-access` profile, and the matching dedicated non-root
UID of the service and a command executed over its installed control socket.
Paired Codex App sessions and automatic worktree creation are covered by
[Task #375](https://github.com/jresearchsoftware/codex-relay/issues/375).

### Standard and privileged environment selection

The `codex-ready-app-server` owner command and `app-server` dispatch
select the standard target. Reserve `codex-ready-app-server-privileged` or
the `app-server-privileged` dispatch choice for work whose admitted scope
requires the owner-operated environment's capabilities. Writer binds the
explicit native owner event or run and seals the selected configuration in
the admission. Both environments use the same App Server protocol, team
workflow and attempt lifecycle. The routing admission and Developer activity
annotations name the selected environment. A missing target fails before
execution. An unavailable or incompatible socket fails against its original
target and attempts can be reconciled in the original environment.

The optional nested `privileged` entry in
`consumer.repositoryAppServerTargets[repository]` has the same connection,
workspace, Codex home, Project Root and workflow fields as the standard entry. With both
entries, configure distinct Codex homes and disjoint paths. Relay verifies
the reported server home before starting a thread. Configure the native
`coordinator-developer-v1` workflow on both. Both require Subagents to be
admitted. The existing managed publication preflight checks each target
configured for native Developer publication. Owner-created chats and explicit
manual delivery are available under the existing route and session authority.

Launch and automatic reconnect connect to the configured socket as the routing
runner's Controller identity. Install and Verify preflight and protected
settlement inspection connect as the deployment or recovery helper's root
identity. Each verifies the selected server's configured Codex home. On explicit
privileged selection, Relay requests native `danger-full-access` for the attempt
and verifies the startup readback before dispatch. The Coordinator and Developer
use the same native thread policy and follow-up stays on the original team.
This can grant host-wide root access. Relay supplies request-local trust for
the admitted workspace so native role discovery can load the project guidance
without writing trust entries or changing daemon defaults. Governed turns use
noninteractive approval on both targets.

The reviewed deployment configuration can provision the local socket for the
existing owner-operated Debian App Server. Set `environment.ownerAppServerProxy`
to `true` and set the privileged target's `socketPath` to
`/run/<namespace>-owner-app-server/control.sock`. Apply starts the namespaced
socket before running any Developer GitHub preflight that needs it. The listener
forwards to the owner's stable
`/root/.codex/app-server-control/app-server-control.sock` via
`systemd-socket-proxyd`. It follows native socket rotation without a daemon
restart. The supported owner socket is an existing root-owned private socket.
This provisioning is independent of the dedicated standard App Server.

The socket is root-owned, mode `0660`, and grants access to the configured
General Runner's existing Unix group. **Every process using that identity can
reach the owner App Server.** A shared runner pool grants that capability to all
workflows using its Unix identity, potentially including root-level access
across the host. Review the identities and workflow access for each environment
before enabling this grant. Explicit owner target selection still governs Relay
admission. To revoke access, use `environment.ownerAppServerProxy: false` and
remove or replace its privileged socket binding in the same reviewed configuration.
An omitted option leaves external sockets and an already provisioned proxy alone.

### Project Root refresh

The dedicated managed `.github/workflows/codex-relay-project-root-refresh.yml`
projection for a repository with a configured Standard and Privileged pair on
shared `main` refreshes its roots when `main` advances, including merges by any
actor. Its canonical source is
[`project-root-refresh.yml.in`](workflows/project-root-refresh.yml.in). Routing
has no refresh trigger or job. The existing primary runner serializes refresh
across repositories, and one job reports both roots. No Controller execution or
Rust Reviewer service participates in that operation.

Before enabling or upgrading to this
projection, verify that all applicable active [Actions event restrictions](README.md#actions-event-policy-for-public-repositories)
allow `push` on the exact dedicated refresh workflow. Routing retains its
three routing events. Also authorize the fixed refresh ref in the existing
restricted General Runner group for this paired repository; neither projection
nor Apply changes those external permissions. If a push run has `startup_failure` and no jobs, inspect its run
annotations for an event-policy denial. After the owner corrects any denial,
verify that the next authorized push to `main` starts `refresh_project_roots`
and that both reported revisions match the expected current `main` tip.

The existing primary runner calls the
protected host helper with the repository binding. Each root must be a
separate Git checkout at its configured path, tracking the canonical GitHub
repository, with clean `main`. The workflow passes its ephemeral
`GITHUB_TOKEN` over standard input to the protected helper. The job grants only
`contents: read`. Each fetch uses that token for the bound repository's
`main` over HTTPS under the standard checkout's non-root owner or the
privileged checkout's root owner. Standard Git commands use the checkout
owner's configured Unix groups for access through the shared work directories.
The installed helper accepts the configured dispatch owner on the managed
App Server work directory for standard checkouts, using the protected deployment
snapshot from normal installation or update. The helper rejects ancestors writable
by their group or by other users. Existing checkouts can stay in their configured paths.
The helper fast-forwards to the fetched
revision and reports a
revision or diagnostic separately for each root. After resolving a failed
root, rerun the failed refresh job to use a fresh workflow token. Up-to-date roots report their
existing revisions and see no checkout transition. An active Task worktree
stays at its own revision.

The existing public projection interface emits the complete workflow set and
manifest. Publish the removal of routing's `push`/refresh job and addition of the
dedicated workflow together in one reviewed Git change. The transition keeps
`relay-workflows-v4` and the protected helper ABI. Old projections remain usable
with the new runtime; the new job calls the same helper available in older
installations. External runner-group and event policy must permit the new
workflow before relying on it. Installing a runtime does not publish workflows.

A queued or rerun job from the old routing projection may still execute after
the switch. It fetches current `main`; an already current root reports
`unchanged`. The primary transport and per-root locks retain their existing
serialization, without a new event ledger or exactly-once claim. An active-root
failure stays visible and can be rerun after the conflict is resolved. Splitting
one generated update into separate publications can duplicate or omit the
trigger; reconcile the complete reviewed set before relying on automatic refresh.
Rerun the failed job with a fresh workflow token rather than replaying a merge.

After refresh, use a fresh chat to qualify the effective team roles on each
instance. Role discovery also depends on the selected server's native project
trust. For a routed thread, verify that the role is available from the admitted
checkout where the thread starts. Existing conversations retain their assigned
roles and attempt bindings. A file refresh does not establish that an already loaded session
has reloaded instructions or enabled native roles.

### Codex Relay Deployment handoff

Open an accepted Git folder registered in Desktop and follow the Relay
[startup role rule](../AGENTS.md#conversation-role-at-startup). Select
[Project Manager](../docs/codex/project-manager.md) explicitly to coordinate
with the owner from a fresh Debian Remote Project chat. Native `coordinator`
and `developer` types are selected on spawn from a trusted project with the
accepted `.codex/agents/` files. Governed Developer launches still receive
their admitted instructions from the execution route and task checkout.

The Task #310 Desktop experiment used the shared folder
`/var/lib/codex-relay/app-server-work/checkouts`. For the per-repository setup,
use the following example for `consumer.repositoryAppServerTargets`. It reuses
the observed socket and places the saved folder and checkout parent at the
same repository-specific path.

```json
{
  "jresearchsoftware/codex-relay": {
    "socketPath": "/run/codex-relay-app-server/control.sock",
    "workspaceRoot": "/var/lib/codex-relay/app-server-work/checkouts/codex-relay",
    "projectRoot": "/var/lib/codex-relay/app-server-work/checkouts/codex-relay"
  }
}
```

Other repositories use their own stable saved folders. Each repository can use
a separate protected checkout tree if appropriate. Provisioning these paths,
configuring the target and running Seamless Apply belong to the Deployment
project. The repository-specific folder and updated Desktop registration in
this example still need to be provisioned and verified there.

## Qualification and maintenance

The installer checks namespace types, applies the declared ownership and modes,
verifies the pinned public Codex distribution through the CLI runtime identity,
and composes the selected native requirements without relaxing host policy.
After activation, the adapter checks the managed native requirements markers
before starting the admitted root thread. Desktop pairing and live native
development qualification have their own evidence.

Product qualification of this route covers ordinary native command execution, uncached dependency download,
workspace and `.agents` writes, task-scoped stop/reconnect/collection, concurrent
work, credential lease retirement and the normal Writer publication/drain path
on the selected service. It uses an ordinary bounded Developer assignment in
an admitted checkout, recording `id`, HOME/CODEX_HOME and the checkout path
without credential bytes, then returning through the common handoff. The
[Task #305 qualification](https://github.com/jresearchsoftware/codex-relay/issues/305)
selects one Developer with Subagents Off for its first new-route proof. Its
checkout-scoped sandbox evidence describes the earlier profile. Reuse
the applicable product evidence; operators do not repeat that campaign as an
installation prerequisite. Local configuration tests or requested settings
alone cannot prove those runtime effects.

The existing installed-state optimization covers CLI, Reviewer and runner
resources. With `environment.appServer=true`, it falls back to the ordinary
full installation/check recipe; it does not claim the additional daemon,
socket, composed policy or native route has passed live qualification. A
configuration-only opt-in on the same product revision still runs reconciliation.

## Upgrading an active server

Ordinary Seamless Apply uses the same exact Codex package pin and installer for
CLI workers and the dedicated App Server. Apply closes admission and drains
affected attempts before installing to the selected target. A running server
keeps its process when its loaded inputs match. When the executable, service
definition or effective managed configuration changes, Apply restarts the
dedicated server and reconnects its previously active control listener. A
control-only change can be applied while the native server keeps running.

Before reopening admission, Apply verifies the systemd process and loaded
executable, the selected native profile and requirements in the service
namespace, and a successful native RPC through the selected endpoint. Native
project trust updates do not change the protected launch inputs. Full maintenance
also compares every selected bind's current linked inode, the visible public
account bytes and the process's actual supplementary groups, even on a
same-revision Apply. Account provisioning precedes final consistency; stale
`passwd`/`group` content or missing groups trigger the same drained activation
and recovery path. Restricted `/etc` exposure is preserved.

Each installation binds its own protected copies of public `/etc/passwd` and
`/etc/group`. A root oneshot prerequisite refreshes them before every native
start, including automatic restarts. It never replaces sources held by a live
daemon. Neighboring installation provisioning can replace host NSS files
without unlinking this server's account view or interrupting its commands.
Host account changes become visible at this server's next normal maintenance
or start; an already running process does not continuously receive new host NSS
bytes. An older server using direct host file binds needs its own normal safe
Apply to acquire this behavior. An inactive server remains inactive during Apply.
Direct Native threads, pending input and active goals are checked before managed
mutations and immediately before disruption; keep new Native work held during
maintenance. Unknown activity prevents restart. If activation or
verification fails, the existing operation retains its recovery state and the
original activation intent. Resume that operation through the ordinary Apply
recovery procedure. An inactive server stays inactive. First login and Desktop
pairing remain explicit owner actions. The personal daemon and separately
configured external targets keep their own update lifecycles.

For one running Task, use its scoped native interrupt. A whole-server restart
disconnects every native session on that instance. Reconcile attempts on their
original bindings before changing a consumer's socket or workspace selection.
See the [Codex maintenance policy](../docs/codex/cli-integration.md#routine-technical-version-maintenance)
for qualification of the shared pin.
