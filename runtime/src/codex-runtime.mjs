import { EXECUTION_CONSUMER as CONSUMER } from '../../consumer/consumer.mjs';
import { resolveCodexProfile } from './codex-profile.mjs';
import { OUTCOME_REPORTING_GUIDANCE, PROGRESS_BOUNDED_EXECUTION } from './execution-policy.mjs';
import { access, chmod, lstat, mkdir, readdir, rm, stat, unlink, writeFile } from "node:fs/promises";
import { constants as fsConstants } from "node:fs";
import { isAbsolute, join, relative, resolve, sep } from "node:path";
import { tmpdir } from "node:os";
import { spawn } from "node:child_process";
import { randomUUID } from "node:crypto";
import { reserveRuntimeDiagnostic, openRuntimeDiagnostic } from '../../controller/src/diagnostic-fallback.mjs';
import { captureSandboxIdentity } from './sandbox-cleanup.mjs';
import { CODEX_RESULT_SCHEMA } from "./codex-result-schema.mjs";
import { WriterBlockedError } from "./contracts.mjs";
import { captureCausalDiagnostic, createExecutionDiagnostic, diagnosticEnvironmentSnapshot, emitDiagnosticUnavailable, failureDiagnosticFromDetails, MAX_DEBUG_DIAGNOSTIC_BYTES, MAX_NORMAL_DIAGNOSTIC_BYTES, persistExecutionDiagnostic, readDiagnosticsConfig, safeDiagnosticStoreReference } from "../../controller/src/diagnostics.mjs";
import { createBoundedUtf8Capture } from "../../controller/src/utf8-capture.mjs";
import { normalizeCodexUsage } from "../../controller/src/codex-usage.mjs";
import { createCodexJsonlParser } from './codex-jsonl.mjs';
import { buildCodexProcessSpec } from './codex-process.mjs';
export { buildCodexProcessSpec, CODEX_SUDO_PATH, CODEX_RUNTIME_USER, CODEX_LAUNCHER_PATH } from './codex-process.mjs';
import { CODEX_LAUNCHER_PATH } from './codex-process.mjs';

export const CODEX_SANDBOX_NAME = ".codex-sandbox";
export const CODEX_INPUT_NAME = "task-input.md";
export const CODEX_SCHEMA_NAME = "codex-result-schema.json";
export const DEFAULT_CODEX_RUNTIME_TIMEOUT_MS = 90 * 60 * 1000;
export const CODEX_TERMINATION_GRACE_MS = 5000;
// Compatibility export: the cap now applies to one JSONL record; retained
// diagnostics and semantic result limits are independent of stream duration.
export const MAX_CODEX_FUNCTIONAL_STDOUT_BYTES = 16 * 1024 * 1024;
export { MAX_DEBUG_DIAGNOSTIC_BYTES, MAX_NORMAL_DIAGNOSTIC_BYTES };
export { createBoundedUtf8Capture } from "../../controller/src/utf8-capture.mjs";

export const CODEX_WRITER_IDENTITY = CONSUMER.writerIdentity;
export const CODEX_REMEDIATION_IDENTITY = CONSUMER.remediationIdentity;

const RUNTIME_DIRECTORIES = Object.freeze(["home", "config", "cache", "data", "state", "tmp"]);

function identityValues(identity = CODEX_WRITER_IDENTITY) {
  const value = typeof identity === "string" ? { name: identity, email: undefined } : identity;
  if (!value || typeof value.name !== "string" || value.name.trim() === "" || /[\r\n]/.test(value.name)) {
    throw new WriterBlockedError("GIT_IDENTITY_INVALID", "Codex runtime requires a bounded Git identity");
  }
  if (value.email !== undefined && (typeof value.email !== "string" || value.email.trim() === "" || /[\r\n]/.test(value.email))) {
    throw new WriterBlockedError("GIT_IDENTITY_INVALID", "Codex runtime requires a bounded Git email");
  }
  return { name: value.name, email: value.email ?? `${value.name}@users.noreply.github.com` };
}

export function buildCodexEnvironment(source = process.env, { sandboxRoot = join(tmpdir(), CODEX_SANDBOX_NAME), gitIdentity = CODEX_WRITER_IDENTITY } = {}) {
  const allowed = new Set(["PATH", "SystemRoot", "WINDIR", "ComSpec", "PATHEXT", "LANG", "LC_ALL", "TZ"]);
  const env = Object.fromEntries(Object.entries(source ?? {}).filter(([key]) => allowed.has(key)));
  const root = resolve(sandboxRoot);
  const home = join(root, "home");
  const config = join(root, "config");
  const cache = join(root, "cache");
  const data = join(root, "data");
  const state = join(root, "state");
  const temp = join(root, "tmp");
  env.HOME = home;
  env.USERPROFILE = home;
  env.CODEX_HOME = home;
  env.XDG_CONFIG_HOME = config;
  env.XDG_CACHE_HOME = cache;
  env.XDG_DATA_HOME = data;
  env.XDG_STATE_HOME = state;
  env.OPENSSL_CONF = join(config, "openssl.cnf");
  env.TMP = temp;
  env.TEMP = temp;
  env.TMPDIR = temp;
  env.CODEX_TASK_ROOT = process.cwd();
  env.CODEX_SANDBOX_ROOT = root;
  env.CODEX_ALLOWED_INPUT_ROOT = root;
  // Git must not consult system, user, credential-helper, or SSH-agent state.
  env.GIT_CONFIG_NOSYSTEM = "1";
  env.GIT_CONFIG_GLOBAL = process.platform === "win32" ? "NUL" : "/dev/null";
  env.GIT_CONFIG_SYSTEM = process.platform === "win32" ? "NUL" : "/dev/null";
  env.GIT_TERMINAL_PROMPT = "0";
  env.GCM_INTERACTIVE = "Never";
  env.GIT_OPTIONAL_LOCKS = "0";
  env.GIT_SSH_COMMAND = "false";
  const identity = identityValues(gitIdentity);
  env.GIT_AUTHOR_NAME = identity.name;
  env.GIT_AUTHOR_EMAIL = identity.email;
  env.GIT_COMMITTER_NAME = identity.name;
  env.GIT_COMMITTER_EMAIL = identity.email;
  return env;
}

