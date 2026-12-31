"""Exercise surviving General package extraction and version probes as its UID."""
import grp
import json
import os
from pathlib import Path
import pwd
import shutil
import subprocess
import tarfile
import tempfile

import pytest
import yaml

BACKEND = Path(__file__).resolve().parents[1]


@pytest.mark.skipif(os.geteuid() != 0 or not shutil.which('ansible-playbook'),
                    reason='root Ansible identity fixture required')
@pytest.mark.parametrize('bootstrap', [True, False])
def test_general_extraction_and_version_probe_keep_effective_uid_and_existing_native_version(bootstrap):
    user = pwd.getpwnam('nobody')
    with tempfile.TemporaryDirectory(prefix='general-package-', dir='/run') as temporary:
        work = Path(temporary)
        work.chmod(0o755)
        root = work / 'member'
        root.mkdir(mode=0o750)
        os.chown(root, user.pw_uid, user.pw_gid)
        payload = work / 'payload'
        payload.mkdir(mode=0o755)
        for name in ['config.sh', 'run.sh', 'bin/Runner.Listener']:
            path = payload / name
            path.parent.mkdir(exist_ok=True)
            if name.endswith('Listener'):
                path.write_text('#!/usr/bin/python3\nimport json,os,pathlib\n'
                    'pathlib.Path(__file__).parents[1].joinpath("probe.json").write_text(json.dumps({"uid":os.geteuid(),"gid":os.getegid()}))\n'
                    'print("2.338.2")\n')
            else:
                path.write_text('#!/bin/sh\nexit 0\n')
            path.chmod(0o755)
        archive = work / 'runner.tar.gz'
        with tarfile.open(archive, 'w:gz') as stream:
            for name in ['config.sh', 'run.sh', 'bin/Runner.Listener']:
                stream.add(payload / name, arcname=name)
        archive.chmod(0o644)
        if not bootstrap:
            shutil.copytree(payload, root, dirs_exist_ok=True)
            for path in [root, *root.rglob('*')]:
                os.chown(path, user.pw_uid, user.pw_gid)
            listener = root / 'bin/Runner.Listener'
            listener.write_text(listener.read_text().replace('2.338.2', '2.400.0'))
        source = yaml.safe_load((BACKEND / 'tasks/managed-pool-member.yml').read_text())
        names = ['Install the same pinned verified runner package for this physical instance',
            'Inspect the installed physical runner executable paths',
            'Require regular executable runner entrypoints',
            'Verify the physical runner native version as its own identity']
        tasks = [next(task for task in source if task['name'] == name) for name in names]
        play = work / 'play.yml'
        values = {'relay_general_runner_pool':{'runnerUser':user.pw_name},
            'relay_pool_member':{'root':str(root), 'id':'primary'},
            'relay_pool_install_plan':{'members':{'primary':{'installPackage':bootstrap}}},
            'relay_runner_package_version':'2.338.2', 'relay_runner_package_archive':str(archive)}
        play.write_text(yaml.safe_dump([{'hosts':'localhost','connection':'local',
            'gather_facts':False,'become':True,'vars':values,'tasks':tasks}]))
        result = subprocess.run(['ansible-playbook','-i','localhost,',str(play)],
            capture_output=True,text=True,timeout=120)
        assert result.returncode == 0, result.stdout + result.stderr
        assert json.loads((root / 'probe.json').read_text()) == {'uid':user.pw_uid,'gid':user.pw_gid}
        for path in [root / name for name in ['config.sh','run.sh','bin/Runner.Listener']]:
            assert path.stat().st_uid == user.pw_uid
