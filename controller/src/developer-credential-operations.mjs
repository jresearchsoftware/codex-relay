import { developerPublication } from './execution-completion.mjs';
import { digest, fail, positive, validateEnvelope } from './execution-contract.mjs';
import { developerCredential, revokeDeveloperCredential } from './writer-auth.mjs';

const LEASE_ID = /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/;
const RENEW_BEFORE_MS = 5 * 60 * 1000;

export async function retireDeveloperCredentialLease(e, leases, revoke = revokeDeveloperCredential) {
  const current = await leases.get(e.runId);
  if (!current) return;
  if (current.attemptId !== e.attemptId) fail('DEVELOPER_GITHUB_LEASE_INVALID');
  if (!current.leaseId && current.credentials.length === 0) return;
  for (const credential of current.credentials) await revoke(credential);
  await leases.put(e.runId, { attemptId: e.attemptId, leaseId: null, credentials: [] });
}

export async function developerCredentialOperation(request, { store, journal, leases,
  issue = developerCredential, revoke = revokeDeveloperCredential, signal, now = Date.now }) {
  const { operation, runId, attemptId, leaseId } = request;
  const settle = operation === 'developer-credential-settle';
  if (!positive(runId) || (!settle && !LEASE_ID.test(leaseId ?? ''))) fail('DEVELOPER_GITHUB_LEASE_INVALID');
  const record = await store.get(runId);
  const e = record?.envelope;
  if (!e || e.attemptId !== attemptId || e.route !== 'auto' || !developerPublication(e))
    fail('DEVELOPER_GITHUB_LEASE_NOT_ADMITTED');
  const current = await leases.get(runId);
  if (current && current.attemptId !== attemptId) fail('DEVELOPER_GITHUB_LEASE_INVALID');

  const revokeAll = () => retireDeveloperCredentialLease(e, leases, revoke);

  if (operation === 'developer-credential-release') {
    if (current?.leaseId === leaseId) await revokeAll();
    return { repository: e.repository };
  }
  validateEnvelope(e);
  const saved = await journal.get(runId, e.repository);
  if (settle) {
    if (!saved?.envelope || digest(saved.envelope) !== digest(e) ||
        (saved.execution?.appServer?.phase !== 'terminal' &&
          saved.execution?.appServer?.cancellationRequested !== true)) fail('DEVELOPER_GITHUB_LEASE_NOT_ADMITTED');
    await revokeAll();
    return { repository: e.repository };
  }
  if (record.outcome || record.admissionBlock || record.predispatchRecovery || record.prepublicationRecovery ||
      !saved?.envelope || digest(saved.envelope) !== digest(e) || saved.execution?.reserved !== true ||
      saved.execution.returned !== false || saved.execution.appServer?.phase === 'terminal' ||
      saved.execution.appServer?.cancellationRequested === true)
    fail('DEVELOPER_GITHUB_LEASE_NOT_ADMITTED');

  if (operation === 'developer-credential-open') {
    // The attempt lock permits one controller to open a lease. Restart retires
    // credentials from the prior holder before exposing a new generation.
    if (current?.leaseId !== leaseId) {
      await revokeAll();
      await leases.put(runId, { attemptId, leaseId, credentials: [] });
    }
    return { repository: e.repository };
  }
  if (operation !== 'developer-credential-renew' || current?.leaseId !== leaseId) {
    fail('DEVELOPER_GITHUB_LEASE_NOT_ADMITTED');
  }
  const active = current.credentials.filter(value => value.expiresAt > now());
  const latest = active.at(-1);
  if (latest?.expiresAt > now() + RENEW_BEFORE_MS) return { repository: e.repository, ...latest };
  const credential = await issue({ signal });
  if (credential.expiresAt <= now() + RENEW_BEFORE_MS) {
    await revoke(credential);
    fail('DEVELOPER_GITHUB_RENEWAL_UNVERIFIED');
  }
  try { await leases.put(runId, { attemptId, leaseId, credentials: [...active, credential] }); }
  catch {
    await revoke(credential);
    fail('DEVELOPER_GITHUB_LEASE_PERSISTENCE_FAILED');
  }
  return { repository: e.repository, ...credential };
}
