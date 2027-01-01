# Isolated Project Root refresh

Lifecycle Preflight and Apply operate independently of consumer workflow
publication, enablement and execution. Keep the privileged General runner group
restricted to the Deployment repository's protected lifecycle workflow on
`refs/heads/main`. Registering another consumer or publishing its refresh file
requires no change to that group's workflow allowlist.

Automatic refresh uses a separate owner-provisioned refresh-only runner and the
single installed `/usr/local/sbin/NAMESPACE-project-root-refresh` operation.
No second managed pool controller is installed.

| Route | Caller / executing identity | Authorized host effects |
| --- | --- | --- |
| Lifecycle | Protected Deployment workflow / existing General UID and owner helper | Existing authorized lifecycle operations |
| Refresh | Enabled repository workflow / distinct refresh UID, then narrow root helper | Fetch and fast-forward that registered repository's Standard and Privileged `main` roots |
| Refresh qualification | Owner on deployment host / existing protected pool App reader | Read group/repository/workflow/runner metadata only |

## Configure and install

Add this excerpt to the normal deployment configuration, retaining its registered
repository and complete Standard/Privileged target pair:

```json
{
  "consumer": {
    "projectRootRefreshRepositories": ["example-org/sample-project"]
  },
  "environment": {
    "projectRootRefreshRunner": {
      "user": "relay-refresh",
      "name": "relay-refresh",
      "group": "isolated-refresh",
      "label": "relay-refresh",
      "workflowRestriction": "repositories"
    }
  }
}
```

Omitting the repository list or using `[]` disables automatic refresh. The
installed runtime consumer copy records that explicit opt-out; deployment
snapshots retain their exact raw input bytes. Protected source capability
`native-isolated-project-root-refresh-v1` identifies the new behavior even when
those raw bytes omit the opt-in key. Every enabled repository must
be registered with separate Standard and Privileged Project Roots on shared
`main`. Configured paths remain owner-controlled installation inputs, never
workflow/helper arguments.

Use the ordinary public [installation/Apply interface](README.md) to install
the refresh non-login Unix account, private workspace at
`/var/lib/NAMESPACE/refresh-runner`, protected helper and separate sudoers rule.
The installer refuses UID aliases, shared primary groups and supplementary
group access. Configuration separates its user, runner name and GitHub group
from General, retained dedicated runners and App/credential identities. Only the
refresh helper is granted; no lifecycle or App Server authorization follows.
Opt-out removes this sudo grant and preserves the externally managed runner
account/service for owner reconciliation.

