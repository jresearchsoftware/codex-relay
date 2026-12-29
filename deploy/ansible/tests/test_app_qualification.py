"""Native Broker deployment preserves the independent App/key bindings."""
import json
from pathlib import Path
from ansible.parsing.dataloader import DataLoader
from ansible.template import Templar
import pytest
import yaml
ROOT = Path(__file__).resolve().parents[1]
TASKS = yaml.safe_load((ROOT/'roles/relay_native_github/tasks/main.yml').read_text())

@pytest.mark.parametrize('check', [False, True])
@pytest.mark.parametrize('managed', [False, True])
def test_broker_input_uses_exact_installed_source_and_separate_apps(check, managed):
    variables = dict(ansible_check_mode=check, relay_namespace='fixture', relay_release_commit='a'*40,
        relay_release_path='/opt/fixture/releases/'+'a'*40,
        relay_native_github_enabled=True, relay_native_github_default=False,
        relay_native_github_adopt_legacy=False, relay_native_github_users=['developer'],
        relay_app_server_manage=managed, relay_app_server_user='standard',
        relay_github_repository='example/project', relay_writer_app_id='101',
        relay_writer_app_installation_id='201', relay_writer_credential_key_file='/etc/fixture/writer-credentials/key',
        relay_reviewer_app_id='102', relay_reviewer_app_installation_id='202',
        relay_reviewer_credential_key_file='/etc/fixture/reviewer-credentials/key',
        relay_reviewer_repositories=['example/project'])
    data=Templar(loader=DataLoader(), variables=variables).template(TASKS[0]['ansible.builtin.command']['stdin'])
    if isinstance(data,str): data=json.loads(data)
    assert data['action']==('check' if check else 'apply')
    assert data['revision']=='a'*40 and data['source']==variables['relay_release_path']+'/reviewed-source'
    assert set(data['users'])==({'developer','standard'} if managed else {'developer'})
    assert data['apps']['writer']['appId']=='101' and data['apps']['reviewer']['appId']=='102'
    for role in ('writer','reviewer'):
        assert data['apps'][role]['repositories']==['example/project']
        assert data['apps'][role]['privateKeyFile']==variables[f'relay_{role}_credential_key_file']
    assert data['default'] is False and data['adoptLegacy'] is False

def test_broker_invocation_hides_input_and_surfaces_only_bounded_failures():
    call=TASKS[0]
    assert call['no_log'] is True and call['check_mode'] is False
    assert call['ansible.builtin.command']['argv'][:4]==['/usr/bin/python3','-I','-B','-c']
    assert call['ansible.builtin.command']['stdin_add_newline'] is False
    assert TASKS[1]['ansible.builtin.assert']['that']=='relay_native_github_result.rc == 0'
    assert 'NATIVE_GITHUB_[A-Z_]+' in TASKS[1]['ansible.builtin.assert']['fail_msg']
    assert 'retirementPending' in TASKS[2]['when']
