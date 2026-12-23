#!/usr/bin/env python3
"""Install and read back Standard on a fresh disposable systemd TEST runner."""
import argparse
import json
import os
from pathlib import Path
import pwd
import shutil
import subprocess
import sys
import tempfile
import time

import yaml

from qualify_codex_cli import REPO, install_official_codex

ANSIBLE = REPO / 'deploy/ansible'
NAMESPACE = 'relay-standard-test'
RUNNER = NAMESPACE + '-runner'
INSTALL_ROOT = Path('/opt', NAMESPACE)


def run(command, *, timeout=120, **kwargs):
    return subprocess.run(command, check=True, text=True, timeout=timeout, **kwargs)


def install_and_probe(binary, node):
    if os.geteuid() != 0:
        raise SystemExit('Installed Standard qualification requires root in disposable TEST')
    unit = NAMESPACE + '-app-server.service'
    proxy = NAMESPACE + '-app-server-control.service'
    socket = NAMESPACE + '-app-server-control.socket'
    control_root = Path('/run', NAMESPACE + '-app-server')
    state = Path('/var/lib', NAMESPACE)
    config = Path('/etc', NAMESPACE)
    install = INSTALL_ROOT / 'bin/codex'
    if any(os.path.lexists(path) for path in [INSTALL_ROOT, state, config, control_root,
            Path('/etc/systemd/system', unit), Path('/etc/systemd/system', proxy),
            Path('/etc/systemd/system', socket), Path('/etc/tmpfiles.d', NAMESPACE + '-app-server.conf')]):
        raise SystemExit('Installed Standard qualification requires a fresh disposable TEST runner')
    install.parent.mkdir(parents=True, mode=0o755)
    shutil.copyfile(binary, install)
    install.chmod(0o755)
    expected_version = yaml.safe_load((ANSIBLE / 'group_vars/all.yml').read_text())['relay_codex_cli_version']
    version = run([str(install), '--version'], capture_output=True).stdout.strip()
    if version != 'codex-cli ' + expected_version:
        raise SystemExit(f'Unexpected selected Codex release: {version}')
    head = run(['git', '-c', f'safe.directory={REPO}', 'rev-parse', 'HEAD'],
               cwd=REPO, capture_output=True).stdout.strip()
    print(head, version, flush=True)

    payload = {
        'unit': unit, 'proxyUnit': proxy, 'socketUnit': socket, 'socketActive': True,
        'user': '{{ relay_app_server_user }}', 'home': '{{ relay_app_server_home }}',
        'codexHome': '{{ relay_app_server_codex_home }}',
        'requirements': '{{ relay_app_server_requirements_file }}',
        'alternatives': '{{ relay_app_server_alternatives_root }}',
        'controlSocket': '{{ relay_app_server_control_socket }}',
        'nativeSocket': '{{ relay_app_server_native_socket }}',
        'binary': str(install), 'node': str(node),
        'clientModule': str(REPO / 'controller/src/app-server-connection.mjs'),
    }
    # Keep real service, requirements, namespaces, account and fingerprint tasks.
    # The runner account and work group are the installer's synthetic prerequisites.
    payload_file = INSTALL_ROOT / 'probe.json'
    play = [{'hosts': 'localhost', 'gather_facts': False, 'vars': {
        'relay_namespace': NAMESPACE, 'relay_install_root': str(INSTALL_ROOT),
        'relay_config_root': str(config), 'relay_state_root': str(state),
        'relay_codex_binary_path': str(install), 'relay_codex_install_dir': str(install.parent),
        'relay_codex_work_group': NAMESPACE + '-work',
        'relay_general_runner_user': RUNNER, 'relay_dispatch_user': RUNNER,
        'relay_app_server_probe_payload': payload,
    }, 'tasks': [
        {'ansible.builtin.group': {'name': '{{ relay_codex_work_group }}', 'system': True}},
        {'ansible.builtin.user': {'name': RUNNER, 'system': True, 'create_home': False}},
        {'ansible.builtin.file': {'path': '{{ item }}', 'state': 'directory', 'mode': '0755'},
         'loop': [str(config), str(state)]},
        {'ansible.builtin.include_role': {'name': 'relay_codex_runtime', 'tasks_from': 'app-server.yml'}},
        {'ansible.builtin.copy': {'content': '{{ relay_app_server_probe_payload | to_json }}',
                                  'dest': str(payload_file), 'mode': '0600'}},
    ]}]
    try:
        # The role resolves its installer helper relative to the real playbook directory.
        with tempfile.NamedTemporaryFile(mode='w', dir=ANSIBLE, suffix='.yml') as fixture:
            yaml.safe_dump(play, fixture)
            fixture.flush()
            run([str(Path(sys.executable).with_name('ansible-playbook')), '-i', 'localhost,', '-c', 'local',
                 '-e', 'ansible_python_interpreter=' + sys.executable, fixture.name], cwd=ANSIBLE)
        run(['/bin/systemctl', 'daemon-reload'])
        run(['/bin/systemctl', 'start', unit, socket])
        payload = json.loads(payload_file.read_text())
        sys.path.insert(0, str(REPO / 'deploy'))
        import app_server_adoption

        deadline = time.monotonic() + 30
        try:
            while True:
                try:
                    proof = app_server_adoption.capture({**payload, '_probeDeadline': deadline})
                    break
                except (OSError, ValueError, subprocess.SubprocessError):
                    if time.monotonic() >= deadline:
                        raise
                    time.sleep(0.5)
        except (OSError, ValueError, subprocess.SubprocessError):
            run(['/bin/journalctl', '--no-pager', '-n', '30', '-u', unit, '-u', proxy])
            raise
        uid = pwd.getpwnam(payload['user']).pw_uid
        print('INSTALLED_STANDARD_APP_SERVER_PASS=' + json.dumps({
            'unit': unit, 'user': payload['user'], 'serviceUid': uid, 'commandUid': uid,
            'nativePid': proof['native']['pid'], 'defaultPermissions': proof['endpoint']['defaultPermissions'],
            'codexHome': proof['endpoint']['codexHome'], 'requirements': proof['endpoint']['requirements'],
            'controlSocket': payload['controlSocket'], 'version': version,
        }, sort_keys=True), flush=True)
    finally:
        subprocess.run(['/bin/systemctl', 'stop', socket, proxy, unit], check=False, timeout=45)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--disposable-test', action='store_true', required=True)
    parser.add_argument('--installed-stage', nargs=2, type=Path, metavar=('BINARY', 'NODE'))
    args = parser.parse_args()
    if args.installed_stage:
        install_and_probe(*args.installed_stage)
        return
    if os.geteuid() == 0:
        raise SystemExit('Download the official release as the ordinary TEST runner user')
    node = shutil.which('node')
    if not node:
        raise SystemExit('Node is required for the App Server control RPC')
    variables = yaml.safe_load((ANSIBLE / 'group_vars/all.yml').read_text())
    with tempfile.TemporaryDirectory(prefix='relay-installed-standard-') as temporary:
        binary, _, _ = install_official_codex(Path(temporary), variables)
        run(['sudo', '-n', '/usr/bin/env', '-i', 'HOME=/root', 'PATH=/usr/bin:/bin', 'LC_ALL=C.UTF-8',
             sys.executable, '-B', str(Path(__file__).resolve()), '--disposable-test',
             '--installed-stage', str(binary.resolve(strict=True)), node], timeout=180)


if __name__ == '__main__':
    main()
