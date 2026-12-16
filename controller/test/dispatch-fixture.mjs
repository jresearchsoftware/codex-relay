import { validateEnvelope } from '../src/execution-contract.mjs';
import { createDispatchAdapter } from '../src/github.mjs';

// Exercise the shared process lifecycle with synthetic children and original
// CLI envelopes. The installed dispatcher accepts only the operator smoke.
export function createDispatchFixture(options) {
  return createDispatchAdapter({ ...options, validate: validateEnvelope, dispatchArgs: [] });
}
