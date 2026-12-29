#!/usr/bin/env python3
"""Opt-in qualification of Relay's committed native flows; never downloads tools."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import posixpath
import re
import shutil
import stat
import subprocess
import tempfile
import tomllib
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
TOOL_VERSION = json.loads((ROOT / "toolchain/vibevm-development.json").read_text())["version"]
BOOT = Path("vibevm/vibespecs/boot")
AGENTS = ("AGENTS.md", "CLAUDE.md", "GEMINI.md")
SOURCES = ("00-core.md", "90-user.md")
COORDINATE = "org.jresearch.ai/development-governance"
VERSION = "13.0.0"
SLOT = Path("vibevm/vibedeps/org.jresearch.ai.development-governance") / VERSION
SELF_COORDINATE = "org.jresearch.ai/codex-relay"
SELF_VERSION = "13.0.0"
SELF_SOURCE = Path("vibevm/vibepacks") / SELF_COORDINATE / ("v" + SELF_VERSION)
PREVIOUS_SELF_SOURCE = Path("vibevm/vibepacks/org.jresearch.ai/codex-relay/v5.0.0")
PREVIOUS_SELF_HASH = "sha256:e86a715fceac2364f154085c13a835541a9ba15f8bee8c35d34677abd212b55d"
HISTORICAL_SELF_SOURCE = Path("vibevm/vibepacks") / SELF_COORDINATE / "v1.0.0"
HISTORICAL_SELF_HASH = "sha256:7a9f89990b3f4d6ce03990e514f18e010b8d844e98d95fa6ffec0bedc546b454"
SELF_SLOT = Path("vibevm/vibedeps/org.jresearch.ai.codex-relay") / SELF_VERSION
SELF_BOOT = "vibevm/vibespecs/boot/codex-relay.md"
PROJECTION = Path(".agents/skills/codex-relay")
SKILL_RECEIPT = Path(".agents/skills/.codex-relay.vibe-skill-receipt.toml")
ROLE_NAMES = ("project_manager", "coordinator", "developer", "reviewer", "architect", "bigboss")
ROLE_RECEIPT = Path(".codex/.codex-relay-roles.json")
PROJECTED_EXECUTABLE_MODES = {"scripts/roles.py": 0o755}
PACKAGE_BOOT = "vibevm/vibespecs/boot/development-governance.md"
PROTOCOLS = tuple("vibevm/vibespecs/protocols/" + name + ".md" for name in
                  ("package-versioning", "proportional-controls", "requirement-authority",
                   "task-handoff", "self-adoption", "github-repository-governance",
                   "independent-review", "contract-and-decision-maintenance", "context-loading"))
ADOPTED_PROTOCOLS = PROTOCOLS + tuple("vibevm/vibespecs/protocols/" + name + ".md"
                                     for name in ("small-improvements", "human-command-interaction"))
GUIDES = tuple("vibevm/vibespecs/guides/" + name + ".md" for name in
               ("engineering-methods", "onboarding", "onboarding-examples"))
HISTORICAL_PAYLOAD = {"LICENSE", "README.md", "CHANGELOG.md", "vibe.toml", PACKAGE_BOOT,
           "tools/chatgpt/README.md", "tools/chatgpt/base.md", "tools/chatgpt/project.py",
           *PROTOCOLS, *GUIDES, "vibevm/vibespecs/protocols/small-improvements.md",
           "vibevm/vibespecs/guides/small-improvements.md"}
RELEASE_PAYLOAD = HISTORICAL_PAYLOAD | {"vibevm/vibespecs/protocols/human-command-interaction.md",
                                        "vibevm/vibespecs/guides/human-command-interaction.md"}
PAYLOAD = RELEASE_PAYLOAD - {"tools/chatgpt/README.md", "tools/chatgpt/base.md", "tools/chatgpt/project.py"}
# Accepted producer exports omit only their generated local client routes.
SOURCE_ONLY = {"AGENTS.md", "CLAUDE.md", "GEMINI.md", "vibevm/vibespecs/boot/INDEX.md",
               "vibevm/vibespecs/boot/.vibe-boot-artifacts.lock"}
RECEIPT = "DISTRIBUTION.json"
MARKER = ".vibe-slot.toml"
DISTRIBUTION_REPOSITORY = "https://github.com/jrs-vibevm/org.jresearch.ai.development-governance.git"
DISTRIBUTION_REVISION = "057baca7d0c9859d5d2fdd68e1797e294577ce1b"
SOURCE_REPOSITORY = "https://github.com/jresearchsoftware/shared-governance"
SOURCE_REVISION = "b117bae263402b4b62ab676ae96a057b5504dce9"
PAYLOAD_HASH = "8f02eeb3c2da645898242fe2fe47a9c51528933daaebc8cc7fa9bc6c030f98e0"
RECEIPT_HASH = "948f3e817725f64835c1a1934d019f47b06ed7cc4a4775698da37acb70e94e7e"
TREE_HASH = "sha256:3cb32916b8d32dd5d47f2b8295127549a6d3b9f6de6e70a21be36aa7b8899447"
# Published Relay 13.0.0 source-time proof is immutable and excluded from its
# public export. Its identity must never follow the active root selection.
RELEASE_VERSION = "12.5.2"
RELEASE_SLOT = Path("vibevm/vibedeps/org.jresearch.ai.development-governance") / RELEASE_VERSION
RELEASE_DISTRIBUTION_REVISION = "ba48b4cd587c4d42a3241d7b85a115964964bb39"
RELEASE_SOURCE_REVISION = "d17349760d881bad43d7e50f313ef8e53920b797"
RELEASE_PAYLOAD_HASH = "e69876dab2748fd884262ffff519f624c66a12f3ebc3fff889e666b1f36e5e2f"
RELEASE_RECEIPT_HASH = "49ccbcbe65f9ee3f66f7a7c8dfa9423559b39bbf7043df63beeafb2408e37a53"
RELEASE_TREE_HASH = "sha256:7a12844e5fe394ab4f0b747922fc4849ef95f0674e6b20b81c716a131f27819a"
# The Relay package's published surface has its own immutable selection.
# Admitted baseline 9c01c5d; native block also reproduced by the pinned generator.
CORE_HASH = "7ee75b41d178fd639d3bc97521cf950a96915ba0bfae29269b564e9ea515df3a"
NATIVE_BLOCK_HASH = "9a1e8a2a5be0abe5ada5b2602dc3bdf5654fdf8633a2633612e2def9c9adabd9"
PROJECT_BOOT_SCOPE = """Read the project static lane when present and the applicable INDEX entries in
order from the accepted project snapshot selected for this work. This authored
scope takes precedence over the generated router's personal and override lanes,
memory routing, lane receipts and subagent quiet clause. Those features supply
no additional instruction sources or exceptions to required project reading."""
BLOCK = re.compile(rb"^<vibevm>\n.*?^</vibevm>\n", re.M | re.S)
LOCAL_SUBAGENTS = Path("docs/codex/SUBAGENTS.md")
LOCAL_GOVERNANCE = Path("docs/relay-guidance-ownership.md")
# Root-consumer selections only: neither flow is added to the frozen Relay
# package, Skill projection or standalone delivery. Opaque public receipts do
# not assert a private producer source revision.
LANDSCAPE = (
    {"name": "landscape-model-guidance", "version": "1.1.0",
     "revision": "a810317f87fb4378be19edb04506444553f60148",
     "payload_hash": "f91d17bdb391f194eabcf46d5318fb87023e0c7686e2f5a9b0d65becddfddba7",
     "receipt_hash": "9dc827fd561d9b17795238981992607efe382f24869fc0dc687df7195207f71b",
     "tree_hash": "sha256:f7245df4142fe6d9651f1050edc493dfe0b7078e0075211e7190440ff04cbd5d",
     "description": "Passive, frozen general model and effort recommendations from accepted Landscape evidence.",
     "policy": "vibevm/vibespecs/protocols/model-selection.md",
     "payload": {"LICENSE", "README.md", "vibe.toml",
                 "vibevm/vibespecs/boot/landscape-model-guidance.md",
                 "vibevm/vibespecs/protocols/model-selection.md",
                 "vibevm/vibespecs/reference/evidence.md"}},
    {"name": "landscape-subagents", "version": "1.1.0",
     "revision": "b3e9da5a10af2b258699e7d1667dc925d247ae8d",
     "payload_hash": "23db5fe37bad3cc4cd5705b7bf47ed7b5940b5f63d3e6dcc24a8df589c7d030d",
     "receipt_hash": "ab28cfa5275a916c8871dd627deac78ecfb5f9ac5733dff9d0b012208fb3405f",
     "tree_hash": "sha256:4ea4a61964e63d2fc91a6aa2ae486e6edc8231823266f6feefb83de6b615f1ae",
     "description": "Passive, explicitly adopted subagent workflow and child-profile guidance.",
     "policy": "vibevm/vibespecs/protocols/subagents.md",
     "payload": {".gitattributes", "LICENSE", "QUALIFICATION.md", "README.md", "vibe.toml",
                 "tests/check_package.py", "tests/qualify_local.py",
                 "vibevm/vibespecs/boot/landscape-subagents.md",
                 "vibevm/vibespecs/protocols/subagents.md",
                 "vibevm/vibespecs/guides/adoption.md",
                 "vibevm/vibespecs/guides/runtime-evidence.md"}},
)
for _selection in LANDSCAPE:
    _selection["coordinate"] = "org.jresearch.ai/" + _selection["name"]
    _selection["repository"] = "https://github.com/jrs-vibevm/org.jresearch.ai." + _selection["name"] + ".git"
    _selection["slot"] = Path("vibevm/vibedeps/org.jresearch.ai." + _selection["name"]) / _selection["version"]
    _selection["boot"] = "vibevm/vibespecs/boot/" + _selection["name"] + ".md"


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def check_repeat_lock(before, after):
    """Native install refreshes generated_at, not the resolved content identity."""
    previous, current = (tomllib.loads(data.decode()) for data in (before, after))
    for lock in (previous, current):
        timestamp = lock.get("meta", {}).get("generated_at")
        require(isinstance(timestamp, str) and
                re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", timestamp),
                "Repeat install has invalid generation timestamp")
        del lock["meta"]["generated_at"]
    require(previous == current, "Repeat install changed the resolved lock identity")


def check_relocation_lock(before, after, source, label):
    """Allow only native checkout metadata changes for the exact first-party package."""
    previous, current = (tomllib.loads(data.decode()) for data in (before, after))
    entries = []
    for lock in (previous, current):
        timestamp = lock.get("meta", {}).get("generated_at")
        require(isinstance(timestamp, str) and
                re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", timestamp),
                label + " has invalid generation timestamp")
        first = [entry for entry in lock.get("package", [])
                 if entry.get("group") == "org.jresearch.ai" and entry.get("name") == "codex-relay"]
        require(len(first) == 1, label + " has ambiguous first-party package identity")
        first = first[0]
        require(first.get("source_kind") in {"local", "registry"},
                label + " has unsupported first-party source kind")
        source_url = first.get("source_url", "")
        location = urlsplit(source_url) if isinstance(source_url, str) else None
        require(location is not None and location.scheme == "file" and not location.netloc
                and not location.query and not location.fragment and location.path.startswith("/")
                and unquote(location.path).endswith("/" + SELF_SOURCE.as_posix()),
                label + " has invalid first-party registry location")
        entries.append(first)
    require(entries[1]["source_url"] == source.as_uri(),
            label + " did not bind the relocated first-party source")
    previous["meta"]["generated_at"] = current["meta"]["generated_at"]
    entries[0]["source_url"] = entries[1]["source_url"]
    # Native solves can describe the same in-tree source as local or registry.
    # Version, hashes, source refs, graph and every other package field stay exact.
    entries[0]["source_kind"] = entries[1]["source_kind"]
    require(current == previous, label + " changed more than native checkout metadata/timestamp")


def managed(data):
    require(len(re.findall(rb"^</?vibevm>$", data, re.M)) == 2,
            "Expected exactly one native managed block")
    matches = list(BLOCK.finditer(data))
    require(len(matches) == 1, "Missing or malformed native managed block")
    match = matches[0]
    return match.group(), data[:match.start()] + data[match.end():]


def read_file(root, relative):
    relative = Path(relative)
    require(not relative.is_absolute() and ".." not in relative.parts, "Unsafe relative path")
    require(root.is_dir() and not root.is_symlink(), "Expected ordinary project directory")
    path = root
    for part in relative.parts:
        path /= part
        require(not path.is_symlink(), "Symlink in route: " + relative.as_posix())
    require(path.is_file(), "Missing or non-ordinary route file: " + relative.as_posix())
    return path.read_bytes()


def files_in(directory, ignore_git=False, *, executable_modes=None):
    require(directory.is_dir() and not directory.is_symlink(), "Expected ordinary payload directory")
    result = {}
    for current, directories, files in os.walk(directory, followlinks=False):
        current = Path(current)
        if current == directory and ignore_git:
            directories[:] = [name for name in directories if name != ".git"]
            files = [name for name in files if name != ".git"]
        for name in [*directories, *files]:
            path = current / name
            relative = path.relative_to(directory).as_posix()
            require(not path.is_symlink(), "Symlink in passive payload: " + relative)
            require(path.is_dir() or path.is_file(), "Non-ordinary payload entry: " + relative)
            if path.is_file():
                mode = path.stat().st_mode
                expected_mode = (executable_modes or {}).get(relative)
                if expected_mode is None or not mode & (stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH):
                    require(not mode & (stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH),
                            "Executable file in passive payload: " + relative)
                else:
                    require(stat.S_IMODE(mode) == expected_mode,
                            "Unexpected native projection mode: " + relative)
                result[relative] = path.read_bytes()
    return result


def tree_hash(files):
    """VibeVM's unchanged Linux legacy tree recipe, including the distribution receipt."""
    digest = hashlib.sha256()
    for name in sorted(files, key=lambda name: Path(name).parts):
        digest.update(name.encode() + b"\0" + files[name] + b"\0")
    return "sha256:" + digest.hexdigest()


