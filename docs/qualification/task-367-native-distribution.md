# Task #367 increment B: Native distribution evidence

Authority: [Task #367](https://github.com/jresearchsoftware/codex-relay/issues/367),
28 December 2026 owner direction and [#301](https://github.com/jresearchsoftware/codex-relay/issues/301).
Accepted execution/review guidance is frozen at
`aab3981e762ee5188041f4cc836076df5c1ed5cb`; candidate rules are proposals.
The PR identifies the exact reviewed candidate and current validation frontier.
Deliberative assessment returns to the owner before APPROVE. This record supplies
implementation evidence, not independent acceptance or completed live adoption.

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
choice and its cost are inputs to Deliberative assessment.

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

## Runtime evidence still missing

The supported session tools expose roles for this Relay project but provide no
fixture-root launch/role-discovery/role-verification operation. Collaboration
spawn has no cwd/Project Root argument. Available App observation tools cannot
create the required clean fixture session. No separate CLI worker or private RPC
was used as a substitute. TOML presence, status and this session's role list do
not establish fresh fixture discovery.

Therefore actual six-role discovery, bounded candidate Developer delegation and
attributable return, independent Reviewer capability and PM handoff **in the
clean non-Relay fixture remain unverified**. The requested profile is
`gpt-6.1-sol / xhigh`; child actual model/effort telemetry is unavailable.
Coordinator's supported native App metadata separately reported that requested
profile. That observation does not qualify candidate fixture behavior.

The responsible next actor needs a supported fresh-session launch/readback in
the intended trusted non-Relay project and an actual bounded team exercise.
Until required evidence is supplied or the owner explicitly dispositions it,
the implementation handoff remains incomplete/Draft. Source checks cannot waive
that condition. Windows candidate role discovery is likewise unverified.

## Boundaries and remaining obligations

No merge, Issue closure, release publication, Apply, consumer rollout or external
repository mutation was performed or authorized here. Controller/Rust retirement,
Broker/runtime, refresh workflow and deployment separation remain stage C.
Concurrent Dispatcher work is independent; notifications use its separately
selected Skill/client and local permission, with no runtime copied here.

Small Improvements discovery found #330 and #314. Their accepted source routing
already exists; remaining role-behavior qualification depends on the same absent
fresh-session capability. They remain open with their existing owners; this
change neither fabricates that proof nor changes unrelated policy to close them.
