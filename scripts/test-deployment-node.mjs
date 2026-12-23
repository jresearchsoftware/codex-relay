import { spawnSync } from 'node:child_process';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { isolatedCodexProcess } from '../deploy/ansible/roles/relay_codex_runtime/files/relay-codex-isolation.mjs';

const scratch = mkdtempSync(join(tmpdir(), 'relay-deployment-node-'));
try {
  const probe = isolatedCodexProcess({
    binary: '/usr/bin/sh',
    packageRoot: '/usr/share',
    cwd: scratch,
    toolchainRoot: '/usr',
    args: ['-c', "cc -x c - -o ./compiler-probe && ./compiler-probe && awk 'BEGIN { exit 0 }' && openssl version"],
  });
  const result = spawnSync(probe.command, probe.args, {
    env: { PATH: '/usr/bin:/bin' },
    input: 'int main(void) { return 0; }\n',
    encoding: 'utf8',
    timeout: 10_000,
  });
  if (result.status !== 0) {
    const cause = result.error?.message || result.stderr.trim() || `exit ${result.status ?? result.signal}`;
    console.error(`Deployment Node suite requires working Bubblewrap, a C toolchain, awk and OpenSSL for its native isolation check: ${cause}`);
    console.error('Use a capable Linux executor, or select individual files or cases as described in CONTRIBUTING.md.');
    process.exitCode = 2;
  }
} finally {
  rmSync(scratch, { recursive: true, force: true });
}
