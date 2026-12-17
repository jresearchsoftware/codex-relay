import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { CONSUMER } from '../../consumer/consumer.mjs';
import { WRITER_TOKEN_PERMISSIONS, TASK_READ_TOKEN_PERMISSIONS, DEVELOPER_TOKEN_PERMISSIONS,
  developerCredential, revokeDeveloperCredential } from '../src/writer-auth.mjs';

const SOURCE = new URL('../src/writer-auth.mjs', import.meta.url);

test('Writer publication token requests exactly the admitted permissions plus workflow writes', async () => {
  assert.deepEqual(WRITER_TOKEN_PERMISSIONS, {
    metadata: 'read',
    contents: 'write',
    issues: 'write',
    pull_requests: 'write',
    workflows: 'write'
  });
  const source = await readFile(SOURCE, 'utf8');
  assert.match(source, /installationToken\(CONSUMER.repository, WRITER_TOKEN_PERMISSIONS, options\)/);
});

test('historical Task reads include private PR authority without any publication permission', () => {
  assert.deepEqual(TASK_READ_TOKEN_PERMISSIONS, { metadata: 'read', issues: 'read', pull_requests: 'read' });
  assert.ok(Object.isFrozen(TASK_READ_TOKEN_PERMISSIONS));
  assert.ok(Object.values(TASK_READ_TOKEN_PERMISSIONS).every(value => value === 'read'));
});

for (const [scenario, code] of [
  ['exact scope', null],
  ['missing CI permission', 'DEVELOPER_GITHUB_PERMISSIONS_UNVERIFIED'],
  ['additional write permission', 'DEVELOPER_GITHUB_PERMISSIONS_UNVERIFIED'],
  ['additional repository', 'DEVELOPER_GITHUB_REPOSITORY_UNVERIFIED'],
  ['different repository', 'DEVELOPER_GITHUB_REPOSITORY_UNVERIFIED'],
  ['membership unreadable', 'DEVELOPER_GITHUB_REPOSITORY_UNVERIFIED']
]) {
  test(`protected Developer issuer: ${scenario}`, async () => {
    const paths = [];
    const repository = CONSUMER.repository;
    const value = 'synthetic-credential-for-issuer-test';
    const expiresAt = Date.now() + 60 * 60 * 1000;
    const request = async (path, options) => {
      paths.push(path);
      if (path === `/app/installations/${CONSUMER.writerApp.installationId}/access_tokens`) {
        assert.deepEqual(options.body, { repositories: [repository.split('/')[1]], permissions: {
          metadata: 'read', contents: 'write', workflows: 'write', pull_requests: 'write',
          issues: 'read', actions: 'read', checks: 'read', statuses: 'read'
        } });
        const permissions = { ...DEVELOPER_TOKEN_PERMISSIONS };
        if (scenario === 'missing CI permission') delete permissions.actions;
        if (scenario === 'additional write permission') permissions.issues = 'write';
        return { token: value, expires_at: new Date(expiresAt).toISOString(), permissions };
      }
      assert.equal(options.token, value);
      if (path === '/installation/token') {
        assert.equal(options.method, 'DELETE');
        return {};
      }
      if (scenario === 'membership unreadable') throw new Error(value);
      return { total_count: scenario === 'additional repository' ? 2 : 1,
        repositories: [{ full_name: scenario === 'different repository' ? 'synthetic/other' : repository }] };
    };
    const issued = developerCredential({ request, jwt: async () => 'synthetic-assertion' });
    if (code) {
      await assert.rejects(issued, error => error.code === code && !String(error.stack).includes(value));
    } else {
      const credential = await issued;
      assert.deepEqual(credential, { token: value, expiresAt });
      await revokeDeveloperCredential(credential, { request });
    }
    assert.equal(paths.at(-1), '/installation/token');
  });
}
