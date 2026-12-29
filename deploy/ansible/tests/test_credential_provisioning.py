"""Execute the actual Native App key provisioning tasks with private dummy bytes."""
import grp
import os
from pathlib import Path
import shutil
import stat
import subprocess
import tempfile
import pytest
import yaml
ROOT=Path(__file__).resolve().parents[1]
TASKS=yaml.safe_load((ROOT/'roles/relay_runtime/tasks/main.yml').read_text())
pytestmark=pytest.mark.skipif(os.name!='posix' or os.geteuid()!=0 or not shutil.which('ansible-playbook'), reason='native root Ansible fixture required')

@pytest.mark.parametrize('check',[True,False])
def test_explicit_app_key_copy_keeps_credential_boundaries_and_never_logs_bytes(check):
    with tempfile.TemporaryDirectory(prefix='relay-native-app-keys-',dir='/run') as tmp:
        root=Path(tmp); root.chmod(0o755)
        for name in ('writer','reviewer'):
            (root/name).mkdir(mode=0o750)
            if name=='reviewer': os.chown(root/name,0,65534)
            (root/(name+'.pem')).write_text('PRIVATE_SYNTHETIC_'+name+'_FIXTURE')
            (root/(name+'.pem')).chmod(0o600)
        values={f'relay_{name}_credential_{kind}':str(root/(name+'.pem') if kind=='source_file' else root/name/'key.pem') for name in ('writer','reviewer') for kind in ('source_file','key_file')}
        values['relay_reviewer_group']=grp.getgrgid(65534).gr_name
        tasks=[t for t in TASKS if t['name'].startswith('Provision only an explicitly configured')]
        assert len(tasks)==2 and all(t['no_log'] is True for t in tasks)
        play=root/'play.yml';play.write_text(yaml.safe_dump([{'hosts':'localhost','gather_facts':False,'vars':values,'tasks':tasks}]))
        result=subprocess.run(['ansible-playbook','-i','localhost,','-c','local',*(['--check'] if check else []),'--diff',str(play)],capture_output=True,text=True)
        assert result.returncode==0,result.stdout+result.stderr
        assert 'PRIVATE_SYNTHETIC_' not in result.stdout+result.stderr
        for name,mode,gid in [('writer',0o600,0),('reviewer',0o640,65534)]:
            dest=root/name/'key.pem'
            if check: assert not dest.exists()
            else:
                assert dest.read_bytes()==(root/(name+'.pem')).read_bytes()
                info=dest.stat();assert (info.st_uid,info.st_gid,stat.S_IMODE(info.st_mode))==(0,gid,mode)
                for uid in (65534,1):
                    def identity():
                        os.setgroups([]);os.setgid(uid);os.setuid(uid)
                    read=subprocess.run(['/usr/bin/test','-r',str(dest)],preexec_fn=identity)
                    assert (read.returncode==0)==(name=='reviewer' and uid==65534)
                    write=subprocess.run(['/usr/bin/test','-w',str(dest)],preexec_fn=identity)
                    assert write.returncode!=0

def test_provisioning_is_opt_in_and_does_not_create_machine_credential_exports():
    for task in TASKS:
        if task['name'].startswith('Provision only an explicitly configured'):
            assert "| default('') | length > 0" in task['when']
            assert task['ansible.builtin.copy']['remote_src'] is True
    source=(ROOT/'roles/relay_runtime/tasks/main.yml').read_text()
    for obsolete in ('reviewer-mcp.json','relay.env','github-app.env','client CA'):
        assert obsolete not in source
