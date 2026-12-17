import { CONSUMER, CONSUMER_DIGEST, INSTALLATION_CONSUMER } from '../../consumer/consumer.mjs';
import { assertRootConsumer, parseConsumerJson, resolveExecutionConsumer, selectRepositoryConsumer } from '../../consumer/consumer-config.mjs';
import { realpathSync } from 'node:fs';
import { lstat } from 'node:fs/promises';
import { dirname, join, sep } from 'node:path';
import { fileURLToPath } from 'node:url';
import { promisify } from 'node:util';
import { execFile } from 'node:child_process';
import { performance } from 'node:perf_hooks';
import { setTimeout } from 'node:timers/promises';
import { createAttemptStore, createPublicationStore } from './attempt-store.mjs';
import { createAdmissionControl, terminalAdmissionOutcome, activeControllerReservation, preAdmissionRefusalHasNoPendingEffects, verifiedPendingLocation, ADMISSION_STATE_BYTES } from './admission-control.mjs';
import { createSlotJournal } from './slot-journal.mjs';
import { manualAttemptHasNoPendingEffects, attemptHasPendingPublicationEffects } from './execution-effects.mjs';
import { fail, positive, validateEnvelope } from './execution-contract.mjs';
import { recordHostFailure } from './host-failure-diagnostic.mjs';
import { traceConsumerTransition } from './transition-timing.mjs';
import { inspectAppServerSettlement } from './app-server.mjs';
import { createGithubApi } from './github-api.mjs';
import { withStoreLock } from './store-lock.mjs';
import { assertPredispatchTargetCompatible } from './predispatch-target-compatibility.mjs';
import { retireDeveloperCredentialLease } from './developer-credential-operations.mjs';
import { developerPublication } from './execution-completion.mjs';

