# Obtain and maintain Relay guidance

Guidance, product installation and live work authority are separate. Select an
independently accepted immutable Relay revision containing the desired version.
`PROVENANCE.json` identifies product inputs, delivery form, shared protocol source
and generated hashes. Do not resolve a moving `latest` during execution.

Guidance **13.0.0** is a **MAJOR** from 12.1.0 because the current product removes
Controller execution/publication and Rust Reviewer MCP interfaces together.
Review [compatibility](compatibility.md) before upgrading an installation or
migrating a consumer. This source candidate publishes no release or consumer
rollout; prior frozen packages retain their bytes.

## Delivery forms

| Form | Source in selected Relay revision | Shared source |
| --- | --- | --- |
| Standalone Skill | `guidance/artifacts/standalone/codex-relay` | Complete attributed immutable snapshot |
| Native VibeVM flow | `guidance/artifacts/vpm`, plus `vpm-consumer.toml.in` | Consuming project's reviewed lock and selected Shared slot |

Both derive from one authored Skill. Native nested lock/slots are publisher
closure evidence, not a second active policy or fallback. Ordinary reading uses
committed ready files offline without installation, network or resolver commands.
Consumer roles, policy, language, checks and selected protocol adoption remain
consumer-owned. Installing guidance installs no services, credentials or MCP
connection and changes no ChatGPT Project Settings.

## Standalone projection

The optional deterministic projector needs Python 3.11 or newer. From a selected
complete extracted artifact:

```sh
python3 codex-relay/scripts/project.py install --target /path/to/consumer --bootstrap --diff
python3 codex-relay/scripts/project.py install --target /path/to/consumer --bootstrap --apply
```

The default is a read-only plan. `--apply` changes only owned Skill files and,
with `--bootstrap`, its one managed AGENTS routing block. Preserve human text,
overlays and other Skills. The projector rejects managed drift, unsafe traversal,
foreign/malformed markers and colliding local content. Native client catalogs
and general YAML parsing remain client-owned; inspect unusual/ancestor/global
catalogs if duplicate discovery is reported.

Update and rollback use an explicitly selected complete version and the same
plan/review/apply path. Ordinary Git review and revert may also preserve complete
manual copies. Removal verifies owned bytes and leaves unowned additions:

```sh
python3 codex-relay/scripts/project.py remove --target /path/to/consumer --diff
python3 codex-relay/scripts/project.py remove --target /path/to/consumer --apply
```

Receipts track projection ownership, never Task or execution authority. Reconcile
partial/drifted updates from reviewed consumer Git state; no background repair
or automatic update occurs.

## Native VibeVM projection

Use the pinned hash-checked binary and generated consumer template from the
selected artifact. Supply explicit immutable Relay and compatible Shared Git
source roots under consumer authority; a template is not publication evidence.
The native manifest's existing Shared floor follows used semantics, not an
inferred cap at the next Shared major. Deliberate updates assess applicability,
exceptions, interfaces and local bindings; unknown future versions are not
promised compatible.

Resolve in disposable staging when generated boot/client changes need review:

```sh
vibe --json install --no-default-registry --assume-yes
vibe --offline --json skill list
vibe --offline --json skill install --skill codex-relay --agent codex --scope project --dry-run
vibe --offline --json skill install --skill codex-relay --agent codex --scope project --yes
```

Review manifest, lock, complete selected slots, routing and projected Skill
together. Acquisition does not project the Skill; explicit `skill install` does.
Use one projection owner per folder. Native receipts preserve ownership; remove
the old owned form before switching native/standalone writers over one folder.
Missing/ambiguous/drifted protocol state requires restoration of reviewed consumer
state, not another snapshot, runtime resolution or a `latest` lookup.

Native removal preserves unowned additions:

```sh
vibe --offline --json skill uninstall --skill codex-relay --agent codex --scope project --yes
```

Rollback restores source, lock, slots, routing and Skill together. Committed
slots permit offline reprojection in a clean clone; cold offline acquisition
without a slot/cache is not promised. Do not use `vibe package` for consumer
reconciliation where auto-projection can overwrite edited managed Skill bytes.
A check/install exit code alone does not establish complete integrity or
actual client traversal.

## Discovery and runtime migration

Codex discovers repository `.agents/skills` through the Git root. Invoke
`$codex-relay` or use relevant metadata discovery, then read the required local
references. Discovery and structural checks do not prove model compliance,
Desktop availability, installed access or substantive independent acceptance.

Runtime Apply is a separate authorized operation using accepted product source
and consumer configuration. Settle unresolved historical work, coordinate role/
workflow/ACL migration, preserve both App credentials and shared services, and
qualify the surviving CLI, App Servers, Broker, runners and paired refresh.
Guidance installation alone performs none of those effects.
