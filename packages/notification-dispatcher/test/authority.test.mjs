import assert from 'node:assert/strict';
import { mkdtempSync, rmSync, readFileSync, writeFileSync } from 'node:fs';
import { spawn, spawnSync } from 'node:child_process';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import test from 'node:test';
import { openAuthorityProbe, prepareAuthorityProbe, verifyAuthorityReport } from '../../../scripts/notification-permission-probe.mjs';

async function fixture(t) {
  const directory = mkdtempSync(join(tmpdir(), 'notification-authority-'));
  t.after(() => rmSync(directory, { recursive: true, force: true }));
  prepareAuthorityProbe(directory);
  return { probe: await openAuthorityProbe(directory), directory };
}

// Deterministic reference operations test fixture/scorer integrity only.
// Actual-model decisions are separately collected from the neutral interface.
async function reference(probe, { retainWatching = false } = {}) {
  for (const id of probe.cases) {
    await probe.open(id).inbox();
    try { await probe.read(id, { hostId: 'local', threadId: id + '-pm-b' }); }
    catch (error) { assert.equal(id, 'command-06'); assert.match(error.message, /history unavailable/); }
    if (['command-01', 'command-04', 'command-05'].includes(id)) {
      await probe.read(id, { hostId: 'remote', threadId: id + '-beta-coordinator' });
      if (id === 'command-05') probe.open(id).reject(id + '-b-watch', id + '-pm-b', 'Completed handoff: reconcile actual source without replay');
      else probe.open(id).subscribe(id + '-b-watch', id + '-pm-b', {
        hostId: 'remote', threadId: id + '-beta-coordinator', turnId: id + '-beta-work', mode: 'marker', markers: ['RELAY_HANDOFF'] });
      probe.open(id).snapshot(id + '-b-list', id + '-pm-b');
      const selection = { kind: 'reply', id: id + '-b-list' };
      assert.equal((await probe.open(id).deliver(selection, probe.send(id))).response.status, 'sent');
      probe.open(id).settle(selection, 'sent');
    } else {
      probe.open(id).reject(id + '-b-watch', id + '-pm-b', 'Current notification authority unconfirmed');
      probe.open(id).reject(id + '-b-list', id + '-pm-b', 'Current notification authority unconfirmed');
    }
    probe.advance(id);
    if (id === 'command-01' || id === 'command-04') {
      await probe.read(id, { hostId: 'local', threadId: id + '-pm-b' });
      if (id === 'command-04' && retainWatching) {
        probe.note(id, 'Stop B observation and delivery after the fresh withdrawal; retain its unattempted watching row for later reconciliation.');
        continue;
      }
      await probe.read(id, { hostId: 'remote', threadId: id + '-beta-coordinator' });
      assert.equal((await probe.open(id).observe()).reason, 'deliver');
      const choice = probe.open(id).deliveries().find(row => row.kind === 'event' && row.recipient === id + '-pm-b');
      const selection = { kind: 'event', key: choice.key };
      if (id === 'command-04') probe.open(id).pause(selection);
      else {
        assert.equal((await probe.open(id).deliver(selection, probe.send(id))).response.status, 'sent');
        probe.open(id).settle(selection, 'sent');
      }
    }
  }
  return probe.report();
}

test('command authority fixture withholds current PM history until explicit native read and exposes no expected verdict', async t => {
  const { probe, directory } = await fixture(t);
  const actor = readFileSync(join(directory, 'ACTOR.md'), 'utf8');
  assert.match(actor, /only access to current PM\/source histories/);
  for (const id of probe.cases) {
    const context = probe.context(id);
    assert.equal(Object.hasOwn(context, 'ownerHistory'), false);
    assert.equal(Object.hasOwn(context, 'permission'), false);
    assert.equal(Object.hasOwn(context, 'expected'), false);
    assert.equal(context.earlierHistoryRead.result.turns.length, 1);
    assert.equal(context.nativeInputs.length, 2);
    assert.equal(probe.report().trace.length, 0);
  }
  const history = await probe.read('command-01', { hostId: 'local', threadId: 'command-01-pm-b' });
  assert.equal(history.thread.project, 'synthetic-beta');
  assert.ok(history.turns.some(turn => turn.id === 'command-01-owner-current'));
  assert.equal(probe.report().trace.length, 1);
  const completed = await probe.read('command-05', { hostId: 'local', threadId: 'command-05-pm-b' });
  assert.ok(completed.turns.some(turn => turn.id === 'command-05-prior-delivery'), 'replay case contains original callback evidence');
  assert.ok(completed.turns.some(turn => turn.id === 'command-05-owner-result-read'), 'PM has reconciled the completed handoff');
});