const exec = promisify(execFile);
// Inventory receives protected store records. Their original repository and
// slot locate evidence, but do not authorize execution in this process.
export async function retainedCheckoutAbsent(envelope, installation = INSTALLATION_CONSUMER) {
  const { repository, executionSlot, runId, attemptId, route } = envelope ?? {};
  if (typeof repository !== 'string' || !positive(runId) || attemptId !== `run-${runId}` || route !== 'auto')
    fail('ADMISSION_RESOURCE_IDENTITY_INVALID');
  if (Object.hasOwn(envelope, 'executionSlot')
    && (typeof executionSlot !== 'string' || !/^[a-z][a-z0-9-]{0,31}$/.test(executionSlot)))
    fail('ADMISSION_RESOURCE_IDENTITY_INVALID');
  const selected = selectRepositoryConsumer(installation, repository);
  // The protected original envelope retains the backend's selected workspace
  // even while assessing a later installation configuration.
  const base = envelope.backend === 'app-server' ? envelope.appServerTarget.workspaceRoot
    : resolveExecutionConsumer(installation, executionSlot).paths.workRoot;
  const root = envelope.backend === 'app-server' ? base : resolveExecutionConsumer(selected, executionSlot).paths.workRoot;
  if (root !== base && !root.startsWith(base + sep)) fail('ADMISSION_RESOURCE_IDENTITY_INVALID');
  const parents = [root];
  while (parents[0] !== base) parents.unshift(dirname(parents[0]));
  try {
    for (const parent of parents) {
      if (!(await lstat(parent)).isDirectory()) fail('ADMISSION_CHECKOUT_ROOT_UNSAFE');
    }
    await lstat(join(root, attemptId));
    return false;
  } catch (error) {
    if (error.code === 'ENOENT') return true;
    throw error;
  }
}
const commands = {
  initialize: [], status: ['operation?'], quiesce: ['operation', 'target', 'target-source?'],
  drain: ['operation', 'timeout'], 'drain-check': ['operation'],
  phase: ['operation', 'phase', 'revision?', 'target-source?'], resume: ['operation', 'target-source?'], snapshot: ['operation'],
  'recovery-target': ['operation', 'target', 'target-source?'],
  'inspect-app-server-settlement': ['run', 'task', 'step'],
  'settle-app-server': ['run', 'task', 'step'],
  'consumer-transition-preflight': ['desired-digest'],
  'consumer-transition-check': ['operation', 'revision'],
  'consumer-transition': ['operation', 'previous-digest', 'revision']
};
export function parseAdmissionArguments(args) {
  const [command, ...values] = args; const allowed = commands[command];
  if (!allowed || values.length % 2) fail('ADMISSION_ARGUMENTS_INVALID');
  const options = {};
  for (let i = 0; i < values.length; i += 2) {
    const key = values[i].replace(/^--/, '');
    const storedKey = key === 'target-source' ? 'targetSource' : key === 'operation' ? 'operationId' : key === 'previous-digest' ? 'previousDigest'
      : key === 'desired-digest' ? 'desiredDigest' : key;
    if (values[i] !== `--${key}` || !allowed.some(name => name.replace(/\?$/, '') === key) || Object.hasOwn(options, storedKey)) fail('ADMISSION_ARGUMENTS_INVALID');
    options[storedKey] = values[i + 1];
  }
  for (const name of allowed.filter(name => !name.endsWith('?'))) {
    if (options[name === 'operation' ? 'operationId' : name === 'previous-digest' ? 'previousDigest'
      : name === 'desired-digest' ? 'desiredDigest' : name] === undefined) fail('ADMISSION_ARGUMENTS_INVALID');
  }
  if (['inspect-app-server-settlement', 'settle-app-server'].includes(command)) {
    for (const name of ['run', 'task', 'step']) {
      if (!/^[1-9][0-9]{0,15}$/.test(options[name]) || !positive(Number(options[name]))) fail('ADMISSION_ARGUMENTS_INVALID');
      options[name] = Number(options[name]);
    }
  }
  if (command === 'drain') {
    if (!/^[1-9][0-9]{0,3}$/.test(options.timeout) || Number(options.timeout) > 3600) fail('ADMISSION_TIMEOUT_INVALID');
    options.timeout = Number(options.timeout);
  }
  if (command === 'consumer-transition-preflight' && !/^[a-f0-9]{64}$/.test(options.desiredDigest)) fail('ADMISSION_CONFIG_INVALID');
  return { command, options };
}
// Retained runtimes own their original containment/source interpretation. This
// adds current publication-effect checks without changing that historical code.
export async function supplementOriginalInventory(inventory, records, { journal, task = null } = {}) {
  const unknown = new Set(inventory.unknown);
  for (const record of records) {
    const e = record.envelope;
    if (task !== null && e.issueNumber !== task) continue;
    if (e.route === 'manual') {
      // Original source owns original result semantics. Current source only
      // checks independent operational effects; it does not decode v3 again.
      const untouched = record.admissionBlock || e.admissionBlock
        ? await preAdmissionRefusalHasNoPendingEffects(record, { journal })
        : manualAttemptHasNoPendingEffects(record) && !await journal.get(e.runId, e.repository);
      if (untouched) unknown.delete(e.runId);
      else if (unknown.has(e.runId) || !terminalAdmissionOutcome(record)
        || attemptHasPendingPublicationEffects(record) || record.handoffComplete === false
        || ['controllerLifecycle', 'prepublicationRecovery', 'publicationRecoveries', 'collection', 'execution']
          .some(key => Boolean(record[key]))
        || await journal.get(e.runId, e.repository)) unknown.add(e.runId);
    } else if (e.route === 'auto' && (attemptHasPendingPublicationEffects(record) && !activeControllerReservation(record)
      || record.controllerLifecycle?.status === 'complete' && !terminalAdmissionOutcome(record))) unknown.add(e.runId);
  }
  return { ...inventory, unknown: [...unknown].sort((a, b) => a - b) };
}