export function buildCheckoutCodexEnvironment(source = process.env, { checkoutRoot, gitIdentity = CODEX_WRITER_IDENTITY } = {}) {
  if (typeof checkoutRoot !== "string" || checkoutRoot.trim() === "") {
    throw new WriterBlockedError("CODEX_PATH_PREFLIGHT_INVALID", "Codex checkout root is required");
  }
  const root = resolve(checkoutRoot);
  const sandboxRoot = join(root, CODEX_SANDBOX_NAME);
  const env = buildCodexEnvironment(source, { sandboxRoot, gitIdentity });
  env.CODEX_TASK_ROOT = root;
  env.CODEX_SANDBOX_ROOT = sandboxRoot;
  env.CODEX_ALLOWED_INPUT_ROOT = sandboxRoot;
  env.GIT_CONFIG_COUNT = "1";
  env.GIT_CONFIG_KEY_0 = "safe.directory";
  env.GIT_CONFIG_VALUE_0 = root;
  return env;
}

export async function grantSharedCheckoutAccess(root) {
  if (process.platform === "win32") return;
  const entry = await lstat(root);
  if (entry.isSymbolicLink()) return;
  if (entry.isDirectory()) {
    await chmod(root, (entry.mode & 0o7777) | 0o2770);
    for (const child of await readdir(root)) await grantSharedCheckoutAccess(join(root, child));
    return;
  }
  if (entry.isFile()) {
    const mode = entry.mode & 0o7777;
    await chmod(root, mode | 0o060 | ((mode & 0o100) ? 0o010 : 0));
  }
}

function inside(candidate, root) {
  const value = relative(root, candidate);
  return value !== "" && value !== ".." && !value.startsWith(`..${sep}`) && !isAbsolute(value);
}

async function assertWritableDirectory(directory, label, { onWarning, removeProbe }) {
  const probe = join(directory, `.codex-write-probe-${process.pid}-${Date.now()}-${Math.random().toString(16).slice(2)}`);
  try {
    await access(directory, fsConstants.W_OK | fsConstants.X_OK);
    await writeFile(probe, "", { flag: "wx", mode: 0o660 });
  } catch (error) {
    throw Object.assign(new WriterBlockedError("CODEX_PATH_PREFLIGHT_FAILED", `Codex runtime path is not writable: ${label}`), { cause: error });
  } finally {
    try { await removeProbe(probe, { force: true }); }
    catch (error) { onWarning(error, 'preflight-probe-cleanup'); }
  }
}

async function assertNoSymlinkComponents(root, normalized) {
  if (normalized === ".") return;
  let current = root;
  for (const segment of normalized.split("/")) {
    current = join(current, segment);
    try {
      const entry = await lstat(current);
      if (entry.isSymbolicLink()) throw new WriterBlockedError("CODEX_PATH_PREFLIGHT_FAILED", `Runtime path contains a symlink: ${normalized}`);
    } catch (error) {
      if (error instanceof WriterBlockedError) throw error;
      if (error.code === "ENOENT" || error.code === "ENOTDIR") return;
      throw error;
    }
  }
}

export async function preflightCodexWorkspace({ cwd, sandboxRoot, onWarning = () => {}, removeProbe = rm } = {}) {
  if (typeof cwd !== "string" || cwd.trim() === "") throw new WriterBlockedError("CODEX_PATH_PREFLIGHT_INVALID", "Codex checkout root is required");
  const checkoutRoot = resolve(cwd);
  const rootEntry = await lstat(checkoutRoot).catch(error => { throw Object.assign(new WriterBlockedError("CODEX_PATH_PREFLIGHT_FAILED", "Codex checkout root is unavailable"), { cause: error }); });
  if (!rootEntry.isDirectory() || rootEntry.isSymbolicLink()) throw new WriterBlockedError("CODEX_PATH_PREFLIGHT_FAILED", "Codex checkout root must be a real directory");

  const runtimeRoot = resolve(sandboxRoot ?? join(checkoutRoot, CODEX_SANDBOX_NAME));
  if (!inside(runtimeRoot, checkoutRoot)) throw new WriterBlockedError("CODEX_PATH_PREFLIGHT_INVALID", "Codex sandbox must remain inside the checkout");
  await assertNoSymlinkComponents(checkoutRoot, relative(checkoutRoot, runtimeRoot));
  await mkdir(runtimeRoot, { recursive: true, mode: 0o2770 });
  const runtimeEntry = await lstat(runtimeRoot);
  if (runtimeEntry.isSymbolicLink() || !runtimeEntry.isDirectory()) throw new WriterBlockedError("CODEX_PATH_PREFLIGHT_FAILED", "Codex sandbox must be a real directory");
  for (const name of RUNTIME_DIRECTORIES) {
    const directory = join(runtimeRoot, name);
    await mkdir(directory, { recursive: true, mode: 0o2770 });
    const entry = await lstat(directory);
    if (entry.isSymbolicLink() || !entry.isDirectory()) throw new WriterBlockedError("CODEX_PATH_PREFLIGHT_FAILED", `Codex runtime directory is not a real directory: ${name}`);
  }
  await grantSharedCheckoutAccess(runtimeRoot);
  await assertWritableDirectory(runtimeRoot, CODEX_SANDBOX_NAME, { onWarning, removeProbe });
  for (const name of RUNTIME_DIRECTORIES) await assertWritableDirectory(join(runtimeRoot, name), `${CODEX_SANDBOX_NAME}/${name}`, { onWarning, removeProbe });

  await assertWritableDirectory(checkoutRoot, "repository checkout", { onWarning, removeProbe });
  return { checkoutRoot, sandboxRoot: runtimeRoot, directories: RUNTIME_DIRECTORIES.map(name => join(runtimeRoot, name)) };
}

