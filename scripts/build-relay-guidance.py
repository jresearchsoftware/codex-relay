#!/usr/bin/env python3
"""Deterministic offline assembly; VibeVM owns package resolution and Skill projection."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "guidance/artifacts"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def json_bytes(value):
    return (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()


def inventory(directory):
    if not directory.is_dir() or directory.is_symlink():
        raise ValueError(f"Expected ordinary guidance directory: {directory}")
    files = {}
    for path in sorted(directory.rglob("*")):
        if path.is_symlink():
            raise ValueError(f"Symlink in guidance input: {path}")
        if path.is_file():
            files[path.relative_to(directory).as_posix()] = path.read_bytes()
        elif not path.is_dir():
            raise ValueError(f"Non-ordinary guidance input: {path}")
    return files


def read_file(root, relative):
    path = root
    for part in Path(relative).parts:
        path /= part
        if path.is_symlink():
            raise ValueError(f"Symlink in guidance input: {path}")
    if not path.is_file():
        raise ValueError(f"Missing ordinary guidance input: {path}")
    return path.read_bytes()


def materialize(files, destination):
    for name, data in files.items():
        path = destination / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


def assemble(root=ROOT):
    metadata = json.loads((root / "guidance/source.json").read_text())
    name = metadata["name"]
    licenses_bytes = read_file(root, "guidance/licenses.json")
    licenses = json.loads(licenses_bytes)
    if (licenses.get("package") != "org.jresearch.ai/" + name
            or licenses.get("version") != metadata["version"]
            or licenses.get("license") != "MIT"
            or licenses.get("components", [{}])[0].get("contract_revision") != metadata["contract_revision"]):
        raise ValueError("License metadata differs from the selected Relay package identity")
    slot = root / "guidance/dependency-closure/vibevm/vibedeps" / metadata["shared_coordinate"].replace("/", ".") / metadata["shared_version"]
    shared = inventory(slot)
    shared.pop(".vibe-slot.toml", None)
    # Match the pinned tool's native Linux tree recipe, not receipt payload hashing.
    tree = hashlib.sha256()
    for path in sorted(shared, key=lambda path: Path(path).parts):
        tree.update(path.encode() + b"\0" + shared[path] + b"\0")
    if "sha256:" + tree.hexdigest() != metadata["shared_distribution_tree_hash"]:
        raise ValueError("Shared distribution bytes differ from the selected immutable dependency")
    receipt = json.loads(shared["DISTRIBUTION.json"])
    # Complete bytes and producer identity are also checked by qualify-vibevm.py.
    if metadata["shared_source_revision"] not in json.dumps(receipt):
        raise ValueError("Shared accepted producer revision is missing from receipt")
    skill = inventory(root / "packages/codex-relay/skill")
    if "SKILL.md" not in skill:
        raise ValueError("Missing canonical native Skill source")
    source_files = {"packages/codex-relay/skill/" + key: digest(value) for key, value in skill.items()}
    for path in ("deploy/workflows/contract.json", "toolchain/vibevm.json"):
        # New source-tree releases freeze actual input hashes in provenance;
        # contract_revision identifies their independently accepted baseline.
        # Historical artifacts retain their exact Git-pinned behavior.
        mode = metadata.get("contract_source", "git-revision")
        if mode == "source-tree":
            data = read_file(root, path)
        elif mode == "git-revision":
            data = subprocess.check_output(["git", "show", metadata["contract_revision"] + ":" + path], cwd=root)
        else:
            raise ValueError("Unsupported Relay contract source mode")
        skill["references/product/" + Path(path).name] = data
        source_files[path] = digest(data)
    workflow = json.loads(skill["references/product/contract.json"])
    if (metadata["workflow_contract"] != workflow["parallelWorkflowContract"] or
            metadata["workflow_contract"] != workflow["workflowContract"]):
        raise ValueError("Workflow pins differ from the selected accepted Relay contract")
    installer = (root / "guidance/project.py").read_bytes()
    source_files["guidance/project.py"] = digest(installer)
    source_files["guidance/source.json"] = digest((root / "guidance/source.json").read_bytes())
    source_files["scripts/build-relay-guidance.py"] = digest(read_file(root, "scripts/build-relay-guidance.py"))
    protocols = ("task-handoff", "independent-review", "contract-and-decision-maintenance",
                 "context-loading", "proportional-controls", "requirement-authority",
                 "package-versioning", "self-adoption", "github-repository-governance", "human-command-interaction")
    native_route = skill["references/shared-protocols.md"].decode()
    standalone_route = f"""# Shared protocol source: immutable standalone snapshot

