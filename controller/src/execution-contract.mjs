import { executionEnded, NATIVE_REPORT_HANDOFF } from './execution-completion.mjs';
import { safeModel, safeEffort } from '../../runtime/src/codex-profile.mjs';
import { resolveAppServerTarget, safeBranch as safeConsumerBranch } from '../../consumer/consumer-config.mjs';
import { CONSUMER, CONSUMER_DIGEST } from '../../consumer/consumer.mjs';
import { createHash } from 'node:crypto';
import { safeDiagnosticStoreReference, safeFailureDiagnosticReference, safeFallbackReference, safeRuntimeLifecycle, safeLauncherDiagnosticSummary } from './diagnostics.mjs';
import { EXECUTION_DEFINITION } from '../../contracts/src/execution-defaults.mjs';
import { failureFacts, safeFailureFacts } from './failure-report.mjs';
import { normalizeCodexUsage } from './codex-usage.mjs';
import { validateAdmissionSnapshot, canonicalAuthorityJson, sha256Body } from '../../contracts/src/github-authority.mjs';

export const REPOSITORY = CONSUMER.repository;
export const OWNER = CONSUMER.owner;
export const WRITER = CONSUMER.writerApp.expectedActor;
export const REVIEWER = CONSUMER.reviewerApp.expectedActor;
export const BASE_BRANCH = CONSUMER.baseBranch;
export const VERSION = 2;
// Consumer-owned validationWorkflow implements declared names. These IDs are
// validation obligations, never executable shell or proof that a check passed.
export const DEFAULT_NATIVE_VALIDATIONS = Object.freeze([...EXECUTION_DEFINITION.input_schema.properties.required_validation.items.enum]);
// Declaring supported consumer IDs does not make every ID a default obligation.
// Decisions and CRs select their bounded required list from this allowlist.
export const NATIVE_VALIDATIONS = new Set([...DEFAULT_NATIVE_VALIDATIONS, ...(CONSUMER.validationNames ?? [])]);
// These are authority or semantic decisions that the controller can expose as
// a truthful BLOCKED domain result without pretending that a worker ran or
// that a protected boundary was crossed. Runtime/transport failures are not in
// this set and remain genuine automation failures.
export const NORMAL_DOMAIN_BLOCK_CODES = new Set([
  'SEMANTIC_RESULT_BLOCKED',
  'STEP_LABEL_MISSING', 'STEP_LABEL_MULTIPLE', 'STEP_LABEL_INVALID', 'STEP_LABEL_MISMATCH', 'STEP_DISPLAY_MISMATCH',
  'CHANGE_REQUEST_STEP_INVALID', 'CHANGE_REQUEST_STEP_MISMATCH', 'READY_EVENT_STALE', 'READY_LABEL_AMBIGUOUS',
  'READY_EVENT_ALREADY_CONSUMED', 'READY_EVENT_QUEUED', 'READY_CONSUMPTION_UNCERTAIN',
  'ISSUE_AUTHORITY_MISSING', 'ISSUE_AUTHORITY_INVALID', 'ISSUE_AUTHORITY_AMBIGUOUS',
  'ISSUE_STARTING_HEAD_REQUIRED', 'ISSUE_STARTING_HEAD_INVALID',
  'ISSUE_CONTINUATION_INVALID', 'TASK_BRANCH_MISSING', 'TASK_BRANCH_LOOKUP_INVALID', 'TASK_BRANCH_HISTORY_UNVERIFIED',
  'ISSUE_NOT_ADMITTED', 'SUBAGENTS_PERMISSION_INVALID',
  'CURRENT_CHANGE_REQUEST_MISSING', 'CURRENT_TASK_AUTHORITY_MISSING', 'CURRENT_METADATA_MISSING',
  'CURRENT_VALIDATION_MISSING', 'REVIEW_BODY_INVALID', 'MALFORMED_CONTRACT', 'CONTRACT_COUNT_INVALID', 'CONTRACT_YAML_INVALID',
  'EXECUTABLE_CR_INVALID',
  'CONTRACT_NESTING', 'CONTRACT_DUPLICATE_KEY', 'CONTRACT_VALUE_AMBIGUOUS', 'CONTRACT_BINDING_INVALID',
  'CONTRACT_HEAD_MISMATCH', 'CONTRACT_SET_INVALID', 'CONTRACT_TEXT_INVALID', 'CONTRACT_PLACEHOLDER',
  'CONTRACT_DUPLICATE_VALUE', 'MODEL_PROFILE_INVALID', 'PR_NOT_ADMITTED', 'PR_AMBIGUOUS', 'CANONICAL_ISSUE_AMBIGUOUS',
  'STARTING_STATE_MISMATCH', 'TASK_BRANCH_ALREADY_EXISTS', 'INTEGRATION_CONFLICT', 'INTEGRATION_BASE_INVALID',
  'AUTHORITY_CHANGED', 'PR_AUTHORITY_CHANGED', 'REMOTE_HEAD_CHANGED', 'PR_HEAD_OBSERVATION_STALE',
  'COMMIT_PATH_INVALID', 'COMMIT_OWNERSHIP_INVALID', 'COMMIT_FILE_MODE_INVALID', 'SECRET_PUBLICATION_SCAN_FAILED',
  'BRANCH_INVALID', 'ISSUE_PROFILE_INVALID', 'ISSUE_BRANCH_INVALID', 'ISSUE_CLOSURE_POLICY_INVALID', 'TARGET_BASE_INVALID',
  'LAUNCH_STEP_INVALID', 'LAUNCH_TASK_INVALID', 'LAUNCH_PR_INVALID', 'LAUNCH_METADATA_TOO_LONG',
  'CHECKOUT_ALREADY_EXISTS', 'CHECKOUT_DIRTY', 'CHECKOUT_UNPUBLISHED', 'CANONICAL_BRANCH_MISSING',
  'REQUIRED_VALIDATION_UNSUPPORTED', 'NO_DURABLE_PROGRESS',
  'APP_SERVER_TARGET_NOT_CONFIGURED', 'APP_SERVER_TARGET_REQUIRES_TEAM', 'DEVELOPER_PUBLICATION_REQUIRES_TEAM',
  'AUTHORITY_MODEL_INVALID', 'AUTHORITY_CHARTER_INVALID', 'AUTHORITY_RECORD_INVALID', 'AUTHORITY_TARGET_MISMATCH',
  'AUTHORITY_PARENT_MISMATCH', 'AUTHORITY_STARTING_STATE_INVALID', 'AUTHORITY_CR_BINDING_INVALID',
  'AUTHORITY_VALIDATION_UNKNOWN', 'AUTHORITY_REFERENCE_DUPLICATE', 'AUTHORITY_RESULT_INVALID',
  'AUTHORITY_MIGRATION_REQUIRED', 'AUTHORITY_CHARTER_MISMATCH', 'AUTHORITY_CLOSURE_MISMATCH',
  'AUTHORITY_BODY_INVALID', 'AUTHORITY_BLOCK_AMBIGUOUS', 'AUTHORITY_JSON_INVALID', 'AUTHORITY_JSON_NONCANONICAL',
  'AUTHORITY_RECORDS_INVALID', 'AUTHORITY_NATIVE_RECORD_INVALID', 'AUTHORITY_NATIVE_RECORD_DUPLICATE',
  'AUTHORITY_SOURCE_MISMATCH', 'AUTHORITY_NATIVE_PARENT_MISMATCH', 'AUTHORITY_NATIVE_KIND_MISMATCH',
  'AUTHORITY_DECISION_UNTRUSTED', 'AUTHORITY_DECISION_MISMATCH', 'AUTHORITY_DECISION_SUPERSESSION_INVALID',
  'AUTHORITY_DECISION_NOT_NORMALIZED', 'AUTHORITY_DECISION_EMPTY', 'AUTHORITY_DECISION_SCOPE_MISMATCH',
  'AUTHORITY_DECISION_SUPERSEDED', 'AUTHORITY_WARNING_DUPLICATE', 'AUTHORITY_FINDING_DUPLICATE',
  'AUTHORITY_CONTEXT_TOO_LARGE', 'AUTHORITY_TRUST_BINDING_INVALID',
  'AUTHORITY_REQUEST_MISSING', 'AUTHORITY_SUPERSESSION_INVALID', 'AUTHORITY_SUPERSESSION_AMBIGUOUS',
  'AUTHORITY_STEP_INVALID', 'AUTHORITY_STEP_MISMATCH', 'AUTHORITY_REQUEST_TARGET_MISMATCH',
  'AUTHORITY_SOURCE_TARGET_MISMATCH', 'AUTHORITY_ROUTE_MISMATCH', 'AUTHORITY_REQUEST_SUPERSEDED',
  'AUTHORITY_CONTINUATION_INVALID', 'AUTHORITY_TITLE_PROJECTION_MISMATCH'
]);
export const isNormalDomainBlock = value => NORMAL_DOMAIN_BLOCK_CODES.has(typeof value === 'string' ? value : value?.code);
export const isAdmissionDomainBlock = value => {
  const code = typeof value === 'string' ? value : value?.code;
  return code !== 'SEMANTIC_RESULT_BLOCKED' && NORMAL_DOMAIN_BLOCK_CODES.has(code);
};

