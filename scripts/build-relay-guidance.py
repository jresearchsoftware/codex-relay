#!/usr/bin/env python3
"""Assemble the single VibeVM Relay package; frozen standalone history is inert."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / 'guidance/artifacts'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def json_bytes(value):
    return (json.dumps(value, indent=2, sort_keys=True) + '\n').encode()


def inventory(directory):
    if not directory.is_dir() or directory.is_symlink():
        raise ValueError(f'Expected ordinary guidance directory: {directory}')
    files = {}
    for path in sorted(directory.rglob('*')):
        if '__pycache__' in path.relative_to(directory).parts:
            continue
        if path.is_symlink():
            raise ValueError(f'Symlink in guidance input: {path}')
        if path.is_file():
            files[path.relative_to(directory).as_posix()] = path.read_bytes()
        elif not path.is_dir():
            raise ValueError(f'Non-ordinary guidance input: {path}')
    return files


def read_file(root, relative):
    path = root
    for part in Path(relative).parts:
        path /= part
        if path.is_symlink():
            raise ValueError(f'Symlink in guidance input: {path}')
    return path.read_bytes()


def materialize(files, destination):
    for name, data in files.items():
        path = destination / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


def assemble(root=ROOT):
    metadata = json.loads(read_file(root, 'guidance/source.json'))
    licenses = json.loads(read_file(root, 'guidance/licenses.json'))
    if (metadata['name'] != 'codex-relay' or licenses['version'] != metadata['version']
            or licenses['package'] != 'org.jresearch.ai/codex-relay'
            or licenses['license'] != 'MIT'):
        raise ValueError('Guidance/license identity mismatch')
    skill = inventory(root / 'packages/codex-relay/skill')
    if 'SKILL.md' not in skill or 'scripts/roles.py' not in skill:
        raise ValueError('Incomplete Native Skill')
    inputs = {f'packages/codex-relay/skill/{name}': digest(data) for name, data in skill.items()}
    for name in ('guidance/source.json', 'guidance/licenses.json', 'scripts/build-relay-guidance.py'):
        inputs[name] = digest(read_file(root, name))
    provenance = {**metadata, 'delivery_form': 'vpm', 'protocol_source': 'consumer-vibe-lock',
                  'generator': 'scripts/build-relay-guidance.py', 'source_files': inputs,
                  'files': {name: digest(data) for name, data in sorted(skill.items())}}
    skill['PROVENANCE.json'] = json_bytes(provenance)
    files = {'vpm/skill/' + name: data for name, data in skill.items()}
    files['vpm/vibe.toml'] = f'''# Generated source candidate; external publication is separately authorized.
[package]
group = "org.jresearch.ai"
name = "codex-relay"
version = "{metadata['version']}"
kind = "flow"
frozen = true
license = "MIT"
epoch = 1
description = "Portable Native Relay workflow and six model-neutral Codex roles"

[boot_snippet]
source = "vibevm/vibespecs/boot/codex-relay.md"
category = "flow"
link = "dynamic"

[requires.packages]
"{metadata['shared_coordinate']}" = "{metadata['shared_requirement']}"

[[skill]]
name = "codex-relay"
path = "skill"
agents = ["codex"]
include = ["SKILL.md", "LICENSE", "PROVENANCE.json", "references/**", "roles/**", "scripts/**"]
'''.encode()
    files['vpm/vibevm/vibespecs/boot/codex-relay.md'] = b'''# Codex Relay Native guidance

For owner-authorized Native work, read the versioned [Codex Relay Skill](../../../skill/SKILL.md)
and relevant references. Follow accepted consumer AGENTS/boot and local role overlays.
Availability adopts no policy and grants no execution, publication, review, merge,
closure, privilege or deployment authority. Unrelated work skips this route.
Original Controller/manual assignments retain their frozen guidance and recovery.
Producer candidates cannot replace independently accepted execution/review guidance.
'''
    # Native frozen closure is source-time Publisher proof, excluded from the thin public export.
    files.update({'vpm/' + name: data for name, data in inventory(root / 'guidance/dependency-closure').items()})
    files['vpm/LICENSE'] = read_file(root, 'LICENSE')
    files['vpm/LICENSES.json'] = json_bytes(licenses)
    files['vpm/README.md'] = f'''# Codex Relay {metadata['version']}

One VibeVM-only portable Native Skill and six thin model-neutral Codex roles.
Accepted development baseline: `{metadata['contract_revision']}`. This generated
candidate is not publication or consumer adoption. `skill/PROVENANCE.json` binds
all Skill bytes and authoring inputs. Consumer AGENTS and local authority remain.

Resolve this exact reviewed package and Shared Governance through VibeVM 1.0.12;
read `skill/references/installation.md`, then project Skill and its bundled roles.
Native VibeVM owns Skill projection; the same resolved Skill's role script covers
its missing Codex-role projection. Verify discovery in a fresh supported session.
No runtime, deployment, credential or Settings operation occurs on installation.
'''.encode()
    files['vpm-consumer.toml.in'] = f'''# Synthetic example: merge reviewed roots into consumer config; never overwrite it.
[project]
name = "native-relay-consumer"
version = "0.0.0"
spec_format = "mixed"

[requires.packages]
"org.jresearch.ai/codex-relay" = {{ version = "={metadata['version']}", git = "REPLACE_WITH_REVIEWED_RELAY_DISTRIBUTION_URL", rev = "REPLACE_WITH_IMMUTABLE_DISTRIBUTION_COMMIT", auth = "none" }}
"{metadata['shared_coordinate']}" = {{ version = "={metadata['shared_version']}", git = "https://github.com/jrs-vibevm/org.jresearch.ai.development-governance.git", rev = "{metadata['shared_distribution_revision']}", auth = "none" }}
'''.encode()
    return files


def build(root=ROOT, check=False):
    expected = assemble(root)
    output = root / 'guidance/artifacts'
    actual = {'vpm/' + name: data for name, data in inventory(output / 'vpm').items()} if (output / 'vpm').exists() else {}
    template = output / 'vpm-consumer.toml.in'
    if template.exists():
        actual['vpm-consumer.toml.in'] = template.read_bytes()
    changed = sorted(name for name in actual.keys() | expected.keys() if actual.get(name) != expected.get(name))
    if not check:
        unknown = set(actual) - set(expected)
        if unknown:
            raise ValueError('Preserve unexpected current VPM files: ' + ', '.join(sorted(unknown)))
        materialize({name: expected[name] for name in changed}, output)
    return {'guidance': ('FAIL' if changed else 'PASS') if check else 'GENERATED',
            'delivery': 'VibeVM only', 'changed': changed, 'files': len(expected)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    try:
        report = build(check=args.check)
        print(json.dumps(report))
        return int(args.check and bool(report['changed']))
    except (OSError, ValueError, KeyError) as error:
        print(str(error), file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
