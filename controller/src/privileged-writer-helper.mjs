import { safeOutcomePublicationReceipt } from './outcome.mjs';
import { assertRootConsumer } from '../../consumer/consumer-config.mjs';
import { CONSUMER, unixUserId } from '../../consumer/consumer.mjs';
import { realpathSync } from 'node:fs';
import { lstat } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import { createPublicationBroker } from './publication-broker.mjs';
import { createAttemptStore, createPublicationStore } from './attempt-store.mjs';
import { createGithubApi } from './github-api.mjs';
import { createGitPublisher, collectProgress } from './trusted-git.mjs';
import { checkoutPath } from './attempt-runtime.mjs';
import { token } from './writer-auth.mjs';
import { fail } from './execution-contract.mjs';
import { failureDiagnosticFromDetails, safeDiagnosticStoreReference, safeFallbackReference } from './diagnostics.mjs';
import { failureFacts } from './failure-report.mjs';
import { recordHostFailure } from './host-failure-diagnostic.mjs';
import { ownerRunRejectionReason } from './owner-run-rejection.mjs';
import { installedAdmissionControl } from './admission-cli.mjs';
import { assertCompatibleInstalledWriter } from './predispatch-target-compatibility.mjs';
import { REPOSITORY, VERSION } from './execution-contract.mjs';
import { createSlotJournal } from './slot-journal.mjs';
import { historicalProgram } from './serial-pool-program.mjs';
import { loadSerialPoolCompatibility, createCompatibilityStore, createSerialPrLifecycleStore } from './serial-pool-compatibility.mjs';
import { developerCredentialOperation } from './developer-credential-operations.mjs';

export function callerExecutionSlot({ uid, slotId, uidForUser = unixUserId } = {}) {
  if (!CONSUMER.executionSlots) return undefined;
  if (!Number.isSafeInteger(uid) || uid < 1) fail('EXECUTION_SLOT_IDENTITY_INVALID');
  // A shared trusted runner UID can own several managed instances. The bounded
  // slot identifies a configured resource, not a new worker/Writer identity.
  // Historical callers without a slot still need an unambiguous UID match.
  const matches = CONSUMER.executionSlots.filter(slot => (slotId === undefined || slot.id === slotId)
    && uidForUser(slot.runnerUser) === uid);
  if (matches.length !== 1) fail('EXECUTION_SLOT_IDENTITY_INVALID');
  return matches[0].id;
}
export async function assertWriterSlot(request, { callerUid = process.env.RELAY_CALLER_UID,
  store, resolveSlot = callerExecutionSlot } = {}) {
  if (!CONSUMER.executionSlots) {
    if (Object.hasOwn(request ?? {}, 'executionSlot')) fail('EXECUTION_SLOT_INVALID');
    return;
  }
  if (!/^[1-9][0-9]{0,9}$/.test(callerUid ?? '')) fail('EXECUTION_SLOT_IDENTITY_INVALID');
  const slot = resolveSlot({ uid: Number(callerUid), slotId: request.executionSlot });
  if (request.executionSlot !== slot) fail('EXECUTION_SLOT_IDENTITY_INVALID');
  if (request.operation === 'admit') return;
  if (!store) {
    const compatibility = await loadSerialPoolCompatibility({ consumer: CONSUMER });
    store = createPublicationStore(compatibility?.current.storeRoot ?? `${CONSUMER.paths.claimRoot}/publication-v2`);
  }
  const record = await store.get(request.runId);
  if (!record) fail('ATTEMPT_NOT_ADMITTED');
  // Inspection and root-owned retained collection can read the stored slot.
  // Ordinary runner-owned publication recovery still uses its original private
  // journal/collector identity, even with a fresh owner authorization.
  const recovery = ['publication-state', 'prepublication-state', 'recover-prepublication', 'predispatch-state', 'finalize-predispatch'].includes(request.operation);
  const originalSlot = record.envelope.executionSlot ?? 'primary';
  const poolRecovery = CONSUMER.generalRunnerPool && (['recover-publication', 'complete-handoff'].includes(request.operation)
    || (request.operation === 'finish' && request.recoveryAuthorizationId !== undefined)
    || (request.operation === 'collect-progress' && request.authorizationId !== undefined));
  const original = CONSUMER.executionSlots.find(value => value.id === originalSlot);
  const current = CONSUMER.executionSlots.find(value => value.id === slot);
  // Managed runner retirement does not retire its attempt evidence. A current
  // member with the same trusted UID can finish explicitly authorized recovery;
  // the Writer still derives original paths from its protected envelope.
  if (!recovery && originalSlot !== slot && !(poolRecovery && original && current
    && original.runnerUser === current.runnerUser)) fail('EXECUTION_SLOT_BINDING_CHANGED');
}

