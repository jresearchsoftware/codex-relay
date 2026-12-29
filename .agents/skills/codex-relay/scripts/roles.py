#!/usr/bin/env python3
"""Plan/apply six Codex role files from this project's VibeVM-resolved Relay Skill."""
import argparse
import difflib
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
import tomllib

ROLES = ('project_manager', 'coordinator', 'developer', 'reviewer', 'architect', 'bigboss')
RECEIPT = '.codex/.codex-relay-roles.json'
KIT_366 = {
    'coordinator': '49a17333d0006b31e9f867910e8f22ded5573165d99987142c8ec00d4b3851d2',
    'developer': 'ae1e295aa428b63c78f1b9b78ccc691376b9b06bf30f88b80e2f2078274f86db',
}
# Generated from the accepted producer baseline; never inferred from role names.
RELAY_BASELINE = {'project_manager': '6269781a4cc66fed32b8f58b74dae4e8e9dd36cc656e38ca07fca23223e642b3', 'coordinator': 'be5e3343d362fc6be72e75078c29f2ff0c70e71421b84db42f39e32e21b1fa02', 'developer': 'cd7cebcba2bd43f9815c65dec047dd4e53b1b8f9a34b5550ab19e72bb96d39dd', 'reviewer': 'fe0f7767d189e7f6f82df4c99b2b6bc8a688280aef445b9d577bc6c8c29b2e28', 'architect': 'b250cbcc00d020c1704a35424c4fc880b0a7f65c62900a72690918a6f1063004', 'bigboss': '5ad660e5c2e49b2c29cb57ee59a89118fd15660dff158e356016c96a884b51eb'}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encoded(value):
    return (json.dumps(value, indent=2, sort_keys=True) + '\n').encode()


def ordinary(path):
    path = path.absolute()
    for node in (path, *path.parents):
        if node.is_symlink():
            raise ValueError(f'Link in role projection path: {node}')
        if node.exists():
            info = node.lstat()
            if getattr(info, 'st_file_attributes', 0) & 0x400 or not (
                    stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode)):
                raise ValueError(f'Non-ordinary role projection path: {node}')
    return Path(os.path.abspath(path))


def source_files(project, source):
    """Use the selected native lock/slot, never discover a different provider."""
    ordinary(project)
    ordinary(source)
    lock = tomllib.loads(ordinary(project / 'vibe.lock').read_text())
    selected = [p for p in lock.get('package', [])
                if p.get('group') == 'org.jresearch.ai' and p.get('name') == 'codex-relay']
    if len(selected) != 1:
        raise ValueError('Missing or ambiguous resolved Relay package')
    package = selected[0]
    version = package['version']
    if not re.fullmatch(r'\d+\.\d+\.\d+', version):
        raise ValueError('Invalid resolved Relay version')
    slot = project / 'vibevm/vibedeps/org.jresearch.ai.codex-relay' / version
    marker = tomllib.loads(ordinary(slot / '.vibe-slot.toml').read_text())
    if (not re.fullmatch(r'sha256:[a-f0-9]{64}', str(package.get('content_hash', '')))
            or marker.get('source_hash') != package.get('content_hash')):
        raise ValueError('Relay lock/slot identity mismatch; restore reviewed VibeVM state')
    manifest = tomllib.loads(ordinary(slot / 'vibe.toml').read_text())
    if manifest.get('package', {}).get('version') != version:
        raise ValueError('Relay slot manifest version mismatch')
    raw = ordinary(source / 'PROVENANCE.json').read_bytes()
    if raw != ordinary(slot / 'skill/PROVENANCE.json').read_bytes():
        raise ValueError('Skill differs from resolved Relay package')
    provenance = json.loads(raw)
    if (provenance.get('name') != 'codex-relay' or provenance.get('version') != version
            or provenance.get('delivery_form') != 'vpm'):
        raise ValueError('Unsupported resolved Relay Skill identity')
    files = {}
    for role in ROLES:
        relative = f'roles/{role}.toml'
        data = ordinary(source / relative).read_bytes()
        selected_data = ordinary(slot / 'skill' / relative).read_bytes()
        if data != selected_data or provenance['files'].get(relative) != digest(data):
            raise ValueError(f'Resolved role source drift: {role}')
        definition = tomllib.loads(data.decode())
        if set(definition) != {'name', 'description', 'developer_instructions'} or definition['name'] != role:
            raise ValueError(f'Unexpected role definition: {role}')
        files[f'.codex/agents/{role}.toml'] = data
    return version, files


