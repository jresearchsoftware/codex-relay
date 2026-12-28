import { tap } from 'node:test/reporters';

export function incompleteInventory(summary) {
  if (!summary) return 'missing test inventory';
  const { tests, passed, failed, cancelled, skipped, todo } = summary.counts;
  if (!tests || passed !== tests || failed || cancelled || skipped || todo) {
    return JSON.stringify(summary.counts);
  }
  return null;
}

// Node supplies structured events before TAP formatting. A root qualification
// must never turn a skipped capability or an unexecuted case into success.
export default async function* qualificationReporter(source) {
  let summary;
  async function* observe() {
    for await (const event of source) {
      if (event.type === 'test:summary' && !event.data.file) summary = event.data;
      yield event;
    }
  }
  yield* tap(observe());
  if (process.geteuid?.() === 0) {
    const incomplete = incompleteInventory(summary);
    if (incomplete) {
      process.exitCode = 1;
      yield `# PRIVILEGED_TEST_INCOMPLETE: ${incomplete}\n`;
    }
  }
}
