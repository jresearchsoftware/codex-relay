#!/usr/bin/env python3
"""Check the independent Skill; optionally export exact Git bytes and probe native VibeVM."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import tomllib
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = Path("packages/notification-dispatcher")
COORDINATE = "org.jresearch.ai/notification-dispatcher"
PUBLISHER = "7c83caaf9157d4cecac145477177203871205128"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def inventory(root):
    files = {}
    for path in sorted(root.rglob("*")):
        require(not path.is_symlink(), "Symlink in Skill/package fixture")
        if path.is_file():
            files[path.relative_to(root).as_posix()] = path.read_bytes()
        else:
            require(path.is_dir(), "Non-ordinary package path")
    return files


def structural():
    root = ROOT / PACKAGE
    manifest = tomllib.loads((root / "vibe.toml").read_text())
    metadata = manifest["package"]
    require(metadata == {"group": "org.jresearch.ai", "name": "notification-dispatcher",
        "version": "2.0.0", "kind": "flow", "frozen": True, "publish": False,
        "license": "MIT", "epoch": 1,
        "description": "Independent opt-in Windows Codex notification dispatcher Skill"}, "Package identity/contract drift")
    declaration = {"name": "notification-dispatcher", "path": "skill", "agents": ["codex"],
                   "include": ["SKILL.md", "LICENSE", "agents/openai.yaml", "references/**", "scripts/dispatcher.js", "scripts/session.js"]}
    require(manifest == {"package": metadata, "skill": [declaration]}, "Expected dependency-free passive Skill manifest")
    project = tomllib.loads((ROOT / "vibe.toml").read_text())
    require("skill" not in project and COORDINATE not in project["requires"]["packages"], "Independent package must not change Relay root adoption")
    skill = inventory(root / "skill")
    require(set(skill) == {"SKILL.md", "LICENSE", "agents/openai.yaml", "references/installation.md", "scripts/dispatcher.js", "scripts/session.js"}, "Unexpected Skill public inventory")
    digest = hashlib.sha256(skill["scripts/dispatcher.js"]).hexdigest()
    session_digest = hashlib.sha256(skill["scripts/session.js"]).hexdigest()
    require(all(value.upper() in skill["SKILL.md"].decode() for value in (digest, session_digest)), "Selected Skill runtime digest is stale")
    require(b"SELECTED_SKILL_DIRECTORY" in skill["SKILL.md"]
            and b"Join-Path $HOME" not in skill["SKILL.md"], "Helper must use its selected installation")
    license_bytes = (ROOT / "LICENSE").read_bytes()
    require((root / "LICENSE").read_bytes() == skill["LICENSE"] == license_bytes, "MIT license/attribution drift")
    licenses = json.loads((root / "LICENSES.json").read_text())
    require(licenses["package"] == COORDINATE and licenses["version"] == metadata["version"]
            and licenses["license"] == metadata["license"] and licenses["included_dependencies"] == [], "License/closure metadata drift")
    binding = json.loads((root / "publisher.json").read_text())
    package, = binding["packages"]
    require(package["coordinate"] == COORDINATE and package["root"] == str(PACKAGE)
            and package["adapter"] == "tree-v1" and package["disclosure"] == "public-source"
            and package["destination"] == "https://github.com/jrs-vibevm/org.jresearch.ai.notification-dispatcher.git",
            "Independent publication mapping drift")
    require(package["files"] == sorted(["LICENSE", "LICENSES.json", "README.md", "vibe.toml",
                                        *("skill/" + name for name in skill)]), "Public export inventory drift")
    require(package["redistribution"] == {"status": "approved", "license": "MIT",
        "approval": "https://github.com/jresearchsoftware/codex-relay/issues/402"}, "Redistribution provenance drift")
    return {"package": COORDINATE, "version": metadata["version"], "protocol": 1,
            "included_dependencies": [], "helper_sha256": digest, "session_sha256": session_digest,
            "skill_sha256": hashlib.sha256(skill["SKILL.md"]).hexdigest(), "structural": "PASS"}


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args])


def archive_files(files, destination):
    require(not destination.exists(), "Archive destination must be absent")
    with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in sorted(files.items()):
            entry = zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            entry.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(entry, data)
    return hashlib.sha256(destination.read_bytes()).hexdigest()


def export(publisher, revision, destination):
    """Use the accepted Shared Publisher's existing tree-v1 exporter, never publish."""
    require(git(publisher, "rev-parse", "HEAD").decode().strip() == PUBLISHER, "Unexpected accepted publisher revision")
    path = publisher / "tooling/vibe-publisher/publisher.py"
    require(path.read_bytes() == git(publisher, "show", PUBLISHER + ":tooling/vibe-publisher/publisher.py"), "Publisher implementation drift")
    spec = importlib.util.spec_from_file_location("notification_shared_publisher", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    binding = module.binding_at(ROOT, revision, str(PACKAGE / "publisher.json"))
    package, = binding["packages"]
    files, receipt = module.snapshot(ROOT, revision, package)
    require(not destination.exists(), "Export destination must be absent")
    for name, data in files.items():
        output = destination / name
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(data)
    return files, receipt


def helper_check(directory, expected):
    files = inventory(directory)
    require(files == expected, "Selected projection differs from exported Skill")
    digest = hashlib.sha256(files["scripts/dispatcher.js"]).hexdigest().upper()
    session_digest = hashlib.sha256(files["scripts/session.js"]).hexdigest().upper()
    require(all(value in files["SKILL.md"].decode() for value in (digest, session_digest)), "Selected runtime digest mismatch")
    # Execute only selected siblings, with synthetic reads and modeled delivery.
    javascript = """const fs=require('node:fs');
const nd=(0,eval)(fs.readFileSync(process.argv[1],'utf8'))(async name=>{
 if(name!=='read_thread')throw Error('Unexpected read');
 return {thread:{id:'fixture',hostId:'local'},turns:[{id:'active',status:'inProgress',items:[]},{id:'anchor',status:'completed',items:[]}]};
});
function subscribe(nd,rows,spec){const item={id:'register',output:{text:'<codex_delegation><source_thread_id>sender</source_thread_id><input>model-verified registration</input></codex_delegation>'}};
nd.subscribe(rows,{threadId:'dispatcher',pending:[item]},item.id,'sender',spec)}
const rows=[];subscribe(nd,rows,{hostId:'local',threadId:'fixture',turnId:'anchor',mode:'turn-completed'});
(async()=>{if(await nd.run(rows,0)!=='deliver'||rows[0].event.turnId!=='anchor')throw Error('Wire compatibility');
nd.beginSend(rows,rows[0]);nd.settleSend(rows,rows[0],'unknown');
if(await nd.run(rows)!=='idle'||rows[0].state!=='paused')throw Error('Uncertain delivery');
let clock=0,waits=0;
const pending=(0,eval)(fs.readFileSync(process.argv[1],'utf8'))(async (name,args)=>name==='read_thread'&&args.threadId==='dispatcher'
 ? {thread:{id:'dispatcher',hostId:'local'},turns:[{id:'current',status:'inProgress',items:[],nextItemCursor:null}]}
 : name==='wait_threads'
 ? (waits++,{timedOut:false,wake:null})
 : {thread:{id:'fixture',hostId:'local'},turns:[{id:'anchor',status:waits>=4?'completed':'inProgress',items:[]}]},
 async ms=>{clock+=ms},()=>clock);
const watches=[];subscribe(pending,watches,{hostId:'local',threadId:'fixture',turnId:'anchor',mode:'turn-completed'});
let checkpoints=0;
const inbox={hostId:'local',threadId:'dispatcher',turnId:'current',processedIds:[]};
if(await pending.pump(watches,{inbox,checkpoint:()=>{checkpoints++}})!=='deliver')throw Error('Late completion missed');
if(waits!==4||clock!==20000||checkpoints<5)throw Error('Continuous pump/backoff missing');
pending.beginSend(watches,watches[0]);pending.settleSend(watches,watches[0],'sent');
if(pending.next(watches)!=='idle')throw Error('One-shot delivery');
let recoveryClock=0;const attempts=[];
const recovering=(0,eval)(fs.readFileSync(process.argv[1],'utf8'))(async (name,args)=>{
 if(name==='read_thread'&&args.threadId==='dispatcher')return {thread:{id:'dispatcher',hostId:'local'},turns:[{id:'current',status:'inProgress',items:[],nextItemCursor:null}]};
 if(name==='wait_threads'){attempts.push(recoveryClock);throw Object.assign(Error('Codex app tool request failed'),{code:-32000})}
 return {thread:{id:'fixture',hostId:'local'},turns:[...(recoveryClock>=25000?[{id:'result',status:'completed',items:[{type:'agentMessage',phase:'final_answer',text:'Done\\r\\nALPHA\\r\\nBETA'}]}]:[]),{id:'active',status:recoveryClock>=25000?'completed':'inProgress',items:[]},{id:'anchor',status:'completed',items:[]}]};
},async ms=>{recoveryClock+=ms},()=>recoveryClock);
const retained=[];subscribe(recovering,retained,{hostId:'local',threadId:'fixture',turnId:'anchor',mode:'marker',markers:['BETA','ALPHA']});
if(await recovering.pump(retained,{inbox:{hostId:'local',threadId:'dispatcher',turnId:'current',processedIds:[]}})!=='deliver')throw Error('Transient wait recovery missing');
if(JSON.stringify(attempts)!=='[0,5000,15000]'||retained[0].event.marker!=='ALPHA'||retained[0].event.turnId!=='result'||retained[0].event.registrationTurn!=='anchor')throw Error('Recovery identity/backoff mismatch');
const helperFactory=(0,eval)(fs.readFileSync(process.argv[1],'utf8'));
const sessionFactory=(0,eval)(fs.readFileSync(process.argv[2],'utf8'));
const cache=new Map(),load=key=>structuredClone(cache.get(key)),store=(key,value)=>cache.set(key,structuredClone(value));
const items=[{type:'functionCallOutput',id:'registration',namespace:'codex_app',name:'send_message_to_thread',output:{truncated:false,text:'<codex_delegation><source_thread_id>sender</source_thread_id><input>model-verified registration</input></codex_delegation>'}}];
const read=async(name,args)=>{if(name!=='read_thread')throw Error('Unexpected session read');return args.threadId==='dispatcher'
 ? {thread:{id:'dispatcher',hostId:'local'},turns:[{id:'current',status:'inProgress',items,nextItemCursor:null}]}
 : {thread:{id:'fixture',hostId:'local'},turns:[{id:'anchor',status:'completed',items:[]}]}};
const open=()=>sessionFactory(helperFactory,read,load,store);
let session=open();session.bind({hostId:'local',threadId:'dispatcher',turnId:'current',processedIds:[]});await session.inbox();
session.subscribe('registration','sender',{hostId:'local',threadId:'fixture',turnId:'anchor',mode:'turn-completed'});
if((await session.observe()).reason!=='deliver')throw Error('Selected facade observation');
const selection={kind:'event',key:session.deliveries()[0].key};let sends=0;
session=open();await session.deliver(selection,async args=>{sends++;if(load('nd.state').rows[0].state!=='sending'||args.threadId!=='sender')throw Error('Unbound delivery');return 'Fixture confirmation'});
session=open();session.settle(selection,'unknown');
if(load('nd.state').rows[0].reason!=='delivery-unknown')throw Error('Unknown facade outcome');
try {await open().deliver(selection,async()=>{sends++});throw Error('Facade replay accepted')}catch(error){if(!/not ready/.test(error.message))throw error}
open().settle(selection,'sent');if(sends!==1||(await open().observe()).reason!=='idle')throw Error('Facade settlement/replay');
process.stdout.write('SELECTED_HELPER_OK\\n');})().catch(e=>{console.error(e.message);process.exit(1)});"""
    result = subprocess.run(["node", "-e", javascript, str(directory / "scripts/dispatcher.js"), str(directory / "scripts/session.js")],
                            capture_output=True, text=True, check=True)
    require(result.stdout == "SELECTED_HELPER_OK\n", "Selected helper probe failed")


def native(vibe, publisher, revision, export_to=None, archive_to=None, user_archive_to=None):
    pin = json.loads((ROOT / "toolchain/vibevm-development.json").read_text())
    tool_sha256 = hashlib.sha256(vibe.read_bytes()).hexdigest()
    require(tool_sha256 == pin["linux_x86_64_musl_binary"]["sha256"], "Development VibeVM pin mismatch")
    with tempfile.TemporaryDirectory(prefix="relay-notification-") as temporary:
        root = Path(temporary)
        home, settings, consumer = (root / name for name in ("home", "settings", "consumer"))
        for directory in (home, settings, consumer): directory.mkdir()
        env = {"PATH": os.environ["PATH"], "HOME": str(home), "USERPROFILE": str(home),
               "VIBE_SETTINGS": str(settings), "VIBEVM_USER_CONFIG": str(settings / "settings.toml"),
               "XDG_CONFIG_HOME": str(home / ".config"), "XDG_CACHE_HOME": str(home / ".cache"),
               "VIBE_NO_DEFAULT_REGISTRY": "1", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
        calls = []
        def run(directory, *args, fail=False):
            result = subprocess.run([str(vibe), "--offline", "--json", *args], cwd=directory,
                                    env=env, text=True, capture_output=True, timeout=60)
            calls.append({"args": list(args), "exit": result.returncode})
            require((result.returncode != 0) if fail else result.returncode == 0,
                    "Native command failed: " + " ".join(args) + "\n" + result.stderr + result.stdout)
            return result
        tool_version = subprocess.check_output([str(vibe), "--version"], env=env, text=True).strip()
        require(tool_version == "vibe " + pin["version"], "Tool version mismatch")
        registry = root / "registry"
        destination = registry / "org.jresearch.ai/notification-dispatcher/v2.0.0"
        files, receipt = export(publisher, revision, destination)
        require(all((ROOT / PACKAGE / name).read_bytes() == data for name, data in files.items()
                    if name != "DISTRIBUTION.json"), "Committed export differs from working candidate")
        if export_to:
            require(not export_to.exists(), "Retained export destination must be absent")
            shutil.copytree(destination, export_to)
        archive_hash = None
        if archive_to:
            archive_hash = archive_files(files, archive_to)
        expected = {name.removeprefix("skill/"): data for name, data in files.items() if name.startswith("skill/")}
        manifest = ('[project]\nname="notification-fixture"\nversion="0.0.0"\n'
                    '[requires.packages]\n"' + COORDINATE + '"="=2.0.0"\n'
                    '[[registry]]\nname="reviewed-fixture"\nurl=' + json.dumps(registry.as_uri()) + '\nauth="none"\n')
        (consumer / "vibe.toml").write_text(manifest)
        run(consumer, "install", "--no-default-registry", "--assume-yes")
        selected, = tomllib.loads((consumer / "vibe.lock").read_text())["package"]
        require(selected["name"] == "notification-dispatcher" and selected["version"] == "2.0.0"
                and selected["content_hash"].startswith("sha256:"), "Unqualified native selected package")
        listed = json.loads(run(consumer, "skill", "list").stdout)
        require(listed["count"] == 1 and listed["skills"][0]["package"] == COORDINATE, "Wrong native Skill provider")
        args = ("skill", "install", "--skill", "notification-dispatcher", "--agent", "codex", "--scope")
        project = consumer / ".agents/skills/notification-dispatcher"
        user = home / ".agents/skills/notification-dispatcher"
        run(consumer, *args, "project", "--yes"); helper_check(project, expected)
        created_user = json.loads(run(consumer, *args, "user", "--yes").stdout)
        helper_check(user, expected)
        require(any(row["scope"] == "user" and row["status"] == "created"
                    and Path(row["path"]) == user for row in created_user["results"]), "Native user creation not observed")
        repeat = json.loads(run(consumer, *args, "both", "--yes").stdout)
        require(all(row["status"] == "unchanged" for row in repeat["results"]), "Repeat projection changed bytes")
        require(any(row["scope"] == "user" and Path(row["path"]) == user for row in repeat["results"]), "Native user repeat not observed")
        # Transport the actual verified USER projection as data, not a second installer.
        user_files = inventory(user)
        user_provenance = {"schema": 1, "kind": "native-user-projection-copy", "package": COORDINATE,
            "version": "2.0.0", "source_revision": revision, "scope": "user", "repeat_status": "unchanged",
            "export_payload_sha256": receipt["payload_sha256"], "native_content_hash": selected["content_hash"],
            "helper_sha256": hashlib.sha256(user_files["scripts/dispatcher.js"]).hexdigest(),
            "session_sha256": hashlib.sha256(user_files["scripts/session.js"]).hexdigest(),
            "skill_sha256": hashlib.sha256(user_files["SKILL.md"]).hexdigest(),
            "tool": {"version": pin["version"], "sha256": pin["linux_x86_64_musl_binary"]["sha256"],
                     "platform": "linux-x86_64-musl"},
            "sha256": {name: hashlib.sha256(data).hexdigest() for name, data in sorted(user_files.items())}}
        user_provenance_bytes = (json.dumps(user_provenance, indent=2, sort_keys=True) + "\n").encode()
        user_archive_hash = None
        if user_archive_to:
            user_archive_hash = archive_files({"PROJECTION.json": user_provenance_bytes,
                **{"skill/" + name: data for name, data in user_files.items()}}, user_archive_to)
        activation = (consumer / ".vibe/package-skills.toml").read_bytes()
        saved = root / "rollback"
        shutil.copytree(consumer, saved)
        # A synthetic future patch exercises native update; it is never a release.
        newer = destination.with_name("v2.0.1")
        shutil.copytree(destination, newer)
        (newer / "DISTRIBUTION.json").unlink()
        for name in ("vibe.toml", "README.md", "skill/SKILL.md", "LICENSES.json"):
            path = newer / name; path.write_text(path.read_text().replace("2.0.0", "2.0.1"))
        extra = "scripts/qualification-extra.js"
        extra_bytes = b"// Synthetic projection-inventory fixture; never executed.\n"
        (newer / "skill" / extra).write_bytes(extra_bytes)
        manifest_path = newer / "vibe.toml"
        manifest_path.write_text(manifest_path.read_text().replace('"scripts/session.js"]', '"scripts/session.js", "' + extra + '"]'))
        (consumer / "vibe.toml").write_text(manifest.replace("=2.0.0", "=2.0.1"))
        run(consumer, "update", COORDINATE, "--assume-yes")
        require(tomllib.loads((consumer / "vibe.lock").read_text())["package"][0]["version"] == "2.0.1", "Native update selected wrong version")
        run(consumer, *args, "both", "--yes")
        changed = dict(expected); changed["SKILL.md"] = changed["SKILL.md"].replace(b"2.0.0", b"2.0.1"); changed[extra] = extra_bytes
        helper_check(project, changed); helper_check(user, changed)
        # Restore accepted consumer state, not the current projections; native projection rolls those back.
        for name in ("vibe.toml", "vibe.lock"):
            shutil.copyfile(saved / name, consumer / name)
        shutil.copytree(saved / "vibevm", consumer / "vibevm", dirs_exist_ok=True)
        run(consumer, *args, "both", "--yes")
        helper_check(project, expected); helper_check(user, expected)
        require((consumer / ".vibe/package-skills.toml").read_bytes() == activation, "Rollback did not restore native activation")
        # Coexistence and no-fallback: personal drift cannot select another helper.
        (user / "scripts/dispatcher.js").write_text("throw Error('unselected decoy')")
        helper_check(project, expected)
        try: helper_check(user, expected)
        except ValueError: pass
        else: raise ValueError("Corrupt selected helper was accepted")
        (user / "scripts/dispatcher.js").write_bytes(expected["scripts/dispatcher.js"])
        run(consumer, "skill", "uninstall", "--skill", "notification-dispatcher", "--agent", "codex", "--scope", "both", "--yes")
        require(not project.exists() and not user.exists(), "Owned uninstall left projection")
        # Explicit package-path projection preserves the Relay root graph and roles.
        development = root / "development"; development.mkdir()
        (development / "vibe.toml").write_bytes((ROOT / "vibe.toml").read_bytes())
        shutil.copytree(destination, development / PACKAGE)
        run(development, *args, "project", "--path", str(PACKAGE), "--yes")
        helper_check(development / PACKAGE / ".agents/skills/notification-dispatcher", expected)
        require(not (development / ".agents/skills/codex-relay").exists(), "Opt-in touched another Skill")
        require(not (development / "vibe.lock").exists() and not (development / "AGENTS.md").exists(), "Opt-in introduced policy resolution")
        return {"native": "PASS", "source_revision": revision, "publisher_revision": PUBLISHER,
                "tool_version": tool_version, "tool_sha256": tool_sha256,
                "export_payload_sha256": receipt["payload_sha256"], "native_content_hash": selected["content_hash"],
                "archive_sha256": archive_hash,
                "user_projection_archive_sha256": user_archive_hash,
                "user_projection_provenance_sha256": hashlib.sha256(user_provenance_bytes).hexdigest(),
                "project_destination": ".agents/skills/notification-dispatcher",
                "user_destination": "~/.agents/skills/notification-dispatcher", "calls": calls,
                "limitations": ["Synthetic future patch only; no release or live adoption.",
                    "Desktop discovery, selected Windows PowerShell load and native callback require separate exact-candidate evidence."]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vibe", type=Path)
    parser.add_argument("--publisher", type=Path)
    parser.add_argument("--revision", default="HEAD")
    parser.add_argument("--export-to", type=Path)
    parser.add_argument("--archive-to", type=Path)
    parser.add_argument("--user-projection-archive-to", type=Path)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    facts = structural()
    require(bool(args.vibe) == bool(args.publisher), "Native qualification needs both --vibe and --publisher")
    if args.vibe:
        revision = git(ROOT, "rev-parse", args.revision + "^{commit}").decode().strip()
        facts.update(native(args.vibe.resolve(), args.publisher.resolve(), revision, args.export_to,
                            args.archive_to, args.user_projection_archive_to))
    output = json.dumps(facts, indent=2, sort_keys=True) + "\n"
    if args.report: args.report.write_text(output)
    print(output, end="")


if __name__ == "__main__":
    main()
