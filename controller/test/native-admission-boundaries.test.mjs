import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtemp, writeFile, readFile, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { promisify } from 'node:util';
import { execFile } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { fixture, memoryStore } from './fixture.mjs';
import { createAdmissionControl } from '../src/admission-control.mjs';
import { createPublicationBroker } from '../src/publication-broker.mjs';
import { runAttempt } from '../src/attempt.mjs';
import { labelRunName } from '../src/launch-metadata.mjs';
import { revalidateAuthority } from '../src/live-authority.mjs';
import { beginRemediation } from '../src/pr-lifecycle.mjs';
import { validateEnvelope, REPOSITORY, REVIEWER, WRITER } from '../src/execution-contract.mjs';
import { CONSUMER, CONSUMER_DIGEST } from '../../consumer/consumer.mjs';
import { extractAuthorityRecord, canonicalAuthorityJson, nativeReference, sha256Body } from '../../contracts/src/github-authority.mjs';

const exec = promisify(execFile);
const charter = 'Authority model: github-native-v1\n\nIssue closure policy: keep-open\n\nImplement the repository change within existing protected boundaries.';
const actor = { login: REVIEWER, id: 701, type: 'Bot' };
const copy = value => structuredClone(value);
const render = value => '```relay-authority\n' + canonicalAuthorityJson(value) + '\n```\n';
const common = kind => ({ schema_version: '4.0', kind, repository: REPOSITORY, task: 42,
  parent: { kind: 'issue', number: 42 }, charter_sha256: sha256Body(charter) });
const decision = (amendments, id = 901) => ({ id, user: actor,
  issue_url: `https://api.github.com/repos/${REPOSITORY}/issues/42`,
  body: render({ ...common('decision'), purpose: 'Apply the explicit owner direction', amendments, supersedes: null, context: [] }) });
async function admissionControl({ root, store, journal }) {
  const control = createAdmissionControl({ root, consumerDigest: CONSUMER_DIGEST, store, journal, protectedRoot: false });
  await control.initialize(); return control;
}
function nextReady(f, runId = 100) {
  const previous = { ...copy(f.run), id: 99, status: 'completed', updated_at: '2026-09-04T12:02:00Z' };
  const next = { ...copy(f.run), id: runId, status: 'in_progress', created_at: '2026-09-04T12:03:01Z' };
  f.api.getRun = async id => copy(id === 99 ? previous : next);
  f.events.splice(0, f.events.length, { id: 72, event: 'labeled', actor: { login: CONSUMER.owner, type: 'User' },
    label: { name: 'codex-ready-auto' }, created_at: '2026-09-04T12:03:00Z' });
  f.issue.labels = [{ name: `step-${f.envelope.step}` }, { name: 'codex-ready-auto' }];
  return { ...f.admissionRequest, runId, step: null };
}

test('a contained BLOCKED attempt admits a fresh Step while its exact replay retains the original snapshot', async t => {
  const f = await fixture(t, { issueBody: charter, labelLaunch: true, streamlinedAdmission: true, createAdmission: admissionControl });
  const original = copy(f.envelope);
  let calls = 0;
  const result = await runAttempt({ ...f, execute: async e => {
    calls++; return { version: 2, attemptId: e.attemptId, child: 'started', containment: 'reaped',
      result: { status: 'blocked', summary: 'A bounded owner decision remains.', validation: [], blockedReason: 'No unsafe continuation.' } };
  } });
  assert.equal(result.status, 'BLOCKED');
  await f.admissionControl.complete({ runId: 99, attemptId: original.attemptId });
  const replay = await f.broker.invoke(f.admissionRequest);
  assert.equal(replay.resumed, true); assert.deepEqual(replay.envelope, original);
  assert.deepEqual(await runAttempt({ ...f, admissionResumed: true, execute: () => assert.fail('BLOCKED replay executed') }), result);
  const admitted = await f.broker.invoke(nextReady(f));
  assert.equal(admitted.envelope.step, 2);
  assert.equal(admitted.envelope.request.lineage.step, 1);
  assert.equal(admitted.envelope.request.lineage.attempt, original.attemptId);
  assert.equal(calls, 1); assert.deepEqual((await f.store.get(99)).envelope, original);
});

