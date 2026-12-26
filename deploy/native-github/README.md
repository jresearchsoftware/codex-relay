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
`task/123-native-example`, PR #12 targeting `main`, and Task Coordinator thread
`11111111-2222-4333-8444-555555555555`. Replace all sample values, text and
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
credentials. This synthetic Task uses `keep-open`, so its reference is non-closing.

```sh
scratch=$(mktemp -d)
cat > "$scratch/draft.md" <<EOF
Execution workflow: Native
Task: https://github.com/example-org/relay-test/issues/123
Task Coordinator thread: 11111111-2222-4333-8444-555555555555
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
head, Task and Coordinator thread with the original assignment.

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
Task Coordinator thread: 11111111-2222-4333-8444-555555555555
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
synthetic full head `0123456789abcdef0123456789abcdef01234567`, supplied by the
Coordinator after the Writer handoff. Start the Reviewer's own shell context:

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

Verify Writer authorship, repository/base/branch, Ready state, Task/thread link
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
assessment, not acceptance. In Deliberative mode send a substantive non-approving
assessment for owner discussion and wait for an explicit trusted Task Decision
before approval. A hold is not itself a defect. In either mode, publishing
`REQUEST_CHANGES` requires owner authorization after a negative preview.

For Direct acceptance, publish `APPROVE` only when the independent substantive
assessment, authority and checks justify it. Prepare a real assessment, then
refresh the live Task/Decisions and PR immediately before the POST. Stop for a
changed head, authority or material evidence gap and reconcile it first.

```sh
cat > "$scratch/review.md" <<EOF
Execution workflow: Native
Task: https://github.com/example-org/relay-test/issues/123
Task Coordinator thread: 11111111-2222-4333-8444-555555555555
Reviewed head: $candidate
Authority: Owner-authorized Direct independent review of this assignment.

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

## Deployment owner installation

Install the four runtime pieces from the same exact accepted revision: the
three modules in this directory and
`controller/src/github-app-auth.mjs`, preserving their repository-relative paths
under the root-owned, non-worker-writable `/opt/codex-relay-native-github`.
Install the supplied launcher as `/usr/local/bin/relay-native-github` mode 0755.
Leave `/opt/codex-relay-native-github/client-state` absent or install it as an
empty root-owned mode-0755 directory. The clients use this isolated configuration
location and disable global/system Git configuration. Install Debian Git and
gh at `/usr/bin` and Node.js 22 or newer at `/usr/bin/node`.

Create a dedicated system group `codex-relay-native-github`. Enroll only the
OS identities for the selected Native targets. A standard sandbox must permit
the launcher and Git/gh execution, GitHub networking and access to the
installed client modules and Unix socket. With the managed Debian App Server
profile's minimal filesystem reads, add read entries for
`/opt/codex-relay-native-github/deploy/native-github/client.mjs`,
`/opt/codex-relay-native-github/deploy/native-github/protocol.mjs` and
`/run/codex-relay-native-github.sock` to the selected Native target's filesystem
profile. Its protected App credentials and broker state stay outside its
allowed filesystem. Use a separate OS identity for the Native service if an
existing Controller-only worker must be unable to connect. A host whose Native and
Controller commands share one authorized UID and the same socket visibility
grants both access. A privileged target uses the same explicit command and
configuration. Root can bypass Unix permissions and read local broker state.
Process-environment isolation cannot protect a token from processes with access
to the client under the same UID or equivalent privilege. The socket is an
authority boundary for OS principals, not a way to isolate untrusted agents
sharing an account. Restart or reauthenticate the selected Native service
as needed to load its supplementary group.

Install a root-owned mode-0600 `/etc/codex-relay-native-github.json` using
[the example](config.example.json). Use distinct App IDs and installation IDs,
each with a fixed key path under protected root-owned directories. The existing
Writer key may be reused at its root-only mode-0600 path. Reviewer may reuse its
installed root-owned mode-0600 or mode-0640 key with the existing designated
Reviewer group. Keep private keys and this configuration outside the deployed
source and all agent workspaces.

- Writer requests Metadata, Issues, Actions, Checks and Commit statuses read,
  plus Contents, Workflows and Pull requests write, as in Controller Developer
  publication. Verify those grants when preparing the existing Writer App.
- Reviewer requests Metadata, Issues, Actions and Checks read and Pull requests
  write, using the existing Reviewer App installation contract. No App
  permission expansion is required. Use PR API patches/files or an available
  checkout for candidate content. Authenticated Git fetch of a private
  repository or legacy commit-status access as Reviewer would need a separate
  permission decision.

Install the supplied `.socket` and `.service` units in
`/etc/systemd/system`, reload systemd and enable/start
`codex-relay-native-github.socket`. A successful client connection activates
the broker. Qualify against an authorized disposable TEST installation before
enrolling a pilot. The deploy owner installs this optional component separately
from normal Relay Apply and restarts it after an exact-version upgrade or App
configuration change. No Controller env, admission, key permissions, socket,
lease or journal is replaced by this installation.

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
| `NATIVE_GITHUB_IDENTITY_REQUIRED` / `NATIVE_GITHUB_REPOSITORY_DENIED` | Check the explicit App selector and its repository allowlist. |
| `NATIVE_GITHUB_DISCONNECTED` / `NATIVE_GITHUB_TIMEOUT` | Check service health, socket group membership, sandbox visibility, configured key paths and GitHub connectivity. The systemd journal contains categorical diagnostics. |
| `NATIVE_GITHUB_CONFIGURATION_INVALID` | Check both distinct App identities, root ownership and path/mode requirements. |
| `NATIVE_GITHUB_ISSUANCE_FAILED` / `NATIVE_GITHUB_PERMISSIONS_UNVERIFIED` / `NATIVE_GITHUB_REPOSITORY_UNVERIFIED` | Check App installation binding, key, exact permissions and access to the named repository. |
| `NATIVE_GITHUB_REVOCATION_PENDING` | Keep private state in place for recovery and inspect the operation's remote result before any retry. |

To roll back, first stop starting Native commands, drain active commands and
let the broker retire any pending records. Stop and disable the Native socket
and stop its service. Keep the protected state if retirement is uncertain.
Restart the matching broker to reconcile retained records or wait for confirmed
expiry before removing them. Remove the Native launcher, units and group access
when no longer needed. Existing Controller commands continue to use their
original credential path and leases throughout.

## Disposable TEST evidence

Run with the installed client from direct standard and privileged sessions,
with no ready event, admission or manual token material. Run two overlapping
commands with distinct App/repository selections as one authorized OS caller.
Use an independently assigned Reviewer for the real review. Read back the
remote ref, Draft PR author and exact head, review author, commit and verdict.
Exercise missing/unknown selection, out-of-list repositories, absent
configuration, expiry, fresh command renewal, cancellation, broker restart
and rollback. Confirm the owner CLI login and a Controller lease are usable
throughout, using the existing Controller recovery route for any interrupted
attempt. Record redacted actor/ref/permission and lifecycle observations. The
local fixture tests use synthetic credentials and supplement that host proof.
