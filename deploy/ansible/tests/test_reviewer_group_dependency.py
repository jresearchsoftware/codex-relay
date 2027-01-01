"""The independent Reviewer App key group precedes its protected directories."""
import os
from pathlib import Path
import shutil
import stat
import tempfile
import subprocess
import pytest
import yaml
ROOT=Path(__file__).resolve().parents[1]
TASKS=yaml.safe_load((ROOT/'roles/relay_runtime/tasks/main.yml').read_text())

def run_play(directory, tasks, values, check=False):
    play = directory / 'test.yml'
    defaults = yaml.safe_load((ROOT / 'group_vars/all.yml').read_text())
    play.write_text(yaml.safe_dump([{'hosts':'localhost', 'connection':'local',
        'gather_facts':False, 'vars':{**defaults, **values}, 'tasks':tasks}]))
    return subprocess.run(['ansible-playbook','-i','localhost,',str(play), *(['--check'] if check else [])],
        env={**os.environ,'ANSIBLE_NOCOLOR':'1','ANSIBLE_CONFIG':str(ROOT/'ansible.cfg')},
        capture_output=True,text=True,timeout=120)

def test_reviewer_group_is_created_before_key_ownership_without_rust_service():
    names=[t['name'] for t in TASKS]
    assert names.index('Retain the independent Reviewer App credential identity') < names.index('Create the protected Native installation namespaces')
    assert names.index('Retain the non-login Reviewer App credential owner') < names.index('Provision only an explicitly configured Reviewer App key')
    assert not any('systemd' in key for task in TASKS for key in task)

@pytest.mark.skipif(os.name!='posix' or os.geteuid()!=0 or not shutil.which('ansible-playbook'),reason='native root Ansible fixture required')
def test_runtime_directories_preserve_children_and_reconcile_real_modes_idempotently():
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        values={key:str(root/name) for key,name in [('relay_install_root','install'),('relay_config_root','config'),('relay_state_root','state'),('relay_runtime_root','runtime'),('relay_log_root','logs'),('relay_reviewer_credential_root','config/reviewer-credentials'),('relay_writer_credential_root','config/writer-credentials')]}
        values['relay_reviewer_group']='nogroup'
        state=root/'state';state.mkdir();child=state/'existing-operation';child.write_text('preserved');child.chmod(0o600)
        before=child.stat()
        tasks=[next(t for t in TASKS if t['name']=='Create the protected Native installation namespaces')]
        check=run_play(root,tasks,values,check=True)
        assert check.returncode==0,check.stdout+check.stderr
        assert not (root/'install').exists() and child.read_text()=='preserved'
        for _ in range(2):
            result=run_play(root,tasks,values)
            assert result.returncode==0,result.stdout+result.stderr
        assert 'changed=0' in result.stdout
        assert child.stat().st_ino==before.st_ino and child.stat().st_mode==before.st_mode
        for name,mode,gid in [('config',0o751,0),('runtime',0o700,0),('logs',0o700,0),('config/writer-credentials',0o700,0),('config/reviewer-credentials',0o750,65534)]:
            info=(root/name).stat();assert (info.st_uid,info.st_gid,stat.S_IMODE(info.st_mode))==(0,gid,mode)
