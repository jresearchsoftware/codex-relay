import assert from 'node:assert/strict';
import { execFile } from 'node:child_process';
import { chmod, chown, copyFile, mkdir, mkdtemp, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { promisify } from 'node:util';
import { pathToFileURL } from 'node:url';
import { stageCollectionLibrary } from './fixture.mjs';

const exec = promisify(execFile);
const uid = 65534; const gid = 65534;

function identity() {
  return { uid: process.geteuid(), gid: process.getegid(), groups: process.getgroups() };
}

// Root cannot establish a real DAC denial with chmod alone. Run the same case
// as a real unprivileged process, using only copied test code and private scratch.
// An unavailable identity transition is a test failure, never an empty pass.
export async function unprivilegedCase(t, name) {
  if (process.getuid?.() !== 0) {
    t.diagnostic(`permission executor ${JSON.stringify(identity())}`);
    const cases = await import('./permission-cases.mjs');
    return cases[name](t);
  }
  const root = await mkdtemp(join(tmpdir(), 'relay-unprivileged-case-'));
  t.after(() => rm(root, { recursive: true, force: true }));
  await chmod(root, 0o755);
  const library = join(root, 'library');
  await stageCollectionLibrary(library, gid);
  await mkdir(join(library, 'controller/test'), { mode: 0o750 });
  await chown(join(library, 'controller/test'), 0, gid);
  for (const file of ['fixture.mjs', 'permission-cases.mjs']) {
    const target = join(library, 'controller/test', file);
    await copyFile(new URL(file, import.meta.url), target);
    await chown(target, 0, gid); await chmod(target, 0o640);
  }
  const scratch = join(root, 'scratch');
  await mkdir(scratch, { mode: 0o700 }); await chown(scratch, uid, gid);
  const program = `
import assert from 'node:assert/strict';
import test from 'node:test';
const identity = { uid: process.geteuid(), gid: process.getegid(), groups: process.getgroups() };
assert.equal(identity.uid, ${uid}); assert.equal(identity.gid, ${gid});
// Node includes the effective primary GID in getgroups().
assert.deepEqual(identity.groups, [${gid}]);
await import(${JSON.stringify(pathToFileURL(join(library, 'consumer/test-support/consumer-env.mjs')).href)});
const cases = await import(${JSON.stringify(pathToFileURL(join(library, 'controller/test/permission-cases.mjs')).href)});
test(${JSON.stringify(name)}, async t => {
  t.diagnostic('permission executor ' + JSON.stringify(identity));
  try { await cases[${JSON.stringify(name)}](t); }
  catch (error) { t.diagnostic(JSON.stringify({ code: error.code, details: error.details, cause: error.cause?.message })); throw error; }
});
`;
  // Start a fresh executable after dropping credentials. A process that only
  // calls setuid retains Linux's nondumpable /proc ownership, which would deny
  // its Git children access to the collector's pinned /proc/<pid>/fd handles.
  const launcher = `
import { spawnSync } from 'node:child_process';
process.setgroups([]); process.setgid(${gid}); process.setuid(${uid});
const child = spawnSync(process.execPath, ['--input-type=module', '--eval', ${JSON.stringify(program)}], { stdio: 'inherit' });
if (child.error) throw child.error;
process.exitCode = child.status ?? 1;
`;
  const result = await exec(process.execPath, ['--input-type=module', '--eval', launcher], {
    cwd: scratch, env: { PATH: process.env.PATH, TMPDIR: scratch }, timeout: 60000,
    maxBuffer: 1024 * 1024
  }).catch(error => {
    assert.fail(`unprivileged permission case failed (exit=${error.code}, signal=${error.signal ?? 'none'})\n${error.stdout ?? ''}\n${error.stderr ?? ''}`);
  });
  assert.match(result.stdout, /# tests 1\b/);
  assert.match(result.stdout, /# pass 1\b/);
  assert.match(result.stdout, /# fail 0\b/);
  assert.match(result.stdout, /# skipped 0\b/);
  assert.match(result.stdout, /# cancelled 0\b/);
  assert.match(result.stdout, /# todo 0\b/);
  t.diagnostic(`permission executor ${JSON.stringify({ uid, gid, groups: [gid] })}; child TAP: 1 pass, 0 failures, 0 skips`);
}
