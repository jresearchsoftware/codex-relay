# Task #119: preflight and administrative Repair

Execution workflow: Native

Related to [#119](https://github.com/jresearchsoftware/codex-relay/issues/119).
The non-closing result and exact final validation/readback are recorded in
[PR #425](https://github.com/jresearchsoftware/codex-relay/pull/425). Execution
guidance remains frozen at accepted `ed79d2e3ea7cf93f17f67edbf060b674b46abb7a`.
The source includes integrated main `9961e2dbb10c261c3bc43e34ccded9f54bb53609`,
including F1 and the accepted #262 Apply/Recover receipt contract. Source
acceptance, disposable qualification and a later consumer Apply are separate.
It also includes accepted main `8e6bf0ccf439dc15c8e23c2693812f3615807244`
for executable validation-workflow compatibility. This does not replace the
original assignment's complete zero-skip qualification requirement.

## Mechanism and responsibilities

Ordinary Recover retains its exact failed UUID, product and raw configuration.
It cannot fix a target whose own behavior is intrinsically broken. Silently
substituting a target under that UUID would destroy the original reservation and
evidence binding. A separate root/local administrative command therefore names
the failed UUID and exact accepted correction product/raw configuration digest.
The protected source, clean standalone Git metadata and accepted ancestry are
separate checks; source cleanliness alone is not acceptance.

One atomic schema-3 envelope creates a new correction UUID and embeds exact
failed record/input evidence. It inherits the original service intent and keeps
the original legacy/pool settlement UUID. This avoids both a multi-file pending
switch and a fence transfer. Original Recover semantics and existing pool locks
remain owned by their original components. Interruption resumes the same pair;
a different correction requires explicit authority naming the actually failed
pending correction. Unknown or conflicting resources remain fenced.

A genuinely absent General pool needs positive ownership-plan, stopped-process
and local/remote registration-absence proof. Its exact binding and desired
capacity are retained in the same envelope before first creation. An interrupted
creation cannot turn into a claim that the original inactive snapshot described
an existing stopped registration. The same correction resumes owning pool
reconciliation only after exact installed-pair proof, a complete zero-change
Apply-role preview and runtime/App verification. Backend Apply is not repeated
around newly created live listeners. Resource/target divergence preserves the
pending correction for inspection; an existing intentionally inactive pool never
receives the first-provision exception.

Completion archives the linked record before clearing pending. A lost terminal
result can be read back using the exact archived correction UUID, but archive
existence alone is insufficient: exact installed/configuration, App Server,
Broker/App and runner proof must still pass. No synthetic pending file is made.
Restoration uses this same correction route to an exactly proven previous pair;
it is never a pointer-only rollback or a promise to restore unknown external
resources or incompatible historical interfaces.

## Preparation and active effects

| Boundary | Actual allowed work |
| --- | --- |
| Protected preparation | Source sealing, signed APT acquisition/download-only checks, credential metadata checks, immutable CLI/runner acquisition and validation, read-only Broker/legacy/Native/pool checks. Source staging does not publish active configuration, helpers, units or current. |
| Backend preview | Existing installs traverse the selected Apply roles in check-mode. Fresh installs use syntax validation plus explicit preflights so planned users/directories/helpers need not already exist. Controller YAML resolves public pins into JSON; target system Python need not import PyYAML. |
| Dynamic entry | Original operation and legacy status, pool registrations, holders and stopped/idle process evidence are revalidated under the deployment/pool locks. Preparation does not reserve a future idle state. |
| Active maintenance | The existing transition and backend own quiescence, drain, helper/configuration/unit writes, current selection and activation. General eligibility returns only after runtime, preserved service intent and both enabled App clients verify. |
| Terminal proof | Exact installed product/raw configuration and receipt, both App Server contours, retained Standard/proxy/Production intent and General registration/process/remote readiness precede archive/clear and success. |

The signed APT preflight includes the binding that Ansible's apt module normally
bootstraps. Normal fresh Apply retains automatic base-package setup. If both
curl and wget are absent on a genuine fresh host, CLI acquisition explicitly
remains with that existing setup; no old working runtime is being quiesced.
This is a declared deferred acquisition, not a claim that the CLI was staged.
Existing working releases still need their prepared/reusable CLI before cutover.

## Functional scope and receipt seam

Both enabled Apps use the actual installed Native client for their configured
repositories. The Broker owns issuance, repository/permission checks and token
retirement. Structural configuration and key-reference checks are not presented
as functional repository access. A deliberately disabled Broker has no functional
App-access claim. Previously active Production requires the actual service
identity/process, matching existing registration and online configured runner
readback. A bounded readiness observation does not repeatedly restart it.
Intentionally inactive or unregistered Production is not started or registered.

A previously configured owner proxy preserves its observed active/enabled
intent. First provision retains normal activation. Root maintenance can observe
the exact managed stopped proxy's existing owner-daemon upstream with the
configured home, proving owner health and preserved proxy state without claiming
that the stopped proxy is available. Active and foreign endpoints retain their
configured transport; they cannot fall back.

Administrative Repair uses the existing `RELAY_OWNER_LIFECYCLE_RESULT=` terminal
channel with a distinct `native-administrative-repair-result` payload,
`action=repair`, `transport=owner-local`, failed/correction UUIDs and exact
product/configuration bindings. It has no invented GitHub run or attempt.
The integrated Apply/Recover parser rejects it as proposal/reconciliation
evidence. Reusing the channel does not extend #262's accepted 17-field ABI.

[Deployment #77](https://github.com/jresearchsoftware/codex-relay-deployment/issues/77)
owns its private caller/receiver/workflow and actual access preparation. It must
not consume administrative Repair as ordinary Apply success or proposal
authority. Its first Native PROD Apply still needs attributable accepted and
integrated preflight/Repair proof and separately authorized consumer preparation.
This Task performs no Deployment writes, shared live bootstrap/Apply/Repair,
PROD action, external PR, merge, closure, release or rollout.

## Evidence discipline and limitations

The full source suites use one committed bundle in a fresh owned disposable
Debian container with no mutable checkout mount. No source overlays or edits are
permitted while any test or descendant runs. Normal root npm inventories and the
complete `--disposable` pytest inventory require zero skips, no xfails or missing
phases. Case reports and ordinary exact-head CI records are retained; final
commands, counts, hashes and material limitations belong to the PR handoff.

Focused correction checks included 79 root cases for operation/Repair/first-pool
and reservation continuity, and 23 actual package/preflight cases. The package
cases execute the owning Ansible package-access task after preflight promotion:
an already normalized public payload is checked, while normal private official
installer staging still receives its required normalization. This closes an
actual installed refusal; changing fixture permissions was not used as a repair.
Promotion also exercises owner umasks 022 and 077. The owning whole-package
guard normalizes the completely copied private namespace before publishing it;
changing only the home mode would leave new intermediate directories private
under umask 077.

The first immutable full root selection at `13e4db7f985122a31080fc1e8c39a25ecd3c9685`
completed 1733 cases with one failure and zero skips. Its isolated native-runner
software fixture inlined selected role tasks without the Ansible `role_path`
that the new source-owned archive lookup requires. The fixture now supplies its
actual role context while retaining real archive validation, extraction and
runner-UID assertions. That failed full selection is diagnostic evidence; the
corrected final head requires its own complete successful selection.

Installed qualification executes the actual public installer, selected Ansible
roles, protected filesystem writes, Unix identities, real systemd, official
Codex CLI, both real App Servers, Native Broker and installed App clients. The
disposable source's deliberately committed late-failure/interruption variants
are explicitly identified; their accepted-main responses are models. GitHub App
installation/token/repository responses and the runner SDK distribution/API are
isolated external models, not actual GitHub grants, credentials or registered
external runners. Real official runner archive acquisition is a separate proof
from the modeled listener used for deterministic installed lifecycle effects.

The first legacy transition reuses the unchanged accepted
[#414 baseline](task-414-boundary-proofs.md). Its new fixture reconstructs the
exact protected historical tree/configuration and source-shaped artifacts; it
does not claim to reinstall the whole historical Rust stack. The actual frozen
compiler/admission parser and real withdrawal/archive effects are exercised.
Original settlement remains bound to the failed operation UUID, and a drain
using the new correction UUID must refuse.

Exploratory evidence is not substituted for final qualification. In particular,
one mixed exploratory selection received a source copy while running: its whole
aggregate is excluded, even though its process exited successfully. A separate
immutable earlier affected selection passed 475 cases with zero skips. Earlier
installed attempts that failed before operation creation or later at the
declared external-model boundary remain failure/diagnostic evidence only; they
are not completed Repair results. Fresh-install proof separately demonstrated
genuinely missing curl/wget, target PyYAML and python3-apt, automatic curl/apt
setup and actual paired App Server/Broker clients. Final applicability and any
reuse are explicit in the exact-head handoff and independent review.

The actual Native early-refusal exercise at `87ad77ae77cae26ee753370dbff50ad9e4217a0b`
used a nonsecret 0644 credential-metadata probe and received explicit
`PREFLIGHT_CREDENTIAL_MISSING_OR_UNSAFE`. Twenty active configuration/manifest,
helper and unit file hashes, modes/owners and all observed service states stayed
unchanged; current remained the earlier Native installation and pending stayed
absent. Its functional Broker, Standard/owner proxy and registered Production
were retained. This is bounded preflight evidence, not acceptance of subsequently
changed Repair behavior.

Routine CLI maintenance checked official stable `0.180.0` and
[`rust-v0.180.0`](https://github.com/openai/codex/releases/tag/rust-v0.180.0),
matching the retained pin. No bump or Apply was needed. The bounded Small
Improvements scan found no additional eligible source correction; remaining
role/client qualification work stays with its existing Tasks.
