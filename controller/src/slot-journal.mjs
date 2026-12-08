import { INSTALLATION_CONSUMER, unixUserId } from '../../consumer/consumer.mjs';
import { selectRepositoryConsumer, resolveExecutionConsumer } from '../../consumer/consumer-config.mjs';
import { createAttemptStore } from './attempt-store.mjs';
import { withStoreLock } from './store-lock.mjs';
import { fail, positive } from './execution-contract.mjs';
import { join } from 'node:path';

// Root always selects retained runner evidence through its own immutable
// publication record. Request JSON cannot supply a journal path or slot.
export function createSlotJournal(store, { createStore = createAttemptStore } = {}) {
  async function originalStore(runId) {
    const record = await store.get(runId);
    if (!record?.envelope) throw new Error('ATTEMPT_NOT_ADMITTED');
    const consumer = resolveExecutionConsumer(selectRepositoryConsumer(INSTALLATION_CONSUMER,
      record.envelope.repository), record.envelope.executionSlot);
    return createStore(consumer.paths.attemptRoot, { repository: record.envelope.repository });
  }
  return {
    async withExistingControllerLock(envelope, action) {
      const { runId, repository, executionSlot } = envelope;
      const selected = selectRepositoryConsumer(INSTALLATION_CONSUMER, repository);
      const consumer = resolveExecutionConsumer(selected, executionSlot);
      const user = selected.executionSlots?.find(value => value.id === (executionSlot ?? 'primary'))?.runnerUser
        ?? selected.runnerUser;
      const uid = user && unixUserId(user);
      if (!positive(runId) || !positive(uid)) fail('APP_SERVER_SETTLEMENT_BINDING_CHANGED');
      return withStoreLock(join(consumer.paths.attemptRoot, `${runId}.json.controller-lock`), action,
        { existingOwnerUid: uid, busyCode: 'ATTEMPT_CONTROLLER_BUSY' });
    },
    async withLock(runId, action) { return (await originalStore(runId)).withLock(runId, action); },
    async get(runId, repository) {
      const record = await store.get(runId, repository);
      if (!record?.envelope) return null;
      const consumer = resolveExecutionConsumer(selectRepositoryConsumer(INSTALLATION_CONSUMER,
        record.envelope.repository), record.envelope.executionSlot);
      return createStore(consumer.paths.attemptRoot, { repository: record.envelope.repository }).get(runId);
    }
  };
}
