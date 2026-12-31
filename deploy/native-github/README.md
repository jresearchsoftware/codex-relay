# GitHub App access for direct Native sessions

`relay-native-github <writer|reviewer> <owner/repo> <git|gh> <arguments…>`
runs one ordinary client command on the Debian App Server host. It works in
authorized direct Codex App sessions without a Controller admission or Reviewer
MCP. The caller chooses both the App and repository explicitly. The broker
checks its own per-App repository allowlist and verifies that the issued token
names exactly one repository and the requested permissions. It never uses the
owner's GitHub connector, GitHub login or a previous command's credential.

A Developer uses Writer for publication. An independent Reviewer uses Reviewer
for the exact-head review. The [Relay-local Native workflow](../../docs/codex/native-workflow.md)
owns the role instructions and workflow choices. The broker authenticates
access through Unix socket permissions. Every authorized caller may select
either App. Task authority, CI decisions and review independence remain the
callers' responsibility.

Find the installed launcher with `command -v relay-native-github`. App and
repository are positional arguments, as shown above. The wrapper supports Git
commands and the built-in `gh api`,
`pr`, `run`, `issue`, `repo` and `workflow` groups. Git uses an HTTPS credential
helper limited to the selected GitHub path. Run Git in a checkout owned by the
calling OS account, with trusted local configuration and hooks. The wrapper's
isolated Git configuration does not carry over `safe.directory` exceptions.
Git authentication commands, shared `gh`
login/configuration, gh aliases and extensions are outside the wrapper contract.
Use explicit command arguments and body input. Keep any mutating command's
readback and replay decisions with the caller.

## End-to-end Native example

This is one synthetic assignment: Task #123 in `example-org/relay-test`, branch
`task/123-native-example` and PR #12 targeting `main`. Private routing stays in
the original conversation; never publish real thread/turn IDs or histories. Replace all sample values, text and
evidence with the actual authorized assignment and observations. Writer and
Reviewer are separate participants. Compare App user IDs and logins with the
deployment owner's expected identities or accepted attribution evidence;
reading an unfamiliar author back from its own PR does not establish that it
is the configured App. Never read or copy protected broker configuration or keys
to obtain these values from an agent workspace.

### Developer: publish and complete the handoff

Start in the assigned, trusted checkout with ordinary HTTPS GitHub remotes,
no embedded credentials and the authorized Task branch checked out. Reconcile
prior assignment effects first. Use ordinary local commits and inspect all
introduced paths, modes and blobs before publication. For example, after
committing the intended change:

```sh
repo=example-org/relay-test
branch=task/123-native-example
candidate=$(git rev-parse HEAD)
git status --short --branch
git remote -v
git diff --stat origin/main...HEAD
git diff --raw origin/main...HEAD
git diff origin/main...HEAD
relay-native-github writer "$repo" git ls-remote origin "refs/heads/$branch"
relay-native-github writer "$repo" gh pr list --state all --head "$branch" \
  --json number,url,state,isDraft,author,baseRefName,headRefName,headRefOid
```

Compare the branch/ref and any PR with the assignment before each mutation. An
existing matching result is reused, including after a lost response. Reconcile
a conflicting, closed or merged result instead of creating another PR. For an
authorized existing PR, verify Draft before source changes. The first push below
creates an absent authorized branch; a later push must remain a fast-forward.
Do not force-push a mismatch away.

```sh
relay-native-github writer "$repo" git push origin "HEAD:refs/heads/$branch"
relay-native-github writer "$repo" git ls-remote origin "refs/heads/$branch"
```

The remote full SHA must equal `candidate`. If no matching PR exists, create
the one Draft with an ordinary body. The temporary files contain prose, never
credentials. This synthetic Task requires later installed verification, so its reference
is non-closing; ordinary completion prose supplies that intent without a
mandatory service field.

```sh
scratch=$(mktemp -d)
cat > "$scratch/draft.md" <<EOF
Execution workflow: Native
Task: https://github.com/example-org/relay-test/issues/123
Assignment: Original owner-authorized Native Task #123; private routing retained in the original conversation
Result head: $candidate
Handoff: Incomplete; validation and durable evidence pending.

Document the existing Native publication and independent review path.
EOF
relay-native-github writer "$repo" gh pr create --draft --base main \
  --head "$branch" --title 'Document Native publication and review' \
  --body-file "$scratch/draft.md"
```

The example creation returns PR #12. For reuse, take the number from the
verified matching PR. Read it back before editing; compare the Writer user
ID/login, both repository names, open state, Draft state, base, branch, full
head, Task and ordinary assignment attribution with the original assignment.

