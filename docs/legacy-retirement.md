# Controller and Rust Reviewer retirement

The owner-authorized combined D+E scope in [#301](https://github.com/jresearchsoftware/codex-relay/issues/301)
and [#414](https://github.com/jresearchsoftware/codex-relay/issues/414) removes
Controller execution and routing, ready commands, Step/admission, worker import,
legacy Writer publication, machine authority/CR processing, admitted manual
handoff/Outcome transport and execution recovery endpoints. The Rust Reviewer
MCP, dedicated Cargo build, services, timers, ingress and checks retire with them.
The two GitHub App identities and Native Broker remain separate from those daemons.

This is a breaking source/product change. It neither upgrades a consumer nor
settles an old operation. Never manufacture an admission/readiness result,
replacement execution ledger or successful historical Outcome to cross that
boundary. An open historical PR alone does not establish an active attempt.

## Before withdrawing a shared installation

The deployment owner must identify the exact installed product/configuration
and Broker, active Native assignments, historical attempts and unresolved
installation/publication/recovery operations. Use existing GitHub records and
protected installation evidence under their original authority. Preserve useful
commits and unknown work; reconcile ambiguous mutations before dependent effects.
Freeze new maintenance-sensitive Native work and account for both managed
Standard and separately owner-operated Privileged activity. A Controller drain
never proved those direct Native users idle.

A known unresolved old attempt keeps its exact source, identity, permissions and
completion/publication/recovery contract. Settle it through that frozen source,
or preserve its actual frozen recovery capability and withdrawal boundary. The [accepted pre-retirement tree](https://github.com/jresearchsoftware/codex-relay/tree/c7460990234cd046b95fe33218a1c0fcc4d83c17)
contains its Controller, runtime, Writer and Reviewer contracts. It is historical
recovery material, not permission to start fresh legacy work or overwrite current
installation state. Required protected action remains separately authorized.

The original Reviewer database is a replay/publication-permission store, not an
activity ledger. Historical e75 successful `PUBLISHED` and `AUTHORITY_PUBLISHED`
responses can leave `RESERVED` rows (the exact e75 `multi_repository.rs` tests
279–326 and 343–373 assert this). No blanket row-status upgrade hold is valid.
Original pause and wait-all, ingress/socket closure and daemon stop provide
containment; they do not prove external publication completion. Preserve the
original database and WAL, source/configuration, payloads and receipts for known
uncertain effects. The installer archives original settings and unit bytes under
its protected retired-runtime directory without inventing a replacement ledger.

Coordinate consumer guidance/role migration (#367/#413), Broker adoption and
revocation, workflow projection and exact runner-group/event permissions, then
installation and paired refresh/recovery. Apply source support first when old
workflows still need their recognized ACLs; changing shared permissions early can
strand the old maintenance transport. Preserve other consumers and shared TLS/nginx
resources. Do not revoke a key or delete a shared certificate merely because the
Rust listener is removed. Native uses both existing App credential boundaries.

## Historical qualification baseline

The historical baseline is [Deployment Apply 61.1](https://github.com/jresearchsoftware/codex-relay-deployment/actions/runs/51865491968),
product `e75fe9a1bee20cdac82d573949ad0d89afbb4c42`, with its separate Broker.
That run is historical evidence, not a current host inventory. D+E qualification
must exercise clean install, direct old-to-target upgrade, repeated Apply and
interrupted upgrade/recovery in owned disposable TEST. Identify exact revisions,
identities, interfaces and effects; distinguish simulations from exercised host
operations. An intermediate upgrade is justified only by demonstrated need.

Verify surviving services, paired Project Root refresh and failed-job recovery,
Codex CLI, runner activation/readiness and access boundaries by their actual use.
Compare the remaining test inventory and timing with existing CI without an
invented performance threshold. Broader performance work and runner resizing
belong to F. Source checks cannot substitute for owner-required installed proof.

## Preserved history

Released payloads, Git tags and immutable historical evidence retain their bytes.
Reports in `docs/audits/`, `docs/evidence/`, `docs/qualification/` and dated Task
reports describe their original revision. Their old paths and commands are
historical identifiers; read the pinned source for them rather than reactivating
them against the current tree. New operating instructions live in the current
[Native workflow](codex/native-workflow.md), [deployment contract](../deploy/README.md)
and [Native Broker guide](../deploy/native-github/README.md).

Source integration, consumer migration, old-attempt settlement, workflow/ACL
transition, deployment and live verification are distinct obligations. Keep the
Task reference non-closing while agreed obligations remain. No source PR or
TEST result grants PROD, release, shared access changes or consumer rollout.