export function parseLauncherDiagnostic(stderr, { truncated = false } = {}) {
  const lines = String(stderr ?? "").split(/\r?\n/).filter(Boolean);
  for (const line of lines.reverse()) {
    try {
      const value = JSON.parse(line);
      if (value?.source !== "relay-codex-launcher" || value?.schemaVersion !== 1) continue;
      if (typeof value.code !== "string" || !/^[A-Z0-9_]{1,80}$/.test(value.code)) continue;
      // The launcher reports total observed bytes, which can exceed its capture
      // cap. Bound the numeric representation, not that observation to the cap.
      if (!Number.isSafeInteger(value.bytes) || value.bytes < 0) continue;
      if (typeof value.preview !== "string" || Buffer.byteLength(value.preview, "utf8") > 1024) continue;
      if (/[\u0000-\u001f\u007f-\u009f]/.test(value.preview)) continue;
      const debug = value.debug && typeof value.debug === "object" && typeof value.debug.stderr === "string" && Buffer.byteLength(value.debug.stderr, "utf8") <= MAX_DEBUG_DIAGNOSTIC_BYTES
        ? { pid: Number.isInteger(value.debug.pid) ? value.debug.pid : null, ppid: Number.isInteger(value.debug.ppid) ? value.debug.ppid : null, stderr: value.debug.stderr }
        : undefined;
      return {
        code: value.code,
        bytes: value.bytes,
        truncated: value.truncated === true || truncated,
        preview: value.preview,
        childState: value.childState ?? (typeof value.childStarted === "boolean" ? (value.childStarted ? "started" : "not_started") : "unknown"),
        childStarted: typeof value.childStarted === "boolean" ? value.childStarted : null,
        containment: ['reaped', 'not_required'].includes(value.containment) ? value.containment : 'unknown',
        // These describe the inner Codex child; process.exitCode/signal in the
        // persisted bundle describe the outer governed launcher process.
        childExitCode: Number.isInteger(value.childExitCode) && value.childExitCode >= 0 && value.childExitCode <= 255 ? value.childExitCode : null,
        signal: typeof value.signal === "string" && /^SIG[A-Z0-9]{1,29}$/.test(value.signal) ? value.signal : null,
        primaryCause: value.primaryCause ?? null,
        ...(debug ? { debug } : {})
      };
    } catch { /* Ignore non-diagnostic child output. */ }
  }
  return { code: "UNCLASSIFIED_CHILD_FAILURE", bytes: Buffer.byteLength(String(stderr ?? ""), "utf8"), truncated, preview: "", childStarted: null, childState: "unknown", childExitCode: null, signal: null, primaryCause: null };
}

export function parseCodexJsonLines(stdout, evidence = {}) {
  const parser = createCodexJsonlParser(evidence);
  parser.push(String(stdout ?? ''));
  const result = parser.finish();
  if (evidence.codexStdoutTruncated === true) evidence.codexUsage = normalizeCodexUsage();
  return result;
}

export function terminateCodexChild(child, { onError = () => {} } = {}) {
  return new Promise(resolve => {
    if (!child || typeof child.kill !== "function" || typeof child.once !== "function") {
      resolve(false);
      return;
    }
    let timer;
    let settled = false;
    const finish = terminated => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      child.removeListener?.("close", onClose);
      resolve(terminated);
    };
    const onClose = () => finish(true);
    child.once("close", onClose);
    const force = () => {
      if (settled) return;
      clearTimeout(timer);
      try { child.kill("SIGKILL"); } catch (error) { onError(error); /* The outer process-group owner still owns final containment. */ }
      timer = setTimeout(() => finish(false), CODEX_TERMINATION_GRACE_MS);
    };
    timer = setTimeout(force, CODEX_TERMINATION_GRACE_MS);
    try {
      if (child.kill("SIGTERM") === false) force();
    } catch (error) {
      onError(error);
      force();
    }
  });
}

function filesystemSnapshot(paths, secrets) {
  return Promise.all(paths.map(async ([name, path]) => {
    try {
      const value = await stat(path);
      return [name, { exists: true, type: value.isDirectory() ? "directory" : value.isFile() ? "file" : "other", bytes: value.size, mode: (value.mode & 0o7777).toString(8), uid: value.uid, gid: value.gid }];
    } catch (error) {
      return [name, { exists: error.code === 'ENOENT' ? false : null, availability: 'unavailable',
        causalEvidence: captureCausalDiagnostic({ error, phase: 'diagnostic-capture', operation: 'filesystem-snapshot', secrets }, { compact: true }) }];
    }
  })).then(entries => Object.fromEntries(entries));
}

export function resolvedCodexRuntimeTimeoutMs(value) {
  const configured = Number(value ?? DEFAULT_CODEX_RUNTIME_TIMEOUT_MS);
  return Number.isInteger(configured) && configured >= 1000 && configured <= 2 * 60 * 60 * 1000 ? configured : DEFAULT_CODEX_RUNTIME_TIMEOUT_MS;
}