test('a public BLOCKED Outcome cannot authorize a new execution when prior containment remains unknown', async t => {
  const f = await fixture(t, { issueBody: charter, labelLaunch: true, streamlinedAdmission: true, createAdmission: admissionControl });
  await assert.rejects(runAttempt({ ...f, execute: async () => {
    throw Object.assign(new Error('Synthetic unknown execution'), { code: 'EXECUTION_FAILED',
      details: { childState: 'unknown', containment: 'unknown' } });
  } }));
  assert.equal((await f.store.get(99)).outcome.status, 'BLOCKED');
  await assert.rejects(f.broker.invoke(nextReady(f)), { code: 'EXECUTION_SLOT_UNAVAILABLE' });
  assert.equal(await f.store.get(100), null);
});

test('a fresh native Step continues exact Writer-published progress from a contained BLOCKED attempt', async t => {
  const f = await fixture(t, { issueBody: charter, labelLaunch: true, streamlinedAdmission: true, createAdmission: admissionControl });
  const list = f.api.list.bind(f.api);
  f.api.list = async path => path === '/pulls/43/reviews' ? [] : list(path);
  const original = copy(f.envelope);
  const result = await runAttempt({ ...f, execute: async e => {
    await f.commit();
    return { version: 2, attemptId: e.attemptId, child: 'started', containment: 'reaped',
      result: { status: 'blocked', summary: 'Safe progress is retained; one owner decision remains.',
        validation: [], blockedReason: 'Do not proceed before the next authorized execution.' } };
  } });
  assert.equal(result.status, 'BLOCKED');
  await f.admissionControl.complete({ runId: 99, attemptId: original.attemptId });
  const prior = await f.store.get(99);
  assert.equal(prior.publishedHead, await f.remoteHead());
  assert.equal(prior.outcome.head, prior.publishedHead);
  assert.equal(prior.outcome.prNumber, 43);
  const admitted = await f.broker.invoke(nextReady(f));
  assert.notEqual(admitted.status, 'BLOCKED', JSON.stringify(admitted.envelope));
  assert.equal(admitted.envelope.step, 2);
  assert.equal(admitted.envelope.branch, original.branch);
  assert.equal(admitted.envelope.startHead, prior.publishedHead);
  assert.deepEqual(admitted.envelope.continuation, { head: prior.publishedHead, pullRequest: 43 });
  assert.deepEqual((await f.store.get(99)).envelope, original);
});

test('a same-base automatic Step can still follow a manual Issue Outcome with no PR', async t => {
  const f = await fixture(t, { issueBody: charter, labelLaunch: true, route: 'manual', createAdmission: admissionControl });
  const previous = await f.store.get(f.envelope.runId);
  previous.outcome = { status: 'IMPLEMENTED_PENDING_FRESH_REVIEW', head: f.envelope.startHead,
    prNumber: null, manual: true, outcomeId: 801, bodySha256: 'a'.repeat(64) };
  await f.store.put(f.envelope.runId, previous);
  const request = { ...nextReady(f), route: 'auto' };
  const getRun = f.api.getRun;
  f.api.getRun = async id => id === request.runId ? { ...await getRun(id), display_title: labelRunName(request, f.issue) }
    : getRun(id);
  const removeLabel = f.api.delete.bind(f.api);
  f.api.delete = async path => {
    if (path !== '/issues/42/labels/codex-ready-auto') return removeLabel(path);
    f.issue.labels = f.issue.labels.filter(label => label.name !== 'codex-ready-auto');
    f.events.push({ ...f.events.at(-1), id: 73, event: 'unlabeled', actor: { login: WRITER, type: 'Bot' } });
  };
  const { envelope } = await f.broker.invoke(request);
  assert.equal(envelope.step, 2);
  assert.equal(envelope.startHead, f.envelope.startHead);
  assert.equal(envelope.continuation, undefined);
  assert.deepEqual(await f.store.get(f.envelope.runId), previous);
});