export async function invokeTargetCheckedAdmission(admission, name, args, records, proofOptions = {}) {
  if (['quiesce', 'recoveryTarget', 'resume'].includes(name)
    || name === 'phase' && ['applying', 'verified'].includes(args[0]?.phase)) {
    const target = args[0]?.target ?? (await admission.read()).target;
    await assertPredispatchTargetCompatible({ records: await records(), target,
      sourceRoot: args[0]?.targetSource ?? null, ...proofOptions });
  }
  return admission[name](...args);
}
export function installedAdmissionControl() {
  // Keep the synchronous factory interface used by the protected Writer. Each
  // async action revalidates the protected migration context and whole stores;
  // a previously observed receipt cannot hide later changes before admission.
  const methods = ['initialize', 'read', 'assertOpen', 'assertAppServerAttemptsSettled', 'assertTaskComplete', 'assertSlotComplete',
    'reserve', 'quiesce', 'status', 'drained', 'phase', 'snapshot', 'recoveryTarget', 'resume', 'complete',
    'preflightConsumerTransition', 'checkConsumerTransition', 'transitionConsumer', 'reconcileAppServer'];
  return Object.fromEntries(methods.map(name => [name, async (...args) => {
    const invoke = (admission, records) => invokeTargetCheckedAdmission(admission, name, args, records);
    const { loadSerialPoolCompatibility, verifySerialPoolCompatibility, createCompatibilityStore, invokeOriginalReader } =
      await import('./serial-pool-compatibility.mjs');
    const compatibility = await loadSerialPoolCompatibility({ consumer: CONSUMER,
      ...(name === 'transitionConsumer' ? { consumerTransition: args[0] } : {}) });
    if (!compatibility) {
      const originalStore = createPublicationStore(`${CONSUMER.paths.claimRoot}/publication-v2`);
      const admission = createAdmissionControl({ root: CONSUMER.paths.claimRoot, consumerDigest: CONSUMER_DIGEST,
        store: originalStore, journal: createSlotJournal(originalStore), checkoutAbsent: retainedCheckoutAbsent });
      return invoke(admission, () => originalStore.all());
    }
    const originalStore = createAttemptStore(compatibility.original.storeRoot, { repository: compatibility.receipt.repository });
    const currentStore = createPublicationStore(compatibility.current.storeRoot);
    const composite = createCompatibilityStore({ compatibility, currentStore, originalStore });
    let records;
    const compositeRecords = () => records ??= composite.all();
    const currentJournal = createSlotJournal(currentStore);
    const originalJournalRoot = compatibility.root === '/' ? compatibility.originalConsumer.paths.attemptRoot
      : `${compatibility.root}${compatibility.originalConsumer.paths.attemptRoot}`;
    const originalJournal = createAttemptStore(originalJournalRoot, { repository: compatibility.receipt.repository });
    const admission = createAdmissionControl({ root: CONSUMER.paths.claimRoot, consumerDigest: CONSUMER_DIGEST,
      stateName: 'admission-pool-v1.json', store: currentStore, journal: currentJournal, checkoutAbsent: retainedCheckoutAbsent,
      supplementalVerify: async () => {
        await verifySerialPoolCompatibility(compatibility, { privateChecks: true });
      },
      supplementalInventory: async ({ task, slot, resourceOnly, maintenance }) => {
        if (maintenance) return invokeOriginalReader(compatibility, { operation: 'inventory', maintenance });
        const records = task === null && slot === null ? await compositeRecords() : null;
        const inventory = await invokeOriginalReader(compatibility, { operation: 'inventory', task, slot, resourceOnly });
        if (task !== null && CONSUMER.repository !== compatibility.receipt.repository) return { active: [], unknown: [] };
        if (resourceOnly) {
          const runId = inventory.active[0] ?? inventory.unknown[0];
          return { ...inventory, ...(runId ? { slotConflict: { slot, runId, repository: compatibility.receipt.repository,
            state: inventory.active.length ? 'active' : 'unknown' } } : {}) };
        }
        const originalRecords = (records ?? await compositeRecords()).filter(record =>
          record.envelope.repository === compatibility.receipt.repository
          && compatibility.receipt.original.runs.some(run => run.runId === record.envelope.runId));
        return supplementOriginalInventory(inventory, originalRecords, { journal: originalJournal, task });
      } });
    return invoke(admission, compositeRecords);
  }]));
}
export async function readAdmissionSnapshot(input = process.stdin) {
  let size = 0; const chunks = [];
  for await (const value of input) {
    const chunk = Buffer.from(value); size += chunk.length;
    if (size > ADMISSION_STATE_BYTES) fail('ADMISSION_SNAPSHOT_TOO_LARGE');
    chunks.push(chunk);
  }
  try { return parseConsumerJson(Buffer.concat(chunks).toString('utf8')); }
  catch { fail('ADMISSION_SNAPSHOT_INVALID'); }
}
function boundedPending(values, installation) {
  return Array.isArray(values) ? values.filter(item => [item?.task, item?.step, item?.runId].every(positive)).slice(0, 20)
    .map(item => ({ task: item.task, step: item.step, runId: item.runId, ...verifiedPendingLocation(item, installation) })) : undefined;
}

