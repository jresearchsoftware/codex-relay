import { randomUUID } from 'node:crypto';
import { spawn } from 'node:child_process';
import { createConnection } from 'node:net';

const GH = '/usr/bin/gh';
const GIT = '/usr/bin/git';
const MAX_RECEIPT_BYTES = 8192;
const RENEW_BEFORE_MS = 5 * 60 * 1000;
const scratch = process.env.RELAY_DEVELOPER_GITHUB_RUNTIME;
const repository = process.env.RELAY_DEVELOPER_GITHUB_REPOSITORY;
const fail = code => Object.assign(new Error(code), { code });

async function credential() {
  const cwd = process.cwd();
  try { process.chdir(scratch); }
  catch { throw fail('DEVELOPER_GITHUB_BINDING_UNREACHABLE'); }
  // connect resolves a relative Unix socket pathname synchronously. Restore
  // the caller's directory before exposing the credential to any tool.
  const socket = createConnection({ path: 'github-access.sock' });
  process.chdir(cwd);
  return new Promise((resolve, reject) => {
    let response = '';
    socket.setEncoding('utf8');
    socket.setTimeout(60_000, () => socket.destroy(fail('DEVELOPER_GITHUB_ISSUER_UNAVAILABLE')));
    socket.on('error', error => reject(fail(
      ['EACCES', 'EPERM', 'ENOENT'].includes(error.code) ? 'DEVELOPER_GITHUB_BINDING_UNREACHABLE'
        : 'DEVELOPER_GITHUB_ISSUER_UNAVAILABLE')));
    socket.on('data', chunk => {
      response += chunk;
      if (response.length > MAX_RECEIPT_BYTES) socket.destroy(fail('DEVELOPER_GITHUB_ISSUER_UNAVAILABLE'));
    });
    socket.on('end', () => {
      let value;
      try { value = JSON.parse(response); } catch { /* use the stable denial below */ }
      // App credentials are opaque. Reject bytes that could break Git's
      // line protocol without assuming a provider-specific token format.
      if (/^[\x21-\x7e]{1,4096}$/.test(value?.token ?? '') && Number.isSafeInteger(value.expiresAt)) resolve(value);
      else reject(fail(/^DEVELOPER_GITHUB_[A-Z_]{1,60}$/.test(value?.code ?? '')
        ? value.code : 'DEVELOPER_GITHUB_ISSUER_UNAVAILABLE'));
    });
  });
}

async function gitCredential(action) {
  if (action !== 'get') return;
  const rows = new Map();
  let input = '';
  for await (const chunk of process.stdin) {
    input += chunk;
    if (input.length > 4096 || input.includes('\n\n')) break;
  }
  if (input.length > 4096) return;
  for (const row of input.trimEnd().split('\n')) {
    const separator = row.indexOf('=');
    if (separator <= 0) return;
    const name = row.slice(0, separator);
    // Git can send several capability[], state[] and wwwauth[] rows.
    // Only the three destination fields decide whether to contact the issuer.
    if (!['protocol', 'host', 'path'].includes(name)) continue;
    if (rows.has(name)) return;
    rows.set(name, row.slice(separator + 1));
  }
  const requested = rows.get('path')?.toLowerCase();
  const target = repository.toLowerCase();
  if (rows.get('protocol') !== 'https' || rows.get('host') !== 'github.com' ||
      (requested !== target && requested !== `${target}.git`)) return;
  const { token } = await credential();
  process.stdout.write(`username=x-access-token\npassword=${token}\n\n`);
}

async function run(file, args, { cwd, env, quiet = false, capture = 0, input, renewAt }) {
  return new Promise((resolve, reject) => {
    const child = spawn(file, args, { cwd, env,
      stdio: capture ? [input === undefined ? 'ignore' : 'pipe', 'pipe', 'ignore'] : quiet ? 'ignore' : 'inherit' });
    let output = '';
    let renewal = false;
    let kill;
    const timer = renewAt === undefined ? undefined : setTimeout(() => {
      renewal = true;
      child.kill();
      kill = setTimeout(() => child.kill('SIGKILL'), 5000);
    }, Math.max(1, renewAt - Date.now()));
    child.stdout?.setEncoding('utf8');
    child.stdout?.on('data', chunk => {
      output += chunk;
      if (output.length > capture) child.kill();
    });
    child.stdin?.on('error', () => {});
    child.stdin?.end(input);
    child.once('error', () => {
      clearTimeout(timer);
      reject(fail(file === GH ? 'DEVELOPER_GITHUB_CLI_UNAVAILABLE' : 'DEVELOPER_GITHUB_GIT_UNAVAILABLE'));
    });
    child.once('close', (code, signal) => {
      clearTimeout(timer);
      clearTimeout(kill);
      if (renewal && signal) resolve(null);
      else if (capture) resolve(code === 0 && !signal && output.length <= capture ? output : '');
      else resolve(signal ? 1 : code);
    });
  });
}

