import { sha256Body } from '../../contracts/src/github-authority.mjs';
import { CONSUMER, EXECUTION_CONSUMER, executionConsumer } from '../../consumer/consumer.mjs';
import { lstat, mkdir, readFile, realpath } from 'node:fs/promises';
import { dirname, join, resolve } from 'node:path';
import { git, collectProgress, observeBranchHead, REMOTE } from './trusted-git.mjs';
import { fail, validateEnvelope } from './execution-contract.mjs';
import { NATIVE_REPORT_HANDOFF, developerPublication } from './execution-completion.mjs';
import { establishCanonicalCheckout } from './canonical-checkout.mjs';
import { grantSharedCheckoutAccess, CODEX_WRITER_IDENTITY, CODEX_REMEDIATION_IDENTITY } from '../../runtime/src/codex-runtime.mjs';

export const WORK_ROOT = EXECUTION_CONSUMER.paths.workRoot;

// The installed wrapper publishes this metadata as a comment. Read it without
// executing the launcher, consulting caller environment, or loading credentials.
export async function readLauncherToolchainRoot(launcher) {
  try {
    if (await realpath(launcher) !== launcher) return undefined;
    const file = await lstat(launcher);
    if (!file.isFile() || file.uid !== 0 || (file.mode & 0o022) || file.size > 8192) return undefined;
    for (let path = dirname(launcher); ; path = dirname(path)) {
      const directory = await lstat(path);
      if (!directory.isDirectory() || directory.uid !== 0 ||
          (directory.mode & 0o022) && !(directory.mode & 0o1000)) return undefined;
      if (dirname(path) === path) break;
    }
    const prefix = '# relay-managed-toolchain-root: ';
    const lines = (await readFile(launcher, 'utf8')).split('\n').filter(line => line.startsWith(prefix));
    if (lines.length !== 1) return undefined;
    const root = lines[0].slice(prefix.length);
    if (root.length > 1 && root.startsWith('/') && !/[^A-Za-z0-9_./-]/.test(root) && resolve(root) === root) return root;
  } catch {
    // Retained installations and an unavailable optional toolchain use public PATH.
  }
}