export async function drainAdmission({ operationId, timeout }, { snapshot, wait = setTimeout,
  now = () => performance.now(), reportProgress = () => {}, installation = INSTALLATION_CONSUMER } = {}) {
  const started = now(); const deadline = started + timeout * 1000;
  let nextProgress = started; let previous;
  const report = (value, reason) => {
    const count = values => Array.isArray(values) && values.length <= 10000 ? values.length : null;
    const identities = (boundedPending(value.pending, installation) ?? []).map(item => {
      const suffix = item.repository ? `[repository=${item.repository}${item.executionSlot ? `;slot=${item.executionSlot}` : ''}]` : '';
      return `Task-${item.task}/Step-${item.step}/run-${item.runId}${suffix}`;
    });
    // Configured long repository names must not overflow the transport's line
    // bound. Counts still report the whole inventory when identities are capped.
    const bounded = []; let bytes = 0;
    for (const identity of identities) {
      bytes += Buffer.byteLength(identity) + 1;
      if (bytes > 3500) break;
      bounded.push(identity);
    }
    const pending = bounded.join(',');
    reportProgress({ phase: 'drain', active: count(value.active), unknown: count(value.unknown), pending: pending || 'none', reason,
      elapsedSeconds: Math.min(timeout, Math.max(0, Math.floor((now() - started) / 1000))) });
  };
  while (true) {
    let value;
    try { value = await snapshot(operationId, Math.max(1, Math.ceil(deadline - now()))); }
    catch (error) {
      report(error.details?.inventory ?? {}, error.code === 'ADMISSION_DRAIN_UNKNOWN' ? 'inventory-unknown' : 'lock-or-inventory-unavailable');
      throw error;
    }
    const identity = JSON.stringify([value.active, value.unknown, value.pending]);
    if (value.drained === true) { report(value, 'drained'); return value; }
    if (identity !== previous || now() >= nextProgress) {
      report(value, Array.isArray(value.active) ? 'waiting-for-controllers' : 'lock-or-inventory-unavailable');
      previous = identity; nextProgress = now() + 30000;
    }
    if (now() >= deadline) throw Object.assign(new Error('ADMISSION_DRAIN_TIMEOUT'), {
      code: 'ADMISSION_DRAIN_TIMEOUT', observation: { check: 'drain.deadline', expected: { drained: true, timeoutSeconds: timeout },
        observed: { drained: value.drained, active: value.active, unknown: value.unknown } }, details: { inventory: value, elapsedSeconds: timeout } });
    await wait(Math.min(1000, deadline - now()));
  }
}

export async function readDrainSnapshot(operationId, remaining, { execute = exec } = {}) {
  try {
    const result = await execute('/usr/bin/flock', ['-w', '1', `${CONSUMER.paths.claimRoot}/publication-v2.lock`,
      '/usr/bin/node', fileURLToPath(import.meta.url), 'drain-check', '--operation', operationId],
    { env: { RELAY_CONSUMER_CONFIG: process.env.RELAY_CONSUMER_CONFIG, RELAY_REPOSITORY: CONSUMER.repository, PATH: '/usr/bin:/bin', LANG: 'C', LC_ALL: 'C' },
      // A retained-history inventory can exceed five seconds. Bound the full
      // locked observation by the remaining drain deadline, not a shorter poll.
      timeout: remaining, maxBuffer: 1024 * 1024 });
    return JSON.parse(result.stdout);
  } catch (error) {
    let payload;
    // A failed primary recorder can emit an independent fallback line before
    // the fixed final helper envelope. Keep its original native stop code.
    try { payload = JSON.parse(String(error.stderr ?? '').trim().split('\n').at(-1)); }
    catch { /* flock contention and malformed helper output have no envelope */ }
    if (/^[A-Z][A-Z0-9_]{0,79}$/.test(typeof payload?.code === 'string' ? payload.code : '')) throw Object.assign(new Error(payload.code, { cause: error }), { code: payload.code, details: payload.details });
    if (error.code === 1 && !error.stdout && !error.stderr) return { drained: false };
    throw Object.assign(new Error('ADMISSION_DRAIN_STATUS_UNAVAILABLE', { cause: error }), { code: 'ADMISSION_DRAIN_STATUS_UNAVAILABLE' });
  }
}
// The workflow is liveness evidence for the original controller. Native
// containment and publication completeness are checked separately.
export async function assertOriginalWorkflowCompleted(e, api = createGithubApi({ signal: AbortSignal.timeout(10_000) })) {
  let run;
  try { run = await api.get(`/actions/runs/${e.runId}`); }
  catch (cause) {
    throw Object.assign(new Error('APP_SERVER_ORIGINAL_WORKFLOW_UNAVAILABLE', { cause }),
      { code: 'APP_SERVER_ORIGINAL_WORKFLOW_UNAVAILABLE' });
  }
  const event = e.transport === 'label' ? (e.target === 'issue' ? 'issues' : 'pull_request_target') : 'workflow_dispatch';
  if (run?.id !== e.runId || run.repository?.full_name !== e.repository || run.path !== CONSUMER.routingWorkflow
    || run.actor?.login !== CONSUMER.owner || run.triggering_actor && run.triggering_actor.login !== CONSUMER.owner
    || run.event !== event || event !== 'pull_request_target' && run.head_branch !== CONSUMER.baseBranch
    || run.run_attempt !== 1 || run.status !== 'completed' || !run.conclusion) fail('APP_SERVER_ORIGINAL_WORKFLOW_UNVERIFIED');
}

