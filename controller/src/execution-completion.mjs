import { join } from 'node:path';

// Clean Reinstall also embeds this classifier to read retained receipts.
// Keep its attempt binding independent of role instructions and install state.
export const TEAM_WORKFLOW = 'coordinator-developer-v1';
export const NATIVE_REPORT_HANDOFF = 'native-report-v1';

export function nativeReportHandoff(envelope) {
  return envelope?.backend === 'app-server' && envelope.appServerTarget?.handoffContract === NATIVE_REPORT_HANDOFF;
}

export function developerPublication(envelope) {
  return nativeReportHandoff(envelope) && envelope.appServerTarget.developerPublication === 'github-native-v1';
}

export function deliveryStatus(envelope) {
  return nativeReportHandoff(envelope) ? 'DELIVERED_PENDING_FRESH_REVIEW' : 'IMPLEMENTED_PENDING_FRESH_REVIEW';
}

export function appServerTeamEnabled(target, subagentsAllowed) {
  return target?.teamWorkflow === TEAM_WORKFLOW && subagentsAllowed === true;
}

const nativeId = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

// A native turn receipt and a reaped CLI process prove different lifecycles.
// Only the backend selected by this admission may establish execution completion.
export function executionEnded(envelope, execution) {
  if (execution?.child === 'not_started') {
    if (envelope?.backend !== 'app-server') return ['reaped', 'not_required'].includes(execution.containment);
    return execution.containment === 'not_required' && (!execution.appServer
      || ['thread-starting', 'thread-created'].includes(execution.appServer.phase));
  }
  if (execution?.child !== 'started') return false;
  if (envelope?.backend !== 'app-server') return execution.containment === 'reaped';
  const native = execution.appServer;
  return native?.phase === 'terminal' && native.attemptId === envelope.attemptId
    && native.handoffContract === envelope.appServerTarget?.handoffContract
    && native.teamWorkflow === (appServerTeamEnabled(envelope.appServerTarget, envelope.subagentsAllowed) ? TEAM_WORKFLOW : undefined)
    && nativeId.test(native.threadId) && nativeId.test(native.turnId)
    && (!Object.hasOwn(native, 'latestTurnId') || nativeId.test(native.latestTurnId))
    && (!Object.hasOwn(native, 'goalStatus') ||
      [null, 'complete', 'paused', 'blocked', 'usageLimited', 'budgetLimited'].includes(native.goalStatus))
    && typeof envelope.appServerTarget?.workspaceRoot === 'string'
    && native.socketPath === envelope.appServerTarget.socketPath
    && native.projectRoot === envelope.appServerTarget.projectRoot
    && native.cwd === join(envelope.appServerTarget.workspaceRoot, envelope.attemptId)
    && native.containment === execution.containment
    && ['completed', 'interrupted', 'failed'].includes(native.status)
    && execution.containment === `turn_${native.status}`;
}

export function terminalObservation(envelope, execution) {
  const { child, containment } = execution;
  if (envelope.backend !== 'app-server' || child === 'not_started') return { child, containment };
  const { phase, attemptId, threadId, turnId, status, socketPath, cwd } = execution.appServer;
  const appServer = { phase, attemptId, threadId, turnId, status, socketPath, cwd, containment };
  // Preserve the optional Desktop binding and continuing-turn evidence
  // only when the original attempt recorded them.
  for (const key of ['projectRoot', 'latestTurnId', 'goalStatus', 'teamWorkflow', 'handoffContract']) {
    if (Object.hasOwn(execution.appServer, key)) appServer[key] = execution.appServer[key];
  }
  return { child, containment, appServer };
}
