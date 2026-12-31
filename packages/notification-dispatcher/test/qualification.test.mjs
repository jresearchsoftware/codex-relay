import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { execFileSync, spawnSync } from 'node:child_process';
import { copyFileSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import test from 'node:test';

const root = resolve(import.meta.dirname, '../../..');
const qualifier = join(root, 'scripts/qualify-notification-dispatcher.ps1');
const packageRoot = join(root, 'packages/notification-dispatcher');
const developmentPin = JSON.parse(readFileSync(join(root, 'toolchain/vibevm-development.json'), 'utf8'));
const digest = value => createHash('sha256').update(value).digest('hex');
const pwsh = process.platform === 'linux' && spawnSync('pwsh', ['-NoLogo', '-NoProfile', '-Command', 'exit 0']).status === 0;

test('PowerShell qualification preserves full guards and explicitly isolates project-only split from USER drift', {
  skip: pwsh ? false : 'requires Linux and PowerShell for the modeled native-process fixture'
}, async t => {
  // Real PowerShell runs the complete qualifier. Only Vibe's process responses
  // and Windows USER-home resolution are modeled; no live profile is consulted.
  const fixture = mkdtempSync(join(tmpdir(), 'notification-qualification-'));
  t.after(() => rmSync(fixture, { recursive: true, force: true }));
  const temp = join(fixture, 'temp'); mkdirSync(temp);
  const exported = join(fixture, 'export'); mkdirSync(exported);
  const sourceRevision = 'a'.repeat(40), payload = 'b'.repeat(64);
  const files = JSON.parse(readFileSync(join(packageRoot, 'publisher.json'), 'utf8')).packages[0].files;
  const sha256 = {};
  for (const name of files) {
    mkdirSync(dirname(join(exported, name)), { recursive: true });
    copyFileSync(join(packageRoot, name), join(exported, name));
    sha256[name] = digest(readFileSync(join(exported, name)));
  }
  writeFileSync(join(exported, 'DISTRIBUTION.json'), JSON.stringify({
    package: 'org.jresearch.ai/notification-dispatcher', version: '2.0.0',
    source_revision: sourceRevision, payload_sha256: payload, sha256
  }));
  const zip = (directory, name) => {
    const archive = join(fixture, name);
    execFileSync('python3', ['-c', `import pathlib,sys,zipfile
root=pathlib.Path(sys.argv[1])
with zipfile.ZipFile(sys.argv[2], 'w') as archive:
 for path in sorted(root.rglob('*')):
  if path.is_file(): archive.write(path, path.relative_to(root).as_posix())`, directory, archive]);
    return archive;
  };
  const exportArchive = zip(exported, 'export.zip');
  const user = join(fixture, 'user'); mkdirSync(user);
  const skillHashes = {};
  for (const name of files.filter(x => x.startsWith('skill/'))) {
    mkdirSync(dirname(join(user, name)), { recursive: true });
    copyFileSync(join(exported, name), join(user, name));
    skillHashes[name.slice(6)] = sha256[name];
  }
  const provenance = { schema: 1, kind: 'native-user-projection-copy',
    package: 'org.jresearch.ai/notification-dispatcher', version: '2.0.0',
    source_revision: sourceRevision, export_payload_sha256: payload,
    native_content_hash: 'sha256:' + 'c'.repeat(64), scope: 'user', repeat_status: 'unchanged',
    helper_sha256: skillHashes['scripts/dispatcher.js'], session_sha256: skillHashes['scripts/session.js'], skill_sha256: skillHashes['SKILL.md'], sha256: skillHashes,
    tool: { version: developmentPin.version, platform: 'linux-x86_64-musl',
      sha256: developmentPin.linux_x86_64_musl_binary.sha256 } };
  const userArchive = (name, data = provenance) => {
    writeFileSync(join(user, 'PROJECTION.json'), JSON.stringify(data));
    return zip(user, name);
  };
  const validUserArchive = userArchive('user.zip');
  const badUserArchive = userArchive('user-mismatch.zip', { ...provenance, export_payload_sha256: 'd'.repeat(64) });
  let sequence = 0;
  const run = (scenario, { proof = 'split', preview, userZip = validUserArchive } = {}) => {
    const current = join(fixture, 'probe-' + sequence++); mkdirSync(current);
    const liveUser = join(current, 'live-user'); mkdirSync(liveUser);
    const prototype = join(liveUser, 'SKILL.md');
    writeFileSync(prototype, 'Owner-approved modified USER recovery prototype');
    const calls = join(current, 'calls.jsonl'), executable = join(current, 'vibe-fixture');
    writeFileSync(executable, `#!${process.execPath}
const fs=require('node:fs'),path=require('node:path');
const args=process.argv.slice(2),scenario=${JSON.stringify(scenario)},calls=${JSON.stringify(calls)};
fs.appendFileSync(calls,JSON.stringify(args)+String.fromCharCode(10));
const output=value=>process.stdout.write(JSON.stringify(value));
if(args.includes('--version')){process.stdout.write('vibe '+(scenario==='wrong-version'?'0.0.0':${JSON.stringify(developmentPin.version)})+String.fromCharCode(10));process.exit(0)}
if(args.includes('list')){output({count:1,skills:[{package:'org.jresearch.ai/notification-dispatcher'}]});process.exit(0)}
if(!args.includes('skill')){output({status:'installed'});process.exit(0)}
const scope=args[args.indexOf('--scope')+1],dry=args.includes('--dry-run');
if(scenario==='live-drift'&&(scope==='both'||scope==='user')){
 process.stderr.write('Refusing to overwrite modified USER SKILL.md');process.exit(7);
}
const project=scenario==='escape-project'?${JSON.stringify(join(current, 'outside-project'))}:path.join(process.cwd(),'.agents/skills/notification-dispatcher');
const user=scenario==='full-inside'?path.join(process.env.HOME,'.agents/skills/notification-dispatcher'):${JSON.stringify(liveUser)};
const scopes=scope==='both'?['project','user']:[scope];
const results=scopes.map(scope=>{const target=scope==='project'?project:user,exists=fs.existsSync(path.join(target,'scripts/dispatcher.js'));
 if(!dry)fs.cpSync(${JSON.stringify(join(exported, 'skill'))},target,{recursive:true});
 return {scope,path:target,status:exists?'unchanged':'created'};
});output({results});`, { mode: 0o700 });
    const args = ['-NoLogo', '-NoProfile', '-File', qualifier,
      '-Vibe', executable, '-ExpectedVibeSha256', digest(readFileSync(executable)),
      '-ExportArchive', exportArchive, '-ExpectedArchiveSha256', digest(readFileSync(exportArchive)),
      '-SourceRevision', sourceRevision, '-ExpectedHelperSha256', provenance.helper_sha256, '-ExpectedSessionSha256', provenance.session_sha256,
      '-ProofMode', proof, ...(preview ? ['-PreviewScope', preview] : []),
      ...(userZip ? ['-UserProjectionArchive', userZip, '-ExpectedUserProjectionSha256', digest(readFileSync(userZip))] : [])];
    const result = spawnSync('pwsh', args, { encoding: 'utf8', env: { ...process.env, TMPDIR: temp, TMP: temp, TEMP: temp } });
    assert.equal(result.error, undefined);
    const report = JSON.parse(result.stdout);
    assert.equal(readFileSync(prototype, 'utf8'), 'Owner-approved modified USER recovery prototype');
    let nativeCalls = [];
    try { nativeCalls = readFileSync(calls, 'utf8').trim().split('\n').filter(Boolean).map(x => JSON.parse(x)); }
    catch (error) { if (error.code !== 'ENOENT') throw error; }
    return { exit: result.status, report, nativeCalls,
      projections: nativeCalls.filter(x => x.includes('skill') && x.includes('install')) };
  };

  await t.test('explicit project preview succeeds without any USER request despite conflicting USER state', () => {
    const { exit, report, projections } = run('live-drift', { preview: 'project' });
    assert.equal(exit, 0); assert.equal(report.result, 'PASS');
    assert.deepEqual(projections.map(x => [x[x.indexOf('--scope') + 1], x.includes('--dry-run')]),
      [['project', true], ['project', false], ['project', false]]);
    assert.equal(report.native_preview_scope, 'project');
    assert.equal(report.native_user_preview_performed, false);
    assert.equal(report.native_windows_user_preview_performed, false);
    assert.equal(report.native_user_dry_run_path, null);
    assert.equal(report.native_user_write_performed, false);
    assert.equal(report.native_windows_user_write_performed, false);
    assert.equal(report.user_projection_provenance.source_revision, sourceRevision);
    assert.match(report.selected_skill_paths.user, /transported-user/);
    assert.match(report.limitation, /USER preview\/write not performed/);
  });
  await t.test('default split retains USER conflict refusal without a project write', () => {
    const { exit, report, projections } = run('live-drift');
    assert.equal(exit, 1); assert.match(report.error, /Refusing to overwrite modified USER/);
    assert.equal(projections.length, 1); assert.ok(projections[0].includes('both') && projections[0].includes('--dry-run'));
  });
  await t.test('default split still supports both previews with project-only writes', () => {
    const { exit, report, projections } = run('user-outside');
    assert.equal(exit, 0); assert.equal(report.native_user_preview_performed, true);
    assert.deepEqual(projections.map(x => [x[x.indexOf('--scope') + 1], x.includes('--dry-run')]),
      [['both', true], ['project', false], ['project', false]]);
  });
  await t.test('full both mode still refuses an escaping USER target before any projection', () => {
    const { exit, report, projections } = run('user-outside', { proof: 'both' });
    assert.equal(exit, 1); assert.match(report.error, /Native target is outside disposable isolation/);
    assert.equal(projections.length, 1); assert.ok(projections[0].includes('--dry-run'));
  });
  await t.test('full both mode remains available with contained native targets', () => {
    const { exit, report, projections } = run('full-inside', { proof: 'both' });
    assert.equal(exit, 0); assert.equal(report.native_user_preview_performed, true);
    assert.equal(report.native_user_write_performed, true);
    assert.deepEqual(projections.map(x => x[x.indexOf('--scope') + 1]), ['both', 'both', 'both']);
  });
  await t.test('project preview cannot enable a full USER apply without USER preview', () => {
    const { exit, report, nativeCalls } = run('full-inside', { proof: 'both', preview: 'project' });
    assert.equal(exit, 1); assert.match(report.error, /Project-only preview requires split proof/);
    assert.deepEqual(nativeCalls, []);
  });
  await t.test('project-only split requires complete matching Linux USER provenance', () => {
    for (const userZip of [null, badUserArchive]) {
      const { exit, report, nativeCalls } = run('live-drift', { preview: 'project', userZip });
      assert.equal(exit, 1); assert.match(report.error, /Split proof needs|USER projection source\/export mismatch/);
      assert.deepEqual(nativeCalls, []);
    }
  });
  await t.test('project-only split refuses an escaping project preview before writes', () => {
    const { exit, report, projections } = run('escape-project', { preview: 'project' });
    assert.equal(exit, 1); assert.match(report.error, /Project target escapes disposable isolation/);
    assert.equal(projections.length, 1); assert.ok(projections[0].includes('--dry-run'));
  });
  await t.test('a matching executable digest does not waive the actual tool version', () => {
    const { exit, report, nativeCalls, projections } = run('wrong-version', { preview: 'project' });
    assert.equal(exit, 1); assert.match(report.error, /Wrong development tool version/);
    assert.deepEqual(nativeCalls, [['--version']]);
    assert.deepEqual(projections, []);
  });
  await t.test('USER projection tool version and binary evidence must match the development pin', () => {
    for (const tool of [{ ...provenance.tool, version: '0.0.0' }, { ...provenance.tool, sha256: '0'.repeat(64) }]) {
      const userZip = userArchive('wrong-tool-' + sequence + '.zip', { ...provenance, tool });
      const { exit, report, nativeCalls } = run('live-drift', { preview: 'project', userZip });
      assert.equal(exit, 1); assert.match(report.error, /Wrong USER projection tool evidence/);
      assert.deepEqual(nativeCalls, []);
    }
  });
});
