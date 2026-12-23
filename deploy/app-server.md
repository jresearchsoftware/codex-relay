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
Native `relay-developer` permissions provide minimal public reads, read access
to the verified complete Codex payload and Rust toolchain, network access and
task-owned workspace writes including `.git`, `.agents`, `.codex` and `.aws`.
Those grants apply only inside the admitted checkout, not host credentials.
Relay selects this
named native profile with noninteractive approval behavior for the standard
target. The explicitly selected privileged target uses its existing native
permissions.
Native service requirements protect the named profile from project overrides.
The installer preserves host approval rules and allowed-profile constraints.
It reports a conflict if the host disallows `relay-developer` or already
defines it differently. The service inherits administrator MCP policy, including
an empty or restricted allowlist. With no administrator allowlist, native
project and service configuration determine which servers are available.
The root-owned unit selects `relay-developer` at launch. Host managed
configuration retains its native precedence. Codex maintains its own
`CODEX_HOME/config.toml`, including project trust. Fresh installs let Codex
create the file, and upgrades preserve any existing file and its entries.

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
| Shell, network and workspace | Commands run under the standard target's named checkout profile or the privileged target's request-scoped native full access. Relay starts them with a clean environment, task-local homes, temporary directories and caches, a development PATH and the CLI's noninteractive Git and OpenSSL settings. Native configuration can supply additional shell variables. Login shells and shell snapshots follow native settings. Snapshot capture uses the thread's filesystem policy. |
| Browser and computer tools | Relay leaves the native feature switches alone. Tool availability depends on the selected Linux target, integrations and client. The Relay client supplies no interactive tools or approvals. |
| Image generation | Native model, provider and account support determine availability. Input files go through the selected environment filesystem. Codex stores generated output under a thread-specific directory in the service's Codex home. The checkout profile does not grant shell access to that home. |
| Skill MCP dependencies | Codex applies its own eligibility check. The managed filesystem profile with noninteractive approval does not authorize unattended installation of a missing MCP dependency. |
| Agent message board | Codex scopes the board to the native agent tree. The existing Subagents admission still determines whether the Developer can launch agents. Relay leaves the message-board feature at its native setting. |
| Account Apps and plugins | The dedicated service uses native per-App and per-plugin enablement. Unselected integrations default to inactive. Explicitly enabled integrations use the service account's existing entitlements, subject to administrator policy. Configure only credentials and integrations approved for this service. The same account can serve several projects. |
| Hooks and legacy notifications | Codex honors native hook trust and the service's notification command. Project configuration cannot supply legacy `notify`. Eligible commands execute with the dedicated service identity. Choose commands whose effects are authorized for tasks on that service. |
| MCP servers | Trusted project and service MCP declarations follow native administrator policy. A stdio server runs as a child of the daemon. Its access can differ from a command's checkout-scoped filesystem view. The approved integration and its existing credentials determine the operations it can perform. |
| Memories | When enabled in Codex, the service shares knowledge between its tasks. Its native background memory writer runs with service-wide checkout read access and writes to the shared memory directory. Native administrator rules protect service credentials and control resources. A Developer still works in its admitted checkout. Remembered information supplies context. The current admission supplies authority. |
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
target through its selected App Server. The standard target uses the
`relay-developer` profile and the privileged target uses native
`danger-full-access` for the qualification commands. The check issues credentials
through the protected Writer App, exercises HTTPS Git (including an
authenticated dry-run push) and GitHub CLI access to PRs and CI, forces a fresh
credential request, and revokes both probe credentials. The standard check
verifies denial from a neighboring sandbox while the original lease is live.
The privileged check verifies that a separate attempt directory has no lease
and the original endpoint becomes inaccessible after retirement. Root retains
host-wide access to live leases. A failure reports a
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

Relay uses Bubblewrap for the named restricted profile because native legacy
Landlock cannot enforce its socket isolation. The adapter declines interactive
approval requests. The thread request opts out of optional Daybreak program propagation.
The admitted model and effort carry no separate access-program selection.

Codex records a causal root on native goal turns. Reconnecting to a live
daemon lets Relay verify the original assignment and follow that root. After
a daemon restart, Codex 0.172.0 can report a different root. Relay keeps that
attempt open for reconciliation if it cannot attribute the new turn. A native
V2 child can also refuse a direct request to pause its goal. An unconfirmed
stop keeps the attempt in drain accounting.

The native memory consolidator uses a service-wide read profile. On the managed
service, administrator filesystem denials cover the service's login, MCP
credentials, private configuration, session history, control endpoints and
ordinary CLI workspaces. The daemon can still perform its own authentication.
The administrator can extend these denials to site-specific credential paths.
Native memory summaries and retrieval remain available to admitted Developers.