export function resolveWriterDeploymentContract(env = process.env) {
  const profile = { credentialEnv: CONSUMER.paths.credentialEnv, credentialKeyFile: CONSUMER.paths.credentialKeyFile, claimRoot: CONSUMER.paths.claimRoot };
  for (const [variable, field] of [['RELAY_WRITER_CREDENTIAL_ENV', 'credentialEnv'], ['RELAY_WRITER_CREDENTIAL_KEY_FILE', 'credentialKeyFile'], ['RELAY_WRITER_CLAIM_ROOT', 'claimRoot']]) {
    if (env[variable] !== undefined && env[variable] !== profile[field]) fail('WRITER_DEPLOYMENT_CONTRACT_INVALID');
  }
  return profile;
}
export async function main(selectedRequest, { signal } = {}) {
  if (process.argv.length !== 2 || process.getuid?.() !== 0) fail('FIXED_ROOT_BROKER_REQUIRED');
  assertRootConsumer(process.env.RELAY_CONSUMER_CONFIG);
  const deployment = resolveWriterDeploymentContract();
  let request = selectedRequest;
  if (request === undefined) {
    let size = 0; const chunks = [];
    for await (const chunk of process.stdin) { size += chunk.length; if (size > 145 * 1024 * 1024) fail('REQUEST_TOO_LARGE'); chunks.push(chunk); }
    try { request = JSON.parse(Buffer.concat(chunks).toString('utf8')); } catch { fail('REQUEST_INVALID'); }
  }
  if (request.repository !== undefined && request.repository !== REPOSITORY) fail('ATTEMPT_REPOSITORY_MISMATCH');
  const { repository: selectedRepository, ...operationRequest } = request;
  request = operationRequest;
  if (request?.operation === 'manual-outcome-direct') fail('MANUAL_CAPABILITY_REQUIRED');
  // New executions use the single managed-pool model (including capacity one).
  // Exact already-admitted recovery below retains its original context.
  if (request?.operation === 'admit' && !CONSUMER.generalRunnerPool) fail('CURRENT_EXECUTION_POOL_REQUIRED');
  const historical = await historicalProgram({ kind: 'writer', request, consumer: CONSUMER,
    consumerPath: process.env.RELAY_CONSUMER_CONFIG });
  if (historical.handled) return historical.value;
  await assertWriterSlot(request);
  const admission = installedAdmissionControl();
  const credentialOperation = ['developer-credential-open', 'developer-credential-renew', 'developer-credential-release',
    'developer-credential-settle'].includes(request.operation);
  if (credentialOperation || request.operation === 'complete-execution') {
    // This uses the same fixed caller and repository gate as ordinary Writer
    // requests. Only the trusted runner sees the private lease receipt.
    const compatibility = await loadSerialPoolCompatibility({ consumer: CONSUMER });
    const store = createPublicationStore(compatibility?.current.storeRoot ?? `${deployment.claimRoot}/publication-v2`);
    const leases = createAttemptStore(`${deployment.claimRoot}/developer-credentials/${REPOSITORY}`);
    const journal = createSlotJournal(store);
    if (credentialOperation) return developerCredentialOperation(request, { store, leases, journal, signal });
    // Keep an incomplete revocation recoverable through the normal completion
    // entrypoint. A run with continuing native work still belongs to admission.
    const lease = await leases.get(request.runId);
    if (lease?.attemptId === request.attemptId && lease.leaseId &&
        (await journal.get(request.runId))?.execution?.appServer?.phase === 'terminal') {
      await developerCredentialOperation({ ...request, operation: 'developer-credential-settle' }, { store, leases, journal, signal });
    }
    return { version: VERSION, repository: REPOSITORY, ...await admission.complete(request) };
  }
  return (await protectedWriterBroker({ deployment, runToken: request.workflowReadToken, admission, signal })).dispatch(request);
}
export async function protectedWriterBroker({ deployment = resolveWriterDeploymentContract(), runToken, admission = installedAdmissionControl(), allowManualOutcome = false, signal } = {}) {
  if (process.getuid?.() !== 0) fail('FIXED_ROOT_BROKER_REQUIRED');
  const value = await token({ signal });
  const compatibility = await loadSerialPoolCompatibility({ consumer: CONSUMER });
  const store = compatibility ? createCompatibilityStore({ compatibility,
    currentStore: createPublicationStore(compatibility.current.storeRoot),
    originalStore: createAttemptStore(compatibility.original.storeRoot, { repository: compatibility.receipt.repository }) })
    : createPublicationStore(`${deployment.claimRoot}/publication-v2`);
  return createPublicationBroker({ api: { ...createGithubApi({ token: value, runToken, signal }),
      recordFailure: input => recordHostFailure({ ...input, secrets: { knownSecrets: [value, runToken].filter(Boolean) } }) },
    store,
    lifecycleStore: compatibility?.currentConsumer.repositories ? createSerialPrLifecycleStore(compatibility)
      : createPublicationStore(`${deployment.claimRoot}/pr-lifecycle-v1`),
    admissionLifecycleStore: createPublicationStore(`${deployment.claimRoot}/pr-lifecycle-admission-v1`),
    journal: createSlotJournal(store),
    publisher: createGitPublisher({ token: value, root: deployment.claimRoot }),
    // Fixed root helper, exact admitted attempt, original contained journal.
    // No caller path, permission repair or worker Git metadata is accepted.
    collectRetained: e => collectProgress(checkoutPath(e), e, { token: value, root: deployment.claimRoot }),
    checkoutAbsent: async e => {
      try { await lstat(checkoutPath(e)); return false; }
      catch (error) { if (error.code === 'ENOENT') return true; throw error; }
    },
    admission, allowManualOutcome, retireLegacyCli: true, recordFailure: recordHostFailure, diagnosticSecrets: [value, runToken].filter(Boolean),
    assertPredispatchFence: () => assertCompatibleInstalledWriter({ consumer: CONSUMER }) });
}
export function serializeWriterFailure(error) {
  const code = /^[A-Z][A-Z0-9_]{0,79}$/.test(error?.code ?? '') ? error.code : 'WRITER_FAILED';
  const failureDiagnostic = failureDiagnosticFromDetails(error?.details);
  const reason = ownerRunRejectionReason(code, error?.details?.reason);
  const outcomePublication = safeOutcomePublicationReceipt(error?.details?.outcomePublication);
  return { code, ...failureFacts(error), ...(outcomePublication ? { outcomePublication } : {}), ...(error?.details?.diagnosticRecorderFailed ? { diagnosticRecorderFailed: true } : {}), ...(safeDiagnosticStoreReference(error?.details?.diagnosticStore) ? { diagnosticStore: safeDiagnosticStoreReference(error.details.diagnosticStore) } : {}),
    ...(safeFallbackReference(error?.details?.diagnosticStore?.fallbackReference) ? { fallbackReference: safeFallbackReference(error.details.diagnosticStore.fallbackReference) } : {}), ...(reason ? { reason } : {}), ...(failureDiagnostic ? { failureDiagnostic } : {}) };
}
function isMain() { try { return realpathSync(process.argv[1]) === realpathSync(fileURLToPath(import.meta.url)); } catch { return false; } }
if (isMain()) main().then(value => process.stdout.write(JSON.stringify(value) + '\n')).catch(async error => {
  if (!error.details?.diagnosticStore) {
    try { error.details = { ...error.details, diagnosticStore: await recordHostFailure({ error, operation: 'writer-entrypoint', phase: 'writer-publication' }) }; }
    catch { error.details = { ...error.details, diagnosticRecorderFailed: true }; }
  }
  process.stderr.write(JSON.stringify(serializeWriterFailure(error)) + '\n'); process.exitCode = 1;
});
