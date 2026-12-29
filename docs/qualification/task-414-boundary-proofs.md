# Native infrastructure boundary proofs

These bounded observations support [Task 414](https://github.com/jresearchsoftware/codex-relay/issues/414).
The implementation source is `2656ac95754fc652e8db78ebd209b0e324f032e6`.
The Task's execution guidance remains independently frozen at
`c7460990234cd046b95fe33218a1c0fcc4d83c17`. Source acceptance, deployment and
original operation settlement retain their separate authorities.

## Exercised interfaces

| Boundary | Observation and scope |
| --- | --- |
| Official Codex distribution | Actual official 0.180.0 installation, package guard, version, Unix App Server, JSONL and command execution checks. Binary SHA256 `046cfe6da4cb02263537141873d63f8a7b457062aabc4a47d99a08c37ccec51b`. No external model request or device authorization is claimed. |
| Standard App Server | Real Debian systemd/NSS/Unix identities and official daemon; managed profile, command UID, requirements, control proxy, stale account view, recovery and neighbor process preservation. A prepared inactive service stays inactive. An active Standard with an omitted configured home retains its owning service binding; an explicit wrong home is rejected. |
| Native Broker | Real installation/adoption/rollback, sockets, both Apps, leases, revocation, default/prefix namespace coexistence and independent credential ownership. GitHub App/API responses are synthetic loopback HTTPS. The bounded component proof uses source `54878957fb6700d3fa1ae78e8681edda4da37916`. Its lease/protocol and Standard role proofs remain applicable; the later public-directory correction has separate evidence below. |
| Actions Runner | An actual official 2.338.2 package installation/version observation exists. Binary SHA256 `433782c36a44447fc19e541f786981ce222f78755345c59e02b50689ec2ad2ac`; archive SHA256 `baebf204307bac6193480852732f0aba2ae97b6c5597c244f4d5558390147c40`. Integrated registration responses and long-lived listener processes are external models. Real GitHub job acceptance is unverified. |
| Original baseline | The exact e75 product is installed by its original public installer and passes its original post-check, with actual Rust Reviewer/Controller/runtime composition. Configurations, three App APIs and Runner distribution/registration effects are synthetic TEST inputs. The historical production reference is [Apply 61.1](https://github.com/jresearchsoftware/codex-relay-deployment/actions/runs/51865491968); TEST does not read or reproduce that installation's private configuration. |

## Original reader and recovery context

The original parser receives the exact archived consumer bytes, including JSON
key spelling and whitespace. Duplicate and escaped duplicate keys retain the
original parser's rejection. Status/quiesce use the original Writer mutex;
drain retains the original parser's internal mutex.

Receipt-bearing SERIAL contexts keep the real canonical `/etc/<namespace>`
paths in a child-private, read-only consumer view. Actual adjacent receipt,
source seals and store/gate selection remain the frozen parser's responsibility.
A known archived receipt cannot silently disappear or change. The parent
configuration and original deployment record stay unchanged. A missing required
capability or context holds only the affected installation before withdrawal.

The [bounded reproducer](../evidence/task414/qualify-serial-original.py) exercises
the product's private view with the real frozen e75 admission parser and SERIAL
adapter. Both foreign and changed receipts are rejected. This proves context
selection and rejection; it does not claim successful SERIAL migration or
external publication completion. The separate real mount test proves the child
sees original 0644 bytes, cannot write them, and leaves its parent's Native
consumer and operation unchanged.

The owning regressions run the fixed shell helper through the actual owner
handler, protected source/snapshot readers, original operation, CLI parser and
Native compiler. Remote GitHub reads and Git transport are explicit fixture
boundaries. Their backend exits with a controlled nonzero sentinel before target
mutation. They preserve the original target/UUID/raw configuration and distinguish
fresh workflow transport from immutable pair provenance. Those regressions do
not fabricate a verified deployment result.

```sh
python3 -m pytest -q \
  deploy/tests/test_native_legacy_withdrawal.py \
  deploy/tests/test_native_maintenance.py \
  deploy/tests/test_owner_native_recovery.py \
  deploy/tests/test_owner_git_recovery.py \
  deploy/tests/test_owner_lifecycle_bootstrap.py
```

Protected shell execution needs an executable private `/run` mount in disposable
root TEST. Ordinary non-root CI runs its applicable cases and reports protected
root cases separately. Full deployment qualification uses the repository's
`scripts/test-deployment.py --disposable --case-report ...` entrypoint.

## Warning and failed-fixture disposition

- Official CLI temporary-home qualification could not create PATH helper aliases
  beneath its private `/tmp` home. The explicit official binary and listed Unix,
  JSONL and worktree/control checks passed. Alias creation remains outside that
  observation.
- Real signed APT acquisition inherited the owner's `umask 077`; nested private
  cache ancestors prevented `_apt` traversal and caused one unsandboxed download
  warning. Core gives only its newly created public acquisition ancestry the
  normal 0755 traversal mode. Signatures, hashes, download-only behavior and the
  caller's umask remain enforced. The real rerun under 077 passes with
  `warningCount: 0`.
- The exploratory `44fe051415d04b87527f085eb5eae01e6561f119` full run reported
  1341 passing cases, but one source file was briefly copied into its directory
  and restored while it was running. That run supplies no exact-head acceptance
  evidence. Final whole-result qualification requires a fresh pinned directory
  with exclusive ownership and no edits during execution.
- A pre-current interruption at candidate `d1bd7325011f51fb68a63fc00b5952bae61155db`
  preserved its original Native UUID/target/configuration and old `current`.
  Recovery then failed because an old fixed helper read already replaced global
  consumer metadata. That candidate result is a failure, preserved as regression
  evidence. Core reuses the bounded frozen parser/original consumer reader across
  all affected legacy maintenance paths. A later fresh contour supplies the
  corrected integrated recovery evidence in the Task PR.

Original Reviewer pause/wait proves containment, not completion of every
external publication. Successful historical rows may remain `RESERVED`. Known
uncertain effects still require their actual original source/payload/receipt and
recovery capability or a withdrawal hold; archived bytes alone do not provide
an operational settlement route. Consumer workflow/ACL migration, actual
installation inventory and owner-controlled deployment remain rollout work.

## Nested cancellation and restrictive-umask closure

The earlier `0b34f283bbd40ea3c9ed7744fa087b3a83bf75d4` historical recovery
proved its original UUID/target/configuration continuation and resulting runtime.
It did not prove that every backend descendant was gone before recovery. Its
TEST callback deliberately stopped Ansible; the owner's five-second child
cleanup killed the Native CLI before its backend's ten-second TERM escalation.
The known stopped callback process was later killed without resuming it. That
limitation remains part of the earlier result.

The corrected owner gives only its public deployment primitive thirty seconds
to unwind the Native backend's two bounded ten-second TERM/KILL waits. Generic
child cleanup keeps its five-second default. The real owner handler → Native CLI
handler → separate backend session regression stops the backend and includes a
TERM-ignoring descendant. It fails on the earlier source and passes on the
corrected source without sending SIGCONT.

A fresh contour reuses the qualified original e75 image
`sha256:bfaec582467df60563e3b17f2c01302853d0a683c7e49ef28061bceb5d49b888`.
Its two original-source `/run` directories and the external API fixture's
loopback name mapping are reconstructed after Docker creates fresh temporary
mounts. Its original public post-check passes. The real pre-current interruption
then retains UUID `a81eb247-ce3c-4449-a124-dbb7af72b4bb`, target
`2656ac95754fc652e8db78ebd209b0e324f032e6`, raw-config SHA256
`4562782e9141173951b9b4f7bcf96d5ed64e355238c4dd64436a9c3470ef45ba`
and record SHA256
`ddabf7f7f2fd640258784ffb25e4a47fa6254788453f0d991fa345c51979c836`.
After the owning SIGTERM, its exact stopped backend session and all active group
members are gone before rebootstrap or recovery, without resumption. `current`
still selects e75. Same-operation continuation and final whole-head results are
reported in the Task PR; this interrupted-state observation alone is not recovery.

Restrictive-umask adoption also exposed four public metadata directories left at
0700. Root commands succeeded while the actual Standard UID could not select
either App. Supported Apply at the corrected source repairs only the public
registry, its instance directory and the installation's client-state ancestry to
0755, retaining their inodes and the private Broker configuration's 0600 mode.
Both Apps then work through the actual Broker under root and the Standard UID,
and all four clients confirm lease retirement. App API replies remain modeled;
no shared access setting or App permission is expanded.

One later external-model restart imported Python modules from an installed
source and created two bytecode files. The unchanged product source guard held
the separate ordinary Apply before creating an operation. The fixture removed
only those exact hashed extras after verifying every tracked byte and mode,
moved imports to a separate working source and disabled bytecode. The original
recovery had already completed before this fixture failure.

The saved image also predates preparation of the separately owned TEST Privileged
endpoint and the new namespaced Broker's trust for the synthetic API certificate.
The first contained recovery correctly holds activation when that endpoint
reports no managed permission profile. Installing the exact canonical public
requirements template makes actual verification pass without restarting its
daemon. Supported continuation keeps the original UUID/target/raw configuration
and completes before a separate ordinary final-source Apply. Later actual App
commands expose the missing namespaced `NODE_EXTRA_CA_CERTS` fixture drop-in;
adding only that owned TEST transport trust makes both Apps work under root and
the Standard UID, with actual lease retirement. Product source, credentials and
the original operation record are not edited for either preparation step.

The complete `4e33b40e2b356790e95eeca14731c80ee3fee732` root run reports
1397 passes and three failures, with every tracked byte and mode unchanged.
Those three new private-chroot cases omit the resolved Node binary when
`/usr/bin/node` aliases `/usr/local/bin/node`; execution fails before the intended
identity check. The fixture now binds only that root-owned, non-writable resolved
executable read-only, retaining its private dispatcher and strict identity/secret
checks. All three cases then pass in the same Docker environment. The actual
Standard service's private mount view already runs the real Node alias and both
App commands under its exact Unix UID/groups. The failed complete run remains a
failure; the final Task PR records its fresh complete candidate result.
