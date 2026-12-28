import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { constants } from 'node:fs';
import { access, chmod, lstat, mkdtemp, mkdir, readFile, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { fixture } from './fixture.mjs';

async function denyAccess(path, operation) {
  const originalMode = (await lstat(path)).mode & 0o7777;
  await chmod(path, 0o000);
  try {
    await assert.rejects(access(path, constants.R_OK), { code: 'EACCES' }, 'the actual executor must be denied access');
    await operation();
  } finally { await chmod(path, originalMode); }
}

async function assertCandidateWithUnknownObservation(f, head, denied) {
  const progress = await f.collect(f.envelope);
  assert.equal(progress.head, head);
  assert.ok(progress.bundle, 'the committed candidate remains available');
  assert.equal(progress.clean, null, 'incomplete observation must not claim clean or dirty');
  assert.equal(progress.worktreeObservation.status, 'unknown');
  assert.equal(progress.worktreeObservation.code, 'WORKTREE_OBSERVATION_INCOMPLETE');
  const diagnostic = progress.worktreeObservation.diagnostic;
  assert.equal(diagnostic.operation, 'worktree-observation');
  assert.equal(diagnostic.primaryCause, 'GIT_LOCAL_FAILURE');
  assert.match(diagnostic.preview, /EACCES/);
  assert.equal((await lstat(denied)).mode & 0o7777, 0o000, 'collection does not repair source permissions');
  assert.equal(await f.command(f.cwd, ['rev-parse', 'HEAD']), head);
}

export async function unreadableGenerated(t) {
  const f = await fixture(t); await f.prepare(f.envelope); const head = await f.commit();
  const residue = join(f.cwd, 'generated-output.tmp');
  await writeFile(residue, 'repeatable generated output\n');
  await denyAccess(residue, async () => assertCandidateWithUnknownObservation(f, head, residue));
  assert.equal(await readFile(residue, 'utf8'), 'repeatable generated output\n');
  assert.equal(f.pushes(), 0);
}

export async function unreadableIgnored(t) {
  const f = await fixture(t); await f.prepare(f.envelope);
  const head = await f.commit('.gitignore', '.generated-cache/\n');
  const cache = join(f.cwd, '.generated-cache'); await mkdir(cache);
  await writeFile(join(cache, 'output'), 'generated output\n');
  await denyAccess(cache, async () => assert.equal((await f.collect(f.envelope)).clean, true));
  const unknown = join(f.cwd, 'uncollected-work'); await mkdir(unknown);
  await writeFile(join(unknown, 'task.md'), 'potentially useful work\n');
  await denyAccess(unknown, async () => assertCandidateWithUnknownObservation(f, head, unknown));
  assert.equal(await readFile(join(unknown, 'task.md'), 'utf8'), 'potentially useful work\n');
  assert.equal(f.pushes(), 0);
}

export async function unreadableTracked(t) {
  const f = await fixture(t); await f.prepare(f.envelope); const head = await f.commit();
  const tracked = join(f.cwd, 'docs/work.md');
  // Force content inspection even on filesystems with coarse timestamps.
  await writeFile(tracked, 'changed task work remains unreadable\n');
  await denyAccess(tracked, async () => assertCandidateWithUnknownObservation(f, head, tracked));
  assert.equal(await readFile(tracked, 'utf8'), 'changed task work remains unreadable\n');
  assert.equal(f.pushes(), 0);
}

export async function nonrootManualCaller(t) {
  assert.notEqual(process.getuid(), 0);
  const helper = fileURLToPath(new URL('../src/manual-outcome-helper.mjs', import.meta.url));
  const root = await mkdtemp(join(tmpdir(), 'relay-manual-config-'));
  t.after(() => rm(root, { recursive: true, force: true }));
  const config = join(root, 'consumer.json');
  // Load a valid private fixture before reaching the real UID gate.
  await writeFile(config, await readFile(new URL('../../consumer/fixtures/example.json', import.meta.url)), { mode: 0o600 });
  for (const arguments_ of [[], ['arbitrary-operation']]) {
    const result = spawnSync(process.execPath, [helper, ...arguments_], { input: '{}', encoding: 'utf8',
      env: { PATH: '/usr/bin:/bin', RELAY_CONSUMER_CONFIG: config }, timeout: 5000 });
    assert.equal(result.status, 1);
    assert.equal(result.stderr, '');
    assert.deepEqual(JSON.parse(result.stdout), { error_code: 'FIXED_ROOT_BROKER_REQUIRED' });
  }
}
