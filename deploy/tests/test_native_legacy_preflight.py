"""Real protected Broker preview inside a rootless, private synthetic root."""
import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
SCENARIOS = ['clean', 'adoption-omitted', 'writer-order', 'primary', 'supplementary',
    'lease:active.lease.json', 'lease:active.lease.json.retirement', 'lease:.hidden.lease-pending',
    'state-missing', 'state-unreadable', 'passwd-unreadable', 'group-unreadable',
    'drift-lease', 'drift-primary', 'drift-supplementary', 'rollback-clean', 'rollback-lease']


@pytest.mark.parametrize('scenario', SCENARIOS)
def test_native_preflight_checks_real_broker_adoption_without_mutation(tmp_path, scenario):
    if not shutil.which('unshare') or not Path('/usr/sbin/chroot').is_file():
        pytest.skip('private user/mount namespace and chroot tools required')
    namespace = ['unshare'] + ([] if os.geteuid() == 0 else ['--user', '--map-root-user'])
    namespace += ['--mount', '--propagation', 'private']
    probe = subprocess.run([*namespace, 'true'], capture_output=True)
    if probe.returncode:
        pytest.skip('private mapped-root mount namespace unavailable')
    fs = tmp_path / 'fs'
    for path in ['usr/bin', 'usr/lib', 'usr/share', 'usr/local/bin', 'lib', 'lib64',
                 'etc', 'var/lib', 'opt', 'run/lock', 'source']:
        (fs / path).mkdir(parents=True, exist_ok=True, mode=0o755)
    shutil.copytree(ROOT / 'deploy', fs / 'source/deploy',
        ignore=shutil.ignore_patterns('tests', '__pycache__'))
    shutil.copyfile(ROOT / 'deploy/tests/fixtures/native_legacy_preflight.py', fs / 'run-fixture.py')
    (fs / 'private-fixture').write_text('synthetic-only')
    defaults = yaml.safe_load((ROOT / 'deploy/ansible/group_vars/all.yml').read_text())
    (fs / 'defaults.json').write_text(json.dumps({key: defaults[key] for key in [
        'relay_codex_cli_version', 'relay_codex_installer_url',
        'relay_runner_package_version', 'relay_runner_package_sha256']}))
    for path in [fs, *fs.rglob('*')]:
        if not path.is_symlink():
            path.chmod(0o755 if path.is_dir() else 0o644)
    # The only host resources mounted into the child are read-only public
    # executables/libraries. All paths checked by the lifecycle are private,
    # owned by mapped root, including the copied selected source.
    command = [*namespace, '/bin/bash', '-ec',
        'for item in /usr/bin /usr/lib /usr/share /lib /lib64; do '
        'mount --bind "$item" "$1$item"; mount -o remount,bind,ro "$1$item"; done\n'
        'exec /usr/sbin/chroot "$1" /usr/bin/python3 -I /run-fixture.py "$2"',
        'native-legacy-preflight-fixture', str(fs), scenario]
    result = subprocess.run(command, capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr
    observed = json.loads(result.stdout)
    assert observed == {'scenario': scenario, 'protectedRoot': True, 'preflight': 'real',
        'accounts': 'files-only-NSS', 'previewMutation': False,
        'executionDriftRechecked': scenario.startswith('drift-')}