function addDiagnosticDetails(error, diagnostic, store, childStarted) {
  if (!(error instanceof WriterBlockedError)) return;
  const details = error.details && typeof error.details === "object" ? error.details : {};
  const childActuallyStarted = diagnostic ? diagnostic.childStarted === true : childStarted === true;
  const resultParseFailure = ["CODEX_JSON_INVALID", "CODEX_RESULT_MISSING", "CODEX_RESULT_INVALID"].includes(error.code);
  // The launcher process exit is not the inner Codex child's exit. Missing
  // inner evidence stays unavailable, even when the outer process exited 64.
  const inner = diagnostic ? {
    diagnosticCode: diagnostic.code, diagnosticBytes: diagnostic.bytes, diagnosticTruncated: diagnostic.truncated,
    childExitCode: diagnostic.childExitCode, signal: diagnostic.signal,
    childStarted: diagnostic.childStarted, childState: diagnostic.childState,
    primaryCause: /^[A-Z][A-Z0-9_]{0,79}$/.test(diagnostic.primaryCause ?? '') ? diagnostic.primaryCause
      : !['CODEX_EXIT_OK', 'UNCLASSIFIED_CHILD_FAILURE'].includes(diagnostic.code) ? diagnostic.code : details.primaryCause ?? null
  } : {};
  const enriched = {
    ...details,
    ...(typeof childStarted === "boolean" ? { childStarted, childState: childStarted ? 'started' : 'not_started' } : {}),
    ...inner,
    // Refresh the nested reference too: an earlier generic runtime checkpoint
    // must not shadow the diagnostic received from the governed launcher.
    ...(diagnostic ? { failureDiagnostic: { ...details.failureDiagnostic, ...inner,
      bytes: diagnostic.bytes, truncated: diagnostic.truncated } } : {}),
    ...(store ? { diagnosticStore: store } : {})
  };
  const failureDiagnostic = failureDiagnosticFromDetails(enriched, {
    fallbackCode: error.code,
    fallbackStage: details.stage ?? (resultParseFailure ? "result-parse" : childActuallyStarted ? "codex-child" : "launcher"),
    fallbackBoundary: details.boundary ?? (resultParseFailure ? "result-parse" : childActuallyStarted ? "codex-child" : "launcher")
  });
  error.details = {
    ...enriched,
    ...(failureDiagnostic ? { failureDiagnostic } : {})
  };
}