This standalone Skill deliberately includes Shared Governance {metadata['shared_version']}.
Its immutable producer is `{metadata['shared_source_revision']}`, distribution
`{metadata['shared_distribution_revision']}`, tree `{metadata['shared_distribution_tree_hash']}`.
Read the complete triggered protocols below offline. These generated exact bytes
are a snapshot of the shared producer, never an independently authored fork.
Local topic adoption and product authority retain their boundaries. A different
VibeVM dependency in another delivery form does not alter this standalone artifact.
"""
    standalone_route += "".join(f"- [{name}](shared/vibevm/vibespecs/protocols/{name}.md)\n" for name in protocols)
    standalone_route += "\nUpdate and rollback deliberately through complete immutable Skill artifacts.\n"
    standalone = {**skill, "references/shared-protocols.md": standalone_route.encode(),
                  "scripts/project.py": installer}
    standalone.update({"references/shared/" + path: data for path, data in shared.items()})
    native = {**skill, "references/shared-protocols.md": native_route.encode()}

    def with_provenance(files, form):
        provenance = {**metadata, "delivery_form": form,
                      "protocol_source": "consumer-vibe-lock" if form == "vpm" else "immutable-bundled-snapshot",
                      "generator": "scripts/build-relay-guidance.py", "source_files": source_files,
                      "files": {path: digest(data) for path, data in sorted(files.items())}}
        # Shared snapshot identities describe bundled standalone/release evidence;
        # they never override the native consumer's resolved dependency.
        return {**files, "PROVENANCE.json": json_bytes(provenance)}

    expected = {"standalone/" + name + "/" + path: data
                for path, data in with_provenance(standalone, "standalone").items()}
    expected.update({"vpm/skill/" + path: data for path, data in with_provenance(native, "vpm").items()})
    expected["vpm/vibe.toml"] = f'''# Generated from guidance/source.json; candidate content, no external publication.
[package]
group = "org.jresearch.ai"
name = "{name}"
version = "{metadata['version']}"
kind = "flow"
frozen = true
license = "MIT"
epoch = 1
description = "Codex Relay workflow Skill using consumer-locked shared protocols"

[boot_snippet]
source = "vibevm/vibespecs/boot/codex-relay.md"
category = "flow"
link = "dynamic"

[requires.packages]
"{metadata['shared_coordinate']}" = "{metadata['shared_requirement']}"

[[skill]]
name = "{name}"
path = "skill"
agents = ["codex"]
include = ["SKILL.md", "LICENSE", "PROVENANCE.json", "references/**", "scripts/**"]
'''.encode()
    expected["vpm/vibevm/vibespecs/boot/codex-relay.md"] = b'''# Codex Relay product guidance

For Relay Task authoring, execution, results, review or continuation, read the
versioned [Codex Relay Skill](../../../skill/SKILL.md) and only its relevant
references. Unrelated work skips it. This route grants no execution, publication,
review, merge, closure or deployment authority; preserve local instructions and
the current assignment's authority.

When changing or reviewing this producer's own guidance, use the independently
accepted main guidance frozen before reading candidate routes. Candidate Skill,
boot and AGENTS changes are proposals until independently accepted.
'''
    expected["vpm-consumer.toml.in"] = f'''# Generated example. Review and replace only the Relay distribution URL/revision.
# VibeVM 1.0.7 needs both explicit Git source roots; transitive Git tables are ignored.
[project]
name = "relay-guidance-consumer"
version = "0.0.0"
spec_format = "mixed"

[requires.packages]
"org.jresearch.ai/{name}" = {{ version = "={metadata['version']}", git = "REPLACE_WITH_SELECTED_RELAY_DISTRIBUTION_GIT_URL", rev = "REPLACE_WITH_IMMUTABLE_RELAY_DISTRIBUTION_COMMIT", auth = "none" }}
"{metadata['shared_coordinate']}" = {{ version = "={metadata['shared_version']}", git = "https://github.com/jrs-vibevm/org.jresearch.ai.development-governance.git", rev = "{metadata['shared_distribution_revision']}", auth = "none" }}
'''.encode()
    expected.update({"vpm/" + path: data for path, data in inventory(root / "guidance/dependency-closure").items()})
    expected["vpm/LICENSES.json"] = licenses_bytes
    expected["vpm/LICENSE"] = (root / "LICENSE").read_bytes()
    expected["vpm/README.md"] = f'''# Codex Relay {metadata['version']} guidance package

Generated source candidate for `org.jresearch.ai/{name}`. It describes the immutable pinned
Relay contract with accepted baseline `{metadata['contract_revision']}` and native shared requirement
`{metadata['shared_requirement']}`. The consumer selects its reviewed exact lock identity. `skill/PROVENANCE.json` binds every projected byte and authoring input.
Acceptance, package publication and consumer adoption remain separate.

Acquire this package by an explicitly selected immutable revision through the
supported VibeVM package interface identified by `skill/references/product/vibevm.json`. The generated sibling
`vpm-consumer.toml.in` shows both required immutable Git source roots; the native
package declares the semantic lower-bound edge, while 1.0.7 ignores transitive Git
source tables. Then explicitly project its Skill with
`vibe skill install --skill codex-relay --agent codex --scope project --yes`.
Read shared protocols from the consuming project lock and selected slot, as
described by `skill/references/shared-protocols.md`. Nested dependency slots are
frozen publisher closure evidence only; they never select consumer policy.
Ordinary Codex use reads the resulting files offline. See the source repository's
`docs/relay-guidance.md` for install, drift, update, rollback and removal evidence.
'''.encode()
    return expected


def build(root=ROOT, check=False):
    expected = assemble(root)
    output = root / 'guidance/artifacts'
    actual = inventory(output) if output.exists() else {}
    changed = sorted(name for name in actual.keys() | expected.keys()
                     if actual.get(name) != expected.get(name))
    if not check:
        unknown = sorted(actual.keys() - expected.keys())
        retired = [name for name in unknown if name.endswith((
            '/references/product/github-authority-v1.json', '/references/product/github-authority-v4.json'))]
        if set(unknown) != set(retired):
            raise ValueError('Preserve unexpected guidance artifacts: ' + ', '.join(unknown))
        for name in retired:
            prefix, relative = name.split('/references/', 1)
            provenance = json.loads(actual[prefix + '/PROVENANCE.json'])
            if provenance['files'].get('references/' + relative) != digest(actual[name]):
                raise ValueError('Retired managed artifact drift: ' + name)
        for name in retired:
            (output / name).unlink()
        materialize({name: expected[name] for name in changed if name in expected}, output)
    return {'guidance': ('FAIL' if changed else 'PASS') if check else 'GENERATED',
            'changed': changed, 'files': len(expected)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='compare committed artifacts without writing')
    args = parser.parse_args()
    report = build(check=args.check)
    print(json.dumps(report))
    return args.check and bool(report['changed'])


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (ValueError, OSError, KeyError, subprocess.SubprocessError) as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(1)
