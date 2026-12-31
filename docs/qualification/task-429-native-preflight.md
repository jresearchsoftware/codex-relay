# Native Preflight legacy adoption predicates

Refs [#429](https://github.com/jresearchsoftware/codex-relay/issues/429).
Accepted starting source: `c9f82e46b6cd73491cec1e9f6a7eb62066c57419`.
The PR's immutable result head binds this record and the tested executable blobs.

## Focused proof

The normal Standard entrypoint executed:

```sh
python3 scripts/test-deployment.py --case-report focused.json -- \
  deploy/tests/test_native_legacy_preflight.py \
  deploy/tests/test_native_github_lifecycle.py \
  deploy/tests/test_native_preflight.py
```

Result: **84 passed, 19 skipped**. All **17 new protected Preflight scenarios
passed without skips**. Existing skips were four root directory-ownership
guards, three root/private-mount/Node public-client scenarios, and twelve
protected package/cache/credential cases. These skips supply no installed or
full-disposable proof.

Execution used Linux, ordinary UID, Python 3.11.2, pytest 8.3.5, PyYAML 6.0.2,
Jinja2 3.1.6 and Ansible Core 2.17.14. Python dependencies were installed into
task-local temporary storage because the Standard environment had no pytest,
pip or ensurepip. No host package, account, service or permission changed.

| Tested executable | SHA-256 |
| --- | --- |
| `deploy/native_github_lifecycle.py` | `b4bfd5cfd557fe79ac66c4b9cc33aa82e3b10c6137976e3ef3444867c90a7c0c` |
| `deploy/tests/test_native_legacy_preflight.py` | `f82d9c879f81f0afcb3e4f0692b9479639308632c5bd3f295661ebe71f90d0cc` |
| `deploy/tests/fixtures/native_legacy_preflight.py` | `f813cac5d72e64b0193d7191eec76e4423ed6c0e3720ad1c43fd9d870d86ff18` |
| `deploy/tests/test_native_github_lifecycle.py` | `f4ea7d5ec44a5455bf29b6ad3515e64902e2e49940cb7ba5171a61601af6c0dc` |

The fixture creates a private mapped-root user/mount namespace and chroots into
synthetic protected source, App bindings and files-only NSS account/group
records. Only public executables/libraries are mounted read-only. Real
`native_preflight.inspect(acquire=False)` calls the real Broker read-only
`Installation.reconcile(check=True)` with actual protected-path checks.
Selected-release attestation and historical legacy content seals are explicit
models. Existing original-context discovery and payload/config compilation run
normally. No package acquisition, signing, token issuance, Broker process or
service activation occurs; package and mutation boundaries have failure sentinels.

The seventeen cases cover clean preview; omitted adoption; Writer repository
order mismatch; missing primary/supplementary selections; three `*.lease*`
command/retirement names including a hidden name; missing state; unreadable state,
passwd and group; lease/primary/supplementary drift after a clean preview; and
clean/pending namespaced rollback. Unreadability is actual kernel denial after
dropping effective capabilities inside the private namespace, not a mocked
exception. The passwd case confirms that files-only NSS returns an empty
enumeration for unreadable account evidence; the helper now refuses it with
`NATIVE_GITHUB_LEGACY_MEMBERSHIP_UNPROVEN`. This establishes no arbitrary remote
NSS completeness guarantee.

Dynamic-drift cases enter the real lifecycle CLI with a fresh Installation under
its real protected `fcntl` lock and refuse before descriptor, backup, account,
group or service mutation. Preview/refusal snapshots preserve all installation
and account bytes, inode, owner/group, mode, mtime and ctime; read atime is excluded.
Rollback continues to inspect namespaced state and skips the old global group,
preserving unrelated legacy records.

## Remaining proof and boundaries

Applicable Public CI retains full ordinary scope; its exact-head run and outcomes
belong in the PR. The executable change affects upgrade execution, so the
standing full-disposable qualification remains required before approval:
one complete normal `--disposable` pytest invocation and both Node inventories
with zero skips, together with the applicable actual fresh/direct historical
upgrade, Broker adoption, repeat and interrupted-recovery installed proof from
[deployment qualification](../../deploy/README.md#qualification).
Focused mapped-root proof is not that qualification. This Standard assignment
does not authorize bootstrap, live Apply, shared TEST, PROD, ACL/credential
changes, merge or rollout. PM must arrange the missing proof within appropriate
separate authority; the PR remains Draft while required proof is missing.

The routine Codex CLI maintenance comparison found official stable
[`rust-v0.180.0`](https://github.com/openai/codex/releases/tag/rust-v0.180.0),
published 2026-12-23, matching the existing pin; no version change is needed.
Small Improvements discovery found #314 and #330: both retain client/role
instruction-qualification work with separate scope and evidence ownership;
neither supplies a bounded source correction for this Broker change. Both remain
open for their existing authorized qualification route. No #119 reopening or
Deployment #77 change is included.