def project_roles(project, source, command, apply=False, diff=False,
                  migrate_366=False, migrate_relay=False):
    project, source = ordinary(project), ordinary(source)
    version, desired = source_files(project, source)
    receipt_path = ordinary(project / RECEIPT)
    old = json.loads(receipt_path.read_bytes()) if receipt_path.exists() else None
    if old is not None:
        if (not isinstance(old, dict) or set(old) != {'schema', 'package', 'version', 'files'}
                or type(old.get('schema')) is not int or old.get('schema') != 1
                or old.get('package') != 'org.jresearch.ai/codex-relay'
                or not isinstance(old.get('files'), dict)
                or set(old.get('files', {})) != set(desired)
                or not all(isinstance(h, str) and re.fullmatch('[a-f0-9]{64}', h)
                           for h in old['files'].values())):
            raise ValueError('Invalid six-role ownership receipt')
    changes, conflicts, missing = [], [], []
    removing = command == 'remove'
    for relative, data in desired.items():
        path = ordinary(project / relative)
        current = path.read_bytes() if path.exists() else None
        role = path.stem
        if current is None:
            missing.append(role)
        if old is not None:
            if current is None or digest(current) != old['files'][relative]:
                conflicts.append(f'Owned role missing or locally changed: {role}')
        elif current is not None and current != data:
            allowed = (migrate_366 and KIT_366.get(role) == digest(current)) or (
                migrate_relay and RELAY_BASELINE.get(role) == digest(current))
            if not allowed:
                conflicts.append(f'Unowned role conflict: {role}; preserve and reconcile local files')
        if removing and old is None:
            continue
        after = None if removing else data
        if current != after:
            changes.append((relative, current, after))
    report = {'package': 'org.jresearch.ai/codex-relay', 'version': version,
              'operation': command, 'applied': False,
              'changes': [name for name, _, _ in changes],
              'missing_roles': missing, 'conflicts': conflicts,
              'runtime_role_discovery': 'UNVERIFIED; requires a fresh supported Codex session'}
    if command == 'status':
        report['owned'] = old is not None
        report['matches_selected'] = old is not None and not conflicts and not changes
        return report
    if conflicts:
        raise ValueError('; '.join(conflicts))
    next_receipt = None if removing else encoded({
        'schema': 1, 'package': 'org.jresearch.ai/codex-relay', 'version': version,
        'files': {name: digest(data) for name, data in desired.items()}})
    current_receipt = receipt_path.read_bytes() if receipt_path.exists() else None
    if current_receipt != next_receipt:
        changes.append((RECEIPT, current_receipt, next_receipt))
        report['changes'].append(RECEIPT)
    if diff:
        report['diff'] = ''.join(''.join(difflib.unified_diff(
            (before or b'').decode().splitlines(True), (after or b'').decode().splitlines(True),
            fromfile=name, tofile=name)) for name, before, after in changes)
    if apply:
        # All paths and conflicts are preflighted before the first write.
        # Each replace is atomic; interruption recovery retains the previous receipt.
        for name, _, data in changes:
            path = ordinary(project / name)
            if data is None:
                path.unlink()
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
                    temporary = Path(stream.name)
                    stream.write(data)
                try:
                    os.replace(temporary, path)
                finally:
                    temporary.unlink(missing_ok=True)
        report['applied'] = True
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=('install', 'status', 'remove'))
    parser.add_argument('--project', type=Path, default=Path('.'))
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--diff', action='store_true')
    parser.add_argument('--migrate-366', action='store_true')
    parser.add_argument('--migrate-relay', action='store_true')
    args = parser.parse_args()
    try:
        report = project_roles(args.project.absolute(), Path(__file__).absolute().parents[1],
                               args.command, args.apply, args.diff,
                               args.migrate_366, args.migrate_relay)
        print(json.dumps(report, sort_keys=True))
        return int(bool(report.get('conflicts')) or (
            args.command == 'status' and not report['matches_selected']))
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(str(error), file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
