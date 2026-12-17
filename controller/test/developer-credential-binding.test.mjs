import assert from 'node:assert/strict';
import { execFile } from 'node:child_process';
import { mkdtemp, mkdir, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import test from 'node:test';
import { bindDeveloperCredential, developerCredentialEnvironment,
  installDeveloperCredentialClient } from '../src/developer-credential-binding.mjs';

const REPO = 'example-org/example';
const OTHER = 'example-org/another';

function gitFill(cwd, env, repository) {
  return new Promise((resolve, reject) => {
    const child = execFile('/usr/bin/git', ['credential', 'fill'], { cwd, env }, (error, stdout, stderr) => {
      if (error) reject(Object.assign(new Error('credential fill failed'), { stderr }));
      else resolve(stdout);
    });
    child.stdin.end(`protocol=https\nhost=github.com\npath=${repository}.git\n\n`);
  });
}

test('ordinary Git observes a fresh restricted lease after expiry and loses it after close', async t => {
  const cwd = await mkdtemp(join(tmpdir(), 'relay-developer-binding-'));
  t.after(() => rm(cwd, { force: true, recursive: true }));
  const scratch = join(cwd, '.git', 'relay-runtime');
  await mkdir(scratch, { recursive: true });
  await installDeveloperCredentialClient(scratch);
  const env = developerCredentialEnvironment(scratch, REPO, {
    PATH: '/usr/bin:/bin', HOME: scratch, GIT_TERMINAL_PROMPT: '0',
    GIT_CONFIG_KEY_0: 'safe.directory', GIT_CONFIG_VALUE_0: cwd
  });
  let time = Date.now();
  const calls = [];
  const invoke = async (operation, { leaseId }) => {
    calls.push({ operation, leaseId });
    return { token: `synthetic_${leaseId.replaceAll('-', '')}_${calls.length}`, expiresAt: time + 3_600_000 };
  };
  const first = await bindDeveloperCredential({ scratch, invoke, now: () => time });
  try {
    const initial = await gitFill(cwd, env, REPO);
    assert.match(initial, /username=x-access-token/);
    assert.match(initial, /password=synthetic_[a-f0-9]+_1/);
    await assert.rejects(gitFill(cwd, env, OTHER), /credential fill failed/);
    time += 3_600_001;
    const renewed = await Promise.all([gitFill(cwd, env, REPO), gitFill(cwd, env, REPO)]);
    assert.match(renewed[0], /password=synthetic_[a-f0-9]+_2/);
    assert.equal(renewed[0], renewed[1]);
    assert.equal(calls.length, 2);
  } finally { await first.close(); }
  await assert.rejects(gitFill(cwd, env, REPO), error => error.stderr.includes('DEVELOPER_GITHUB_ISSUER_UNAVAILABLE'));
  const restarted = await bindDeveloperCredential({ scratch, invoke, now: () => time });
  try {
    assert.match(await gitFill(cwd, env, REPO), /password=synthetic_[a-f0-9]+_4/);
    assert.notEqual(calls[0].leaseId, calls[3].leaseId);
  } finally { await restarted.close(); }
  assert.deepEqual(calls.map(value => value.operation), [
    'developer-credential-open', 'developer-credential-renew', 'developer-credential-release',
    'developer-credential-open', 'developer-credential-release'
  ]);
});