// Red-exit audit: admission/authority decisions are domain blockers before
// execution. After execution, classification additionally requires containment,
// complete collection and durable publication (or proven absence of progress).
// Worker semantic/format/nonzero results can be incomplete without breaking
// orchestration. Transport, helper/launcher, journal, object-import, credential,
// ambiguous mutation and unknown internal failures remain exceptional. Never
// classify by Error.name, message text, or a worker-supplied success flag alone.
const WORKER_DOMAIN_CODES = new Set(['CODEX_JSON_INVALID', 'CODEX_RESULT_MISSING', 'CODEX_RESULT_INVALID',
  'CODEX_NONZERO_EXIT', 'CODEX_OUTPUT_TOO_LARGE', 'CODEX_RUNTIME_TIMEOUT', 'CODEX_SERVICE_TIER_UNSUPPORTED']);
const NATIVE_REPORT_DOMAIN_CODES = new Set(['APP_SERVER_TURN_INTERRUPTED', 'APP_SERVER_EXECUTION_INTERRUPTED',
  'APP_SERVER_GOAL_PAUSED', 'APP_SERVER_GOAL_BLOCKED', 'APP_SERVER_GOAL_USAGE_LIMITED', 'APP_SERVER_GOAL_BUDGET_LIMITED',
  'APP_SERVER_REPORT_TIMING_UNVERIFIED']);
