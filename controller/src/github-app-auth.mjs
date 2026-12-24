import { createSign } from "node:crypto";
import { setTimeout as delay } from "node:timers/promises";

const blocked = (code, message = code, observation) => Object.assign(new Error(message), { code,
  ...(observation ? { observation } : {}) });
export const DEVELOPER_TOKEN_PERMISSIONS = Object.freeze({
  metadata: 'read', contents: 'write', workflows: 'write', pull_requests: 'write',
  issues: 'read', actions: 'read', checks: 'read', statuses: 'read'
});

function b64url(value) { return Buffer.from(value).toString("base64").replaceAll("+", "-").replaceAll("/", "_").replaceAll(/=+$/g, ""); }

export function signAppJwt(appId, key) {
  const now = Math.floor(Date.now() / 1000);
  const header = b64url(JSON.stringify({ alg: "RS256", typ: "JWT" }));
  const payload = b64url(JSON.stringify({ iat: now - 60, exp: now + 540, iss: appId }));
  const signer = createSign("RSA-SHA256");
  signer.update(`${header}.${payload}`);
  return `${header}.${payload}.${b64url(signer.sign(key))}`;
}

export async function installationCredential(repository, permissions, { signal, request, jwt, installationId }) {
  const payload = await request(`/app/installations/${installationId}/access_tokens`, {
    method: "POST",
    jwt: await jwt(), signal,
    body: { repositories: [repository.split('/')[1]], permissions }
  });
  if (typeof payload?.token !== "string" || !payload.token || typeof payload.expires_at !== "string") throw blocked("WRITER_TOKEN_INVALID", "GitHub did not return a bounded installation token", { check: 'writer-token.fields', expected: 'nonempty token and expiry string',
    observed: { token: typeof payload?.token === 'string' && payload.token.length > 0 ? 'present_redacted' : 'unavailable', expiryType: typeof payload?.expires_at } });
  const expiry = Date.parse(payload.expires_at);
  if (!Number.isFinite(expiry) || expiry <= Date.now() || expiry > Date.now() + 70 * 60 * 1000) throw blocked("WRITER_TOKEN_INVALID", "Writer installation token lifetime is outside the bounded contract", { check: 'writer-token.expiry',
    expected: 'future expiry within 70 minutes', observed: payload.expires_at });
  return { token: payload.token, expiresAt: expiry, permissions: payload.permissions };
}

export async function revokeDeveloperCredential({ token, expiresAt }, { request }) {
  for (const waitMs of [0, 250, 1000]) {
    if (expiresAt <= Date.now()) return;
    if (waitMs) await delay(waitMs);
    try { await request('/installation/token', { method: 'DELETE', token }); return; }
    catch (error) {
      // Repeating the revocation after loss of its response is safe.
      if (error?.details?.githubFailure?.status === 401) return;
    }
  }
  throw blocked('DEVELOPER_GITHUB_REVOCATION_FAILED');
}

export async function repositoryCredential(repository, permissions, { request, jwt, signal, installationId, retain }) {
  const credential = await installationCredential(repository, permissions, { request, jwt, signal, installationId })
    .catch(() => { throw blocked('DEVELOPER_GITHUB_ISSUANCE_FAILED'); });
  try {
    await retain?.(credential);
    if (Object.keys(credential.permissions ?? {}).length !== Object.keys(permissions).length ||
        Object.entries(permissions).some(([permission, access]) => credential.permissions?.[permission] !== access))
      throw blocked('DEVELOPER_GITHUB_PERMISSIONS_UNVERIFIED');
    const membership = await request('/installation/repositories?per_page=2', { token: credential.token, signal })
      .catch(() => { throw blocked('DEVELOPER_GITHUB_REPOSITORY_UNVERIFIED'); });
    const observed = membership?.repositories?.[0]?.full_name;
    if (membership?.total_count !== 1 || !Array.isArray(membership.repositories) ||
        membership.repositories.length !== 1 || typeof observed !== 'string' ||
        observed.toLowerCase() !== repository.toLowerCase())
      throw blocked('DEVELOPER_GITHUB_REPOSITORY_UNVERIFIED');
    return { token: credential.token, expiresAt: credential.expiresAt };
  } catch (error) {
    if (!retain) await revokeDeveloperCredential(credential, { request });
    throw error;
  }
}
