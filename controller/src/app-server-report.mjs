import { APP_SERVER_NATIVE_ID } from './codex-usage.mjs';
import { createBoundedUtf8Capture } from './utf8-capture.mjs';

export const NATIVE_REPORT_BYTES = 16 * 1024;
export const NATIVE_REPORT_TRUNCATED = 'APP_SERVER_REPORT_TRUNCATED';

export function reportMatchesSettlement(native) {
  const settled = native.latestTurnId ?? native.turnId;
  return APP_SERVER_NATIVE_ID.test(native.nativeReportTurnId ?? '') &&
    (native.nativeReportSettledTurnId === undefined
      ? native.nativeReportTurnId === settled
      : native.nativeReportTurnId !== settled && native.nativeReportSettledTurnId === settled);
}

// Native completion activity belongs to the initiating parent turn, even
// when that turn has ended. A later assignment requires its own return.
const completionId = turnId => `subagent-completed-${turnId}`;
const timestamp = value => Number.isSafeInteger(value) && value >= 0;

export async function inspectNativeReport({ turns, descendants, team, rootId, items, reconciliation }) {
  const latest = turns.at(-1);
  if (team && descendants.some(child => !child.latestTurn)) return undefined;
  const returns = new Map(descendants.filter(child =>
    child.parentThreadId === rootId && child.latestTurn.status === 'completed')
    .map(child => [completionId(child.latestTurn.id), child.id]));

  const returnedAt = new Map();
  let report;
  let beforeReport;
  let reconciliationInputAt;
  let lateEvidence = false;
  for (const turn of [...turns].reverse()) {
    if (report && returnedAt.size === returns.size) break;
    let passive = turn.status === 'completed';
    let laterAsyncDelivery = false;
    for await (const page of items(turn.id)) {
      for (const row of page) {
        const { item } = row ?? {};
        if (row?.turnId !== turn.id || !item || typeof item.type !== 'string') {
          throw Object.assign(new Error('Native report history is unverified'), { code: 'APP_SERVER_HISTORY_UNVERIFIED' });
        }
        if (turn.id === reconciliation?.turnId && item.type === 'userMessage' &&
            item.clientId === reconciliation.messageId) reconciliationInputAt = row.completedAtMs;
        const final = item.type === 'agentMessage' && item.phase === 'final_answer' && item.delivery == null;
        const searching = !report;
        if (searching && final && typeof item.text === 'string' && item.text.trim()) {
          if (turn.status !== 'completed') return undefined;
          const capture = createBoundedUtf8Capture(NATIVE_REPORT_BYTES);
          capture.push(item.text);
          const { value, truncated } = capture.finish();
          if (!value.trim()) return undefined;
          report = { nativeReport: value, nativeReportTurnId: turn.id,
            ...(truncated ? { nativeReportTruncated: true } : {}) };
          beforeReport = row.startedAtMs;
        }
        const completion = item.type === 'subAgentActivity' && item.kind === 'completed' &&
          returns.get(item.id) === item.agentThreadId && returns.has(item.id) && timestamp(row.completedAtMs);
        if (completion) returnedAt.set(item.id, Math.max(returnedAt.get(item.id) ?? 0, row.completedAtMs));
        if (searching && !report && !(completion || item.type === 'reasoning' ||
            final && typeof item.text === 'string' && !item.text.trim())) {
          passive = false;
          // The same turn can acquire an async delivery after its final
          // answer. Native history order places it ahead of that answer.
          if (item.type === 'agentMessage' && item.delivery != null) laterAsyncDelivery = true;
        }
      }
    }
    // A blank, successfully completed wake can follow the report. Tool use,
    // a new assignment, and visible async delivery still require disposition.
    if ((!report && !passive) || laterAsyncDelivery) lateEvidence = true;
  }
  // The reserved input binds the report to its own turn. Passive wakes can
  // advance settlement without changing that binding.
  if (!report || reconciliation && (report.nativeReportTurnId !== reconciliation.turnId ||
      !timestamp(reconciliationInputAt) || !timestamp(beforeReport) ||
      reconciliationInputAt >= beforeReport)) return undefined;
  for (const id of returns.keys()) {
    if (!returnedAt.has(id) || !timestamp(beforeReport)) return undefined;
    if (returnedAt.get(id) >= beforeReport) lateEvidence = true;
  }

  for (const child of descendants) {
    // Successful direct child returns have precise turn-bound activity above.
    // Other terminal work exposes only whole seconds.
    const { status, completedAt } = child.latestTurn;
    if (child.parentThreadId === rootId && status === 'completed') continue;
    if (!timestamp(completedAt) || !timestamp(beforeReport)) return undefined;
    if (beforeReport < completedAt * 1000) lateEvidence = true;
    else if (beforeReport < (completedAt + 1) * 1000) {
      if (status !== 'failed' && status !== 'interrupted') return undefined;
      report.nativeReportPartial = true;
    }
  }

  if (report.nativeReportTurnId !== latest.id) report.nativeReportSettledTurnId = latest.id;
  if (lateEvidence) report.nativeReportPartial = true;
  return { report, lateEvidence, needsReconciliation: lateEvidence && report.nativeReportTurnId !== latest.id };
}