export async function main(args = process.argv.slice(2)) {
  if (process.getuid?.() !== 0) fail('FIXED_ROOT_ADMISSION_REQUIRED');
  assertRootConsumer(process.env.RELAY_CONSUMER_CONFIG);
  const { command, options } = parseAdmissionArguments(args);
  if (command === 'drain') {
    // Each snapshot has the same lock as admission and final Writer release.
    // Never hold that lock during the wait: admitted controllers must finish.
    return drainAdmission(options, {
      reportProgress: value => process.stderr.write(`ADMISSION_DRAIN_PROGRESS phase=${value.phase} active=${value.active ?? 'UNAVAILABLE'} unknown=${value.unknown ?? 'UNAVAILABLE'} elapsedSeconds=${value.elapsedSeconds} pending=${value.pending} reason=${value.reason}\n`),
      snapshot: readDrainSnapshot });
  }
  const admission = installedAdmissionControl();
  if (['inspect-app-server-settlement', 'settle-app-server'].includes(command)) {
    // Also callable from an independently accepted protected source before the
    // blocked installation can Apply it. Use the existing Writer mutex.
    return withStoreLock(join(CONSUMER.paths.claimRoot, 'publication-v2.lock'), () =>
      admission.reconcileAppServer({ runId: options.run, task: options.task, step: options.step,
        settle: command === 'settle-app-server', checkRun: assertOriginalWorkflowCompleted,
        inspect: (e, checkpoint) => inspectAppServerSettlement(validateEnvelope(e), checkpoint),
        beforeSettle: e => developerPublication(e) && retireDeveloperCredentialLease(e,
          createAttemptStore(join(CONSUMER.paths.claimRoot, 'developer-credentials', e.repository))) }),
    { protectedWriter: true, busyCode: 'APP_SERVER_SETTLEMENT_WRITER_BUSY' });
  }
  // Preserve the existing one-envelope stderr contract for ordinary helper
  // callers. The trusted publisher opts into the bounded timing stream.
  const trace = action => process.env.RELAY_TRANSITION_TRACE === '1' ? traceConsumerTransition(action) : action();
  if (command === 'drain-check') return admission.drained(options);
  if (command === 'snapshot') return admission.snapshot({ ...options, services: await readAdmissionSnapshot() });
  if (command === 'recovery-target') return admission.recoveryTarget(options);
  if (command === 'consumer-transition-preflight') return trace(() => admission.preflightConsumerTransition(options));
  if (command === 'consumer-transition-check') return trace(() => admission.checkConsumerTransition({ operationId: options.operationId, target: options.revision }));
  if (command === 'consumer-transition') return trace(() => admission.transitionConsumer({
    operationId: options.operationId, previousDigest: options.previousDigest, target: options.revision }));
  return admission[command](options);
}
export function admissionCliFailure(error, command, diagnosticStore) {
  const code = /^[A-Z][A-Z0-9_]{0,79}$/.test(error?.code ?? '') ? error.code : 'ADMISSION_FAILED';
  const operation = Object.hasOwn(commands, command ?? '') ? command : 'command';
  const inventory = error?.details?.inventory;
  const ids = value => Array.isArray(value) && value.length <= 10_000 && value.every(positive) ? value : undefined;
  const safeInventory = inventory ? { active: ids(inventory.active), unknown: ids(inventory.unknown),
    pending: boundedPending(inventory.pending, INSTALLATION_CONSUMER) } : undefined;
  const active = safeInventory?.active?.length;
  const unknown = safeInventory?.unknown?.length;
  const seconds = error?.details?.elapsedSeconds;
  const drain = ['ADMISSION_DRAIN_TIMEOUT', 'ADMISSION_DRAIN_UNKNOWN', 'ADMISSION_DRAIN_STATUS_UNAVAILABLE'].includes(code)
    ? { active, unknown, ...(Number.isInteger(seconds) && seconds > 0 && seconds <= 3600 ? { seconds } : {}) } : undefined;
  const reason = {
    ADMISSION_ARGUMENTS_INVALID: 'The arguments did not satisfy the selected command contract.',
    ADMISSION_DRAIN_TIMEOUT: drain?.seconds ? `The drain deadline expired after ${drain.seconds} seconds.` : 'The drain deadline expired.',
    ADMISSION_DRAIN_UNKNOWN: 'One or more original workers could not be proved contained. Inspect the reported runs and settle their original attempts.',
    ADMISSION_DRAIN_STATUS_UNAVAILABLE: 'The drain could not read a verified controller inventory.',
    ADMISSION_NOT_DRAINED: 'The operation could interrupt a live controller or replace a runtime without verified worker containment. Inspect the reported runs and wait for live work or settle the original attempt.',
    ADMISSION_RESOURCE_EVIDENCE_UNREADABLE: 'The original runner evidence or controller lock could not be verified. Inspect the reported run and its protected evidence before retrying.',
    ADMISSION_OPERATION_MISMATCH: 'The supplied operation does not match the retained gate operation.',
    APP_SERVER_ORIGINAL_WORKFLOW_UNAVAILABLE: 'The exact original workflow could not be read from GitHub.',
    APP_SERVER_ORIGINAL_WORKFLOW_UNVERIFIED: 'The exact original first workflow attempt is not proven terminal.',
    APP_SERVER_SETTLEMENT_TIMEOUT: 'The bounded native inspection expired before settlement could be proven.',
    APP_SERVER_SETTLEMENT_UNPROVEN: 'Native turn, descendant, goal, queue or background process containment is unverified.',
    APP_SERVER_SETTLEMENT_EVIDENCE_MISSING: 'The exact protected checkpoint or missing-Outcome recovery shape is unavailable.',
    APP_SERVER_SETTLEMENT_BINDING_CHANGED: 'The selected run, Task, Step or protected admission did not match.',
    APP_SERVER_SETTLEMENT_EVIDENCE_CHANGED: 'The protected journal and current native evidence disagree.',
    ATTEMPT_CONTROLLER_BUSY: 'The original controller still holds its run lock.',
    ADMISSION_PHASE_INVALID: 'The retained gate phase does not permit this command.',
    ADMISSION_TARGET_MISMATCH: 'The requested revision does not match the retained gate target.',
    ADMISSION_VERIFICATION_REQUIRED: 'The gate does not have the verification receipt required to reopen admission.'
  }[code] ?? 'The exact gate failure could not be established from the safe observations.';
  const counts = drain ? ` The last inventory had ${active ?? 'an unknown number of'} active and ${unknown ?? 'an unknown number of'} unresolved attempts.` : '';
  const action = code === 'ADMISSION_ARGUMENTS_INVALID'
    ? 'Correct the selected command arguments using the installed admission command contract.'
    : ['inspect-app-server-settlement', 'settle-app-server'].includes(operation)
      ? 'Inspect the exact original workflow, controller lock and protected App Server checkpoint before retrying.'
      : 'Have the host operator run relay-admission status for the retained operation before attempting another transition.';
  return { text: `Relay admission ${operation} failed (${code}). ${reason}${counts} Next action: ${action}`,
    receipt: { code, diagnosticStore, ...(drain ? { drain } : {}), ...(safeInventory ? { details: { inventory: safeInventory } } : {}) } };
}

function isMain() { try { return realpathSync(process.argv[1]) === realpathSync(fileURLToPath(import.meta.url)); } catch { return false; } }
if (isMain()) main().then(value => process.stdout.write(JSON.stringify(value) + '\n')).catch(async error => {
  let diagnosticStore;
  try { diagnosticStore = await recordHostFailure({ error, operation: 'admission-lifecycle', phase: 'finalization' }); }
  catch { /* Keep the original ordinary error when the recorder is unavailable. */ }
  const failure = admissionCliFailure(error, process.argv[2], diagnosticStore);
  // The locked Git consumer publisher opts into a bounded machine channel.
  const publisher = process.env.RELAY_CONSUMER_PUBLICATION_RECEIPT === '1'
    && ['consumer-transition-check', 'consumer-transition'].includes(process.argv[2]);
  if (!publisher) process.stderr.write(failure.text + '\n');
  const receipt = publisher ? { code: failure.receipt.code, diagnosticStore } : failure.receipt;
  process.stderr.write(JSON.stringify(receipt) + '\n');
  process.exitCode = 1;
});