The owner separately registers and operates one runner under that exact Unix
account/name/label in the separate GitHub runner group, using GitHub's
[self-hosted runner procedure](https://docs.github.com/en/actions/how-tos/manage-runners/self-hosted-runners/add-runners).
Keep its files beneath the private refresh workspace. Its service must run as
the refresh user/group, with no extra sudo rules, Broker membership or owner
socket groups. A suitable unit can use `PrivateTmp=true`, `ProtectSystem=strict`,
`ProtectHome=true`, `UMask=0077`, and `ReadWritePaths` limited to its refresh
workspace; it must permit the fixed sudo helper (`NoNewPrivileges=false`).
Registration and service operation remain owner-controlled prerequisites for
automatic refresh. Relay's installation does not register this runner, change
remote ACLs or make its availability a lifecycle prerequisite.

## Select the separate refresh group's ACL mode

- `workflowRestriction: "repositories"`: set group visibility to selected,
  select exactly the enabled repositories, and leave its workflow restriction
  off. Any workflow in an enabled repository possessing its repository-scoped
  token can request the one canonical-main operation. The projected workflow
  triggers on a push to `main`, including merges by any actor.
- `workflowRestriction: "selected-workflows"`: use the same selected repository
  set and additionally restrict this **separate refresh group** to each exact,
  pre-existing `OWNER/REPO/.github/workflows/codex-relay-project-root-refresh.yml@refs/heads/main`.
  Publish and enable those files before qualifying this stricter mode.

Neither mode adds a consumer workflow to the privileged General group. The
refresh group contains the one named refresh runner; its label and online state
are checked separately from General's registrations.

After registration and ACL setup, the owner can qualify automatic refresh from
accepted source on the deployment host:

```sh
python3 deploy/relay-deploy.py --phase refresh-check --connection local \
  --config /owner/path/relay.json
```

This read-only operation checks group visibility, the exact selected repository
set, configured workflow restriction, active exact workflow paths when selected,
and the runner's name/label/online state. It uses existing protected pool App
authorization and exposes no credential. A disabled list reports `disabled`
without contacting GitHub. Its failure affects automatic refresh only;
lifecycle Preflight and Apply never call it. If GitHub reports a startup failure
with no jobs, inspect annotations and the owning event policy. The
[Actions policy proposal](actions_policy.py) remains read-only.

## Execution and recovery

Project the dedicated push workflow through the public
[workflow projection interface](README.md#workflow-projection-and-pinned-runtime).
The helper accepts a repository name and ephemeral token on stdin. It verifies
the separate Unix caller and the protected registered/enabled list, authenticates
to the fixed HTTPS `/installation/repositories` endpoint and requires one exact
repository with no redirects or pagination ambiguity. GitHub documents the
[repository-scoped GITHUB_TOKEN](https://docs.github.com/en/actions/concepts/security/github_token)
and [installation repository API](https://docs.github.com/en/rest/apps/installations#list-repositories-accessible-to-the-app-installation).
This proves repository authority; the optional GitHub workflow ACL provides the
stronger workflow/ref restriction. The token grants no arbitrary host command.

Protected configuration derives the canonical HTTPS remote, `main`, and both
root paths. Existing per-root locks, clean/origin/branch checks, native ownership
and fast-forward-only updates remain in force. The helper fetches as each root's
existing owner and reports a resulting SHA or precise failure separately for
Standard and Privileged. A partial failure does not roll back a successful root.
Resolve the reported conflict and rerun with a fresh workflow token; repeated
requests converge on current canonical `main`. Lock contention reports
`PROJECT_ROOT_REFRESH_ACTIVE` for that root. Remote branches and separate
worktrees remain untouched. Workflow concurrency serializes normal repeated
events and cancellation stays off.

The refresh UID receives no lifecycle command, owner App Server socket, protected
credential or arbitrary sudo access through this installation. The narrow root
helper retains the host access needed for the Privileged checkout. Its argument
grammar cannot accept a path, remote URL, revision or command. Installed source
and configuration must remain protected from the runner.

## Migrate without withdrawing unresolved recovery access

1. Identify any active, queued or uncertain old execution and recovery operation
   through its exact frozen source and authority. Preserve the existing General
   ACL/identity and old entrypoints needed to settle it; an open historical PR
   alone proves no active operation.
2. After those original obligations settle, the owner withdraws obsolete consumer
   refs/repositories from the privileged General ACL, retaining its exact
   Deployment lifecycle ref. The old qualifier already permits that restricted
   subset. This ordering introduces a temporary gap in automatic consumer
   refresh; lifecycle operation remains available. Do not remove required old
   access before settlement or expect the new installer to accept old own-namespace
   refresh refs as a transition grant.
3. Install the explicitly enabled isolated boundary and separately provision its
   runner. Project/review the new consumer workflow and complete its owner-owned
   publication. The missing file affects automatic refresh only.
4. Configure and read back the separate refresh group's chosen ACL mode. Run
   `refresh-check` and observe both resulting root SHAs through the real workflow.
   Reconcile retained legacy services separately under
   the [withdrawal obligations](../docs/legacy-retirement.md). No source merge,
   projection or Apply performs this remote ACL transition.

Historical protected snapshots retain only their original legacy refresh
eligibility until the owner settles that transition. A verified source with the
isolation capability never infers General refresh eligibility from paired roots,
including when its raw deployment snapshot omits the opt-in key. An unused General group in
owner-file mode may remain closed with workflow restriction enabled and an empty
allowlist only when its fully resolved trusted eligible workflow set is empty.
When a lifecycle or retained workflow is expected, its nonempty allowlist remains
required. No broadly accessible group is substituted.

Disposable qualification is available through
[`qualify_isolated_refresh.py`](ansible/tests/qualify_isolated_refresh.py). It
requires an owned privileged container, exercises the actual installed helper,
sudo/UID/filesystem boundaries and Git, and models only GitHub API and Git HTTPS
with local TLS fixtures. This is separate from live runner/ACL qualification;
no fixture proves a production rollout.
