import test from 'node:test';
import assert from 'node:assert/strict';
import { EventEmitter } from 'node:events';
import { spawn } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { CONSUMER } from '../../consumer/consumer.mjs';
import { mkdtemp, mkdir, rm, symlink, chmod, chown, stat } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { PassThrough } from 'node:stream';
import { join } from 'node:path';
import { parseLauncherDiagnostic, parseCodexJsonLines, buildCodexProcessSpec, runGovernedCodexTask, preflightCodexWorkspace, buildCodexEnvironment } from '../src/codex-runtime.mjs';
import { OUTCOME_REPORTING_GUIDANCE } from '../src/execution-policy.mjs';
import { causalEvidence } from '../../controller/src/execution-contract.mjs';
import { reserveRuntimeDiagnostic } from '../../controller/src/diagnostic-fallback.mjs';

for (const receipt of ['reaped', 'missing', 'invalid']) {
  test(`native timeout preserves ${receipt} inner containment evidence`, async t => {
    const root = await mkdtemp(join(tmpdir(), 'codex-timeout-receipt-'));
    t.after(() => rm(root, { recursive: true, force: true }));
    const evidence = {};
    const frame = receipt === 'missing' ? 'no native receipt' : JSON.stringify({ source: 'relay-codex-launcher',
      schemaVersion: 1, code: 'EXECUTION_CANCELLED', bytes: 0, preview: '', childStarted: true,
      containment: receipt === 'reaped' ? 'reaped' : 'success' });
    let child;
    await assert.rejects(runGovernedCodexTask({ inputText: 'bounded timeout fixture', cwd: root,
      evidence, env: { PATH: process.env.PATH, CODEX_RUNTIME_TIMEOUT_MS: '1000' }, buildArgs: () => [],
      fallbackStore: options => reserveRuntimeDiagnostic({ ...options, root: join(root, 'fallback') }),
      diagnosticStore: async () => undefined, spawnImpl(_command, _args, options) {
        child = spawn(process.execPath, ['-e', `
          const fs=require('node:fs');process.stdin.resume();let stopped=false;
          const hold=setInterval(()=>{},1000);
          const stop=()=>{if(stopped)return;stopped=true;fs.writeSync(2,${JSON.stringify(frame)});clearInterval(hold);process.stdin.destroy();process.exitCode=1;};
          process.on('SIGTERM',stop);process.stdin.on('end',stop);
        `], options);
        return child;
      }
    }), { code: 'CODEX_RUNTIME_TIMEOUT' });
    assert.equal(evidence.codexTerminationConfirmed, true);
    assert.equal(evidence.codexContainment, receipt === 'reaped' ? 'reaped' : 'unknown');
    assert.throws(() => process.kill(child.pid, 0), { code: 'ESRCH' });
  });
}

