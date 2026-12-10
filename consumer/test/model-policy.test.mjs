import test from 'node:test';
import assert from 'node:assert/strict';
import { CONSUMER } from '../consumer.mjs';
import { consumerDigest, prepareModelConsumer, validateConsumer, verifyModelConsumer,
  EXECUTION_PATH_NAMES } from '../consumer-config.mjs';

const desiredModel = 'synthetic-model-after';
const changed = (current = CONSUMER, model = desiredModel) => {
  const desired = structuredClone(current);
  delete desired.defaultProfile.executionDigestModel;
  desired.defaultProfile.cliModelId = model;
  return desired;
};

test('default-model publication retains exact legacy digest and immutable resolved profiles', () => {
  const before = JSON.stringify(CONSUMER);
  const digest = consumerDigest(CONSUMER);
  const desired = changed();
  assert.notEqual(consumerDigest(validateConsumer(desired)), digest);
  const prepared = prepareModelConsumer(CONSUMER, desired);
  assert.equal(prepared.defaultProfile.cliModelId, desiredModel);
  assert.equal(prepared.defaultProfile.executionDigestModel, CONSUMER.defaultProfile.cliModelId);
  assert.equal(consumerDigest(prepared), digest);
  assert.equal(JSON.stringify(CONSUMER), before);
  assert.equal(verifyModelConsumer(prepared, desired, digest), true);
  assert.equal(verifyModelConsumer(prepared, desired, 'f'.repeat(64)), false);
  assert.equal(verifyModelConsumer(prepared, CONSUMER, digest), false);
  assert.equal(Object.isFrozen(prepared.defaultProfile), true);
});

test('multiple transitions and reversion keep the original model anchor', () => {
  const digest = consumerDigest(CONSUMER);
  const first = prepareModelConsumer(CONSUMER, changed());
  for (const model of ['synthetic-model-third', CONSUMER.defaultProfile.cliModelId]) {
    const desired = changed(first, model);
    const next = prepareModelConsumer(first, desired);
    assert.equal(next.defaultProfile.cliModelId, model);
    assert.equal(next.defaultProfile.executionDigestModel, CONSUMER.defaultProfile.cliModelId);
    assert.equal(consumerDigest(next), digest);
    assert.equal(verifyModelConsumer(next, desired, digest), true);
  }
});

test('canonical snapshots and primary/derived slots preserve original nested digest order', () => {
  const baseline = structuredClone(CONSUMER);
  baseline.executionSlots = [{ id: 'primary', runnerName: 'model-primary', runnerUser: 'model-runner',
    runtimeUser: baseline.runtimeUser, workGroup: 'model-work',
    paths: Object.fromEntries(EXECUTION_PATH_NAMES.map(name => [name, baseline.paths[name]])) },
  { id: 'slot-2', runnerName: 'model-second', runnerUser: 'model-runner',
    runtimeUser: baseline.runtimeUser, workGroup: 'model-work',
    paths: Object.fromEntries(EXECUTION_PATH_NAMES.map(name => [name, `/var/lib/model-second/${name}`])) }];
  baseline.generalRunnerPool = { desiredCapacity: 2 };
  const previous = validateConsumer(baseline);
  const sort = value => value && typeof value === 'object'
    ? Array.isArray(value) ? value.map(sort)
      : Object.fromEntries(Object.keys(value).sort().map(key => [key, sort(value[key])])) : value;
  const desired = sort(changed(previous));
  const prepared = prepareModelConsumer(previous, desired);
  assert.equal(consumerDigest(prepared), consumerDigest(previous));
  assert.equal(verifyModelConsumer(prepared, desired, consumerDigest(previous)), true);
  assert.deepEqual(Object.keys(prepared.executionSlots[1].paths), Object.keys(previous.executionSlots[1].paths));
  for (const mutate of [value => { value.generalRunnerPool.desiredCapacity++; },
    value => { value.executionSlots[1].paths.attemptRoot += '-moved'; }]) {
    const mixed = structuredClone(desired); mutate(mixed);
    assert.throws(() => prepareModelConsumer(previous, mixed), { code: 'CONSUMER_CONFIG_INVALID' });
  }
});

test('desired configuration cannot supply an anchor or hide another effective change', () => {
  const anchored = prepareModelConsumer(CONSUMER, changed());
  for (const alter of [
    value => { value.defaultProfile.executionDigestModel = CONSUMER.defaultProfile.cliModelId; },
    value => { value.defaultProfile.effort = value.defaultProfile.effort === 'high' ? 'medium' : 'high'; },
    value => { value.defaultProfile.speed = 'fast'; },
    value => { value.owner = 'different-owner'; },
    value => { value.paths.attemptRoot += '-different'; },
    value => { value.generalRunnerPool = { desiredCapacity: 2 }; }
  ]) {
    const desired = changed(); alter(desired);
    assert.throws(() => prepareModelConsumer(anchored, desired), { code: 'CONSUMER_CONFIG_INVALID' });
  }
  for (const invalid of ['', null, 'unsafe/model', 'a'.repeat(129)]) {
    const current = structuredClone(anchored); current.defaultProfile.executionDigestModel = invalid;
    assert.throws(() => validateConsumer(current), { code: 'CONSUMER_CONFIG_INVALID' });
  }
});