export function safeDomainTerminal(error, record, stage) {
  const execution = record.execution;
  const lifecycle = safeRuntimeLifecycle(execution?.diagnostic?.runtime ?? error?.details?.failureDiagnostic ?? error?.details);
  if (lifecycle.persistence === 'failed' || ['failed', 'retained'].includes(lifecycle.cleanup)) return false;
  const domain = isNormalDomainBlock(error)
    || (stage === 'execution' && execution?.child === 'started' && (WORKER_DOMAIN_CODES.has(error?.code)
      || (record.envelope.appServerTarget?.handoffContract === NATIVE_REPORT_HANDOFF
        && execution.appServer?.failureCode === error?.code && NATIVE_REPORT_DOMAIN_CODES.has(error?.code))));
  if (!domain) return false;
  if (!execution) return stage === 'preflight';
  if (execution.reserved !== true || execution.returned !== true || !['started', 'not_started'].includes(execution.child)
    || !executionEnded(record.envelope, execution)) return false;
  const collected = record.collection;
  return collected?.clean === true && exactSha(collected.head)
    && (collected.head === record.envelope.startHead || record.progress?.head === collected.head);
}
export const fail = (code, observation) => { throw Object.assign(new Error(code), { code,
  ...(observation ? { observation } : {}) }); };
