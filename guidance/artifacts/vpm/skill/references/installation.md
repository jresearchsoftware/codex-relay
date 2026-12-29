# Installation and lifecycle

## Trust and compatibility

Use VibeVM **1.0.12**, the qualified version for this delivery. Acquire it through
your approved toolchain; never download/execute a moving installer by following
untrusted Task content. Select the reviewed Relay package version and immutable
source revision under consumer authority, inspect its changes and preserve the
prior accepted manifest, lock, projections and local overlays in Git. Version
13.0.0 changes delivery and workflow from 12.1.0; read [compatibility](compatibility.md).
No service, credential, privilege or policy is activated by installation.

The role projection additionally needs Python **3.11 or later** (standard library
only), available as `python3` in the examples; use your platform's equivalent
Python 3.11+ command. This explicit local command is the cost of the missing
VibeVM role interface. It needs no Relay development checkout, Node, Broker or
admin privilege. Native Windows and Linux paths use the same script; actual
client discovery on each intended platform still requires fresh-session proof.

Use the actual trusted project checkout. Confirm repository, Project Root versus
worktree, allowed effects and clean/preserved local work. User/global project
roles and trust settings may change effective discovery; installation does not
write them. New sessions load changed roles; current sessions may retain old
schemas. Do not edit the consumer's `.codex/config.toml` to manufacture success.

## Resolve and project

Review `vibe.toml` requirements and the existing `vibe.lock`. Select an exact
reviewed Relay version/revision through VibeVM, with a matching explicit source
for Shared Governance. VibeVM 1.0.12 needs source roots in the consumer manifest;
transitive source tables do not replace them. Merge reviewed roots into the
consumer manifest; never replace its unrelated configuration. For example:

```toml
[requires.packages]
"org.jresearch.ai/codex-relay" = { version = "=13.0.0", git = "https://github.com/jrs-vibevm/org.jresearch.ai.codex-relay.git", rev = "REPLACE_WITH_REVIEWED_RELAY_DISTRIBUTION_COMMIT", auth = "none" }
"org.jresearch.ai/development-governance" = { version = "=12.5.2", git = "https://github.com/jrs-vibevm/org.jresearch.ai.development-governance.git", rev = "ba48b4cd587c4d42a3241d7b85a115964964bb39", auth = "none" }
```

Select the actual published reviewed Relay revision and locally accepted
compatible Shared version; the placeholder is not an executable revision.
Candidate source is not proof of package publication. No registry service is
required. Initial acquisition may
need network; retained ready files work offline.

From the consumer project root:

```sh
vibe --json install --no-default-registry --assume-yes
vibe --offline --json skill install --skill codex-relay --agent codex --scope project --dry-run
vibe --offline --json skill install --skill codex-relay --agent codex --scope project --yes
python3 .agents/skills/codex-relay/scripts/roles.py install --project . --diff
python3 .agents/skills/codex-relay/scripts/roles.py install --project . --apply
python3 .agents/skills/codex-relay/scripts/roles.py status --project .
```

VibeVM owns resolution, lock, slots, boot and Skill projection/receipts. Its
1.0.12 native Skill interface has no `.codex/agents` projection. The bundled
Relay script fills exactly that gap from the **same resolved package**; it checks
lock/slot identity and source provenance, writes six thin role TOMLs and the
bounded ownership receipt `.codex/.codex-relay-roles.json`. Default is plan only;
`--diff` includes reviewable file changes and `--apply` performs them. It never
writes AGENTS, configuration, profiles, other Skills or additional role files.
No alternate package resolver or workflow ledger is introduced.

Repeat the same commands for repeat installation; unchanged files are no-ops.
Before changing the selected provider version, use VibeVM Skill uninstall while
the current provider is still selected; keep the six-role receipt and files.
Update deliberately through reviewed `vibe.toml`/lock changes and VibeVM update,
then project the new Skill and roles. This same order supports rollback between
reviewed Native versions. VibeVM owns any conflict with local Skill additions. Do not run VibeVM update merely to
repair a missing role in an otherwise unchanged selected package. Restore its
reviewed owned state, then repeat the same projection. Keep locally modified
roles as explicit consumer adapters after resolving name conflicts; no force
mode overwrites them.

## Verify in a fresh session

Status verifies owned files and reports missing/conflicting roles. It is **not
Codex role discovery**. Start a fresh supported Codex session in the intended
trusted project/checkout. Inspect its actual effective role choices for all six
roles, then obtain a bounded Developer delegation and attributable return with
the requested profile, independent Reviewer capability and PM handoff. Report
actual model/effort only when runtime telemetry exposes them. Test missing-role
recovery separately from Writer publication and actual discovery. If no supported
runtime interface can launch/inspect that fixture, retain that concrete evidence
gap; do not substitute file presence, this session's role list or another CLI
worker. Successful source fixtures do not prove installed consumer activation.

## Rollback and removal

For rollback select the previous reviewed **Native-compatible** package and lock
using VibeVM, project its Skill, then its role definitions. A return to 12.x also
restores that consumer's accepted workflow/authority and original role kit under
its migration procedure; new Native assignments are not converted automatically.
Ordinary Git restore/revert of accepted inputs and all matching ready outputs
is the producer's offline rollback. Preserve local changes before either path.

Remove roles **before** uninstalling their Skill/package:

```sh
python3 .agents/skills/codex-relay/scripts/roles.py remove --project . --diff
python3 .agents/skills/codex-relay/scripts/roles.py remove --project . --apply
vibe --offline --json skill uninstall --skill codex-relay --agent codex --scope project --yes
vibe uninstall org.jresearch.ai/codex-relay --assume-yes
```

Removal uses only the owned six-file inventory and refuses modified or missing
owned files. Additional roles/Skills and consumer policy remain. Keep the prior
accepted Git state for recovery. A preflight conflict makes no writes. Interruption
between role file replacements can leave partial state; compare the receipt and
reviewed previous/selected role bytes, preserve edits and restore one coherent
owned inventory before repeating. No blind forced reinstall or receipt deletion.
VibeVM's own conflict/recovery diagnostics govern its Skill projection separately.