for (const variant of ['unchanged base', 'advanced base', 'unexpected branch', 'lookup failed',
  'malformed lookup', 'unresolved intent', 'ambiguous receipt', 'standalone Step gap',
  'prior observed branch', 'historical PR', 'branch appeared after admission']) {
  test(`retry after no-change first Step handles ${variant}`, async t => {
    const f = await fixture(t, { issueBody: charter, labelLaunch: true, createAdmission: admissionControl,
      beforeAdmission: async ({ source, remote, command, base }) => {
        if (variant === 'prior observed branch')
          await command(source, ['push', remote, `${base}:refs/heads/${CONSUMER.taskBranchPrefix}task-42`]);
      } });
    const e = f.envelope;
    const success = envelope => ({ version: envelope.version, attemptId: envelope.attemptId,
      child: 'started', containment: 'reaped', result: { status: 'success' } });
    const outcome = await runAttempt({ ...f, execute: async () => success(e) });
    assert.equal(outcome.noChange, true);
    assert.equal(outcome.prNumber, null);
    assert.equal(await f.remoteHead(), variant === 'prior observed branch' ? e.startHead : null);
    await f.admissionControl.complete({ runId: e.runId, attemptId: e.attemptId });
    const receipt = await f.store.get(e.runId);
    const comment = copy(f.comments[0]);
    const ref = `refs/heads/${e.branch}`;
    const request = nextReady(f);
    if (variant === 'prior observed branch')
      await f.command(f.root, ['--git-dir=' + f.remote, 'update-ref', '-d', ref]);
    if (variant === 'unexpected branch') await f.command(f.source, ['push', f.remote, `${e.startHead}:${ref}`]);
    if (variant === 'advanced base') {
      await writeFile(join(f.source, 'required-fix.md'), 'required fix\n');
      await f.command(f.source, ['add', 'required-fix.md']);
      await f.command(f.source, ['commit', '-m', 'Land required fix on main']);
      await f.command(f.source, ['push', f.remote, CONSUMER.baseBranch]);
    }
    if (variant === 'unresolved intent') {
      receipt.publicationIntent = { previous: null, head: 'a'.repeat(40) };
      await f.store.put(e.runId, receipt);
    }
    if (variant === 'ambiguous receipt') {
      delete receipt.outcome.noChange;
      await f.store.put(e.runId, receipt);
    }
    if (variant === 'standalone Step gap') f.issue.labels[0].name = 'step-2';
    const get = f.api.get.bind(f.api);
    f.api.get = async path => {
      if (path === `/git/matching-refs/heads/${e.branch}`) {
        if (variant === 'lookup failed') throw Object.assign(new Error('lookup timed out'), { code: 'ETIMEDOUT' });
        if (variant === 'malformed lookup') return {};
      }
      return get(path);
    };
    if (variant === 'historical PR') {
      const list = f.api.list.bind(f.api);
      f.api.list = path => path.startsWith('/pulls?state=all&') ? [{ number: 43, state: 'closed' }] : list(path);
    }
    if (variant === 'lookup failed') {
      await assert.rejects(f.broker.invoke(request), { code: 'ETIMEDOUT' });
      assert.equal(await f.store.get(100), null);
      return;
    }
    const admitted = await f.broker.invoke(request);
    assert.deepEqual(await f.store.get(e.runId), receipt);
    assert.deepEqual(f.comments[0], comment);
    const blocked = {
      'unexpected branch': 'TASK_BRANCH_ALREADY_EXISTS', 'malformed lookup': 'TASK_BRANCH_LOOKUP_INVALID',
      'unresolved intent': 'TASK_BRANCH_HISTORY_UNVERIFIED', 'ambiguous receipt': 'TASK_BRANCH_HISTORY_UNVERIFIED',
      'standalone Step gap': 'TASK_BRANCH_HISTORY_UNVERIFIED', 'prior observed branch': 'STARTING_STATE_MISMATCH',
      'historical PR': 'TASK_BRANCH_HISTORY_UNVERIFIED'
    }[variant];
    if (blocked) {
      assert.equal(admitted.status, 'BLOCKED');
      assert.equal(admitted.envelope.admissionBlock.code, blocked);
      assert.equal(admitted.envelope.step, null);
      assert.deepEqual(f.issue.labels.map(label => label.name), [variant === 'standalone Step gap' ? 'step-2' : 'step-1']);
      assert.equal(f.pushes(), 0);
      return;
    }
    const retry = admitted.envelope;
    const main = await f.command(f.source, ['rev-parse', 'HEAD']);
    assert.equal(retry.step, 2);
    assert.equal(retry.request.lineage.attempt, e.attemptId);
    assert.equal(retry.startHead, main);
    assert.equal(retry.historicalBase, main);
    assert.equal(retry.continuation, undefined);
    let workers = 0;
    if (variant === 'branch appeared after admission') {
      await f.command(f.source, ['push', f.remote, `${main}:${ref}`]);
      await assert.rejects(f.prepare(retry), { code: 'REMOTE_HEAD_CHANGED' });
      assert.equal(await f.remoteHead(), main);
      return;
    }
    const result = await runAttempt({ ...f, envelope: retry, execute: async () => {
      workers++;
      const checkout = join(f.root, 'work', retry.attemptId);
      assert.equal(await f.command(checkout, ['rev-parse', 'HEAD']), main);
      if (variant === 'advanced base') assert.equal(await readFile(join(checkout, 'required-fix.md'), 'utf8'), 'required fix\n');
      return success(retry);
    } });
    assert.equal(result.noChange, true);
    assert.equal(workers, 1);
    assert.equal(f.pushes(), 0);
    assert.equal(await f.remoteHead(), null);
  });
}

