import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

// A shared checkout can have group-writable source files. Give tests a
// private copy of the bundled fixture so the real consumer mode check still
// applies, and preserve explicit consumer paths used by targeted fixtures.
if (process.env.RELAY_CONSUMER_CONFIG === undefined) {
  const directory = mkdtempSync(join(tmpdir(), 'relay-test-consumer-'));
  process.once('exit', () => rmSync(directory, { recursive: true, force: true }));
  const config = join(directory, 'consumer.json');
  writeFileSync(config, readFileSync(new URL('../fixtures/example.json', import.meta.url)), { mode: 0o600 });
  process.env.RELAY_CONSUMER_CONFIG = config;
}
