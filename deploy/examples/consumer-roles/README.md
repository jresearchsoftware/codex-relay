# Retained Task #366 role-kit migration evidence

This directory preserves the exact temporary two-role kit and its original
qualification for [Task #366](https://github.com/jresearchsoftware/codex-relay/issues/366),
accepted at `0e89c784cc31930c3117ea37d7bb6965c5dd5252`. It is historical
migration evidence, not the installation route for a new Relay release. Preserve
the two TOML files and original proof below; file presence does not establish
effective role discovery in another checkout or runtime.

New delivery is the **13.0.0** distribution `org.jresearch.ai/codex-relay` through
VibeVM: one portable Native Skill and six model-neutral roles from the same
resolved distribution. Follow the [canonical installation reference](../../../packages/codex-relay/skill/references/installation.md)
and [compatibility/migration order](../../../docs/relay-skill-compatibility.md#upgrade-order-and-recovery).
The selected Skill's role helper offers explicit `--migrate-366` only for these
exact accepted two-role bytes. Modified files refuse mutation and remain intact;
local policy and additional roles stay consumer-owned. Reconcile original
attempts under their frozen authority before migration. Consumer adoption,
runtime Broker, refresh workflow and deployment changes retain separate owners.

## Historical purpose

The original temporary kit addressed a routed App Server Coordinator that could not select the
native `developer` type. The routed Coordinator receives its instructions
from Relay. It requires the native `developer` role. The `coordinator` role
file is for ordinary project conversations that choose to delegate; it does not
change who starts a routed execution. Both roles defer to consumer policy and
the authority in the assignment.

## Historical install and verification procedure

The following procedure records the original kit's use and evidence boundary.
Use the canonical installation reference above for new delivery and migration.

1. Inspect the consumer's existing `.codex/agents/` files and configured roles.
   Add the two example TOMLs under that directory through the consumer's normal
   contribution process. If either role name is already defined, preserve local
   guidance and review any needed additions to that definition. Keep role names
   unique. No project configuration change is needed when Codex already loads
   the trusted checkout's role files.
2. Start a fresh session in a disposable consumer checkout at the exact
   revision containing the files. Verify the App Server backend and version,
   native multi-agent enablement, and trust and effective project configuration
   for that checkout. Check saved Project Root placement and access separately.
   A role file in the saved folder alone cannot establish role loading in the
   admitted checkout.
3. Inspect the effective collaboration spawn tool. Verify it advertises
   `agent_type` with `developer` available, then give that role one bounded,
   read-only assignment using the intended profile and fresh context. Check
   the native child identity, reported model and effort, assignment and return
   in the same Coordinator conversation. Record the Writer delivery separately.
   When `agent_type` is absent, verify that project roles actually loaded.
   When the selector is present but `developer` is unavailable, check the
   effective role name and definition. Preserve the observed diagnostic and
   validate any correction in a new disposable session.

To roll back, revert the installation commit or restore the previous definitions
from version control, then start a fresh session. Leave active attempts bound to
their original source. Managed distribution and migration were assigned to
[Task #367](https://github.com/jresearchsoftware/codex-relay/issues/367), whose
accepted Native VibeVM-only distribution supersedes this temporary delivery procedure.

## Qualification for Task #366

A disposable Linux App Server using official Codex CLI 0.178.0 and a local
deterministic Responses backend compared fresh sessions with the same startup
layout and profile. Each case used a separate Codex home, an admitted checkout
with consumer instructions and no Relay guides, and a distinct absent saved
Project Root. The startup cwd was inside the checkout's `.git/relay-runtime`;
the first turn used the checkout root. Trust was set explicitly for the fixture.

| Checkout case | Effective V2 spawn | Observed result |
| --- | --- | --- |
| Trusted, no files | Model and effort available, no `agent_type` | No native Developer start |
| Trusted, Coordinator only | Selector available, Developer absent | Native refusal `unknown agent_type 'developer'` |
| Trusted, Developer only | Developer selectable | Native child received bounded assignment and returned to Coordinator |
| Trusted, both files | Developer selectable | Same native start and return |
| Untrusted, both files | Model and effort available, no `agent_type` | No native Developer start |

The actual fixture child request used `gpt-6.2-sol / medium` and contained
the bounded assignment and the Developer file's instructions. The Coordinator
received the child's deterministic response through native collaboration. This
exercises the native Codex tool and message transport with scripted inference;
hosted inference, live trust, saved-root access and Writer were outside the
fixture.

The [pinned Codex source](https://github.com/openai/codex/blob/rust-v0.178.0/codex-rs/core/src/tools/spec_plan.rs#L1875-L1896)
exposes V2 `agent_type` only when the loaded role registry is nonempty.
[Deployment's route job](https://github.com/jresearchsoftware/codex-relay-deployment/actions/runs/50846481574/job/156931999590)
records the installed Relay source `93f3e4308b7a82c4352ddf43f9cdf0e8bd90a88c`
and checkout preparation at `8508bd7225abf8cd72ffaeab518c9294b37c32ce`,
which has neither role file. That Relay source pins 0.178.0. The job and
[Writer Outcome](https://github.com/jresearchsoftware/codex-relay-deployment/issues/73#issuecomment-7919120705)
establish App Server report delivery without a Developer. The raw spawn schema,
effective registry and trust, actual daemon binary and saved-root access are
unverified for the original attempt.
