import { executionEnded, nativeReportHandoff } from './execution-completion.mjs';
import { NATIVE_REPORT_BYTES } from './app-server-report.mjs';

export function attributableNativeReport(envelope, execution) {
  const native = execution?.appServer;
  if (nativeReportHandoff(envelope) && execution?.child === 'started' && executionEnded(envelope, execution)
    && native.nativeReportTurnId === (native.latestTurnId ?? native.turnId)
    && typeof native.nativeReport === 'string' && native.nativeReport.trim()
    && Buffer.byteLength(native.nativeReport) <= NATIVE_REPORT_BYTES) return native.nativeReport;
  return undefined;
}

export function executionDeliverable(envelope, execution) {
  if (!nativeReportHandoff(envelope)) return execution?.result?.status === 'success';
  return Boolean(!execution?.errorCode && !execution?.appServer?.failureCode && !execution?.appServer?.nativeReportPartial
    && execution?.containment === 'turn_completed' && attributableNativeReport(envelope, execution));
}