```sh
pr=12
relay-native-github writer "$repo" gh api "repos/$repo/pulls/$pr" \
  --jq '{number,url:.html_url,state,draft,author:{id:.user.id,login:.user.login},repository:.base.repo.full_name,base:.base.ref,head_repository:.head.repo.full_name,branch:.head.ref,head:.head.sha,body}'
```

Run all applicable assigned candidate checks and account for required checks
and environment coverage under the accepted validation guidance. Replace the
following synthetic report with actual results and adequate exact-head links;
its sample Actions run #456 is not evidence. Preserve material limitations and
warnings. Update the same PR body using REST, which also works when an installed
CLI's `pr edit` queries deprecated GraphQL fields.

```sh
cat > "$scratch/handoff.md" <<EOF
Execution workflow: Native
Task: https://github.com/example-org/relay-test/issues/123
Assignment: Original owner-authorized Native Task #123; private routing retained in the original conversation
Result head: $candidate
Handoff: Complete; independent exact-head review pending.

## Result
Document the existing Native publication and independent review path.

## Validation and limitations
Local assigned checks passed at $candidate; record their commands and results here.
Exact-head checks: https://github.com/example-org/relay-test/actions/runs/456
Record actual skips, environment coverage, warnings and dispositions here.
No deployment was performed. Integration and Issue closure remain owner actions.
EOF
relay-native-github writer "$repo" gh api --method PATCH "repos/$repo/pulls/$pr" \
  -F "body=@$scratch/handoff.md"
relay-native-github writer "$repo" gh api "repos/$repo/pulls/$pr" \
  --jq '{number,state,draft,author:{id:.user.id,login:.user.login},repository:.base.repo.full_name,base:.base.ref,head_repository:.head.repo.full_name,branch:.head.ref,head:.head.sha,body}'
```

Compare the durable body with the intended complete report and the live head.
Unreplaced template text or missing proof is an incomplete handoff: keep Draft.
Only after the actual report and assignment verify, mark this same PR Ready
and read back its state and head:

```sh
relay-native-github writer "$repo" gh pr ready "$pr"
relay-native-github writer "$repo" gh api "repos/$repo/pulls/$pr" \
  --jq '{number,url:.html_url,state,draft,head:.head.sha,body}'
```

Expect `state: open`, `draft: false` and the same full `candidate` in both the
PR and durable handoff. Return the PR URL, full SHA, evidence and limitations to
Task Coordinator. Ready records a completed execution handoff; required checks
and independent acceptance retain their separate force. A changed head requires
reconciliation and updated validation/handoff. An incomplete, blocked or
uncertain handoff stays Draft. After an uncertain push, create, body update or
Ready call, read the remote ref and matching PR before considering a retry.

### Reviewer: inspect, approve and read back

Accept a fresh independent assignment from Task Coordinator with live Task
authority, the exact PR and full SHA, evidence, limitations and prior findings.
The Developer cannot review this result. This example continues PR #12 with
synthetic full head `0123456789abcdef0123456789abcdef01234567`, supplied independently by the
Coordinator after publication. Start the Reviewer's own shell context:

```sh
repo=example-org/relay-test
pr=12
candidate=0123456789abcdef0123456789abcdef01234567
scratch=$(mktemp -d)
relay-native-github reviewer "$repo" gh api "repos/$repo/issues/123"
relay-native-github reviewer "$repo" gh api --paginate "repos/$repo/issues/123/comments?per_page=100"
relay-native-github reviewer "$repo" gh api "repos/$repo/pulls/$pr"
relay-native-github reviewer "$repo" gh api --paginate "repos/$repo/issues/$pr/comments?per_page=100"
relay-native-github reviewer "$repo" gh api --paginate "repos/$repo/pulls/$pr/reviews?per_page=100"
relay-native-github reviewer "$repo" gh api --paginate "repos/$repo/pulls/$pr/files?per_page=100"
relay-native-github reviewer "$repo" gh pr diff "$pr"
relay-native-github reviewer "$repo" gh api --paginate "repos/$repo/commits/$candidate/check-runs?per_page=100"
```

Verify Writer authorship, repository/base/branch, Ready state, Task/assignment link
and exact head. Inspect the complete substantive change against its base,
affected contracts and recovery paths, prior findings, actual validation and
supported warning surfaces. File names and green summaries alone are
insufficient. If API patches are omitted, truncated or capped, use the assigned
checkout's complete exact-head diff/content or report the gap before approval.
Inspect applicable check details, logs and annotations, for example synthetic
run #456 and check-run #789 after obtaining their real IDs from the records:

