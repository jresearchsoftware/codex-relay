import { constants } from 'node:fs';
import { open, lstat, rename } from 'node:fs/promises';
import { dirname, join, isAbsolute } from 'node:path';
import { randomUUID } from 'node:crypto';
import { parseConsumerJson, configuredRepositories } from '../../consumer/consumer-config.mjs';
import { CONSUMER, INSTALLATION_CONSUMER } from '../../consumer/consumer.mjs';
import { digest, exactSha, fail, positive, VERSION, REPOSITORY } from './execution-contract.mjs';
import { admissionBinding, canonicalAuthorityJson, validateAuthorityRecord } from '../../contracts/src/github-authority.mjs';
import * as predispatch from './predispatch-recovery.mjs';
import { deliveryStatus, executionEnded, terminalObservation } from './execution-completion.mjs';
import { manualAttemptHasConflictingActivity, attemptHasPendingPublicationEffects } from './execution-effects.mjs';

export const ADMISSION_STATE_BYTES = 4096;
const { completedPredispatchRecovery, pendingPredispatchRecord, predispatchNoWorkerRecord,
  consumedPredispatchMarker } = predispatch;
const PHASES = new Set(['open', 'quiesced', 'drained', 'applying', 'verified', 'recovery-required']);
const operation = value => typeof value === 'string' && /^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/.test(value);
const fields = ['version', 'consumerDigest', 'phase', 'operationId', 'target', 'previousActive', 'verifiedRevision'];
const configDigest = value => typeof value === 'string' && /^[a-f0-9]{64}$/.test(value);
// Project only native location fields bound to the protected installation.
// Missing historical slot identity must stay missing rather than defaulting it.
export function verifiedPendingLocation(value, installation = INSTALLATION_CONSUMER) {
  if (typeof value?.repository !== 'string'
    || !/^[A-Za-z0-9_.-]{1,100}\/[A-Za-z0-9_.-]{1,100}$/.test(value.repository)
    || !configuredRepositories(installation).includes(value.repository)) return {};
  const slot = value.executionSlot;
  return { repository: value.repository,
    ...(typeof slot === 'string' && /^[a-z][a-z0-9-]{0,31}$/.test(slot)
      && installation.executionSlots?.some(item => item.id === slot) ? { executionSlot: slot } : {}) };
}

// A lifecycle completion may predate native body hashes. Validate the original
// terminal core without requiring a new journal or rewriting retained receipts.
export function terminalAdmissionOutcome(record) {
  const outcome = record?.outcome;
  return Boolean(outcome && ['BLOCKED', deliveryStatus(record.envelope)].includes(outcome.status)
    && positive(outcome.outcomeId) && (outcome.head === null || exactSha(outcome.head))
    && (outcome.prNumber === null || positive(outcome.prNumber))
    && (!Object.hasOwn(outcome, 'bodySha256') || configDigest(outcome.bodySha256)));
}
// Writer stores this refusal before reserving any executable admission and
// before commentOnce reserves a native publication. Missing Outcome alone is
// not an external effect; any execution/result/publication progress is distinct.
export async function preAdmissionRefusalHasNoPendingEffects(record, { journal } = {}) {
  const e = record?.envelope, block = record?.admissionBlock;
  if (!e || e.version !== VERSION || !positive(e.runId) || e.attemptId !== `run-${e.runId}`
    || !['auto', 'manual'].includes(e.route) || !['issue', 'pull_request'].includes(e.target) || !positive(e.number)
    || typeof e.repository !== 'string' || !/^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/.test(e.repository)
    || !configDigest(e.consumerDigest) || !(e.issueNumber === null || positive(e.issueNumber))
    || e.target === 'issue' && e.issueNumber !== e.number
    || !block || typeof block !== 'object' || Array.isArray(block) || !e.admissionBlock
    || !/^[A-Z][A-Z0-9_]{0,79}$/.test(block.code ?? '')
    || canonicalAuthorityJson(block) !== canonicalAuthorityJson(e.admissionBlock)
    || e.request || e.branch !== null || e.startHead !== null || e.authorityDigest !== null
    || record.outcome !== undefined && record.outcome !== null
    || record.handoffComplete !== undefined && record.handoffComplete !== null
    || record.prNumber !== undefined && record.prNumber !== null
    || attemptHasPendingPublicationEffects(record)
    || ['controllerLifecycle', 'prIntent', 'manualSubmission', 'manualResultAuthorization',
      'publishedHead', 'finalHead', 'prepublicationRecovery', 'publicationRecoveries', 'collection', 'execution']
      .some(key => Boolean(record[key]))
    || record.commentBodies !== undefined && record.commentBodies !== null
      && (typeof record.commentBodies !== 'object' || Array.isArray(record.commentBodies)
        || Object.keys(record.commentBodies).length !== 0)) return false;
  return Boolean(journal) && !await journal.get(e.runId, e.repository);
}
export async function admissionRefusalHasConflictingActivity(record, { journal } = {}) {
  if (await preAdmissionRefusalHasNoPendingEffects(record, { journal })) return false;
  return !terminalAdmissionOutcome(record) || record.handoffComplete === false
    || attemptHasPendingPublicationEffects(record)
    || ['controllerLifecycle', 'prIntent', 'manualSubmission', 'manualResultAuthorization',
      'publishedHead', 'finalHead', 'prepublicationRecovery', 'publicationRecoveries', 'collection', 'execution']
      .some(key => Boolean(record[key]))
    || Boolean(journal && await journal.get(record.envelope.runId, record.envelope.repository));
}
export function activeControllerReservation(record) {
  return record?.controllerLifecycle?.version === 1 && record.controllerLifecycle.status === 'active' && !record.outcome;
}
function publishedTerminal(record, recoveredHandoff = false, retainedBodyReceipt = false) {
  const outcome = record?.outcome;
  return terminalAdmissionOutcome(record)
    && (configDigest(outcome.bodySha256) || retainedBodyReceipt && !Object.hasOwn(outcome, 'bodySha256'))
    && !record.publicationIntent && !record.commentIntent && !record.lifecycleIntent
    && (recoveredHandoff || record.handoffComplete !== false);
}

