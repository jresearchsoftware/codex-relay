import test from 'node:test';
import assert from 'node:assert/strict';
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { fixture as controllerFixture } from './fixture.mjs';
import { CONSUMER } from '../../consumer/consumer.mjs';

const exec = promisify(execFile);

// Run against the staged public helper with the disposable runner identity.
assert.equal(process.getuid(), 24003);

test('the installed operator dispatcher refuses the retired automatic CLI invocation', async () => {
  await assert.rejects(exec(CONSUMER.paths.dispatch), error => {
    assert.equal(error.code, 1);
    assert.equal(JSON.parse(error.stderr).code, 'LEGACY_CLI_EXECUTION_RETIRED');
    return true;
  });
});

test('installed checkout-ownership keeps fixture cleanup and collection isolated', async t => {
  const first = await controllerFixture(t, { installed: true, remediation: true, instruction: 'fixture-mode=checkout-ownership-first' });
  const second = await controllerFixture(t, { installed: true, remediation: true, instruction: 'fixture-mode=checkout-ownership-second' });
  assert.notEqual(first.envelope.attemptId, second.envelope.attemptId);
  assert.match(first.envelope.attemptId, /^run-\d+$/);
  assert.match(second.envelope.attemptId, /^run-\d+$/);
  assert.equal(Number(second.envelope.attemptId.slice(4)), Number(first.envelope.attemptId.slice(4)) + 1);
  assert.equal(first.envelope.startHead, second.envelope.startHead);
  assert.notEqual(first.cwd, second.cwd);
  await first.prepare(first.envelope); await first.commit();
  await second.prepare(second.envelope); await second.commit();
  // This is the same idempotent cleanup registered with t.after(). Before
  // checkout ownership was isolated, event-77 made it remove the checkout
  // whose loose objects the other fixture was about to import.
  await first.removeCheckout();
  const secondProgress = await second.collect(second.envelope);
  assert.notEqual(secondProgress.head, second.envelope.startHead);
  assert.ok(secondProgress.bundle);
});