async function cli(args) {
  const cwd = process.cwd();
  const watch = args[0] === 'run' && args[1] === 'watch' ||
    args[0] === 'pr' && args[1] === 'checks' && args.includes('--watch');
  for (;;) {
    const { token, expiresAt } = await credential();
    const status = await run(GH, args, { cwd, env: { ...process.env, GH_TOKEN: token, GH_PROMPT_DISABLED: '1' },
      renewAt: watch ? expiresAt - RENEW_BEFORE_MS + 100 : undefined });
    if (status !== null) return status;
  }
}

async function probe(checkPush) {
  const root = `repos/${repository}`;
  const cwd = process.cwd();
  // A public remote can serve refs anonymously. Independently prove Git's
  // effective helper obtained this lease without forwarding its stdout.
  const { token } = await credential();
  const filled = await run(GIT, ['credential', 'fill'], { cwd, capture: MAX_RECEIPT_BYTES,
    input: `protocol=https\nhost=github.com\npath=${repository}.git\n\n` });
  if (!filled.split('\n').includes(`password=${token}`)) throw fail('DEVELOPER_GITHUB_GIT_ACCESS_UNVERIFIED');
  const remote = `https://github.com/${repository}.git`;
  const ref = await run(GIT, ['ls-remote', '--exit-code', remote, 'HEAD'], { cwd, capture: 256 });
  const head = /^([a-f0-9]{40})\s+HEAD\s*$/.exec(ref)?.[1];
  if (!head)
    throw fail('DEVELOPER_GITHUB_GIT_ACCESS_UNVERIFIED');
  if (checkPush) {
    // receive-pack challenges even for a public repository. Dry-run exercises
    // normal transport and write authorization without creating a remote ref.
    for (const args of [
      ['init', '--quiet'],
      ['fetch', '--depth=1', '--no-tags', remote, 'HEAD'],
      ['push', '--dry-run', remote, `FETCH_HEAD:refs/heads/relay-qualification-${randomUUID()}`]
    ]) {
      if (await run(GIT, args, { cwd, quiet: true }) !== 0)
        throw fail('DEVELOPER_GITHUB_GIT_TRANSPORT_UNVERIFIED');
    }
  }
  const endpoints = ['/pulls?per_page=1', '/actions/runs?per_page=1',
    `/commits/${head}/check-runs?per_page=1`, `/commits/${head}/status`];
  const statuses = await Promise.all(endpoints.map(endpoint =>
    run('gh', ['api', '--hostname', 'github.com', root + endpoint], { cwd, quiet: true })));
  if (statuses.some(status => status !== 0)) throw fail('DEVELOPER_GITHUB_API_ACCESS_UNVERIFIED');
}

try {
  if (typeof scratch !== 'string' || !scratch.startsWith('/') ||
      !/^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/.test(repository ?? '')) throw fail('DEVELOPER_GITHUB_BINDING_INVALID');
  const [mode, ...args] = process.argv.slice(2);
  if (mode === 'git') await gitCredential(args[0]);
  else if (mode === 'cli') process.exitCode = await cli(args);
  else if (mode === 'probe') await probe(args[0] === '--push-dry-run');
  else throw fail('DEVELOPER_GITHUB_BINDING_INVALID');
} catch (error) {
  process.stderr.write((/^DEVELOPER_GITHUB_[A-Z_]{1,60}$/.test(error?.code ?? '')
    ? error.code : 'DEVELOPER_GITHUB_ISSUER_UNAVAILABLE') + '\n');
  process.exitCode = 1;
}
