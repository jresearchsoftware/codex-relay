# GitHub App access for direct Native sessions

`relay-native-github <writer|reviewer> <owner/repo> <git|gh> <arguments…>`
runs one ordinary client command on the Debian App Server host. It works in
authorized direct Codex App sessions without a Controller admission or Reviewer
MCP. The caller chooses both the App and repository explicitly. The broker
checks its own per-App repository allowlist and verifies that the issued token
names exactly one repository and the requested permissions. It never uses the
owner's GitHub connector, GitHub login or a previous command's credential.

A Developer uses Writer for publication. An independent Reviewer uses Reviewer
for the exact-head review. [Task #375](https://github.com/jresearchsoftware/codex-relay/issues/375)
owns the role instructions and workflow choices. The broker authenticates
access through Unix socket permissions. Every authorized caller may select
either App. Task authority, CI decisions and review independence remain the
callers' responsibility.

From a checkout with ordinary HTTPS GitHub remotes and without embedded
credentials, use the same commands as usual with the wrapper prefix:

```sh
relay-native-github writer example-org/relay-test git fetch origin
relay-native-github writer example-org/relay-test git push origin HEAD:refs/heads/example-task
relay-native-github writer example-org/relay-test gh pr create --draft --base main --head example-task --title 'Example change' --body 'Related to #123'
relay-native-github reviewer example-org/relay-test gh pr view 12 --json headRefOid,author
relay-native-github reviewer example-org/relay-test gh api repos/example-org/relay-test/pulls/12/files
relay-native-github reviewer example-org/relay-test gh api repos/example-org/relay-test/commits/EXACT_HEAD/check-runs
relay-native-github reviewer example-org/relay-test gh api --method POST repos/example-org/relay-test/pulls/12/reviews -f commit_id=EXACT_HEAD -f event=COMMENT -f body='Reviewed the exact candidate.'
```

Replace the example IDs, body and commit SHA with the authorized values. Use
`gh api` to update a Draft PR if the installed CLI's PR edit calls deprecated
GraphQL fields. The wrapper supports Git commands and the built-in `gh api`,
`pr`, `run`, `issue`, `repo` and `workflow` groups. Git uses an HTTPS credential
helper limited to the selected GitHub path. Run Git in a checkout owned by the
calling OS account, with trusted local configuration and hooks. The wrapper's
isolated Git configuration does not carry over `safe.directory` exceptions.
Git authentication commands, shared `gh`
login/configuration, gh aliases and extensions are outside the wrapper contract.
Use explicit command arguments and body input. Keep any mutating command's
readback and replay decisions with the caller.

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