```sh
relay-native-github reviewer "$repo" gh run view 456 --log
relay-native-github reviewer "$repo" gh api --paginate "repos/$repo/check-runs/789/annotations?per_page=100"
```

Reviewer has no Contents or legacy commit-status read grant. Use PR API patches
or the available exact checkout for content. If required evidence needs another
permission or capable executor, obtain it through the authorized channel and
disclose the gap; broker access grants no permission expansion.

Resolve the strategy from live Task authority and the
[Reviewer guide](../../docs/codex/reviewer.md). `COMMENT` is a non-approving
assessment, not acceptance. For agreed requirements, the independent Reviewer may publish APPROVE or
REQUEST_CHANGES without another owner preview or permission. For a reserved
owner choice, send a substantive non-approving assessment for discussion and
preserve its attributable resolution before approval. A hold is not itself a
defect. CI and substantive review may overlap; required checks, validation gaps
and material warnings resolve before final approval. Retained assignments keep
their original publication permissions.

For agreed-requirement acceptance, publish `APPROVE` only when the independent substantive
assessment, authority and checks justify it. Prepare a real assessment, then
refresh the live Task/Decisions and PR immediately before the POST. Stop for a
changed head, authority or material evidence gap and reconcile it first.

```sh
cat > "$scratch/review.md" <<EOF
Execution workflow: Native
Task: https://github.com/example-org/relay-test/issues/123
Assignment: Original owner-authorized Native Task #123; private routing retained in the original conversation
Reviewed head: $candidate
Authority: Independent review of agreed requirements under the Native delegation.

Replace this paragraph with the independent assessment of the complete change,
criteria, primary checks, prior findings, warnings and any remaining limitations.
EOF
relay-native-github reviewer "$repo" gh api "repos/$repo/issues/123"
relay-native-github reviewer "$repo" gh api --paginate "repos/$repo/issues/123/comments?per_page=100"
relay-native-github reviewer "$repo" gh api "repos/$repo/pulls/$pr" \
  --jq '{number,state,draft,head:.head.sha,body}'
relay-native-github reviewer "$repo" gh api --method POST "repos/$repo/pulls/$pr/reviews" \
  -f "commit_id=$candidate" -f event=APPROVE -F "body=@$scratch/review.md" \
  --jq '{id,url:.html_url,author:{id:.user.id,login:.user.login},state,commit_id,body}'
```

For a substantiated blocking defect within agreed requirements, use
`event=REQUEST_CHANGES` with the same full `commit_id`, substantive findings and
readback. Coordinator manages corrections on the same PR; no executable CR or
new owner launch is needed. A changed head requires renewed assessment of the
complete result and affected evidence, reusing still-valid prior proof.

Never submit the placeholder assessment. Bind `commit_id` to the full reviewed
SHA even if the PR head appears unchanged. Suppose this synthetic POST returns
review ID #34; read that exact record back and compare the App user ID/login
with the expected independent Reviewer identity, state `APPROVED`, full
`commit_id` and current PR head:

```sh
review_id=34
relay-native-github reviewer "$repo" gh api "repos/$repo/pulls/$pr/reviews/$review_id" \
  --jq '{id,url:.html_url,author:{id:.user.id,login:.user.login},state,commit_id,body}'
relay-native-github reviewer "$repo" gh api "repos/$repo/pulls/$pr" \
  --jq '{number,url:.html_url,state,draft,head:.head.sha}'
```

Return the verified review URL/ID, Reviewer identity, reviewed SHA, current head,
substantive findings and any gaps to Task Coordinator. Approval of an older
head is historical; reassess a changed head before publishing a new acceptance.
After an uncertain POST, list all reviews again and reconcile author, body,
commit and state with the intended operation before retrying. This also applies
when a credential-retirement warning follows a successful mutation. A native
review supplies no merge or Issue-closure authority.

## Installation and Apply

