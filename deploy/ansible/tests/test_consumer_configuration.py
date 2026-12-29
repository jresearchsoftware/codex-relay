"""Render the minimal Native consumer snapshot without credential material."""
import json
from pathlib import Path
import sys
from ansible.parsing.dataloader import DataLoader
from ansible.template import Templar
import yaml
ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'deploy'))
import config
ANSIBLE=ROOT/'deploy/ansible'

def test_runtime_config_and_app_key_roots_have_explicit_separate_access():
    tasks=yaml.safe_load((ANSIBLE/'roles/relay_runtime/tasks/main.yml').read_text())
    dirs=next(t for t in tasks if t['name']=='Create the protected Native installation namespaces')['loop']
    by_path={d['path']:d for d in dirs}
    assert by_path['{{ relay_config_root }}']['mode']=='0751'
    assert by_path['{{ relay_writer_credential_root }}']['mode']=='0700'
    assert by_path['{{ relay_reviewer_credential_root }}']['mode']=='0750'
    assert by_path['{{ relay_reviewer_credential_root }}']['group']=='{{ relay_reviewer_group }}'

def test_compiled_snapshot_renders_only_native_refresh_and_app_identity_inputs():
    tasks=yaml.safe_load((ANSIBLE/'roles/relay_runtime/tasks/main.yml').read_text())
    copy=next(t for t in tasks if t['name']=='Install Native repository and paired refresh configuration')['ansible.builtin.copy']
    for path in [ROOT/'deploy/example.json',*sorted((ROOT/'deploy/examples').glob('*.json'))]:
        value=config.load(path,ROOT)
        variables=config.compile_inputs(value)
        rendered=Templar(loader=DataLoader(),variables=variables).template(copy['content'])
        if isinstance(rendered,str):rendered=json.loads(rendered)
        assert rendered==variables['relay_native_consumer']
        assert rendered['repository']==value['consumer']['repository']
        for retired in ('paths','executionSlots','defaultProfile','routingWorkflow','recoveryWorkflow','writerIdentity'):
            assert retired not in rendered
        assert copy['mode']=='0600' and copy['owner']=='root'
