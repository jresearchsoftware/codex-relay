# Dedicated persistent Codex App Server on Debian

Relay can prepare one persistent Standard Codex App Server alongside the owner's
existing Privileged server. Standard reuses the pinned official Codex package
under an installation-specific non-root identity. Each instance keeps its own
HOME, CODEX_HOME, authentication, sessions and worktrees. Several repository
entries can select the same endpoint; trust those repositories at the shared
service-account boundary.

Set `environment.appServer: true` in the reviewed deployment configuration and
select the repository's existing Native connection fields:

```json
"repositoryAppServerTargets": {
  "example-org/sample-project": {
    "socketPath": "/run/example-relay-app-server/control.sock",
    "codexHome": "/var/lib/example-relay/app-server/codex-home",
    "workspaceRoot": "/var/lib/example-relay/app-server-work/checkouts/sample-project",
    "projectRoot": "/srv/projects/sample-project"
  }
}
```

Use the [installation and maintenance interface](README.md#installation-and-maintenance)
with the exact reviewed product source and configuration. Omitting `appServer`
or setting it to `false` leaves an existing server and external target bindings
alone. First installation prepares an inactive Standard daemon; authentication
and Desktop pairing remain owner actions.

| Resource | Purpose |
| --- | --- |
| `<namespace>-app-server.service` | Persistent `codex app-server --listen unix:// --remote-control` under the dedicated non-root identity |
| `/var/lib/<namespace>/app-server/home` | Separate process HOME, mode `0700` |
| `/var/lib/<namespace>/app-server/codex-home` | Independent Codex configuration, state and device login, mode `0700` |
| `/var/lib/<namespace>/app-server-work` | Runner-owned traversal boundary with the service primary group, mode `0750` |
| `/var/lib/<namespace>/app-server-work/checkouts` | Checkout parent with the existing shared work group, mode `2750` |
| `<namespace>-app-server-control.socket` and `.service` | Root-owned `0660` listener and `systemd-socket-proxyd` forwarding |
| `/etc/tmpfiles.d/<namespace>-app-server.conf` | Root-owned control directory, mode `0750`, General Runner group |

Codex creates its private control alias beneath
`CODEX_HOME/app-server-control/app-server-control.sock`. The proxy joins the
server's private temporary namespace and reaches that endpoint as the dedicated
identity. The General Runner uses the separate socket beneath `/run`; it receives
no shared authentication file or access through the private HOME.

## Service access boundary

Standard uses native `:danger-full-access` under the dedicated non-root account.
Codex adds no filesystem or network sandbox. Commands, trusted hooks and project
configuration can act on anything that account can access, including other
accessible checkouts, common Git metadata, login files and session state. Unix
ownership, modes and groups, the private systemd `/tmp`, reduced read-only `/etc`
and separation from the standalone CLI home remain the host boundary.

The service exposes public resolver, account, linker and certificate inputs,
administrator requirements and the selected Debian `cc`, `c++` and `awk` aliases.
Its private `/etc` view excludes host and consumer private settings. Installation
projects selected public `/usr` alternatives through protected symlinks, retaining
compiler paths and plugins. Unrelated or non-public alternatives stay absent.

Managed requirements select `:danger-full-access` while preserving host approval
and integration rules, including a restricted MCP allowlist. Conflicting host
requirements stop reconciliation. Codex retains its own `config.toml` and project
trust entries. Maintenance checks actual loaded requirements, managed profile,
command UID, linked inputs and effective groups.

### Developer capabilities on this route

Native conversations use the selected Codex client's model, effort, Subagents,
approval, tools and integration settings under their existing authority. Native
role discovery loads accepted guidance from the selected project/worktree; a
writable trusted project can also supply hooks and MCP declarations. Installing
Relay neither approves those effects nor grants authority to execute a Task.

| Capability | Native behavior |
| --- | --- |
| Shell, network and workspace | Commands use the selected service identity and its Unix/systemd access. Privileged uses the owner's existing root environment. |
| Browser, image and computer tools | Availability depends on the selected client, account, provider and integrations. |
| Skills, Apps, plugins and MCP | Native eligibility, administrator policy, project trust and explicit account enablement apply. A stdio server runs as the service account. |
| Subagents and message board | The Native assignment, client's permission and native agent tree govern use; independent acceptance remains separately assigned. |
| Hooks and notifications | Trusted commands run with the selected service identity and require authority for their effects. |
| Memories | Native memory can be shared across that service's accessible projects; it supplies context under Unix permissions. |
| Goals and continued turns | Native scheduling and conversation controls apply. A goal or reconnect does not expand the original assignment. |

### Direct Native GitHub App access

Use the installation-owned [Native Broker](native-github/README.md) with an
explicit Writer or Reviewer App and allowed repository. Each command obtains its
own short-lived credential; private keys remain protected. The Developer publishes
ordinary commits and a Draft PR, and an independently assigned Reviewer assesses
the complete exact head. Follow the [Native source workflow](../docs/codex/native-workflow.md).
The retired Controller publication and attempt-lease route is documented only
for [original obligation settlement](../docs/legacy-retirement.md).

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
authentication file. Native preparation and maintenance can inspect this endpoint independently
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
connection as described in the [Native environment selection](#standard-and-privileged-environment-selection).

## Desktop project and thread navigation

Use the [Native source workflow](../docs/codex/native-workflow.md#start-and-follow-one-assignment)
and its [Windows-to-Debian TEST walkthrough](../docs/codex/native-workflow-test.md#managed-app-worktrees-and-cross-client-delivery-386).

1. Authenticate and pair the selected service once, retaining the existing
   connection for an established installation.
2. Select or add a distinct stable Remote Project folder for each repository.
   Preserve the user-chosen label and copy its absolute path from Desktop.
3. Set `projectRoot` in that repository's target entry, retain its `socketPath`,
   and select an appropriate `workspaceRoot`. Apply the reviewed configuration
   through the normal owner maintenance interface.
4. Open the saved repository on that connection and use a fresh Native chat or
   the assignment's bound conversation. Follow its actual native thread and
   worktree identity. A display-name change needs no new pairing.

Codex creates and registers Native worktrees. Each worktree has a separate HEAD
and index, while refs, objects and other common Git metadata remain shared.
Instructions and native role discovery follow the selected worktree and its
accepted guidance. Existing sessions retain their original role and assignment;
refreshing a Project Root does not prove a loaded conversation reloaded files.

### Git metadata in Desktop-created worktrees

The `.git` pointer leads to the worktree-specific administrative directory under
the Project Root's common Git directory. Full access resolves those paths through
the selected account's Unix permissions. New worktrees need no Relay profile
entry or registration. Hooks, shared configuration and accessible main-checkout
files have the same account boundary.

[Task #343's service-account decision](https://github.com/jresearchsoftware/codex-relay/issues/343#issuecomment-7992270783)
replaced the earlier restricted profile. For disposable TEST qualification, create
two worktrees on each owning Standard and Privileged server after startup. Record
`git rev-parse --path-format=absolute --show-toplevel --absolute-git-dir --git-common-dir HEAD`,
create separate branches and commits, and fetch an authorized remote. Confirm
separate HEADs/indexes and unchanged main-checkout state. Distinguish a synthetic
local-remote fixture from actual paired Desktop/worktree observations; see
[Task #375](https://github.com/jresearchsoftware/codex-relay/issues/375).

### Standard and Privileged environment selection

Select Standard in the Native client for ordinary work. An explicitly authorized
Privileged assignment uses the owner's existing endpoint. Preserve the selected
connection, conversation and managed worktree identities through continuation.
No ready command, routing event, admission or fallback target selects work.

The nested `privileged` entry in `repositoryAppServerTargets[repository]` uses
its own `socketPath`, `codexHome`, `workspaceRoot` and `projectRoot`. Configure
distinct Codex homes and disjoint checkout paths. Preparation and maintenance
verify the configured home against each actual owning endpoint. An unavailable
or incompatible endpoint is a boundary to inspect in that environment.

Activation readiness checks Standard's managed `:danger-full-access` requirements
and effective default profile. Privileged readiness uses the existing explicit
native `sandboxPolicy: {type: 'dangerFullAccess'}` command permission; the owner
daemon does not need a managed Standard profile or `default_permissions` setting.
Both checks must execute the identity command successfully through the selected
socket and match the configured Codex home and its owner UID. A Privileged
observation never substitutes for Standard readiness, even when bindings overlap.

`environment.ownerAppServerProxy: true` can expose the existing owner server at
`/run/<namespace>-owner-app-server/control.sock`. The root-owned `0660` listener
forwards to `/root/.codex/app-server-control/app-server-control.sock` through
`systemd-socket-proxyd`, following native socket rotation. The owner socket stays
private and root-owned. This is separate from the managed Standard daemon.

Every process in the configured General Runner group can reach this proxy and
therefore potentially obtain root-level capabilities from the owner environment.
Review that existing identity and its workflow access before enabling it. Set
`ownerAppServerProxy: false` and remove or replace the privileged binding in the
same reviewed configuration to revoke it. An omitted setting preserves an
existing proxy and external sockets. Assignment authority remains separate from
this transport access.

### Project Root refresh

Automatic paired-root refresh is an explicit per-repository opt-in through a
separate refresh-only runner identity and protected helper. See the complete
[configuration, installation, ACL modes and migration procedure](project-root-refresh.md).
Registering Standard/Privileged roots alone grants no automatic refresh access.
The privileged General group can retain exactly the Deployment lifecycle
workflow on `refs/heads/main`; lifecycle Preflight and Apply require no consumer
refresh workflow, integration PR, enabled workflow or successful refresh run.

Each configured root must be a separate checkout with clean `main` tracking its
canonical repository. The job passes its ephemeral `GITHUB_TOKEN` over stdin
with only `contents: read`. The isolated helper binds its sole repository scope
to the protected registered/enabled repository, derives the canonical remote,
`main` and both paths on the trusted side, then fetches HTTPS as the Standard
checkout's non-root owner or the Privileged root owner, validates protected
parents and the installed deployment binding, then fast-forwards and reports
both results. Existing worktrees retain their own revisions. Up-to-date roots
report their current revision without a checkout transition.

The public workflow projection uses `relay-workflows-v5`. Publish its complete
reviewed set and manifest together, including removal of obsolete routing and
recovery projections. An installed runtime does not publish workflows or mutate
runner/event ACLs. [Withdrawal obligations](../docs/legacy-retirement.md) retain
old workflow access only while their original obligations require it. Older
General refresh entrypoints remain recovery compatibility, not the new route. A queued
legacy job must be identified and resolved through that original binding before
withdrawal. For a failed Native refresh, resolve the root conflict and rerun the
job with a fresh workflow token.

### Codex Relay Deployment handoff

Open an accepted repository registered in Desktop and preserve the original
role/assignment under the [startup role rule](../AGENTS.md#conversation-role-at-startup).
A fresh Debian session defaults to Task Coordinator; select Project Manager
explicitly when coordinating with the owner. Native agents use the accepted
`.codex/agents/` definitions. Provisioning another installation belongs to its
Deployment project and authority.

For example, the accepted installation can bind a repository-specific saved
folder and worktree parent:

```json
{
  "jresearchsoftware/codex-relay": {
    "socketPath": "/run/codex-relay-app-server/control.sock",
    "workspaceRoot": "/var/lib/codex-relay/app-server-work/checkouts/codex-relay",
    "projectRoot": "/var/lib/codex-relay/app-server-work/checkouts/codex-relay"
  }
}
```

## Qualification and maintenance

The installer checks namespace types, declared modes, actual official CLI
package access and selected native requirements. Qualify real commands, source
and `.agents` writes, independent worktrees, actual Native role loading, both
App identities and credential retirement on the selected service. Record Unix
identity, HOME/CODEX_HOME and worktree paths without authentication bytes. Label
synthetic transport/package inputs separately from actual installed effects.
Existing product evidence can support that assessment; an operator need not
repeat a historical campaign merely to prepare an instance.

## Upgrading an active server

Normal owner Apply uses the same pinned official Codex package for the standalone
CLI and managed Standard server. It first verifies installed source/configuration,
protects unresolved original operations, and inspects both owning Native endpoints
for active/waiting work, queued input and goals. Hold new input during maintenance;
these observations do not atomically exclude later client activity. Unknown or
active work prevents disruption.

The shared idle probe verifies each loaded thread's identity, explicit ephemeral
type and idle status. Codex App Server 0.180.0 has no queued-submission or goal
support for ephemeral threads, so verified idle ephemeral threads need neither
API. Persistent threads retain queue and goal inspection. Missing or conflicting
thread evidence, active flags and unexpected protocol errors still stop maintenance.

Unchanged loaded inputs preserve the running process. Changed executable, unit,
requirements, account view or effective groups follow the same protected
maintenance operation and original service intent. Verification observes the
actual systemd process, loaded executable and native policy/RPC before completion.
The existing transition mutex and operation UUID remain authoritative for that
installation mutation; no Task execution ledger is introduced.

Each managed server binds protected lifetime copies of public `passwd` and
`group`. A root prerequisite refreshes them before a native start. Neighboring
account provisioning cannot unlink a live server's view. Host changes become
visible at normal maintenance or the next start. An inactive prepared server
stays inactive. On failure retain the original record and use the exact
[recovery procedure](README.md#recovery-and-original-operations). First login,
Desktop pairing, the personal daemon and separately managed external targets
retain their own owner lifecycle.

For one running conversation, use its native interrupt. A whole-server restart
disconnects every session on that instance. Resolve active work before changing
its socket or workspace selection. The [CLI maintenance policy](../docs/codex/cli-integration.md#routine-technical-version-maintenance)
controls qualification of the shared package pin.