for (const [description, { recreate = false, retain = false, merged = true, wrongBase = false }] of [
  ['after a verified squash merge and branch deletion', {}],
  ['after a verified squash merge and recreation at the new base', { recreate: true }],
  ['after a verified squash merge with the published ref retained', { retain: true }],
  ['after branch deletion without a merge', { merged: false }],
  ['when the historical PR was merged to the wrong base', { wrongBase: true }]
]) {
  test(`fresh native Step resolves branch availability ${description}`, async t => {
    const f = await fixture(t, { issueBody: charter, labelLaunch: true, streamlinedAdmission: true, createAdmission: admissionControl });
    const original = copy(f.envelope);
    const result = await runAttempt({ ...f, execute: async e => {
      await f.commit();
      return { version: 2, attemptId: e.attemptId, child: 'started', containment: 'reaped',
        result: { status: 'success', summary: 'Publish initial work before another Step.', validation: [] } };
    } });
    assert.equal(result.status, 'IMPLEMENTED_PENDING_FRESH_REVIEW');
    await f.admissionControl.complete({ runId: 99, attemptId: original.attemptId });
    const prior = await f.store.get(99);
    const pr = await f.api.get(`/pulls/${result.prNumber}`);
    assert.equal(pr.head.sha, prior.publishedHead);
    if (merged && !wrongBase) {
      await f.command(f.source, ['fetch', f.remote, `refs/heads/${original.branch}`]);
      await f.command(f.source, ['merge', '--squash', 'FETCH_HEAD']);
      await f.command(f.source, ['commit', '-m', 'Accept the first Step via squash merge']);
      await f.command(f.source, ['push', f.remote, CONSUMER.baseBranch]);
    }
    const base = await f.command(f.source, ['rev-parse', CONSUMER.baseBranch]);
    assert.notEqual(base, prior.publishedHead);
    if (!retain) await f.command(f.root, ['--git-dir=' + f.remote, 'update-ref', '-d', `refs/heads/${original.branch}`]);
    if (recreate) await f.command(f.source, ['push', f.remote, `${base}:refs/heads/${original.branch}`]);
    const get = f.api.get.bind(f.api);
    const list = f.api.list.bind(f.api);
    f.api.get = path => path === `/pulls/${pr.number}`
      ? copy({ ...pr, state: 'closed', merged, body: 'Edited historical PR description',
        ...(wrongBase ? { base: { ...pr.base, ref: 'different-base' } } : {}) }) : get(path);
    f.api.list = path => path.startsWith('/pulls?') ? [] : list(path);

    const admitted = await f.broker.invoke(nextReady(f));
    assert.deepEqual((await f.store.get(99)).envelope, original);
    assert.equal(f.pushes(), 1);
    if (!merged || wrongBase) {
      assert.equal(admitted.status, 'BLOCKED');
      assert.equal(admitted.envelope.step, null);
      assert.equal(admitted.envelope.admissionBlock.code, 'STARTING_STATE_MISMATCH');
      assert.deepEqual(f.issue.labels, [{ name: 'step-1' }]);
      return;
    }
    assert.notEqual(admitted.status, 'BLOCKED', JSON.stringify(admitted.envelope));
    assert.equal(admitted.envelope.step, 2);
    assert.equal(admitted.envelope.branch, original.branch);
    const start = retain ? prior.publishedHead : base;
    assert.equal(admitted.envelope.startHead, start);
    assert.equal(admitted.envelope.request.lineage.attempt, original.attemptId);
    assert.equal(admitted.envelope.request.existing_pr, null);
    assert.deepEqual(admitted.envelope.continuation, recreate || retain ? { head: start, pullRequest: null } : undefined);
    assert.deepEqual(f.issue.labels, [{ name: 'step-2' }]);
  });
}