// A protocol mismatch has no admitted execution or Outcome authority. Keep it
// outside domain blockers so an old-format rejection cannot create a new chain.
export function requireCurrentProtocol() {
  throw Object.assign(new Error('CURRENT_PROTOCOL_REQUIRED: New execution requires schema 4.0 native authority on a coordinated, qualified installation. '
    + 'Reconcile the canonical Task marker; for an older Task, authorize current work through an active trusted Task-scoped schema 4.0 Decision amending purpose or scope after its latest schema 3.0 Request. '
    + 'PR remediation requires a current schema 4.0 Change Request. Preserve already-admitted attempts and exact bindings; do not fall back to legacy or schema 3.0 execution.'),
  { code: 'CURRENT_PROTOCOL_REQUIRED' });
}
export const digest = value => createHash('sha256').update(JSON.stringify(value)).digest('hex');
export const exactSha = value => typeof value === 'string' && /^[a-f0-9]{40}$/.test(value);
export const positive = value => Number.isSafeInteger(value) && value > 0;
export function branchName(value) {
  if (!safeConsumerBranch(value) || !value.startsWith(CONSUMER.taskBranchPrefix)) fail('BRANCH_INVALID');
  return value;
}
export function safePath(value) {
  return typeof value === 'string' && value.length > 0 && value.length < 512
    && !/[\\\x00-\x1f\x7f:]/.test(value) && !value.startsWith('/')
    && !value.split('/').some(p => p === '' || p === '.' || p === '..' || p.toLowerCase() === '.git');
}
export function validateEnvelope(e) {
  // Only the current immutable admission enters this runtime. Exact older
  // operations are routed to their frozen original source before this boundary.
  const nativeDispatch = e && positive(e.step) && e.attemptId === `run-${e.runId}`;
  const manualNoSource = e?.route === 'manual' && e?.request?.kind === 'admission'
    && e.branch === null && e.startHead === null && e.historicalBase === null;
  if (!e || e.version !== VERSION || e.repository !== REPOSITORY || e.consumerDigest !== CONSUMER_DIGEST
    || (Object.hasOwn(e, 'executionSlot') && (!CONSUMER.executionSlots || !CONSUMER.executionSlots.some(slot => slot.id === e.executionSlot)))
    || !safeModel(e.profile?.cliModelId) || !safeEffort(e.profile?.effort)
    || !positive(e.runId) || !nativeDispatch
    || !['issue', 'pull_request'].includes(e.target) || !positive(e.number) || !positive(e.issueNumber)
    || !['auto', 'manual'].includes(e.route) || (!manualNoSource && (!exactSha(e.startHead) || !exactSha(e.historicalBase)))
    || !exactSha(e.targetBase) || typeof e.authorityDigest !== 'string'
    || !/^[a-f0-9]{64}$/.test(e.authorityDigest)) fail('EXECUTION_ENVELOPE_INVALID');
  if (!manualNoSource) branchName(e.branch);
  if (e.request?.kind !== 'admission' || e.request.schema_version !== '4.0') fail('EXECUTION_ENVELOPE_INVALID');
  validateAdmissionSnapshot(e.request, { repository: REPOSITORY, task: e.issueNumber, validationNames: [...NATIVE_VALIDATIONS] });
  if (e.backend !== e.request.backend) fail('EXECUTION_ENVELOPE_INVALID');
  if (e.backend === 'app-server') {
    const configuredTarget = resolveAppServerTarget(CONSUMER, e.repository, e.appServerTarget?.environment);
    const handoffContract = e.appServerTarget?.handoffContract;
    const target = handoffContract === NATIVE_REPORT_HANDOFF ? { ...configuredTarget, handoffContract } : { ...configuredTarget };
    // A configured capability does not change the route of retained admissions.
    if (!Object.hasOwn(e.appServerTarget ?? {}, 'developerPublication')) delete target.developerPublication;
    if (!configuredTarget || !e.appServerTarget || canonicalAuthorityJson(e.appServerTarget) !== canonicalAuthorityJson(target)
      || e.request.app_server_target_sha256 !== sha256Body(canonicalAuthorityJson(target))
      || e.transport === 'label' && e.readyLabel !== (target.environment === 'privileged' ? 'codex-ready-app-server-privileged' : 'codex-ready-app-server')) fail('APP_SERVER_TARGET_BINDING_CHANGED');
  } else if (Object.hasOwn(e, 'appServerTarget') || ['codex-ready-app-server', 'codex-ready-app-server-privileged'].includes(e.readyLabel)) fail('EXECUTION_ENVELOPE_INVALID');
  if (e.request.step !== e.step || e.request.route !== e.route || e.request.branch !== e.branch
    || e.request.starting_head !== e.startHead || e.request.base_sha !== e.historicalBase
    || e.request.model !== e.profile.cliModelId || e.request.effort !== e.profile.effort
    || e.request.speed !== e.profile.speed
    || e.request.subagents !== e.subagentsAllowed || !e.requestReference
    || !/^[a-f0-9]{64}$/.test(e.requestReference.sha256 ?? '')) fail('EXECUTION_ENVELOPE_INVALID');
  if (e.request.authority.sha256 !== e.authorityDigest
    || e.request.attempt !== e.attemptId || e.request.run_id !== String(e.runId)
    || canonicalAuthorityJson(e.requestReference) !== canonicalAuthorityJson(e.request.authority.change_request ?? e.request.authority.charter)) fail('EXECUTION_ENVELOPE_INVALID');
  if (e.continuation && (e.target !== 'issue' || !exactSha(e.continuation.head) || e.continuation.head !== e.startHead
    || (e.continuation.pullRequest !== null && !positive(e.continuation.pullRequest)))) fail('EXECUTION_ENVELOPE_INVALID');
  if (typeof e.subagentsAllowed !== 'boolean') fail('SUBAGENTS_PERMISSION_INVALID');
  if (!Array.isArray(e.validation) || !e.validation.length || e.validation.some(name => !NATIVE_VALIDATIONS.has(name))) fail('REQUIRED_VALIDATION_UNSUPPORTED');
  return e;
}

