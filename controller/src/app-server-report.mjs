import { createBoundedUtf8Capture } from './utf8-capture.mjs';

export const NATIVE_REPORT_BYTES = 16 * 1024;
export const NATIVE_REPORT_TRUNCATED = 'APP_SERVER_REPORT_TRUNCATED';

// Codex 0.173 emits this typed completion item on the initiating parent
// turn, including when that turn has already ended. A later assignment to
// the same child has a different native turn ID and requires its own return.
const completionId = turnId => `subagent-completed-${turnId}`;

function timestamp(value) {
  return Number.isSafeInteger(value) && value >= 0;
}

export async function inspectNativeReport({ turns, descendants, team, rootId, items }) {
  const latest = turns.at(-1);
  // A started but unmaterialized team child leaves the disposition unknown.
  if (team && descendants.some(child => !child.latestTurn)) return undefined;
  const returns = new Map();
  if (team) {
    for (const child of descendants) {
      if (child.parentThreadId === rootId && child.latestTurn.status === 'completed') {
        returns.set(completionId(child.latestTurn.id), child.id);
      }
    }
  }

  const returnedAt = new Map();
  let report;
  let beforeReport;
  for (const turn of [...turns].reverse()) {
    if (turn.id !== latest.id && returnedAt.size === returns.size) break;
    for await (const page of items(turn.id)) {
      for (const row of page) {
        const { item } = row ?? {};
        if (row?.turnId !== turn.id || !item || typeof item.type !== 'string') {
          throw Object.assign(new Error('Native report history is unverified'), { code: 'APP_SERVER_HISTORY_UNVERIFIED' });
        }
        // Descending native history selects the latest explicit final answer,
        // never commentary, an async agent message or an earlier root turn.
        if (turn.id === latest.id && report === undefined && item.type === 'agentMessage' &&
            item.phase === 'final_answer' && item.delivery == null) {
          if (typeof item.text !== 'string' || !item.text.trim()) return undefined;
          const capture = createBoundedUtf8Capture(NATIVE_REPORT_BYTES);
          capture.push(item.text);
          const { value, truncated } = capture.finish();
          if (!value.trim()) return undefined;
          report = { nativeReport: value, nativeReportTurnId: turn.id,
            ...(truncated ? { nativeReportTruncated: true } : {}) };
          beforeReport = row.startedAtMs;
        }
        if (item.type === 'subAgentActivity' && item.kind === 'completed' && returns.has(item.id) && returns.get(item.id) === item.agentThreadId &&
            timestamp(row.completedAtMs)) {
          returnedAt.set(item.id, Math.max(returnedAt.get(item.id) ?? 0, row.completedAtMs));
        }
      }
    }
  }
  if (!report) return undefined;
  for (const id of returns.keys()) {
    if (!returnedAt.has(id) || !timestamp(beforeReport) || returnedAt.get(id) >= beforeReport) return undefined;
  }

  if (team) {
    for (const child of descendants) {
      // Successful direct child returns have precise turn-bound activity above.
      // For other terminal work the native turn exposes only whole seconds.
      const { status, completedAt } = child.latestTurn;
      if (child.parentThreadId === rootId && status === 'completed') continue;
      if (!timestamp(completedAt) || !timestamp(beforeReport) || beforeReport < completedAt * 1000) return undefined;
      if (beforeReport < (completedAt + 1) * 1000) {
        if (status !== 'failed' && status !== 'interrupted') return undefined;
        report.nativeReportPartial = true;
      }
    }
  }

  return report;
}
