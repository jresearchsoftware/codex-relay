# Native concurrency and maintenance transport

Direct Codex App assignments do not occupy one Actions runner each. Their
Coordinator/Developer/Reviewer work uses the Native agent/worktree interfaces
under explicit assignment authority. Preserve separate branches and unrelated
worktrees; coordinate overlapping file ownership and shared TEST use.

General runners carry protected owner lifecycle jobs. Explicitly enabled paired
Project Root refresh uses a [separate refresh-only runner and identity](../deploy/project-root-refresh.md).
Configured General pool capacity, registrations and primary transport
are real installation state. Keep them unchanged by execution retirement;
performance optimization and runner resizing are deferred to increment F.
A single General runner serializes its lifecycle work and supplies no spare
lifecycle transport; source simplification alone does not authorize resizing.
Retain original General refresh access only for unresolved historical operations
under their frozen source before the owner performs the documented ACL transition.

Maintenance must account for active Standard and Privileged Native assignments,
pending input and unresolved operations. Point-in-time Standard idle inspection
neither excludes new work atomically nor proves the separately operated
Privileged daemon idle. Hold new affected work and coordinate its owner.
Preserve the runner carrying an authorized maintenance operation, shared services
and other consumers. Runtime readiness concerns the surviving processes and
actual runner operation, not a replacement admission gate or execution ledger.

The former Controller scheduling/queue/slot contract is preserved in [accepted
pre-retirement history](https://github.com/jresearchsoftware/codex-relay/blob/c7460990234cd046b95fe33218a1c0fcc4d83c17/docs/concurrency-scheduling.md).
Use [withdrawal obligations](legacy-retirement.md) for unresolved old operations,
[deployment](../deploy/README.md) for installed maintenance and
[Native workflow](codex/native-workflow.md) for work coordination.
