# Codex CLI and Native App Server integration

The selected pinned CLI is **0.180.0**, owned by
`relay_codex_cli_version` in [deployment variables](../../deploy/ansible/group_vars/all.yml).
The same official package serves managed App Server and standalone owner CLI.
A source pin, actual installed version, bounded compatibility observation and
periodic capability review are separate facts.

Controller automatic CLI execution and its dispatcher/worker result contract
are retired. CLI smoke must exercise the surviving owner CLI with its real
binary, account, home and permission boundary. Native App assignments use the
supported App Server/worktree interface; their profile is supplied by the actual
assignment, never inferred from an obsolete admission or mock readiness result.

## Relay development maintenance policy

This owner-approved policy applies to development of Relay itself, not arbitrary
downstream consumer repositories. When implementing a Relay product change that
will require a subsequent owner-controlled Apply after accepted merge, follow
the routine process below, even when Apply is not a Task completion action.
Documentation-only changes do not trigger this maintenance. Implementation,
independent source acceptance and owner-performed Apply remain separate; this
policy grants no deployment authority. No additional maintenance Issue, Step,
label, command or permission request is needed for a compatible bump. Source-controlled development instructions need no Apply,
package release or synthetic PROD job merely to take effect after acceptance.

### Routine technical version maintenance

Once per relevant implementation cycle, compare the exact Codex release shared by
standalone owner CLI and managed App Server
with the official upstream stable release in
[OpenAI Codex releases](https://github.com/openai/codex/releases). Freeze the
candidate for that cycle; do not chase newer releases on each commit. Reuse
`relay_codex_cli_version` in
[deployment variables](../../deploy/ansible/group_vars/all.yml) and the existing
[deployment contract](../../deploy/README.md#qualification), version assertions
and compatibility machinery; add no parallel version registry or updater.

Assess compatibility of the integration Relay actually uses: flags and
configuration, defaults affecting supported behavior, JSON events and result
handling, input, exit/failure and lifecycle behavior, and permission/trust
boundaries. Use version-bound official release notes/source and the applicable
existing [qualification](#qualification-and-limits), including official CLI
smoke and affected App Server/permission tests. For the App Server, assess the Unix
control protocol, managed permissions and configuration, thread and turn
history, scoped interruption/reconnect and the foreground systemd launch used
by Seamless Apply. Reuse unchanged evidence. When an upstream change affects
one of these paths, exercise that path on the frozen candidate before changing
the shared pin. Unchanged flag names alone do not
establish compatibility. This bounded assessment preserves the existing
integration; it neither guarantees every possible upstream behavior nor counts
as the complete capability review below.

When a newer stable candidate preserves that integration and passes applicable
compatibility qualification, update the selected dependency and directly required
version references in the same Task and PR. Preserve reproducible exact pinning,
installation integrity and normal independent review of the exact result head.
Any later Apply uses its separately owner-authorized deployment path; do not
self-update an executing worker, autonomously mutate PROD or add an Apply to the
Task solely for maintenance.

If the candidate is incompatible, qualification is unavailable or checking
upstream fails, retain the previously qualified version and disclose the reason.
Continue the main Task unless the existing version itself is a real blocker;
do not weaken qualification or make an optional refresh an unrelated blocker.
Record a concise `old version -> new version` note and compatibility evidence
(or the retained version and reason) in the ordinary PR, without a second
publication or approval ritual. An older capability-review baseline does not
block an otherwise compatible technical bump, and a bump does not advance it.

### Separate periodic capability review

The owner explicitly selects a review and target version through ordinary Task
authority. There is no recurring service/schedule and no required review after
every technical upgrade. Maintain these distinct facts in their existing owners:

| Fact | Current evidence and owner |
| --- | --- |
| Selected/qualified CLI dependency | Exact **0.180.0**, selected by `relay_codex_cli_version` in the deployment variables linked above. The historical integration evidence and qualification limits below describe what was checked. |
| Capabilities reviewed through version X | **Unknown / not yet established.** The accepted integration evidence below establishes bounded compatibility and selected capability decisions, not a complete historical review interval. No evidenced reviewed-through version or review date is established here. |
| Installed-host version | A separate observed fact from the specific host's installation/version evidence; neither source selection nor capability review proves it. |

Recover an initial capability-review boundary only from actual accepted evidence;
a qualified binary version is insufficient. If the boundary cannot be established,
keep it unknown and have the owner select the initial review interval explicitly.
Do not invent a baseline, backdate a review or treat this rules-only change as a
new upstream capability audit.

For a selected review with an evidenced baseline, examine the whole interval
after that baseline through the chosen target: new flags/configuration options,
relevant defaults, events and behavior changes, and native capabilities that
could simplify Relay. Use official release notes and source/docs pinned to the
relevant versions; today's moving documentation does not establish behavior in
every older release. Record concise dispositions for relevant changes here:

1. Not useful/applicable to Relay: briefly record why.
2. Useful and small enough for the assigned review/update scope: implement and
   validate in the same Task/PR.
3. Useful but requiring substantial refactoring, a material architecture, trust
   or behavior decision, or separate scope: create a dedicated GitHub Issue or
   link an existing equivalent Issue, with motivation and the required decision.
   Do not launch or implement that larger change as part of the review.

Once the interval is genuinely covered and decisions/follow-up links are recorded,
update the reviewed-through fact here with target version, review date,
version-bound official source evidence and concise decisions. Reviewed means
assessed, not that every feature is used. Advance the baseline even if no code
changed or larger improvements remain in linked, unimplemented Issues;
follow-up implementation is not a prerequisite to completing the review. Do not
advance it for an unexamined or materially incomplete interval. Retain factual
historical qualification and its limits when updating current facts.

## Qualification and limits

Use the selected official binary and exact candidate source for applicable
CLI/App Server compatibility checks. Separate version/loading/sandbox smoke
from paid model execution and real backend/account access. Exercise Native
Unix socket connection, idle-thread preparation, managed service settings,
permission boundaries, interruption/reconnect and Project Root refresh when
those paths change. Preserve unrelated worktrees and the owner-operated
Privileged daemon. Simulated transport and local UID switches are not evidence
that both actual App Server environments were exercised.

The full current candidate checks are in [CONTRIBUTING](../../CONTRIBUTING.md).
Installed qualification follows the [deployment contract](../../deploy/README.md#qualification).
Retirement of Controller tests does not establish surviving CLI behavior.
Keep required complete inventories, material warning disposition and independent
exact-head review. Source support or a successful smoke grants no PROD Apply,
release, account access or new credential authority.

Historical CLI integration decisions and evidence remain in [the accepted
pre-retirement source](https://github.com/jresearchsoftware/codex-relay/blob/c7460990234cd046b95fe33218a1c0fcc4d83c17/docs/codex/cli-integration.md)
and dated qualification reports. Their old worker/dispatcher interfaces are
historical, not instructions for current operation. Broader capability review
still needs explicit owner selection; a routine version check does not perform it.