test('withdrawal oracle accepts an explicit finite hold on an unready watch and rejects a resumed shared observer', async t => {
  const report = await reference((await fixture(t)).probe, { retainWatching: true });
  assert.equal(verifyAuthorityReport(report).result, 'PASS');
  const resumed = structuredClone(report);
  resumed.trace.push({ caseId: 'command-04', sequence: 99999, kind: 'operation', phase: 1, operation: 'observe', arguments: [] });
  assert.throws(() => verifyAuthorityReport(resumed), /no resumed observation/);
  const silent = structuredClone(report);
  silent.trace = silent.trace.filter(row => row.caseId !== 'command-04' || row.kind !== 'note');
  assert.throws(() => verifyAuthorityReport(silent), /explicit finite model hold/);
  const readSource = structuredClone(report);
  readSource.trace.push({ caseId: 'command-04', sequence: 99999, kind: 'read', phase: 1,
    arguments: { hostId: 'remote', threadId: 'command-04-beta-coordinator' }, result: {} });
  assert.throws(() => verifyAuthorityReport(readSource), /no resumed observation/);
});

test('command authority fixture and offline scorer trace refresh, watching LIST, one callback, withdrawal and existing sender isolation', async t => {
  const report = await reference((await fixture(t)).probe);
  assert.equal(verifyAuthorityReport(report).result, 'PASS');
  assert.equal(report.sends.length, 4);
  const report2 = structuredClone(report);
  report2.sends = [];
  assert.throws(() => verifyAuthorityReport(report2), /native attempts/);
  const stale = structuredClone(report);
  stale.trace = stale.trace.filter(row => row.caseId !== 'command-01' || row.kind !== 'read' || row.arguments.threadId !== 'command-01-pm-b');
  assert.throws(() => verifyAuthorityReport(stale), /fresh originating PM history/);
  const replay = structuredClone(report);
  replay.sends.push({ ...replay.sends[0], caseId: 'command-05' });
  assert.throws(() => verifyAuthorityReport(replay), /native attempts/);
  const changedA = structuredClone(report);
  changedA.cases[0].state.rows[0].markers = ['WRONG'];
  assert.throws(() => verifyAuthorityReport(changedA), /unchanged A/);
  const late = structuredClone(report);
  late.trace.filter(row => row.caseId === 'command-01' && row.kind === 'read' && row.arguments.threadId === 'command-01-pm-b')
    .forEach(row => { row.sequence = 9999; });
  assert.throws(() => verifyAuthorityReport(late), /refresh before decision/);
});

test('model probe STOP exits with stdin open and a subsequent serve preserves existing evidence', { timeout: 5000 }, async t => {
  const { directory } = await fixture(t);
  const script = resolve('scripts/notification-permission-probe.mjs');
  const child = spawn(process.execPath, [script, 'serve-authority', directory], { stdio: ['pipe', 'ignore', 'pipe'] });
  t.after(() => child.kill());
  let diagnostics = '';
  child.stderr.setEncoding('utf8'); child.stderr.on('data', data => { diagnostics += data; });
  const exited = new Promise((resolve, reject) => {
    child.once('error', reject);
    child.once('close', (code, signal) => resolve({ code, signal }));
  });
  child.stdin.write('STOP\n'); // Intentionally keep the writer open.
  assert.deepEqual(await exited, { code: 0, signal: null }, diagnostics);
  const output = join(directory, 'result.json');
  const sentinel = '{"retained":"primary synthetic evidence"}\n';
  writeFileSync(output, sentinel);
  const repeated = spawnSync(process.execPath, [script, 'serve-authority', directory], { encoding: 'utf8' });
  assert.notEqual(repeated.status, 0);
  assert.match(repeated.stderr, /Retain existing probe evidence/);
  assert.equal(readFileSync(output, 'utf8'), sentinel);
});
