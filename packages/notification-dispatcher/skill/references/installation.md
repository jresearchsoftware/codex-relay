# Installation, selection and rollback

Install only after reviewing the selected source/package and under the owner's
authority for that scope. VibeVM **1.0.12** is the qualified development tool.
Use an exact reviewed version and retain the consumer's manifest, lock, slots
and activation state for rollback. There are no package dependencies. The
package uses ordinary VibeVM resolution and Skill projection; no installer,
background process or new registry is required.

## Project

Before public distribution, use the reviewed source export as a local-directory
registry at `REGISTRY/org.jresearch.ai/notification-dispatcher/v1.2.0/`. Obtain
the export from the exact accepted Git source using the existing Shared
Publisher's tree-v1 exporter. Do not copy an ambient personal Skill as an export.
For isolated candidate tests, use a disposable consumer and settings/home.

In a consumer's `vibe.toml`, deliberately add this requirement and local registry
alongside its existing configuration, substituting the actual export registry
path. Preserve unrelated requirements, registries and project overlays.

```toml
[requires.packages]
"org.jresearch.ai/notification-dispatcher" = "=1.2.0"

[[registry]]
name = "reviewed-notification-dispatcher"
url = "file:///ABSOLUTE/REGISTRY"
auth = "none"
```

```sh
vibe --json install --no-default-registry --assume-yes
vibe --offline --json skill list
vibe --offline --json skill install --skill notification-dispatcher --agent codex --scope project --yes
```

The Codex project destination is `.agents/skills/notification-dispatcher/`.
Read `SKILL.md` there explicitly and load only its sibling helper, with the digest
embedded in that selected Skill. Native install/lock/slot evidence identifies the
package bytes; a successful projection alone does not establish client loading.
Public Git/registry acquisition can replace the temporary local registry only
after a separately authorized release is verified. Use the actual immutable
published tag/revision and receipt, never an assumed future URL or moving latest.

## Personal

Use a dedicated ordinary VibeVM consumer directory retaining the reviewed
requirement, registry and lock above. Resolve it with `vibe install`, then:

```sh
vibe --offline --json skill install --skill notification-dispatcher --agent codex --scope user --yes
```

VibeVM chooses the Codex user Skill directory. Version 1.0.12 projects to
`~/.agents/skills/notification-dispatcher/` in the qualified Linux fixture,
whereas the legacy personal pilot used `~/.codex/skills/notification-dispatcher/`.
Read back the actual target and activation receipt. On Windows this command
uses the native OS user profile; VibeVM 1.0.12 has no `skill install` destination
override. Setting HOME/USERPROFILE/CODEX_HOME or Vibe settings locations does not
establish isolation there. `--path` selects the source consumer, not a user
destination. Preview with `--scope user --dry-run` before an authorized install.
This is a user projection of the selected consumer's package;
it does not require adopting personal boot policy or changing any project roles.
Keep that consumer as the owner of the projection for later update/uninstall.
Do not install over the existing unmanaged working personal Skill. A collision
requires preserving it and choosing a genuinely isolated OS profile for evaluation, or an
explicitly authorized migration later. This Task leaves that installation intact.

For split qualification, `-ProofMode split` defaults to previewing both native
scopes and actually installs/repeats only the guarded project scope. A native
USER preview can itself refuse existing locally modified USER files, even when
HOME points at a disposable fixture. Preserve that refusal and installation.
When explicitly selecting qualification independent of live USER state, use
`-ProofMode split -PreviewScope project`: this previews/writes/repeats only the
contained project target and never requests a native USER preview or write.
The report records that narrower boundary and a null USER dry-run path. There
is no automatic fallback after a failed both-scope preview. `-ProofMode both`
still requires the default both-scope preview and containment of both targets;
combining it with project-only preview is rejected before native calls.

Both split variants require the same verified Linux USER projection archive,
complete source/export linkage, file inventory, helper digest and selected
loader checks. Linux separately performs native USER install/repeat in its
isolated test home. Its exact verified
Skill bytes and source/hash provenance are transported unchanged into a Windows
disposable fixture for selected-helper loading alongside the project copy.
This is qualification transport, not an alternative installer. Native Windows
USER writing is not exercised or claimed; normal personal adoption retains the
native command above and its separate owner authority. Project-only preview
also supplies no native Windows USER preview evidence. Neither split variant
establishes live Desktop discovery or callbacks.

## Coexistence and explicit selection

User and project projections occupy separate directories. Do not rely on an
agent's same-name precedence to choose one. Explicitly read the intended full
`SKILL.md` path and verify its version, helper directory and embedded digest at
each selection. The loader in that Skill takes the selected directory; it never
searches HOME or falls back to another copy. Clear `nd.code` and reload when
switching. A mismatched or unavailable helper stops that load.