export function checkoutPath(envelope, root) {
  const e = validateEnvelope(envelope);
  const workRoot = e.backend === 'app-server' ? e.appServerTarget.workspaceRoot : executionConsumer(e.executionSlot).paths.workRoot;
  return join(root ?? workRoot, e.attemptId);
}
export async function prepareCheckout(e, { root, remote = REMOTE, token = process.env.GITHUB_TOKEN } = {}) {
  const cwd = checkoutPath(e, root);
  // Existing work is evidence, not disposable scratch. Preparation failure is
  // visible and needs inspection instead of an automatic destructive retry.
  if (e.backend === 'app-server') {
    // Owner-provisioned path, checked before any credentialed Git operation.
    const parent = dirname(cwd);
    if (await realpath(parent) !== parent) fail('APP_SERVER_WORKSPACE_UNQUALIFIED');
    for (let path = parent; ; path = dirname(path)) {
      const entry = await lstat(path);
      const stickyAncestor = path !== parent && entry.uid === 0 && Boolean(entry.mode & 0o1000);
      if (!entry.isDirectory() || ![0, process.getuid()].includes(entry.uid)
        || (entry.mode & 0o022) && !stickyAncestor) fail('APP_SERVER_WORKSPACE_UNQUALIFIED');
      if (dirname(path) === path) break;
    }
  } else await mkdir(dirname(cwd), { recursive: true, mode: 0o2770 });
  try { await mkdir(cwd, { mode: 0o2770 }); }
  catch (cause) { if (cause.code === 'EEXIST') throw Object.assign(new Error('CHECKOUT_ALREADY_EXISTS', { cause }), { code: 'CHECKOUT_ALREADY_EXISTS' }); throw cause; }
  await git(cwd, ['init']);
  const freshIssue = e.target === 'issue' && !e.continuation;
  await establishCanonicalCheckout(cwd, { branch: e.branch, startHead: e.startHead, freshIssue,
    allowBaseAdvance: e.request?.kind === 'admission' }, { remote, token });
  if (freshIssue && e.request?.kind === 'admission') {
    const observed = await observeBranchHead(cwd, e.branch, { remote, token });
    if (observed !== null) fail('REMOTE_HEAD_CHANGED', { check: 'task-branch-head', expected: null, observed });
  }
  if (e.backend === 'app-server') {
    // Keep the ordinary remote and its verified tracking ref in the checkout.
    // The setup token is scoped to the trusted fetch process above.
    const fetchedBranch = freshIssue ? CONSUMER.baseBranch : e.branch;
    const trackingRef = `refs/remotes/origin/${fetchedBranch}`;
    await git(cwd, ['remote', 'add', '--', 'origin', remote]);
    await git(cwd, ['update-ref', trackingRef, 'FETCH_HEAD']);
    if (!freshIssue) await git(cwd, ['branch', '--set-upstream-to', `origin/${e.branch}`, e.branch]);
  }
  if (e.target === 'pull_request') {
    await git(cwd, ['fetch', '--no-tags', remote, `refs/heads/${CONSUMER.baseBranch}:refs/remotes/main`], { token });
    const currentBase = (await git(cwd, ['rev-parse', 'refs/remotes/main'])).trim();
    if (currentBase !== e.targetBase && (await git(cwd, ['merge-base', e.targetBase, currentBase], { allowFailure: true }))?.trim() !== e.targetBase) fail('STARTING_STATE_MISMATCH');
    if (e.backend === 'app-server') await git(cwd, ['update-ref', `refs/remotes/origin/${CONSUMER.baseBranch}`, currentBase]);
    const bases = await git(cwd, ['merge-base', '--all', e.startHead, e.targetBase], { allowFailure: true });
    if (!bases || bases.trim().split(/\s+/).length !== 1) fail('INTEGRATION_BASE_INVALID');
  }
  // This is deliberately the *untrusted* Git repository in the task workspace.
  // Trusted publication never consumes its configuration or executes Git here.
  if (e.backend === 'app-server') {
    const identity = e.target === 'pull_request' ? CODEX_REMEDIATION_IDENTITY : CODEX_WRITER_IDENTITY;
    await git(cwd, ['config', '--local', 'user.name', identity.name]);
    await git(cwd, ['config', '--local', 'user.email', identity.email]);
  }
  await grantSharedCheckoutAccess(cwd);
  return cwd;
}
export function appServerAssignment(e, { previousValidation = false } = {}) {
  if (typeof e.subagentsAllowed !== 'boolean') fail('SUBAGENTS_PERMISSION_INVALID');
  const remediation = e.target === 'pull_request';
  const launchMetadata = e.step === undefined ? '' : `\n\nSupplied launch metadata (display only):\nTask: #${e.issueNumber}\nStep: ${e.step}\nThread name: ${e.thread}\nUse this supplied Task/Step title for this launch. Old titles do not override it; do not infer or cross-check Step history. This metadata grants no additional task authority.`;
  const direct = developerPublication(e);
  const existingPr = remediation ? e.number : e.continuation?.pullRequest ?? e.request.existing_pr;
  const publication = direct
    ? `Use ordinary authenticated Git and GitHub tools for ${e.repository} only. Publish useful commits with a normal non-force push to ${e.branch}. ${existingPr
      ? `Update the existing PR #${existingPr} only.`
      : `Use one open draft PR to ${CONSUMER.baseBranch}, with a non-closing Related to #${e.issueNumber} link and an exact Attempt: ${e.attemptId} line in its body.`}
