# Task #367 increment B: Native distribution evidence

Authority: [Task #367](https://github.com/jresearchsoftware/codex-relay/issues/367),
28 December 2026 owner direction and [#301](https://github.com/jresearchsoftware/codex-relay/issues/301).
Accepted execution/review guidance is frozen at
`aab3981e762ee5188041f4cc836076df5c1ed5cb`; candidate rules are proposals.
The PR identifies the exact reviewed candidate and current validation frontier.
The [29 December owner continuation](https://github.com/jresearchsoftware/codex-relay/issues/367#issuecomment-8179883982)
accepts Python 3.11+, records completed deliberation and authorizes final
independent assessment and APPROVE if warranted. The comment is qualification
and authority evidence, not independent PR approval or consumer rollout.
The current Issue, updated on 29 December at 08:46:27 UTC, explicitly authorizes
guarded PM integration and the
standard automatic Shared Publisher publication of Relay 13.0.0 after successful
main CI. This Developer continuation retains its narrower source/PR handoff
scope and executes none of those later actions.

## Distribution and allocation

13.0.0 is MAJOR from frozen 12.1.0: one VibeVM-only portable Native Skill and
six thin model-neutral Codex roles replace new standalone delivery and Relay
ChatGPT Projects bootstrap. Historical standalone bytes and all pre-13 immutable
registry packages remain unchanged. The package no longer embeds Controller
schemas or a competing Shared snapshot. Original assignments keep frozen source.

The single semantic owner is `packages/codex-relay/skill`. Local role wrappers
and `docs/codex/native-workflow.md` retain Relay defaults, FPF, validation,
trusted publication, App/target mechanics and explicit PM merge/closure authority.
Consumers keep their own AGENTS, language, validation, profiles, additional roles,
protected operations and integration choices. For example, an owner-only-merge
consumer still needs owner merge after Reviewer approval. Installing roles or
obtaining Broker access does not change that result.

FPF applicability was assessed under the accepted project guide. Direct comparison
of the owner goal, native provider interface and responsibility boundary settled
this bounded choice: reuse native package/Skill ownership and fill only its
observed role-projection gap. A further method lookup would not change the choice
or proof required. A separate Architect consultation concurred; its advice grants
no authority or independent acceptance.

## Pinned tool and observed gap

`scripts/download-vibevm.py` acquired VibeVM **1.0.12**, source
`98a9716d93ec9a9f3ea07084c0f9a370df38466e`, Linux x86_64 musl SHA-256
`6be1555e2b526167d94d9ae9527bc6d2b638089cf24c89b441dd3f741bb1b097`.
The executable reported `vibe 1.0.12`.

Its supported `skill install` projects Codex Skills to `.agents/skills`.
Pinned source `crates/vibe-core/src/manifest/package/skill.rs` declares the
closed Skill fields; `crates/vibe-agent-projection/src/agents/ambient_paths.rs`
owns the Codex Skill destination. No native `.codex/agents` projection interface
exists in that source. The bundled `scripts/roles.py` is the supported Relay
projection from the same consumer-locked package, with no alternate resolver.
It checks selected lock/slot/provenance, handles six exact paths and an ownership
receipt, plans by default and preflights conflicts before writes.

Operational cost: Python **3.11+**, standard library only, and the explicit role
projection command after native Skill installation. No Relay development checkout,
Node, credential Broker or admin privilege is required by this package. This
choice and its cost were accepted by the owner on 29 December in the linked
continuation; that acceptance changes no consumer-owned toolchain or settings.

## Structural and lifecycle evidence

`python3 scripts/test-relay-guidance.py` passed nine focused tests covering plan,
repeat, update, rollback, removal, exact #366 migration, edited/unowned/owned
conflicts, invalid ownership paths, source/slot mismatch, symlink rejection and
preservation of consumer AGENTS/config/additional roles. These are structural
and behavior tests, not Codex role discovery.

`python3 scripts/qualify-relay-guidance-vpm.py --vibe <pinned-binary>` exercised
31 cases in an isolated clean non-Relay project using VibeVM's supported local
registry resolution, native install/Skill projection, repeat, deliberate update,
rollback, removal, missing-role diagnosis, owned-edit refusal and exact #366
migration. Expected refusals returned nonzero and preserved bytes. The fixture
contained no Relay development guides, inherited no consumer credentials and
kept its original policy, model setting and extra role. Synthetic 13.1.0 existed
only in that fixture to exercise native update/rollback; it is no release.

The #366 coordinator/developer migration recognizes accepted source
`0e89c784cc31930c3117ea37d7bb6965c5dd5252`, SHA-256 respectively
`49a17333d0006b31e9f867910e8f22ded5573165d99987142c8ec00d4b3851d2`
and `ae1e295aa428b63c78f1b9b78ccc691376b9b06bf30f88b80e2f2078274f86db`.
Modified copies and additional roles are preserved. Relay's own exact six-role
migration recognizes its independently accepted baseline bytes separately.

Relay self-adoption used native VibeVM resolution/projection of the same 13.0.0
export, with unchanged selected Shared 12.5.2 and Landscape 1.1.0 dependencies.
The six projected role files match that package. The portable Skill seed is
verified against actual native output before source-controlled ready-file capture;
absolute native activation state stays ignored. The deliberately retained inactive
Shared 7.0.1 evidence slot was restored after native pruning. No frozen registry
or historical standalone release was rewritten.

## Source-time Publisher proof

The first exact-head CI at `dc012ed9ce5647f1239570fb0be1f0f5ac64d55a`
reported `DEPENDENCY_CLOSURE_UNQUALIFIED` in Guidance publisher readiness.
The correction retains VibeVM-generated frozen Shared 12.5.2 lock/slots under
the package **source root** for Publisher qualification. Its existing explicit
public inventory excludes those source-time files. The public export, local
self-registry, installed slot and projected Skill remain the same thin package;
no Shared snapshot is shipped as a fallback authority. The native source-time
closure was generated with the pinned tool, not hand-authored hash metadata.

The first Candidate check also exposed three tests tied to superseded local
guide paths/anchors. They now verify portable role entrypoints, local overlays,
original startup precedence and the frozen Controller compatibility route.

## Runtime qualification and retained limits

During the 28 December implementation, the supported session tools exposed
roles for this Relay project but provided no
fixture-root launch/role-discovery/role-verification operation. Collaboration
spawn had no cwd/Project Root argument; available App observation tools could
not create that clean fixture session. No separate CLI worker or private RPC
was substituted. The original structural evidence did not establish runtime
discovery; the attributable PM exercise below now supplies the required bounded
observation.

The installed CLI reports `codex-cli 0.180.0`. A bounded source inspection of
upstream `rust-v0.180.0` (`cc8ab2ea5654c15673ca3095fee461c88429a0c3`)
found no supported offline effective role diagnostic in the inspected entrypoints.
The [role loader](https://github.com/openai/codex/blob/cc8ab2ea5654c15673ca3095fee461c88429a0c3/codex-rs/agent-roles/src/loader.rs#L23-L116)
is distinct from static schema generation. The [debug prompt entrypoint](https://github.com/openai/codex/blob/cc8ab2ea5654c15673ca3095fee461c88429a0c3/codex-rs/core/src/prompt_debug.rs#L35-L85)
reads auth/config and starts a thread, so it was not run as an alleged pure
inspection. No alternative worker, server or private RPC was launched.

### PM exercise on 29 December 2026

The owner account `foal` (GitHub user ID `458209`) published the
[primary PM qualification and continuation](https://github.com/jresearchsoftware/codex-relay/issues/367#issuecomment-8179883982)
at 08:45:41 UTC. It identifies PR #413 head
`6091cee9e78d777314db74c1d247e84a19942c30` and a fresh Native Standard managed
worktree in a separate non-Relay consumer at clean Git revision
`9629cde12958be3033c147920fae28c3e0692a5e`.

| Observation | Attributable result |
| --- | --- |
| Toolchain | VibeVM 1.0.12, Relay 13.0.0, Python 3.11.2. |
| Exact candidate material | All 17 installed files and 16 source hashes matched the selected candidate fixture. The portable package remains `sha256:6d6619ed5125014834aac4d08dda5b2fc23e059a23f0269a4e0157c77ccf94a7`. |
| Effective discovery | Native `spawn_agent` offered architect, bigboss, coordinator, developer, project_manager and reviewer before changes. This is runtime evidence beyond TOML presence. |
| Bounded Developer | One custom Developer returned `count_nonblank(lines)` using `sum(1 for line in lines if line.strip())`; 6/6 examples passed. |
| Independent Reviewer | A fresh custom Reviewer independently exercised the exact returned artifact; 14/14 cases passed, including Unicode and generators. |
| Return and PM handoff | PM verified both attributable returns and the Coordinator handoff. The consumer worktree remained clean; the fixture is retained for reuse. |
| Profiles | Coordinator App metadata and Developer request were `gpt-6.1-sol / xhigh`. Actual child model/effort telemetry was unavailable; Reviewer used inherited defaults. |

This exercise supplies the previously missing bounded clean-consumer discovery,
delegation/return, independent Reviewer capability and PM-handoff proof. It does
not establish that every role performed a full assignment: architect, bigboss,
project_manager and coordinator were discovery-only observations. Windows was
outside the exercise, and actual child profile remains `UNAVAILABLE`.
Independent exact-head PR acceptance remains the assigned Reviewer's duty.

The continuation changes documentation/evidence only. The 22-file public package,
17-file projected Skill, six role definitions and frozen release history retain
their exact reviewed bytes, so the matching lifecycle and PM runtime evidence
are reused. The earlier implementation's disposable fixture can also be retained
with `--keep-fixture <new-absolute-directory>`; its private path/Git binding is
navigation, not a second authority or a substitute for the PM observation.

## Compatibility with the refreshed main

On 29 December, refreshed `main` was
`c7460990234cd046b95fe33218a1c0fcc4d83c17`. Issue #411 is the closed Broker/refresh
Task integrated through PR #412 at that commit; #409 was integrated through
PR #410 at `c46c9484d2e9f16b39e69705ab1e5b86f887144c`.
The original accepted guidance freeze remains
`aab3981e762ee5188041f4cc836076df5c1ed5cb`.

A three-way merge preview against that main has no conflicts. The only paths
changed by both increments are `docs/architecture.md` and
`docs/codex/native-workflow.md`. The rendered result retains main's independent
Broker/Project Root refresh guidance and the local notification binding to
Dispatcher 1.1.0. The portable Native Skill uses the public Writer/Reviewer
interface and consumer-local operational bindings; it imports no Controller
App-auth module or refresh workflow. Main's product/runtime changes are not
absorbed into this branch or reimplemented by increment B. A disposable
extraction of that preview passed the candidate link/credential scanner, root
structural self-adoption verifier and nine package/role lifecycle tests; it
started no Codex worker or runtime session.

## Automatic publication effect of a future merge

The existing `.github/workflows/publish-guidance.yml` listens for successful
`Public CI` from a push to `main` and invokes Shared Publisher with `mode: publish`,
the exact accepted source and `vibe-publisher.json`. That binding selects
`org.jresearch.ai/codex-relay` and the external
`jrs-vibevm/org.jresearch.ai.codex-relay` distribution. Therefore a future
integrated main push can automatically publish the prepared 13.0.0 package after
its source/CI/immutability checks; Ready and PR checks themselves do not trigger
that main-publication route. The current Issue explicitly includes that standard
automatic publication in
the owner's PM continuation authority, while actual publication still needs
independent post-integration readback. The installed routing projection retains
its existing Project Root refresh effect; #411's new dedicated template is not
itself an already-published consumer projection. PM must account for those
actual effects. On 29 December PM also verified that this workflow is active
and an anonymous read-only destination ref lookup found no `v13.0.0` tag at that
observation. This is eligibility evidence, not a reservation or publication
result. This Developer continuation does not merge, invoke publication, modify
a consumer or perform Apply.

## Boundaries and remaining obligations

No merge, Issue closure, release publication, Apply, consumer rollout or external
repository mutation is performed by this Developer continuation. The owner has
separately authorized PM's guarded integration and standard automatic Relay
13.0.0 publication, while other external changes, separate releases, production
Apply and rollout remain outside that authority. Controller/Rust retirement,
deployment redesign and Apply remain outside B.
The Broker/refresh stage-C source result is already integrated through #412;
its deployment/adoption is separate. This is compatibility evidence, not new
B implementation scope.
The integrated Dispatcher update remains independent; notifications use its
separately selected Skill/client and local permission, with no runtime copied here.

Small Improvements discovery found #330 and #314. Their accepted source routing
already exists. The new PM exercise tests portable role execution, not their
separate substantive FPF applicability/source-access criteria. Those Issues
retain their own remaining verification and closure authority; this continuation
does not change unrelated policy or close them.
