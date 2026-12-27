import { spawn } from 'node:child_process';
import { createConnection } from 'node:net';
import { fileURLToPath } from 'node:url';
import { failure, identities, readMessage, repositoryPattern, sendMessage, tokenPattern } from './protocol.mjs';

const client = fileURLToPath(import.meta.url);
let clientState = '/opt/codex-relay-native-github/client-state';
let socketPath = process.env.RELAY_NATIVE_GITHUB_SOCKET ?? '/run/codex-relay-native-github.sock';
const signals = ['SIGINT', 'SIGTERM', 'SIGHUP'];

async function gitCredential(action) {
  if (action !== 'get') return;
  let input = '';
  for await (const chunk of process.stdin) {
    input += chunk;
    if (input.length > 4096) return;
    if (input.includes('\n\n')) break;
  }
  const fields = new Map();
  for (const row of input.trimEnd().split('\n')) {
    const index = row.indexOf('=');
    if (index < 1) return;
    const name = row.slice(0, index);
    if (!['protocol', 'host', 'path'].includes(name)) continue;
    if (fields.has(name)) return;
    fields.set(name, row.slice(index + 1));
  }
  const path = fields.get('path')?.toLowerCase();
  const repo = process.env.RELAY_NATIVE_GITHUB_REPO?.toLowerCase();
  const token = process.env.RELAY_NATIVE_GITHUB_TOKEN;
  if (fields.get('protocol') === 'https' && fields.get('host') === 'github.com' &&
      repo && (path === repo || path === repo + '.git') && tokenPattern.test(token ?? ''))
    process.stdout.write('username=x-access-token\npassword=' + token + '\n\n');
}

function clientEnvironment(tool, repository, token) {
  const env = Object.fromEntries(Object.entries(process.env).filter(([key]) =>
    !/^(?:GIT_CONFIG|GIT_TRACE|GIT_SSL|GIT_CURL_VERBOSE$|GH_|RELAY_(?:DEVELOPER_GITHUB|NATIVE_GITHUB)|GITHUB_(?:TOKEN|ENTERPRISE_TOKEN|API_URL|SERVER_URL)$)/.test(key)));
  return {
    ...env,
    RELAY_NATIVE_GITHUB_REPO: repository, RELAY_NATIVE_GITHUB_TOKEN: token,
    RELAY_NATIVE_GITHUB_CLIENT: client,
    HOME: clientState, GH_CONFIG_DIR: clientState, GH_HOST: 'github.com', GH_REPO: repository,
    GH_PROMPT_DISABLED: '1', GH_NO_UPDATE_NOTIFIER: '1',
    GIT_TERMINAL_PROMPT: '0', GIT_ASKPASS: '/bin/false', SSH_ASKPASS: '/bin/false',
    GIT_CONFIG_NOSYSTEM: '1', GIT_CONFIG_GLOBAL: '/dev/null', GIT_ALLOW_PROTOCOL: 'https',
    GIT_CONFIG_COUNT: '5',
    GIT_CONFIG_KEY_0: 'credential.helper', GIT_CONFIG_VALUE_0: '',
    GIT_CONFIG_KEY_1: 'credential.helper',
    GIT_CONFIG_VALUE_1: '!/usr/bin/node "$RELAY_NATIVE_GITHUB_CLIENT" --git-credential',
    GIT_CONFIG_KEY_2: 'credential.useHttpPath', GIT_CONFIG_VALUE_2: 'true',
    GIT_CONFIG_KEY_3: 'http.followRedirects', GIT_CONFIG_VALUE_3: 'false',
    GIT_CONFIG_KEY_4: 'http.extraHeader', GIT_CONFIG_VALUE_4: '',
    ...(tool === 'gh' ? { GH_TOKEN: token } : {})
  };
}

async function run(identity, repository, tool, args) {
  if (!identities.includes(identity)) throw failure('NATIVE_GITHUB_IDENTITY_REQUIRED');
  if (!repositoryPattern.test(repository ?? '')) throw failure('NATIVE_GITHUB_REPOSITORY_DENIED');
  // These client entry points expose credentials, alter shared authentication,
  // or execute aliases and extensions. The broker decides only token scope.
  if (!args.length || !(tool === 'git' && !args[0].startsWith('-') && !args[0].startsWith('credential')
      || tool === 'gh' && ['api', 'pr', 'run', 'issue', 'repo', 'workflow'].includes(args[0])))
    throw failure('NATIVE_GITHUB_CLIENT_COMMAND_INVALID');

  const socket = createConnection({ path: socketPath, allowHalfOpen: true });
  socket.on('error', () => socket.destroy());
  socket.setEncoding('utf8');
  let child;
  let interrupted = false;
  let kill;
  let expiry;
  function interrupt() {
    interrupted = true;
    if (!child?.pid || kill) return;
    const send = signal => {
      try { process.kill(-child.pid, signal); }
      catch (error) { if (error.code !== 'ESRCH') throw error; }
    };
    send('SIGTERM');
    kill = setTimeout(() => send('SIGKILL'), 3000);
  }
  function cancel() {
    interrupt();
    if (!child) socket.end();
  }
  for (const signal of signals) process.on(signal, cancel);
  socket.on('end', interrupt);
  socket.on('close', interrupt);
  try {
    const receipt = readMessage(socket);
    sendMessage(socket, { identity, repository });
    const { token, expiresAt, code } = await receipt;
    if (code) throw failure(code);
    if (!tokenPattern.test(token ?? '') || !Number.isSafeInteger(expiresAt) || expiresAt <= Date.now() + 5000)
      throw failure('NATIVE_GITHUB_RECEIPT_INVALID');
    let status = 1;
    if (!interrupted) {
      child = spawn(tool === 'git' ? '/usr/bin/git' : '/usr/bin/gh', args, {
        detached: true, stdio: 'inherit', env: clientEnvironment(tool, repository, token)
      });
      expiry = setTimeout(interrupt, expiresAt - Date.now() - 5000);
      status = await new Promise(resolve => {
        child.once('error', () => resolve(1));
        child.once('close', (code, signal) => resolve(signal ? 1 : code));
      });
    }
    socket.off('end', interrupt);
    socket.off('close', interrupt);
    const retirement = readMessage(socket);
    socket.end();
    const result = await retirement;
    if (!result.retired) throw failure(result.code ?? 'NATIVE_GITHUB_REVOCATION_PENDING');
    return interrupted ? 1 : status;
  } finally {
    clearTimeout(kill);
    clearTimeout(expiry);
    socket.destroy();
    for (const signal of signals) process.off(signal, cancel);
  }
}

try {
  const args = process.argv.slice(2);
  if (args[0] === '--git-credential') await gitCredential(args[1]);
  else {
    if (args[0] === '--broker-socket') {
      if (process.env.RELAY_NATIVE_GITHUB_SOCKET !== undefined)
        throw failure('NATIVE_GITHUB_SOCKET_OVERRIDE_CONFLICT');
      if (!args[1]?.startsWith('/') || args[2] !== '--client-state' || !args[3]?.startsWith('/'))
        throw failure('NATIVE_GITHUB_INSTANCE_INVALID');
      socketPath = args[1];
      clientState = args[3];
      args.splice(0, 4);
    }
    process.exitCode = await run(args[0], args[1], args[2], args.slice(3));
  }
} catch (error) {
  process.stderr.write((/^NATIVE_GITHUB_[A-Z_]+$/.test(error.code ?? '')
    ? error.code : 'NATIVE_GITHUB_CLIENT_UNAVAILABLE') + '\n');
  process.exitCode = 1;
}
