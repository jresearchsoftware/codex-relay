import { CONSUMER, CONSUMER_DIGEST } from '../../consumer/consumer.mjs';
import { chmod, chown, cp, lstat, mkdtemp, mkdir, readdir, writeFile, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { promisify } from 'node:util';
import { execFile } from 'node:child_process';
import { createPublicationBroker } from '../src/publication-broker.mjs';
import { admitEnvelope } from '../src/live-authority.mjs';
import { createGitPublisher, collectProgress, gitEnvironment } from '../src/trusted-git.mjs';
import { prepareCheckout } from '../src/attempt-runtime.mjs';
import { dispatchRunName, labelRunName } from '../src/launch-metadata.mjs';
import { REPOSITORY, WRITER, REVIEWER } from '../src/execution-contract.mjs';
import { renderAuthorityRecord, sha256Body, resolveTaskAuthority, createAdmissionSnapshot } from '../../contracts/src/github-authority.mjs';

const exec = promisify(execFile);
const copy = v => structuredClone(v);
const installedFixtureEventBase = Number.parseInt(process.env.INSTALLED_FIXTURE_EVENT_BASE ?? '1000', 10);
let nextInstalledFixtureEventOffset = 0;

export async function stageCollectionLibrary(destination, collectorGroup) {
  await mkdir(destination, { mode: 0o700 });
  const inputs = ['controller/src', 'runtime/src', 'contracts', 'consumer',
    'deploy/native-github/github-app-auth.mjs', 'reviewer/src/executable-cr-v2.json'];
  for (const path of inputs) {
    const target = join(destination, path);
    await mkdir(dirname(target), { recursive: true });
    await cp(new URL(`../../${path}`, import.meta.url), target, {
      recursive: true, filter: async source => !(await lstat(source)).isSymbolicLink()
    });
  }

  // The staged code stays root-owned. Grant the collector's group read access
  // only after copying and securing the contents in a private directory.
  async function allowCollectorRead(path) {
    const stat = await lstat(path);
    if (stat.isDirectory()) {
      for (const entry of await readdir(path)) await allowCollectorRead(join(path, entry));
    } else if (!stat.isFile()) {
      throw new Error('Invalid collection fixture source type');
    }
    await chown(path, process.getuid(), collectorGroup);
    await chmod(path, stat.isDirectory() ? 0o750 : 0o640);
  }
  await allowCollectorRead(destination);
}

// Pure current-runtime envelope for process/transport tests that need no Git
// fixture. Its immutable request is built by the owning v4 resolver/snapshot.
export function currentEnvelope(fields = {}) {
  const e = { version: 2, repository: REPOSITORY, consumerDigest: CONSUMER_DIGEST,
    runId: 9, step: 1, target: 'issue', number: 42, issueNumber: 42, route: 'auto',
    branch: `${CONSUMER.taskBranchPrefix}test`, startHead: 'a'.repeat(40), historicalBase: 'a'.repeat(40),
    targetBase: 'a'.repeat(40), profile: CONSUMER.defaultProfile, subagentsAllowed: true,
    validation: ['diff-check'], ...fields };
  e.attemptId ??= `run-${e.runId}`;
  const body = 'Authority model: github-native-v1\nIssue closure policy: keep-open\nExercise the bounded synthetic runtime.';
  const parent = { kind: 'issue', number: e.issueNumber };
  const resolved = resolveTaskAuthority([{ kind: 'issue-body', id: e.issueNumber, repository: REPOSITORY,
    parent, author: { login: CONSUMER.owner, id: 700, type: 'User' }, body }], {
    repository: REPOSITORY, task: e.issueNumber, charterId: e.issueNumber, charterBody: body,
    trustedAuthor: { login: REVIEWER, id: 701, type: 'Bot' }, route: e.route, purpose: 'Exercise bounded synthetic runtime.',
    projectDefaults: { model: e.profile.cliModelId, effort: e.profile.effort,
      subagents: e.subagentsAllowed, validation: e.validation },
    startingState: { branch: e.branch, base_sha: e.historicalBase, starting_head: e.startHead, existing_pr: null }
  });
  e.request = createAdmissionSnapshot(resolved, { step: e.step, attempt: e.attemptId, runId: e.runId, route: e.route });
  e.requestReference = e.request.authority.charter;
  e.authorityDigest = e.request.authority.sha256;
  return e;
}
export function memoryStore() {
  const rows = new Map();
  return { get: async id => copy(rows.get(id) ?? null), put: async (id, r) => { rows.set(id, copy(r)); }, all: async () => copy([...rows.values()]) };
}
export async function fixture(t, options = {}) {
  const { remediation = false, continuation = false, continuationPr = true, instruction = '', installed = false, retainCheckout = false, issueBody, reviewBody, step = remediation ? 2 : 1, labelLaunch = false, route = 'auto',
  mainAdvance = false, unrelatedMain = false, nativeReview = false, deferAdmission = false, beforeAdmission = () => {}, createAdmission, createJournal = () => memoryStore(), writerCollect = false,
  streamlinedAdmission = true, profile = { cliModelId: 'gpt-5.6-luna', effort: 'high' } } = options;
  const syntheticAuthority = issueBody === undefined && options.streamlinedAdmission !== true;
  // The installed proof runs real code against the governed dispatch-work
  // root. Give each fixture its own admitted event namespace so a concurrent
  // test or a later proof subprocess cannot prepare, collect, or clean up
  // another checkout.
  const fixtureRunId = installed ? installedFixtureEventBase + nextInstalledFixtureEventOffset++ : 99;
  const root = await mkdtemp(join(tmpdir(), 'relay-core-test-')); t.after(() => rm(root, { recursive: true, force: true }));
  const remote = join(root, 'remote.git'); const source = join(root, 'source');
  const env = { ...gitEnvironment(), GIT_AUTHOR_NAME: 'owner', GIT_AUTHOR_EMAIL: 'owner@example.test', GIT_COMMITTER_NAME: 'owner', GIT_COMMITTER_EMAIL: 'owner@example.test' };
  const command = async (cwd, args, override = {}) => (await exec('git', args, { cwd, env: { ...env, ...override } })).stdout.trim();
  await mkdir(source); await command(root, ['init', '--bare', remote]); await command(source, ['init', '-b', CONSUMER.baseBranch]);
  await mkdir(join(source, 'docs')); await writeFile(join(source, 'docs/work.md'), 'baseline\n');
  await command(source, ['add', '.']);
  // Independent fixtures intentionally share one baseline SHA, even when
  // construction crosses a second boundary. Keep task-progress dates separate.
  await command(source, ['commit', '-m', 'baseline'], {
    GIT_AUTHOR_DATE: '2000-01-01T00:00:00Z', GIT_COMMITTER_DATE: '2000-01-01T00:00:00Z',
  });
  await command(source, ['push', remote, CONSUMER.baseBranch]); const base = await command(source, ['rev-parse', 'HEAD']);
  const initialStep = syntheticAuthority && step > 1 ? step - 1 : null;
  const issue = { id: 42, number: 42, title: 'core', labels: initialStep ? [{ name: `step-${initialStep}` }] : [],
    state: 'open', user: { login: CONSUMER.owner, id: 700, type: 'User' }, body: [
      'Authority model: github-native-v1', 'Issue closure policy: close-authorized',
      'Implement the bounded synthetic repository work and preserve current execution boundaries.'
    ].join('\n') };
  if (issueBody !== undefined) issue.body = issueBody;
  let pr = null; let nextComment = 1; const comments = []; let taskBranch = `${CONSUMER.taskBranchPrefix}test-42`;
  let review; const authorityComments = [];
  const reviewerIdentity = { login: REVIEWER, id: 701, type: 'Bot' };
  const renderDecision = amendments => renderAuthorityRecord({ schema_version: '4.0', kind: 'decision',
    repository: REPOSITORY, task: 42, parent: { kind: 'issue', number: 42 }, charter_sha256: sha256Body(issue.body),
    purpose: 'Select the exact synthetic source, profile and admitted scope.', amendments, supersedes: null, context: [] });

  let continuationHead;
  if (continuation) {
    await command(source, ['switch', '-c', taskBranch]);
    await writeFile(join(source, 'docs/prior.md'), 'previous implementation progress\n');
    await command(source, ['add', 'docs/prior.md']);
    await command(source, ['commit', '-m', 'prior implementation phase']);
    await command(source, ['push', remote, taskBranch]);
    continuationHead = await command(source, ['rev-parse', 'HEAD']);
    await command(source, ['switch', CONSUMER.baseBranch]);

  }
  if (remediation || (continuation && continuationPr)) {
    if (remediation) await command(source, ['push', remote, `${CONSUMER.baseBranch}:refs/heads/${CONSUMER.taskBranchPrefix}test-42`]);
    pr = { number: 43, title: `Task 42 · Step ${syntheticAuthority ? step : 1} · core`, labels: [], node_id: 'PR_node', state: 'open', merged: false, draft: false, body: 'Related to #42',
      base: { ref: CONSUMER.baseBranch, sha: base, repo: { full_name: REPOSITORY } },
      head: { ref: `${CONSUMER.taskBranchPrefix}test-42`, sha: continuationHead ?? base, repo: { full_name: REPOSITORY } }, mergeable: true };
    if (remediation) {
      const contract = { schema_version: '4.0', kind: 'change-request', repository: REPOSITORY, task: 42,
        parent: { kind: 'pull_request', number: 43 }, charter_sha256: sha256Body(issue.body),
        purpose: nativeReview ? 'Integration reconciliation' : 'core', branch: pr.head.ref, base_sha: base,
        reviewed_head_sha: base, change_request_id: nativeReview ? 'CR-42-003' : 'CR-42-001', context: [],
        findings: [{ id: 'F1', severity: 'major', problem: 'The documentation needs the scoped correction.',
          impact: 'The synthetic accepted behavior is incomplete.', remediation: 'Correct the scoped documentation.',
          acceptance_criteria: ['Publish the exact corrected source with the required validation.'] }] };
      if (syntheticAuthority) contract.overrides = { model: profile.cliModelId, effort: profile.effort,
        subagents: false, validation: ['diff-check'] };
      review = { id: 17, user: reviewerIdentity, state: 'CHANGES_REQUESTED', commit_id: base,
        body: renderAuthorityRecord(contract) };
    }
  }
  if (reviewBody !== undefined && review) review.body = reviewBody;
  if (instruction) (remediation ? review : issue).body += `\n${instruction}`;
  if (mainAdvance || unrelatedMain) {
    if (remediation) {
      await command(source, ['switch', '-c', taskBranch]);
      await writeFile(join(source, 'docs/work.md'), 'reviewed task behavior\n');
      await command(source, ['commit', '-am', 'reviewed task']);
      await command(source, ['push', remote, taskBranch]);
      review.commit_id = await command(source, ['rev-parse', 'HEAD']);
      review.body = review.body.replaceAll(base, review.commit_id);
      await command(source, ['switch', CONSUMER.baseBranch]);
      pr.mergeable = false;
    }
    await writeFile(join(source, 'docs/work.md'), 'advanced main behavior\n');
    await writeFile(join(source, 'main-feature.md'), 'preserve main feature\n');
    await command(source, ['add', '.']);
    if (unrelatedMain) {
      const tree = await command(source, ['write-tree']);
      const rootCommit = await command(source, ['commit-tree', tree, '-m', 'unrelated root']);
      // A local synthetic remote with unrelated history, never a production push.
      await command(source, ['push', remote, `${rootCommit}:refs/heads/unrelated`]);
      await command(root, ['--git-dir=' + remote, 'update-ref', `refs/heads/${CONSUMER.baseBranch}`, rootCommit]);
    } else {
      await command(source, ['commit', '-m', 'advance main']);
      await command(source, ['push', remote, CONSUMER.baseBranch]);
    }
  }
  let fixtureDecision;
  if (syntheticAuthority) {
    fixtureDecision = { id: 900, user: reviewerIdentity,
      issue_url: `https://api.github.com/repos/${REPOSITORY}/issues/42`,
      body: renderDecision({ purpose: 'core', scope: ['Implement the scoped synthetic repository work.'],
        model: profile.cliModelId, effort: profile.effort, subagents: !remediation, validation: ['diff-check'],
        branch: taskBranch, base_sha: base, starting_head: continuationHead ?? base,
        existing_pr: continuation && continuationPr ? 43 : null }) };
    authorityComments.push(fixtureDecision);
  }
  let checksReady = false; let pushes = 0; let staleObservation = false; let observedHead; let pushFailure = false;
  let observationFailure = null; const publicationOperations = [];
  const launch = { target: remediation ? 'pull_request' : 'issue', number: remediation ? 43 : 42, issueNumber: 42, step, route, ...(labelLaunch ? { transport: 'label' } : {}) };
  const events = labelLaunch ? [{ id: 71, event: 'labeled', actor: { login: CONSUMER.owner, type: 'User' },
    label: { name: `codex-ready-${route}` }, created_at: '2026-09-04T12:00:00Z' }] : [];
  if (labelLaunch) (remediation ? pr : issue).labels.push({ name: `codex-ready-${route}` });
  const admissionRequest = { operation: 'admit', runId: fixtureRunId, ...launch };
  const run = { id: fixtureRunId, repository: { full_name: REPOSITORY }, actor: { login: CONSUMER.owner }, status: 'in_progress',
    event: labelLaunch ? remediation ? 'pull_request_target' : 'issues' : 'workflow_dispatch', head_branch: CONSUMER.baseBranch,
    display_title: labelLaunch ? labelRunName(launch, remediation ? pr : issue) : dispatchRunName(launch), path: CONSUMER.routingWorkflow, run_attempt: 1, created_at: '2026-09-04T12:00:01Z' };
  const remoteHead = async () => (await command(root, ['ls-remote', remote, `refs/heads/${taskBranch}`])).split(/\s+/)[0] || null;
  const api = {
    getRun: async () => copy(run),
    userIdentity: async login => {
      if (login !== REVIEWER) throw new Error('Unexpected user identity');
      return { login: REVIEWER, id: 701, type: 'Bot' };
    },
    async get(path) {
      if (/^\/issues\/comments\/[1-9][0-9]*$/.test(path)) {
        const comment = [...authorityComments, ...comments].find(c => c.id === Number(path.split('/').at(-1)));
        if (comment) return copy(comment);
      }
      if (path === '/issues/42') return copy(issue);
      if (pr && (path === '/issues/43' || path === `/issues/${pr.number}`)) return copy(pr);
      if (path.startsWith('/git/matching-refs/heads/')) {
        const prefix = path.slice('/git/matching-refs/heads/'.length);
        const rows = await command(root, ['ls-remote', '--heads', remote, `refs/heads/${prefix}*`]);
        return rows ? rows.split('\n').map(row => {
          const [sha, ref] = row.split(/\s+/); return { ref, object: { sha } };
        }) : [];
      }
      if (path === `/git/ref/heads/${CONSUMER.baseBranch}`) return { object: { sha: await command(root, ['--git-dir='+remote, 'rev-parse', CONSUMER.baseBranch]) } };
      if (/^\/compare\/[a-f0-9]{40}\.\.\.[a-f0-9]{40}\?per_page=1$/.test(path)) {
        const [baseSha, headSha] = path.slice('/compare/'.length).split('?')[0].split('...');
        let mergeBase;
        try { mergeBase = await command(root, ['--git-dir=' + remote, 'merge-base', baseSha, headSha]); }
        catch (error) {
          if (error.code === 128) throw Object.assign(new Error('GITHUB_REQUEST_FAILED'), { code: 'GITHUB_REQUEST_FAILED', status: 404 });
          if (error.code !== 1) throw error;
        }
        return { status: mergeBase === baseSha ? 'ahead' : 'diverged', base_commit: { sha: baseSha }, merge_base_commit: { sha: mergeBase } };
      }
      if (path === '/pulls/43/reviews/17' && review) return copy(review);
      if (pr && (path === '/pulls/43' || path === `/pulls/${pr.number}`)) return { ...copy(pr), head: { ...pr.head, sha: await remoteHead() } };
      throw new Error(`Unexpected GET ${path}`);
    },
    async list(path) {
      if (path.endsWith('/events')) return copy(events);
      if (path === '/pulls/43/reviews') return review ? [copy(review)] : [];
      if (/^\/pulls\/[0-9]+\/reviews$/.test(path)) return [];
      if (path.startsWith('/pulls?')) {
        if (!pr) return [];
        const query = new URLSearchParams(path.slice(path.indexOf('?') + 1));
        if (query.get('head') && query.get('head') !== `${REPOSITORY.split('/')[0]}:${pr.head.ref}`) return [];
        if (query.get('state') === 'open' && pr.state !== 'open') return [];
        // GitHub's PR list response omits detail-only mergeability fields.
        const summary = await this.get('/pulls/43');
        delete summary.mergeable;
        delete summary.mergeable_state;
        return [summary];
      }
      if (path.endsWith('/comments')) return copy([...(path === '/issues/42/comments' ? authorityComments : []), ...comments]);
      throw new Error(`Unexpected list ${path}`);
    },
    async post(path, body) {
      if (path === '/pulls') {
        pr = { number: 43, labels: [], title: body.title, node_id: 'PR_node', state: 'open', merged: false, draft: body.draft, body: body.body,
          base: { ref: CONSUMER.baseBranch, sha: base, repo: { full_name: REPOSITORY } },
          head: { ref: body.head, sha: await remoteHead(), repo: { full_name: REPOSITORY } }, mergeable: true };
        return copy(pr);
      }
      if (path === '/issues/42/labels' || path === '/issues/43/labels') {
        const subject = path === '/issues/42/labels' ? issue : pr;
        for (const name of body.labels) if (!subject.labels.some(label => label.name === name)) subject.labels.push({ name });
        return copy(subject.labels);
      }
      if (path.endsWith('/comments')) { const c = { id: nextComment++, user: { login: WRITER }, body: body.body }; comments.push(c); return copy(c); }
      throw new Error(`Unexpected POST ${path}`);
    },
    async delete(path) {
      if (streamlinedAdmission && /^\/issues\/(42|43)\/labels\/step-/.test(path)) {
        const subject = path.startsWith('/issues/42/') ? issue : pr;
        subject.labels = subject.labels.filter(label => label.name !== decodeURIComponent(path.split('/').at(-1))); return;
      }
      assertLabelPath(path);
      const subject = remediation ? pr : issue;
      subject.labels = subject.labels.filter(l => l.name !== path.split('/').at(-1));
      if (streamlinedAdmission) events.push({ id: Math.max(...events.map(event => event.id)) + 1,
        event: 'unlabeled', actor: { login: WRITER, type: 'Bot' }, label: { name: `codex-ready-${route}` },
        created_at: run.created_at });
    },
    async patch(path, body) {
      if ((path === '/issues/42' || path === '/issues/43') && Object.keys(body).length === 1 && body.labels) {
        const subject = path === '/issues/42' ? issue : pr;
        subject.labels = body.labels.map(name => ({ name })); return copy(subject);
      }
      if (path === '/pulls/43' && Object.keys(body).every(key => ['title', 'body'].includes(key))) {
        Object.assign(pr, body); return copy(pr);
      }
      const comment = comments.find(c => path === `/issues/comments/${c.id}`);
      if (!comment) throw new Error('Unexpected comment PATCH');
      comment.body = body.body; return copy(comment);
    },
    async validations(head) { return checksReady ? [{ id: 10, path: '.github/workflows/relay-exact-head-validation.yml', event: 'pull_request', head_sha: head, status: 'completed', conclusion: 'success' }] : []; },
    async ready() { pr.draft = false; },
    async draft() { pr.draft = true; }
  };
  api.ensureStepLabel = async () => {};
  function assertLabelPath(path) {
    if (!labelLaunch || path !== `/issues/${launch.number}/labels/codex-ready-${route}`) throw new Error('Unexpected label mutation');
  }
  const store = memoryStore(); const journal = createJournal(root, { runId: fixtureRunId }); const lifecycleStore = memoryStore();
  const realPublisher = createGitPublisher({ remote, root });
  const publisher = { inspect: (e, bundle, fn) => realPublisher.inspect(e, bundle, g => fn({ ...g,
    push: async () => {
      publicationOperations.push('push');
      pushes++;
      if (pushFailure) {
        if (pushFailure.afterPush) await g.push();
        throw pushFailure.error ?? pushFailure;
      }
      await g.push();
    },
    observe: async () => {
      publicationOperations.push('observe');
      if (observationFailure) throw observationFailure;
      return staleObservation ? null : observedHead ?? g.observe();
    } })) };
  const admissionControl = createAdmission ? await createAdmission({ root, store, journal }) : undefined;
  const workRoot = installed ? CONSUMER.paths.workRoot : join(root, 'work');
  const collect = e => collectProgress(join(workRoot, e.attemptId), e, { root, remote });
  const brokerImpl = createPublicationBroker({ api, store, publisher, admission: admissionControl, journal, lifecycleStore, streamlinedAdmission,
    ...(writerCollect ? { collectRetained: collect } : {}) });
  const broker = { invoke: r => brokerImpl.dispatch(r) };
  await beforeAdmission({ issue, pr, review, run, events, api, store, admissionRequest, admissionControl, root, remote, source, command, continuationHead, base, fixtureDecision, authorityComments, renderDecision });
  const admission = deferAdmission ? { envelope: await admitEnvelope(api, admissionRequest, { nextStep: step, streamlined: true }) }
    : await broker.invoke(admissionRequest);
  const { envelope } = admission;
  taskBranch = envelope.branch ?? taskBranch;
  await mkdir(workRoot, { recursive: true });
  const cwd = join(workRoot, envelope.attemptId);
  // The installed test may invoke this same cleanup while another fixture is
  // collecting progress; it must therefore own a distinct checkout path.
  const removeCheckout = () => rm(cwd, { recursive: true, force: true });
  // Failed installed cleanup retains protected synthetic evidence until the
  // disposable namespace ends; an explicit fixture must not remove it here.
  if (installed && !retainCheckout) t.after(removeCheckout);
  const { name, email } = remediation ? CONSUMER.remediationIdentity : CONSUMER.writerIdentity;
  const identity = { GIT_AUTHOR_NAME: name, GIT_COMMITTER_NAME: name, GIT_AUTHOR_EMAIL: email, GIT_COMMITTER_EMAIL: email };
  const commit = async (path = 'docs/work.md', text = 'changed\n') => { await writeFile(join(cwd, path), text); await command(cwd, ['add', path]); await command(cwd, ['commit', '-m', 'task progress'], identity); return command(cwd, ['rev-parse', 'HEAD']); };
  return { root, remote, source, command, api, issue, pr, run, events, fixtureDecision, authorityComments, renderDecision, admissionRequest, admission, admissionControl, review, store, journal, lifecycleStore, broker, publisher, identity, envelope, cwd, commit, comments, remoteHead, removeCheckout,
    prepare: e => prepareCheckout(e, { root: workRoot, remote, token: null }),
    collect,
    checksReady: () => { checksReady = true; }, pushes: () => pushes,
    publicationOperations, failObserve: v => { observationFailure = v; },
    stale: v => { staleObservation = v; }, observeAs: v => { observedHead = v; },
    failPush: v => { pushFailure = v === true ? Object.assign(new Error('transport failed'), { code: 'EIO' }) : v; } };
}