The pilot uses native file-based login. Codex replaces its credential file
atomically. On Linux, native shell sandboxing expands wildcard denials when
a command starts. The denial for temporary credential files covers matches
present at that point. A file created during a later refresh can briefly fall
outside an already running command's mask. The pilot owner accepted this
limitation for accidental-access protection. See the [native credential file
replacement](https://github.com/openai/codex/blob/rust-v0.172.0/codex-rs/login/src/auth/storage_file.rs)
and [Linux mount construction](https://github.com/openai/codex/blob/rust-v0.172.0/codex-rs/linux-sandbox/src/bwrap.rs).

The [owner's capability and isolation
decision](https://github.com/jresearchsoftware/codex-relay/issues/305#issuecomment-7285014550)
preserves credential isolation, other checkouts and Writer-only authenticated
publication. The native [image tool](https://github.com/openai/codex/tree/rust-v0.172.0/codex-rs/ext/image-generation/src),
[shell snapshot sandbox](https://github.com/openai/codex/blob/rust-v0.172.0/codex-rs/core/src/shell_snapshot_sandbox.rs),
[skill MCP policy](https://github.com/openai/codex/blob/rust-v0.172.0/codex-rs/core/src/mcp_skill_dependencies.rs)
and [agent board host](https://github.com/openai/codex/blob/rust-v0.172.0/codex-rs/agent-message-board-host/src/lib.rs)
describe these behaviors in Codex 0.172.0. See also the native [MCP process
launcher](https://github.com/openai/codex/blob/rust-v0.172.0/codex-rs/rmcp-client/src/stdio_server_launcher.rs),
[project configuration loader](https://github.com/openai/codex/blob/rust-v0.172.0/codex-rs/config/src/loader/mod.rs),
[hook execution](https://github.com/openai/codex/blob/rust-v0.172.0/codex-rs/hooks/src/engine/command_runner.rs),
[memory context](https://github.com/openai/codex/blob/rust-v0.172.0/codex-rs/ext/memories/src/extension.rs),
[background memory consolidation](https://github.com/openai/codex/blob/rust-v0.172.0/codex-rs/memories/write/src/phase2.rs)
and [goal continuation](https://github.com/openai/codex/blob/rust-v0.172.0/codex-rs/ext/goal/src/extension.rs).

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

The standard `relay-developer` profile applies the workspace rules to the
linked worktree's directory. Its `.git` is a pointer to a worktree administration
directory under the Project Root's common Git directory. The standard
workspace grant covers that pointer file. In Codex 0.178.0 and 0.180.0,
`:workspace_roots` expands paths against the thread's execution roots. The
saved Project Root and the native trust entry do not select a managed permission
profile or resolve Git metadata paths. Codex checks trust against the
registered root and can load its shared hook declarations. A worktree-local
profile with the same name as the managed profile conflicts with the
administrator definition. See the [0.180.0 permission compiler](https://github.com/openai/codex/blob/rust-v0.180.0/codex-rs/core/src/config/permissions.rs)
and [managed profile selection](https://github.com/openai/codex/blob/rust-v0.180.0/codex-rs/core/src/config/mod.rs).

To diagnose this boundary in a disposable Desktop-created worktree, run
`git rev-parse --path-format=absolute --show-toplevel --absolute-git-dir --git-common-dir HEAD`
inside the standard session. Compare it with the same command under the
service identity outside the session. A sandbox-only exit 128 identifying the
external administration directory distinguishes this case from a bad worktree
registration. Checking out a branch also needs writes to that administration
directory for the worktree's HEAD, index and `FETCH_HEAD`. With the two releases
above in a disposable Linux sandbox, the standard profile gave Git exit 128.
A root-read fixture resolved all four values, but creating a branch, committing
and fetching hit read-only Git metadata. A common-directory-only write fixture
resolved all four values and still failed at the worktree's `HEAD.lock`.

The owner selected shared access to Git metadata across five configured Standard
Project Roots in [Task #343](https://github.com/jresearchsoftware/codex-relay/issues/343).
In a disposable native App Server fixture, static grants for the common metadata
and its writable stores allowed ref updates across all five projects and resolved
all four discovery values in two linked worktrees. Both worktrees still hit a
read-only `HEAD.lock` when creating their branches.

Codex applies an automatic read-only mask to the administration directory reached
through each worktree's `.git` pointer. Only an explicit rule for the resolved
directory removes that default mask. A trailing `/**` compiles to a grant on its
parent directory. A wildcard at the worktree identifier is unsupported for read
or write grants. See the [native Linux permission projection](https://github.com/openai/codex/blob/rust-v0.178.0/codex-rs/protocol/src/permissions.rs)
and [permission path compiler](https://github.com/openai/codex/blob/rust-v0.180.0/codex-rs/core/src/config/permissions.rs).

With explicit test rules for both already-created administration directories,
the fixture passed concurrent branch creation, commits and fetches from its
local remote. The two HEADs and indexes stayed independent. Main checkout bytes,
shared hooks and config were protected, and metadata outside the configured set
remained inaccessible. These fixture rules cannot bind the administrator profile
to future worktrees created by Desktop after Apply. Qualification of actual
Standard and privileged Desktop worktrees is still outstanding.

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

The reviewed routing workflow projection for a repository with a configured
standard and privileged pair on shared `main` refreshes its roots when `main` advances,
including merges by any actor.

Before enabling or upgrading to this
projection, verify that all applicable active [Actions event restrictions](README.md#actions-event-policy-for-public-repositories)
allow `push` on the exact routing workflow alongside the three routing
events. If a push run has `startup_failure` and no jobs, inspect its run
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

After refresh, use a fresh chat to qualify the effective team roles on each
instance. Role discovery also depends on the selected server's native project
trust. For a routed thread, verify that the role is available from the admitted
checkout where the thread starts. Existing conversations retain their assigned
roles and attempt bindings. A file refresh does not establish that an already loaded session
has reloaded instructions or enabled native roles.

### Codex Relay Deployment handoff

The Relay repository's new ordinary owner-facing chats use the
[Coordinator guide](../docs/codex/coordinator.md) from an accepted Git folder
registered in Desktop. Native `coordinator` and `developer` types are
selected on spawn from a trusted project with the accepted `.codex/agents/`
files. Governed Developer launches still receive their admitted instructions
from the execution route and task checkout.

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
sibling and credential boundaries and the normal Writer publication/drain path
on the selected service. It uses an ordinary bounded Developer assignment in
an admitted checkout, recording `id`, HOME/CODEX_HOME and the checkout path
without credential bytes, then returning through the common handoff. The
[Task #305 qualification](https://github.com/jresearchsoftware/codex-relay/issues/305)
selects one Developer with Subagents Off for its first new-route proof. Reuse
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
project trust updates do not change the protected launch inputs. If activation or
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