export async function runGovernedCodexTask({
  operation,
  attemptId,
  profile,
  inputText,
  cwd,
  targetNumber,
  buildArgs,
  executable = CODEX_LAUNCHER_PATH,
  env = process.env,
  gitIdentity = CODEX_WRITER_IDENTITY,
  spawnImpl = spawn,
  appServer,
  taskTitle,
  evidence = {},
  diagnosticStore = persistExecutionDiagnostic,
  fallbackStore = reserveRuntimeDiagnostic,
  existingFallback = false,
  openFallback = openRuntimeDiagnostic,
  createDiagnostic = createExecutionDiagnostic,
  readDiagnosticConfig = readDiagnosticsConfig,
  writeDiagnosticFallback,
  resultSchema = CODEX_RESULT_SCHEMA,
  signal
}) {
  const executionId = attemptId ?? `codex-${randomUUID()}`;
  evidence.codexUsage = normalizeCodexUsage();
  evidence.codexContainment = 'not_required';
  // Reservation precedes workspace mutation and execution. A full or failed
  // independent store prevents another attempt from consuming evidence space.
  const capsule = await (existingFallback ? openFallback : fallbackStore)({ executionId });
  if (!capsule) throw new WriterBlockedError('RUNTIME_DIAGNOSTIC_MISSING', 'The reserved runtime diagnostic is unavailable');
  let checkoutRoot, stagingDir, inputPath, schemaPath;
  let diagnosticMode = 'normal';
  const diagnosticStartedAt = new Date().toISOString();
  const diagnosticPhases = ["start"];
  let taskInput = '', schemaText = '';
  let state = { executionId, stage: 'worker', boundary: 'worker', operation: 'runtime-validation',
    lastSuccessfulBoundary: 'dispatcher', childState: 'not_started', containment: 'unknown',
    cleanup: 'pending', persistence: 'pending', retention: 'unknown', sandboxCreated: false, inputSchemaCreated: false };
  const checkpoint = async changes => { state = { ...state, ...changes }; await capsule.write(state); };
  const secrets = { codexAccessToken: env?.CODEX_ACCESS_TOKEN ?? '', githubToken: env?.GITHUB_TOKEN ?? '' };
  let child;
  let childEnv;
  let finalProcessSpec;
  let stdout = "";
  let stderr = "";
  let stdoutBytes = 0;
  let stderrBytes = 0;
  let childExitCode = null;
  let childSignal = null;
  let childLaunchError = false;
  let launcherDiagnostic;
  let pendingError;
  let warningError;
  const auxiliaryErrors = [];
  const observeAuxiliaryError = (error, operation) => {
    if (auxiliaryErrors.length < 4) auxiliaryErrors.push(captureCausalDiagnostic({ error, executionId, phase: state.stage, operation, secrets }, { compact: true }));
  };
  const publicState = () => { const { causalEvidence, secondaryEvidence, recorderFailure, ...safe } = state; return safe; };
  let stdoutCapture = createBoundedUtf8Capture(MAX_NORMAL_DIAGNOSTIC_BYTES);
  const jsonlParser = createCodexJsonlParser(evidence, secrets, { speed: profile?.speed });
  let stderrCapture = createBoundedUtf8Capture(MAX_NORMAL_DIAGNOSTIC_BYTES);
  let stdoutCapturedBytes = 0;
  let stderrCapturedBytes = 0;
  let stdoutTruncated = false;
  let stderrTruncated = false;
  let streamsFinalized = false, jsonlResult, jsonlError;
  const finalizeStreams = () => {
    if (streamsFinalized) return;
    streamsFinalized = true;
    try { jsonlResult = jsonlParser.finish(); } catch (error) { jsonlError = error; }
    const stdoutResult = stdoutCapture.finish();
    const stderrResult = stderrCapture.finish();
    stdout = stdoutResult.value;
    stderr = stderrResult.value;
    stdoutBytes = stdoutResult.total;
    stderrBytes = stderrResult.total;
    stdoutCapturedBytes = stdoutResult.captured;
    stderrCapturedBytes = stderrResult.captured;
    stdoutTruncated = stdoutResult.truncated;
    stderrTruncated = stderrResult.truncated;
  };

  try {
    await checkpoint({});
    if (signal?.aborted) throw new WriterBlockedError('EXECUTION_CANCELLED', 'Governed execution was cancelled before launch');
    profile = resolveCodexProfile(profile);
    if (typeof inputText !== 'string' || inputText.length === 0) throw new WriterBlockedError('CODEX_INPUT_MISSING', 'Codex requires the exact admitted task input');
    if (typeof buildArgs !== 'function') throw new WriterBlockedError('CODEX_ARGUMENTS_MISSING', 'Codex runtime requires a typed argument builder');
    buildCodexProcessSpec({ args: [], executable });
    if (typeof cwd !== 'string' || cwd.trim() === '') throw new WriterBlockedError('CODEX_PATH_PREFLIGHT_INVALID', 'Codex checkout root is required');
    checkoutRoot = resolve(cwd);
    stagingDir = join(checkoutRoot, CODEX_SANDBOX_NAME);
    inputPath = join(stagingDir, CODEX_INPUT_NAME);
    schemaPath = join(stagingDir, CODEX_SCHEMA_NAME);
    await checkpoint({ operation: 'diagnostic-config', pathContext: 'diagnostic-store' });
    diagnosticMode = (await readDiagnosticConfig()).mode;
    stderrCapture = createBoundedUtf8Capture(diagnosticMode === 'debug' ? MAX_DEBUG_DIAGNOSTIC_BYTES : MAX_NORMAL_DIAGNOSTIC_BYTES);
    stdoutCapture = createBoundedUtf8Capture(diagnosticMode === 'debug' ? MAX_DEBUG_DIAGNOSTIC_BYTES : MAX_NORMAL_DIAGNOSTIC_BYTES);
    const executionGuidance = operation === 'owner-smoke' ? '' : `${OUTCOME_REPORTING_GUIDANCE}\n\n${PROGRESS_BOUNDED_EXECUTION}`;
    taskInput = `${inputText}\n\n${executionGuidance}\nRuntime budget: this invocation has ${Math.floor(resolvedCodexRuntimeTimeoutMs(env?.CODEX_RUNTIME_TIMEOUT_MS) / 1000)} seconds for Codex execution. Preserve useful progress before the deadline; containment and trusted publication have separate outer time. Consumer configuration owns this budget.\n`;
    schemaText = `${JSON.stringify(resultSchema)}\n`;
    await checkpoint({ operation: 'sandbox-preflight', pathContext: 'sandbox' });
    // Existing sandboxes may be the last evidence of an earlier failed attempt.
    const existing = await lstat(stagingDir).catch(error => { if (error.code === 'ENOENT') return null; throw error; });
    if (existing) throw new WriterBlockedError('CODEX_SANDBOX_ALREADY_EXISTS', 'Existing runtime artifacts require inspection');
    await preflightCodexWorkspace({ cwd: checkoutRoot, sandboxRoot: stagingDir, onWarning: observeAuxiliaryError });
    await checkpoint({ sandboxCreated: true, sandboxIdentity: await captureSandboxIdentity(stagingDir),
      lastSuccessfulBoundary: 'worker', operation: 'input-schema-write', pathContext: 'input' });
    diagnosticPhases.push("sandbox-created", "path-preflight-passed");
    await writeFile(inputPath, taskInput, { mode: 0o660 });
    await writeFile(schemaPath, schemaText, { mode: 0o660 });
    // A task-local config supports ordinary key/CSR fixtures without mounting
    // host OpenSSL includes, engines, private keys or provider policy.
    await writeFile(join(stagingDir, "config", "openssl.cnf"), "[req]\ndistinguished_name = req_distinguished_name\n[req_distinguished_name]\n", { flag: "wx", mode: 0o660 });
    if (process.platform !== "win32") {
      await chmod(inputPath, 0o660);
      await chmod(schemaPath, 0o660);
      await chmod(join(stagingDir, "config", "openssl.cnf"), 0o660);
    }
    diagnosticPhases.push("input-schema-written");
    await checkpoint({ inputSchemaCreated: true, operation: 'build-arguments', pathContext: 'sandbox' });
    childEnv = buildCodexEnvironment(env, { sandboxRoot: stagingDir, gitIdentity });
    childEnv.CODEX_TASK_ROOT = checkoutRoot;
    childEnv.CODEX_SANDBOX_ROOT = stagingDir;
    childEnv.CODEX_ALLOWED_INPUT_ROOT = stagingDir;
    childEnv.GIT_CONFIG_COUNT = "1";
    childEnv.GIT_CONFIG_KEY_0 = "safe.directory";
    childEnv.GIT_CONFIG_VALUE_0 = checkoutRoot;
    const args = buildArgs({ inputPath, schemaPath, cwd: checkoutRoot, profile, operation, targetNumber });
    if (!Array.isArray(args) || args.some(value => typeof value !== "string")) throw new WriterBlockedError("CODEX_ARGUMENTS_INVALID", "Codex argument builder returned an invalid command shape");
    finalProcessSpec = buildCodexProcessSpec({ args, executable });
    evidence.codexCommand = [finalProcessSpec.command, ...finalProcessSpec.args.map(value => value === inputPath ? "[INPUT_PATH]" : value === schemaPath ? "[OUTPUT_SCHEMA]" : value)];
    await checkpoint({ stage: 'launcher', boundary: 'launcher', operation: 'launcher-spawn', childState: 'unknown' });
    if (signal?.aborted) throw new WriterBlockedError('EXECUTION_CANCELLED', 'Governed execution was cancelled before launch');
    evidence.codexContainment = 'unknown';
    // Stdin belongs to the fixed launcher, not Codex (whose input is the
    // admitted file). Keeping this pipe open binds the model UID's lifetime
    // to this dispatcher, including abrupt dispatcher death across sudo.
    try {
      child = spawnImpl(finalProcessSpec.command, finalProcessSpec.args, { cwd: checkoutRoot, env: childEnv, stdio: ["pipe", "pipe", "pipe"], detached: false, windowsHide: true });
    } catch (error) {
      childLaunchError = true;
      evidence.codexChildStarted = false;
      evidence.codexContainment = 'not_required';
      throw Object.assign(new WriterBlockedError("PROCESS_START_FAILED", "Codex launcher could not be started", { childStarted: false, primaryCause: error?.code, cause: error?.code }), { runtimeCause: error });
    }
    evidence.codexChildStarted = null;
    child.once("spawn", () => {
      evidence.launcherStarted = true;
      state.operation = 'launcher-wait';
      diagnosticPhases.push("launcher-started");
    });
    child.stdout.on("data", chunk => { stdoutCapture.push(chunk); jsonlParser.push(chunk); });
    child.stderr.on("data", chunk => stderrCapture.push(chunk));
    child.stdin?.on('error', error => observeAuxiliaryError(error, 'launcher-stdin'));
    const timeoutMs = resolvedCodexRuntimeTimeoutMs(env?.CODEX_RUNTIME_TIMEOUT_MS);
    const exit = await new Promise((resolveExit, rejectExit) => {
      let settled = false;
      const cancel = () => { evidence.codexTerminationRequested = true; child.stdin?.end(); };
      signal?.addEventListener('abort', cancel, { once: true });
      const finish = () => { clearTimeout(timer); signal?.removeEventListener('abort', cancel); child.stdin?.destroy(); };
      const timer = setTimeout(async () => {
        if (settled) return;
        evidence.codexTimeoutMs = timeoutMs;
        evidence.codexTerminationRequested = true;
        settled = true;
        finish();
        const terminated = await terminateCodexChild(child, { onError: error => observeAuxiliaryError(error, 'terminate-child') });
        evidence.codexTerminationConfirmed = terminated;
        if (!terminated) {
          child.stdout?.destroy?.();
          child.stderr?.destroy?.();
          child.unref?.();
        }
        rejectExit(new WriterBlockedError("CODEX_RUNTIME_TIMEOUT", "Codex execution exceeded the bounded runtime; the owner must reap the governed execution group before terminal routing state is written"));
      }, timeoutMs);
      child.on("error", error => {
        childLaunchError = true;
        if (!child.pid) evidence.codexChildStarted = false;
        if (!settled) { settled = true; finish(); rejectExit(Object.assign(new WriterBlockedError("PROCESS_START_FAILED", "Codex launcher failed before completing", { childStarted: evidence.codexChildStarted, primaryCause: error?.code, cause: error?.code }), { runtimeCause: error })); }
      });
      for (const [name, stream] of [['stdout', child.stdout], ['stderr', child.stderr]]) stream?.on('error', error => {
        state.operation = `launcher-${name}`;
        observeAuxiliaryError(error, `launcher-${name}`);
        if (!settled) { settled = true; finish(); rejectExit(Object.assign(new WriterBlockedError('CODEX_STREAM_FAILED', 'Codex output could not be observed completely'), { runtimeCause: error })); }
      });
      child.on("close", (code, signal) => {
        if (!settled) { settled = true; finish(); resolveExit({ code, signal }); }
      });
      if (signal?.aborted) cancel();
    });
    finalizeStreams();
    childExitCode = exit.code;
    childSignal = exit.signal;
    diagnosticPhases.push("child-closed");
    await checkpoint({ stage: 'codex-child', boundary: 'codex-child', operation: 'child-result',
      lastSuccessfulBoundary: 'launcher' });
    evidence.codexExitCode = childExitCode;
    evidence.codexStdoutBytes = stdoutBytes;
    evidence.codexStdoutCapturedBytes = stdoutCapturedBytes;
    evidence.codexStdoutTruncated = stdoutTruncated;
    launcherDiagnostic = parseLauncherDiagnostic(stderr, { truncated: stderrTruncated });
    evidence.codexContainment = launcherDiagnostic.containment ?? 'unknown';
    if (signal?.aborted) {
      evidence.codexChildStarted = launcherDiagnostic.childStarted;
      throw new WriterBlockedError('EXECUTION_CANCELLED', 'Governed execution was cancelled', { childStarted: evidence.codexChildStarted });
    }
    if (childExitCode !== 0 || childSignal) {
      launcherDiagnostic = parseLauncherDiagnostic(stderr, { truncated: stderrTruncated });
      evidence.codexChildStarted = launcherDiagnostic.childStarted;
      evidence.codexStderrBytes = launcherDiagnostic.bytes;
      evidence.codexStderrCapturedBytes = stderrCapturedBytes;
      evidence.codexStderrTruncated = launcherDiagnostic.truncated || stderrTruncated;
      evidence.codexFailureClass = launcherDiagnostic.code;
      evidence.codexDiagnosticPreview = launcherDiagnostic.preview;
      evidence.codexDiagnosticTruncated = launcherDiagnostic.truncated;
      if (launcherDiagnostic.code === "CODEX_LAUNCHER_OUTPUT_TOO_LARGE") {
        throw new WriterBlockedError("CODEX_OUTPUT_TOO_LARGE", "Codex functional stdout exceeded the bounded byte limit", { outputBytes: stdoutBytes, outputCapturedBytes: stdoutCapturedBytes, outputLimit: MAX_CODEX_FUNCTIONAL_STDOUT_BYTES });
      }
      throw new WriterBlockedError("CODEX_NONZERO_EXIT", "Codex execution did not complete successfully", { childExitCode, diagnosticCode: launcherDiagnostic.code, diagnosticBytes: launcherDiagnostic.bytes, diagnosticTruncated: launcherDiagnostic.truncated, childStarted: evidence.codexChildStarted });
    }
    evidence.codexStderrBytes = stderrBytes;
    evidence.codexStderrCapturedBytes = stderrCapturedBytes;
    evidence.codexStderrTruncated = stderrTruncated;
    launcherDiagnostic = parseLauncherDiagnostic(stderr, { truncated: stderrTruncated });
    evidence.codexChildStarted = launcherDiagnostic.childStarted;
    await checkpoint({ stage: 'result-parse', boundary: 'result-parse', operation: 'result-parse',
      childState: launcherDiagnostic.childState, lastSuccessfulBoundary: 'codex-child' });
    if (jsonlError) throw jsonlError;
    const result = jsonlResult;
    evidence.codexChildStarted = true;
    await checkpoint({ stage: 'finalization', boundary: 'finalization', operation: 'runtime-finalization',
      childState: 'started', lastSuccessfulBoundary: 'result-parse' });
    if (appServer?.setThreadName && result.threadId !== "UNAVAILABLE") {
      try { await appServer.setThreadName(result.threadId, taskTitle); }
      catch (error) { evidence.threadNameWarning = true; warningError = error; }
    }
    return result;
  } catch (error) {
    pendingError = error instanceof WriterBlockedError ? error : new WriterBlockedError(
      /^[A-Z][A-Z0-9_]{0,79}$/.test(error?.code ?? '') ? error.code : 'RUNTIME_UNEXPECTED_FAILURE',
      'Governed runtime failed; inspect the protected diagnostic reference');
    pendingError.runtimeCause = error?.runtimeCause ?? error;
    throw pendingError;
  } finally {
    let finalizationError;
    let store;
    const safeCode = (error, fallback) => /^[A-Z][A-Z0-9_]{0,79}$/.test(error?.code ?? '') ? error.code : fallback;
    const cause = pendingError?.runtimeCause ?? pendingError;
    // Observe streams before a fallible recorder update. A failed capsule write
    // must not prevent the independent primary store from seeing the cause.
    finalizeStreams();
    if (!launcherDiagnostic && !childLaunchError && child) launcherDiagnostic = parseLauncherDiagnostic(stderr, { truncated: stderrTruncated });
    if (launcherDiagnostic) evidence.codexContainment = launcherDiagnostic.containment ?? 'unknown';
    const nativeErrors = jsonlParser.diagnostics();
    const hasNativeErrors = nativeErrors.events.length > 0;
    if (pendingError && launcherDiagnostic) addDiagnosticDetails(pendingError, launcherDiagnostic, undefined, evidence.codexChildStarted);
    state = { ...state, childState: evidence.codexChildStarted === true ? 'started' : evidence.codexChildStarted === false ? 'not_started' : state.childState,
      ...(launcherDiagnostic ? { childExitCode: launcherDiagnostic.childExitCode, signal: launcherDiagnostic.signal } : {}),
      ...(pendingError ? { primaryCause: pendingError.details?.primaryCause ?? (launcherDiagnostic ? null : pendingError.code),
        failureDiagnostic: { ...pendingError.details?.failureDiagnostic, code: pendingError.code,
          primaryCause: pendingError.details?.primaryCause ?? (launcherDiagnostic ? null : pendingError.code),
          stage: pendingError.details?.failureDiagnostic?.stage ?? state.stage,
          boundary: pendingError.details?.failureDiagnostic?.boundary ?? state.boundary, operation: state.operation,
          syscall: cause?.syscall, pathContext: state.pathContext } } : {}),
      ...((pendingError || warningError || auxiliaryErrors.length || hasNativeErrors) ? { causalEvidence: captureCausalDiagnostic({
        error: cause ?? warningError, executionId, phase: state.stage,
        operation: warningError && !pendingError ? 'thread-name' : state.operation,
        stdout: { text: stdout, bytes: stdoutBytes, truncated: stdoutTruncated },
        stderr: { text: stderr, bytes: stderrBytes, truncated: stderrTruncated },
        exitCode: childExitCode, signal: childSignal,
        native: { codexErrors: nativeErrors.events.slice().reverse().map(event => ({ type: event.type,
          message: event.message?.text, native: event.native?.text })), omittedCodexErrorEvents: nativeErrors.omittedEvents,
          auxiliaryErrors, launcherDiagnostic }, secrets }) } : {}) };
    let checkpointError;
    try { await checkpoint({ cleanup: 'pending', retention: 'unknown' }); }
    catch (error) {
      checkpointError = error;
      state.recorderFailure = captureCausalDiagnostic({ error, executionId, phase: 'diagnostic-persistence', operation: 'persist-fallback', secrets }, { compact: true });
    }
    try {
      const shouldPersist = pendingError || warningError || auxiliaryErrors.length || hasNativeErrors || checkpointError || diagnosticMode === 'debug';
      if (shouldPersist) {
        const filesystem = checkoutRoot ? await filesystemSnapshot([
          ['checkout', checkoutRoot], ['git', join(checkoutRoot, '.git')], ['sandbox', stagingDir], ['input', inputPath], ['schema', schemaPath]], secrets) : {};
        const diagnostic = createDiagnostic({
          executionId, mode: diagnosticMode, startedAt: diagnosticStartedAt, endedAt: new Date().toISOString(),
          phase: state.stage, phases: diagnosticPhases, lifecycle: { ...state, cleanupComplete: false, cleanupRequiredByOwner: true },
          pid: child?.pid, ppid: process.ppid, cwd: checkoutRoot, executable: finalProcessSpec?.command ?? executable,
          argv: finalProcessSpec?.args ?? [], env: childEnv ? diagnosticEnvironmentSnapshot(childEnv) : {}, checkout: checkoutRoot,
          filesystem, input: { path: inputPath, bytes: Buffer.byteLength(taskInput), exists: filesystem.input?.exists === true },
          schema: { path: schemaPath, bytes: Buffer.byteLength(schemaText), exists: filesystem.schema?.exists === true },
          stdout, stdoutTruncated, codexErrorEvents: jsonlParser.diagnostics(), stderr, stderrTruncated, launcherDiagnostic, exitCode: childExitCode, signal: childSignal,
          classification: pendingError?.code ?? launcherDiagnostic?.code ?? 'CODEX_EXIT_OK',
          error: cause ?? warningError ?? checkpointError, causalEvidence: state.causalEvidence,
          runtimeFailure: cause ? { operation: state.operation, code: cause.code, syscall: cause.syscall, path: cause.path, dest: cause.dest } : undefined,
          secrets
        });
        const receipt = await diagnosticStore(diagnostic);
        const reference = safeDiagnosticStoreReference(typeof receipt?.stdout === 'string' ? JSON.parse(receipt.stdout) : receipt);
        if (reference?.status !== 'stored' || reference.executionId !== executionId || reference.mode !== diagnosticMode) {
          throw Object.assign(new Error('Primary diagnostic storage is not proven'), { code: receipt?.storeCode ?? receipt?.code ?? 'DIAGNOSTICS_STORE_FAILED', native: receipt });
        }
        store = reference;
        if (checkpointError) throw checkpointError;
        await checkpoint({ persistence: 'stored', diagnosticStore: store });
      } else {
        await checkpoint({ persistence: 'not_required' });
      }
    } catch (error) {
      const code = safeCode(error, 'DIAGNOSTICS_STORE_FAILED');
      state.recorderFailure = captureCausalDiagnostic({ error, executionId, phase: 'diagnostic-persistence', operation: 'persist-diagnostic', secrets }, { compact: true });
      store = { status: 'unavailable', code: 'DIAGNOSTICS_STORE_FAILED', storeCode: error?.storeDiagnosticCode ?? code, executionId, mode: diagnosticMode };
      finalizationError = new WriterBlockedError('RUNTIME_DIAGNOSTICS_FAILED', 'Runtime diagnostics failed; attempt artifacts are retained', {
        stage: 'diagnostic-persistence', boundary: 'diagnostic-persistence', operation: 'persist-diagnostic', primaryCause: code });
      // Independent of diagnostic capture/serialization and of the root store.
      // If this also fails, the pre-operation capsule remains the durable trace.
      try { await checkpoint({ persistence: 'failed', cleanup: 'retained', retention: 'retained', diagnosticStore: store,
        ...(pendingError ? {} : { stage: 'diagnostic-persistence', boundary: 'diagnostic-persistence', operation: 'persist-diagnostic', primaryCause: code }) }); }
      catch (fallbackError) {
        evidence.fallbackWriteFailed = true;
        emitDiagnosticUnavailable({ executionId, originalCode: pendingError?.code ?? 'RUNTIME_DIAGNOSTICS_FAILED',
          storeCode: store.storeCode, fallbackCode: safeCode(fallbackError, 'DIAGNOSTIC_FALLBACK_FAILED'),
          operation: 'persist-diagnostic' }, writeDiagnosticFallback);
      }
    }
    const failure = pendingError ?? finalizationError;
    if (failure) {
      failure.details = { ...publicState(), ...failure.details, executionId, fallbackReference: capsule.reference,
        cleanup: state.cleanup, persistence: state.persistence, retention: state.retention,
        lastSuccessfulBoundary: state.lastSuccessfulBoundary, ...(store ? { diagnosticStore: store } : {}) };
      addDiagnosticDetails(failure, launcherDiagnostic, store, evidence.codexChildStarted);
      // Do not carry Error objects or raw OS paths across the worker wire.
      delete failure.runtimeCause;
    }
    evidence.executionId = executionId;
    evidence.fallbackReference = capsule.reference;
    evidence.diagnosticStore = store;
    evidence.runtimeLifecycle = publicState();
    if (!pendingError && finalizationError) throw finalizationError;
  }
}