test('an authorized starting ref cannot adopt a current PR targeting a different base', async t => {
  const branch = `${CONSUMER.taskBranchPrefix}task-42`;
  const f = await fixture(t, { issueBody: charter, streamlinedAdmission: true, labelLaunch: true,
    beforeAdmission: async ({ source, remote, command, base, api }) => {
      await command(source, ['push', remote, `${base}:refs/heads/${branch}`]);
      const list = api.list.bind(api);
      api.list = path => {
        if (!path.startsWith('/pulls?')) return list(path);
        const query = new URLSearchParams(path.split('?')[1]);
        assert.equal(query.get('head'), `${REPOSITORY.split('/')[0]}:${branch}`);
        assert.equal(query.get('base'), null);
        return [{ number: 43, state: 'open', merged: false, body: 'Related to #42',
          base: { ref: 'other-base', sha: base, repo: { full_name: REPOSITORY } },
          head: { ref: branch, sha: base, repo: { full_name: REPOSITORY } } }];
      };
    } });
  assert.equal(f.admission.status, 'BLOCKED');
  assert.equal(f.envelope.admissionBlock.code, 'PR_NOT_ADMITTED');
  assert.equal(f.envelope.step, null);
  assert.equal(f.pushes(), 0);
});

test('new trusted Decision starting-head authority takes precedence over implicit retained branch progress', async t => {
  const f = await fixture(t, { issueBody: charter, labelLaunch: true, streamlinedAdmission: true, createAdmission: admissionControl });
  const list = f.api.list.bind(f.api);
  let amend;
  f.api.list = async path => path === '/pulls/43/reviews' ? [] : path === '/issues/42/comments' && amend
    ? [amend, ...await list(path)] : list(path);
  await runAttempt({ ...f, execute: async e => {
    await f.commit();
    return { version: 2, attemptId: e.attemptId, child: 'started', containment: 'reaped',
      result: { status: 'blocked', summary: 'Progress is retained before new owner direction.', validation: [],
        blockedReason: 'The owner resolves the next execution state.' } };
  } });
  await f.admissionControl.complete({ runId: 99, attemptId: f.envelope.attemptId });
  amend = decision({ starting_head: 'f'.repeat(40) });
  const admitted = await f.broker.invoke(nextReady(f));
  assert.equal(admitted.status, 'BLOCKED');
  assert.equal(admitted.envelope.step, null);
  assert.equal(admitted.envelope.admissionBlock.code, 'STARTING_STATE_MISMATCH');
  assert.equal((await f.store.get(99)).envelope.step, 1);
});