test('worker arguments resolve absent profiles and preserve explicit unknown identifiers', async t => {
  const root = await mkdtemp(join(tmpdir(), 'codex-profile-runtime-test-'));
  t.after(() => rm(root, { recursive: true, force: true }));
  let profileCase = 0;
  for (const [profile, expected] of [
    [undefined, CONSUMER.defaultProfile],
    [{ cliModelId: 'future-model', effort: 'future-effort' }, { cliModelId: 'future-model', effort: 'future-effort' }]
  ]) {
    const cwd = join(root, `checkout-${profileCase++}`);
    await mkdir(cwd);
    let invoked = false;
    const result = await runGovernedCodexTask({ profile, inputText: 'Admitted task', cwd, targetNumber: 12,
      diagnosticStore: async () => undefined,
      fallbackStore: options => reserveRuntimeDiagnostic({ ...options, root: join(root, 'fallback') }),
      buildArgs: ({ profile, inputPath }) => {
        const delivered = readFileSync(inputPath, 'utf8');
        assert.ok(delivered.startsWith(`Admitted task\n\n${OUTCOME_REPORTING_GUIDANCE}\n\n`));
        assert.match(delivered, /partial implementation after reasonable best effort is a result, not inherently BLOCKED/);
        assert.match(delivered, /BLOCKED means a concrete impediment to carrying out a known required action/);
        assert.match(delivered, /Progress-bounded execution/);
        assert.match(delivered, /no fixed correction-count default/);
        assert.match(delivered, /Unknown prior execution state, ambiguous external mutation, uncontained prior execution/);
        assert.match(delivered, /Before every terminal return, including blocked, reconcile task-owned worktree state when safe/);
        assert.match(delivered, /worker and collector may have different access/);
        assert.match(delivered, /Do not blindly commit, publish, permission-repair or retry arbitrary residue/);
        assert.match(delivered, /Material execution warnings remain decision inputs for the next owner\/review boundary/);
        assert.match(delivered, /does not authorize blind Relay retries/);
        return ['--model', profile.cliModelId, '--effort', profile.effort];
      },
      env: { PATH: '/usr/bin:/bin' }, spawnImpl(command, args) {
        invoked = true;
        assert.equal(command, '/usr/bin/sudo');
        assert.equal(args[args.indexOf('--model') + 1], expected.cliModelId);
        assert.equal(args[args.indexOf('--effort') + 1], expected.effort);
        const child = new EventEmitter(); child.stdout = new PassThrough(); child.stderr = new PassThrough();
        setImmediate(() => {
          child.emit('spawn');
          child.stdout.end(JSON.stringify({ type: 'item.completed', item: { type: 'agent_message',
            text: JSON.stringify({ status: 'success', summary: 'done', validation: [], blockedReason: '' }) } }) + '\n');
          child.stderr.end(); child.emit('close', 0, null);
        });
        return child;
      }
    });
    assert.equal(invoked, true); assert.equal(result.status, 'success');
  }
});

