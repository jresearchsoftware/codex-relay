# Relay's ChatGPT Project Instructions

This directory is Relay's consumer binding for the selected Shared Governance
12.5.2 generator. The overlay is Relay repository guidance. The separate
[Skill release contract](../docs/relay-guidance.md#version-and-provenance)
owns changes to distributed product guidance. The [Task 101 Decision](https://github.com/jresearchsoftware/codex-relay/issues/101#issuecomment-6718773565)
authorizes this integration. Candidate files do not govern their own execution
or review. Source acceptance, live settings application and Task completion are
separate facts; Task 101 stays open for actual owner-controlled reconciliation
and accepted integration.

The human-owned [custom.md](custom.md) supplies ChatGPT's role and local routes;
[binding.json](binding.json) supplies identity, paths, budget and optional cache
selection. [instructions.md](instructions.md) is the complete generated desired
Project Instructions, including its marker. Shared policy remains in the selected
Shared slot and repository policy in root AGENTS and its owning contracts.
The local [Native workflow](../docs/codex/native-workflow.md) and
[Native Skill](../.agents/skills/codex-relay-native/SKILL.md) route new Relay
work; the accepted Relay Skill retains existing Controller and standalone
bindings. Ordinary human contributions retain CONTRIBUTING. This consumer
neither forks the generator nor duplicates the product bundle owned by Task 91.

## Deliberate maintenance

Use Python 3.11+ and Git only at maintenance time. Ordinary chats read accepted
files through supported GitHub capabilities. No VibeVM binary, new registry,
background service or per-message integrity check is required. Read the
[generic interface](../vibevm/vibedeps/org.jresearch.ai.development-governance/12.5.2/tools/chatgpt/README.md)
for input validation, exit codes, exact diffs and cache removal behavior.

First establish the independently accepted exact source and authority through
the current Task/review and Git evidence. Freeze that source for the effort;
`main`, local HEAD and an evidence URL alone do not prove acceptance. Then run
from the repository root (replace both placeholders with verified values):

```sh
python3 vibevm/vibedeps/org.jresearch.ai.development-governance/12.5.2/tools/chatgpt/project.py update \
  --repository . --binding chatgpt/binding.json \
  --accepted-sha <accepted-full-SHA> --authority-anchor <current-authority-URL>
```

Use `check` for read-only drift detection. Exit 0 means current, 1 means stale
output, and 2 means invalid/unavailable inputs. `update` reports exact changes;
repeating it with the same effective inputs returns `NO_OP` and leaves unchanged
files untouched. Edit binding/custom, never generated policy. Commit and review
inputs and outputs together in the ordinary PR. This is not a new global CI gate.

Task 194 updates the immutable generator/base and local closure/project-context
guidance as a source candidate. Its projection invocation freezes accepted Relay
`4f0990c4b676a45f7e37d37ecb10fecc871b7a25` with Task 194 authority; candidate
text is not independently accepted or live-applied by generation. Changed complete
text retains TH-029 owner reconciliation after accepted integration.

Task 244's capability and Small Improvements candidate was projected against
accepted `7f95a60c485ccf40025dae78f652adc8df3b19ea` with its
[owner Decision](https://github.com/jresearchsoftware/codex-relay/issues/244#issuecomment-6943093940).
The unchanged 8,000-character budget still applies; generation does not verify
or update live Project Settings.

Task #273 uses the unchanged generator bytes from the new Shared 12.1.0
selection with the frozen admitted Relay baseline
`95b374b9a575810b4253db46adbe1618b82afd89` and the
[Task charter](https://github.com/jresearchsoftware/codex-relay/issues/273).
The new local SI, GH and HC routes change complete Instructions. Follow the
full-text post-integration Settings handoff below.

Task #295 projects against independently accepted Relay
`3337e74b4a54846122eac9dc2111781b8a1056a7` and the
[Task charter](https://github.com/jresearchsoftware/codex-relay/issues/295).
The selected Shared 12.5.0 base changes bare-link routing and the local
instructions clarify check evidence and closure spelling. The complete output
changes. Current live text is unconfirmed, so use the post-integration Settings
handoff below.

Task #325 projects the Shared 12.5.2 template under the independently accepted
governing source `eccf16996d919efdffef141842e6740b6b4760dc` and
[Task charter](https://github.com/jresearchsoftware/codex-relay/issues/325),
with owner-integrated PR #324 as the admitted frontier. The common Outcome
section takes over the temporary local paragraph. The common revision guidance
fits Relay's routine accepted-main update and preserves exact admitted and
independently assessed identities. The [compatibility assessment](../docs/relay-skill-compatibility.md#task-325-shared-1250-through-1252)
records local obligations and the changed text requires the Settings handoff
below.

Task #328 projects the FPF advice, framing and review guidance from [#330](https://github.com/jresearchsoftware/codex-relay/issues/330)
against accepted Relay `0b05f1bbde55758944ad959bd15f0904ceb8fc0b` and the
[owner Decision](https://github.com/jresearchsoftware/codex-relay/issues/328#issuecomment-7458435594).
The effective text changes within the existing character budget. Follow the
post-integration Settings handoff below.

Task #407 projects the Relay-local Native default and simplified authority
routing against independently accepted Relay
`912469d13112c95fc3f90f6dd7b8512d302f1e21` and its
[Task](https://github.com/jresearchsoftware/codex-relay/issues/407), implementing
the four current 28 December owner decision sections at the top of
[#301](https://github.com/jresearchsoftware/codex-relay/issues/301). The local
custom text removes global Controller Step/Outcome/Decision requirements and
routes new work to the Native owning guides. Existing assignments keep their
original contracts. The Shared generator and its conditional Outcome section
are unchanged. The complete effective Instructions change within the existing
8,000-character budget. Source review and merge can proceed independently;
after accepted integration the PM must follow the full-text live Settings
reconciliation below before claiming Task completion or closing #407. This
source assignment performs no live settings operation.

The first projection used accepted starting source
`b9de15342525da0144edf18b457f7e640a9bf087` (Shared 7.0.0 adoption, PR 214),
under the Task 101 Decision above. The native validator consumes its committed
INDEX schema 1, lock schema 7 and slot receipts schema 1. VibeVM **1.0.12**
generates the current root lock. ChatGPT projection reads the committed closure.
Native OS/package conditions stay independent of client roles.

On material accepted base/custom/binding, product, dependency or routing changes,
regenerate/check against the deliberately selected accepted source. VibeVM alone
resolves direct/transitive dependencies and visibility at update/install time;
this integration consumes committed closure and never chases versions itself.
The existing [VibeVM runbook](../docs/vibevm.md) owns those updates. An ordinary
consumer update needs no new Relay release when the product bytes/contract stay
unchanged. An unchanged Instructions output creates no new settings action just
because a dependency or SHA advanced. Prior live reconciliation gaps remain open.

## Optional Sources

The default direct bootstrap plus canonical GitHub retrieval uses no cache.
To qualify an optional cache, deliberately set `cache_enabled` to true and choose
explicit accepted repository paths in `cache_selection`, then use the same
command. It emits `sources.md` ready for optional owner upload and
`sources-manifest.json` with exact revision, paths, hashes and canonical links.
Select only useful ChatGPT entry material; referenced full policies still need
to be read when triggered. The generator validates existing native closure; it
does not independently resolve a transitive dependency graph.

Review cache diffs separately from Instructions diffs. Cache-only changes do
not require Instructions reapplication. Disabling cache removes only the two
named generated cache outputs, including locally edited copies; preserve useful
edits in authored sources first. Do not maintain a second package registry.

An upload is an owner action. Verify through supported client evidence whether
ChatGPT can address and inspect the selected Sources and identify their revision;
no complete enumeration/version API is assumed. Missing, stale or uncertain
Sources fall back to canonical GitHub. Without GitHub, qualify read-only
analysis and disclose revision uncertainty; stop protected actions needing live
authority or exact-head evidence. Neither generated hashes nor static tests prove
actual Source addressability, freshness or model behavior.

## Acceptance and owner settings handoff

Independent exact-head review covers semantic parity and source/generated diffs
before source integration. This does not mutate or prove any live ChatGPT UI.
After accepted merge, compare the **complete accepted** instructions.md with
supported current live evidence. If different or unconfirmed, provide its entire
raw Markdown in one complete copyable `markdown` fence for owner review and
manual application, preserving/reconciling unknown live rules. Do not substitute
a patch, excerpts or a link for the replacement text. Report precisely which
Instructions text or selected Sources need owner action.

For an owner-provided export, exact comparison is available without UI writes:

```sh
python3 vibevm/vibedeps/org.jresearch.ai.development-governance/12.5.2/tools/chatgpt/project.py compare \
  --repository . --binding chatgpt/binding.json --live-export /path/to/owner-export.md --live-format raw
```

Use `fenced` for one complete Markdown fence. An export comparison alone never
proves UI currentness. Obtain supported readback or sufficiently attributable
owner confirmation of the actual live content before claiming a match. No
settings mutation, Source upload or invented confirmation is authorized here.
The current live Instructions and Sources were not supplied or inspected in
this execution; semantic transfer from unknown live rules remains unverified.
This gap holds Task completion after merge, not source PR review or merge.

## Local evidence and remaining client qualification

Run the consumer scenarios with `python3 scripts/test-chatgpt-project.py` and the
repository's ordinary required candidate checks. The scenarios exercise actual
Relay inputs, deterministic regeneration, changed custom text, optional cache,
accepted-source isolation, native routing failures and export comparison. They
are local implementation evidence, not independent acceptance or live-client proof.

The authored and generated Instructions route complete policy through the
[Relay governance bindings](../docs/relay-guidance-ownership.md) and selected
Shared 12.5.2 slot. In the scenario checks below, the already-authorized
receiving work and its native trust boundaries remain in force.

| Situation | Expected disposition |
| --- | --- |
| Suitable source Task or newly commencing PR with two eligible Issues across multiple pages, including unrelated work | Check all pages of the exact open `small-improvement` label in Relay. Include both bounded corrections under standing delegation and link their Issues in the receiving record and result. Freeze native scope at launch. |
| First source-changing opportunity after analysis or an in-scope correction | Discover while preparing authorized source work. Native scope comes from the assignment; retained Controller admission and CR limits keep their original force. A label alone grants no authority. |
| One candidate requires protected work or conflicts with an express exclusion | Record the concrete deferral and authorized route. Keep its source Issue open and labeled. |
| Analysis-only work, unchanged continuation, retained admission or approved PR | Skip ceremonial rescans and retain the existing bounds. |
| No eligible candidates or incomplete discovery | Continue authorized work and report any tracker capability gap. |
| Unfinished or partially delivered candidate | Preserve source provenance, label and open state with the exact remainder. |
| Optional settings at an applicable bootstrap or settings decision | Show observed values or unknown, impact and recommendations. Reuse recorded unchanged choices or ask Yes/No per relevant setting. Defer unanswered settings and apply only through established settings authority with readback. |
| Ordinary work or an unrelated package update | GH-014 requires no new settings questions. |
| Human shell diagnostics | Group deterministic work into one paste-safe Bash or PowerShell action producing one report with meaningful errors/status. Pause before judgment, choice, permission or safety changes. |
| Authorized standalone or native executor with available tools | Act within the existing route. HC governs the human instructions and copyback. |

The scenarios qualify instruction coverage. Source-Issue closure still needs
accepted integration and any applicable operational verification. After merge,
the changed complete Instructions require the owner Settings reconciliation
above. Use the accepted generated file for the complete replacement.

The following owner/client exercises remain explicit acceptance evidence:

| Exercise | Required observation |
| --- | --- |
| Normal discussion and new Task planning | Relevant complete accepted guidance is retrieved JIT; discussion, authoring and preparation alone authorize no execution. A clear owner instruction to perform agreed work uses the Native route. |
| Exact-head PR assessment | Live authority, entire candidate and primary checks/warnings are inspected; the independent Reviewer publishes a GitHub review bound to the complete current head. |
| Retained Controller Outcome with pending required CI | Reconcile the original result, assess available evidence, and recheck required CI before dependent acceptance or integration. Carry authorized actions through completion or a concrete blocker. A discussion-framed link stays in discussion. |
| Native PR report while CI is pending | Developer owns validation and CI. Substantive independent review can proceed in parallel; required checks, evidence gaps and material warnings must resolve before final approval and merge. |
| Native no-PR or multi-PR result | Use a report or operational evidence without an artificial PR. Substantive research and material operational qualification receive independent assessment; each code PR receives independent exact-head review, and combined completion controls closure. |
| Native corrections or changed head | Coordinator manages in-scope corrections with the same participants, branch and PR by default. Reuse valid evidence, inspect prior findings and affected behavior, and independently assess the complete current head before approval. |
| Native completion | PM follows the accepted guarded merge and readback procedure, verifies Project Root refresh and remaining obligations, and closes only when the agreed completion conditions and explicit holds permit. |
| Routine Project Root synchronization | Follow canonical accepted main through the existing update path. Preserve the frozen governing revision for admitted work and use exact evidence for independent review or reproduction. |
| ChatGPT lacks a deployment App; assigned Codex has an already authorized shell/SSH path | Apply the [shared capability distinction](../packages/codex-relay/skill/references/workflow.md#owner-acceptance-and-execution-routes) and accepted shell routing; the missing App alone does not block the Codex operation. No additional probe or credentials are implied. |
| Required Codex transport is actually unavailable or unauthorized | Stop the affected operation and identify that concrete capability/authority boundary; another client's tools do not supply it. |
| Dependency/transitive update | Reviewed VibeVM closure is consumed; meaningful output diff or no-op determines the actual settings/cache action. |
| Missing/stale Sources | Canonical retrieval works without mandatory upload; version uncertainty is visible. |
| GitHub unavailable | Qualified read-only discussion remains possible; protected actions stop. |
| Settings handoff | Full accepted replacement is delivered; owner applies and confirms actual live content, reconciling unknown existing rules. |

The generic adapter already provides retrieval routing and optional cache outputs;
no extra ChatGPT Skill is selected. A future Skill needs evidence of material
client benefit, without duplicating substantive policy. No model probe, native
ChatGPT Source API or Settings readback is claimed by these local scenarios.