Automatic name-only selection between different copies is outside this
contract. To make ordinary name discovery deterministic, keep only the chosen
projection visible to the client or use an isolated Codex home/project. Do not
remove a working copy without authorization. Same-name ambiguity is a visible
selection issue, not permission to silently use a different installation.
Neither projection chooses the owner-designated dispatcher thread.
CLI projection/listing does not prove Desktop discovery or precedence; qualify
the actual Windows client and explicitly loaded path separately.

## Update and rollback

Before updating, reconcile any active/unknown sends and outstanding watches with
their original native records. Registrations remain volatile; never introduce a
subscription file. Ordinary wait timeouts, slice-budget yields, idle/no-change
reads and nonmatching intermediate finals never expire or pause an existing
watch. Launch the Skill's complete continuous `pump` cell and hold its returned
running cell with `functions.wait` until it settles. Ordinary `run` slices stay
inside that one executable pump; do not finalize a dispatcher turn while a pump
or observing watch remains. Bind the actual current dispatcher thread/turn and
preserve the incremental history frontier, pending commands, per-item handling
and reply records, and explicit processed-item receipts. Ordinary idle self-reads
are throttled to five seconds; forced entry/delivery checks retain visible
cancel precedence. The frontier advances across completed self-tool history
without discarding pending commands. The model interprets each native item's
exact JSON under the selected Skill, applying only its constrained
subscribe/cancel/snapshot/reject operations. The helper contains no wire parser.
Malformed JSON rejects without mutation, and beginReply/settleReply prevent
duplicate or uncertain LIST resend. Only receipt items after handling them.
The confirmed native wait interruption
also saves state synchronously and immediately exits the running cell, with no
post-interruption read or sleep. The next model cell drains actual native input.
Empty wakes and source changes are not inbox commands. Inactive-only history
rechecks adapt through 1/2/5/10 seconds. Sleep pieces stop at the next inbox
deadline, at most five seconds; mixed native waits cap at 10 seconds and
active-only waits at 120 seconds. These scheduling bounds exclude native read
completion time and invisible provider queues. Ordinary timeout/nonmatch loops
stay inside code. The copyable cells request 600-second yields, with mandatory continued waiting if the
host returns a running cell earlier. This does not lengthen inbox backoff or
guarantee indefinite cell lifetime or an input-delivery SLA. Provider-invisible
queued messages may materialize only at an outer yield; the helper cannot read
an input absent from native history. Elapsed
time or a count of empty returns is not an error. Actual evidence/read errors
and uncertain sends still need their documented reconciliation.
Version 1.2.0 retains 1.1.0 transient wait transport recovery inside that pump,
retaining sender/source/anchor/history identity and discarding affected wait
cursors. Wait retry delays are 5, 10, 20, 40, then at most 60 seconds, with
history/inbox checks about every five seconds during backoff and reset on a
successful wait. Preserve the volatile inbox's recovery state across command
handling; no new WATCH or repeated assignment is needed. Denied/invalid requests,
explicit cancellation, unavailable tools, malformed results, failed reads and
unverifiable history still need their existing error disposition. A lost
volatile state needs manual reconciliation; automatic observation retries do
not replay callback/LIST sends with unknown delivery.
A projection update does not restart the dispatcher or grant
send permission. Choose the new reviewed package version, intentionally update
the consumer's requirement and native lock with `vibe update`, inspect selected
slot/version/content hash, and repeat explicit `skill install` in the same scope.
Confirm the actual projected bytes and reload the helper. Existing protocol-1
clients need no handshake.

For rollback, restore the previous accepted consumer requirement, lock and
complete slots together, then repeat offline `skill install` in the same scope.
Read back version and helper digest. Preserve unrelated files and overlays.
VibeVM refuses unsafe drift/collisions; diagnose the actual output rather than
forcing an overwrite. `vibe skill uninstall --skill notification-dispatcher
--agent codex --scope project --yes` (or `--scope user`) removes only the owned
projection. Keep the corresponding consumer/receipt available. Removing a
package or projection does not roll back an already running conversation: load
the chosen Skill explicitly in that chat under normal owner authority. Do not
replace a live dispatcher as part of a candidate test.

## Relay development opt-in

In an accepted Relay checkout the supported development opt-in selects the
package's own manifest:

```sh
vibe --offline --json skill install --path packages/notification-dispatcher --skill notification-dispatcher --agent codex --scope project --yes
```

Read `packages/notification-dispatcher/.agents/skills/notification-dispatcher/SKILL.md`
explicitly, or read the canonical `packages/notification-dispatcher/skill/SKILL.md`
directly. The former is a projection relative to the selected package, not the
repository root's Skill directory. Do not assume root-wide name discovery.
VibeVM 1.0.12 rejects a `[[skill]]` declaration on a `[project]` manifest without
`[package]`; the Relay root retains its existing graph and boot. This opt-in does
not activate notifications in Native PM/Coordinator roles. Such integration is
separate work. Candidate qualification projects only in disposable copies;
it never activates this candidate in its own implementing/reviewing session.