Relay always installs the Native runtime from the same exact selected product
revision. Access is explicitly enabled by `environment.nativeGithub` in the
ordinary [deployment configuration](../README.md#installation-and-maintenance):

```json
"nativeGithub": {
  "enabled": true,
  "default": true,
  "users": ["root"]
}
```

This synthetic example selects this installation as the shared Privileged
command's default and authorizes root. Select the actual authorized OS users;
access to the socket permits either App. A fresh omitted/disabled configuration
grants no group access and starts no listener. `default` is an explicit Deployment
owner selection for PROD; TEST configurations leave it false. Another installation
cannot overwrite an existing default. Disablement leaves a selected default
pointing to the disabled instance, so requests fail visibly instead of moving.
To move the shared default, Apply `default: false` to the currently selected
installation, then Apply `default: true` to the new owner-selected PROD
installation. Each Apply can clear only its own selection. The intermediate
missing default fails clearly; TEST cannot clear another installation's default.

The existing installation namespace is the instance identifier. A dedicated
Standard App Server sets `RELAY_NATIVE_GITHUB_INSTANCE` to its own namespace,
including when its broker is disabled. The shared Privileged server uses the
explicit host default; no personal daemon environment is changed. An explicit
`--instance` overrides either default for that command:

```sh
# Real Task publication uses the configured PROD broker.
relay-native-github writer example-org/relay-test gh pr view 12
# Qualification selects TEST independently of checkout, repository and route.
relay-native-github --instance codex-relay-test reviewer example-org/relay-test gh pr view 12
```

Selection never scans available sockets or infers an installation from the
checkout or repository. Unknown, missing, disabled and unreachable instances
fail without fallback. `RELAY_NATIVE_GITHUB_SOCKET` is rejected by the installed
command with `NATIVE_GITHUB_SOCKET_OVERRIDE_CONFLICT`; remove the old override
and select a namespace. Direct invocation of legacy client modules is not the
managed interface.

Each installation uses its exact ordinary sealed release under
`/opt/<namespace>/releases/<revision>/reviewed-source/` for the public client,
broker, protocol and infrastructure-owned `github-app-auth.mjs` dependency,
all under `deploy/native-github/`. This executable closure needs no Controller
files or Rust Reviewer service. Retained Controller consumers re-export the same
App-auth implementation through their original module path; their permissions,
credential lifecycle and diagnostics remain unchanged. Existing artifact attestation owns
those immutable bytes; no second package/version cache is introduced. It owns a root-only config under
`/etc/<namespace>/native-github/`, an isolated access group,
`<namespace>-native-github-broker.socket` and `.service`, the socket
`/run/<namespace>-native-github-broker.sock`, and protected state under
`/var/lib/<namespace>/native-github/`. The public descriptor under
`/etc/codex-relay-native-github.d/instances/` contains only instance, revision and
routing paths. The shared `/usr/local/bin/relay-native-github` dispatcher has
stable installation-independent v1 bytes. Apply never replaces a different
shared command or another installation's descriptor/default. Conflicts are
reported before replacement. Removing TEST retains the shared command.
The registry's `.d` component cannot be an installation namespace. Managed
units/socket names are disjoint from the separate legacy broker even for the
default `codex-relay`; the valid namespace `codex-relay-native-github` also keeps
its own release/config/state paths. No namespace rename is required.

The existing base packages provide Node.js 22+, Git and gh. The existing
Writer/Reviewer App identities, repository lists and protected key references
supply the broker configuration; no key is copied into its public runtime or
descriptor. Writer retains its Contents/Workflows/PR write and Metadata, Issues,
Actions, Checks and statuses read grants. Reviewer retains Metadata, Issues,
Actions and Checks read and PR write; it has no Contents or legacy status read
permission. No App grant change is part of installation.

Read-only check plans missing or changed installation files without activating
services. When files match, it also verifies the selected default, access group,
listener and running broker revision through the same verifier as Apply. Drift
is reported as a planned change; the normal public post-check requires a clean
Ansible recap and therefore refuses that drift. A check never connects to a
known stopped broker to activate it through its socket.

The full Apply traversal provisions account/group changes before final Standard consistency
and activation. It checks direct Native work before managed installation changes
and again immediately before disrupting an active Standard service. Original
legacy obligations must settle through their frozen source before withdrawal. Keep new Native work held during
owner maintenance. These are point-in-time observations, not an atomic exclusion
of future App input. An active/queued/unknown thread prevents disruption.
The Standard service exposes only the public registry in its restricted `/etc`;
protected broker config and keys remain outside its namespace. Custom Standard
sandboxes must also allow the selected public runtime, dispatcher and socket.
Its public account files are installation-owned lifetime copies: provisioning a
neighbor cannot unlink a running server's NSS view. Own same-revision maintenance
detects changed host account bytes or effective groups and safely refreshes the
view; every native start also refreshes it. Already running processes retain
their existing account bytes until that maintenance or start. See the
[Standard lifecycle](../app-server.md#upgrading-an-active-server).

The full traversal verifies exact installed runtime bytes, listener state and the active
broker's revision/command. An unchanged enabled Apply preserves the broker PID.
A changed runtime/configuration drains existing commands before replacement;
a stop timeout fails maintenance and retains the old process and cleanup state.
It does not kill a credentialed command. Repeat the same Apply after work drains.
Disablement stops new access and retries retained revocations without opening a
listener. An outstanding retirement is reported visibly and its state is kept.
Do not remove that state to clear a warning.

## Adopt the separately installed broker

Before eventual rollout, the Deployment owner verifies the accepted revision,
PROD namespace, current Apps/repository/key references, all authorized legacy
group members and the desired Standard/Privileged selections. Hold new Native
work and settle original legacy obligations through their accepted source;
wait for credentialed Native commands to finish. Add
`"adoptLegacy": true` alongside `enabled: true`, `default: true` and a `users`
list retaining every legacy member, including users with that primary group
(managed Standard is appended automatically).
Run ordinary Apply with that owner-reviewed configuration. Keep `adoptLegacy`
in subsequent configurations for this adopted installation.
Explicit disablement can retain that adoption selection with `enabled: false`;
adoption does not force activation or selection as the shared default.

The migration recognizes the accepted separate launcher, units and exact runtime
closure, including its original `controller/src/github-app-auth.mjs` path and
exact historical file hashes. That retained rollback identity is separate from
the new Controller-free managed closure; do not rebuild old files from current
source. It requires the existing protected App configuration to match the
selected identities, repositories and key references. An unknown layout,
conflicting ownership or outstanding legacy lease refuses adoption. Existing
manually activated state is never silently treated as a fresh disabled install.
Resolve the diagnostic and retry normal Apply; do not overwrite unknown files.

Native upgrade Preflight uses the same read-only adoption predicates as execution.
Any `*.lease*` command or retirement record refuses with
`NATIVE_GITHUB_LEGACY_COMMANDS_OR_RETIREMENT_PENDING`; an unselected legacy primary
or supplementary group member refuses with
`NATIVE_GITHUB_LEGACY_MEMBERSHIP_SELECTION_REQUIRED`. Unreadable required evidence
fails closed. Preview leaves the existing installation unchanged. Execution
checks these dynamic facts again before Broker mutation, so a clean preview does
not reserve a later adoption or permit work to resume during maintenance.

Initial adoption requires the old broker's credential/retirement store to drain
before it disables the old units. It then uses this installation's managed
socket, access group and private state directory, retaining every explicitly
selected authorized user. The old runtime, configuration, client state, units
and unrelated files remain available and unchanged. New credential obligations
always belong to this namespace's private state, including during rollback.
Verify both App identities,
real Git and gh access, exact process revision and empty/pending retirement state.
Check the Standard process's effective groups and linked current account views
through normal maintenance before releasing work.

Only one namespace can own those legacy resources. Its protected descriptor
reserves ownership before the first service/group effect, including during an
interrupted adoption. Another namespace's adoption request is refused even when
disabled. Resume the original installation's normal Apply after a failure;
do not remove its descriptor to bypass an ownership diagnostic.

The following root-only component maintenance entrypoint is available from the
selected accepted installed source. It uses the named protected descriptor and
existing state; it grants no deployment authority. During a failed full Apply,
prefer its original operation/recovery before separate component administration.

```sh
# Retry cleanup with the listener disabled; retained records stay private.
python3 -I /opt/codex-relay/current/reviewed-source/deploy/native_github_lifecycle.py --instance codex-relay --action recover
# Roll back only an adopted broker to its verified retained legacy runtime.
python3 -I /opt/codex-relay/current/reviewed-source/deploy/native_github_lifecycle.py --instance codex-relay --action rollback-legacy
# Retire and remove a selected TEST listener/units; shared command,
# other instances, protected keys and retained state are preserved.
python3 -I /opt/codex-relay/current/reviewed-source/deploy/native_github_lifecycle.py --instance codex-relay-test --action remove
```

Replace the synthetic installation paths/names with the verified installation.
Rollback keeps the same namespaced units/socket/group/state and selects the
hash-verified retained legacy runtime and configuration identities. The old
global units remain disabled. The dispatcher supplies the selected socket to
the old client for that command only; inherited socket overrides remain an error.
Only the adopted descriptor is marked `legacyRuntime: true`. Inspect that
descriptor and its managed units after an uncertain rollback instead of replaying it. Normal
Apply with the retained adoption selection re-adopts it. Removal is refused
while cleanup is pending; a rolled-back instance must first be re-adopted.
An adopted installation retains a disabled ownership descriptor while its
legacy state is retained; ordinary namespaces remove their descriptor. This
keeps another installation from acquiring legacy state after removal and lets
the original installation re-Apply with its retained adoption selection.
Ordinary removal deletes its generated App-reference config as well as its
descriptor/units so that the same namespace can be installed again. Protected
keys, private retirement state and unrelated files are preserved.
Original legacy credentials, leases, sockets and journals require settlement
through their frozen runtime before withdrawal; follow the
[retirement obligations](../../docs/legacy-retirement.md).

## Credential lifetime and recovery

The broker stores a root-only record before delivering an installation token
over the socket. Git receives it through the command-scoped helper protocol.
The gh process receives it through its command environment. The client passes
no token in arguments, remote URLs, repository files or persistent login
configuration. Use standard non-debug commands. The token can be read by
an authorized process that speaks this local socket protocol or inspects a
credentialed client. Avoid custom hooks, aliases, tracing and process dumps
around credentialed commands.

A new command always obtains a fresh token. The client terminates an active
command before its token expires and forwards interrupts to its process group.
For a long watch, reconnect with a fresh read after exit. There is no automatic
replay of commands. At completion or when the client disconnects, the broker
revokes the token. Recovery retries protected records after restart and while
the broker is active. If the broker cannot observe the response to an issuance
request, no credential is delivered and any unobserved issuance is bounded by
GitHub expiry. Expiry is also the outer bound when the host cannot revoke.
The wrapper reports a failed or uncertain retirement even if a GitHub mutation
succeeded; read back the remote ref or PR state before contemplating a retry.

| Diagnostic | Deployment or caller check |
| --- | --- |
| `NATIVE_GITHUB_INSTANCE_REQUIRED` / `NATIVE_GITHUB_INSTANCE_UNKNOWN` / `NATIVE_GITHUB_INSTANCE_DISABLED` | Select the intended namespace explicitly or repair its owner-configured default/enablement. |
| `NATIVE_GITHUB_SOCKET_OVERRIDE_CONFLICT` | Remove the obsolete socket override and use `--instance`. |
| `NATIVE_GITHUB_LEGACY_ADOPTION_REQUIRED` / `NATIVE_GITHUB_OWNERSHIP_CONFLICT` | Reconcile the verified legacy installation or conflicting file before replacement. |
| `NATIVE_GITHUB_IDENTITY_REQUIRED` / `NATIVE_GITHUB_REPOSITORY_DENIED` | Check the explicit App selector and its repository allowlist. |
| `NATIVE_GITHUB_DISCONNECTED` / `NATIVE_GITHUB_TIMEOUT` | Check service health, socket group membership, sandbox visibility, configured key paths and GitHub connectivity. The systemd journal contains categorical diagnostics. |
| `NATIVE_GITHUB_CONFIGURATION_INVALID` | Check both distinct App identities, root ownership and path/mode requirements. |
| `NATIVE_GITHUB_ISSUANCE_FAILED` / `NATIVE_GITHUB_PERMISSIONS_UNVERIFIED` / `NATIVE_GITHUB_REPOSITORY_UNVERIFIED` | Check App installation binding, key, exact permissions and access to the named repository. |
| `NATIVE_GITHUB_REVOCATION_PENDING` | Keep private state in place for recovery and inspect the operation's remote result before any retry. |

For ordinary disablement, set `enabled: false` and run the same normal Apply.
Keep protected state on uncertain retirement and use the named recovery above.
The shared launcher belongs to all installations and is retained when one is
removed. Resolve any original legacy credential obligations through their
frozen source before withdrawing that runtime.

## Disposable TEST evidence

Run with the installed client from direct standard and privileged sessions,
with no ready event, admission or manual token material. Run two overlapping
commands with distinct App/repository selections as one authorized OS caller.
Use an independently assigned Reviewer for the real review. Read back the
remote ref, Draft PR author and exact head, review author, commit and verdict.
Exercise missing/unknown selection, out-of-list repositories, absent
configuration, expiry, fresh command renewal, cancellation, broker restart
and rollback. Confirm the owner CLI login and independent Native sessions
retain their expected access. Settle any existing legacy obligation before
withdrawal through its original runtime and authority. Record redacted actor/ref/permission and lifecycle observations. The
local fixture tests use synthetic credentials and supplement that host proof.