test('workspace preflight needs no path list and preserves sandbox and symlink containment', async t => {
  const root = await mkdtemp(join(tmpdir(), 'codex-workspace-test-'));
  t.after(() => rm(root, { recursive: true, force: true }));
  const cwd = join(root, 'checkout'); await mkdir(cwd);
  assert.equal((await preflightCodexWorkspace({ cwd })).checkoutRoot, cwd);
  await assert.rejects(preflightCodexWorkspace({ cwd, sandboxRoot: join(root, 'outside') }), { code: 'CODEX_PATH_PREFLIGHT_INVALID' });
  await symlink(cwd, join(root, 'checkout-link'));
  await assert.rejects(preflightCodexWorkspace({ cwd: join(root, 'checkout-link') }), { code: 'CODEX_PATH_PREFLIGHT_FAILED' });
  await symlink(root, join(cwd, 'escape'));
  await assert.rejects(preflightCodexWorkspace({ cwd, sandboxRoot: join(cwd, 'escape/sandbox') }), { code: 'CODEX_PATH_PREFLIGHT_FAILED' });
  const env = buildCodexEnvironment({ PATH: '/usr/bin:/bin', GITHUB_TOKEN: 'synthetic', SSH_AUTH_SOCK: '/synthetic' });
  assert.ok(!('GITHUB_TOKEN' in env)); assert.ok(!('SSH_AUTH_SOCK' in env));
  assert.equal(env.GIT_CONFIG_NOSYSTEM, '1'); assert.equal(env.GIT_TERMINAL_PROMPT, '0');
});
test('disposable preflight probe cleanup retains its original warning without changing successful preflight', async t => {
  const cwd = await mkdtemp(join(tmpdir(), 'codex-probe-warning-'));
  t.after(() => rm(cwd, { recursive: true, force: true }));
  const observed = [];
  const original = Object.assign(new Error('probe unlink denied'), { code: 'EACCES', syscall: 'unlink' });
  const result = await preflightCodexWorkspace({ cwd,
    removeProbe: async probe => { await rm(probe, { force: true }); throw original; },
    onWarning: (error, operation) => observed.push({ error, operation }) });
  assert.equal(result.checkoutRoot, cwd); assert.equal(observed.length, 8);
  assert.ok(observed.every(item => item.error === original && item.operation === 'preflight-probe-cleanup'));
});
test('missing and malformed diagnostics cannot prove the child did not start', () => {
  for (const input of ['', 'arbitrary stderr', '{broken']) {
    const d = parseLauncherDiagnostic(input); assert.equal(d.childState, 'unknown'); assert.equal(d.childStarted, null);
    assert.equal(d.childExitCode, null); assert.equal(d.signal, null);
  }
});
test('explicit launcher observations preserve each child state', () => {
  for (const started of [true, false]) {
    const d = parseLauncherDiagnostic(JSON.stringify({ source: 'relay-codex-launcher', schemaVersion: 1, code: 'PROCESS_START_FAILED', bytes: 0, preview: '', childStarted: started }));
    assert.equal(d.childState, started ? 'started' : 'not_started');
  }
});
test('launcher diagnostics preserve bounded inner child exits and safe signals', () => {
  const diagnostic = { source: 'relay-codex-launcher', schemaVersion: 1, code: 'CHILD_STDERR', bytes: 0, preview: '', childStarted: true };
  for (const childExitCode of [0, 1, 101, 255]) {
    const parsed = parseLauncherDiagnostic(JSON.stringify({ ...diagnostic, childExitCode, signal: null }));
    assert.equal(parsed.childExitCode, childExitCode);
    assert.equal(parsed.signal, null);
  }
  for (const signal of ['SIGTERM', 'SIGKILL', 'SIGABRT', 'SIGRT32']) {
    const parsed = parseLauncherDiagnostic(JSON.stringify({ ...diagnostic, childExitCode: null, signal }));
    assert.equal(parsed.childExitCode, null);
    assert.equal(parsed.signal, signal);
  }
  for (const fields of [{}, { childExitCode: null, signal: null }]) {
    const parsed = parseLauncherDiagnostic(JSON.stringify({ ...diagnostic, ...fields }));
    assert.equal(parsed.childExitCode, null);
    assert.equal(parsed.signal, null);
    assert.equal(parsed.childStarted, true);
  }
});
test('invalid inner child exit metadata remains unknown without discarding the causal diagnostic', () => {
  const diagnostic = { source: 'relay-codex-launcher', schemaVersion: 1, code: 'CHILD_STDERR', bytes: 10, preview: 'cargo-test', childStarted: true };
  for (const childExitCode of ['-1', '256', '1.5', '1e309', '-1e309', '9007199254740992', '"101"', '""', 'true', 'false', '[]', '{}']) {
    const parsed = parseLauncherDiagnostic(JSON.stringify({ ...diagnostic, signal: 'SIGTERM' }).replace(/}$/, `,"childExitCode":${childExitCode}}`));
    assert.equal(parsed.childExitCode, null, childExitCode);
    assert.equal(parsed.signal, 'SIGTERM');
    assert.equal(parsed.childStarted, true);
    assert.equal(parsed.code, diagnostic.code);
    assert.equal(parsed.preview, diagnostic.preview);
  }
  for (const signal of ['', 'SIG', 'TERM', 'sigterm', 'SIGterm', 'SIG TERM', 'SIGTERM\n', 'SIGTERM\r', 'SIGTERM\u0000', 'SIGTERM\u2028', 'SIG;TERM', `SIG${'A'.repeat(30)}`, 15, true, [], {}]) {
    const parsed = parseLauncherDiagnostic(JSON.stringify({ ...diagnostic, childExitCode: 101, signal }));
    assert.equal(parsed.signal, null, JSON.stringify(signal));
    assert.equal(parsed.childExitCode, 101);
    assert.equal(parsed.childStarted, true);
    assert.equal(parsed.code, diagnostic.code);
    assert.equal(parsed.preview, diagnostic.preview);
  }
});
test('semantic result contains no model-managed deterministic metadata', () => {
  const value = { status: 'success', summary: 'Changed docs', validation: ['diff-check'], blockedReason: '' };
  const stream = result => [JSON.stringify({ type: 'thread.started', thread_id: 'native-thread-1' }), JSON.stringify({ type: 'item.completed', item: { type: 'agent_message', text: JSON.stringify(result) } })].join('\n');
  const result = parseCodexJsonLines(stream(value)); assert.equal(result.sessionId, 'native-thread-1');
  assert.throws(() => parseCodexJsonLines(stream({ ...value, headSha: 'a'.repeat(40) })), { code: 'CODEX_RESULT_INVALID' });
  assert.throws(() => buildCodexProcessSpec({ executable: '/tmp/model-launcher', args: [] }));
});
test('Codex child exit remains an execution exit and is not confused with publication exit', async t => {
  const root = await mkdtemp(join(tmpdir(), 'codex-runtime-exit-test-'));
  t.after(() => rm(root, { recursive: true, force: true }));
  await mkdir(join(root, 'docs'));
  let failure;
  const spawnImpl = (command, args) => {
    assert.equal(command, '/usr/bin/sudo');
    assert.equal(args[0], '-n');
    const child = new EventEmitter();
    child.stdout = new PassThrough();
    child.stderr = new PassThrough();
    child.pid = 4242;
    setImmediate(() => {
      child.emit('spawn');
      child.stdout.end();
      child.stderr.end(`${JSON.stringify({ source: 'relay-codex-launcher', schemaVersion: 1, code: 'CODEX_RESULT_MISSING', bytes: 0, preview: '', childStarted: true, childExitCode: 7 })}\n`);
      child.emit('close', 64, null);
    });
    return child;
  };
  await assert.rejects(runGovernedCodexTask({
    operation: 'review-remediation', attemptId: 'event-245', profile: { cliModelId: 'gpt-5.6-luna', effort: 'high' },
    inputText: 'bounded test input', cwd: root, targetNumber: 245,
    buildArgs: () => [], env: { PATH: process.env.PATH }, spawnImpl, diagnosticStore: async () => undefined,
    fallbackStore: options => reserveRuntimeDiagnostic({ ...options, root: join(root, 'fallback') })
  }), error => {
    failure = error;
    assert.equal(error.code, 'CODEX_NONZERO_EXIT');
    assert.equal(error.details.exitCode, undefined);
    assert.equal(error.details.childExitCode, 7);
    assert.equal(error.details.failureDiagnostic.childExitCode, 7);
    return true;
  });
  assert.equal(causalEvidence(failure, { child: 'started', containment: 'reaped', stage: 'execution' }).observed.exitCode, 7);
});


