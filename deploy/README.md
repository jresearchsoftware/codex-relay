# Relay deployment

Relay owns installation, build, release selection, permissions, services,
upgrade, rollback and verification. Consumers supply a versioned JSON input
and invoke `deploy/relay-deploy.py` from the selected Relay source. The
`ansible/` directory is an internal backend, not a consumer API. Consumers do
not copy or maintain its inventory, roles, tasks or handlers.

The ordinary owner-facing install/update command is `--phase install`. Read the
[Git-managed installation guide](../docs/git-managed-installation.md) for its
frozen product/config pair, automatic strategy selection, private lifecycle
workflow, generated integration directories and reviewed PROD cutover. The
phase-specific commands below remain expert and retained compatibility APIs;
their prepublication/configuration comparison rules are not Git Apply gates.

For disposable TEST, use the standing
[TEST Environment Authority](../docs/execution-policy.md#test-environment-authority).
The owning execution can provision or expand TEST resources within established
authority, including TEST-specific configuration of shared services when the
effects preserve PROD and other non-TEST users. Use suitable shells, tools,
integration and cleanup for TEST setup. Exercise the actual installed interface
when qualifying the product lifecycle and report the observed identities and
results. Product-source acceptance and normal owner-triggered deployment follow
the [Task workflow](../docs/task-workflow.md#owner-acceptance-and-execution-routes).

## Inputs and invocation

Start with [example.json](example.json). Its identities and host are synthetic.
The [validator and compiler](config.py) define configuration version 1:

| Input | Meaning |
| --- | --- |
| `source.repository`, optional `source.revision` | Trusted repository and deployment selector; omitted revision means `main` |
| `target` | Host, root authorization, Ansible `ssh` (default) or `local` connection, and host fingerprint; SSH also uses the existing key reference and identity fingerprint |
| `consumer` | The existing [runtime consumer configuration](../consumer/README.md), including separate Apps, repository, policy and credential file references |
| `consumer.repositoryAppServerTargets` | Optional per-repository App Server Unix socket and task checkout parent |
| `environment` | Namespace, Unix identities, runner names/group/labels, existing ingress/network properties and consumer runtime options |
| `environment.appServer` | Optional boolean; `true` installs the separate persistent non-root Codex App Server and private control socket. First activation is owner-controlled. Seamless Apply upgrades an active instance after drain. |
| `environment.nativeGithub` | Optional `{enabled, default, adoptLegacy, users}` selects access, the explicit host PROD default, legacy adoption and authorized OS users for this installation's always-installed Native broker. See [installation and migration](native-github/README.md#installation-and-apply). |
| `environment.repository` | Required lifecycle/Production Runner anchor for plural `consumer.repositories`; must be a configured target. Singleton inputs keep their existing repository |
| `environment.generalRunner.scope`, `environment.generalRunner.group` | Optional general-runner registration scope and its dedicated organization runner group; omitted scope preserves repository registration |
| `environment.localApply` | Owner checkout `{ "configPath": "deploy/relay.json" }`, retained installed-snapshot `{ "source": "installed" }`, or Git desired state `{ "source": "git", "repository": "owner/private-deployment", "configPath": "prod/relay.json" }` |
| `environment.compatibilityLinks` | Optional old invocation paths retained during a consumer's workflow migration |
| `environment.ingress.publicAddresses` | Explicit public IPv4/IPv6 addresses for ACME; independent of SSH `target.host` |
| `environment.tls.source` | Optional protected existing certificate/key references, validated before reuse |
| `environment.tls.acme` | Optional contact and HTTP-01 webroot for the admitted shared Docker ingress |
| `environment.reviewerCredential.sourceKeyFile` | Optional existing owner-provisioned Reviewer App private-key reference |
| `environment.reviewerRepositories` | Optional nonempty Reviewer target list; omitted means the complete configured Writer target list |
| `environment.writerCredential.sourceKeyFile` | Optional existing owner-provisioned Writer App private-key reference |
| `environment.codexCredential.sourceTokenFile` | Optional existing owner-provisioned Codex access-token reference |

Configuration contains literal data and secret **references**, never private
keys, tokens, templates, commands or backend variables. Unknown fields,
duplicate keys, unsafe paths and overlapping identities are rejected. The
runtime's existing validator remains authoritative for `consumer`.

For another consumer on the same host, opt in to isolated service identities:

```json
"instance": {"reviewerPort": 18787, "publicationEnabled": false}
```

Place this object under `environment`. The port above is synthetic: select an
unused unprivileged port from owner-controlled host/ingress configuration.
Relay derives the Reviewer, recovery service/timer, production runner, general
runner and retired Controller/proxy unit names from `environment.namespace`,
using the suffixes `-reviewer`, `-reviewer-recovery`, `-runner`, `-general-runner`,
`-controller` and `-openai-mtls-proxy`. Configuration, state, credentials and
runtime paths stay in that namespace. All consumer paths must be under its
`/opt`, `/etc` or `/var/lib`
roots. Supply distinct protected Writer/Reviewer identities and ingress for
each consumer; the managed General Runner pool may reuse its runner account,
and protected configuration selects each consumer's runtime account.
Do not reuse an existing consumer's namespace or credentials
directory. Preflight rejects existing units bound to another installation or
an installed Reviewer configuration with targets outside the requested Reviewer
repository set. Preflight accepts either singleton `repository` or plural
`repositories` configuration and ignores target order and duplicates. It permits
adding targets to the same instance while retaining its installed targets in
the expert compatibility route. Git Apply uses the reviewed desired target set,
including removals, while retaining actual service, Unix identity, credential
and namespace collision checks.

### App Server execution targets

Add `repositoryAppServerTargets` under `consumer` in the reviewed deployment
configuration. Keys exactly match configured `repository` or `repositories`
entries. A single target can share its socket with other entries on the same
host. This example uses synthetic repository and host paths.

```json
"repositoryAppServerTargets": {
  "example-org/sample-project": {
    "socketPath": "/run/example-codex/app-server.sock",
    "workspaceRoot": "/srv/example-relay/app-server-work",
    "projectRoot": "/srv/projects/sample-project"
  }
}
```

- `socketPath` is the absolute filesystem path of the intended local App
  Server instance's private Unix socket. Use an owner-provisioned endpoint
  that the installed Relay adapter can access under its trusted identity.
- `workspaceRoot` is the absolute parent for that repository's isolated
  attempt checkouts. The Relay controller needs to create checkouts under
  this directory, and the intended App Server needs access to the resulting
  checkout. Relay binds execution to the configured socket and checkout.
- Optional `projectRoot` is the canonical absolute path of the folder saved for
  this repository on the same Desktop Remote Control connection. Give each
  repository its own stable saved folder. `workspaceRoot` can use that same
  repository-specific folder or a separate directory tree. Copy the path from
  the saved project in Desktop and keep the display name of your choice.
- Optional `teamWorkflow: "coordinator-developer-v1"` adopts the
  Coordinator–Developer pilot for this repository. Supply a trusted native
  `developer` role in the project configuration. Use the existing
  `codex-ready-app-server` command for each Task. With Subagents On, it opens
  the Coordinator in the original attempt and delegates implementation at the
  admitted profile. Subagents Off uses the direct route. The pilot requires
  native V2 delegation and idle wake. Fast and Standard use the native
  service-tier selection. An explicit Fast profile requires the native
  Coordinator selection to confirm priority and the advertised Developer tier
  to support it. The [runtime contract](../runtime/README.md#app-server-execution)
  describes the role and settlement evidence.
- Optional `developerPublication: "github-native-v1"` selects ordinary,
  authenticated Developer Git/GitHub publication for a Coordinator–Developer
  target with Subagents On. Apply installs the versioned Git and gh client
  and checks it through the existing managed App Server. Each selected target
  must prove scoped issuance, renewal, Git transport, PR and CI access, and
  workspace isolation before Apply changes publication mode. See
  [Developer publication](app-server.md#developer-publication-in-disposable-test).

Use the accepted product revision containing this contract with the reviewed
deployment configuration for the ordinary Git-managed installation. The
installer projects the map into protected `consumer.json`. The execution
digest binds the installed values. Writer selects the App Server result
contract at admission for both direct and team attempts. Reconcile active
attempts with their original binding before replacing the target. An installed
upgrade leaves the result contract of retained admissions unchanged.

For the supported Debian setup, set `environment.appServer` to `true` and use
`/run/<namespace>-app-server/control.sock`. The managed setup provisions
`/var/lib/<namespace>/app-server-work/checkouts` as a common parent where
repository-specific directories can be provisioned. Relay installs one
persistent native server under a dedicated namespaced non-root identity,
separate HOME/CODEX_HOME and authentication, the managed `:danger-full-access` profile, and a private systemd socket proxy for the trusted General Runner.
The checkout parent has mode `2750` beneath a `0750` traversal boundary owned by
the runner and dedicated service group. Legacy CLI workers cannot traverse that
boundary. The existing General Runner keeps its groups and lifecycle. The owner
performs initial activation, login and pairing. Subsequent Seamless Apply operations
drain active attempts, apply changed inputs to the running managed server and
verify the native endpoint before resuming admission.
Follow the complete [second-server setup and pairing procedure](app-server.md).

External standard bindings need the managed `:danger-full-access` profile.
An explicitly selected owner-operated privileged binding uses its existing
native permissions. The Controller must be able to connect to the configured
socket as its routing identity. Launch preserves the daemon's configuration.
See the [runtime contract](../runtime/README.md#app-server-execution).

Task/Step naming is best effort; a harmless failure or mismatch does not stop
the correctly bound original thread. Native identity and execution effects
retain their reconciliation requirements.

Select or add the folder once on the paired Desktop connection. Reuse this
registration on later launches. Renaming its Desktop label preserves the path
binding. When moving the folder or changing connections, select the correct
folder on that connection and update the reviewed target through normal Apply.
Without `projectRoot` the adapter keeps the attempt directory as the native
thread cwd. See [setup and thread navigation](app-server.md#desktop-project-and-thread-navigation).

Omitting the map or a repository entry keeps manual execution
available. A `codex-ready-app-server` request without that repository's entry
requires the deployment owner to supply and install its binding before a fresh
request can execute.

### Automatic execution speed

Set `consumer.defaultProfile.speed` in the deployment document to select speed
for new automatic App Server attempts. For example, switch to Fast:

```json
{
  "cliModelId": "gpt-6.2-sol",
  "effort": "medium",
  "speed": "fast"
}
```

To switch back, set an explicit Standard selection in the same profile:

```json
{
  "cliModelId": "gpt-6.2-sol",
  "effort": "medium",
  "speed": "standard"
}
```

Use the normal reviewed deployment configuration and Apply process for either
change. Writer binds the selection at admission. Omit `speed` to continue using
the route's native defaults. Manual execution retains its own speed settings.

On the qualified Codex 0.173.0 interface, Relay sends `priority` for Fast,
the tier advertised as Fast for GPT-6.2 Sol, and sends `default` to reset
Codex to Standard. The native Standard selection clears any inherited Codex
tier override and Codex omits the tier from provider requests. Provider-side
defaults still apply. Ultrafast has its own tier and credit rates. [Codex model catalog](https://github.com/openai/codex/blob/rust-v0.173.0/codex-rs/models-manager/models.json)

Speed selects a service tier. Reasoning effort controls the model's reasoning
budget and can be set independently. Fast may consume more usage allowance
or credits for the same work, subject to the model, account and plan.
Writer reports the requested speed and, on App Server when available, the
server's selected tier at thread start. Backend processing and billing tier are
unavailable through these Relay execution interfaces. Native refusals and
observed tier drops surface through the ordinary failed execution route.

### Shared managed General Runner pool

Pool drain consumes the protected admission status. Active controllers can
finish within the drain window. An unresolved execution or publication stops
the drain with the observed run identities before runner changes proceed. For
a retained App Server attempt, use the
[exact-attempt settlement procedure](../controller/README.md#reconciling-an-exact-retained-app-server-attempt)
with separate host authority before retrying Apply.


Set `consumer.generalRunnerPool.desiredCapacity` to the desired number of
General Runners (1–32). This is one fixed-size pool across its eligible
repositories, not a capacity allocation per repository or Codex user.
`environment.generalRunner.name` identifies the physical pool independently of
the consumer namespace. Repositories sharing that pool use the same pool name,
runner account and runner-group restrictions. The protected Production Runner
remains separate.

Each physical runner has a unique GitHub registration, service and private
instance state. Pool members may share the General Runner Unix account.
Concurrent Codex attempts use the consumer's one non-root `runtimeUser` by
default, with separate checkout, HOME, CODEX_HOME, XDG/cache/tmp, diagnostics,
journal and process lifecycle. A separately configured repository can select a
different protected `runtimeUser` while using the same physical pool. Task and
PR content cannot choose that identity. Group overrides are not required.
One Writer installation can instead configure `consumer.repositories` as a
nonempty list of repository names, mutually exclusive with `consumer.repository`.
This is the trusted Writer/Reviewer target list, independent of automatic
workflow adoption. Configured targets may remain inactive for pool work.
Its App/installation, owner, controller settings, credentials, protected state
and managed pool remain shared. `environment.repository` explicitly selects
the existing lifecycle workflow and Production Runner provenance anchor; it
does not select a worker target. The trusted routing/recovery workflow sets
`RELAY_REPOSITORY` to its own configured repository. Every target uses that
repository's Task/PR authority and separate work, attempt and diagnostics roots.

Optional `consumer.repositoryRuntimeUsers` maps configured repository names to
trusted non-root runtime users; omitted entries retain `consumer.runtimeUser`.
Installation provisions the configured identities and private copies of the
same established Codex token using the existing credential staging contract.
The fixed launcher verifies its actual Unix user against the repository work
root. Task/PR content cannot choose users or credential paths. This does not
allocate extra runner capacity or create per-repository Apps or policy.

Installation preparation includes routing/recovery proposals for every explicitly
owner-managed configured target, including targets whose automatic work remains
inactive; see [per-repository preparation](#per-repository-installation-preparation).
Project or verify each target with the ordinary `workflow-project` or
`workflow-verify` command and an explicit `--repository owner/repository`.
Omitting this option retains the protected
`environment.repository` anchor. Projection manifests bind the selected target;
the installed consumer JSON and digest retain the complete shared configuration.
These source interfaces do not deploy, change GitHub App permissions or runner
ACLs, publish workflows, or establish native multi-repository qualification.

The installer derives a stable internal resource layout of at most 32 slots;
these are paths and fixed helper bindings, not 32 registered runners. Only the
desired physical members run. Capacity changes preserve original attempt
identity and retained evidence; changes to users, paths or pool identity do not
acquire that exception. Managed recovery runs on any available member and
selects the original evidence through the protected attempt envelope. It does
not require the owner to retain a retired physical runner or choose its slot.

The owner-controlled Apply reconciles registrations and services using an
installation GitHub App with the required organization Self-hosted runners
permission. Registration and removal tokens are derived on demand and stay
outside worker jobs. Pool state is protected under
`/var/lib/codex-relay-pools/<pool-name>` and runtime files under
`/opt/codex-relay-pools/<pool-name>`. Reconciliation inspects an uncertain
mutation before continuing, retains busy members during contraction, and
preserves original-attempt publication/recovery. Actual Apply and external
runner-group access remain explicit owner operations within the authorized
target boundary. Source support grants no production mutation permission.

Current deployment input requires a managed pool, including capacity 1.
Original SERIAL and explicit-slot records retain only their historical reader
bindings; new scale-up does not introduce another execution model or require
per-runner names, Unix users or copied tokens.
Installed pool, permissions, model overlap and lifecycle claims require actual
qualification evidence.

For example, merge these synthetic fields into the existing owner configuration:

```json
{
  "consumer": {"generalRunnerPool": {"desiredCapacity": 4}},
  "environment": {
    "generalRunner": {
      "name": "shared-general", "user": "relay-general",
      "scope": "organization", "group": "trusted-general",
      "poolApp": {
        "appId": "123", "installationId": "456",
        "privateKeyFile": "/owner-private/runner-app.pem"
      }
    }
  }
}
```

The PEM path refers to the existing protected key on the target host. App JWT
signing, installation identity/permission qualification and token creation run
there as root through the configured Ansible connection. The PEM, installation
token and derived registration/removal tokens stay on that host. The controller
receives only bounded nonsecret preflight, transition and reconciliation receipts.
The installed root-only helper retains its exact revision/configuration checks,
pool lock, durable mutation reservations and reconciliation state machine.
The group must already be restricted to selected eligible repositories and exact
trusted workflow refs. Selected repositories may be a subset of the configured
targets and protected eligible peers. A selected repository may also remain
inactive with no selected workflow refs; configuration and group selection alone
do not require workflow adoption. Apply qualifies the entire selected
repository and workflow set against the current prospective owner configuration
and protected installed peer snapshots with the same pool identity. Peer source,
manifest and configuration bindings must agree; discovery never executes peer
code. Every selected workflow must be an exact configured routing/recovery ref
on that selected repository's trusted base branch, the optional fixed owner
lifecycle ref described below, or the fixed
`.github/workflows/codex-relay-project-root-refresh.yml@refs/heads/main` ref for
a configured Standard/Privileged pair on `main`. Refresh is an independent
optional selection; old routing/recovery-only ACLs remain valid during transition.
If either automatic routing/recovery ref is
selected, both must be present; inactive targets need neither. Qualification
runs under the deployment locks before lifecycle or backend mutations and runs
again before pool-state or runner
mutations. It neither writes runner-group ACLs nor grants App permissions.

For the existing `environment.localApply.source: installed` self-consumer,
the optional `.github/workflows/manual-main-production-deploy.yml` ref belongs
only to the protected `environment.repository` anchor at its trusted `main`
branch. It runs on General because lifecycle operations can restart the
Production Runner. It may be selected with or without automatic workflows;
other configured targets do not inherit it. The path is product-owned, not an
arbitrary additional workflow allowlist. Recognition does not publish the
workflow, change ACLs, authorize Apply or qualify installed execution.

For `environment.localApply.source: git`, the exact configured private deployment
repository owns that same fixed lifecycle path at `refs/heads/main`. It may also
be explicitly listed in `consumer.repositories` for ordinary Tasks. In that case
its eligible refs are its configured routing/recovery pair, the fixed lifecycle
ref and its fixed refresh ref when a pair is configured. Other consumers get
only their ordinary pair and any eligible fixed refresh ref. In that dual-role
repository, the lifecycle path must remain distinct from routing, recovery and
validation paths. An ordinary consumer in another repository may retain the
same filename for its own workflow; the filename alone grants no lifecycle role. A deployment
repository absent from the consumer allowlist remains lifecycle-only.
The automatic pair may be selected together, independently of lifecycle
selection; selecting lifecycle alone does not require ordinary Task adoption.
Protected peer snapshots can prove these compatible roles for one repository,
but conflicting automatic workflow pairs remain blocked. These are eligibility
checks, without runner-group, credential or privileged execution changes.

A selected peer without a qualifying protected installed snapshot fails closed.
Bootstrap supplies prospective authority only for its own consumer. Keep the
group selection aligned with that consumer and already installed eligible peers;
bringing additional consumers into service uses the existing staged installation
and owner-controlled runner-group administration. Apply does not install missing
peers or adjust external settings to make qualification pass.

Fresh SERIAL-to-pool migration is retired. Current managed-pool operations
retain [read-only compatibility](../docs/serial-pool-migration.md) for already
completed cutovers: exact original source/configuration, sealed attempt readers,
a stopped/disabled old listener and absent original registration remain verified.
The current command does not create migration state, stop a legacy runner or
remove its registration. Unknown, unfinished or unbound SERIAL state stops;
do not rename runners, delete receipts or edit historical gates to bypass it.
Original exact-attempt publication/recovery stays under its retained source and
authority. Source support is separate from installed TEST/PROD qualification.

Namespace upgrade, stop and reinstall retain shared physical services and
registrations. Pool contraction owns their retirement. Reinstall closes and
drains the target namespace's existing admission gate before retiring its
runtime; unrelated repository work and the pool remain available. Its original
lifecycle UUID stays in the existing reinstall journal. After successful
post-check, the same operation verifies, completes the journal and resumes
admission. A failure leaves admission closed and preserves that evidence.

For a Git-sourced ordinary upgrade, the independently selected and sealed
candidate reads the existing admission gate during drain. Each polling snapshot
uses the same Writer mutex as the installed helper; the candidate releases it
between polls. The installer then reacquires that mutex, repeats the drained
check, and retains it through cutover. This allows an accepted candidate to
recognize a valid administrative pre-dispatch receipt that the older installed
reader cannot interpret. It does not resolve an active or unknown attempt: use
the [pre-dispatch finalization procedure](../controller/README.md#pre-dispatch-admission-finalization)
first, with its original evidence and authorization. A failed or changed drain
remains a stop, and the operation preserves the existing gate and attempt history.

For an interrupted managed-pool reinstall, rerun the same exact configuration
and target with the existing `--phase reinstall --authorize-reinstall` options
plus `--authorize-lifecycle-recovery --lifecycle-recovery-operation <original-UUID>`.
The root helper validates the original journal, configuration, target and gate
before continuing. Other inventory blockers remain binding. A completed install
whose final resume failed receives post-check and same-operation resume without
another retirement or apply. These options do not retry a Codex attempt.

The App key must be available on the owner execution host performing Apply.
A workstation-only key reference does not qualify an installed GitHub lifecycle
job on another host; that path needs its own owner-provided protected credential
binding. The installer never copies the key or silently omits reconciliation.

Managed-pool `check` can plan missing instance roots and packages without creating
them. Each package needing installation reports
`MANAGED_POOL_CHECK_MODE_PACKAGE_PLAN=extract_verify` and contributes a planned
change, including when the root already exists. Extraction, installed-entrypoint
ownership/executable checks and the exact version probe run during Apply;
check mode does not execute the physical runner. Existing path, registration,
service and available archive preflight checks remain binding. A successful plan
does not prove package installation, registration, activation or Apply readiness.

### Managed execution slots and retained evidence

The deployment compiler derives 32 internal execution slots from the required
managed-pool configuration. Physical desired capacity is independently 1–32;
capacity 1 uses the same topology, source contract and reconciliation. Current
input does not select a separate SERIAL or caller-authored explicit-slot model.
The primary slot retains the top-level runtime paths, while other slot paths
remain fixed under `/opt/<namespace>/slots/<id>`,
`/etc/<namespace>/slots/<id>` and `/var/lib/<namespace>/slots/<id>`.

There is one installation-wide consumer digest, Writer identity, credential and
claim namespace. Admission selects a slot from the qualified native runner and
Unix identity; Task/worker input cannot choose identities or protected paths.
Desired physical capacity does not rewrite the internal slots or old digests.
Git-managed Apply publishes a changed desired capacity in the consumer
snapshot under the existing Writer lock for the active Apply operation.
The unchanged admission digest continues to bind original attempts.
Retained older explicit-slot/SERIAL attempts preserve their exact original
configuration and source readers; those schemas grant no fresh installation,
projection or execution option.

The source installer prepares private runtime, dispatch, diagnostic and launcher
bindings under the existing sudo and Bubblewrap boundary. Managed-pool Apply owns
physical General Runner registration and activation. Standalone general-runner
register/enable phases and their `--execution-slot` selector are retired.
The separate Production Runner keeps its existing owner registration controls.

Launcher reconciliation provisions plural-repository
`workRoot/repositories/<owner>/<repository>` ancestors with the established
runner owner, slot work group and mode `2770`. It does not walk or change
existing attempt contents. Cleanup retains no-follow traversal, private-mode,
pre-child inode and runtime-identity checks. Global lifecycle drain and exact
recovery continue to inspect retained attempts through their original protected
bindings.

Current projection uses `relay-workflows-v4`, per-run routing groups,
`queue: max` and cancellation disabled. Recovery retains its original-run group;
any active managed member transports it and trusted Writer selects the original
slot from the retained envelope. No new owner slot selector is required.
Source tests and generated workflows do not prove installed capacity,
same-UID containment, actual model overlap or consumer adoption. See the
[scheduling contract](../docs/concurrency-scheduling.md) and installed TEST
qualification below.

The automatic root Writer wrapper now waits at most 300 seconds for its existing
per-installation publication lock; its caller's 450-second invocation budget
includes that wait and the bounded 120-second Git operation. Timeout leaves the
original attempt for supported recovery and does not authorize another inference.
The independent manual Outcome socket retains its existing 60-second contract
and original uncertain-publication/recovery behavior.

To serve two repositories with one Reviewer, add the following under
`environment` in the owner-controlled deployment input:

```json
"reviewerRepositories": ["example-org/sample-project", "example-org/shared-governance"]
```

The compiler normalizes this list and renders `repository` for a singleton or
`repositories` for multiple targets in `reviewer-mcp.json`. All Reviewer settings
and the existing `consumer.reviewerApp` identity/installation remain shared.
The installation must already have access to every target. The Reviewer App
qualification helper runs its existing read-only installation and repository
probe for each configured target using that same identity; any failed probe
fails qualification. No additional Writer repository is configured.

Omitting `instance` preserves legacy unit identities, port 8787 and publication
configuration. Never opt an existing consumer into namespaced units as an
implicit migration: it needs a separate owner-controlled lifecycle plan.
For a new consumer, keep `publicationEnabled: false` through credential,
configuration, identity and ingress qualification. This sets
`REVIEWER_RELAY_ENABLED=false`; the valid runtime config still admits read-only
target checks. Enabling publication is a separate owner-authorized config
change after qualification. Service activation still requires the existing
explicit activation gate. Unconfigured legacy Apply does not register or
activate runners. Opting into the managed General Runner pool explicitly uses
its owner Apply reconciliation contract above; Production Runner activation
remains separate.
This setting does not authorize a native verdict or manage shared ingress/TLS.

### Manual Outcome capability and authority compatibility

An accepted upgrade of these sources adds schema `4.0` admission for Tasks already
marked `Authority model: github-native-v1`: current charter and trusted Decisions
replace the mandatory full public Request, and trusted Writer allocates Step at
admission. Native exact-head CR publication is independent of a replacement
Request or authored Step. Protected schema `3.0` in-flight attempts retain their
exact admitted Request/CR, Step and publication bindings. Installing source does
not rewrite those attempts or migrate an unmarked Task. See the
[controller contract](../controller/README.md#issue-publication-and-worker-handoff).
Fresh work on a qualified v4 installation requires current v4 authority;
unmarked/legacy Tasks and new v3 Task/CR chains stop rather than falling back to
older routing. Already-admitted old attempts retain exact completion/Outcome
and safe recovery. Missing or outdated required connected tools is an actionable
capability mismatch, not authority for legacy publication; see the
[current protocol capability contract](../reviewer/README.md#current-protocol-capabilities).

The installed `reviewer-mcp.json` can enable `manualOutcomeEnabled` and the fixed
`manualOutcomeClientPath` under the namespace's installation root. Omitted
capability configuration defaults to disabled. The source deployment template
registers it with the root-owned `relay-manual-outcome` wrapper; configuration
alone does not prove a working installed transport. Preserve-upgrade retains
the socket's prior activity/enablement, including an inactive newly added socket.
The existing owner-authorized Reviewer activation enables and starts the safe
installed socket/factory pair and verifies read-back; an older installation with
both units absent retains its existing activation path. This capability is
separate from native Reviewer verdict publication: `publicationEnabled: false`
still blocks native verdicts; an enabled manual capability only submits a claim
for an already admitted manual attempt to Writer. It never grants execution,
independent acceptance, merge or closure authority.

The transport is the existing qualified OpenAI mTLS ingress, followed by the
unprivileged Reviewer service, the fixed no-argument client, a namespace-local
Unix socket and a socket-activated root Writer service. Reviewer preserves
`NoNewPrivileges=true` and invokes no sudo transport. Caller JSON cannot select a
program, path, credential or Writer operation. Both installed wrappers clear the
environment and use fixed executables and configuration; the root wrapper takes
the existing `publication-v2.lock`. The client is root-owned and executable by
the Reviewer group; the socket is `root:<Reviewer group>` with mode `0660`; the
Writer wrapper is root-only. The generic worker/controller Writer entrypoint
rejects this capability-specific operation.

Reviewer retains its own App credential boundary. Only the root service reads
the separate Writer credentials and protected attempt store. Multi-repository
Reviewer configuration does not expand the explicit Writer repository allowlist.
The public MCP envelope is `{repository, task, run_id, result}` with positive
integer Task/run IDs and a complete canonical Outcome. Reviewer bounds serialized
arguments to 60,000 bytes within its existing 62,000-byte JSON-RPC request limit;
the protected transport separately caps input at 100 KiB and receipts at 32 KiB.
Neither layer truncates result evidence. Oversize input fails explicitly. Public
receipts report only `PUBLISHED`, `RECOVERED` or `DUPLICATE_SUPPRESSED` with the
exact native Outcome identity/body hash, or a bounded error code.

Current installed consumers keep their existing behavior until a separately
accepted supported upgrade and qualification. Source tests do not prove installed
socket permissions, process isolation, credentials or live TEST/PROD mTLS access.
Use the existing deployment/activation/ingress gates; no private installation or
permission repair path is implied.

### Fresh-owner preparation

Create and install distinct Writer and Reviewer Apps for the selected consumer
with the permissions in the [integration reference](../docs/integration-reference.md).
Record only their IDs, identities and protected key-file references in one
owner-controlled `relay.json`. Configure strict SSH host/key identities,
public DNS/ingress and the chosen runner policy. Before registration, prove the
external runner-group workflow/ref restrictions described in the
[activation boundary](../docs/self-dogfood-workflows.md#activation-boundary).
Repository labels and a workflow's `if` expression cannot establish that policy.

Before installation, prepare the distinct App installations and repository
permissions listed in the integration reference, record the intended production
and General runner groups, and restrict scheduling outside candidate-controlled
YAML to selected repositories and trusted exact workflow refs. Routing and
publication recovery use the configured base branch on General. Paired-main
Project Root refresh uses its fixed dedicated workflow ref on General. The Git-managed
owner lifecycle uses its deployment repository's exact `main` workflow ref on
General. The opt-in installed-source lifecycle also runs on General, from its
installation anchor. Verify the separate Production group's isolation under
its reviewed policy. Keep candidate validation on disposable runners. Place
owner-provisioned App keys and the Codex token at the protected references in
the durable config. Supply registration tokens later for missing runners. Configure the
public DNS address set and the owner-controlled ingress before TLS issuance.

`validate` reports invalid local schema/identity/path prerequisites. The
[inventory and bootstrap interface](#inventory-and-clean-install) reports
reusable target state, missing inputs, invalid state and owner-admin handoffs.
`check` reports installation plans; `tls-check` validates protected TLS/CA state.
Unavailable App/runner-policy verification is an explicit owner-admin handoff,
not a claim that policy is missing or that local validation proved it.

### Actions event policy for public repositories

GitHub's [September 17, 2026 announcement](https://github.blog/changelog/2026-09-17-workflow-execution-protections-in-github-actions-generally-available/)
sets November 2, 2026 enforcement for affected public repositories' default
`pull_request_target` restriction. Relay retains its PR-label routing event.
The owner must explicitly permit it in an applicable Actions event policy;
workflow YAML cannot override an administrative denial.

Use [Actions Policies](https://docs.github.com/en/actions/how-tos/administer/control-workflow-execution)
at repository scope, or an organization policy restricted to the consumer
repository and exact routing workflow. Allow `issues`, `pull_request_target`
and `workflow_dispatch` for current routing. The dedicated Project Root
refresh workflow needs only `push`. Retained older routing projections carry
refresh themselves and still need all four events until the complete projection
update is published.
Examine the reviewed projection for the receiving repository before choosing
the event set.
Generate a reviewable proposal without contacting GitHub:

```sh
python3 deploy/actions_policy.py --repository example-owner/example-repo \
  --workflow .github/workflows/relay-routing.yml --without-project-root-refresh --proposal
```

`--organization` adds the exact repository-name condition. The proposal and
read-back retain the older combined routing/refresh event set by default for
compatibility. Pass `--without-project-root-refresh` to both commands for current
routing. Use `--project-root-refresh-only` with the exact dedicated refresh path
for its push-only proposal/read-back. These flags describe the reviewed workflow;
they never change a GitHub policy.
The repository administrator or organization owner separately authorizes and
applies the proposal through Settings → Actions → Policies or the documented
[policy API](https://docs.github.com/en/rest/actions/policies). Keep the
exception scoped to the exact workflow and preserve existing actor and
runner restrictions.

After independent acceptance, the owner reads back effective event policy:

```sh
python3 deploy/actions_policy.py --repository example-owner/example-repo \
  --workflow .github/workflows/relay-routing.yml --without-project-root-refresh
python3 deploy/actions_policy.py --repository example-owner/example-repo \
  --workflow .github/workflows/codex-relay-project-root-refresh.yml --project-root-refresh-only
```

This owner-local interface uses authenticated `gh api` **GET** requests only.
It lists repository policies with `has_parents=true`, reads each policy at its
native repository, organization or enterprise endpoint, and checks all active
applicable event rules. An inherited denial remains blocking even when a
repository policy permits all required events. A policy missing `push` reports
`BLOCKED` with `push` in `missingEvents` for a refresh-enabled workflow. Disabled
or evaluate-only allowances do not establish active policy. Complex workflow
patterns, denied APIs, changed/incomplete responses or unavailable credentials
yield an explicit owner-admin verification handoff. GitHub currently documents
Administration **write** permission even for these reads; do not grant it to
the worker, Writer or Reviewer to make qualification convenient. The helper
does not access a token file, modify policy, or persist credentials.

The result qualifies only event allowances. The owner must also inspect any
applicable actor policies and prove one representative, owner-applied PR ready
label reaches the accepted installed routing workflow. For refresh-enabled
workflows, verify that the next authorized push to `main` starts
`refresh_project_roots` and that the job reports both roots at the expected
current `main` tip. Keep same-repository PR, owner and triggering-actor checks,
read-only workflow permissions, externally restricted installed runners and
exact live Task/CR admission intact. The event exception supplies none of
those boundaries and grants no execution, deployment, merge or closure authority.

The supported sequence is:

```text
GitHub preparation -> durable config -> inventory -> required external inputs
-> bootstrap derives workflow artifacts -> consumer review/publication
-> bootstrap installs -> scoped credential/TLS bootstrap -> ingress
-> Reviewer activation -> runner registration/enablement -> qualification -> post-check
```

The first installation installs fixed bootstrap helpers. Each protected transition uses
the same public entrypoint and explicit authorization flags from the tables
below; separate capabilities need only their relevant credentials. Reuse the
durable nonsecret config, accepted source and proven existing state on subsequent
invocations. A private ignored wrapper may hold the config path and current
optional registration-token arguments for operator convenience. It is never
product configuration or execution authority. Ordinary logs and durable
configuration must not contain those tokens.

<a id="inventory-and-clean-install"></a>
### Expert inventory and clean install

These explicit phases preserve their existing contract. Ordinary
[`install`](../docs/git-managed-installation.md) composes installation and
readiness internally and returns repository integration as an output; it does
not require a consumer projection commit before host installation.

Reproduction starts with one accepted exact Relay source, one durable nonsecret
owner configuration and explicitly external protected prerequisites. An empty
target needs no installed runtime, workflow copies or projection manifest.
Acquire a clean consumer checkout for its ordinary review/publication process;
its commit is independent of the exact product source checkout.

```sh
python3 deploy/relay-deploy.py --config /path/to/owner/relay.json \
  --resolved-revision "$target_sha" --phase inventory
python3 deploy/relay-deploy.py --config /path/to/owner/relay.json \
  --consumer-root /path/to/consumer --resolved-revision "$target_sha" \
  --phase bootstrap --authorize-bootstrap
```

`inventory` is read-only, including on pre-current installations. It reads only
configured/product-owned paths, compares durable intent with a protected
digest-bound snapshot when available, and identifies reusable local runner
registration. Protected credential/TLS results are metadata observations;
scoped credential, TLS and live App qualification still verify their contents
and remote identity. `ownerAdmin` lists the separate GitHub and ingress
verification handoffs. A successful observation grants no mutation authority.

The runner-policy handoff shows the repositories, workflow paths and base ref
for General routing and recovery, eligible fixed Project Root refresh refs,
and the exact owner lifecycle ref when configured. Those refs scope verification.
They may omit independently qualified consumers of the same General group,
and the configured refs may include workflows awaiting adoption. The complete
ACL is undetermined. Before any organization settings write, the owner-admin
reads back live GitHub registrations and group restrictions and compares the
selected repositories and exact workflow refs with reviewed consumer policy and
managed-pool eligibility. Preserve other independently qualified selections and
the separate Production group's scheduling isolation.

`bootstrap` runs inventory and derives deterministic workflow artifacts from
the selected exact source and configuration. If the consumer does not yet
contain that projection, it writes a review directory under `--log-root`
(optionally selected with `--projection-output`) and returns
`RELAY_DEPLOYMENT_PENDING=WORKFLOW_REVIEW_REQUIRED` before host mutation.
Relay orchestration reviews/reconciles the derived files and publishes the
separate target-repository PRs described below; target owners retain review,
merge and activation authority. Rerun the same command from the clean consumer
checkout containing its accepted projection.
The derived directory is an output, never an independent reproduction input.
Existing consumer-owned files are left intact; managed drift and edited
proposals fail closed. Local proposals do not constitute review or merge proof.

With the matching accepted consumer projection and explicit install authority,
bootstrap performs ordinary install and a separate clean post-check under the
same host deployment lock. Without `--authorize-bootstrap`, it reports the
remaining install authorization transition. It does not register runners or
activate services. Complete the credential/TLS, ingress and activation phases
below only to the extent admitted by the owner, then run the final `post-check`.
The result distinguishes installation from operational activation/qualification.

Expert managed-pool `bootstrap` and `reinstall` defer pool reconciliation until
Reviewer activation. Their pending result explicitly requires `activate`, then
`apply` to reconcile General Runners. Register and enable the separate Production
Runner through its public phases before the final `post-check`. Ordinary
`--phase install` composes these transitions and retains its complete readiness
checks. Whole installed-source verification hashes every regular source blob
within the shared 64 MiB / 10,000-file budget; the 1 MiB default for protected
control-file reads does not restrict individual source blobs.

For an explicitly owner-authorized replacement of a pre-current installation,
use the same interface with `--phase reinstall --authorize-reinstall`. Inventory
must prove equivalent installed consumer identity and unambiguous local
registration and protected state. A valid protected snapshot compares complete
environment intent when available. Its absence is reported as an unavailable
comparison for owner review of the selected durable configuration; it is not
another required generated artifact. Invalid or different snapshots, unknown
runtime units and unsupported overrides block before mutation. The defensive scan also
classifies unknown top-level `/etc/systemd/system/*.service` symlinks: targets
must remain in protected `/etc/systemd/system`, `/usr/lib/systemd/system` or
`/lib/systemd/system` unit roots (including the proven `/lib -> usr/lib` alias).
Bounded unit-link chains and verified `/dev/null` masks are classified without
arbitrary traversal; dangling, unsafe or unclassifiable links report
`REINSTALL_UNKNOWN_UNIT_UNCLASSIFIABLE` and require inspection of top-level
systemd service links. Regular foreign units need not meet Relay's managed-unit
ownership/mode policy: otherwise safely readable current content is inspected
through protected parents with no-follow opens, a 1 MiB limit and metadata
rechecks. Namespace references in non-comment lines block retirement regardless
of the foreign file's owner or permissions. Mutable or differently owned foreign
files with unrelated inspected content continue with
`REINSTALL_FOREIGN_UNIT_WARNING`. The warning identifies the original unit and
inspected target, UID/GID, mode and other listed accounts that can write through
the group (including primary and supplementary membership), or unavailable group
lookup. An owner-only listed group is distinguished from listed other writers;
the current account listing is not proof against future or unlisted identities.
Review the unit's provenance and writers: content and group membership can change
after inspection. This warning does not authorize changing the foreign unit.
Uninspectable content, detected read-time mutation, unsafe parents/link chains,
non-regular targets and multiple hard links remain fail closed.
Known Relay-managed units still require their regular-file topology. The scan
does not inventory all vendor units or expand mutation authority.
The helper admits active idle runner services only after proving their exact
unit, Unix identity, MainPID ancestry, cgroup, executable and argument chain
(`run.sh -> run-helper.sh -> Runner.Listener run`). Missing or duplicate chain
roles and any extra cgroup member (regardless of UID, including child cgroups)
block admission. Each active runner cgroup must
contain exactly that three-process chain, revalidated under the production
operation lock before reservation. Real or ambiguous jobs,
Codex execution and unknown processes block before reservation or service
mutation; no manual stop/disable is required for proven idle listeners.
After reserving recovery evidence, decommission stops/disables
the proven managed services, retires activation markers and moves the managed
runtime into a protected recovery archive. The recovery timer is observed through
its explicit stable `ActiveState`/`SubState`; service-only PID properties may be
absent on a timer. A running/transitioning timer still blocks admission, and
the associated recovery service is checked independently. The timer is stopped
first and must then be `inactive/dead` or `failed/failed`. Every managed service
must have MainPID and ControlPID zero, and all runner/runtime identities must be process-free
after stop before the archive move. It retains complete intended runner
directories at their original paths, all `/etc` and `/var/lib` consumer state,
external credentials, TLS, and Writer/Reviewer durable evidence. Fresh apply
and clean post-check follow while the host lock remains held. The validated
same-invocation reinstall continuation restores the normal recovery timer during
fresh apply; an unfinished apply record still prevents its helper from starting
Reviewer or runners. Generic recovery without that journal binding stays
deferred. Its activation-relative deadline supplies a fresh first tick when
retained boot history and forgotten recovery-service timestamps leave no
deadline after reinstall; the existing unit-relative interval supplies later
ticks. Both clean and ordinary production post-check require the timer to be
active/enabled and waiting with a finite monotonic deadline, or running its
callback, through read-only inspection. An elapsed timer with no scheduled tick
fails this gate. Reactivation and live qualification remain explicit owner
transitions.

Retirement reserves the normal production operation plus a bounded reinstall
recovery journal before its first mutation. Unknown or failed transitions retain
both evidence and retired bytes; the command does not erase or blindly retry
them. Diagnose the reported stage before a separately authorized recovery.
After a clean install/post-check, the journal is retained with the retired
runtime as historical evidence. No consumer-specific workflow hash catalog or
legacy provenance exception is involved. The same path applies to each known
pre-current installation only after its own inventory and owner authorization;
one consumer's state is never evidence for another's reinstall.

### Replacing a diagnosed incomplete fresh installation

An ordinary Git-managed install preserves a `fresh-incomplete` installation's
exact product/configuration pair. A corrected product cannot silently replace
that pair through `install`, and changing the old source or its pending marker
is not recovery. If the original product cannot complete, the existing expert
`reinstall` route can create a separate replacement after explicit owner
authorization and qualification of that exact transition.

First inspect the public inventory and original admission status. The bounded
inactive replacement scenario requires the expected old source and manifest,
an open admission gate with no active/unknown effects, inactive managed services,
no runner registrations, and no unresolved operation or reinstall journal.
Use the accepted corrected source and reviewed equivalent namespace, identities,
paths, credentials and consumer configuration. Review and commit its exact
workflow projection through the normal consumer change process before mutation.
Uncertain state or a failed phase requires diagnosis of that original operation;
do not clear its gate, markers, history or journal to make a retry pass.

With `relay` below denoting the public CLI plus the same explicit `--config`,
`--consumer-root` and `--resolved-revision` arguments on every invocation, the
expert sequence is:

```sh
relay --phase inventory
relay --phase workflow-verify
relay --phase reinstall --authorize-reinstall
relay --phase activate --authorize-reviewer-activation
relay --phase runner-register --authorize-runner-register --runner-registration-token "$fresh_token"
relay --phase runner-enable --authorize-runner-enable
relay --phase apply
relay --phase post-check
```

`fresh_token` is the existing short-lived Production Runner registration input;
General Runner tokens remain target-local App-derived inputs. Preserve existing
credentials and TLS through their supported references. If any credential or
TLS prerequisite is not already reusable, complete its public preparation phase
before activation rather than editing protected files.

Verify that the original release, manifest, frozen receipt and pending marker
remain byte-identical in
`/opt/.<namespace>-retired-<old-SHA>-<new-SHA>/runtime`, that credentials and
protected history remain intact, and that unrelated services keep their original
process identities. The new installation has its own product identity. A later
ordinary `install` establishes its new reviewed Git attestation and preserves
existing readiness; expert replacement does not manufacture the original fresh
pair's `ready` marker. Keep actual external GitHub registration/permission proof
distinct from offline simulated transport evidence. This procedure grants no
PROD authority and must not be used on an unclassified partial operation.

### First-install bootstrap and reusable state

Treat missing install-time state according to ownership before asking the owner
for another path or artifact. A fresh environment is expected to lack many
runtime-generated files.

1. **Reusable protected state.** If a supported existing artifact is present,
   validate and reuse it instead of regenerating it merely because the consumer
   is new. For TLS this means a certificate/key pair that matches the configured
   hostname, is currently valid, has an acceptable chain, matches its private
   key, and satisfies the required ownership/modes. A retained Let's Encrypt
   lineage from an earlier installation is valid input when it passes those
   checks; it is not required to exist.
2. **Product-managed bootstrap.** If no qualifying TLS pair exists and the live
   deployment authority permits TLS provisioning, use the supported protected
   Let's Encrypt/ACME path for the configured hostname. The OpenAI client CA
   bundle is also product-managed bootstrap state: prepare it from the pinned
   official OpenAI CA sources and fingerprints rather than searching unrelated
   protected paths for a pre-existing copy.
3. **External owner prerequisites.** Ask the owner only for state Relay does not
   own or cannot create: target/SSH identity, DNS, ACME contact identity when
   issuance is needed, GitHub App creation/installation and private-key input,
   the selected ingress topology or externally managed terminator, and later
   ChatGPT connector creation/connection.

Never guess or scan arbitrary protected paths for credentials, keys or
certificates. Missing product-owned bootstrap state is not evidence that an
operator must already have provisioned it somewhere else.

The ordinary first-install composition first installs an inactive manifest,
stages the configured credentials and prepares the client CA, then performs the
configured ACME dry-run and issuance before readiness Apply. Apply requires the
installed certificate/key pair; it does not extend the inactive bootstrap's
pending-TLS exception. A failed preparation or issuance leaves the same Git
pair pending for supported continuation and never activates the Reviewer or
runners. Existing installations still refuse missing or partial TLS material.

A read-only check may report missing bootstrap state as pending. Materializing
certificates, trust or credentials remains a production mutation and still
requires live authority; this contract does not broaden Task/CR scope.

The supported public deployment surface must be complete enough to express this
contract. A reusable protected artifact is only operationally reusable when the
public configuration can reference its validated source without inventing a
private-backend override. Product-owned bootstrap must be reachable through the
public deployment entrypoint rather than by asking consumers to invoke internal
Ansible playbooks.

Keep staged qualification least-privilege as well. A Reviewer-only or
publication-disabled qualification step must not require unrelated Writer keys,
Codex tokens, runner credentials or other secrets merely because one broad
interactive helper happens to provision them together. Ask for each external
credential only when the admitted stage actually needs it.

Do not conflate independent network identities. The SSH deployment target and
the public ingress/DNS address may differ; if both shapes are supported, the
public configuration and validation must represent the distinction explicitly
rather than silently treating an SSH hostname as an ACME IP address.

The public entrypoint provides the following separate owner transitions. Run
the ordinary `check` and authorized `apply` of the accepted exact revision
first, inspecting their plan; bootstrap mutations require that same installed
revision and refuse active/recovery operation evidence. The host operation lock
covers each mutation, including the entire ingress adapter run. Nothing here
implicitly activates Reviewer, registers runners or enables publication.

| Phase | Additional flag | Scope |
| --- | --- | --- |
| `tls-check` | None | Inspect TLS/CA presence and validate any existing pair; missing state is pending |
| `tls-prepare` | `--authorize-tls-prepare` | Prepare the OpenAI client CA from fixed official URLs and pinned fingerprints |
| `tls-dry-run` | `--authorize-tls-dry-run` | Prepare CA if absent and qualify the configured shared-ingress HTTP-01 path against ACME staging |
| `tls-issue` | `--authorize-tls-issue` | Reuse a valid pair, or issue after a matching successful dry run and publish protected managed files |
| `reviewer-credentials` | `--authorize-reviewer-credentials` | Stage only the configured Reviewer App key; identical existing key is a no-op |
| `writer-credentials` | `--authorize-writer-credentials` | Stage only the configured Writer App key as root-only material; identical existing key is a no-op |
| `codex-credentials` | `--authorize-codex-credentials` | Stage only the configured Codex access token for its isolated runtime identity; identical existing token is a no-op |
| `ingress` | `--authorize-ingress` | Validate and project TLS/CA, install the namespace's MCP fragment, test and reload the admitted shared ingress |

For example, inspect readiness through the same public interface:

```sh
python3 deploy/relay-deploy.py --config /path/to/consumer/deploy/relay.json --phase tls-check
```

`tls-check` uses temporary protected helper files, removed on completion; it
does not fetch CA material, issue certificates, change trust/credentials or
reload services. Mutating phases require live owner authority as well as their
matching CLI flag. A dry run is also a mutation: it can create an ACME staging
account and temporarily reload the challenge fragment. A flag is not approval
to run unaccepted source.

To reuse an existing certificate, add this under `environment`:

```json
"tls": {
  "source": {
    "certificateFile": "/etc/owner-tls/reviewer-fullchain.pem",
    "privateKeyFile": "/etc/owner-tls/reviewer-private-key.pem"
  }
}
```

Explicit sources must be regular root-owned files below protected parents,
with certificate mode 0600/0640/0644 and private-key mode 0600/0640. Symlinks,
untrusted chains, invalid dates, missing matching DNS SANs and mismatched keys
fail closed. The system CA store validates server trust; the OpenAI client CA
is a distinct mTLS trust input. Omitting `tls` preserves the legacy canonical
`/etc/letsencrypt/live/<serverName>` source: only its protected same-generation
Certbot archive links are admitted. Explicit `tls: {}` selects managed files
under `/etc/<namespace>/certs/` without authorizing issuance.

For new issuance, use `acme` instead of `source` and extend the existing ingress
object with the complete public DNS address set (all examples are synthetic):

```json
"tls": {
  "acme": {
    "email": "owner@example.invalid",
    "challenge": "webroot",
    "webroot": "/srv/shared/web-root"
  }
},
"reviewerCredential": {"sourceKeyFile": "/root/owner-input/reviewer-app.pem"}
```

Set `environment.ingress.publicAddresses` to an explicit array such as
`["198.51.100.20", "2001:db8::20"]`. It must match the observed DNS A/AAAA set.
`target.host` identifies the deployment target and is never an ACME address fallback.
The supported issuance topology is the configured, pinned Docker nginx shared
ingress, with its existing configuration directory mounted at
`/etc/nginx/conf.d`, the explicit webroot mounted at `/var/www/html`, and public
ports 80/443. Relay does not stop ingress or create another public listener.
The webroot must be inside the declared ingress ownership root.

Bootstrap checks effective nginx routing, refuses conflicting or ambiguous
routes, installs only a temporary namespace-owned HTTP challenge fragment,
tests/reloads nginx and probes a fresh challenge through every admitted public
address before invoking Debian Certbot. Successful nginx validation may report
nonfatal warnings from existing cohosted virtual hosts; bootstrap does not
rewrite their configuration to silence those warnings. Nonzero validation
exits and conflicting server-name diagnostics still block, as do ambiguous
effective routes and failed public challenge probes. Certbot uses isolated account/state
directories, pinned Let's Encrypt endpoints and no directory hooks; ambiguous
inherited configuration is rejected. A global `/etc/letsencrypt/cli.ini` is
admitted only when its protected bytes exactly match the known Debian package
default; modified or unknown configuration blocks issuance because Certbot can
merge its options and hooks. Relay does not remove foreign configuration.
A successful dry run is bound to the
exact source head, hostname, contact, addresses, ingress and CA inputs. Live
issuance requires that binding. The temporary fragment is removed and ingress
revalidated on completion. Changed or unknown concurrent state is retained and
reported blocked for inspection, never blindly removed or retried.

An existing valid pair is reused. An existing invalid pair, foreign CA bundle
or different destination App key blocks instead of silently rotating it.
If managed TLS publication is interrupted after the private key is durable,
rerun the same authorized `tls-issue` operation. It completes the pair only
when the root-owned, single-link 0600 key exactly matches the fully validated
same-generation lineage in this namespace's Certbot state. Certificate-only,
foreign, mismatched or unsafe partial state remains blocked. The temporary
challenge fragment is retired and nginx revalidated before pair publication.
Reviewer credential staging accepts only an existing protected RSA App key,
verifies the installed Reviewer App/installation/file references, and creates
the root-owned Reviewer-readable destination with an atomic no-replace rename.
TLS component publication uses the same primitive: destination creation leaves
no second hardlink to retire. Retrying `reviewer-credentials` after interrupted
publication accepts identical protected material as a no-op; hardlinked or
different credentials remain blocked. Unsupported atomic no-replace publication
fails closed. Staging does not request Writer, Codex or runner secrets and does
not activate Reviewer.

Writer and Codex provisioning use their own explicit phases so that a later
activation stage preserves an already qualified Reviewer key. Add only the
needed protected source references under `environment`, for example:

```json
"writerCredential": {"sourceKeyFile": "/root/owner-input/writer-app.pem"},
"codexCredential": {"sourceTokenFile": "/root/owner-input/codex-access-token"}
```

These references name existing files on the deployment target; do not put
secret bytes in configuration or command arguments. Writer staging requires a
single-link root:root 0600 source with root-owned ancestors that are not writable
by other users. It validates this source before any destination mutation,
verifies the installed App identity, and writes a root:root 0600 key. This
Writer-only source restriction leaves Reviewer source admission unchanged.
Codex staging accepts one nonempty printable token line of at most 16 KiB, with optional
LF/CRLF, and writes only the namespace's fixed `codex-credentials/access-token`
with its configured runtime user/group and mode 0600. The Codex source is a
single-link root:root 0600 file; source ancestors are root-owned and not writable
by other users. The destination's existing runtime-owned 0700 parent is a
separate, explicitly validated boundary. Both phases preserve source bytes,
use the installed exact-head operation lock, refuse active/recovery operations,
publish without replacement, and leave different or unsafe existing material
untouched. Provision Codex authentication before admitting runners or workers;
the deployment operation lock does not serialize model execution. Neither phase
rotates a credential, registers a runner, starts a model call or activates a
service. Qualify the Writer's installed App identity and repository permissions
through the fixed `relay-writer-app-qualification` helper after staging. Do not
use the legacy all-credential interactive helper for a scoped provisioning step.

For a managed organization General Runner pool, this root-generated wrapper binds
the configured pool App/installation, organization and repository list. Only when
that identity equals the Writer App/installation does its read-only qualification
require and accept `organization_self_hosted_runners:write`; live installation
responses must also prove the configured organization account. A separate pool
App grants no additional Writer scope. Non-pool Writer requirements and strict
Reviewer permissions remain unchanged, and probe tokens stay repository-scoped
with only `metadata:read`. This qualification does not grant App permissions,
qualify the host's Node runtime or authorize installation or routing.

`environment.codexTokenRequired: false` permits unauthenticated installation
and staged Reviewer qualification only. The accepted launcher still requires
the fixed access-token file and recreates an isolated home for every worker;
the flag does not enable anonymous model calls or reuse an owner's interactive
login. Token presence and metadata checks do not prove remote authentication.

After separately authorized ingress and Reviewer activation, perform live
server-side qualification and a final ordinary `post-check` with no unexpected
drift. Local fixtures prove the implementation contract; live cohosted proof
and clean-environment standalone qualification remain separate evidence.

A thin trusted bootstrap may fetch the requested `main`, commit or tag, resolve
`FETCH_HEAD^{commit}` once and check out that immutable commit. A first
installation invokes:

```sh
python3 deploy/relay-deploy.py --config /path/to/consumer/deploy/relay.json \
  --requested-revision main --resolved-revision "$resolved_sha" \
  --phase bootstrap --authorize-bootstrap
```

This derives any missing workflow review proposal. After consumer review and
publication, the same invocation performs the installation.

The product verifies its clean exact Git checkout and the consumer configuration
checkout. Every source export, build, manifest, operation and post-check uses
that one Relay SHA. Selection is not a consumer review/approval gate: accepted
channel governance belongs to the Relay repository. Advancing a channel does
not change durable owner configuration or the installed version. An owner
upgrade explicitly updates the workflow projection and runtime together.

Use a Linux controller with Git, Python 3, Node 22+, OpenSSH and Ansible Core
plus the dependencies in [ansible/requirements.txt](ansible/requirements.txt).
The target baseline is Debian 12. The default Ansible SSH connection uses the
existing owner SSH identity and strict host-key checking. Target operations,
inventory, admission, registration and the host/pool guards all use that same
connection. The target needs no GitHub source
credential: Relay transfers a normal Git archive internally. There is no
consumer distribution bundle, installer hash lock or cached executable helper.

For a proved missing installation, Git install prepares the configured
product-owned OS packages before isolated source and artifact staging. This
limited preparation reuses the ordinary base-package task; it creates no Relay
accounts, helpers, service units or live consumer configuration. An active
namespace service or unknown activity stops preparation before package changes;
shared runner-pool and foreign services remain outside this check. With
`relay_manage_base_packages: false`, the target owner supplies those OS
prerequisites; a missing staging Node executable or C compiler stops before
candidate staging. Package presence does not establish Node 22 qualification.

On the verified Debian host, use the same public command and durable configuration
with `--connection local`. This selects the qualified local target without changing
the configuration digest, original installation identity or recovery binding:

```sh
python3 deploy/relay-deploy.py --config /path/to/relay.json --phase check --connection local
```

For a new local-only configuration, `target.connection: "local"` selects the same
transport; `identityFile` and `identityFingerprint` may be omitted. `host`, `user:
"root"` and `hostFingerprint` remain required. Local execution verifies root
authorization, Debian 12 and the configured fingerprint against the host's protected
public SSH host keys, without loopback SSH, a login identity or reading a private
host key. SSH execution retains its owner-key and known-host fingerprint checks.
Full deployment plays use Ansible's local connection. Bounded target helper
commands can execute directly when the caller is already root on Debian 12 and
the configured fingerprint matches the protected public host keys; that same
target proof repeats before every direct command. The helper argv, sanitized
environment, private input/output, output bounds, EOF handling and process-group
cancellation remain binding. A failed target proof stops before the helper;
launch failure or timeout never retries it through another transport.
SSH, non-root callers and unsupported direct contexts retain the Ansible adapter
and its configured privilege escalation. No new credential or runner privilege
is required. Other platforms and connection plugins are unsupported.

The blocking target guard keeps stdin open to the existing reviewed lock helper.
Private, invocation-specific rendezvous files under `/run` carry only readiness
and release signals. They add no durable operation state, lease, lock stealing or
operator step. Guard/channel loss stops orchestration and requires inspection of
the existing recovery evidence; it never proves that all remote descendants stopped.
The projected Owner Relay lifecycle workflow retains `workflow_dispatch` on main,
the same `apply`, `stop` and `resume` inputs, fixed protected helpers and privileges.

`--phase validate` validates local input without contacting the target.
`diagnose --issue-number N` reads bounded installed/runtime metadata without
loading installation roles. `check` plans reconciliation; a zero-change result
requires the stable-state proof. `apply` installs and verifies; `post-check`
verifies the selected installed identity and actual running Reviewer.

```text
requested_revision=main
resolved_revision=<Relay SHA>
consumer_revision=<consumer configuration SHA>
installed_revision=<same Relay SHA>
previous_revision=<previous Relay SHA, or none>
RELAY_INSTALL_RESULT=PASS
```

The installed manifest also records the Git tree, consumer revision, build
provenance and actual Reviewer binary hash. These are observations and build
reuse evidence, not a consumer security lock. Logs remain owner-local and
contain bounded non-secret configuration/runtime evidence.

## Workflow projection and pinned runtime

Keep product source, installed product, private desired-config commit, consumer
Task/CR authority and any newer accepted/released product revision distinct. A newer
Relay commit does not invalidate a working installed revision. Normal routing
and recovery neither consult moving `main` nor compare the consumer workflow
SHA with the installed product SHA. No warning or degraded success is emitted
merely because an update exists. There is currently no authoritative latest
release lookup, so no update-available note is emitted.

Canonical product sources are [routing](workflows/routing.yml.in),
[paired Project Root refresh](workflows/project-root-refresh.yml.in),
[publication recovery](workflows/recovery.yml.in), and the supported installed
self-dogfood [production reconciliation](workflows/production.yml.in), plus
the private Git [owner lifecycle](workflows/deployment.yml.in). Consumer
configuration supplies repository/owner/ref, runner identities/groups/labels
and installation namespace. Candidate validation is specific to each consumer
and is not projected. The `.github/workflows/` copies are versioned installation
artifacts; product changes edit the templates. Self-dogfood uses this same rule.

### Per-repository installation preparation

Ordinary installation emits a complete routing/recovery integration tree, the
dedicated refresh workflow for eligible paired-main repositories, and
`.github/relay-workflows.json`. Publish a complete generated transition together
in one Git change; adding the refresh file and removing the old routing trigger
are one projection update. The fixed additive migration checks prior managed
bytes and refuses an unowned destination collision. Arbitrary workflow path
migrations retain their existing diagnostic. Git mode also emits a separate deployment tree
for the private lifecycle repository; the public consumer projection contains
no new privileged lifecycle workflow. When the private deployment repository
is also an explicit consumer, its ordinary target projection still contains
routing/recovery, any eligible refresh, and their manifest; preserve its separately reviewed
fixed owner lifecycle workflow. The result names both receiving
directories. Publish their contents through each repository's normal change
process after installation; publication does not require repeating a successful
host installation. Resolve each projection from the selected
exact accepted product source and that target's configured repository, trusted
base branch, runner identities/groups/labels and installation namespace. A
projection for the protected installation anchor cannot stand in for another
target's projection. The retained installed-snapshot route continues to project
its optional public owner workflow until its separately reviewed cutover.
Use the validated installation configuration, including its managed-pool
capacity and derived execution identities, rather than a singleton example:
routing, recovery and owner lifecycle use `relay-workflows-v4` and the
shared General Runner group/pool selector. Current deployment input and projection
require the managed pool, including capacity 1; SERIAL and separate explicit-slot
configurations are retained-history formats, not new installation options.

For each receiving repository, check the exact projected workflow paths against
the [Actions event policy procedure](#actions-event-policy-for-public-repositories)
before enabling the integration. Current routing needs its three routing events;
the dedicated paired-main refresh workflow needs `push` on its own path. Retained
older combined routing/refresh projections need all four events on routing until
the complete update is integrated. Preserve inherited restrictions and the
corresponding exact runner-group workflow refs throughout the transition.

Separately authorized orchestration may still prepare target PRs. For the
owner-selected four-repository rollout, those separate target PRs belong
in `jresearchsoftware/codex-relay`, `jresearchsoftware/shared-governance`,
`jresearchsoftware/codex-model-landscape` and
`jresearchsoftware/docs-evolution-review`. This is an explicit rollout set,
not a product default or authority to onboard other repositories. Configuration
alone does not prove that a repository is owner-managed or authorize access to
foreign repositories.

The local projector below derives files; it does not publish PRs. Authorized
Relay orchestration owns that publication through the target repositories'
ordinary GitHub channels, preserves useful existing work and reuses the same
matching proposal on repetition. One central product PR, a local review
directory or a read-only proposal does not complete per-repository publication.
If that separately authorized publication is unavailable, report its affected
target and access boundary. This does not turn repository publication into a
pre-install prerequisite for the ordinary installer.

Each target owner retains acceptance, merge, activation and repository-governance
decisions. Proposal publication neither changes runner-group ACLs, App access,
repository settings or local governance nor enables automatic execution.
Inactive configured consumers still receive their preparation PRs; their
unmerged proposals, missing workflow files or absence from the runner group's
selected workflow refs do not block a safe Apply. Apply continues to qualify
the actual selected repository/workflow set under the pool contract above;
selecting automatic routing or recovery requires both accepted configured refs.

From a clean checkout of one owner-selected **accepted exact product target**:

```sh
python3 deploy/relay-deploy.py --config /path/to/owner/relay.json \
  --consumer-root /path/to/consumer --resolved-revision "$target_sha" \
  --phase workflow-project --authorize-workflow-projection
```

This local operation writes the managed workflows and
`.github/relay-workflows.json`, which binds the source repository, consumer
repository, workflow contract and deterministic output digests. It does
not commit, push, merge, install or activate anything. The manifest is a drift
baseline, not acceptance authority. Review and publish the generated change
through the consumer's normal authority. No credential or registration token
belongs in either file. The owner configuration can remain outside Git when
`--consumer-root` supplies the separate clean consumer checkout.

#### Machine-readable consumer projection result

`workflow-project` also emits one `RELAY_WORKFLOW_PROJECTION_RESULT=` line
followed by a JSON object. Existing `RELAY_WORKFLOW_PROJECTION=PASS` and
`RELAY_DEPLOYMENT_RESULT=PASS;phase=workflow-project` markers and exit meanings
remain supported. Success means that projection completed; it does **not** prove
that the original consumer was compatible. Read `compatibility` for that fact.
For example (identifiers shortened here only):

```json
{
  "schemaVersion": 1,
  "kind": "consumer",
  "repository": "example-org/sample-project",
  "sourceRepository": "https://github.com/example/codex-relay.git",
  "productRevision": "<exact 40-character product commit>",
  "configSha256": "<SHA-256 of the exact validated config file bytes>",
  "consumerRevision": "<original clean consumer commit>",
  "compatibility": "stale-compatible",
  "changed": true,
  "files": [
    ".github/workflows/codex-relay-routing.yml",
    ".github/workflows/manual-writer-publication-recovery.yml",
    ".github/relay-workflows.json"
  ]
}
```

The classification uses the original managed state, before any projection
write, with the same manifest, binding and workflow-contract checks used by
installation integration:

| `compatibility` | Original target and resulting action |
| --- | --- |
| `compatible` | Exact current managed bytes and canonical manifest. `changed` is false; no files or directories are written and no proposal is needed. |
| `stale-compatible` | Intact baseline with the same supported workflow contract but different generated bytes or manifest. A canonical reviewable update is written. |
| `incompatible` | Intact baseline with a different workflow contract, including a historical SHA-bound manifest. A canonical reviewable update is written when the existing managed paths permit it; compatibility must be reviewed explicitly. |
| `missing` | No managed manifest and all intended paths are available. Initial canonical files are written for review. |

Drift, malformed/partial manifests, binding conflicts, unmanaged collisions,
path migrations and unsafe or ambiguous state fail with an actionable diagnostic
instead of emitting a guessed classification. Existing owned bytes are checked
before writing; an interrupted/concurrent write retains the existing explicit
reconciliation error behavior. A second invocation requires a clean receiving
checkout as before: inspect and commit an authorized proposal before rerunning,
or use a separate clean checkout for each comparison. `workflow-verify` remains
the exact-current check for a committed projection and emits its existing markers.

Installation integration retains its existing parsed-manifest compatibility
classification. Public projection additionally reports a noncanonical manifest
serialization as `stale-compatible` when it must rewrite that manifest to meet
the exact-byte no-op promise.

#### Standalone private deployment projection

Git-managed deployments can regenerate the private owner lifecycle workflow
without Apply, a retained Apply output directory, host access, sudo or secrets:

```sh
python3 deploy/relay-deploy.py --config /path/to/frozen/relay.json \
  --resolved-revision "$applied_product_sha" \
  --phase workflow-deployment-project --authorize-workflow-projection \
  --projection-output /path/to/deployment-proposal
```

Run from a clean product checkout at that exact SHA. The resolved SHA is
mandatory and must equal the checkout; no ref is fetched or moving `main`
selected. The validated config must use `environment.localApply.source=git`;
its `environment.localApply.repository` selects the private receiving repository.
No consumer checkout or `--repository` is used. The explicit output directory
must be outside the product checkout; existing symlink paths and unsafe files
are refused. It receives only
`.github/workflows/manual-main-production-deploy.yml`, from the same
`render_deployment()` and template as Git-managed Apply. Runner, actor and
host lifecycle contracts are unchanged.

Managed-pool Git Apply supports a staged rollout. First install a Relay
release advertising `managed-pool-reservation-v1` while retaining the existing
private configuration and deployment workflow. In isolated TEST, then add
`"poolReservation": "same-run-v1"` to `environment.localApply` and review the
regenerated private deployment workflow alongside that configuration. The
projected workflow checks the installed capability before invoking sudo. The
protected helper compares the exact workflow blob at the dispatch commit with
the selected product's projection before any installation action.

The current projection first runs ordinary Apply on the primary runner with
`default-model-apply-v1` installed support. Protected selection and publication
can complete a default-model-only transition there without scheduling reservation
jobs. A verified pre-mutation full-path result schedules the ordinary lifecycle
job and one short-lived reservation job from the same GitHub run for each
remaining desired slot. An already running ordinary job finishes before its slot
can be acquired. A component failure preserves its original operation and does
not schedule full reconciliation as a fallback.

For rollout, install the component-capable release using the intact legacy
full-route projection first. Then regenerate and review the current deployment
projection through `workflow-deployment-project` or installation integration.
The selected product retains exact legacy workflow bytes for that installation
transition; arbitrary or modified historical bytes are refused. The current
projection checks the installed capability before sudo, so publishing it before
the compatible runtime is installed fails without starting Apply. Deployment
projection publication belongs to the receiving repository's normal authority.
No additional workflow input, sudo command or permission is introduced.
On the full route, the protected helper proves the exact jobs and local
processes, withdraws routing labels and waits for all bound consumers to drain. It restores the
labels after admission reopens. When the jobs finish, GitHub can assign the
original queued runs to the still-connected listeners. The mode requires the
entire desired pool online and an unchanged registration and service plan.
Keep the initial install and any managed-pool topology or runner-service
change on the existing path. Loss of the exact reservation during Apply stops
the operation and preserves maintenance evidence for diagnosis.

The same `RELAY_WORKFLOW_PROJECTION_RESULT=` JSON line has `schemaVersion: 1`,
`kind: "deployment"`, `repository`, `sourceRepository`, `productRevision`,
`configSha256`, `directory`, `files` and `changed`. There is no consumer
compatibility classification or consumer commit for this artifact. Identical
output is an exact no-op (`changed: false`, without rewriting the file).
Different existing output fails with `deployment-artifact-changed`; select a
fresh proposal directory to preserve the previous artifact. `changed` describes
the output directory, not a comparison with the receiving repository. Success
also emits `RELAY_DEPLOYMENT_RESULT=PASS;phase=workflow-deployment-project`.

A post-Apply reconciler supplies the **successful Apply's exact product/config
pair**, rather than resolving today's main branches: retain the product commit
and the precise config file bytes from the selected config commit/path. Check
the returned `productRevision` and `configSha256` against that pair. These
identities describe the inputs used; projection alone does not attest a
successful installation. For every configured consumer (including the private
repository when it is also a consumer), invoke `workflow-project` with its own
clean checkout and explicit `--repository`. `compatible` needs no proposal;
the other successful classifications expose canonical files for review, with
`incompatible` handled explicitly. Errors require reconciliation. Separately
render the private deployment proposal and compare its workflow bytes with
the private Git tree: equal bytes need no action, differing bytes supply the
reviewable update. Consumer projection leaves that separate Git deployment
workflow untouched. Enumeration, checkout transport, GitHub publication/retry
and triggers belong to the caller; no deployment-side import of private product
modules is needed.

Apply retains its integration output and pre-install managed-drift/binding
checks. Ordinary installation and retained partial-install recovery return
consumer and deployment artifacts for later owner-reviewed publication;
removing their projection would remove that supported output and validation.
The standalone command adds regeneration from the frozen pair without changing
installation or recovery behavior.

Source binding compares the validated GitHub repository identity: normal
`https://github.com/OWNER/REPO.git` and `git@github.com:OWNER/REPO.git`
locators for the same repository are equivalent (the optional `.git` suffix
and GitHub path case do not change that identity). Other hosts, repositories
and unsupported or ambiguous locators remain blocked. The generated manifest
keeps the exact locator from accepted configuration, so a representation change
is visible in the consumer proposal. Verification still requires that exact
deterministic target, and preparation/regeneration use the same identity rule.

Every existing managed byte must match the previous manifest before an update;
unmanaged collisions, direct edits, path changes, unsafe files and partial
projection stop for reconciliation instead of being overwritten. Interrupted
writes report changed paths; inspect the worktree before retrying. Bootstrap
derives a separate review proposal when the consumer has no managed manifest,
including when older consumer workflows occupy the intended paths. Resolve
those differences through the normal consumer review/publication process.

The product-owned [workflow contract](workflows/contract.json) versions only the
interface used by managed workflows: installed routing/recovery invocation,
environment/input meanings and the production helper argument. Change its
identity only for an interface compatibility change; ordinary implementation,
documentation, build or release revisions do not change it. Each workflow
resolves `current` once, verifies the exact release path against the installed
public source identity, and requires that release's workflow contract to match
before invoking code. The installed revision is still logged and bound to the
production helper; it is not embedded in consumer workflow bytes.

Routing/recovery templates use managed per-run control groups with
`queue: max` and cancellation disabled. Capacity 1 uses the same v4 contract
and physical-pool reconciliation. Historical v3 manifests remain drift baselines
that can migrate through the supported managed projection; retained old
attempts keep their original readers. Changed bytes still require consumer
review/publication and source checks do not authorize PROD adoption. See
[control scheduling](../docs/concurrency-scheduling.md) for the physical bound
and independent installed qualification.

For a target with an already accepted installation-preparation projection,
unchanged content, workflow contract and consumer inputs at a different product
SHA yield identical files and manifest, so bootstrap/reinstall requires no
additional consumer PR.
Actual managed content or compatibility changes yield a bounded
proposal for normal consumer review/publication. The expert projection-bound
phases stop at that transition; ordinary install returns the proposal and
continues safe host work. File digests remain solely
as the previous managed drift baseline. Schema-1 SHA-bound manifests are read
and drift-checked for a one-time schema-2 migration; they are not treated as
current projection. Existing SHA-bound consumers, including self-dogfood,
migrate through this same supported projection interface. Product template
changes do not publish that consumer diff or continue production operations.

After the projection is reviewed and merged, verify the clean consumer checkout:

```sh
python3 deploy/relay-deploy.py --config /path/to/owner/relay.json \
  --consumer-root /path/to/consumer --resolved-revision "$target_sha" \
  --phase workflow-verify
```

For self-dogfood, retain a separate clean product checkout at `$target_sha` and
a consumer checkout at the commit containing the reviewed projection. Those
SHAs normally differ; embedding the future projection commit's own SHA would
create an impossible circular binding. Publishing product templates alone does
not migrate an installed consumer. Existing legacy self-dogfood workflows stay
unchanged until this explicit owner transition.

### Subsequent-invocation failed reinstall recovery

After diagnosing a retained `DECOMMISSIONED` clean-reinstall journal and its
matching failed `apply` record, an explicitly authorized owner may use a clean
exact product checkout that implements this recovery interface:

```sh
python3 deploy/relay-deploy.py --config /path/to/owner/relay.json \
  --consumer-root /path/to/consumer --resolved-revision "$controller_sha" \
  --phase reinstall-recover --authorize-reinstall-recovery \
  --reinstall-recovery-target "$retained_target_sha"
```

The controller revision and retained operation target are separate identities.
This command never retargets the original journal or installs the controller
revision. Inside the protected boundary it derives the journal digest, verifies
the exact retained target, configuration, matching operation, retired source and
partially installed target, and requires contained admission and runtime state.
It stops only the configured recovery timer after proving all other managed
services and execution are stopped. Foreign units remain outside its mutation
scope. Unsupported stages, changed configuration, unsafe paths, mismatched
operation evidence, unknown admission, or incomplete containment fail closed.

Recovery archives both original records byte for byte in the existing retired
runtime archive. It leaves credentials, registrations, retired runtime bytes,
activation evidence and admission state intact; it does not activate services or
reopen admission. Its result includes the original service/activation intent
needed to assess a separately authorized installation and activation. A new
target requires a subsequent ordinary authorized `reinstall` from its own clean
committed source, with the reviewed compatible workflow projection. Historical
activation intent must be assessed before restoring previously active services;
an inactive or unregistered component is not implicitly activated.

A completed disposition cannot be replayed. Missing or partially archived
records require diagnosis; the command neither resets them nor guesses that an
interrupted operation completed. Source selection remains governed by the
canonical owner authority and is not granted by this recovery flag.

## Lifecycle, upgrade and rollback

Before publishing the dedicated paired Project Root refresh projection, read
back its exact General Runner group ref and
[Actions event policy](#actions-event-policy-for-public-repositories). Current
routing needs three events, dedicated refresh needs `push`, and retained older
routing/refresh needs four. Preserve owner scope, actor and runner restrictions.
Use the [complete transition and recovery sequence](app-server.md#project-root-refresh),
then verify both roots on the next authorized push to `main`. No external ACL
or workflow change is performed by Apply or by source acceptance.

For a Git-managed installation, ordinary Apply can change only the default Codex
model under the existing host, backend operation and Writer locks. The accepted
product must be unchanged. The protected previous snapshot and the validated
desired configuration must agree in every other effective field. A successful
`strategy=default-model` verifies the installed Git pair, the effective Writer
policy and its open admission binding. This is scoped verification. Full
installation health, loaded Reviewer state and external App access retain
their previous evidence.

The component-aware same-run deployment workflow attempts this transition on
the primary runner first. On success it skips the reservation matrix and the
full lifecycle job. If the protected selector returns full reconciliation
required before publication, the ordinary lifecycle and reservations proceed.
The exact reviewed projection and compatible installed runtime determine which
workflow behavior is available. See the [Git installation contract](../docs/git-managed-installation.md#default-model-changes).

An unchanged product with a documentation-only configuration Git commit can use
the [provenance-only path](../docs/git-managed-installation.md#configuration-provenance-without-reinstalling-unchanged-inputs).
It verifies the complete existing runtime read-only before atomically updating
the existing installed receipt; missing, changed, corrupt or interrupted proof
keeps normal reconciliation/refusal and recovery behavior.

For an exact pre-dispatch reservation that prevents an upgrade, first obtain
independent acceptance of the candidate and use the [read-only inspection](../controller/README.md#deployment-operator-entrypoint-before-an-upgrade)
to publish the exact native authorization. The authorized operator can then
run the public install with its bounded same-operation bridge:

```sh
python3 scripts/predispatch-install.py --host root@relay-host \
  --source /root/verified-accepted-checkout --config /root/verified-config-checkout/deployment-config.json \
  --consumer-root /root/verified-consumer-checkout --revision <accepted-sha> \
  --repository example-org/example-repository --run-id 99 --authorization-id <comment-id>
```

Replace the examples with the verified installation and original attempt. The
source must be a clean, protected checkout at the exact accepted revision; the
configuration path belongs to the qualified owner Git checkout. The
transport obtains the existing Actions-read credential from `gh`, sends the
bounded request over strict-host-key SSH stdin, and supplies the public installer
with a root-private temporary request. It does not put the credential in command
arguments or logs. A handled interruption removes the request; after a host crash
or uncatchable termination, inspect and securely remove any root-private residue
under `/run` without disclosing its contents.

The bridge revalidates the original authorization and absence of other active or
unknown work under the existing locks. It retains the first service snapshot,
materializes the sealed release and durably switches `current` to its compatible
Writer before finalizing the original record. It then continues the same public
installation. If interrupted, inspect the retained operation and original
attempt before using the same command with `--continue`; it binds the same UUID,
attempt and authorization and resumes forward with admission closed. Never
restore an incompatible Writer over retained pre-dispatch history. A compatible
installed gate checks target source identity before lifecycle changes when such
history exists; ordinary targets without that history retain their prior path.
An expert route without a verified staged target may fail closed and should use
the public install bridge.

A durable `prepareOnly` binding by itself does not mean `current` has switched.
If the public operation fails before that switch, its normal abort path may
restore the exact old open gate only while the old `current` target, installation,
consumer, Writer lease, and original no-worker reservation all still match
their captured evidence. When a lifecycle service snapshot has been retained,
current managed service activity must also match it. The original record must
retain its exact digest with no recovery receipt, journal, checkout or changed
effects. Abort preserves the bridge snapshot and original history. If any proof
is missing, admission stays closed for same-operation recovery. Once `current`
points to the staged Writer, rollback to the old Writer is refused and recovery
continues forward under the same operation.

For a retained Git Apply whose original target is already installed, the
[bounded controller recovery](../docs/git-managed-installation.md#bounded-recovery-with-a-separately-accepted-controller)
interface independently binds a corrected accepted controller, the immutable
original operation target and the final Git product/config pair. It preserves
the same UUID and original backend evidence, uses the corrected staged reader
for historical/live-effect checks, and verifies installation and services before
admission resumes. It is a qualified owner operation, not an ordinary blind retry
or a variant of the decommissioned-reinstall disposition above.

An exact maintained post-Apply continuation can adopt an artifact-metadata-only
Reviewer configuration change through the guarded Reviewer/Production restart.
It proves both new processes and retains every General process and existing
Runner registration. Other configuration, unit or environment drift remains a
refusal; the linked recovery contract defines the frozen-pair and receipt checks.

The ordinary Git-pair composition is described in the
[installation guide](../docs/git-managed-installation.md). The retained
installed-snapshot/checkout lifecycle below remains the current public PROD
surface until the qualified owner cutover; it must not be mistaken for a
source claim that private PROD activation has occurred.

Normal apply reconciles installable state and preserves existing separately
authorized runner/Reviewer activation. It uses root-protected parents, durable
operation evidence and live-owner locks. Reviewer restart preserves an already
active dependent runner; the final gate hashes `/proc/MainPID/exe`, not merely
the new file on disk. Both runner instances must leave shared state parents
root-owned. Final identity/permission checks run after the entire composition,
before operation evidence is cleared.

Missing Reviewer groups are materialized by normal apply before artifact
ownership. Check mode reports planned-but-not-materialized state without
inventing accounts or hiding the Reviewer artifact ownership dependency.
Retained bootstrap directories can also precede their intended owners and
groups. Check mode inspects those identities read-only and reports pending
directory reconciliation as a change until all exist. With materialized
identities, ordinary directory checks still detect permission drift; apply
always enforces the configured ownership and modes after creating accounts.
The later runner role checks the retained shared state parent's type, root
owner and mode even when its group is still only planned. That pending group
assignment counts as a change; apply still requires and enforces the real group.

The retained owner surface for an installed-snapshot self-consumer is the projected
**Owner Relay lifecycle** GitHub workflow. Choose `apply` to bind accepted
public Relay `main` once, reconcile an already installed exact target or upgrade
to that immutable target, and finish this sequence under the existing host mutex:

`OPEN -> QUIESCE -> DRAIN -> APPLY -> ACTIVATE/VERIFY -> RESUME -> OPEN`

The Actions log reports the actual preflight, source staging, lock acquisition,
drain, Apply, activation/verification, recovery and terminal transitions. Native
local drain reports trustworthy active/unknown counts and up to 20 verified
pending Task/Step/run identities when the inventory changes, then at bounded
intervals with elapsed wait time. Each identity includes its verified configured
repository and explicit configured execution slot when known. Missing historical
location data is omitted; peer repositories are shown only from the protected
installation allowlist. Remaining work comes from protected admission
inventory; elapsed time never means the drain succeeded. Unknown inventory still
refuses Apply. The SSH/Ansible adapter reports the same observations while its
original no-log helper is still running. It polls a bounded, operation-local
private progress channel through the existing target transport. A bounded batch
preserves separately observed pending-set changes between polls; duplicate
observations are suppressed and a truncated batch reports a warning. Unavailable
counts stay explicitly `UNAVAILABLE`. Original stdout, stderr and the final
receipt remain private. The channel is removed on normal
completion, creates no lifecycle authority and never launches the helper again.
A progress-channel or cleanup failure reports a visible warning while retaining
the original operation result and private evidence.

Managed pool maintenance also reports `POOL_DRAIN_PROGRESS` at preflight,
intake and drain. The SSH/Ansible progress transport carries the bounded inline
pool helper with its diagnostic prefix in the original invocation. It reports
the available controller and runner counts, elapsed
wait, and configured pending attempt identities. Unobserved runner counts remain
`UNAVAILABLE`. The admission classifier stops on unknown worker containment and allows a
bounded wait for live controllers. Historical Task results and inert publication
records do not hold intake. The installer checks
before withdrawing pool eligibility and again at the existing mutation boundary.
Same-run GitHub reservation jobs have already started by installer preflight.

The owner preparation interval reports the native Actions run ID. The installer
reports its own preparation, intake pause and runner drain durations in
`RELAY_APPLY_TIMING`. The installer operation UUID joins these durations to
its Ansible timing records. Within preparation, the same record identifies source
staging, locked inventory, stage allocation, consumer history, pool preflight,
host policy and prerequisites, signed package acquisition, the recovery snapshot,
candidate staging and Reviewer activity checks. It also measures the final
revalidation before cutover. The preflight and snapshot service activity checks
use one target call per observation and keep each unit’s result. The timed
calls include their transport and can contain Ansible backend spans. Timed
phases report `outcome=completed` or `outcome=failed` where available.
A failed runner drain retains its duration before rollback. Successful
intake-pause and runner-drain records keep their existing format. An older
installed owner wrapper filters unfamiliar records during a product upgrade.
Outer Actions setup, teardown and process handoff gaps are outside these
measurements. See [the Apply timing comparison](../docs/qualification/task-259.md)
for the observed configuration and upgrade paths.

The private native source-staging transport accepts up to 48 MiB of decoded
tar, 24 MiB of gzip and 36 MiB for the complete JSON request. Larger inputs
take the existing Ansible staging path when detected before submission. The
extractor validates the same frozen Git tree on either route. For a newly
materialized private tree, up to four workers write distinct verified archive
members. Each file is fsynced. All workers finish successfully before the
extractor writes the source identity, creates aliases and syncs the final
directory topology from leaves to root. A leaf-write failure leaves the
private stage incomplete and prevents a ready receipt.

Apply also emits bounded `RELAY_ANSIBLE_TIMING` records through the existing
private backend log and public progress filter. Each record carries the lifecycle
operation UUID and a distinct backend invocation UUID. Task records expose only
an opaque source identifier, fixed role category, outcome and monotonic start/end
milliseconds since callback initialization; names, host identities, arguments,
variables, paths and result data are excluded. `no_log` task identifiers and roles
are redacted. Resolve an identifier locally with the exact observed product
checkout: `python3 deploy/timing.py --resolve-task <12-hex-id>`.

Task observations cover one host's whole task (including loop and retry time),
with handlers and dynamic includes retaining normal Ansible semantics. They are
wall observations, not exclusive execution costs: hosts, roles and includes may
overlap, so never sum them as exclusive costs. Role records span first observed
start through last completion, including intervening work. The summary reports
the union of completed task intervals and remaining callback wall-clock gaps;
gaps can include scheduling, parsing, callbacks and unobserved work. Separate
backend wall time includes process startup/shutdown and transport overhead;
subtracting callback wall time indicates an unattributed wrapper gap, not a
specific task cost. Completed task records flush immediately, including failures;
abrupt termination may omit summaries and leave active tasks unmeasured. Timing
is diagnostic evidence and supplies no success or installation proof. The default
Ansible stdout callback is unchanged, and no extra probe or deployment pass runs.

Backend progress names the observed package, artifact, activation or verification
dependency without copying task output or configuration into Actions. Long waits
report elapsed time for that child/dependency. `child-completed` or a zero backend
exit alone is not installed verification. A logical protected-log reference is
shown before execution; the exact host path stays in the existing protected log
and causal evidence. The authorized host reader resolves the logical filename
under the existing configured deployment log root. The log retains the complete
backend failure evidence. A failed
guard release or recovery-state write remains a visible warning alongside the
original failure and requires inspection before recovery.
The owner coordinator also observes quiet source Git, preflight, admission and
public deployment children. Its bounded causal capture preserves the beginning
and end of each stream plus the original byte counts. Cancellation cleans its
own process group; unresolved channels or cleanup remain explicit uncertainty.
For non-Git Apply and resume, exact workflow-projection, installed-revision and
lifecycle-verification lines are recognized across the complete stdout stream,
independently of the diagnostic capture limit. A proof line in an omitted middle
section still counts; stderr, partial-line lookalikes and wrong revision or
consumer bindings do not. A successful child must supply all three proofs and
pass the existing protected installed-state check before admission reopens.
A missing proof retains the bounded original streams and identifies missing
expected lines in protected causal evidence; inspect that evidence and the
retained operation before recovery.

#### Owner lifecycle failure diagnostics

The ordinary command output names the selected operation and its last verified
boundary. For a backend failure, it includes the last reported dependency
and the observed exit or signal. Apply progress describes attempted work.
Installation and activation are verified only by the existing exact receipts.
The report identifies the last acknowledged admission gate state or marks it
unverified. In particular, a lost acknowledgement while resuming admission
does not invalidate earlier verified installation and activation.

An unchanged-pair Apply can finish Ansible with exit code 0 and still fail
`post-check`. The report names the first rejected proof when it is available.
A nonzero change count indicates observed drift. A missing backend recap or
installed identity receipt means verification failed and leaves drift
unconfirmed. The failed run and its Actions summary carry the same operator
explanation and next action.

If Ansible exits with code 0 during an installation phase and its recap,
installed identity, runtime, or activation proof fails, the report names the
executed phase and the rejected proof. The installer checks evidence from that
backend invocation before reconciling the runner pool or marking admission
verified. Earlier preparation output cannot satisfy its checks. The report
includes the last acknowledged admission state when available. The target may
have changed. Use Diagnose to inspect the target before repeating Apply.

A timeout during the admission drain before Apply names the
`general-runner-drain` stage and
`MANAGED_POOL_MAINTENANCE_ADMISSION_DRAIN_TIMEOUT` in the failed command and
Actions summary. The report includes the drain elapsed time, the last blocking
admission counts, and the busy runner count when that count was observed. It
identifies an observed blocker in the selected execution repository by
Task, Step, and Actions run. Its native run status, Controller lifecycle, and
Writer Outcome are independent observations. A completed workflow can still
have outstanding Relay effects. Relay makes one bounded public read of the
identified native run at timeout. If that read is unavailable, including for
private runs, the workflow status is unverified. Other repositories' admission
identities stay protected.

The report records whether rollback verified ready runners. Pool readiness
does not verify the installed product or runtime activation. Follow the
reported next action before retrying Apply. An executing run needs time to
settle with its Relay publication. For a terminal or unverified run with
outstanding effects, give the Relay operator the original run and reported
operation for [execution recovery assessment](../controller/README.md#terminal-prepublication-recovery)
or [Writer publication recovery assessment](../controller/README.md#writer-publication-recovery).
The operator verifies which procedure applies to the actual retained state and
confirms pool readiness before another Apply.

For a Git-managed deployment, open **Actions → Owner Relay lifecycle → Run
workflow** on the protected configuration branch and select **diagnose**.
Leave **diagnostic_log** blank to inspect the installed target. To correlate a
failed post-check, copy its exact log basename into **diagnostic_log**, omitting
the `protected-log/` prefix. The workflow reads only its own host's protected
log directory and reports the recorded product, configuration commit and
original Actions run ID. The basename identifies the invocation even when an
Actions run was retried. Older logs, missing logs and early failures may have
no bound post-check record. Diagnose reports unavailable evidence explicitly.

For the ordinary CLI, use the same deployment configuration and trusted target
transport as the original command. Add the same connection override if the
original command used one.

```sh
python3 deploy/relay-deploy.py --config /path/to/relay-deployment.json --phase diagnose
```

This form reads current target inventory and admission status. Existing Issue
or PR diagnostic selectors still use the Task diagnostic. For the same Git
lifecycle report on the host, use the existing protected owner helper with
`diagnose:INSTALLED_PRODUCT_SHA` or
`diagnose:INSTALLED_PRODUCT_SHA:LOG_BASENAME` as its single argument. Supply
the current installed release SHA and, if available, the basename from the
failed Apply. Use the existing owner command authorization.

Diagnosis reads current state and can report an older failed check
independently. Current installed provenance and an open gate do not establish
live activation or retroactively verify the failed run. When diagnosis
reports drift, reconcile it with the reviewed configuration. If diagnosis
reports a retained operation or recovery blocker, use the matching protected
recovery procedure and its existing authorization. If no cause or safe
recovery can be established, share the safe diagnosis and original run with
the Relay support operator. Diagnose neither retries Apply nor reopens
admission. The workflow action requires both a compatible installed owner
helper and the reviewed deployment workflow projection for this release.

The terminal `RELAY_DEPLOYMENT_BLOCKED` and `RELAY_OWNER_LIFECYCLE_BLOCKED`
lines retain named validation codes alongside the explanation when available.

The fixed GitHub reads used to resolve the selected owner workflow inputs,
repository and refs use the same bounded attempt, backoff and provider
guidance described in the
[controller failure contract](../controller/README.md#actionable-terminal-failures-and-safe-request-recovery).
Relay does not repeat Apply, activation, runner registration or credential
mutations when their effects are unconfirmed.

Support operators can use the existing protected host channels for detailed
evidence. The log basename identifies the configured protected log, and early
failures may be correlated with the `codex-relay-deployment` journal identifier.
A `causal` fallback basename identifies a private temporary log on the
controller. Keep this evidence in the protected session.

Failed Python deployment, owner lifecycle, host preflight and source/package
qualification operations retain bounded original messages, stacks, OS causes and
child stdout/stderr with credential redaction, including partial output from
timeouts, original captured byte counts and capture/truncation availability.
Private transport wrappers retain the child cause when projecting a safe code;
failed deployment-lock holders use the same recorder before their bounded refusal. Once a protected backend log exists,
the existing log receives the causal record. Earlier target failures use the
existing host journal under `codex-relay-deployment` when available; successful
submission does not claim a journal readback. The public failure points to that
channel and preserves its original high-level code. An absent journal, unavailable
source recorder or failed write reports an independent recorder-failure reason;
it does not invent another root directory or hide the operation failure. No host
store is configured for an ordinary unprivileged standalone process. Inspect the
existing protected record through the authorized host channel before claiming
that a deployed failure was captured. Optional negative eligibility lookups retain
their existing fallback/classification and add no qualification gate.

Repeated lifecycle runs on the same configuration SHA have distinct run numbers
and rerun attempts in the generated run name. The job summary separates the
requested product/configuration pair from the verified installed product and
configuration, including recovery that retains an older frozen pair. Only the
protected helper's final verified receipt and successful completion supply an
installed result; a missing receipt, failed helper or refused runner guard reports
unknown. Summary generation grants no admission or deployment authority.

For a managed pool, any registered General Runner member may transport
`apply`, `stop` or `resume`; the projected guard verifies its configured runner
name and Unix user together. The protected Production Runner stays separate.
The lifecycle preserves PID and start identity for every previously active
General Runner, including a secondary member transporting the workflow.

That retained coordinator resolves the target anonymously and never follows
later movement of `main`. It verifies the frozen consumer dispatch's reviewed
projection against the exact selected source. Identical workflow bytes and
contract remain compatible across product revisions; a changed projection
requires ordinary consumer review/merge before apply and causes no automatic
publication. That consumer transition is authority, not a low-level deployment
command the owner must reproduce for each compatible update.

Source installation and retained-release reconciliation normalize the fixed
owner-lifecycle Python closure (`owner_lifecycle.py`, `lifecycle.py`,
`lifecycle_process.py`, `config.py`, `installed_config.py`, `deployment_lock.py`,
`git_intent.py`, `repository_source.py`, `timing.py`) to root:root `0644`, its `deploy`
parent to root:root `0755`. The existing directory tasks protect `reviewed-source`
and its release parents, retaining their assigned groups and modes. The complete
archived source loses group/world write permissions while retaining its bytes,
assigned groups and read/search/execute bits. Artifact links update their own
metadata without changing target ownership. The fixed bootstrap still rejects
writable, non-root-owned or aliased code and unsafe substitution parents before
executing root Python. This requires no additional owner action. An older
installed helper that already fails this bootstrap cannot apply its own repair;
install the accepted correction through a separately authorized supported public
deployment/reconciliation operation before qualifying the ordinary workflow.
For an otherwise authentic retained Git installation whose helper lacks the
explicit recovery grammar, the bounded local-root
[`owner-lifecycle-bootstrap` transport refresh](../docs/git-managed-installation.md#protected-private-recovery-transport-and-older-installed-helpers)
installs only the accepted fixed transport, preserving installed source, services,
admission and history. It does not itself recover or deploy the installation.

Quiesce atomically closes the root-owned admission gate using the existing Writer
lock. Already admitted automatic controllers retain their reservation through
child containment, publication and terminal evidence; queued/new Tasks and CRs
cannot launch Codex. Drain releases that lock between observations, waits up to
30 minutes for valid work and rejects unknown execution or publication evidence.
For ordinary managed-pool Apply, the owner preflight first preserves the live
installation while the candidate is prepared. Relay then reserves maintenance
under the existing pool lock and withdraws custom GitHub scheduling labels
from the exact registered General runners. Admission stays open while assigned
jobs finish, including Controller and Writer publication. The drain checks each
protected admission endpoint bound to the pool for active or unknown work,
including effects from another consumer namespace. It stops the
idle General units and keeps the cgroup-proven owner transport alive when the
current owner invocation itself uses the pool. It leaves the dedicated
Production Runner outside this pool operation.

After the existing gate, backend and installed-state checks succeed, Relay
verifies Reviewer readiness and stages the originally active General units.
It keeps one drained runner offline if available. After opening admission, it
verifies that every pool-bound admission endpoint is open before restoring the
original labels. The withheld runner's exact registration must report offline
and idle before eligibility returns. Relay verifies its original labels, records
the start intent, then verifies that the runner comes online with those labels.
In TEST, restoring labels on online runners alone left original jobs
queued until a matching runner reconnected. When the owner invocation is the
only originally active pool member, the pool preserves that transport and
has no separate member to reconnect. GitHub dispatches eligible original
events from its queue. Relay allocates a Step only after admission. The managed
operation requires the same physical pool binding and capacity. Plain graceful
stop and the separate recovery and reinstall paths retain their existing
operational contracts.

The live pause boundary combines observed label withdrawal, runner job state
and a cgroup freeze before signaling an idle listener. GitHub does not
document an atomic pause API for persistent runners. Its runner can acquire a
job before starting a Worker, and listener shutdown cancels an active job
dispatch. An idle cgroup and REST busy readback therefore leave an assignment
window. GitHub requeues unclaimed assignments and applies a finite queue limit.
See the [GitHub routing contract](https://docs.github.com/en/actions/reference/runners/self-hosted-runners),
[runner listener](https://github.com/actions/runner/blob/v2.338.2/src/Runner.Listener/Runner.cs)
and [job dispatcher](https://github.com/actions/runner/blob/v2.338.2/src/Runner.Listener/JobDispatcher.cs).
A single rehearsal establishes its observed timings only. Treat an
uncertain stop, label mutation or restart as an original-operation blocker.
Inspect the pool receipt, native jobs and admission gate before recovery.
If Apply fails before quiesce after the pool has drained, it verifies the
original runtime and restores runner eligibility while admission is open.
With same-run reservations, a failure before quiesce can also restore a
partially withdrawn set of labels. This requires the original live reservation,
healthy listeners and open admission for every bound consumer. After verified
admission reopens, Apply also reconciles an uncertain label-restoration response
against the same operation. A lost holder or unproven state retains the receipt.
If the pool state remains uncertain while admission is open, Apply reports
the original operation and the observed phase. The pool recovery warning
reports `before-quiesce` if admission never closed, `old-admission-open` if
Apply verified and restored the original gate during a pre-cutover abort, and
`verified-admission-open` if Apply verified the target and reopened admission.
In each case runner eligibility may still need recovery for the original operation.

If the installer handles an interrupt after closing admission, it runs the
same original-operation recovery checks as for an Apply error. Before cutover
it can restore the verified old gate. Once cutover starts it retains the
closed gate for recovery of that operation. An uncatchable process termination
requires inspection of the last durable state.

When the original native reservation has ended, a host administrator can
restore eligibility for its retained operation from a root session outside
the General Runner pool:

```sh
/opt/<namespace>/relay-managed-pool <installed-sha> --recover-reservation <operation>
```

Use the installed reviewed revision and the operation reported by Apply.
Confirm that the original GitHub reservation jobs have ended. This command
requires the exact retained reservation, released local holder processes, and
open admission for every bound consumer. It verifies that the existing pool
can be preserved, stops one idle runner that still has its routing labels
withdrawn, restores the saved labels, then brings that runner back online to
wake pending GitHub jobs. Once restoration starts, a retry continues from
the saved operation. A closed admission gate still requires the original
Apply recovery procedure.

An active Reviewer with the maintenance control acknowledges a Writer-only pause
and drains its accepted Writer submissions before replacement. Review and
Decision requests keep using the Reviewer during preparation. The service
owns its existing SQLite and native publication records throughout a compatible
socket-activated restart. The first migration from the active legacy service
uses the previous stop and restart behavior when the installed maintenance
helper and socket unit are absent. Apply binds that transition to the observed
Reviewer PID and releases the old listener before starting the socket-activated
replacement. Accepted legacy requests can be interrupted. The managed nginx
configuration returns 503 with Retry-After during upstream unavailability.
Later socket-activated updates require authenticated maintenance status.
See [Reviewer planned maintenance](../reviewer/README.md#planned-apply-and-accepted-http-calls)
for readiness, backlog limits and uncertain publication recovery.

If Apply fails before quiesce or proves the original admission gate reopened,
it restores Reviewer Writer submissions after authenticating the same ready
Reviewer process. The existing closed-gate recovery resumes a retained pause
only for the original operation after verifying activation. If the pause cannot
be resolved, `RELAY_REVIEWER_RECOVERY_REQUIRED` reports the operation and gate
boundary. Inspect that operation with the root-owned `relay-reviewer-maintenance
status` helper and the existing deployment diagnostics before retrying.

Manual Outcome socket helpers keep stderr in the protected host journal while
stdout remains the bounded socket response. This retains early failures before
consumer configuration or the diagnostic recorder becomes usable. Diagnostics
mode-control failures preserve the original OS/parser cause in-process and expose
only bounded operation, syscall and errno evidence on stderr. Cleanup failures
are secondary evidence; a busy update retains the competing temporary file.
The qualification snapshot omits host causal, recorder-failure and secondary
evidence as well as protected streams; inspect the configured host diagnostic
record or journal through the authorized host channel for that detail.

Native source-only promotion requires unchanged effective deployment inputs,
exact unchanged Reviewer source, complete build inputs and the pinned build
contract. The current Reviewer binary must match the installed manifest.
The final and post-promotion checks also require the same online General
listeners and routing labels. When Apply plans to withdraw those labels and
drain listeners, it stages the full path before starting pool maintenance and
performs both ordinary pool preflights.
Initial source-only preparation batches the existing frozen archive/tree
validator, all six Node syntax checks and the staged consumer validation into
one private target call. The target uses the frozen consumer parser to return
the admission digest for the rendered bytes. The Ansible fallback runs the
same parser after its play. The archive travels as bounded gzip data; the
target rejects corrupt, truncated, oversized or additional members before the
unchanged validator receives its exact uncompressed tar bytes.
Unsupported frontend rendering or payload bounds
retain the original source preparation play before submission. A failed or
unproved submitted batch stops the operation. When the same invocation proceeds
to the complete artifact stage, it checks that the current consumer render
matches the first pass. The target checks the private consumer bytes, archive
digest and complete staged Git tree before reusing them. This avoids repeating
the archive transfer, remote template action and six syntax calls. Missing
first-pass evidence uses ordinary source preparation. Changed prepared bytes
stop the operation before cutover.
The complete artifact stage renders the desired Reviewer configuration with
the same template and target gateway discovery as installation. Before
Apply withdraws runner eligibility, the staged Reviewer validates this
configuration with `--check-config`. That check exits before credential
loading, binding the listener or opening SQLite.
At each host-prerequisite observation, Reviewer and Writer App qualification
checks the App identity and installation permissions once per role. Each
configured repository still requires its own installation lookup, short-lived
metadata-only token and canonical repository readback. A failure in any target
fails the observation. The batch reports only the number of repositories
proved. The fixed installed qualification commands retain their existing
single-target reports.

Git-owned pool preflight proves the live installed consumer and its retained
admission gate. Only the non-Git SERIAL preflight uses a rendered desired
consumer digest. Pool maintenance and installed reconciliation use their own
operation or installed-snapshot bindings. The owner transport omits the
consumer-rendering subprocess where its digest has no reader.

Runner staging can copy the pinned archive from its existing protected cache.
The stage uses a private file and checks that copy against the pinned SHA
before the ordinary archive validator and extraction. A missing, oversized or
wrong-hash cache candidate uses the checksummed download. An unsafe cache path
still refuses. Staging preserves the cache and active Runner distribution.

For an unchanged installed Rust prefix, the toolchain step compares the
protected receipt with the receipt returned by the immediately preceding
artifact consumption and checks the live prefix. This avoids rereading the
already consumed release when no Rust bytes will be installed. A staged
toolchain still requires complete payload verification.

Known additional execution slots can share the copy result for the fixed
root-owned diagnostic helper in one play. The final slot reconciles it
again. Slot-specific launcher files retain their own copy and validation.
For a real consumer change the leased publisher now checks the exact
protected bytes after the controller rebinds the gate to the validated
desired digest. A changed field excluded from that digest also fails
the readback and retains the original recovery obligation.

Each ordinary sealed-stage verification carries the artifact, Runner, Codex
and destination checks through one private target call. The same source
validators run in order, and the controller compares the returned stage receipt
with its original observation. The installer retains the initial and final
revalidation boundaries and refuses changed package receipts or unsafe
destination state before cutover.

Initial activity, the cutover snapshot and final service validation each
read their unit properties in one target call. The final validation still
checks each unit's command result, readiness, activation and enablement,
including the preserved General Runner PID and start time.

Consumption for an existing release retains the protected Reviewer executable
when its bytes and mode match the sealed candidate. The loaded-process proof
can then verify the original mapped inode.
An operation-scoped catalogue renders canonical task-owned files, modes,
identities and all 32 namespace probes. Native checks verify current host/App/TLS
inputs, pool units/registrations/group eligibility, runtime imports and readiness,
loaded processes, complete installed source and package payloads. Codex payload
bytes are compared with a newly acquired official pinned reference inside that
operation's private stage. Version strings and an old successful Apply are
insufficient. This bounded path requires the live Codex payload to match the
clean reference completely; installations retaining additional historical
payloads conservatively use the full path without deleting them. The qualified
official installer's three-line `standalone/selection-history` has one bounded
equivalence: its historical device/inode/ctime field describes the installer's
pruning guard. Existing Relay relocation recreates `current`, so that recorded
kernel identity can differ between independent installations. The exact selected
and previous release fields, complete remaining bytes/modes/links and actual
pinned executable remain bound. The raw live history hash and current link
identity stay in the operation proof; unknown installer bytes or schema refuse
this equivalence. Apply preserves history and makes no pruning-readiness claim.
Unsupported recipes/profiles, changed policy or drift select the
full path before cutover; changing bindings or lost guards stop execution.

The existing host/pool/Writer locks, drained gate, original activity snapshot,
sealed stage and recovery record remain authoritative. Promotion changes only
the new source release, `current`, canonical artifact metadata in the two JSON
files, fixed release-pinned diagnostic wrappers and the stale-disposition
helper's canonical target revision. It preserves packages,
registrations, credentials, units and process identities. Independent current
proof after promotion precedes clearing the original recovery record. A failure
after cutover retains that record for the existing exact-operation recovery;
it never falls through to a second unrelated Apply. Private proof and package
reference are confined to the existing operation stage, with no cross-operation
cache or additional operator command.

An absent release destination on the same filesystem can receive the already
sealed payload through an atomic no-replace rename. The coordinator revalidates
the seal and destination, persists directory topology bottom-up and syncs both
parents. Existing destinations and unsupported filesystems retain the original
copy consumer. The original recovery record precedes either operation; a later
failure retains the same UUID archive, receipt, journal, reference and lease.
After a move, native checks use the installed source path. Ordinary interrupted
operation recovery preserves the prior private stage even when its payload has
already moved to that exact release destination.

Intermediate seal checks revalidate the operation-bound private reference and
its complete payload tree. Complete live package, runtime and drift proofs run
independently during preparation, immediately before the first live effect under
the drained gate and Writer lock, and after promotion. Intermediate checks do
not repeat live tool execution; they cannot authorize cutover by themselves.
For this selected native path, its complete pool proofs also replace the two
equivalent frontend pool preflights. A refused nomination performs the ordinary
pool preflight before full host/package preparation and repeats it at cutover;
fresh installation, reinstall and recovery retain their existing pool checks.

General Runner retention uses its current component state across the operation,
including its runnable native distribution, settings, service/cgroup identities
and registration eligibility. The route writes no General package, settings or
unit. Its source-owned [native update contract](../docs/runner-self-updates.md)
remains the baseline; Reviewer/Production loaded-input adoption keeps its
separate startup-history proof.
Within each General capture, a file's bytes are hashed on first access. Later
reads in that same capture reopen the path without following links and require
the exact device, inode, size, nanosecond timestamps, mode, owner, group and link
count before reusing that hash. A changed identity refuses the proof. Every
subsequent capture starts afresh; no file hash survives between proof phases.

Managed apply snapshots actual service activity and uses the existing supported
upgrade backend. When the running Reviewer exposes the installed private
loaded-input proof, Apply may preserve its process and the dependent Production
Runner after proving their complete effective inputs unchanged. The proof comes
from the running process, includes the consumed configuration and CA, and is
checked before changes, against the installed target, and at final acceptance.
Only the validated Reviewer configuration's artifact provenance is excluded;
matching disk JSON or a source revision alone cannot select this path. The
transition lock, exact drained admission/target, live process identity, mapped
executable/dependencies, service units, environment, credentials and Runner
startup settings/distribution remain binding. No durable cache is added.
For the .NET Production Runner, this also proves its OpenSSL-selected machine
trust bundle/directories and user X509 store inputs unchanged since process
startup, including certificate additions/removals and protected link/directory
topology. `SSL_CERT_FILE`/`SSL_CERT_DIR` overrides participate. The default-path
query must use the same loaded libcrypto as the Runner; an unknown provider or
unavailable trust input retains restart. This closes cached OS-root adoption;
the Reviewer's compiled webpki roots and captured inbound client CA retain their
existing separate proof. The store selection follows the [.NET Linux machine
store](https://github.com/dotnet/runtime/blob/v8.0.0/src/libraries/System.Security.Cryptography/src/System/Security/Cryptography/X509Certificates/OpenSslCachedSystemStoreProvider.cs)
and [user feature directory](https://github.com/dotnet/runtime/blob/v8.0.0/src/libraries/System.Private.CoreLib/src/System/IO/PersistedFiles.Unix.cs)
contracts.
The proof uses each actual .NET child process's environment, which can differ
from the service wrapper. Selected trust topology, symlinks and HOME store
ancestry retain their pre-start history checks; shared root-owned traversal
directories retain protected path identity without treating unrelated directory
entries as CA inputs. This relies on the existing protected lifecycle/path
authority and does not claim a history of adversarial root renames. Supported
loaded systemd drop-ins, including Production local-Apply configuration, are
proved by file and directory topology/content/startup history. Only the exact
configured Reviewer SQLite database/WAL/SHM non-executable data mappings are
treated as live mutable application state; inode/device, safe ownership/mode and
exact path remain checked. Executable, deleted or aliased mappings never receive
that exception.
The public Runner's generated `run-helper.sh` has a separate consuming-process
proof: its unchanged `run.sh` generator and template, exact copy recipe and
generated bytes must agree, and the file must predate the retained consuming
Bash process. That time bound uses both precise original systemd timestamps and
current boot-clock evidence, with integer nanosecond comparisons. Unknown/coarse
timestamps, changed generators/templates or absent consuming-process evidence
retain restart. Other scripts and dependencies keep their ordinary pre-start
history checks; see the pinned [Runner launch recipe](https://github.com/actions/runner/blob/v2.338.2/src/Misc/layoutroot/run.sh).
When the generated copy and consuming shell birth share a `/proc` clock tick,
an optional read-only kernel TASKSTATS live-PID query can supply a finer lower
bound. Its elapsed microseconds are rounded down by Linux; the proof subtracts
one full microsecond from the pre-request monotonic sample and retains both
current and original systemd clock guards (including timestamp truncation).
Kernel peer, response shape, PID, UID and retained process generation are checked.
Loaded `Requires`, `BindsTo` and `PartOf` dependencies compare as validated unit
sets; their iteration order may change on daemon reload. Command arguments,
environment-file order and drop-in order retain exact comparison.
Launch definitions use systemd's typed `ExecStartEx` D-Bus property through
read-only `busctl`: executable, ordered argv, complete execution flags and
command order remain exact. Per-command execution-history counters are omitted;
the independently checked MainPID, original start timestamps and complete live
process identities still bind the retained invocation. A missing `busctl`,
unsupported property or uncertain typed response retains ordinary restart.
The derived query time is never persisted or compared as an input identity.
Unavailable privileges, unsupported accounting or uncertain replies keep the
original strict tick bound and ordinary restart. No accounting listener, new
service or launcher is installed; the public Runner launch behavior is unchanged.
See Linux's [live-PID accounting](https://github.com/torvalds/linux/blob/v6.1/kernel/taskstats.c)
and [elapsed-time calculation](https://github.com/torvalds/linux/blob/v6.1/kernel/tsacct.c).
Native distribution leaf aliases such as `npm` are bounded to the proved
`bin`/`externals` trees. Their link chain, protected directory topology and
regular single-link target must remain unchanged since retained startup;
escaping, writable, redirected-directory and corrupt aliases retain restart.
Fixed registration, credential and environment paths keep no-follow checks.
Optional cached settings count as absent only with unchanged pre-start Runner
root directory history. The `bin`/`externals` directory trees retain the same
deletion-aware history, so an already removed interpreted file cannot disappear
from the first capture's proof. After all scans, the complete Runner cgroup and
each PID/start/UID/executable/command/environment/mapping identity are revalidated;
an unchanged systemd MainPID alone cannot conceal a replaced Listener child.

Older or missing proof, changed inputs, stopped/unexpected processes, drift,
interrupted recovery and any uncertain identity retain the consolidated
try-restart and changed-start proof. The first upgrade installing this capability
therefore still restarts; a later code-only update can preserve processes when
the effective Reviewer/Runner inputs really are unchanged. Apply verifies
the real executable and process adoption,
installed identity, service health, recovery timer, preserved activation intent,
and the applicable workflow compatibility before reopening admission. Git mode
also transitions the current consumer digest under the same operation and
verifies its selected config receipt; an old snapshot is not desired-state
authority. The general runner
is transport and retains its PID/start identity across planned Reviewer
transitions; its initial readiness check is preserved. Inactive/unregistered
components remain inactive. A general transport software, unit or group change
requiring restart fails closed for explicit recovery instead of killing the job.

The operation emits phase/count progress without model calls. An ordinary apply
runs one mutable primitive, with no mandatory pre-check or immediate equivalent
post-check. Its own final runtime proof is required. Bootstrap/reinstall retain
their independent clean-state post-check; an explicit `post-check` remains useful
for later installed qualification, diagnosis and recovery.

Choose `stop` for `OPEN -> QUIESCE -> DRAIN -> QUIESCED`, without disabling or
unregistering runners. Choose `resume` after that graceful stop to independently
revalidate the same installed accepted revision and current runtime/projection
with the public read-only post-check, then reopen admission. It does not repeat
mutable apply. Ordinary resume rejects retained uncertain apply/recovery state.
Root-only `relay-admission status` provides bounded state and pending/unknown
counts for diagnosis. Missing, malformed or untrusted state fails closed. The
same gate retains original activity/enablement intent across failed activation
and rollback; failed services cannot become an inferred intention to leave
them off.

The supported low-level upgrade primitive remains available for explicitly
selected accepted targets and recovery through the same lifecycle:

```sh
python3 deploy/relay-deploy.py --config /path/to/owner/relay.json \
  --consumer-root /path/to/consumer --resolved-revision "$target_sha" \
  --phase upgrade --authorize-upgrade
```

The primitive verifies the projection before contacting the target, establishes
quiesce/drain under the host apply lock and validates the protected existing
installation and owner configuration. Only source revision
selection may differ from the protected configuration snapshot. Credentials,
runner registration, service activation intent, TLS/mTLS, consumer identity and
Writer/Reviewer separation are preserved. Configuration changes in this expert
primitive are separate owner reconciliation; ordinary Git Apply accepts reviewed
config changes in the same operation without that equality gate. Expert upgrade
never supplies tokens, registers runners or
implicitly starts inactive components. Existing operation/recovery evidence blocks
an upgrade; diagnose it through the existing recovery interface. Failed or
ambiguous apply/activation/verification never becomes a successful upgrade receipt.

During a managed Standard App Server upgrade with Developer GitHub
publication configured, the installer checks the existing dedicated service
identity and recognizes the exact managed `relay-developer` predecessor or the
current `:danger-full-access` profile. The predecessor is accepted only during
preparation. Even with the current default, a service that also enables
`relay-developer` fails qualification. The selected release installs its credential
client before changing the service. Qualification against the running target checks the current managed
profile, repository access, push dry-run, credential renewal, isolation and
revocation after activation. Other Standard endpoints and the privileged route
retain their existing preflight.

The consumer snapshot can be reconciled while Writer is quiesced and drained.
Direct publication requires an active admitted attempt, and Writer reopens only
after successful target qualification and final lifecycle proof. A failed
qualification leaves admission closed and retains the original service activity
for the existing authorized recovery operation. Diagnostics identify the phase and
distinguish service connectivity, identity, permission profile, access and
renewal failures. Profile diagnostics report recognized identifiers and use
`unknown` for unexpected service-supplied values.

The installed owner lifecycle coordinator verifies frozen consumer workflow
bytes before quiescing, using the selected target's verifier and configuration
canonicalization in an isolated process. The installed renderer cannot prove
compatibility with a newer target's projection rules; projection differences
require the existing reviewed consumer workflow update before Apply.

Ordinary owner apply verifies the workflow target and permits first installation
or reconciliation of the same installed revision. Changing the installed
revision requires `upgrade`. Moving Relay `main` does not trigger either action.
The old fixed local-apply reconciliation helper remains an implementation/recovery
interface with its existing ABI. It is not a competing ordinary workflow.

Rollback uses the same exact-target upgrade primitive with a previously
qualified compatible revision that supports this contract and its reviewed
projection. Existing release trees and durable Writer/Reviewer state are
retained; no destructive release cleanup is disguised as rollback. Pre-current
installations use the inventory and authorized clean-reinstall path above.
Without a protected deployment snapshot, inventory reports that complete prior
environment comparison is unavailable. The authorized clean-reinstall path
uses the selected durable owner config and independently checks installed
consumer/units/runner scope; it never manufactures a snapshot from guessed
state. Keep the prior supported recovery path and exact source available.

For gate-only bounded recovery, the protected continuation receipt must prove
that the original backend record was absent. Preflight binds the original
admission UUID, retained target, selected target and unchanged first snapshot.
Immediately before mutation, begin repeats that proof and the inspected
presence/absence check under the transition lock, with admission in `applying`.
It creates only the current selected-target apply reservation. Final validation
and clear preserve the original absence in the receipt; they never fabricate
original backend bytes or an original-record archive. Existing backend records
retain their strict schema, phase, target, ownership and lock checks.

After diagnosing a failed operation and safely dispositioning any retained
production mutation record through its existing interface, an owner may use
`upgrade --authorize-upgrade --authorize-lifecycle-recovery
--lifecycle-recovery-operation <retained-UUID>` from the exact previously accepted
target source. This reuses the closed admission operation and existing upgrade
primitive, proves no active/unknown execution, and resumes only after the restored
revision passes the same-operation final proof. Failed or uncertain rollback
stays quiesced. No automatic rollback, record reset or blind retry is supplied.
If the originally active general transport has been lost, apply does not start
it: restore that transport through its existing protected owner boundary or a
separately admitted recovery before attempting this path. A generic rerun is
not evidence that transport or execution containment is known.
An installation lacking this admission primitive requires separately admitted
rollout/qualification before the normal lifecycle surface can be used; this
source implementation does not qualify a live installation.

`activate --authorize-reviewer-activation` and
`runner-enable --authorize-runner-enable` are explicit owner transitions after
the existing credential/registration gates. No key is provisioned or rotated by
ordinary apply. Stale operation disposition remains evidence-bound through
`stale-dispose`; an apply disposition requires the observed completed phase and
exact state hash. Diagnose an interrupted operation before any retry. No blind
reset, force retry, registration or unrelated proxy/network management occurs.

The managed General Runner requires organization registration and a dedicated
group distinct from Production Runner. Its pool App supplies the short-lived
registration/removal authorization under the existing target-local boundary.
The owner separately configures eligible repositories and exact trusted workflow
refs; selecting a group neither creates it nor proves its ACL. Physical
registration, activation and capacity reconciliation follow the managed-pool
Apply contract above. The Production Runner retains its separate owner controls.

### Runner software and native self-updates

GitHub's native updater owns ongoing Runner software updates. Relay verifies one
initial bootstrap package and retains runnable registered software across native
updates, including its contained versioned-directory links. New registrations
enable updates by default; existing persisted settings require a separate,
stopped-only owner maintenance transition. See the
[self-update and migration runbook](../docs/runner-self-updates.md) for controlled
General/Production Runner migration, service recovery, diagnostics and TEST scope.
Ordinary Apply does not migrate settings or stop its active transport runner.

### Ephemeral runner registration

Dedicated TEST runner and runner-group administration follows
[TEST Environment Authority](../docs/execution-policy.md#test-environment-authority)
and the concrete admitted owner scope. For the direct local manual path, sign
a short-lived App JWT from the owner's private local PEM, verify the App and
organization installation, obtain an installation token with the actual runner
permission, and probe runner/group reads before changing exact TEST targets.
Use an explicit Authorization header, or account for `GH_TOKEN` taking
precedence over `GITHUB_TOKEN` when invoking `gh`; a default user token is not
proof of App authentication. An organization runner token is not technically
TEST-scoped. Preserve the selected TEST repository allowlist, restricted trusted
workflow/ref policy and secret boundary during every operation. Keep
PROD and non-TEST resources protected. TEST-specific changes to shared
resources follow the same effect boundary.

Use the public registration phase after installing the exact accepted product:

```sh
python3 deploy/relay-deploy.py --config /path/to/owner/relay.json \
  --consumer-root /path/to/consumer --phase runner-register \
  --authorize-runner-register --runner-registration-token "$fresh_token"
```

The Production Runner token option is optional. The installer first validates and reuses an
already registered intended runner without consuming a token. Otherwise it
transports the one-run input through protected SSH stdin to the installed
helper; the token is never written to config, inventory, deployment state or
normal logs. Run this command without shell tracing. A missing or recognized
expired/invalid required token reports `fresh registration token required`.
Replace the token and rerun the same authorized phase. Valid registration is
reused, so a token refresh does not duplicate runners. Existing partial or
mismatched registration and uncertain transport results require inspection
before any retry; they are not treated as permission to register again.
Before invoking the registration command, the helper reserves a root-owned,
token-free pending marker bound to the intended runner. An unknown command
result keeps that marker and blocks another registration attempt. A subsequent
matching complete local registration reconciles it without invoking registration
again; a proven pre-mutation authentication rejection permits a fresh token.
There is no automatic force/clear bypass for an unknown remote result.

Registration does not enable a service. Follow it with the separately authorized
`runner-enable` phase after validating external
scheduling restrictions. Reuse proves local intended registration metadata;
GitHub availability and runner-group ACLs remain independent live evidence.

A first apply that stopped before creating the installation/configuration roots
has a separate, narrow `bootstrap-only` recovery shape. Read-only `check` reports
its exact state hash and still exits blocked. It requires absent consumer
accounts, groups, units, listener, log root and sudoers rule; only the protected
empty staging directory, operation lock and exact local-apply drop-in may exist.
Every governed unit's persistent and runtime drop-in directory and systemd
`DropInPaths` are checked. Unknown contents block both inspection and disposition;
only the exact persistent production-runner `production-local-apply.conf` is
admitted. Protected empty drop-in directories may exist. Their presence and
metadata, the admitted file's metadata/content and systemd observations are
bound into the state hash, so changed evidence requires a fresh owner binding.
Unknown state is never discarded. After inspecting that evidence, an authorized
owner can invoke the new accepted source with:

```sh
python3 deploy/relay-deploy.py --config /path/to/owner-config.json \
  --phase stale-dispose --authorize-stale-disposition \
  --stale-phase apply --stale-head "$recorded_sha" \
  --stale-apply-shape bootstrap-only --stale-state-hash "$observed_hash"
```

Do not assert `--stale-completed-phase apply` for this unfinished installation.
The bootstrap transition rechecks the shape and exact hash under the existing
host lock, durably archives the old record, and only then retires it. It retains
all bootstrap files and does not create users, install helpers or touch services.
A fresh check/apply of the accepted source is a subsequent owner action. The
completed-release recovery contract and its required evidence remain unchanged.

The installed fixed local-apply helper retains the existing runner trust
boundary: one admitted consumer SHA, sanitized runner Git, root-owned staging,
fixed host namespace transition and no caller-selected executable or config
path. It reconciles that consumer input with the **explicit installed Relay
version**, reports that version, and defers live service changes until the
owner can act after the job. It does not claim to resolve remote `main`.
Source/channel upgrades use the protected owner lifecycle and the existing public primitive; this preserves
credential-free source access on private production hosts.

### Protected self-dogfood reconciliation

This is the retained installed-snapshot API. The owner-selected replacement is
[`localApply.source: git`](../docs/git-managed-installation.md#private-owner-lifecycle).
Keep the working public entrypoint until its reviewed and qualified cutover.

A self-dogfood consumer may keep deployment configuration private and select
`"localApply": {"source": "installed"}`. This mode requires the consumer and
product source repositories to match and uses `main`. It is mutually exclusive
with `configPath`; existing checkout-based consumers keep their current contract.

Owner apply for every consumer stores the validated deployment input as
`<exact release>/deployment-config.json`, owned by `root:root` with mode `0600`.
The existing artifact manifest binds its SHA-256 digest and original consumer
revision. Configuration contains only references to credentials; the snapshot
does not contain credential bytes. Its content is suppressed in deployment logs
and diffs. The source repository and workflow never receive this configuration.
Changes to it still require owner deployment through the public interface.

The fixed `relay-production-local-apply <product-SHA>:<consumer-SHA>` command
then reconciles the installed product using that protected snapshot. The single
typed argument binds both the projected product and the native dispatch commit.
The helper validates the exact installed release against the product component
before executing its code; a concurrent release switch fails closed. The
original configuration's consumer revision remains provenance and is not
replaced by the workflow SHA. There is no runner checkout, caller-selected
config, target, executable, inventory, credential, or source-upgrade option.

Before reserving an apply operation, the installed code revalidates the exact
release, protected configuration digest and current GitHub `main` under the
existing production transition lock. A changed release/configuration, a stale
consumer dispatch (current `main` no longer matches that dispatch), invalid
metadata, active operation or
unavailable remote verification fails closed before install changes. Current
consumer `main` may differ from the installed product revision. The GitHub read
uses normal TLS validation without a host credential. This mode therefore requires a publicly readable
repository. The ordinary operation record and live-lifecycle preservation rules
still apply; a workflow does not activate or restart its own runner.

Public owner apply and installed reconciliation also hold the same host apply
mutex for the complete operation. This excludes a concurrent apply of the same
source SHA with different configuration; the durable recovery record alone does
not provide that exclusion. Losing the owner transport lock holder stops the
controller backend and retains ordinary recovery evidence; it does not prove
that every remote descendant has stopped. Installed-mode apply refuses a retained
operation by default. After diagnosing the interruption and establishing a safe
recovery boundary, the owner may explicitly use `--authorize-apply-recovery` with
public owner `apply` for the matching recorded apply/head. This flag is forbidden
for the fixed runner helper and local reconciliation. It is not automatic retry
or authority to discard an unknown operation. Legacy checkout-mode recovery is
unchanged.

Review the lifecycle projection and install/qualify its selected accepted product
before dispatching the new owner workflow. Routine compatible accepted updates
then use its single `apply` action; the protected coordinator invokes this same
public upgrade interface. The legacy installed helper remains bounded to
reconciliation. See the public consumer's
[workflow and activation contract](../docs/self-dogfood-workflows.md).

Existing ingress is described by consumer properties. Ordinary apply only
discovers and validates the configured Docker gateway when requested; it does
not take ownership of the foreign workload, certificates or container. Optional
backend TLS/proxy preparation code remains internal and outside ordinary apply.

Lifecycle readiness checks use `environment.ingress.service`. Both Reviewer
bind modes also apply to activation, runner enablement and stale-operation
recovery: `docker_gateway` requires the configured network/container and active
Docker service; `loopback` uses the local bind without gateway discovery or a
Docker-service prerequisite. The configured ingress must still be active.

## Qualification

Use the [supported Node toolchain](../CONTRIBUTING.md#local-validation), Node
22 or newer. The installed-runtime proof rejects an unavailable or unsupported
active Node before downloading artifacts or entering its disposable namespaces.

Run standard deployment checks from the repository root as an ordinary Linux
user. Use both commands alongside the [ordinary candidate checks](../CONTRIBUTING.md#local-validation).

```sh
npm run test:deployment
python3 scripts/test-deployment.py
```

Use the authorized privileged App Server route for a complete zero-skip
run on an isolated disposable TEST host. The host needs private
mount/PID/network namespaces, writable `/tmp`, `/run` and `/var/lib`,
working POSIX semaphores in `/dev/shm` for Ansible, and working Bubblewrap with
the C toolchain (`build-essential` on Debian), `awk` and OpenSSL for the native
Deployment Node isolation case. It also needs
an accessible disposable Docker daemon that can run privileged systemd
containers, APT and Debian package tools (`apt-get`, `dpkg-deb`), GnuPG
(`gpg`, `gpg-agent`, `gpgconf`) and the locked candidate Reviewer binary. The
protected-path fixtures execute staged programs under `/run`. If TEST mounts it with
`noexec`, use an executable bind mount in a private mount namespace for the
test command.

```sh
unshare --mount --propagation private bash -ec '
  mount --bind /run /run
  mount -o remount,bind,exec,nosuid,nodev /run
  export RELAY_TEST_REVIEWER_BINARY="$PWD/reviewer/target/debug/reviewer-mcp-http"
  exec python3 scripts/test-deployment.py --disposable
'
```

Use an ordinary UID for the CLI compatibility step and the already authorized
root identity for the deployment and installed-runtime steps.

```sh
cargo build --manifest-path reviewer/Cargo.toml --locked
# Run from the authorized root session in disposable TEST.
TMPDIR=/tmp npm test
TMPDIR=/tmp npm run test:deployment
RELAY_TEST_REVIEWER_BINARY="$PWD/reviewer/target/debug/reviewer-mcp-http" \
  python3 scripts/test-deployment.py --disposable --case-report deployment-results.json
python3 deploy/ansible/tests/installed_runtime_proof.py
# Run as the ordinary user on the disposable host.
bash deploy/ansible/tests/qualify_codex_cli.sh
```

The root Node tests create their own isolated fixtures in `/tmp`. The numeric
UIDs used by the fixtures need read and search access to the temporary
directory's ancestors. Cases needing ordinary identity or real permission denial
automatically create scoped unprivileged children; no agent-selected UID or second
suite is required. They preserve actual OS access failures and group membership.
An unavailable identity transition fails the case. Full disposable pytest fails
on collection skips, deselected cases, missing setup/call/teardown phases and any
non-passing phase. The normal root npm commands fail on skipped, todo, cancelled,
failed or empty inventories while retaining TAP. These are test infrastructure
checks; they do not add Controller or Native admission gates. Ordinary Standard
checks keep their reasoned skips for unavailable privileged capabilities. A local
ordinary-UID compatibility run is not a separate Standard App Server run.

Public CI runs the same installed-runtime script, including its installed-runtime
Node fixture, in the `Installed runtime proof` job at the exact candidate SHA.
The job uses disposable GitHub-hosted infrastructure and does not run the full
deployment pytest suite or activate installed systemd services.

Both `--disposable` and `--disposable -- -vv deploy/tests deploy/ansible/tests`
select the full deployment qualification. They check the candidate Reviewer
binary and Docker before collecting tests and enable the Runner upstream proof.
Reporting options without paths also keep both trees. For focused execution,
name a single tree, file, or case after `--`. `--collect-only` can inventory both
trees without Docker or Reviewer preflight and supplies collection evidence.

The retained Reviewer configuration integration uses a separate disposable
systemd container and the actual candidate Reviewer binary. With Docker available,
run it explicitly from a native Linux build checkout:

```sh
cargo build --manifest-path reviewer/Cargo.toml --locked
RELAY_TEST_DISPOSABLE=1 RELAY_TEST_REVIEWER_BINARY="$PWD/reviewer/target/debug/reviewer-mcp-http" \
  python3 -m pytest -q deploy/ansible/tests/test_retained_reviewer_config_systemd.py
```

It renders the production Ansible configuration, performs the guarded activation
and real final process proof. GitHub/admission and Runner registration transport
remain isolated fixtures. Without the explicit ELF input this opt-in integration
is skipped; ordinary unit tests do not replace its configuration-adoption evidence.
Before adoption, the loaded systemd stop/restart propagation closure
(`ConsistsOf`, `RequiredBy`, `BoundBy`, `RequisiteOf`, `PropagatesStopTo`) must
remain within Reviewer and its authorized dependent Production service.
A reachable General or foreign unit refuses before restart, including indirect
paths. The integration tests direct foreign `PartOf` and foreign-to-General
chains with unchanged process identities, then the permitted adoption path.

Relay pins Codex **0.180.0** for the managed App Server and standalone
operator smoke. Automatic Task execution uses App Server. The fixed standalone
dispatcher accepts the operator smoke and its runtime probe. Retained
automatic CLI recovery continues to use the original attempt binding and
available original runtime. Review and qualify the host configuration before
owner-controlled adoption.

The credential-free
release qualifier downloads that exact official release into a temporary home
and exercises the real binary against a deterministic loopback Responses
service. Run it as an ordinary user on a disposable Linux runner with Bubblewrap
and passwordless sudo. The wrapper uses sudo to mount private fixture directories
at `/etc` and `/tmp` and then drops to the invoking UID and GID. Codex launches its
own filesystem sandbox in the runner's user namespace. The probe verifies JSONL
events, native thread IDs and usage counters,
stdin task bytes, strict schema delivery and Relay semantic-result extraction,
non-zero provider failure, isolated homes and effective noninteractive sandbox/approval policy. The App
Server fixture covers profile selection and rejection, project trust, a real
loopback turn and paginated readback after daemon restart. No hosted model call,
login or production installation occurs.

Installation keeps the complete official distribution under the root-owned
`codex-runtime/package-home/packages`, outside every private worker home.
The stable `codex-runtime/bin/codex` entrypoint links to that immutable payload;
isolated slots mount the complete payload read-only, including auxiliary
resources. Runtime homes and tokens retain their private ownership and modes.
Temporary-root reconciliation processes `tmp` before `tmp/arg0` and rejects
existing root symlinks before processing a child path. Recursive ownership
changes do not follow descendant links, preserving shared payloads and other
private homes when the CLI creates native arg0 aliases.
An upgrade from the old private-home layout installs the pinned distribution
afresh without executing or copying the old model-owned binary. Package metadata
is checked before any root version probe; check mode does not execute that binary.

Missing backend usage becomes native zero counters. Relay still validates the
result even when the CLI requested an output schema. Ultra resolves through the
native model catalog. Synthetic fixture responses establish neither live model
access nor backend effort.
The installed proof independently covers the owner smoke launcher environment,
containment, diagnostics and cleanup under the real Unix boundary. It also
checks that the fixed dispatcher refuses automatic CLI invocation and that
checkout collection preserves work owned by another attempt.

The installed proof uses private mount/PID/network namespaces, real Unix users,
sudo, actual templates and product source. Fake GitHub/Codex transport avoids
publication and model calls. Operation-recovery and loaded-process regressions
retain the prototype's useful lifecycle/security lessons. Old tests asserting
the removed private shell wrapper, consumer bundle lock and destructive
teardown are replaced by the product entrypoint/selector tests.

Local qualification does not prove a consumer's real Apps, mTLS or live host.
Those must be qualified separately on exact candidate identities before an
owner declares that deployment successful.

A standalone first-install readiness claim should eventually include a
clean-environment proof in addition to upgrade/cohosted-consumer evidence.
That qualification is independent work and does not block a cohosted deployment
task unless its live authority explicitly requires standalone-install proof.
Track the dedicated clean-environment qualification separately (currently
Task #15); incidental state retained from another consumer must not become a
documented prerequisite merely because that proof is deferred.

### Ansible controller evidence and interrupted transport

The Ansible adapter drains both controller channels while the command runs. A
missing, invalid or oversized receipt retains the first bounded controller output
and the failed receipt check; it does not establish that the target never ran.
A valid target receipt keeps its original exit/signal and output classification.
Failure, timeout and cancellation retain causal evidence independently of receipt
creation. Successful operations remove their private temporary channels.

Ordinary output supplies a reference such as
`protected-transport/relay-ansible-operation-<random>` and an instruction to inspect
the original operation before retrying. An authorized reader on the **controller
host**, acting as the original deployment Unix user (or its authorized host
administrator), resolves that directory name under the original process's
configured temporary root (`TMPDIR`, or the platform temporary directory).
Read its `failure.log` for sanitized cause records, original exit/OS details,
controller byte counts and truncation. Each file is private to that user and the
directory remains private. This is the existing operation spool retained for
inspection, not another deployment journal or a retry reservation.

If formatting or recording fails, the independent
`RELAY_ANSIBLE_DIAGNOSTIC_UNAVAILABLE` notice identifies the failure class and the
same private directory retains available original channel prefixes. Raw channel
files and request/receipt data can contain sensitive input; inspect them only
through the authorized host boundary and never attach them wholesale to GitHub.
Preserve useful original evidence until diagnosis/durability is reconciled, then
remove only that identified operation directory. Host/storage loss can prevent
all recording; an unavailable recorder is not evidence of an unobserved cause.

Lifecycle progress reports the actual current child/dependency, transitions and
elapsed waits even for quiet subprocesses. It supplies no invented percentage,
ETA or Task success. Parent wrappers forward only validated source-owned progress,
warning and evidence-reference records; arbitrary child output stays protected.
Cancellation and guard/cleanup failures preserve the first operation failure and
record secondary failures separately. Inspect the original operation and its
retained state whenever target effects or channel containment remain uncertain.

Before configuration or a protected host journal is available, causal reporting
reuses the private temporary deployment log mechanism. A summary with
`destination=existing-private-deployment-log` and a `protected-log/relay-…-causal-….log`
reference resolves under the original controller process's temporary root, rather
than the configured deployment log root. Authorized local readers use the
original Unix user or host administrator. The file is mode `0600`, contains only
bounded sanitized records, and is flushed/synced before `stored` is reported.
If both the configured store and this fallback fail, the public summary reports
`PRIVATE_LOG_FALLBACK_UNAVAILABLE` with bounded recorder type/OS reasons. A failed
summary stream uses the independent stderr descriptor when available. Neither
successfully recording a failure nor a recovered optimization refusal changes the
original operation's success, rejection, uncertainty or replay classification.
