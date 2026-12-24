import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[1]
PRE_TASKS = yaml.safe_load((ROOT / 'site.yml').read_text())[1]['pre_tasks']
GATE = next(task for task in PRE_TASKS if task.get('ansible.builtin.include_tasks') == 'tasks/preflight-developer-github.yml')


def copy_qualification_tasks(destination):
    # Production fixes /usr/bin/node. A CI runner can supply the selected
    # Node version on PATH without installing it at that protected location.
    node = shutil.which('node')
    assert node, 'Node is required for the qualification fixture'
    tasks = (ROOT / 'tasks/preflight-developer-github.yml').read_text()
    destination.write_text(tasks.replace("'/usr/bin/node'", json.dumps(node)))
    return destination


@pytest.mark.parametrize(('direct', 'usable'), [(False, False), (True, False), (True, True)])
def test_effective_developer_capability_gates_activation(tmp_path, direct, usable):
    executable = shutil.which('ansible-playbook')
    if not executable:
        pytest.skip('Ansible unavailable')
    stage = tmp_path / 'stage'
    script = stage / 'release/reviewed-source/controller/src/developer-credential-qualification.mjs'
    script.parent.mkdir(parents=True)
    script.write_text(
        'if (!process.env.RELAY_CONSUMER_CONFIG.endsWith("/stage/consumer.json") || '
        'process.env.RELAY_REPOSITORY !== "example-org/example" || '
        'JSON.parse(process.argv[2]).developerPublication !== "github-native-v1" || process.argv[3] !== "install") process.exit(2);\n'
        + ('console.log("DEVELOPER_GITHUB_SERVICE_QUALIFIED");\n' if usable else
           'console.error("DEVELOPER_GITHUB_ISSUANCE_FAILED"); process.exitCode = 1;\n')
    )
    mode = tmp_path / 'mode'
    mode.write_text('writer\n')
    target = {'socketPath': '/run/example/control.sock', 'workspaceRoot': '/srv/example/work'}
    if direct:
        target['developerPublication'] = 'github-native-v1'
    qualification = copy_qualification_tasks(tmp_path / 'preflight-developer-github.yml')
    tasks = [
        {**GATE, 'ansible.builtin.include_tasks': str(qualification)},
        {'name': 'Activate synthetic desired route',
         'ansible.builtin.command': {'argv': ['/usr/bin/python3', '-c',
             'from pathlib import Path; import sys; Path(sys.argv[1]).write_text(sys.argv[2])',
             str(mode), 'developer\n' if direct else 'writer\n']}},
    ]
    playbook = tmp_path / 'play.yml'
    playbook.write_text(yaml.safe_dump([{'hosts': 'localhost', 'gather_facts': False, 'connection': 'local',
        'vars': {'relay_intent_stage_root': str(stage), 'relay_repository_app_server_targets': {'example-org/example': target},
                 'relay_deployment_profile': 'production', 'relay_production_operation_phase': 'apply',
                 'relay_app_server_manage': True, 'relay_app_server_control_socket': target['socketPath'],
                 'relay_upgrade_lifecycle_managed': False},
        'tasks': tasks}]))
    env = {**os.environ, 'ANSIBLE_LOCAL_TEMP': str(tmp_path / 'ansible-local'),
           'ANSIBLE_REMOTE_TEMP': str(tmp_path / 'ansible-remote'), 'ANSIBLE_NOCOLOR': '1'}
    result = subprocess.run([executable, '-i', 'localhost,', str(playbook)], env=env, cwd=tmp_path,
                            capture_output=True, text=True, timeout=30)
    if direct and not usable:
        assert result.returncode != 0
        assert 'DEVELOPER_GITHUB_ISSUANCE_FAILED' in result.stdout
        assert 'Activate synthetic desired route' not in result.stdout
    else:
        assert result.returncode == 0, result.stdout + result.stderr
    assert mode.read_text() == ('developer\n' if direct and usable else 'writer\n')