test('fresh task OpenSSL config remains group-readable under a private deployment umask', async t => {
  if (process.platform === 'win32') return t.skip('Unix shared-group file-mode contract');
  const crossUid = process.platform === 'linux' && process.getuid?.() === 0;
  const cwd = await mkdtemp(join(crossUid ? '/run' : tmpdir(), 'relay-openssl-umask-'));
  t.after(() => rm(cwd, { recursive: true, force: true }));
  if (crossUid) await chown(cwd, 0, 62095);
  await chmod(cwd, 0o2770);
  const originalUmask = process.umask(0o077);
  t.after(() => process.umask(originalUmask));
  const result = await runGovernedCodexTask({ cwd, inputText: 'Fixed local file-access fixture',
    env: { PATH: '/usr/bin:/bin' }, buildArgs: () => [], diagnosticStore: async () => undefined,
    fallbackStore: async () => ({ reference: { status: 'stored', executionId: 'openssl-umask', slot: 0 }, write: async () => undefined }),
    spawnImpl(_command, _args, options) {
      const config = join(cwd, '.codex-sandbox/config/openssl.cnf');
      const code = `const fs=require('node:fs');const p=process.env.OPENSSL_CONF;const m=fs.statSync(p);if((m.mode&511)!==432||!fs.readFileSync(p,'utf8').includes('[req]'))process.exit(9);process.stdout.write(JSON.stringify({type:'task_result',result:{status:'success',summary:'group-read-proven',validation:[],blockedReason:''}})+'\\n');`;
      assert.equal(options.env.OPENSSL_CONF, config);
      return spawn(process.execPath, ['-e', code], { ...options,
        ...(crossUid ? { uid: 65534, gid: 62095 } : {}) });
    }
  });
  assert.equal(result.summary, 'group-read-proven');
  assert.equal((await stat(join(cwd, '.codex-sandbox/config/openssl.cnf'))).mode & 0o777, 0o660);
});
