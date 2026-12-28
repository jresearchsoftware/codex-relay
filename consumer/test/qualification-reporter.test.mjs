import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { incompleteInventory } from '../test-support/qualification-reporter.mjs';

test('Privileged inventory requires every selected case to pass', () => {
  const counts = { tests: 1, passed: 1, failed: 0, cancelled: 0, skipped: 0, todo: 0 };
  assert.equal(incompleteInventory({ counts }), null);
  assert.match(incompleteInventory(), /missing/);
  assert.ok(incompleteInventory({ counts: { ...counts, tests: 0, passed: 0 } }));
  for (const outcome of ['failed', 'cancelled', 'skipped', 'todo']) {
    assert.ok(incompleteInventory({ counts: { ...counts, passed: 0, [outcome]: 1 } }));
  }
});

test('normal Node qualification reports a skipped fixture and refuses root success', () => {
  const scratch = mkdtempSync(join(tmpdir(), 'relay-skip-proof-'));
  try {
    const file = join(scratch, 'capability.test.mjs');
    writeFileSync(file, "import {test} from 'node:test'; test('unavailable capability', {skip:'fixture capability absent'}, () => {});\n");
    const env = { ...process.env };
    delete env.NODE_TEST_CONTEXT;
    const result = spawnSync(process.execPath, ['--test',
      `--test-reporter=${new URL('../test-support/qualification-reporter.mjs', import.meta.url).pathname}`, file],
    { encoding: 'utf8', env });
    assert.ifError(result.error);
    assert.equal(result.status, process.geteuid?.() === 0 ? 1 : 0, result.stdout + result.stderr);
    assert.match(result.stdout, /# SKIP fixture capability absent/);
    assert.match(result.stdout, /# tests 1/);
    assert.match(result.stdout, /# skipped 1/);
    if (process.geteuid?.() === 0) assert.match(result.stdout, /PRIVILEGED_TEST_INCOMPLETE/);
  } finally {
    rmSync(scratch, { recursive: true, force: true });
  }
});