// Manual execution deliberately has no worker journal. Its protected Writer
// submission and native publication receipts bind the original admission instead.
function rejectedManualAdmission(record) {
  const e = record.envelope; const block = record.admissionBlock;
  // Writer can publish a terminal refusal before resolving authority or issuing
  // a handoff. That receipt is not a submitted manual execution result.
  return block && typeof block === 'object' && !Array.isArray(block)
    && /^[A-Z][A-Z0-9_]{0,79}$/.test(block.code ?? '')
    && canonicalAuthorityJson(block) === canonicalAuthorityJson(e.admissionBlock)
    && !e.request && e.authorityDigest === null && e.branch === null && e.startHead === null
    && record.outcome.status === 'BLOCKED' && record.outcome.head === null && record.outcome.prNumber === null
    && !record.controllerLifecycle && !record.manualSubmission && !record.manualResultAuthorization
    && !record.commentBodies?.handoff && !record.handoffComplete
    && !record.prIntent && !record.prNumber && !record.publishedHead && !record.finalHead
    && !record.successOutcomeIntent && !record.readinessIntent && !record.prepublicationRecovery;
}

export function manualAdmissionComplete(record) {
  const e = record?.envelope;
  if (e?.route !== 'manual') return false;
  const rejected = record.outcome && rejectedManualAdmission(record);
  const seal = record.commentBodies?.outcome;
  // Earlier generic refusals sealed the native comment before also copying its
  // hash into outcome. The immutable body seal supplies the same proof.
  const sealedRejection = rejected && seal?.number === (e.target === 'pull_request' ? e.number : e.issueNumber)
    && configDigest(seal.sha256) && seal.rendererVersion === 'human-v1'
    && Object.keys(record.outcome).length === 4;
  if (!publishedTerminal(record, false, sealedRejection)) return false;
  if (rejected) return true;
  if (record.outcome.manual !== true
    || record.prIntent && record.prNumber !== record.outcome.prNumber) return false;
  const result = record.manualSubmission?.publishedResult;
  if (!result && record.manualSubmission && Object.hasOwn(record.manualSubmission, 'publishedResult')) return false;
  if (!result) return false;
  try {
    validateAuthorityRecord(result, { repository: e.repository, task: e.issueNumber });
    if (result.kind !== 'outcome' || result.attempt !== e.attemptId
      || !configDigest(record.manualSubmission.sha256)
      || canonicalAuthorityJson(result.parent) !== canonicalAuthorityJson(record.manualSubmission.parent)
      || record.outcome.prNumber !== (result.parent.kind === 'pull_request' ? result.parent.number : null)
      || record.outcome.head !== (exactSha(result.result.revision) ? result.result.revision : null)
      || record.outcome.status !== (result.status === 'implemented' ? 'IMPLEMENTED_PENDING_FRESH_REVIEW' : 'BLOCKED')) return false;
    return result.schema_version === '4.0' && result.step === e.step
      && canonicalAuthorityJson(result.authority) === canonicalAuthorityJson(e.request.authority)
      && canonicalAuthorityJson(result.admission) === canonicalAuthorityJson(admissionBinding(e.request));
  } catch { return false; }
}

export async function completedAdmissionRecord(record, journal) {
  const e = record?.envelope;
  if (!e || e.version !== VERSION || !configDigest(e.consumerDigest) || !positive(e.runId)) return false;
  // Generic callers do not provide a protected checkout reader or lock proof.
  if (record.predispatchPending) return false;
  if (record.predispatchRecovery) return completedPredispatchRecovery(record) && !await journal.get(e.runId, e.repository);
  if (e.route === 'manual') return manualAdmissionComplete(record);
  if (e.route !== 'auto' || !publishedTerminal(record, Boolean(record.prepublicationRecovery))
    || record.controllerLifecycle?.status === 'active') return false;
  const lifecycle = record.controllerLifecycle;
  if (lifecycle && (lifecycle.version !== 1 || lifecycle.status !== 'complete'
    || !['started', 'not_started'].includes(lifecycle.child)
    || !executionEnded(e, lifecycle))) return false;
  if (record.admissionBlock && !lifecycle && record.outcome.status === 'BLOCKED') return true;
  if (record.prepublicationRecovery) {
    const recovery = record.prepublicationRecovery;
    const saved = await journal.get(e.runId, e.repository);
    return Boolean(saved && saved.version === VERSION && digest(saved.envelope) === digest(e)
      && recovery.complete === true && recovery.handoffProven === true
      && recovery.binding?.terminal?.journalDigest === digest(saved)
      && recovery.binding.terminal.controllerDigest === digest(record.controllerLifecycle ?? null)
      && recovery.publication?.status === 'PUBLISHED'
      && recovery.publication.publishedHead === recovery.binding.head && exactSha(recovery.binding.head)
      && recovery.collection?.head === recovery.binding.head && recovery.collection.clean === true
      && recovery.outcome?.status === deliveryStatus(record.envelope)
      && recovery.outcome.head === recovery.binding.head && positive(recovery.outcome.outcomeId)
      && positive(recovery.outcome.prNumber) && record.prNumber === recovery.outcome.prNumber
      && !record.prIntent);
  }
  if (record.prIntent && !(positive(record.prNumber) && record.prNumber === record.outcome.prNumber)
    && !(record.prIntent === true && !Object.hasOwn(record, 'controllerLifecycle')
      && e.target === 'issue' && positive(record.outcome.prNumber) && exactSha(record.outcome.head)
      && record.publishedHead === record.outcome.head
      && (record.outcome.status === 'BLOCKED' ? record.finalHead === null : record.finalHead === record.outcome.head))) return false;
  const saved = await journal.get(e.runId, e.repository);
  if (!saved || saved.version !== VERSION || digest(saved.envelope) !== digest(e) || !saved.outcome
    || !['status', 'head', 'prNumber', 'outcomeId'].every(key => record.outcome[key] === saved.outcome[key])) return false;
  if (saved.execution === null) return true;
  const execution = saved.execution;
  return execution?.reserved === true && execution.returned === true
    && ['started', 'not_started'].includes(execution.child)
    && executionEnded(e, execution);
}
function validServices(value) {
  // The primary service keeps the original `general` key. Additional activity
  // intent is complete only for this immutable installation topology; caller
  // JSON cannot invent or omit a runner that a lifecycle operation will touch.
  const names = ['reviewer', 'production', 'general',
    ...(CONSUMER.executionSlots ?? []).filter(slot => slot.id !== 'primary').map(slot => `slot-${slot.id}`)];
  if (value && Object.hasOwn(value, 'manualOutcome')) names.push('manualOutcome');
  // Dedicated App Server installation is optional. Its socket carries owner
  // intent; the socket-activated proxy service has no independent enablement.
  if (value && (Object.hasOwn(value, 'appServer') || Object.hasOwn(value, 'appServerSocket'))) {
    names.push('appServer', 'appServerSocket');
  }
  return value && typeof value === 'object' && !Array.isArray(value)
    && Object.keys(value).length === names.length && names.every(name => {
      const service = value[name];
      return service && typeof service === 'object' && !Array.isArray(service) && Object.keys(service).length === 3
        && ['active', 'enabled', 'load'].every(key => Object.hasOwn(service, key))
        && typeof service.active === 'boolean'
        && ['enabled', 'enabled-runtime', 'disabled'].includes(service.enabled)
        && ['loaded', 'not-found'].includes(service.load)
        && (service.load !== 'not-found' || (!service.active && service.enabled === 'disabled'));
    });
}