test('a new profile Decision preserves exact contained Writer branch continuation', async t => {
  const f = await fixture(t, { issueBody: charter, labelLaunch: true, streamlinedAdmission: true, createAdmission: admissionControl });
  const list = f.api.list.bind(f.api); let amend;
  f.api.list = async path => path === '/pulls/43/reviews' ? [] : path === '/issues/42/comments' && amend
    ? [amend, ...await list(path)] : list(path);
  await runAttempt({ ...f, execute: async e => {
    await f.commit();
    return { version: 2, attemptId: e.attemptId, child: 'started', containment: 'reaped',
      result: { status: 'blocked', summary: 'Progress is retained before the next profile decision.', validation: [],
        blockedReason: 'The owner chooses the next execution profile.' } };
  } });
  await f.admissionControl.complete({ runId: 99, attemptId: f.envelope.attemptId });
  const prior = await f.store.get(99);
  amend = decision({ model: 'owner-new-model', effort: 'max', subagents: false });
  const admitted = await f.broker.invoke(nextReady(f));
  assert.notEqual(admitted.status, 'BLOCKED');
  assert.equal(admitted.envelope.step, 2);
  assert.equal(admitted.envelope.startHead, prior.publishedHead);
  assert.deepEqual(admitted.envelope.profile, { cliModelId: 'owner-new-model', effort: 'max' });
  assert.equal(admitted.envelope.subagentsAllowed, false);
  assert.notEqual(admitted.envelope.authorityDigest, f.envelope.authorityDigest);
});

test('rejected native admission has no Step in its protected record, labels or public Outcome', async t => {
  const f = await fixture(t, { issueBody: charter, labelLaunch: true, streamlinedAdmission: true,
    beforeAdmission: ({ api, issue, admissionRequest }) => {
      issue.labels = [{ name: 'codex-ready-auto' }]; admissionRequest.step = null;
      const amend = decision({ branch: 'codex/wrong-start', base_sha: 'f'.repeat(40), starting_head: 'f'.repeat(40) });
      const list = api.list.bind(api);
      api.list = async path => path === '/issues/42/comments' ? [amend, ...await list(path)] : list(path);
    } });
  assert.equal(f.admission.status, 'BLOCKED');
  assert.equal(f.envelope.step, null);
  assert.equal(f.issue.labels.some(label => /^step-/.test(label.name)), false);
  assert.doesNotMatch(f.comments[0].body, /Step\s*:?\s*1\b/);
  assert.equal((await f.store.get(99)).admissionBlock.code, 'STARTING_STATE_MISMATCH');
});

test('native execution snapshot and envelope reject disagreement on exact source, run or attempt identity', async t => {
  const f = await fixture(t, { issueBody: charter, labelLaunch: true, streamlinedAdmission: true });
  for (const changed of [
    { ...f.envelope, authorityDigest: 'f'.repeat(64) },
    { ...f.envelope, requestReference: { ...f.envelope.requestReference, id: 9999 } },
    { ...f.envelope, request: { ...f.envelope.request, attempt: 'run-100' } },
    { ...f.envelope, request: { ...f.envelope.request, run_id: '100' } }
  ]) assert.throws(() => validateEnvelope(changed), { code: 'EXECUTION_ENVELOPE_INVALID' });
});

test('trusted Decision profile and exact CR override resolve without preallocating a review Step', async t => {
  let amend;
  const f = await fixture(t, { remediation: true, issueBody: charter, labelLaunch: true, streamlinedAdmission: true,
    beforeAdmission: ({ api, issue, pr, review, admissionRequest }) => {
      issue.labels = []; pr.labels = [{ name: 'codex-ready-auto' }]; admissionRequest.step = null;
      amend = decision({ model: 'decision-model', effort: 'max', subagents: true, issue_closure_policy: 'close-authorized' });
      review.body = render({ ...common('change-request'), parent: { kind: 'pull_request', number: 43 },
        purpose: 'Correct the exact reviewed source', branch: pr.head.ref, base_sha: pr.base.sha, reviewed_head_sha: review.commit_id,
        change_request_id: 'CR-42-001', context: [], overrides: { effort: 'ultra', subagents: false },
        findings: [{ id: 'F1', severity: 'major', problem: 'The source binding is incomplete.', impact: 'A stale head can be used.',
          remediation: 'Bind the exact source.', acceptance_criteria: ['Reject a changed head.'] }] });
      const list = api.list.bind(api);
      api.list = async path => path === '/issues/42/comments' ? [amend] : list(path);
    } });
  assert.equal(f.envelope.request.step, 1);
  assert.deepEqual(f.envelope.profile, { cliModelId: 'decision-model', effort: 'ultra' });
  assert.equal(f.envelope.subagentsAllowed, false);
  assert.equal(f.envelope.request.issue_closure_policy, 'close-authorized');
  assert.equal(f.envelope.request.authority.change_request.id, f.review.id);
  assert.equal(Object.hasOwn(extractAuthorityRecord(f.review.body), 'step'), false);
  amend.body += '<!-- edited authority bytes -->';
  await assert.rejects(revalidateAuthority(f.api, f.envelope), { code: 'AUTHORITY_SOURCE_MISMATCH' });
});

