import assert from 'node:assert/strict';
import test from 'node:test';
import { compareWork } from '../../../scripts/measure-notification-dispatcher.mjs';

test('like quiet windows distinguish read/code reduction, inactive model-return cost and provider-hidden input correctness', async () => {
  const result=await compareWork();
  for(const key of ['quiet_active','quiet_inactive']) {
    const {before,after}=result[key];
    assert.equal(before.duration_ms,315000);assert.equal(after.duration_ms,315000);
    assert.ok(after.source_reads<before.source_reads);
    assert.ok(after.inbox_reads<=before.inbox_reads);
    assert.equal(after.native_waits,before.native_waits);
  }
  assert.equal(result.quiet_active.after.pump_returns_before_cutoff.length,0);
  assert.ok(result.quiet_inactive.after.pump_returns_before_cutoff.every(item=>item.reason==='inactive'));
  assert.equal(result.quiet_inactive.after.pump_returns_before_cutoff.length,6);
  assert.equal(result.hidden_input_correctness.before.pump_returns_before_cutoff.at(-1).time,600000);
  assert.equal(result.hidden_input_correctness.after.pump_returns_before_cutoff.at(-1).time,45000);
  assert.deepEqual(result.hidden_input_correctness.after.pending,['queued-list']);
  for(const key of ['observation','handling','delivery']) assert.ok(result.documented_code_bytes.after[key]<result.documented_code_bytes.before[key]);
  assert.equal(result.actual_model_tokens,'UNAVAILABLE');
});