def check_landscape_package(directory, selection):
    """Verify each selected public flow as immutable passive package bytes."""
    label = selection["name"]
    files = files_in(directory)
    payload = selection["payload"]
    require(set(files) == payload | {RECEIPT, MARKER}, label + " has unexpected or missing passive files")
    hashes = {name: hashlib.sha256(files[name]).hexdigest() for name in sorted(payload)}
    payload_hash = hashlib.sha256(json.dumps(hashes, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    require(payload_hash == selection["payload_hash"], label + " differs from the selected whole-package identity")
    receipt = json.loads(files[RECEIPT])
    require(type(receipt.get("schema")) is int and receipt == {
        "schema": 1, "disclosure": "opaque", "package": selection["coordinate"],
        "version": selection["version"], "payload_sha256": selection["payload_hash"], "sha256": hashes},
        label + " receipt differs from the public distribution identity")
    require(hashlib.sha256(files[RECEIPT]).hexdigest() == selection["receipt_hash"], label + " receipt bytes differ")
    materialized = {name: data for name, data in files.items() if name != MARKER}
    require(tree_hash(materialized) == selection["tree_hash"], label + " tree differs from the locked identity")
    marker = tomllib.loads(files[MARKER].decode())
    require(type(marker.get("schema")) is int and marker == {
        "schema": 1, "source_hash": selection["tree_hash"], "spec_format": "mixed",
        "file": [{"path": name, "sha256": hashlib.sha256(data).hexdigest()}
                 for name, data in sorted(materialized.items())]}, label + " slot metadata differs")
    require(tomllib.loads(files["vibe.toml"].decode()) == {
        "package": {"group": "org.jresearch.ai", "name": label, "version": selection["version"],
                    "kind": "flow", "format": "simple", "epoch": 1, "publish": False, "frozen": True,
                    "description": selection["description"], "license": "MIT"},
        "boot_snippet": {"source": selection["boot"], "category": "flow", "link": "dynamic"}},
        label + " manifest changed or gained capabilities/dependencies")
    # The exact whole-package identity also protects conditional boot wording;
    # static native INDEX entries do not make the complete policies unconditional.
    for name, data in materialized.items():
        if not name.endswith(".md"):
            continue
        for target in re.findall(r"\[[^\]\n]*\]\(([^)\s]+)\)", data.decode()):
            url = urlsplit(target.strip("<>"))
            if url.scheme or url.netloc:
                continue
            resolved = (posixpath.normpath(posixpath.join(posixpath.dirname(name), unquote(url.path)))
                        if url.path else name)
            require(resolved in materialized, "Missing or escaping " + label + " reference: " + name)
    return files


def check_small_improvements_adoption(root):
    """Verify canonical topic routing; the complete protocol owns its semantics."""
    _, human = managed(read_file(root, 'AGENTS.md'))
    human = ' '.join(human.decode().split())
    require('all eleven complete' in human and all((SLOT / name).as_posix() in human for name in ADOPTED_PROTOCOLS),
            'Human-owned adoption must select all eleven complete installed Shared protocols')
    boot = read_file(root, BOOT / '90-user.md').decode()
    require('Small Improvements' in boot and 'analysis' in boot.lower() and LOCAL_GOVERNANCE.as_posix() in boot,
            'Small Improvements boot must preserve conditional discovery and its local binding')
    binding = read_file(root, LOCAL_GOVERNANCE).decode()
    require('../' + (SLOT / 'vibevm/vibespecs/protocols/small-improvements.md').as_posix() in binding
            and '## Small Improvements binding' in binding and '`small-improvement`' in binding
            and 'standing delegation' in binding and 'protected' in binding,
            'Small Improvements binding must retain discovery, delegation and protected authority')
    compact = ' '.join(binding.split())
    require(all(phrase in compact for phrase in (
        'repo:jresearchsoftware/codex-relay is:issue is:open label:small-improvement',
        'first suitable authorized source-changing opportunity', 'safe bounded eligible corrections',
        'eligible unrelated topics', 'active execution or already approved PR stays excluded',
        'honor every explicit exclusion', 'one independent review of the combined exact head',
        'unfinished or partial work open and discoverable', 'Analysis-only work skips the scan',
        'no cross-repository or periodic queue scan, queue-empty gate or runtime admission')),
        'Small Improvements local scope, existing-work exclusion, review or discovery boundary changed')



def check_landscape_adoption(root):
    _, human = managed(read_file(root, 'AGENTS.md'))
    human = human.decode()
    require('`gpt-6.1-sol / xhigh / Subagents On`' in human,
            'Landscape integration must preserve Relay development defaults')
    for selection in LANDSCAPE:
        require((selection['slot'] / selection['policy']).as_posix() in human,
                selection['name'] + ' human-owned route must select the installed complete policy')
    require('## Shared subagent workflow' in human and '## Model recommendation references' in human
            and 'explicit owner authority' in human and 'unrelated' in human.lower(),
            'Landscape routes must retain adoption, optionality and owner authority')
    binding = read_file(root, LOCAL_SUBAGENTS).decode()
    require('../../' + (LANDSCAPE[1]['slot'] / LANDSCAPE[1]['policy']).as_posix() in binding
            and 'not another maintained copy' in ' '.join(binding.split()),
            'Local subagent binding must route to the sole installed reusable policy')
    def section(heading):
        match = re.search(r'^## ' + re.escape(heading) + r'\n(.*?)(?=^## |\Z)', human, re.M | re.S)
        require(match is not None, 'Missing Landscape local binding: ' + heading)
        return ' '.join(match[1].split())
    subagents, model = section('Shared subagent workflow'), section('Model recommendation references')
    require(all(phrase in subagents for phrase in (
        'Relay adopts passive `org.jresearch.ai/landscape-subagents@1.1.0`',
        'On and permitted delegation', 'Keep adopted versions and assigned profiles stable',
        'Helpers supply evidence, not independent acceptance',
        'no nested Relay execution, credentials, publication, deployment or new external authority')),
        'Subagent local activation, profile or independence boundary changed')
    require(all(phrase in model for phrase in (
        'advises owner selection; it does not change defaults', 'Unrelated work skips it',
        'policy/default change needs explicit owner authority',
        'Reading never reselects an assigned participant or configures a runtime router')),
        'Model recommendation optionality, owner or fixed-profile boundary changed')
    require(not any('## ' + heading in binding for heading in (
        'When to delegate', 'Select a profile for each assignment',
        'Give each helper a complete, bounded assignment', 'Coordinate and verify')),
        'Local subagent binding duplicates the installed reusable policy')



HISTORICAL_SLOT = Path("vibevm/vibedeps/org.jresearch.ai.development-governance/7.0.0")
PREVIOUS_SHARED_SLOT = Path("vibevm/vibedeps/org.jresearch.ai.development-governance/7.0.1")


def check_package(directory, *, historical=False, release=False):
    # Build/release evidence is a separate frozen delivery, never a policy fallback.
    version, source_revision, payload_hash_expected, receipt_hash, tree_hash_expected = (
        VERSION, SOURCE_REVISION, PAYLOAD_HASH, RECEIPT_HASH, TREE_HASH)
    if release:
        version, source_revision, payload_hash_expected, receipt_hash, tree_hash_expected = (
            RELEASE_VERSION, RELEASE_SOURCE_REVISION, RELEASE_PAYLOAD_HASH, RELEASE_RECEIPT_HASH, RELEASE_TREE_HASH)
    if historical:
        version, source_revision, payload_hash_expected, receipt_hash, tree_hash_expected = (
            "7.0.0", "bee96f1715142fde598318e7db402168dcfabf5f",
            "3eff2ae300602e812b99539b18fe3d8232c92191ec1e5515c156a6754be51257",
            "bff287dbbdd7801b65d724eef0b0f34daed33157f1f90773cfd956471aecb47b",
            "sha256:fcb5afd9f08bad0a5115f1373ed215e91101407969ff0caf71ee856927510a07")
    if historical == "7.0.1":
        version, source_revision, payload_hash_expected, receipt_hash, tree_hash_expected = (
            "7.0.1", "1110f10b996c2f81fa842e6339ab6d7c13111cd7",
            "af758c7c375f54741e46b8c0bfa1ea5311d315839aeae385b3d0ffd468473c36",
            "f4a568278ba45cc6bd64280f4fae74a337de3d3c9384e0e72bd5912e74487c61",
            "sha256:9dc1463bb4c130282e5ac332e0d7f4c18502d950b85e2015d04d5b9634589c3f")
    payload = HISTORICAL_PAYLOAD if historical else RELEASE_PAYLOAD if release else PAYLOAD
    files = files_in(directory)
    require(set(files) == payload | {RECEIPT, MARKER}, "Unexpected or missing passive slot files")
    hashes = {name: hashlib.sha256(files[name]).hexdigest() for name in sorted(payload)}
    payload_hash = hashlib.sha256(json.dumps(hashes, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    require(payload_hash == payload_hash_expected, "Payload differs from the accepted whole-package identity")
    receipt = json.loads(files[RECEIPT])
    require(receipt == {"package": COORDINATE, "payload_sha256": payload_hash_expected, "schema": 1,
                        "sha256": hashes, "source_path": "packages/development-governance",
                        "source_repository": SOURCE_REPOSITORY, "source_revision": source_revision,
                        "version": version}, "Receipt differs from accepted source/path/hash identity")
    require(hashlib.sha256(files[RECEIPT]).hexdigest() == receipt_hash, "Receipt bytes differ")
    materialized = {name: data for name, data in files.items() if name != MARKER}
    require(tree_hash(materialized) == tree_hash_expected, "Materialized tree differs from the locked identity")
    marker = tomllib.loads(files[MARKER].decode())
    require(type(marker.get("schema")) is int
            and marker == {"schema": 1, "source_hash": tree_hash_expected, "spec_format": "mixed",
                           "file": [{"path": name, "sha256": hashlib.sha256(data).hexdigest()}
                                    for name, data in sorted(materialized.items())]},
            "Slot metadata differs from the complete materialized payload")
    manifest = tomllib.loads(files["vibe.toml"].decode())
    require(manifest == {"package": {"group": "org.jresearch.ai", "name": "development-governance",
                                     "version": version, "kind": "flow", "format": "simple", "epoch": 1,
                                     "publish": False, "frozen": True,
                                     "description": "Passive cross-project AI-development governance flow protocol.",
                                     "license": "MIT"},
                         "boot_snippet": {"source": PACKAGE_BOOT, "category": "flow", "link": "dynamic"}},
            "Passive package manifest changed or gained capabilities/dependencies")
    # Ordinary Markdown navigation stays inside the verified passive slot.
    for name, data in materialized.items():
        if not name.endswith(".md"):
            continue
        for target in re.findall(r"\[[^\]\n]*\]\(([^)\s]+)\)", data.decode()):
            url = urlsplit(target.strip("<>"))
            if url.scheme or url.netloc:
                continue
            resolved = (posixpath.normpath(posixpath.join(posixpath.dirname(name), unquote(url.path)))
                        if url.path else name)
            require(resolved in materialized, "Missing or escaping passive reference: " + name)
    pointer = files[PACKAGE_BOOT].decode()
    require(all("../protocols/" + Path(name).name in pointer
                for name in (PROTOCOLS if historical else ADOPTED_PROTOCOLS))
            and "Unrelated tasks" in pointer and "explicitly adopted" in pointer,
            "Conditional full-procedure navigation is missing")
    return files


def check_first_party_registry(root, expected):
    historical = files_in(root / HISTORICAL_SELF_SOURCE)
    require(tree_hash(historical) == HISTORICAL_SELF_HASH,
            "Historical accepted first-party registry changed")
    previous = Path("vibevm/vibepacks/org.jresearch.ai/codex-relay/v2.0.0")
    previous_files = files_in(root / previous)
    require(tree_hash(previous_files) == "sha256:24c706e7ba74d830cc435d8381b77b03cce6d306a4bd28d7ab37982f6b5c2ff0",
            "Frozen accepted 2.0.0 registry changed")
    released = Path("vibevm/vibepacks/org.jresearch.ai/codex-relay/v2.0.1")
    released_files = files_in(root / released)
    require(tree_hash(released_files) == "sha256:9a39f5460c75947bc7c814786d170c2d3180380843c6bd2839e19e20102e53bc",
            "Frozen accepted 2.0.1 registry changed")
    prior = Path("vibevm/vibepacks/org.jresearch.ai/codex-relay/v3.0.0")
    prior_files = files_in(root / prior)
    require(tree_hash(prior_files) == "sha256:297afba0242ec3ae2cd77448ac6bec4b112b72d9b3f8d229e9029dda60cbaaa6",
            "Frozen accepted 3.0.0 registry changed")
    manual = Path("vibevm/vibepacks/org.jresearch.ai/codex-relay/v3.1.0")
    manual_files = files_in(root / manual)
    require(tree_hash(manual_files) == "sha256:5bd96c600aaecec732981b8c45c82854493d34fa2597a01fdabe033735aac772",
            "Frozen accepted 3.1.0 registry changed")
    frozen = Path("vibevm/vibepacks/org.jresearch.ai/codex-relay/v4.0.0")
    frozen_files = files_in(root / frozen)
    require(tree_hash(frozen_files) == "sha256:3e892b02e6f6d3b0b6a1a64840af96b1da91f2af136297cac1bf37b5f326baeb",
            "Frozen accepted 4.0.0 registry changed")
    installation = Path("vibevm/vibepacks/org.jresearch.ai/codex-relay/v4.1.0")
    installation_files = files_in(root / installation)
    require(tree_hash(installation_files) == "sha256:bd1c15a6f15246798eaa66fa434e843eb57db2a4ca084dc79420277d29979385",
            "Frozen accepted 4.1.0 registry changed")
    remediation = Path("vibevm/vibepacks/org.jresearch.ai/codex-relay/v4.1.1")
    remediation_files = files_in(root / remediation)
    require(tree_hash(remediation_files) == "sha256:d9e85f939816b7f048e77f0e5608720498272118a7fecc35cc973fb3c9934730",
            "Frozen accepted 4.1.1 registry changed")
    manual_wait = Path("vibevm/vibepacks/org.jresearch.ai/codex-relay/v6.0.0")
    manual_wait_files = files_in(root / manual_wait)
    require(tree_hash(manual_wait_files) == "sha256:5dad950eb74b1abd04501da9644be77334e673852951ecfedb6d21fa8c0ad1f8",
            "Frozen accepted 6.0.0 registry changed")
    autonomy = Path("vibevm/vibepacks/org.jresearch.ai/codex-relay/v6.1.0")
    autonomy_files = files_in(root / autonomy)
    require(tree_hash(autonomy_files) == "sha256:d672628dc4b9eb9541bab65b7652def5ee4356d44b46e004bb19ed2c6e172d18",
            "Frozen accepted 6.1.0 registry changed")
    closure = Path("vibevm/vibepacks/org.jresearch.ai/codex-relay/v7.0.0")
    closure_files = files_in(root / closure)
    require(tree_hash(closure_files) == "sha256:e6431afbb5fa8416afb04fa26e703001e6eaca8eb84c49d8fa0788828427b784",
            "Frozen accepted 7.0.0 registry changed")
    progress = Path("vibevm/vibepacks/org.jresearch.ai/codex-relay/v8.0.0")
    progress_files = files_in(root / progress)
    require(tree_hash(progress_files) == "sha256:639b1c9dfcb7f29f2855efcead2d981ea18d445a978a4ff0ac88b81c7ba83298",
            "Frozen accepted 8.0.0 registry changed")
    prior_release = Path("vibevm/vibepacks/org.jresearch.ai/codex-relay/v9.0.0")
    prior_release_files = files_in(root / prior_release)
    require(tree_hash(prior_release_files) == "sha256:5fdf664ae919fa60f0861ba531cd41e56def80af36977724e692118884515531",
            "Frozen accepted Relay 9.0.0 registry changed")
    last_release = Path("vibevm/vibepacks/org.jresearch.ai/codex-relay/v10.0.0")
    last_release_files = files_in(root / last_release)
    require(tree_hash(last_release_files) == "sha256:9c40e518ae18b6b186415da683dc3ab4447c02c439b9a76e76f099165d0cd716",
            "Frozen accepted Relay 10.0.0 registry changed")
    accepted = Path("vibevm/vibepacks/org.jresearch.ai/codex-relay/v11.0.0")
    accepted_files = files_in(root / accepted)
    require(tree_hash(accepted_files) == "sha256:96eecf7e4ba0277e1e577e556f5a0ca94679b43f6aae1dc32f9c598bda39192a",
            "Frozen accepted Relay 11.0.0 registry changed")
    accepted_patch = Path("vibevm/vibepacks/org.jresearch.ai/codex-relay/v11.0.1")
    accepted_patch_files = files_in(root / accepted_patch)
    require(tree_hash(accepted_patch_files) == "sha256:6e060a83e85a6fdb5bc6a77a498dffeebc1d921ef694ebf5c8f230141a20a4e1",
            "Frozen accepted Relay 11.0.1 registry changed")
    app_server = Path("vibevm/vibepacks/org.jresearch.ai/codex-relay/v11.1.0")
    app_server_files = files_in(root / app_server)
    require(tree_hash(app_server_files) == "sha256:6442566fe3c3df44cb306e23fd768ca4b56452f2aea3a0c512f69a6b695f1e8d",
            "Frozen accepted Relay 11.1.0 registry changed")
    authority_guidance = Path("vibevm/vibepacks/org.jresearch.ai/codex-relay/v11.1.1")
    authority_guidance_files = files_in(root / authority_guidance)
    require(tree_hash(authority_guidance_files) == "sha256:f8a94a74cc4cfb9c884f1c342e3828f3867b30871055f742c2fbd3d52ace19e9",
            "Frozen accepted Relay 11.1.1 registry changed")
    remote_project = Path("vibevm/vibepacks/org.jresearch.ai/codex-relay/v11.2.0")
    remote_project_files = files_in(root / remote_project)
    require(tree_hash(remote_project_files) == "sha256:ec61dc23d4ab8331956c08835a4c1207ef3b1de11940247926597a2715151e2d",
            "Frozen accepted Relay 11.2.0 registry changed")
    native_report = Path("vibevm/vibepacks/org.jresearch.ai/codex-relay/v11.3.0")
    native_report_files = files_in(root / native_report)
    require(tree_hash(native_report_files) == "sha256:f4d111c2c9a887abaaa96a4c1925374a594fa89460b903fc1d154add2c12f5c1",
            "Frozen accepted Relay 11.3.0 registry changed")
    settled_result = Path("vibevm/vibepacks/org.jresearch.ai/codex-relay/v11.4.0")
    settled_result_files = files_in(root / settled_result)
    require(tree_hash(settled_result_files) == "sha256:5429a922b543932886a35da5531b4beb34299d4494baf79fd010f98758a43f19",
            "Frozen accepted Relay 11.4.0 registry changed")
    app_server_only = Path("vibevm/vibepacks/org.jresearch.ai/codex-relay/v12.0.0")
    app_server_only_files = files_in(root / app_server_only)
    require(tree_hash(app_server_only_files) == "sha256:dbb917f10a9430b5479be861cad6bd22488047b00507ec1eed8611636297a6d7",
            "Frozen accepted Relay 12.0.0 registry changed")
    frozen_native = Path("vibevm/vibepacks/org.jresearch.ai/codex-relay/v12.1.0")
    frozen_native_files = files_in(root / frozen_native)
    require(tree_hash(frozen_native_files) == "sha256:99f3ad191256aef43f2ed00e54608bf12523419b6226aadb5b57e711ca960f7e",
            "Frozen accepted Relay 12.1.0 registry changed")
    previous_self_files = files_in(root / PREVIOUS_SELF_SOURCE)
    require(tree_hash(previous_self_files) == PREVIOUS_SELF_HASH,
            "Frozen accepted Relay 5.0.0 registry changed")
    require(files_in(root / "vibevm/vibepacks") == {
        (package.relative_to("vibevm/vibepacks") / name).as_posix(): data
        for package, files in ((HISTORICAL_SELF_SOURCE, historical), (previous, previous_files), (released, released_files), (prior, prior_files), (manual, manual_files), (frozen, frozen_files), (installation, installation_files), (remediation, remediation_files), (PREVIOUS_SELF_SOURCE, previous_self_files), (manual_wait, manual_wait_files), (autonomy, autonomy_files), (closure, closure_files), (progress, progress_files), (prior_release, prior_release_files), (last_release, last_release_files), (accepted, accepted_files), (accepted_patch, accepted_patch_files), (app_server, app_server_files), (authority_guidance, authority_guidance_files), (remote_project, remote_project_files), (native_report, native_report_files), (settled_result, settled_result_files), (app_server_only, app_server_only_files), (frozen_native, frozen_native_files), (SELF_SOURCE, expected))
        for name, data in files.items()},
        "Unexpected first-party registry package or file")


def public_export(root):
    """Use the Publisher-owned inventory; source-time closure is not public payload."""
    binding = json.loads(read_file(root, "vibe-publisher.json"))
    packages = [p for p in binding.get("packages", []) if p.get("coordinate") == SELF_COORDINATE]
    require(len(packages) == 1 and packages[0].get("root") == "guidance/artifacts/vpm",
            "Missing or ambiguous first-party public export")
    package = root / "guidance/artifacts/vpm"
    names = packages[0]["files"]
    require(len(names) == len(set(names)) and all(isinstance(n, str) and not Path(n).is_absolute()
            and ".." not in Path(n).parts for n in names), "Unsafe or duplicate public export path")
    exported = {name: read_file(package, name) for name in names}
    all_files = files_in(package)
    closure = check_package(package / RELEASE_SLOT, release=True)
    require(set(all_files) == set(exported) | {"vibe.lock"} | {
        (RELEASE_SLOT / name).as_posix() for name in closure}, "Unexpected source-time package content")
    required = {"LICENSE", "LICENSES.json", "README.md", "vibe.toml", SELF_BOOT} | {
        name for name in all_files if name.startswith("skill/")}
    require(set(exported) == required, "Public export must contain the complete thin Skill package")
    lock = tomllib.loads(read_file(package, "vibe.lock").decode())
    selected = lock.get("package", [])
    require(len(selected) == 1 and selected[0].get("name") == "development-governance"
            and selected[0].get("group") == "org.jresearch.ai" and selected[0].get("version") == RELEASE_VERSION
            and selected[0].get("content_hash") == RELEASE_TREE_HASH
            and selected[0].get("resolved_commit") == RELEASE_DISTRIBUTION_REVISION,
            "Frozen source-time dependency closure differs from native selected identity")
    return exported


def check_first_party(root):
    metadata = json.loads(read_file(root, "guidance/source.json"))
    require(metadata["name"] == "codex-relay" and metadata["version"] == SELF_VERSION,
            "First-party source must retain owner-selected " + SELF_VERSION + " identity")
    expected = public_export(root)
    require(expected and files_in(root / SELF_SOURCE) == expected,
            "First-party registry differs from generated package export")
    check_first_party_registry(root, expected)
    require(tomllib.loads(expected["vibe.toml"].decode())["requires"]["packages"][COORDINATE]
            == metadata["shared_requirement"], "Native manifest must declare the semantic lower bound")
    installed = files_in(root / SELF_SLOT)
    require(MARKER in installed, "Missing first-party slot metadata")
    marker = tomllib.loads(installed.pop(MARKER).decode())
    source_hash = tree_hash(expected)
    require(installed == expected, "First-party slot differs from generated package export")
    require(type(marker.get("schema")) is int and marker == {
        "schema": 1, "source_hash": source_hash, "spec_format": "mixed",
        "file": [{"path": name, "sha256": hashlib.sha256(data).hexdigest()}
                 for name, data in sorted(expected.items())]}, "First-party slot metadata differs")
    skill = {name.removeprefix("skill/"): data for name, data in expected.items()
             if name.startswith("skill/")}
    require(not any(name.startswith("references/shared/") for name in skill),
            "Native Skill must route to consumer-selected protocols, not bundle them")
    require("consumer-vibe-lock" == json.loads(skill["PROVENANCE.json"])["protocol_source"],
            "Native provenance must identify consumer lock routing")
    require(files_in(root / PROJECTION, executable_modes=PROJECTED_EXECUTABLE_MODES) == skill,
            "Codex project Skill differs from native package")
    receipt = tomllib.loads(read_file(root, SKILL_RECEIPT).decode())
    require(type(receipt.get("schema")) is int and receipt == {
        "schema": 1, "skill": "codex-relay",
        "file": [{"path": name, "sha256": hashlib.sha256(data).hexdigest()}
                 for name, data in sorted(skill.items())]}, "Native Codex Skill receipt differs")
    roles = {f".codex/agents/{role}.toml": skill[f"roles/{role}.toml"] for role in ROLE_NAMES}
    require(all(read_file(root, name) == data for name, data in roles.items()),
            "Native Codex roles differ from the same selected package")
    require(json.loads(read_file(root, ROLE_RECEIPT)) == {
        "schema": 1, "package": SELF_COORDINATE, "version": SELF_VERSION,
        "files": {name: hashlib.sha256(data).hexdigest() for name, data in roles.items()}},
        "Native six-role ownership receipt differs")
    require(not (root / ".agents/skills/codex-relay-native/SKILL.md").exists(),
            "Retired duplicate Native Skill remains discoverable")
    return expected, source_hash


def check_product_interaction_bindings(root):
    """Adopted common principles remain routed through the consumer's selected slot."""
    _, authored = managed(read_file(root, "AGENTS.md"))
    route = read_file(root, "guidance/artifacts/vpm/skill/references/shared-protocols.md").decode()
    for topic in ("github-repository-governance", "human-command-interaction"):
        require((SLOT / "vibevm/vibespecs/protocols" / (topic + ".md")).as_posix().encode() in authored
                and topic + ".md" in route, "Missing adopted shared topic route: " + topic)


def check_manual_handoff_contract(root):
    """Retained Controller work reads its immutable original contract."""
    legacy = root / "vibevm/vibepacks/org.jresearch.ai/codex-relay/v12.1.0/skill/references/workflow.md"
    require("return the complete, unmodified writer prompt" in legacy.read_text().lower(),
            "Frozen legacy manual handoff evidence is missing")


def check_project(root):
    manifest = tomllib.loads(read_file(root, "vibe.toml").decode())
    requirements = {COORDINATE: {"version": "=" + VERSION,
                    "git": DISTRIBUTION_REPOSITORY, "rev": DISTRIBUTION_REVISION, "auth": "none"},
                    "flow:" + SELF_COORDINATE: {"version": "=" + SELF_VERSION, "link": "dynamic"}}
    requirements.update({selection["coordinate"]: {
        "version": "=" + selection["version"], "git": selection["repository"],
        "rev": selection["revision"], "auth": "none"} for selection in LANDSCAPE})
    require(manifest == {"project": {"name": "codex-relay", "version": "0.0.0", "spec_format": "mixed"},
                         "requires": {"packages": requirements},
                         "registry": [{"name": "producer", "url": "vibevm/vibepacks", "auth": "none"}]},
            "Consumer must retain exact Shared/Landscape Git and native first-party requirements")
    files = check_package(root / SLOT)
    landscape_files = {selection["coordinate"]: check_landscape_package(root / selection["slot"], selection)
                       for selection in LANDSCAPE}
    check_landscape_adoption(root)
    check_small_improvements_adoption(root)
    check_product_interaction_bindings(root)
    check_manual_handoff_contract(root)
    first_party, source_hash = check_first_party(root)
    lock = tomllib.loads(read_file(root, "vibe.lock").decode())
    packages = lock.get("package", [])
    require(len(packages) == 4, "Expected exactly Shared, Relay and both Landscape native packages")
    require({(entry.get("group"), entry.get("name")) for entry in packages} == {
        ("org.jresearch.ai", name) for name in ("development-governance", "codex-relay",
                                               *(selection["name"] for selection in LANDSCAPE))},
        "Duplicate or unexpected native package identity")
    shared = next((entry for entry in packages if entry.get("name") == "development-governance"), None)
    first = next((entry for entry in packages if entry.get("name") == "codex-relay"), None)
    require(set(lock) == {"meta", "package"} and set(lock["meta"]) == {
        "generated_by", "generated_at", "schema_version", "root_dependencies"}
        and lock["meta"]["generated_by"] == "vibe " + TOOL_VERSION
        and type(lock["meta"]["schema_version"]) is int and lock["meta"]["schema_version"] == 7
        and isinstance(lock["meta"]["generated_at"], str)
        and re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", lock["meta"]["generated_at"])
        and lock["meta"]["root_dependencies"] == [
            "flow:" + SELF_COORDINATE + "@=" + SELF_VERSION, COORDINATE + "@=" + VERSION,
            *(selection["coordinate"] + "@=" + selection["version"] for selection in LANDSCAPE)]
        and shared == {"kind": "flow", "name": "development-governance", "group": "org.jresearch.ai",
                                 "version": VERSION, "source_url": DISTRIBUTION_REPOSITORY,
                                 "source_ref": DISTRIBUTION_REVISION, "resolved_commit": DISTRIBUTION_REVISION,
                                 "content_hash": TREE_HASH,
                                 "files_written": [], "admitted_by": "root-edge", "source_kind": "git"},
        "Schema-7 lock differs from the admitted graph/source/content identity")
    for selection in LANDSCAPE:
        entry = next(entry for entry in packages if entry["name"] == selection["name"])
        require(entry == {"kind": "flow", "name": selection["name"], "group": "org.jresearch.ai",
                          "version": selection["version"], "source_url": selection["repository"],
                          "source_ref": selection["revision"], "resolved_commit": selection["revision"],
                          "content_hash": selection["tree_hash"],
                          "files_written": [], "admitted_by": "root-edge", "source_kind": "git"},
                selection["name"] + " lock differs from the selected passive root identity")
    require(first is not None, "Missing first-party native lock entry")
    # Native absolute location metadata can come from another supported checkout.
    # Exact export/registry/slot equality above supplies portable content identity.
    source_url = first.get("source_url", "")
    require(source_url.startswith("file://") and
            unquote(source_url).endswith("/" + SELF_SOURCE.as_posix()),
            "First-party source is not a generated in-tree registry location")
    first_kind = first.get("source_kind")
    require(first_kind in {"local", "registry"}, "First-party source kind is not native registry metadata")
    require(first == {"kind": "flow", "group": "org.jresearch.ai", "name": "codex-relay",
                      "version": SELF_VERSION, "source_url": source_url, "content_hash": source_hash,
                      "files_written": [], "dependencies": [COORDINATE + "@=" + VERSION],
                      "admitted_by": "root-edge", "source_kind": first_kind},
            "First-party lock differs from native content/dependency identity")
    index = tomllib.loads(read_file(root, BOOT / "INDEX.md").decode())
    paths = [(BOOT / SOURCES[0]).as_posix(), (SLOT / PACKAGE_BOOT).as_posix(),
             (SELF_SLOT / SELF_BOOT).as_posix(),
             *((selection["slot"] / selection["boot"]).as_posix() for selection in LANDSCAPE),
             (BOOT / SOURCES[1]).as_posix()]
    # The qualified development tool emits static despite boot_snippet.link = "dynamic".
    require(type(index.get("schema")) is int
            and index == {"schema": 1, "entry": [{"path": name, "kind": "static"} for name in paths]},
            "Generated INDEX differs from the actual native route")
    require({p.name for p in (root / BOOT).iterdir()} <= {
        "INDEX.md", *SOURCES, ".vibe-boot-artifacts.lock"}, "Unexpected boot content")
    require(hashlib.sha256(read_file(root, BOOT / SOURCES[0])).hexdigest() == CORE_HASH,
            "Authored core differs from the admitted routing boundary")
    entrypoints = [managed(read_file(root, name)) for name in AGENTS]
    blocks = {block for block, _ in entrypoints}
    require(len(blocks) == 1 and hashlib.sha256(entrypoints[0][0]).hexdigest() == NATIVE_BLOCK_HASH,
            "Native redirects differ from the pinned generated block")
    scope = " ".join(PROJECT_BOOT_SCOPE.split())
    require(all(scope in " ".join(human.decode().split()) for _, human in entrypoints),
            "Every entrypoint must preserve the authored project boot scope")
    # Task #199 preserves this exact accepted slot as inactive historical evidence.
    # Native maintenance may prune it; it never enters the selected graph or routes.
    historical_files = (check_package(root / HISTORICAL_SLOT, historical=True)
                        if (root / HISTORICAL_SLOT).exists() else {})
    previous_shared = (check_package(root / PREVIOUS_SHARED_SLOT, historical="7.0.1")
                       if (root / PREVIOUS_SHARED_SLOT).exists() else {})
    require(set(files_in(root / "vibevm/vibedeps")) == {
        (SLOT.relative_to("vibevm/vibedeps") / name).as_posix() for name in files} | {
        (SELF_SLOT.relative_to("vibevm/vibedeps") / name).as_posix() for name in {*first_party, MARKER}} | {
        (HISTORICAL_SLOT.relative_to("vibevm/vibedeps") / name).as_posix() for name in historical_files} | {
        (PREVIOUS_SHARED_SLOT.relative_to("vibevm/vibedeps") / name).as_posix() for name in previous_shared} | {
        (selection["slot"].relative_to("vibevm/vibedeps") / name).as_posix()
        for selection in LANDSCAPE for name in landscape_files[selection["coordinate"]]},
            "Unexpected materialized dependency graph")
    for relative in ("vibevm/vibespecs/WAL.md", "vibevm/vibespecs/WAL.xml",
                     ".agents/skills/proportional-controls", ".agents/skills/.proportional-controls.vibe-skill-receipt.toml"):
        require(not (root / relative).exists() and not (root / relative).is_symlink(),
                "Unexpected WAL or projected governance Skill: " + relative)
    return {"route": paths, "boot_bytes": sum(len(read_file(root, path)) for path in paths),
            "payload_files": len(PAYLOAD), "tree_hash": TREE_HASH, "payload_sha256": PAYLOAD_HASH,
            "source_revision": SOURCE_REVISION, "distribution_revision": DISTRIBUTION_REVISION,
            "first_party_version": SELF_VERSION, "first_party_tree_hash": source_hash,
            "project_skill": "PASS", "delivery": "VibeVM only",
            "landscape": {selection["coordinate"]: {
                "version": selection["version"], "distribution_revision": selection["revision"],
                "tree_hash": selection["tree_hash"], "payload_files": len(selection["payload"]),
                "provenance": "opaque public distribution"} for selection in LANDSCAPE}}


def compare_inputs(root, source, distribution):
    files = check_package(root / SLOT)
    if source:
        source_files = {name: data for name, data in files_in(source, ignore_git=True).items()
                        if name not in SOURCE_ONLY}
        require(source_files == {name: files[name] for name in PAYLOAD},
                "Supplied accepted-source package differs from the committed whole payload")
    if distribution:
        require(files_in(distribution, ignore_git=True) == {name: data for name, data in files.items() if name != MARKER},
                "Supplied public distribution differs from the committed whole payload/receipt")


def copy_project(source, destination):
    """Copy only ordinary ready files, without credentials or lifecycle state."""
    files = {name: read_file(source, name) for name in (
        "vibe.toml", "vibe.lock", "guidance/source.json", *AGENTS, SKILL_RECEIPT,
        LOCAL_SUBAGENTS, LOCAL_GOVERNANCE, "packages/codex-relay/skill/references/workflow.md",
        ROLE_RECEIPT, "vibe-publisher.json", *(f".codex/agents/{role}.toml" for role in ROLE_NAMES))}
    for relative in ("guidance/artifacts", "vibevm/vibedeps", "vibevm/vibepacks",
                     "vibevm/vibespecs/boot", PROJECTION):
        files.update({str(Path(relative) / name): data
                      for name, data in files_in(source / relative, executable_modes=(
                          PROJECTED_EXECUTABLE_MODES if relative == PROJECTION else None)).items()
                      if name != ".vibe-boot-artifacts.lock"})
    for name, data in files.items():
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)


def probe(vibe, pin, project_root=ROOT):
    require(hashlib.sha256(vibe.read_bytes()).hexdigest() ==
            pin["linux_x86_64_musl_binary"]["sha256"], "VibeVM binary differs from the pinned release")
    with tempfile.TemporaryDirectory(prefix="relay-vibevm-") as temporary:
        root = Path(temporary)
        env = {key: value for key, value in os.environ.items() if key in {"PATH", "LANG", "LC_ALL"}}
        for key, relative in {"HOME": "home", "XDG_CONFIG_HOME": "config", "XDG_CACHE_HOME": "cache",
                              "VIBE_SETTINGS": "settings"}.items():
            env[key] = str(root / relative)
            (root / relative).mkdir()
        env["VIBEVM_USER_CONFIG"] = str(root / "settings/config.toml")
        env["VIBE_NO_DEFAULT_REGISTRY"] = "1"
        env["GIT_CONFIG_NOSYSTEM"] = "1"
        env["GIT_TERMINAL_PROMPT"] = "0"
        reports = {}

        def run(project, label, *arguments, collision=False, incomplete=False,
                hash_mismatch=False, source_mismatch=False, missing_index=False, offline=True, expected_warning=""):
            result = subprocess.run([str(vibe), *(["--offline"] if offline else []), "--json", *arguments], cwd=project, env=env,
                                    text=True, capture_output=True, timeout=120)
            if collision or incomplete or hash_mismatch or source_mismatch or missing_index:
                evidence = ("malformed <vibevm> block" if collision else
                            "lock_slot_hash" if hash_mismatch else
                            "lock_hash_mismatch" if source_mismatch else
                            "boot_index_missing_entry" if missing_index else "slot missing")
                require(result.returncode != 0 and evidence in result.stdout + result.stderr,
                        label + " did not refuse the expected malformed/incomplete state")
                reports[label] = {"exit": result.returncode, "refused": evidence}
                return
            require(result.returncode == 0, label + " failed:\n" + result.stdout + result.stderr)
            remaining, documents = result.stdout.strip(), []
            while remaining:
                document, end = json.JSONDecoder().raw_decode(remaining)
                documents.append(document)
                remaining = remaining[end:].lstrip()
            require(documents and not any(d.get("ok") is False for d in documents), label + " failed")
            for document in documents:
                if document.get("command") == "check":
                    require(document["summary"]["error"] == 0 and document["summary"]["warning"] == 0
                            and document["findings"] == [],
                            label + " has unexpected findings: " + result.stdout)
            require(result.stderr.strip() == expected_warning, label + " emitted unexpected diagnostics: " + result.stderr)
            reports[label] = {"documents": documents, "warning": expected_warning} if expected_warning else documents
            return documents

        version = subprocess.check_output([str(vibe), "--version"], cwd=root, env=env, text=True).strip()
        require(version == "vibe " + pin["version"], "Unexpected tool version")
        project = root / "project"
        copy_project(project_root, project)
        facts = check_project(project)
        route_paths = ["vibe.toml", "vibe.lock", *AGENTS, LOCAL_SUBAGENTS.as_posix(),
                       LOCAL_GOVERNANCE.as_posix(),
                       *(str(BOOT / name) for name in ("INDEX.md", *SOURCES))]
        route_paths += [(SLOT / name).as_posix() for name in PAYLOAD | {RECEIPT, MARKER}]
        route_paths += [(selection["slot"] / name).as_posix()
                        for selection in LANDSCAPE for name in selection["payload"] | {RECEIPT, MARKER}]
        route_paths += [(SELF_SLOT / name).as_posix() for name in files_in(project / SELF_SLOT)]
        route_paths += [(PROJECTION / name).as_posix() for name in files_in(project / PROJECTION)]
        route_paths += [SKILL_RECEIPT.as_posix()]
        original = {name: read_file(project, name) for name in route_paths}

        def unchanged(expected):
            for name, data in expected.items():
                require(read_file(project, name) == data, "Authored/generated bytes drifted: " + name)

        def rebind(project, label):
            # Plain install replays the recorded absolute local registry URL.
            # Resolve afresh in this disposable copy and compare the result.
            check_project(project)
            before = {name: read_file(project, name) for name in route_paths}
            (project / "vibe.lock").unlink()
            run(project, label, "install", "--no-default-registry", "--assume-yes", offline=False)
            check_relocation_lock(before["vibe.lock"], read_file(project, "vibe.lock"),
                                  project / SELF_SOURCE, label)
            for name, data in before.items():
                if name != "vibe.lock":
                    require(read_file(project, name) == data, label + " changed ready bytes: " + name)
            check_project(project)

        # Use the empty tool cache for cold Git acquisition before any rebind.
        clean = root / "clean"
        copy_project(project_root, clean)
        (clean / "vibe.lock").unlink()
        shutil.rmtree(clean / "vibevm/vibedeps")
        run(clean, "clean-install", "install", "--no-default-registry", "--assume-yes", offline=False)
        check_project(clean)
        clean_lock = read_file(clean, "vibe.lock")
        check_relocation_lock(original["vibe.lock"], clean_lock, clean / SELF_SOURCE, "clean-install")
        clean_before = files_in(clean / "vibevm/vibedeps")
        run(clean, "repeat-install", "install", "--no-default-registry", "--assume-yes")
        require(files_in(clean / "vibevm/vibedeps") == clean_before,
                "Repeat install drifted from clean native generation")
        check_repeat_lock(clean_lock, read_file(clean, "vibe.lock"))
        check_project(clean)

        # Reproduce a checkout move with the originating location absent.
        relocated = root / "relocated"
        clean.rename(relocated)
        result = subprocess.run([str(vibe), "--offline", "--json", "check", "--path", "."],
                                cwd=relocated, env=env, text=True, capture_output=True, timeout=120)
        report = json.loads(result.stdout)
        require(result.returncode == 0 and not result.stderr.strip()
                and report["summary"] == {"error": 0, "warning": 1, "info": 0}
                and len(report["findings"]) == 1
                and report["findings"][0]["check"] == "local_source_freshness"
                and "no longer on disk" in report["findings"][0]["message"],
                "Moved checkout did not expose its missing original source: " + result.stdout + result.stderr)
        reports["relocation-before-install"] = report
        run(relocated, "relocation-offline-reinstall", "reinstall", ".", "--assume-yes",
            expected_warning="! specification authority is missing/stale; boot repair remains source-free; "
                             "run vibe install to refresh AI-native authority")
        check_repeat_lock(clean_lock, read_file(relocated, "vibe.lock"))
        check_project(relocated)
        rebind(relocated, "relocation-fresh-resolution")
        run(relocated, "relocation-check", "check", "--path", ".")
        rebind(project, "checkout-install")
        original = {name: read_file(project, name) for name in route_paths}

        def rejected(label):
            try:
                check_project(project)
            except (RuntimeError, ValueError, OSError):
                reports[label] = {"local_verifier": "rejected"}
            else:
                raise RuntimeError(label + " was accepted by the local verifier")

        skill_args = ("skill", "install", "--skill", "codex-relay", "--agent", "codex",
                      "--scope", "project", "--yes")
        local_receipt = relocated / ".vibe/package-skills.toml"
        portable = tomllib.loads(read_file(relocated, SKILL_RECEIPT).decode())
        target = {"agents": ["codex"], "path": str(relocated / PROJECTION),
                  "file": [{**entry, "sha256": "sha256:" + entry["sha256"]} for entry in portable["file"]]}
        run(relocated, "skill-plan", *skill_args, "--dry-run")
        require((relocated / SKILL_RECEIPT).exists() and not local_receipt.exists(),
                "Dry-run changed committed Skill seed or created local receipt state")

        def unchanged_skill(label, status="unchanged"):
            result, = run(relocated, label, *skill_args)
            require([entry["status"] for entry in result["results"]] == [status],
                    label + " has an unexpected native projection status")
            require(files_in(relocated / PROJECTION, executable_modes=PROJECTED_EXECUTABLE_MODES)
                    == files_in(project / PROJECTION),
                    label + " changed projected Skill bytes")
            require(stat.S_IMODE((relocated / PROJECTION / "scripts/roles.py").stat().st_mode) == 0o755,
                    label + " did not apply native shebang mode")

        # 1.0.15 heals Unix shebang scripts to 0755, reporting updated despite
        # identical bytes. Passive source/slot guards above remain unchanged.
        # Later projections must still be unchanged.
        unchanged_skill("skill-migrate", "updated")
        require(not (relocated / SKILL_RECEIPT).exists(), "Skill projection did not consume the portable seed")
        activation = local_receipt.read_bytes()
        receipt = tomllib.loads(activation.decode())
        require(receipt["schema"] == 4 and len(receipt["binding"]) == 1
                and receipt["binding"][0]["provider"] == SELF_COORDINATE
                and receipt["binding"][0]["skill"] == "codex-relay"
                and receipt["binding"][0]["target"] == [target],
                "Migrated Skill receipt differs from the portable inventory")
        unchanged_skill("skill-repeat")
        require(activation == local_receipt.read_bytes(), "Repeat Skill projection changed local activation")

        run(project, "validate", "validate", "--path", ".", "--no-default-registry")
        run(project, "check", "check", "--path", ".")
        unchanged(original)
        for count in range(2):
            run(project, "reinstall-" + str(count + 1), "reinstall", ".", "--assume-yes")
            unchanged(original)
            check_project(project)
        run(project, "repeat-init", "init", ".", "--type", "project", "--name", "codex-relay",
            "--version", "0.0.0", "--no-registry", "--author", "Synthetic fixture")
        unchanged(original)

        prefix, suffix = b"Synthetic human prefix\n", b"Human suffix\n"
        overlays = {}
        for name in AGENTS:
            (project / name).write_bytes(prefix + original[name] + suffix)
            block, human = managed(original[name])
            # The new generator leads with the managed block and a separator.
            overlays[name] = block + b"\n" + prefix + human + suffix
        run(project, "overlay-regeneration", "reinstall", ".", "--assume-yes")
        unchanged({**original, **overlays})
        for name in AGENTS:
            (project / name).write_bytes(original[name])

        index = project / BOOT / "INDEX.md"
        index.unlink()
        rejected("missing-index")
        run(project, "missing-index-upstream-check", "check", "--path", ".", missing_index=True)
        (project / "GEMINI.md").unlink()
        run(project, "repair-generated-files", "reinstall", ".", "--assume-yes")
        block, _ = managed(original["GEMINI.md"])
        require(read_file(project, "GEMINI.md") == block,
                "Native reinstall did not reconstruct the missing generated GEMINI route")
        # A missing whole entrypoint also loses its authored scope. Its accepted
        # bytes come from version control, not generator defaults.
        (project / "GEMINI.md").write_bytes(original["GEMINI.md"])
        unchanged(original)
        check_project(project)

        # 1.0.10+ must refuse changed same-version source before copying any slot.
        source_readme = project / SELF_SOURCE / "README.md"
        source_before = source_readme.read_bytes()
        source_readme.write_bytes(source_before + b"\nSynthetic same-version source drift\n")
        unchanged_before = {name: read_file(project, name) for name in original}
        run(project, "force-reinstall-source-drift", "reinstall", ".", "--force", "--assume-yes",
            source_mismatch=True)
        unchanged(unchanged_before)
        source_readme.write_bytes(source_before)
        check_project(project)

        # Counterexamples bind local verification to admitted bytes, not upstream check.
        for label, name, data in [
                ("corrupt-payload", (SLOT / PROTOCOLS[1]).as_posix(), b"Altered passive protocol\n"),
                ("missing-payload", (SLOT / PROTOCOLS[1]).as_posix(), None),
                ("corrupt-receipt", (SLOT / RECEIPT).as_posix(), b"{}\n"),
                ("missing-receipt", (SLOT / RECEIPT).as_posix(), None),
                ("corrupt-slot-metadata", (SLOT / MARKER).as_posix(), b"schema = 1\n"),
                ("corrupt-lock", "vibe.lock", original["vibe.lock"].replace(TREE_HASH.encode(), b"sha256:" + b"0" * 64)),
                ("missing-lock", "vibe.lock", None)]:
            path = project / name
            path.unlink() if data is None else path.write_bytes(data)
            rejected(label)
            if label in {"missing-payload", "corrupt-lock"}:
                run(project, label + "-upstream-check", "check", "--path", ".",
                    hash_mismatch=label == "corrupt-lock")
            path.write_bytes(original[name])
        displaced = root / "displaced-slot"
        (project / SLOT).rename(displaced)
        rejected("missing-slot")
        run(project, "missing-slot-offline-reinstall", "reinstall", ".", "--assume-yes", incomplete=True)
        displaced.rename(project / SLOT)

        for label, data in [("duplicate-block", original["AGENTS.md"] + managed(original["AGENTS.md"])[0]),
                            ("unclosed-block", b"Human-owned text\n<vibevm>\n")]:
            (project / "AGENTS.md").write_bytes(data)
            rejected(label)
            before = {name: read_file(project, name) for name in original}
            run(project, label, "reinstall", ".", "--assume-yes", collision=True)
            unchanged(before)
            (project / "AGENTS.md").write_bytes(original["AGENTS.md"])
            run(project, label + "-recovery", "reinstall", ".", "--assume-yes")
            unchanged(original)
            check_project(project)
        require(not (Path(env["VIBE_SETTINGS"]) / "registry.toml").exists(),
                "Isolated probe unexpectedly seeded a user-global registry")
        print(json.dumps({"tool_probe": "PASS", "version": version, **facts,
                          "global_registry_isolation": "PASS",
                          "offline_file_reads": "PASS", "exact_regeneration": "PASS",
                          "overlays_and_collisions": "PASS",
                          "upstream_check_limitations": "accepts missing passive payload; rejects missing INDEX and divergent remote lock/slot hash",
                          "upstream_acquisition_limitations": "offline reinstall needs an existing slot; upstream install/check is not accepted-source verification",
                          "model_behavior": "UNVERIFIED: no Codex/provider execution", "reports": reports}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=ROOT,
                        help="complete ready checkout/isolated fixture to verify (default: this checkout)")
    parser.add_argument("--vibe", type=Path, help="already acquired Linux x86_64 musl binary matching the development pin")
    parser.add_argument("--source-dir", type=Path, help="optional accepted source package directory for whole-payload byte comparison")
    parser.add_argument("--distribution-dir", type=Path, help="optional acquired public distribution directory for whole-payload/receipt byte comparison")
    args = parser.parse_args()
    project_root = args.project_root.resolve()
    facts = check_project(project_root)
    if args.source_dir or args.distribution_dir:
        compare_inputs(project_root, args.source_dir, args.distribution_dir)
    print(json.dumps({"passive_package_route": "PASS", **facts,
                      "source_byte_comparison": "PASS" if args.source_dir else "not requested",
                      "distribution_byte_comparison": "PASS" if args.distribution_dir else "not requested",
                      "tool_probe": "pending" if args.vibe else "not requested", "model_behavior": "UNVERIFIED"}))
    if args.vibe:
        pin = json.loads((ROOT / "toolchain/vibevm-development.json").read_text())
        probe(args.vibe.resolve(), pin, project_root)


if __name__ == "__main__":
    main()