test('standalone v4 CR Draft transition reserves exact authority without allocating an admission or Step', async t => {
  const lifecycle = memoryStore(); let mutations = 0;
  const f = await fixture(t, { remediation: true, issueBody: charter, labelLaunch: true, streamlinedAdmission: true,
    beforeAdmission: async ({ api, issue, pr, review, store, admissionRequest }) => {
      issue.labels = []; pr.labels = [{ name: 'codex-ready-auto' }]; admissionRequest.step = null;
      review.body = render({ ...common('change-request'), parent: { kind: 'pull_request', number: 43 },
        purpose: 'Correct the exact reviewed source', branch: pr.head.ref, base_sha: pr.base.sha,
        reviewed_head_sha: review.commit_id, change_request_id: 'CR-42-001', context: [],
        findings: [{ id: 'F1', severity: 'major', problem: 'The source binding is incomplete.', impact: 'A stale head can be used.',
          remediation: 'Bind the exact source.', acceptance_criteria: ['Reject a changed head.'] }] });
      const draft = api.draft;
      api.draft = async id => { mutations++; await draft(id); };
      const request = { operation: 'begin-remediation', prNumber: 43, reviewId: review.id, head: review.commit_id };
      assert.equal((await beginRemediation({ api, store: lifecycle, request })).draft, true);
      assert.equal((await beginRemediation({ api, store: lifecycle, request })).draft, true);
      assert.equal(mutations, 1);
      assert.deepEqual(await store.all(), []);
      assert.deepEqual(issue.labels, []);
      assert.deepEqual(pr.labels, [{ name: 'codex-ready-auto' }]);
      assert.equal(Object.hasOwn((await lifecycle.get(review.id)).binding, 'step'), false);
      await assert.rejects(beginRemediation({ api, store: lifecycle, request: { ...request, reviewId: review.id + 1 } }),
        { code: 'CURRENT_CHANGE_REQUEST_MISSING' });
      await assert.rejects(beginRemediation({ api, store: lifecycle, request: { ...request, head: 'f'.repeat(40) } }),
        { code: 'CURRENT_CHANGE_REQUEST_MISSING' });
      const originalBody = review.body;
      review.body = render({ ...extractAuthorityRecord(review.body), branch: 'codex/wrong-current' });
      await assert.rejects(beginRemediation({ api, store: memoryStore(), request }), { code: 'STARTING_STATE_MISMATCH' });
      review.body = originalBody;
      assert.equal(mutations, 1);
    } });
  assert.equal(f.envelope.step, 1);
  assert.equal(mutations, 1);
});

