"""Run Native token-source validation and copy without an authenticated CLI call."""
import grp
import os
from pathlib import Path
import pwd
import shutil
import stat
import subprocess
import tempfile
import pytest
import yaml
ROOT=Path(__file__).resolve().parents[1]
TASKS=yaml.safe_load((ROOT/'roles/relay_codex_runtime/tasks/main.yml').read_text())
pytestmark=pytest.mark.skipif(os.name!='posix' or os.geteuid()!=0 or not shutil.which('ansible-playbook'),reason='native root Ansible fixture required')

@pytest.mark.parametrize('unsafe',['safe','writable','owner','symlink','hardlink','empty','oversize','parent-write'])
def test_explicit_token_source_is_bounded_protected_and_copied_only_after_validation(unsafe):
    with tempfile.TemporaryDirectory(prefix='relay-native-token-',dir='/run') as tmp:
        root=Path(tmp);root.chmod(0o755)
        source=root/'input-token';source.write_text('PRIVATE_SYNTHETIC_CODEX_FIXTURE');source.chmod(0o600)
        private=root/'cli-home';private.mkdir(mode=0o700);os.chown(private,65534,65534)
        dest=private/'token'
        if unsafe=='writable':source.chmod(0o660)
        elif unsafe=='owner':os.chown(source,65534,65534)
        elif unsafe=='symlink':source.rename(root/'original');source.symlink_to(root/'original')
        elif unsafe=='hardlink':os.link(source,root/'alias')
        elif unsafe=='empty':source.write_text('')
        elif unsafe=='oversize':source.write_text('x'*16385)
        elif unsafe=='parent-write':root.chmod(0o775)
        values=dict(relay_codex_credential_source_file=str(source),relay_codex_access_token_file=str(dest),
            relay_codex_user=pwd.getpwuid(65534).pw_name,relay_codex_group=grp.getgrgid(65534).gr_name,
            relay_dispatch_user=pwd.getpwuid(1).pw_name,relay_codex_token_required=True)
        names=['Verify the explicitly supplied protected Codex token source','Provision the explicit owner-held Codex access token',
            'Inspect the Codex token destination without reading its contents','Require a protected non-empty token destination for authenticated execution',
            'Probe token visibility as the unprivileged relay runner without reading it','Require the runner to be unable to read the Codex access token']
        tasks=[next(t for t in TASKS if t['name']==name) for name in names]
        play=root/'play.yml';play.write_text(yaml.safe_dump([{'hosts':'localhost','gather_facts':False,'vars':values,'tasks':tasks}]))
        result=subprocess.run(['ansible-playbook','-i','localhost,','-c','local','--diff',str(play)],capture_output=True,text=True)
        assert 'PRIVATE_SYNTHETIC_CODEX_FIXTURE' not in result.stdout+result.stderr
        assert (result.returncode==0)==(unsafe=='safe'),result.stdout+result.stderr
        if unsafe!='safe':assert not dest.exists()
        else:
            assert dest.read_bytes()==source.read_bytes()
            info=dest.stat();assert (info.st_uid,info.st_gid,stat.S_IMODE(info.st_mode))==(65534,65534,0o600)

def test_all_token_writes_hide_logs_and_source_wins_over_ambient_token():
    copies=[t for t in TASKS if 'ansible.builtin.copy' in t and 'access_token_file' in t['ansible.builtin.copy'].get('dest','')]
    assert len(copies)==2 and all(t['no_log'] is True for t in copies)
    ambient=next(t for t in copies if 'content' in t['ansible.builtin.copy'])
    assert "relay_codex_credential_source_file | default('') | length == 0" in ambient['when']
