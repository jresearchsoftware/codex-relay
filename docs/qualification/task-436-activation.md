# Privileged activation: actual CLI protocol evidence

This bounded observation supports [Relay #436](https://github.com/jresearchsoftware/codex-relay/issues/436)
and [PR #437](https://github.com/jresearchsoftware/codex-relay/pull/437).
The failing source and accepted execution guidance are
`81e6ee228a86603f86f05d199592f1c7b8faf22b`. The exercised corrected product is
`6cdc38993e29d6ecf29cb92bf48146e43fb6fbc5`.
Its complete `deploy` tree is `4439993c24f570d02dc87694a3906233db867e4a`;
the subsequent evidence-only commits retain those exact runtime and test bytes.
[Deployment #77](https://github.com/jresearchsoftware/codex-relay-deployment/issues/77)
supplied read-only dependency evidence. No production recovery was attempted.

A task-local driver extracted exact Git snapshots and installed the pinned
official CLI into fresh private scratch. Bubblewrap supplied a private PID
namespace, `/tmp` and read-only synthetic `/etc`, with no managed Codex
requirements or existing user configuration. A real Unix App Server listener and
the unmodified production `native_maintenance.verify_target` executed under an
ordinary UID. There were no model requests, GitHub/Broker credentials or external
configuration changes.

The invocation completed with exit 0. The [sanitized result](task-436-live-proof.json)
records exact product/runtime/driver identities, live protocol, negative checks,
warning inspection and cleanup. The executed task-local driver's SHA256 is
`9405099949317f1b9613bd7b74c5b17ae7ce3dd670ab2fb35be83b00d290e49e`;
its private scratch copy is retained outside the source candidate. It is not a
new product entrypoint or permanent validation prerequisite.

| Observation | Actual result |
| --- | --- |
| Official distribution | `codex-cli 0.180.0`; SHA256 `046cfe6da4cb02263537141873d63f8a7b457062aabc4a47d99a08c37ccec51b` |
| Fresh owner endpoint | `configRequirements/read.requirements = null`; `default_permissions` absent |
| Baseline actual activation verifier | Refuses with `NATIVE_OPERATION_PAIRED_APP_SERVER_UNPROVEN` |
| Baseline actual RPC probe | Refuses with `APP_SERVER_PROFILE_MISMATCH;expected=:danger-full-access;observed=unknown` |
| Corrected actual Privileged verifier | Confirms configured home using explicit `sandboxPolicy: {type: "dangerFullAccess"}` |
| Actual explicit command | `/usr/bin/id -u` returns the daemon's ordinary UID, exit 0, empty stderr |
| Corrected Standard verifier | Still refuses the same endpoint without the managed profile |
| Wrong configured home | Actual verifier refuses |
| Wrong expected command UID | Actual RPC probe refuses with `APP_SERVER_IDENTITY_UNPROVEN` |

The daemon was terminated and reaped, and its entire runtime scratch was removed.
Acquisition output and daemon logs contained no warning/error lines. No shared
TEST resources were used, so no shared TEST claim was acquired or released.
PM already checked routine CLI maintenance: latest official stable
`rust-v0.180.0` matched the current pin; this work introduces no CLI bump.

This ordinary-UID observation proves actual upstream command permission behavior
and the activation verifier correction. It does not prove systemd activation,
linked administrative Repair, runner/pool restoration, real organization
permissions or production recovery.

The owner explicitly canceled additional Relay Repair/Recover qualification and
disposable setup, retaining deployment recovery under Deployment's separately
authorized work. The unfinished installed qualification scenario was withdrawn
from this candidate; no temporary workflow, Docker/systemd guest, host service
or host configuration was created or changed. No Apply, Repair or Recover was
executed. Canceled additional qualification is not an acceptance prerequisite
for this source fix. Normal regression checks, ordinary exact-head CI and
independent source review retain their existing responsibilities.
