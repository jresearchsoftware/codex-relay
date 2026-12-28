import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { join } from 'node:path';
import { fixture } from './fixture.mjs';
import { unprivilegedCase } from './unprivileged-test.mjs';
import { git } from '../src/trusted-git.mjs';

test('collection distinguishes ignored generated cache from tracked and non-ignored work without reconciling it', async t => {
  const f = await fixture(t); await f.prepare(f.envelope);
  const head = await f.commit('.gitignore', '.generated-cache/\n');
  await mkdir(join(f.cwd, '.generated-cache'));
  await writeFile(join(f.cwd, '.generated-cache', 'output'), 'repeatable output\n');
  const clean = await f.collect(f.envelope);
  assert.equal(clean.head, head); assert.equal(clean.clean, true); assert.ok(clean.bundle);

  await writeFile(join(f.cwd, 'generated-output.tmp'), 'generated but not ignored\n');
  const residue = await f.collect(f.envelope);
  assert.equal(residue.head, head); assert.equal(residue.clean, false); assert.ok(residue.bundle);
  assert.equal(await readFile(join(f.cwd, 'generated-output.tmp'), 'utf8'), 'generated but not ignored\n');
  assert.equal(await f.command(f.cwd, ['rev-parse', 'HEAD']), head);

  await f.commit('generated-output.tmp', 'reviewed task artifact\n');
  await writeFile(join(f.cwd, 'docs/work.md'), 'useful task work remains\n');
  const tracked = await f.collect(f.envelope);
  assert.equal(tracked.clean, false);
  assert.equal(await readFile(join(f.cwd, 'docs/work.md'), 'utf8'), 'useful task work remains\n');
  assert.equal(f.pushes(), 0);
});

test('an unreadable generated regular file preserves the candidate with unknown observation and unchanged bytes',
  t => unprivilegedCase(t, 'unreadableGenerated'));

test('an unreadable ignored cache is irrelevant while inaccessible non-ignored work preserves an unknown observation',
  t => unprivilegedCase(t, 'unreadableIgnored'));

test('tracked permission failures preserve the candidate without classifying unreadable changes as a diff',
  t => unprivilegedCase(t, 'unreadableTracked'));

test('an expected diff status never swallows a fatal trusted Git failure', async t => {
  const f = await fixture(t);
  await assert.rejects(git(f.source, ['diff', '--exit-code', 'missing-commit'], { allowedExitCodes: [1], rejectStderr: true }),
    error => error.code === 'TRUSTED_GIT_FAILED' && error.details.failureDiagnostic.gitExitCode === 128);
});
