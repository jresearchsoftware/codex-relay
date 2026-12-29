# Task 419: development tool and local Shared adoption

This qualification belongs to [#419](https://github.com/jresearchsoftware/codex-relay/issues/419).
Execution and independent review remain bound to accepted Relay
`ea2e041f6b25cffd7d6ac17ec56da446d85493b1`, separately from candidate instructions.
The requested profile is `gpt-6.1-sol / xhigh / Subagents On`; Developer actual
model/effort telemetry is unavailable. Source work uses the assigned clean
App-managed Standard checkout and the trusted Native Writer client.

## First logical commit: VibeVM 1.0.15 with Shared 12.5.2

The development pin matches [Shared's reviewed pin](https://github.com/jresearchsoftware/shared-governance/blob/b117bae263402b4b62ab676ae96a057b5504dce9/toolchain/vibevm.json).
The public tag resolves to source `399df2babfabc586bfb1070aa972a7d6d78b81a6`;
release `471678890` reports `immutable: false`, so immutable provenance relies
on the reviewed source and digests, not that mutable release record.

| Artifact | Verified SHA-256 |
| --- | --- |
| `DISTRIBUTIONS.json` | `a13c30069579404719b0003cd49df1f31b9bbd3204093e4f0bdff6087577ecac` |
| Linux x86_64 musl bootstrap / manifest `vibe` component | `a58c03fc47609112544f214e77ef69a7af30d44ccf334c5b6146e2de85ce21a8` |

The hash-checked executable reports `vibe 1.0.15`. Manifest source, version,
platform/component identity and release asset IDs agree with the pin. The
historical 1.0.11 publication pin remains unchanged.

Native generation ran with isolated HOME/settings/cache and anonymous sources,
first in a disposable copy and then in the actual Standard worktree. Shared
remained **12.5.2**, Relay **13.0.0**, Landscape flows **1.1.0**. Schema 7,
package hashes, slots, generated boot/agent blocks, all 17 Skill files and six
roles remained identical. Only lock generator, timestamp and the generating
checkout's local registry URL changed. The thin Relay tree remains
`sha256:6d6619ed5125014834aac4d08dda5b2fc23e059a23f0269a4e0157c77ccf94a7`.

The existing native probe passed all **35** cases, including cold acquisition,
repeat generation, offline reads/reinstall, relocation and fresh resolution,
portable seed migration, overlays, corruption, collision refusal and recovery.
The clean non-Relay delivery qualifier passed **31** lifecycle cases, including
all six roles, drift/missing-file refusal, update/rollback, exact #366 migration
and removal. These are file/lifecycle observations; they do not prove a fresh
client's role discovery or model behavior. Existing accepted #367/#414 runtime
evidence retains its original scope.

Two measured tool differences required bounded qualifier updates:

- 1.0.15 intentionally [projects Unix shebang scripts as `0755`](https://github.com/vibevm/vibevm/blob/399df2babfabc586bfb1070aa972a7d6d78b81a6/crates/vibe-agent-projection/src/pkgskill/exec_mode.rs).
  An isolated, hash-checked 1.0.12 comparison leaves `scripts/roles.py`
  nonexecutable and reports `unchanged`; 1.0.15 heals that projected mode and
  reports `updated`, then `unchanged` on repeat. All bytes match. Only that
  known projected script may have the expected executable mode; passive public
  export/registry/slot guards remain strict. Frozen public and committed modes
  are unchanged.
- Native `check` now rejects a missing boot INDEX. It still accepts a missing
  passive protocol file; the existing whole-package verifier rejects that
  corruption. No upstream success is treated as accepted-source verification.

The tool's `unresolved_references` diagnostic lists `.codex/config.toml` and
declarative protocol paths in the unchanged Skill. Those paths are interpreted
through the consumer's selected lock, rather than as sibling Skill files.
Whole-package, lock and actual selected-route checks pass. This diagnostic
adds no fallback and requires no frozen-package rewrite; preserve it in native
reports. Initial qualifier failures on the changed mode/status/INDEX behavior
are superseded by the passing corrected probe and narrow counterexamples.

Dispatcher **1.1.0**, protocol 1, stayed at the accepted package bytes. Native
Python qualification passed project/USER install-repeat, selected helper,
synthetic update/rollback, drift isolation, uninstall and explicit package-path
projection. Real Linux PowerShell **7.6.10** passed both-scope projection and
project-only split proof, with transported verified Linux USER bytes. Its
modeled-native regression suite passed **57** cases, including retained USER
conflict/containment guards and wrong executable-version/USER-tool evidence
rejection. This is Linux PowerShell evidence, not Windows Desktop delivery.

Reproduce the tool-specific checks with the hash-checked development binary and
the accepted Publisher revision named by the Dispatcher qualifier:

```sh
python3 scripts/test-download-vibevm.py
python3 scripts/test-qualify-vibevm.py
python3 scripts/qualify-vibevm.py --vibe /absolute/path/to/verified/vibe
python3 scripts/qualify-relay-guidance-vpm.py --vibe /absolute/path/to/verified/vibe
node --test packages/notification-dispatcher/test/*.test.mjs
python3 scripts/qualify-notification-dispatcher.py --vibe /absolute/path/to/verified/vibe --publisher /absolute/path/to/accepted/publisher
```

## Concurrent work and boundaries

#417/#418 remains separate and unaccepted. Its Dispatcher 1.2.0 candidate and
Windows corrections are not imported. Concrete compatibility intersections are
`scripts/qualify-notification-dispatcher.py`, its PowerShell counterpart and
`packages/notification-dispatcher/test/qualification.test.mjs`: retain the other
change's behavior/version/helper fixtures and this change's pin-derived actual
tool evidence and mismatch checks at integration. Reconcile again against then
accepted source; this report grants no merge authority.

The complete open `small-improvement` scan found #314 and #330. Their remaining
role/client instruction-access qualification is separately governed and needs
installed evidence outside this tooling/local-adoption assignment; preserve
their existing accepted source work and open remainders for that route.

Package impact is **NONE**. No release, live Apply, dispatcher reload, personal
installation, shared TEST/PROD, ACL, merge, closure or other-consumer change is
performed. Standard remains unprivileged. Python validation dependencies are
task-local; no host packages or permissions change.