test('concurrent delivery of one native command serializes through OS flock and admits it once', async t => {
  assert.equal(process.platform, 'linux', 'This concurrency proof requires Linux flock.');
  const root = await mkdtemp(join(tmpdir(), 'relay-native-admission-'));
  t.after(() => rm(root, { recursive: true, force: true }));
  const subject = { id: 1000, number: 42, state: 'open', user: { login: CONSUMER.owner }, body: charter,
    labels: [{ name: 'codex-ready-auto' }] };
  await writeFile(join(root, 'subject.json'), JSON.stringify(subject), { mode: 0o600 });
  const moduleSource = `
    import {readFile,writeFile} from 'node:fs/promises';
    import {join} from 'node:path';
    import {CONSUMER} from './consumer/consumer.mjs';
    import {createPublicationBroker} from './controller/src/publication-broker.mjs';
    import {createAttemptStore} from './controller/src/attempt-store.mjs';
    import {labelRunName} from './controller/src/launch-metadata.mjs';
    import {WRITER} from './controller/src/execution-contract.mjs';
    const root=process.env.TEST_FIXTURE_ROOT;const runId=Number(process.env.TEST_RUN_ID);
    const repository=CONSUMER.repository;const subjectPath=join(root,'subject.json');
    const read=async()=>JSON.parse(await readFile(subjectPath,'utf8'));
    const write=async value=>writeFile(subjectPath,JSON.stringify(value),{mode:0o600});
    const events=[{id:71,event:'labeled',actor:{login:CONSUMER.owner,type:'User'},
      label:{name:'codex-ready-auto'},created_at:'2026-09-04T12:00:00Z'}];
    const api={getRun:async id=>({id,repository:{full_name:repository},actor:{login:CONSUMER.owner},status:'in_progress',
      event:'issues',head_branch:CONSUMER.baseBranch,display_title:labelRunName({route:'auto',target:'issue',number:42},
        {body:'Authority model: github-native-v1',labels:[{name:'codex-ready-auto'}]}),path:CONSUMER.routingWorkflow,run_attempt:1,
      created_at:'2026-09-04T12:00:01Z'}),userIdentity:async login=>({login,id:701,type:'Bot'}),
      get:async path=>path==='/issues/42'?read():path.startsWith('/git/ref/heads/')?{object:{sha:'a'.repeat(40)}}
        :path.startsWith('/git/matching-refs/heads/')?[]:Promise.reject(new Error('Unexpected GET '+path)),
      list:async path=>path.endsWith('/events')?events:[],ensureStepLabel:async()=>{},
      post:async(path,data)=>{const subject=await read();subject.labels.push(...data.labels.map(name=>({name})));await write(subject);return subject.labels;},
      patch:async(path,data)=>{const subject=await read();subject.labels=data.labels.map(name=>({name}));await write(subject);return subject;},
      delete:async()=>{const subject=await read();subject.labels=subject.labels.filter(label=>label.name!=='codex-ready-auto');await write(subject);
        events.push({id:72,event:'unlabeled',actor:{login:WRITER,type:'Bot'},label:{name:'codex-ready-auto'},created_at:'2026-09-04T12:00:01Z'});}};
    try { const receipt=await createPublicationBroker({api,store:createAttemptStore(join(root,'attempts')),publisher:{},streamlinedAdmission:true})
      .dispatch({operation:'admit',runId,target:'issue',number:42,issueNumber:42,route:'auto',transport:'label',step:null});
      process.stdout.write(JSON.stringify({step:receipt.envelope.step})+'\\n'); }
    catch(error){process.stdout.write(JSON.stringify({code:error.code??'UNEXPECTED'})+'\\n');}
  `;
  const run = async runId => JSON.parse((await exec('/usr/bin/flock', ['-w', '10', join(root, 'publication-v2.lock'),
    process.execPath, '--import', './consumer/test-support/consumer-env.mjs', '--input-type=module', '-e', moduleSource],
  { cwd: fileURLToPath(new URL('../../', import.meta.url)), env: { ...process.env, TEST_FIXTURE_ROOT: root, TEST_RUN_ID: String(runId) } })).stdout.trim());
  const results = await Promise.all([run(100), run(101)]);
  assert.deepEqual(results.filter(result => result.step), [{ step: 1 }], JSON.stringify(results));
  assert.deepEqual(results.filter(result => result.code), [{ code: 'PREDISPATCH_EXECUTION_EVIDENCE_CONFLICT' }]);
  const labels = JSON.parse(await readFile(join(root, 'subject.json'), 'utf8')).labels;
  assert.deepEqual(labels, [{ name: 'step-1' }]);
});