// The fixed root entrypoints serialize every call with publication-v2.lock.
// The gate is the sole lifecycle admission state; active reservations stay in
// the existing Writer attempts, alongside their immutable admission.
export function createAdmissionControl({ root, consumerDigest, store, journal, protectedRoot = true,
  stateName = 'admission-v1.json', installation = INSTALLATION_CONSUMER, supplementalInventory = null, supplementalVerify = null, checkoutAbsent = null }) {
  if (!isAbsolute(root) || !/^[a-f0-9]{64}$/.test(consumerDigest ?? '')
    || !['admission-v1.json', 'admission-pool-v1.json'].includes(stateName)
    || (supplementalInventory !== null && typeof supplementalInventory !== 'function')
    || (supplementalVerify !== null && typeof supplementalVerify !== 'function')) fail('ADMISSION_CONFIG_INVALID');
  const pathname = join(root, stateName);
  async function protect() {
    if (!protectedRoot) return;
    for (let at = root; ; at = dirname(at)) {
      const stat = await lstat(at);
      if (!stat.isDirectory() || stat.isSymbolicLink() || stat.uid !== 0 || (stat.mode & 0o022)) fail('ADMISSION_ROOT_UNSAFE');
      if (at === '/') return;
    }
  }
  function validate(value, previousDigest = null) {
    if (!value || Object.keys(value).length !== fields.length || fields.some(key => !Object.hasOwn(value, key))
      || value.version !== 1 || !PHASES.has(value.phase)
      || (value.previousActive !== null && !validServices(value.previousActive))
      || (value.phase === 'open' && value.previousActive !== null)
      || (value.phase === 'verified' ? !exactSha(value.verifiedRevision) || value.verifiedRevision !== value.target : value.verifiedRevision !== null)
      || (value.phase === 'open' ? value.operationId !== null || value.target !== null
        : !operation(value.operationId) || !exactSha(value.target))) fail('ADMISSION_STATE_INVALID');
    if (!configDigest(value.consumerDigest) || value.consumerDigest !== consumerDigest
      && value.consumerDigest !== previousDigest) fail('CONSUMER_CONFIG_CHANGED');
    return value;
  }
  async function read({ missing = false, previousDigest = null } = {}) {
    // The migration owner/source/gate binding is global. Historical execution
    // and publication state are inspected only for the resource being used,
    // or in full for a lifecycle drain.
    if (supplementalVerify) await supplementalVerify();
    else if (supplementalInventory) await inventory();
    await protect();
    let file;
    try { file = await open(pathname, constants.O_RDONLY | constants.O_NOFOLLOW | constants.O_NONBLOCK); }
    catch (cause) { if (cause.code === 'ENOENT' && missing) return null;
      const code = cause.code === 'ENOENT' ? 'ADMISSION_STATE_MISSING' : 'ADMISSION_STATE_UNREADABLE';
      throw Object.assign(new Error(code, { cause }), { code }); }
    try {
      const stat = await file.stat();
      if (!stat.isFile() || stat.nlink !== 1 || stat.size > ADMISSION_STATE_BYTES || (stat.mode & 0o077)
        || (protectedRoot && stat.uid !== 0)) fail('ADMISSION_STATE_UNSAFE');
      let value;
      try { value = parseConsumerJson(await file.readFile('utf8')); }
      catch (cause) { throw Object.assign(new Error('ADMISSION_STATE_INVALID', { cause }), { code: 'ADMISSION_STATE_INVALID' }); }
      return validate(value, previousDigest);
    } finally { await file.close(); }
  }
  async function write(value) {
    validate(value); await protect();
    const temporary = `${pathname}.tmp-${randomUUID()}`;
    const file = await open(temporary, constants.O_WRONLY | constants.O_CREAT | constants.O_EXCL | constants.O_NOFOLLOW, 0o600);
    try { await file.writeFile(JSON.stringify(value) + '\n'); await file.sync(); } finally { await file.close(); }
    await rename(temporary, pathname);
    const directory = await open(root, constants.O_RDONLY | constants.O_DIRECTORY | constants.O_NOFOLLOW);
    try { await directory.sync(); } finally { await directory.close(); }
    return value;
  }
  function bound(state, operationId) {
    if (!operation(operationId) || state.phase === 'open' || state.operationId !== operationId) fail('ADMISSION_OPERATION_MISMATCH');
    return state;
  }
  function terminalMatches(record, execution) {
    return record.outcome && execution?.outcome
      && ['BLOCKED', deliveryStatus(record.envelope)].includes(record.outcome.status) && positive(record.outcome.outcomeId)
      && ['status', 'head', 'prNumber', 'outcomeId'].every(key => record.outcome[key] === execution.outcome[key]);
  }
  function prCreationResolved(record) {
    if (record.prIntent === undefined || record.prIntent === null || record.prIntent === false) return true;
    if (record.prIntent !== true) return false;
    if (Object.hasOwn(record, 'prNumber')) return positive(record.prNumber) && record.prNumber === record.outcome?.prNumber;
    // Earlier Writer releases retained prIntent after creation and recorded
    // the observed PR only in the terminal Outcome. Matching terminal journal
    // evidence below, plus the exact published head, resolves that old receipt
    // without changing it or interpreting a pending current intent as complete.
    const outcome = record.outcome;
    return !Object.hasOwn(record, 'controllerLifecycle') && record.envelope.target === 'issue'
      && positive(outcome?.prNumber) && exactSha(outcome.head) && record.publishedHead === outcome.head
      && (outcome.status === 'BLOCKED' ? record.finalHead === null : record.finalHead === outcome.head);
  }
  async function boundJournal(e) {
    const saved = await journal.get(e.runId, e.repository);
    return saved?.version === VERSION && digest(saved.envelope) === digest(e) ? saved : null;
  }
  function appServerDisposition(e, saved) {
    const execution = saved?.execution;
    if (e.backend !== 'app-server') return null;
    if (execution === null && saved.diagnostic) return { child: 'not_started', containment: 'not_required' };
    return execution?.reserved === true && execution.returned === true
      && executionEnded(e, execution) ? terminalObservation(e, execution) : null;
  }
  async function appServerNeedsReconciliation(e) {
    if (e.backend !== 'app-server') return false;
    const saved = await journal.get(e.runId, e.repository);
    // Writer can reserve admission before the controller creates a journal.
    if (!saved) return false;
    if (saved.version !== VERSION || digest(saved.envelope) !== digest(e)) return true;
    // The controller takes this lock before creating the journal. Once a
    // journal exists, only a lock holder can still advance it. A free lock
    // signals reconciliation, regardless of checkpoint or diagnostic state.
    try {
      return journal.withExistingControllerLock ? await journal.withExistingControllerLock(e, () => true) : true;
    } catch (error) {
      if (error.code === 'ATTEMPT_CONTROLLER_BUSY') return false;
      throw error;
    }
  }
  async function classifyReservation(e, active, unknown) {
    (await appServerNeedsReconciliation(e) ? unknown : active).push(e);
  }
  async function contained(record) {
    const e = record.envelope;
    const saved = await boundJournal(e);
    if (!saved || !terminalMatches(record, saved) || record.publicationIntent || !prCreationResolved(record) || record.commentIntent) return null;
    if (saved.execution === null) return { child: 'not_started', containment: 'not_required' };
    const execution = saved.execution;
    if (execution?.reserved !== true || execution.returned !== true || !['started', 'not_started'].includes(execution.child)
      || !executionEnded(e, execution)) return null;
    return terminalObservation(e, execution);
  }
  async function resourceReleased(record) {
    const e = record.envelope;
    const lifecycle = record.controllerLifecycle;
    if (lifecycle?.version === 1 && lifecycle.status === 'complete'
      && ['started', 'not_started'].includes(lifecycle.child)
      && executionEnded(e, lifecycle)) return true;
    const saved = await journal.get(e.runId, e.repository);
    if (!saved || saved.version !== VERSION || digest(saved.envelope) !== digest(e)) return false;
    const execution = saved.execution;
    // The collector persists this receipt before Writer publication. Work
    // remains in the original attempt checkout; publication uncertainty owns
    // its exact effect, rather than the physical runner slot.
    if (execution?.reserved === true && execution.returned === true
      && ['started', 'not_started'].includes(execution.child)
      && executionEnded(e, execution)
      && saved.collection?.preserved === true && exactSha(saved.collection.head)
      && typeof saved.collection.clean === 'boolean') return true;
    // Retained receipts have no new preservation field. Keep their original
    // strong terminal evidence readable without backfilling historical bytes.
    return Boolean(await contained(record));
  }
  function validRecord(record) {
    const e = record?.envelope;
    if (!e || e.version !== VERSION || !positive(e.runId) || !['auto', 'manual'].includes(e.route)
      || !configDigest(e.consumerDigest)) throw Object.assign(new Error('ADMISSION_ATTEMPT_INVALID'), {
      code: 'ADMISSION_ATTEMPT_INVALID', details: { conflictingRunId: e?.runId, repository: e?.repository,
        resource: e?.executionSlot ?? 'primary' } });
    return e;
  }
  async function readResourceEvidence(e, slot, observe) {
    try { return await observe(); }
    catch (error) {
      throw Object.assign(new Error('ADMISSION_RESOURCE_EVIDENCE_UNREADABLE', { cause: error }), {
        code: 'ADMISSION_RESOURCE_EVIDENCE_UNREADABLE',
        details: { conflictingRunId: e.runId, repository: e.repository, resource: slot ?? e.executionSlot ?? 'primary',
          cause: /^[A-Z][A-Z0-9_]{0,100}$/.test(error.code ?? '') ? error.code : 'JOURNAL_UNREADABLE' }
      });
    }
  }
  async function noPredispatchResource(e) {
    return journal && !await journal.get(e.runId, e.repository) && checkoutAbsent && await checkoutAbsent(e);
  }
  async function maintenanceActivity(record) {
    const e = record.envelope;
    const lifecycle = record.controllerLifecycle;
    if (e.attemptId !== `run-${e.runId}` && e.attemptId !== `event-${e.runId}`) return 'unknown';
    // The Writer lock covers all trusted sends. A controller can also work
    // between Writer calls (including collection or handoff after the turn).
    // A held controller lock proves that this attempt can still make progress.
    if (journal.withExistingControllerLock) {
      try { await journal.withExistingControllerLock(e, () => {}); }
      catch (error) {
        if (error.code === 'ATTEMPT_CONTROLLER_BUSY') return 'active';
        if (error.code !== 'ENOENT') throw error;
      }
    }
    const ended = value => ['started', 'not_started'].includes(value?.child) && executionEnded(e, value);
    // The protected Writer receipt binds the original terminal observation
    // to this envelope. A stopped controller's old journal is recovery input.
    if (e.route === 'auto' && !record.admissionBlock && lifecycle?.version === 1 && lifecycle.status === 'complete'
      && (!record.predispatchPending || consumedPredispatchMarker(record))) return ended(lifecycle) ? null : 'unknown';
    const saved = await journal.get(e.runId, e.repository);
    if (saved && (saved.version !== VERSION || digest(saved.envelope) !== digest(e))) return 'unknown';
    if (e.route === 'manual') {
      // Offline manual work has no installation-owned worker. A worker
      // journal or controller receipt on this route contradicts its admission.
      return saved || lifecycle || record.execution ? 'unknown' : null;
    }
    if (record.admissionBlock) return saved || lifecycle ? 'unknown' : null;
    if (record.predispatchPending && !consumedPredispatchMarker(record)
      || record.predispatchRecovery && lifecycle?.status !== 'complete') {
      // The durable predispatch fence proves that the envelope could not
      // launch. A journal or checkout would contradict that boundary.
      const { predispatchRecovery, ...original } = record;
      return (predispatchNoWorkerRecord(original) || Boolean(predispatchRecovery) && completedPredispatchRecovery(record))
        && !saved && checkoutAbsent && await checkoutAbsent(e) ? null : 'unknown';
    }
    const execution = saved?.execution;
    const returned = execution?.reserved === true && execution.returned === true && ended(execution);
    if (lifecycle?.version === 1 && lifecycle.status === 'active') {
      // Writer may already have returned an envelope to a controller that
      // has not created its journal. The reservation must be allowed to drain.
      if (!saved) return 'active';
      return returned ? null : 'unknown';
    }
    if (lifecycle) return 'unknown';
    // Older automatic receipts predate the Writer lifecycle marker.
    return execution === null || returned ? null : 'unknown';
  }
  async function currentInventory({ task, slot, resourceOnly, requireTerminalOutcome, appServerAdmission = false,
    describePending, maintenance = false }) {
    const active = []; const unknown = [];
    const records = describePending ? new Map() : null;
    const rows = store.scan ? await store.scan()
      : (await store.all()).map(record => ({ runId: record?.envelope?.runId, repository: record?.envelope?.repository, record }));
    for (const row of rows) {
      const record = row.record; const identity = record?.envelope ?? row.envelope;
      if (task !== null && row.repository !== undefined && row.repository !== REPOSITORY) continue;
      if (identity && task !== null && identity.issueNumber !== task) continue;
      const invalidPendingSlot = record?.predispatchPending && identity && Object.hasOwn(identity, 'executionSlot')
        && !verifiedPendingLocation(identity, installation).executionSlot;
      const recordError = row.error ?? (invalidPendingSlot ? 'ADMISSION_RESOURCE_IDENTITY_INVALID' : null);
      if (!recordError && identity && slot !== null && (identity.executionSlot ?? 'primary') !== slot) continue;
      if (recordError || !identity) {
        const cause = recordError ?? 'ATTEMPT_ENVELOPE_MISSING';
        throw Object.assign(new Error('ADMISSION_ATTEMPT_INVALID', { cause: row.cause }), { code: 'ADMISSION_ATTEMPT_INVALID',
          observation: { check: 'inventory.record', expected: 'readable native envelope', observed: { runId: row.runId, code: cause } },
          details: { conflictingRunId: row.runId, repository: row.repository, resource: slot, cause } });
      }
      if (appServerAdmission && identity.backend !== 'app-server') continue;
      // A handoff is not evidence of physical runner occupation.
      if (resourceOnly && identity.route === 'manual') continue;
      const e = validRecord(record);
      records?.set(e, record);
      if (maintenance) {
        let activity;
        try { activity = await readResourceEvidence(e, slot, () => maintenanceActivity(record)); }
        catch (error) {
          error.details.inventory = { active: [], unknown: [e.runId] };
          throw error;
        }
        if (activity === 'active') active.push(e);
        else if (activity === 'unknown') unknown.push(e);
        continue;
      }
      // Historical identity remains immutable. Resource/effect eligibility is
      // independent of the current consumer digest or the old Task's status.
      if (e.route === 'manual') {
        if (await manualAttemptHasConflictingActivity(record, { journal })) {
          unknown.push(e);
        }
        continue;
      }
      if (e.route !== 'auto') continue;
      // Production inventory and Writer admission share the publication lock.
      // A pending marker cannot race the live Writer while this snapshot is read.
      if (record.predispatchPending && record.predispatchRecovery) {
        if (!completedPredispatchRecovery(record)
          || !await readResourceEvidence(e, slot, () => noPredispatchResource(e))) unknown.push(e);
        continue;
      }
      if (record.predispatchPending) {
        // Consumption alone retains the slot, but a matching contained
        // execution journal can release the physical resource before the
        // separate task/PR lifecycle and external-effect boundary completes.
        if (resourceOnly && consumedPredispatchMarker(record)
          && await readResourceEvidence(e, slot, () => resourceReleased(record))) continue;
        if (consumedPredispatchMarker(record) && record.controllerLifecycle?.status === 'active' && !record.outcome) {
          await readResourceEvidence(e, slot, () => classifyReservation(e, active, unknown));
          continue;
        }
        const safe = predispatchNoWorkerRecord(record)
          && await readResourceEvidence(e, slot, () => noPredispatchResource(e));
        // A possibly applied DELETE or Outcome publication remains an
        // external-effect boundary even after the physical slot is released.
        // The fresh admission path independently binds the reported ready
        // replacement to its native event and original retirement protocol.
        // Clean Reinstall can load this module against an older retained
        // dependency. Only current fresh admission uses the new export.
        const reportedReplacement = appServerAdmission && predispatch.predispatchReadyReplacementReported(record);
        if (!safe || !resourceOnly && !reportedReplacement
          && (!pendingPredispatchRecord(record) || record.readyConsumption)) unknown.push(e);
        continue;
      }
      if (record.predispatchRecovery) {
        if (!completedPredispatchRecovery(record) || await journal.get(e.runId, e.repository)) unknown.push(e);
        continue;
      }
      if (resourceOnly) {
        const released = await readResourceEvidence(e, slot, async () => {
          // A refusal reserves no worker. Publication-only uncertainty holds its
          // native effect, while contradictory execution evidence holds the slot.
          return record.admissionBlock && !record.controllerLifecycle
            && !await journal.get(e.runId, e.repository) ? true : await resourceReleased(record);
        });
        if (!released) {
          if (activeControllerReservation(record)) await readResourceEvidence(e, slot, () => classifyReservation(e, active, unknown));
          else unknown.push(e);
        }
        continue;
      }
      if (attemptHasPendingPublicationEffects(record) && !activeControllerReservation(record)) {
        unknown.push(e);
        continue;
      }
      if (record.admissionBlock) {
        if (await admissionRefusalHasConflictingActivity(record, { journal })) unknown.push(e);
        continue;
      }
      const recovery = record.prepublicationRecovery;
      if (recovery) {
        const saved = await journal.get(e.runId, e.repository);
        // The historic BLOCKED controller receipt cannot hide a pending or
        // uncertain new publication. Completion has its own exact evidence.
        if (recovery.complete !== true || recovery.handoffProven !== true
          || recovery.binding?.terminal?.journalDigest !== digest(saved)
          || recovery.binding.terminal.controllerDigest !== digest(record.controllerLifecycle ?? null)
          || recovery.publication?.status !== 'PUBLISHED'
          || recovery.publication.publishedHead !== recovery.binding.head
          || recovery.collection?.head !== recovery.binding.head || recovery.collection.clean !== true
          || recovery.outcome?.status !== deliveryStatus(e)
          || recovery.outcome.head !== recovery.binding.head || !positive(recovery.outcome.outcomeId)
          || !positive(recovery.outcome.prNumber) || record.prNumber !== recovery.outcome.prNumber
          || record.prIntent || record.commentIntent || record.lifecycleIntent) unknown.push(e);
        continue;
      }
      const lifecycle = record.controllerLifecycle;
      if (lifecycle) {
        if (lifecycle.version !== 1 || !['active', 'complete'].includes(lifecycle.status)) fail('ADMISSION_ATTEMPT_INVALID');
        if (lifecycle.status === 'complete') {
          const containedChild = ['started', 'not_started'].includes(lifecycle.child)
            && executionEnded(e, lifecycle);
          const safeEffects = !attemptHasPendingPublicationEffects(record)
            && (!record.prIntent || record.prIntent === true && positive(record.prNumber))
            && record.handoffComplete !== false;
          const outcomeSafe = (!requireTerminalOutcome && record.outcome == null) || terminalAdmissionOutcome(record);
          if (!containedChild || !safeEffects || !outcomeSafe) unknown.push(e);
          continue;
        }
        // A terminal record with unknown containment or external mutation is
        // an immediate boundary. A live controller is allowed bounded drain.
        if (record.outcome && !await contained(record)) unknown.push(e);
        else await readResourceEvidence(e, slot, () => classifyReservation(e, active, unknown));
      } else if (!await contained(record)) {
        // Earlier releases did not record the full controller lifecycle. Only
        // their existing matching terminal journal can establish completion.
        unknown.push(e);
      }
    }
    const pending = [...active, ...unknown].flatMap((e, index) => {
      const location = verifiedPendingLocation(e, installation);
      if (!location.repository || !positive(e.issueNumber) || !positive(e.step)
        || e.attemptId !== `run-${e.runId}`) return [];
      const observed = { task: e.issueNumber, step: e.step, runId: e.runId, ...location };
      const record = records?.get(e);
      if (record) {
        observed.inventoryState = index < active.length ? 'active' : 'unknown';
        const lifecycle = record.controllerLifecycle;
        if (lifecycle?.version === 1 && ['active', 'complete'].includes(lifecycle.status)) {
          observed.controllerLifecycle = lifecycle.status;
        }
        observed.outcome = record.outcome == null ? 'absent' : terminalAdmissionOutcome(record) ? 'recorded' : 'unverified';
      }
      return [observed];
    });
    const runIds = records => records.map(e => e.runId).sort((a, b) => a - b);
    const first = active[0] ?? unknown[0];
    const slotConflict = resourceOnly && first ? { slot, runId: first.runId,
      repository: verifiedPendingLocation(first, installation).repository,
      state: active.length ? 'active' : 'unknown' } : undefined;
    return { active: runIds(active), unknown: runIds(unknown), pending, ...(slotConflict ? { slotConflict } : {}) };
  }
  async function inventory({ task = null, slot = null, resourceOnly = false, requireTerminalOutcome = task !== null,
    describePending = false, maintenance = task === null && slot === null && !resourceOnly } = {}) {
    const current = await currentInventory({ task, slot, resourceOnly, requireTerminalOutcome, describePending, maintenance });
    if (!supplementalInventory) return { ...current,
      unknown: [...new Set(current.unknown)].sort((a, b) => a - b) };
    const supplemental = await supplementalInventory({ task, slot, resourceOnly, maintenance });
    if (!supplemental || !['active', 'unknown'].every(key => Array.isArray(supplemental[key])
      && supplemental[key].every(positive))) fail('ADMISSION_ATTEMPT_INVALID');
    return { ...current, pending: [...current.pending, ...(supplemental.pending ?? [])],
      ...(!current.slotConflict && supplemental.slotConflict ? { slotConflict: supplemental.slotConflict } : {}),
      ...Object.fromEntries(['active', 'unknown'].map(key =>
      [key, [...new Set([...current[key], ...supplemental[key]])].sort((a, b) => a - b)])) };
  }
  async function requireIdle() {
    const pending = await inventory();
    if (pending.active.length || pending.unknown.length) throw Object.assign(new Error('ADMISSION_NOT_DRAINED'), {
      code: 'ADMISSION_NOT_DRAINED', details: { inventory: pending } });
  }
  return {
    // The retained SERIAL reader has already authenticated its sealed gate
    // and envelope set with the original source before invoking this read.
    async inspectMaintenance() { return inventory({ describePending: true }); },
    async initialize() {
      const existing = await read({ missing: true });
      return existing ?? write({ version: 1, consumerDigest, phase: 'open', operationId: null, target: null, previousActive: null, verifiedRevision: null });
    },
    read,
    async assertOpen() { if ((await read()).phase !== 'open') fail('ADMISSION_QUIESCED'); },
    async assertAppServerAttemptsSettled(task) {
      if (!positive(task)) fail('AUTHORITY_ADMISSION_INVALID');
      if (supplementalVerify) await supplementalVerify();
      const pending = await currentInventory({ task, slot: null, resourceOnly: false, requireTerminalOutcome: false, appServerAdmission: true });
      if (pending.active.length || pending.unknown.length) throw Object.assign(new Error('PRIOR_EXECUTION_UNRESOLVED'),
        { code: 'PRIOR_EXECUTION_UNRESOLVED', details: { task, ...pending } });
    },
    async assertTaskComplete(task) {
      if (!positive(task)) fail('AUTHORITY_ADMISSION_INVALID');
      const pending = await inventory({ task });
      if (pending.active.length || pending.unknown.length) throw Object.assign(new Error('PRIOR_EXECUTION_UNRESOLVED'),
        { code: 'PRIOR_EXECUTION_UNRESOLVED', details: { task, ...pending } });
    },
    async assertSlotComplete(slot) {
      if (!/^[a-z][a-z0-9-]{0,31}$/.test(slot ?? '')) fail('EXECUTION_SLOT_INVALID');
      const pending = await inventory({ slot, resourceOnly: true });
      if (pending.active.length || pending.unknown.length) throw Object.assign(new Error('EXECUTION_SLOT_UNAVAILABLE'),
        { code: 'EXECUTION_SLOT_UNAVAILABLE', details: { resource: slot, ...pending } });
    },
    async reserve() { await this.assertOpen(); return { version: 1, status: 'active' }; },
    async quiesce({ operationId, target }) {
      if (!operation(operationId) || !exactSha(target)) fail('ADMISSION_OPERATION_INVALID');
      const state = await read();
      if (state.phase !== 'open') {
        bound(state, operationId);
        if (state.target !== target) fail('ADMISSION_TARGET_MISMATCH');
        return state;
      }
      return write({ ...state, phase: 'quiesced', operationId, target, previousActive: null });
    },
    async status({ operationId } = {}) {
      const state = await read(); if (operationId !== undefined) bound(state, operationId);
      return { ...state, ...await inventory({ describePending: true }) };
    },
    async preflightConsumerTransition({ desiredDigest }) {
      if (!configDigest(desiredDigest)) fail('ADMISSION_CONFIG_INVALID');
      const state = await read();
      const consumerChange = desiredDigest !== state.consumerDigest;
      const pending = await inventory({ describePending: true });
      const active = [...new Set(pending.active)].sort((a, b) => a - b);
      const unknown = [...new Set(pending.unknown)].sort((a, b) => a - b);
      return { currentDigest: state.consumerDigest, desiredDigest, consumerChange,
        phase: state.phase, operationId: state.operationId, target: state.target,
        active, unknown, ...(pending.pending.length ? { pending: pending.pending.slice(0, 20) } : {}), eligible: unknown.length === 0 };
    },
    async drained({ operationId }) {
      const state = bound(await read(), operationId);
      if (!['quiesced', 'drained'].includes(state.phase)) fail('ADMISSION_PHASE_INVALID');
      const pending = await inventory();
      if (pending.unknown.length) throw Object.assign(new Error('ADMISSION_DRAIN_UNKNOWN'), {
        code: 'ADMISSION_DRAIN_UNKNOWN', observation: { check: 'drain.unknown', expected: [], observed: pending.unknown }, details: { inventory: pending } });
      if (pending.active.length) return { ...state, ...pending, drained: false };
      return { ...await write({ ...state, phase: 'drained' }), ...pending, drained: true };
    },
    async checkConsumerTransition({ operationId, target }) {
      const state = bound(await read(), operationId);
      if (!exactSha(target) || state.target !== target) fail('ADMISSION_TARGET_MISMATCH');
      if (!['drained', 'applying'].includes(state.phase)) fail('ADMISSION_PHASE_INVALID');
      await requireIdle();
      return { operationId, target, previousDigest: state.consumerDigest };
    },
    async transitionConsumer({ operationId, previousDigest, target }) {
      if (!configDigest(previousDigest)) fail('ADMISSION_CONFIG_INVALID');
      const state = bound(await read({ previousDigest }), operationId);
      if (!exactSha(target) || state.target !== target) fail('ADMISSION_TARGET_MISMATCH');
      if (!['drained', 'applying'].includes(state.phase)) fail('ADMISSION_PHASE_INVALID');
      await requireIdle();
      // The caller holds the existing Writer mutex continuously from the old
      // precheck through consumer publication. Attempts and journals stay intact.
      return state.consumerDigest === consumerDigest ? state : write({ ...state, consumerDigest });
    },
    async phase({ operationId, phase, revision }) {
      const state = bound(await read(), operationId);
      if (phase === 'verified' && !exactSha(revision)) fail('ADMISSION_VERIFIED_REVISION_REQUIRED');
      if (phase === 'verified' && revision !== state.target) fail('ADMISSION_TARGET_MISMATCH');
      if (phase !== 'verified' && revision !== undefined) fail('ADMISSION_OPERATION_INVALID');
      if (phase === state.phase) {
        if (phase === 'verified' && revision !== state.verifiedRevision) fail('ADMISSION_TARGET_MISMATCH');
        return state;
      }
      if (!(phase === 'applying' && ['drained', 'recovery-required'].includes(state.phase))
        && !(phase === 'verified' && ['applying', 'drained'].includes(state.phase))
        && !(phase === 'recovery-required' && state.phase !== 'open')) fail('ADMISSION_PHASE_INVALID');
      return write({ ...state, phase, verifiedRevision: phase === 'verified' ? revision : null });
    },
    async snapshot({ operationId, services }) {
      const state = bound(await read(), operationId);
      if (!validServices(services)) fail('ADMISSION_SNAPSHOT_INVALID');
      // Recovery may observe a service that a failed activation stopped. Keep
      // the original intent instead of treating that failure as intentional.
      if (state.previousActive !== null) return state;
      if (state.phase !== 'applying') fail('ADMISSION_PHASE_INVALID');
      return write({ ...state, previousActive: structuredClone(services) });
    },
    async recoveryTarget({ operationId, target }) {
      const state = bound(await read(), operationId);
      if (state.phase !== 'recovery-required') fail('ADMISSION_PHASE_INVALID');
      if (!exactSha(target)) fail('ADMISSION_OPERATION_INVALID');
      await requireIdle();
      // Only an explicitly authorized root recovery may select an accepted
      // rollback revision. Preserve the operation's original activity intent.
      return state.target === target ? state : write({ ...state, target });
    },
    async resume({ operationId }) {
      const state = bound(await read(), operationId);
      if (state.phase !== 'verified') fail('ADMISSION_VERIFICATION_REQUIRED');
      await requireIdle();
      return write({ ...state, phase: 'open', operationId: null, target: null, previousActive: null, verifiedRevision: null });
    },
    async reconcileAppServer({ runId, task, step, settle, checkRun, inspect, beforeSettle }) {
      if (supplementalVerify) await supplementalVerify();
      await protect();
      const record = await store.get(runId);
      const e = validRecord(record);
      if (e.repository !== REPOSITORY || e.consumerDigest !== consumerDigest || e.attemptId !== `run-${runId}`
        || e.issueNumber !== task || e.step !== step || e.route !== 'auto' || e.backend !== 'app-server'
        || record.admissionBlock || record.predispatchRecovery || record.prepublicationRecovery
        || record.predispatchPending && !consumedPredispatchMarker(record)
        || record.controllerLifecycle?.version !== 1) fail('APP_SERVER_SETTLEMENT_BINDING_CHANGED');
      const report = evidence => ({ runId, task, step, attemptId: e.attemptId, child: evidence.child,
        containment: evidence.containment, threadId: evidence.appServer.threadId,
        turnId: evidence.appServer.turnId, latestTurnId: evidence.appServer.latestTurnId ?? evidence.appServer.turnId,
        publicationPending: attemptHasPendingPublicationEffects(record)
          || record.prIntent === true && !positive(record.prNumber) || record.handoffComplete === false,
        outcomePresent: terminalAdmissionOutcome(record), settled: record.controllerLifecycle.status === 'complete' });
      if (record.controllerLifecycle.status === 'complete' && record.controllerLifecycle.appServer
        && executionEnded(e, record.controllerLifecycle)) return report(record.controllerLifecycle);
      if (record.controllerLifecycle.status !== 'active') fail('APP_SERVER_SETTLEMENT_BINDING_CHANGED');
      return journal.withExistingControllerLock(e, async () => {
        await checkRun(e);
        const saved = await boundJournal(e);
        if (!saved?.execution?.appServer || saved.execution.reserved !== true || record.outcome || saved.outcome)
          fail('APP_SERVER_SETTLEMENT_EVIDENCE_MISSING');
        const execution = await inspect(e, saved.execution.appServer);
        if (execution.child !== 'started' || !executionEnded(e, execution)
          || saved.execution.returned === true && (!executionEnded(e, saved.execution)
            || saved.execution.child !== execution.child || saved.execution.containment !== execution.containment
            || saved.execution.appServer.latestTurnId !== undefined
              && saved.execution.appServer.latestTurnId !== execution.appServer.latestTurnId))
          fail('APP_SERVER_SETTLEMENT_EVIDENCE_CHANGED');
        if (digest(await boundJournal(e)) !== digest(saved)) fail('APP_SERVER_SETTLEMENT_EVIDENCE_CHANGED');
        await checkRun(e);
        const evidence = terminalObservation(e, execution);
        if (settle) {
          await beforeSettle?.(e);
          record.controllerLifecycle = { version: 1, status: 'complete', ...evidence, recoveredFrom: 'native-inspection' };
          delete record.predispatchPending;
          await store.put(runId, record);
        }
        return report(evidence);
      });
    },
    async complete({ runId, attemptId }) {
      if (supplementalVerify) await supplementalVerify();
      await protect();
      if (!positive(runId)) fail('RUN_ID_INVALID');
      const record = await store.get(runId); const e = validRecord(record);
      if (e.consumerDigest !== consumerDigest) fail('CONSUMER_CONFIG_CHANGED');
      if (e.attemptId !== attemptId || e.route !== 'auto' || record.admissionBlock) fail('ATTEMPT_NOT_ADMITTED');
      if (record.predispatchRecovery) {
        if (!completedPredispatchRecovery(record) || await journal.get(e.runId, e.repository)) fail('ADMISSION_COMPLETION_UNKNOWN');
        return { complete: true };
      }
      const lifecycle = record.controllerLifecycle;
      if (lifecycle && (lifecycle.version !== 1 || !['active', 'complete'].includes(lifecycle.status))) fail('ADMISSION_ATTEMPT_INVALID');
      if (lifecycle?.status === 'complete' && !record.predispatchPending) return { complete: true };
      let evidence;
      if (lifecycle?.status === 'complete' && consumedPredispatchMarker(record)) {
        evidence = await contained(record);
        if (!evidence) {
          if (record.prepublicationRecovery) return { complete: true };
          fail('ADMISSION_COMPLETION_UNKNOWN');
        }
      }
      if (!evidence && e.backend === 'app-server' && !record.outcome) {
        const saved = await boundJournal(e);
        if (!saved?.outcome) evidence = appServerDisposition(e, saved);
      }
      if (!evidence) evidence = await contained(record);
      if (!evidence) fail('ADMISSION_COMPLETION_UNKNOWN');
      if (record.predispatchPending && !consumedPredispatchMarker(record)) fail('ADMISSION_COMPLETION_UNKNOWN');
      // This older receipt is already complete through its matching terminal
      // journal. Adding only lifecycle metadata would lose the legacy binding
      // on the next inventory; preserve both trusted receipts unchanged.
      if (!Object.hasOwn(record, 'controllerLifecycle') && record.prIntent === true && !Object.hasOwn(record, 'prNumber')) return { complete: true };
      if (lifecycle?.status !== 'complete') record.controllerLifecycle = { version: 1, status: 'complete', ...evidence };
      delete record.predispatchPending;
      await store.put(runId, record);
      return { complete: true };
    }
  };
}
