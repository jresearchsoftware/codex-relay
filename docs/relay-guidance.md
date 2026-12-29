# Relay guidance source and delivery contract

The authored [Codex Relay Skill](../packages/codex-relay/skill/SKILL.md) owns the
current product manual and conditional references. This document owns assembly,
provenance and version classification. [Native workflow](codex/native-workflow.md)
owns Relay-local roles and work; other consumers retain their own accepted policy.

## Version and provenance

Guidance **13.0.0** is a **MAJOR** candidate from accepted **12.1.0**. Combined
D+E under [#414](https://github.com/jresearchsoftware/codex-relay/issues/414)
removes Controller execution/admission, legacy Writer publication, machine
Task/CR/Outcome transports and Rust Reviewer MCP together. Both Apps and Native
infrastructure survive. Consumer role migration and deployment remain separate;
no candidate #413 guidance is adopted. Earlier frozen packages retain their bytes.

Provenance records actual authored/generated input hashes, delivery form,
selected shared sources and accepted contract context. A product version is
not a publication/installation/acceptance claim. The independently frozen
accepted guidance governing candidate development is distinct from the artifact's
own source provenance. Historical version classifications remain in [accepted
source history](https://github.com/jresearchsoftware/codex-relay/blob/c7460990234cd046b95fe33218a1c0fcc4d83c17/docs/relay-guidance.md)
and immutable release payloads.

## Authoring and qualification

Edit `packages/codex-relay/skill`, then use `scripts/build-relay-guidance.py`
for standalone/native exports and `scripts/prepare-relay-self-adoption.py` for
committed first-party registry/ready state. Do not edit generated materializations.
Review complete payload inventories, license, frontmatter, provenance and local
reference integrity. Retired machine authority schemas are not current product
inputs. Native templates/routing must describe surviving interfaces.

Standalone and native delivery derive from one authored source but have different
protocol routing/provenance. Standalone carries an attributed immutable Shared
snapshot. Native uses the consuming project's reviewed lock/selected slot;
nested publisher closure is frozen evidence, not policy or a fallback. Keep
existing compatible Shared floor semantics distinct from Relay's version bump.

Run the applicable complete checks under [CONTRIBUTING](../CONTRIBUTING.md),
including regeneration, frozen-version integrity and required route probes.
Deterministic checks and Skill discovery do not prove actual model compliance,
Desktop availability, installed access or independent acceptance. Producer work
uses accepted guidance; isolated probes may exercise candidates without adopting
them. Preserve source/installed/consumer boundaries and report gaps.

## Deliberate Shared dependency updates

Review changes to actually used semantics, applicability, exceptions and local
bindings before updating a consuming project's manifest/lock. Exact selected
source and complete slot integrity matter. A Shared major alone neither proves
incompatibility nor authorizes policy adoption. A compatible change outside the
Relay artifact may need only consumer state; changed shipped bytes or Relay
behavior require an appropriately classified new Relay version. Do not mutate
a frozen payload or silently rewrite another consumer's policy.

## Shared Publisher and immutable publication

Package publication follows the existing accepted-source release boundary and
its separately authorized credentials/transport. `(group, name, version)` freezes
from first independent accepted integration; existing tags/payloads are never
force-replaced. Qualify exact accepted source and ensure the new version is not
already published. A repeated existing version is no publication of changed bytes.
A failed publication keeps its real obligation open; do not manufacture a
release receipt or synthetic source commit. Source integration alone publishes
nothing, and this work grants no release or consumer rollout authority.
