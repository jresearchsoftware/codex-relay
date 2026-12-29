#!/usr/bin/env python3
"""Exercise the VibeVM-only delivery in a clean non-Relay fixture; no model turns."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import tomllib

ROOT = Path(__file__).resolve().parents[1]


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def files(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob('*')
            if p.is_file() and '__pycache__' not in p.parts}


def materialize(inventory, root):
    for name, data in inventory.items():
        p = root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)


def qualify(vibe, keep=None):
    pin = json.loads((ROOT / 'toolchain/vibevm-development.json').read_bytes())
    require(hashlib.sha256(vibe.read_bytes()).hexdigest() == pin['linux_x86_64_musl_binary']['sha256'],
            'VibeVM differs from the development pin')
    with tempfile.TemporaryDirectory(prefix='relay-native-delivery-') as temporary:
        scratch = Path(temporary)
        project = keep.absolute() if keep else scratch / 'consumer'
        project.mkdir()
        registry = project / 'fixture-registry' if keep else scratch / 'registry'
        spec = importlib.util.spec_from_file_location('relay_native_qualification', ROOT / 'scripts/qualify-vibevm.py')
        qualification = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(qualification)
        package = qualification.public_export(ROOT)
        materialize(package, registry / 'org.jresearch.ai/codex-relay/v13.0.0')
        shared_version = qualification.VERSION
        shared = files(ROOT / qualification.SLOT)
        shared.pop('.vibe-slot.toml')
        materialize(shared, registry / ('org.jresearch.ai/development-governance/v' + shared_version))
        env = {k: v for k, v in os.environ.items() if k in ('PATH', 'LANG', 'LC_ALL', 'SYSTEMROOT', 'WINDIR')}
        for name, folder in (('HOME','home'), ('VIBE_SETTINGS','settings'), ('XDG_CONFIG_HOME','config'), ('XDG_CACHE_HOME','cache')):
            path = scratch / folder
            path.mkdir()
            env[name] = str(path)
        env.update(VIBE_NO_DEFAULT_REGISTRY='1', GIT_TERMINAL_PROMPT='0', GIT_CONFIG_NOSYSTEM='1',
                   VIBEVM_USER_CONFIG=str(scratch / 'settings/config.toml'), PYTHONDONTWRITEBYTECODE='1')
        tool_version = subprocess.check_output([str(vibe), '--version'], env=env, text=True).strip()
        require(tool_version == 'vibe ' + pin['version'], 'VibeVM version differs from the development pin')
        reports = []

        def run(label, command, ok=True):
            result = subprocess.run(command, cwd=project, env=env, text=True, capture_output=True, timeout=120)
            reports.append({'case': label, 'exit': result.returncode})
            require((result.returncode == 0) == ok, label + ':\n' + result.stdout[-5000:] + result.stderr[-5000:])
            return result

        def native(label, *args, ok=True):
            return run(label, [str(vibe), '--offline', '--json', *args], ok)

        def role(label, operation='install', *args, ok=True):
            return run(label, [sys.executable, '.agents/skills/codex-relay/scripts/roles.py', operation,
                               '--project', str(project), *args], ok)

        def select(version):
            (project / 'vibe.toml').write_text(f'''[project]
name = "clean-native-consumer"
version = "0.0.0"
spec_format = "mixed"
[requires.packages]
"flow:org.jresearch.ai/codex-relay" = {{ version = "={version}", link = "dynamic" }}
"org.jresearch.ai/development-governance" = "={shared_version}"
[[registry]]
name = "fixture"
url = {json.dumps(registry.as_uri())}
auth = "none"
''')

        policy = b'# Consumer policy\r\nLanguage is local; owner alone merges.\r\n'
        (project / 'AGENTS.md').write_bytes(policy)
        (project / '.codex/agents').mkdir(parents=True)
        (project / '.codex/agents/local.toml').write_text('name = "local"\n')
        (project / '.codex/config.toml').write_text('model = "consumer-profile"\n')
        select('13.0.0')
        native('clean-install', 'install', '--no-default-registry', '--assume-yes')
        selected_shared, = [p for p in tomllib.loads((project / 'vibe.lock').read_text())['package']
                            if p['name'] == 'development-governance']
        require(selected_shared['version'] == shared_version
                and selected_shared['content_hash'] == qualification.TREE_HASH,
                'Delivery fixture did not resolve the reviewed active Shared selection')
        native('skill-plan', 'skill', 'install', '--skill', 'codex-relay', '--agent', 'codex', '--scope', 'project', '--dry-run')
        native('skill-install', 'skill', 'install', '--skill', 'codex-relay', '--agent', 'codex', '--scope', 'project', '--yes')
        before = files(project)
        role('role-plan', 'install', '--diff')
        require(files(project) == before, 'Role plan mutated fixture')
        role('role-install', 'install', '--apply')
        role('role-status', 'status')
        require(not (project / 'docs/codex').exists(), 'Fixture unexpectedly needs Relay development files')
        require(policy in (project / 'AGENTS.md').read_bytes(), 'VibeVM lost consumer policy bytes')
        expected = files(project / '.agents/skills/codex-relay')
        require(expected == {p.removeprefix('skill/'): v for p, v in package.items() if p.startswith('skill/')},
                'Native Skill differs from resolved package')
        native('repeat-install', 'install', '--no-default-registry', '--assume-yes')
        native('repeat-skill', 'skill', 'install', '--skill', 'codex-relay', '--agent', 'codex', '--scope', 'project', '--yes')
        require(not json.loads(role('repeat-roles', 'install', '--apply').stdout)['changes'], 'Repeat roles changed files')
        # Missing role is diagnosed without interpreting status as actual discovery.
        developer = project / '.codex/agents/developer.toml'
        accepted = developer.read_bytes()
        developer.unlink()
        role('missing-role-status', 'status', ok=False)
        snapshot = files(project)
        role('missing-owned-role-refused', 'install', '--apply', ok=False)
        require(files(project) == snapshot, 'Missing role caused partial mutation')
        developer.write_bytes(accepted)
        developer.write_bytes(accepted + b'# local edit\n')
        snapshot = files(project)
        role('owned-edit-install-refused', 'install', '--apply', ok=False)
        role('owned-edit-remove-refused', 'remove', '--apply', ok=False)
        require(files(project) == snapshot, 'Role conflict changed local files')
        developer.write_bytes(accepted)
        # Deliberate native update and rollback use different synthetic frozen versions.
        updated = dict(package)
        updated['vibe.toml'] = updated['vibe.toml'].replace(b'13.0.0', b'13.1.0')
        for name in list(updated):
            if name.startswith('skill/roles/'):
                updated[name] += b'# synthetic lifecycle update\n'
        provenance = json.loads(updated['skill/PROVENANCE.json'])
        provenance['version'] = '13.1.0'
        provenance['files'] = {name.removeprefix('skill/'): hashlib.sha256(data).hexdigest()
                               for name, data in updated.items() if name.startswith('skill/') and name != 'skill/PROVENANCE.json'}
        updated['skill/PROVENANCE.json'] = (json.dumps(provenance, indent=2, sort_keys=True) + '\n').encode()
        materialize(updated, registry / 'org.jresearch.ai/codex-relay/v13.1.0')
        for label, version in (('update','13.1.0'), ('rollback','13.0.0')):
            # Unproject with the still-selected provider; VibeVM owns this boundary.
            native(label + '-skill-remove', 'skill', 'uninstall', '--skill', 'codex-relay', '--agent', 'codex', '--scope', 'project', '--yes')
            select(version)
            native(label, 'update', 'org.jresearch.ai/codex-relay', '--assume-yes')
            native(label + '-skill', 'skill', 'install', '--skill', 'codex-relay', '--agent', 'codex', '--scope', 'project', '--yes')
            role(label + '-roles', 'install', '--apply')
            role(label + '-status', 'status')
        require(developer.read_bytes() == accepted, 'Rollback did not restore exact selected roles')
        role('remove-roles', 'remove', '--apply')
        # Exact two-role kit migration and edited-copy conflict preservation.
        for name in ('coordinator', 'developer'):
            shutil.copyfile(ROOT / 'deploy/examples/consumer-roles/.codex/agents' / (name + '.toml'),
                            project / '.codex/agents' / (name + '.toml'))
        role('kit-366-plan', 'install', '--migrate-366', '--diff')
        role('kit-366-migrate', 'install', '--migrate-366', '--apply')
        role('kit-366-repeat', 'install', '--migrate-366', '--apply')
        role('remove-migrated-roles', 'remove', '--apply')
        (project / '.codex/agents/developer.toml').write_bytes(accepted + b'# local adapter\n')
        snapshot = files(project)
        role('modified-kit-conflict', 'install', '--migrate-366', '--apply', ok=False)
        require(files(project) == snapshot, 'Modified kit was overwritten')
        (project / '.codex/agents/developer.toml').unlink()
        native('skill-remove', 'skill', 'uninstall', '--skill', 'codex-relay', '--agent', 'codex', '--scope', 'project', '--yes')
        native('package-remove', 'uninstall', 'org.jresearch.ai/codex-relay', '--assume-yes')
        require((project / '.codex/agents/local.toml').read_text() == 'name = "local"\n', 'Additional role changed')
        require((project / '.codex/config.toml').read_text() == 'model = "consumer-profile"\n', 'Consumer profile changed')
        if keep:
            # Retain actual supported installation outputs and their local provider,
            # not the removed terminal lifecycle state or relocated absolute metadata.
            select('13.0.0')
            native('retained-install', 'install', '--no-default-registry', '--assume-yes')
            native('retained-skill', 'skill', 'install', '--skill', 'codex-relay', '--agent', 'codex', '--scope', 'project', '--yes')
            role('retained-roles', 'install', '--apply')
            role('retained-status', 'status')
            # The preservation assertion above uses a synthetic consumer profile.
            # A retained runtime fixture explicitly requests this Task's profile.
            (project / '.codex/config.toml').write_text(
                'model = "gpt-6.1-sol"\nmodel_reasoning_effort = "xhigh"\n')
            (project / '.gitignore').write_text('.vibe/\n**/__pycache__/\n')
            run('retained-git-init', ['git', 'init', '--initial-branch=main'])
            run('retained-git-add', ['git', 'add', '.'])
            run('retained-git-commit', ['git', '-c', 'user.name=Native fixture',
                '-c', 'user.email=fixture@example.invalid', 'commit', '-m', 'Retain the resolved Native fixture'])
        return {'delivery': 'PASS', 'runtime': tool_version, 'package': 'org.jresearch.ai/codex-relay@13.0.0',
                'shared_version': selected_shared['version'], 'shared_tree_hash': selected_shared['content_hash'],
                'fixture': 'clean non-Relay project; no Relay development docs', 'cases': reports,
                'role_discovery': 'UNAVAILABLE: supported fresh fixture session launch/discovery interface absent',
                'requested_profile': 'gpt-6.1-sol/xhigh', 'actual_child_profile': 'UNAVAILABLE',
                'model_delegation_review_handoff': 'UNVERIFIED; structural/lifecycle tests do not establish this'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--vibe', type=Path, required=True)
    parser.add_argument('--keep-fixture', type=Path)
    args = parser.parse_args()
    print(json.dumps(qualify(args.vibe.absolute(), args.keep_fixture), sort_keys=True))


if __name__ == '__main__':
    main()