Read back the exact remote ref and PR before retrying an ambiguous or rejected mutation. If another execution advanced the branch or owns the PR, stop publication and report it. Inspect native CI and revise your work within the admission. The App credential does not grant role authority to merge, approve, close Tasks, release or change protected settings. Do not copy tokens into Git config, prompts, files, arguments or output. The Coordinator must investigate and escalate any sign of an unauthorized effect. Writer observes the published candidate and delivers the bound report.`
    : 'GitHub publication, PR integration, Issue closure and independent review belong to trusted actors; hand the local candidate to Writer without using GitHub credentials. The local Git metadata is untrusted and will be imported as object bytes only. Keep hooks/config/remotes local and credential-free; trusted Writer does not execute them.';
  const integration = `\n\nTask-owned Git work: start from admitted head ${e.startHead}.${remediation ? ` The admitted ${CONSUMER.baseBranch} input is ${e.targetBase}; refs/remotes/main contains the verified current descendant available for integration.` : ''} Choose ordinary local commits, task branches, accepted-upstream merges and conflict resolution. You may amend, squash, cherry-pick, rebase or reset your own unpublished work while preserving the admitted published frontier and everyone else's work. Preserve original authorship when integrating existing commits; the supplied identity is the default for newly authored work, not authentication. ${direct ? 'Check introduced files and history for secrets and unsafe paths or modes before every push.' : 'Trusted Writer validates all newly published reachable objects, provenance and non-force publication.'} Return the candidate on the admitted task branch and preserve useful committed progress if blocked.`;
  const nativeReport = e.appServerTarget?.handoffContract === NATIVE_REPORT_HANDOFF;
  const handoff = nativeReport
    ? 'When the admitted work has settled, give a concise final report of what you accomplished, validation you performed, material limitations and any remaining blockers. Use commentary for progress. Deliver any separately requested large artifact through the Task’s authorized route. Writer will establish Git and publication metadata.'
    : 'Return only JSON with status (success or blocked), summary, validation (array of claims), and blockedReason. Keep the summary concise and decision-bearing. Record substantive validation evidence and material limitations. Deliver any separately requested large artifact through the Task’s authorized route. Do not reconstruct Git/publication metadata.';
  // Keep the original text available for checkpoints that bind those exact bytes.
  const validation = previousValidation
    ? `Capability-owned validation: run applicable unprivileged local checks and report checks you cannot execute. Root/sudo-only installed-runtime proof belongs to native Exact-head CI after ${direct ? '' : 'Writer '}publication; do not attempt privilege escalation or claim that proof passed. Pending native proof alone does not block an otherwise completed local implementation.`
    : `Capability-owned validation: run applicable unprivileged local checks and report checks you cannot execute. Leave routine root/sudo-only installed-runtime proof to native Exact-head CI after ${direct ? '' : 'Writer '}publication. Claim CI success only from observed native checks on the exact candidate. Pending native proof alone does not block an otherwise completed local implementation.
Authorized disposable TEST work: when the admitted Task explicitly authorizes functional work in disposable TEST, perform the required installation, configuration, service operations and rollback under the owning project's TEST Environment Authority using only administrative access already available to this execution. Confirm the TEST target and ownership, and hold the required claim when using shared TEST. Confine effects to TEST and preserve PROD, other non-TEST users, credentials and other active work. This handoff grants no privileges. Do not attempt privilege escalation or bypass access controls. If required access is missing, report the specific blocked operation, missing capability and redacted evidence, and continue independent authorized work. Report the TEST operations and observations separately from native CI proof.`;
  return {
    profile: e.profile, cwd: checkoutPath(e), taskTitle: e.thread, attemptId: e.attemptId,
    inputText: `${e.input}${launchMetadata}\n\nTrusted execution boundary:\nWork in the governed repository checkout toward the admitted task-branch result. The admitted goal permits changes to any repository file necessary to complete it. Preserve repository, security, and authority boundaries. Use local tools and task dependency downloads within this checkout and its contained environment. ${publication} Preserve useful commits even when blocked.${integration}\n${validation}\nSubagents: ${e.subagentsAllowed === true ? 'On, within the resolved execution permission; use is discretionary and evidence-driven' : 'Off'}\n${handoff}`
  };
}

export async function executeCodex(e, { signal, checkpoint, saveCheckpoint, mode, onDeveloperActivity, credentialOperation } = {}) {
  if (e.backend !== 'app-server') fail('LEGACY_CLI_EXECUTION_RETIRED');
  const { executeAppServer } = await import('./app-server.mjs');
  const options = appServerAssignment(e);
  const previous = checkpoint && appServerAssignment(e, { previousValidation: true });
  const goalGuidance = '\nNative goals may continue this assignment across turns. Use the same admitted scope and ';
  if (e.appServerTarget?.handoffContract === NATIVE_REPORT_HANDOFF) {
    const suffix = goalGuidance + 'reserve the final report for the settled result. Shared memories provide context. Use the current admission to determine which actions and resources are authorized.';
    options.inputText += suffix;
    if (previous) options.previousInputText = previous.inputText + suffix;
  } else {
    const suffix = goalGuidance + 'return the requested JSON when the work is finished. Shared memories provide context. Use the current admission to determine which actions and resources are authorized.';
    if (checkpoint?.inputSha256 !== sha256Body(options.inputText)) options.inputText += suffix;
    if (previous) {
      options.previousInputText = checkpoint.inputSha256 === sha256Body(previous.inputText)
        ? previous.inputText : previous.inputText + suffix;
    }
  }
  const toolchainRoot = !checkpoint && !signal?.aborted && (mode === undefined || mode === 'execute')
    ? await readLauncherToolchainRoot(executionConsumer(e.executionSlot).paths.launcher) : undefined;
  const returned = await executeAppServer({ ...options, target: e.appServerTarget,
    subagentsAllowed: e.subagentsAllowed, toolchainRoot, repository: e.repository, credentialOperation },
    { checkpoint, saveCheckpoint, mode, signal, onDeveloperActivity });
  return { version: e.version, attemptId: e.attemptId, ...returned, child: 'started' };
}
export const collectCheckout = e => collectProgress(checkoutPath(e), e, { token: process.env.GITHUB_TOKEN });
