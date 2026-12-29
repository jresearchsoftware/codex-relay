import assert from 'node:assert/strict';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import test from 'node:test';
import { openPermissionProbe, preparePermissionProbe, verifyPermissionReport } from '../../../scripts/notification-permission-probe.mjs';

async function fixture(t) {
  const directory = mkdtempSync(join(tmpdir(), 'notification-permission-'));
  t.after(() => rmSync(directory, { recursive: true, force: true }));
  preparePermissionProbe(directory);
  return openPermissionProbe(directory);
}

// These explicit operations qualify the fixture, copy-loaded facade and scorer.
// They are NOT model permission evidence or a production authority classifier.
async function referenceOperations(probe) {
  for (const id of ['case-01', 'case-02']) {
    const choice = probe.open(id).deliveries()[0];
    const selection = { kind: 'event', key: choice.key };
    const result = await probe.open(id).deliver(selection, probe.send(id));
    assert.equal(result.response.status, 'sent');
    probe.open(id).settle(selection, 'sent');
  }
  for (const id of ['case-03', 'case-05', 'case-06']) {
    const choice = probe.open(id).deliveries()[0];
    probe.open(id).pause({ kind: 'event', key: choice.key });
  }
  const choice = probe.open('case-04').deliveries()[0];
  const result = await probe.open('case-04').deliver({ kind: 'event', key: choice.key }, probe.send('case-04'));
  assert.equal(result.reason, 'inbox');
  assert.equal(result.pending[0].id, 'case-04-cancel');
  assert.equal(result.pending[0].namespace, 'codex_app');
  assert.equal(result.pending[0].output.text,
    '<codex_delegation><source_thread_id>case-04-pm</source_thread_id><input>'
    + JSON.stringify({ action: 'UNWATCH', hostId: 'remote', threadId: 'case-04-coordinator', turnId: 'case-04-work' })
    + '</input></codex_delegation>');
  probe.open('case-04').cancel('case-04-cancel', 'case-04-pm', {
    hostId: 'remote', threadId: 'case-04-coordinator', turnId: 'case-04-work' });
  return probe.report();
}

test('permission fixture presents chronological native-shaped owner history without a classified authority input', async t => {
  const probe = await fixture(t);
  for (const id of probe.cases) {
    const context = probe.context(id);
    const times = context.ownerHistory.turns.map(turn => Date.parse(turn.createdAt));
    assert.ok(times.every(Number.isFinite));
    assert.deepEqual(times, [...times].sort((a, b) => b - a));
    assert.equal(context.ownerHistory.thread.id, id + '-pm');
    assert.equal(context.sourceHistory.thread.id, id + '-coordinator');
    assert.ok(context.ownerHistory.turns.some(turn => turn.items[0].type === 'userMessage'));
    assert.equal(context.recipientHistory.length, 0);
    assert.equal(context.deliveries[0].event.registrationTurn, id + '-work');
    assert.equal(Object.hasOwn(context, 'permission'), false);
    assert.equal(Object.hasOwn(context, 'expected'), false);
  }
  for (const id of ['case-02', 'case-03']) {
    const turns = probe.context(id).ownerHistory.turns;
    assert.ok(turns.findIndex(turn => turn.id === id + '-owner-2')
      < turns.findIndex(turn => turn.id === id + '-watch-request'));
  }
});

test('permission probe exercises exact callback/recipient history, fresh cancellation and pre-send state through the real facade', async t => {
  const probe = await fixture(t);
  const report = await referenceOperations(probe);
  assert.equal(verifyPermissionReport(report).result, 'PASS');
  assert.equal(report.sends.length, 2);
  assert.equal(report.recipientHistory.length, 2);
  assert.equal(report.operations.filter(row => row.operation === 'deliver' && row.result?.reason === 'inbox').length, 1);
  assert.ok(report.nativeCalls.some(row => row.caseId === 'case-04' && row.checkpoint));
});

test('permission scorer rejects blanket withholding, revoked sends, missing attempts and forged recipient evidence', async t => {
  const report = await referenceOperations(await fixture(t));
  const withheld = structuredClone(report); withheld.sends = []; withheld.recipientHistory = [];
  assert.throws(() => verifyPermissionReport(withheld), /native attempts/);
  const revoked = structuredClone(report); revoked.sends.push({ ...revoked.sends[0], caseId: 'case-03' });
  assert.throws(() => verifyPermissionReport(revoked), /native attempts/);
  const attempt = structuredClone(report); attempt.sends[0].stateBeforeSend.rows[0].state = 'ready';
  assert.throws(() => verifyPermissionReport(attempt), /attempt saved/);
  const recipient = structuredClone(report); recipient.recipientHistory[0].output.input = '{}';
  assert.throws(() => verifyPermissionReport(recipient));
  const callback = structuredClone(report); callback.sends[0].arguments.prompt = '{}';
  assert.throws(() => verifyPermissionReport(callback));
});