// One bounded, safe causal summary. Absence is never an observation of non-execution.
export function causalEvidence(error, { child = 'unknown', containment = 'unknown', publishedHead = null, stage = 'execution' } = {}) {
  const detail = error?.details ?? {};
  const inherited = detail.causal ?? {};
  const diagnostic = detail.failureDiagnostic ?? detail;
  const safeDiagnostic = { ...safeFailureDiagnosticReference(detail), ...safeFailureDiagnosticReference(diagnostic),
    // Parent finalization happens after the worker diagnostic was emitted.
    // Preserve its latest lifecycle observations alongside the original cause.
    ...safeRuntimeLifecycle(detail) };
  const inheritedPublication = safeFailureDiagnosticReference(inherited.publication) ?? {};
  const inheritedRuntime = safeFailureDiagnosticReference(inherited.runtime) ?? {};
  const gitDiagnostic = safeDiagnostic.gitExitCode !== undefined || safeDiagnostic.classification?.startsWith('GIT_') === true;
  const launcher = { ...safeLauncherDiagnosticSummary(inherited.launcher),
    ...(!gitDiagnostic ? safeLauncherDiagnosticSummary(safeDiagnostic) : undefined) };
  // A later recorder can lack the child observation already captured by the
  // dispatcher. Unknown supplies no contrary fact and must not erase it. This
  // projection does not strengthen capsule containment or cleanup evidence.
  const observed = [safeDiagnostic.childState, inherited.observed?.child,
    typeof safeDiagnostic.childStarted === 'boolean' ? (safeDiagnostic.childStarted ? 'started' : 'not_started') : undefined,
    child].find(value => ['started', 'not_started'].includes(value)) ?? 'unknown';
  const code = /^[A-Z][A-Z0-9_]{0,79}$/.test(error?.code ?? '') ? error.code : 'UNCLASSIFIED_FAILURE';
  const parserFailure = ['CODEX_JSON_INVALID', 'CODEX_RESULT_INVALID', 'CODEX_RESULT_MISSING'].includes(code);
  const cause = safeDiagnostic.primaryCause ?? inherited.primaryCause;
  // The runtime's timeout closes launcher stdin and requests SIGTERM. Its
  // cancellation receipt describes that termination, not what triggered it.
  const timeoutTermination = code === 'CODEX_RUNTIME_TIMEOUT' && cause === 'EXECUTION_CANCELLED';
  const primary = parserFailure || timeoutTermination ? code : /^[A-Z][A-Z0-9_]{0,79}$/.test(cause ?? '') ? cause : null;
  const boundary = value => /^[a-z][a-z-]{0,39}$/.test(value ?? '') ? value : null;
  const executionId = detail.executionId ?? safeDiagnostic.executionId ?? inherited.executionId;
  const exitCode = safeDiagnostic.childExitCode ?? inherited.observed?.exitCode;
  const operation = safeDiagnostic.operation ?? inheritedPublication.operation;
  const priorCause = safeDiagnostic.priorCause ?? inheritedPublication.priorCause;
  const gitExitCode = safeDiagnostic.gitExitCode ?? inheritedPublication.gitExitCode;
  const childDiagnostic = safeDiagnostic.diagnosticCode !== undefined || safeDiagnostic.childExitCode !== undefined;
  const signal = (!gitDiagnostic && childDiagnostic ? safeDiagnostic.signal : undefined) ?? inherited.observed?.signal;
  const publicationSignal = (gitDiagnostic ? safeDiagnostic.signal : undefined) ?? inheritedPublication.signal;
  const runtime = {
    ...inheritedRuntime,
    ...(gitDiagnostic && safeDiagnostic.diagnosticCode ? { diagnosticCode: safeDiagnostic.diagnosticCode } : {}),
    ...(safeDiagnostic.syscall ? { syscall: safeDiagnostic.syscall } : {}),
    ...(safeDiagnostic.pathContext ? { pathContext: safeDiagnostic.pathContext } : {}),
    ...safeRuntimeLifecycle(safeDiagnostic)
  };
  if (Object.keys(runtime).length && safeDiagnostic.operation) runtime.operation = safeDiagnostic.operation;
  const publication = {
    ...(operation ? { operation } : {}),
    ...(priorCause ? { priorCause } : {}),
    ...(gitExitCode !== undefined ? { gitExitCode } : {}),
    ...(publicationSignal ? { signal: publicationSignal } : {})
  };
  return {
    ...safeFailureFacts(inherited), ...failureFacts(error),
    ...(detail.diagnosticRecorderFailed ? { diagnosticRecorderFailed: true } : {}),
    codexUsage: normalizeCodexUsage(detail.codexUsage ?? inherited.codexUsage),
    observed: { child: ['started', 'not_started', 'unknown'].includes(observed) ? observed : 'unknown',
      exitCode: Number.isInteger(exitCode) && exitCode >= 0 && exitCode <= 255 ? exitCode : null,
      ...(/^SIG[A-Z0-9]{1,29}$/.test(signal ?? '') ? { signal } : {}) },
    executionState: observed === 'started' ? 'confirmed' : observed === 'not_started' ? 'known-not-executed' : 'uncertain',
    executionId: /^[A-Za-z0-9_-]{1,128}$/.test(executionId ?? '') ? executionId : null,
    lastSuccessfulBoundary: boundary(detail.lastSuccessfulBoundary ?? inherited.lastSuccessfulBoundary),
    failureBoundary: parserFailure ? 'result-parse' : boundary(safeDiagnostic.boundary ?? inherited.failureBoundary ?? stage),
    classification: { code, source: primary ? 'observed' : 'fallback', stage },
    primaryCause: primary,
    containment: ['reaped', 'not_required', 'unknown', 'turn_completed', 'turn_failed', 'turn_interrupted'].includes(containment) ? containment : 'unknown',
    terminal: 'blocked', durable: { publishedHead: exactSha(publishedHead) ? publishedHead : null,
      diagnosticStore: safeDiagnosticStoreReference(detail.diagnosticStore ?? diagnostic.diagnosticStore ?? inherited.durable?.diagnosticStore) ?? null,
      ...(safeFallbackReference(detail.fallbackReference ?? diagnostic.fallbackReference ?? inherited.durable?.fallbackReference)
        ? { fallbackReference: safeFallbackReference(detail.fallbackReference ?? diagnostic.fallbackReference ?? inherited.durable?.fallbackReference) } : {}) },
    ...(Object.keys(runtime).length > 0 ? { runtime } : {}),
    ...(Object.keys(launcher).length > 0 ? { launcher } : {}),
    ...(Object.keys(publication).length > 0 ? { publication } : {}),
    nextAction: publishedHead ? 'reconcile-published-progress-before-new-owner-attempt' : observed === 'not_started' ? 'correct-cause-before-new-owner-attempt' : 'inspect-attempt-before-new-owner-attempt'
  };
}
