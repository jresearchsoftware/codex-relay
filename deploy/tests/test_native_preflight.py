"""Real protected package/cache boundaries; upstream payloads are explicit models."""
import copy
import hashlib
import io
import os
from pathlib import Path
import shutil
import sys
import tarfile
import tempfile

import pytest
import yaml

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import native_preflight as preflight
import config
import managed_pool

REPO=Path(__file__).resolve().parents[2]


@pytest.fixture
def prepared(request,monkeypatch):
    if os.geteuid()!=0:pytest.skip('protected package/cache/root credential boundary')
    temporary=tempfile.TemporaryDirectory(prefix='relay-native-preflight-',dir='/run')
    request.addfinalizer(temporary.cleanup)
    root=Path(temporary.name)
    install=root/'install'
    cache=root/'namespace-specific-cache'
    values={'relay_install_root':str(install),'relay_runner_package_cache_root':str(cache)}
    monkeypatch.setattr(config,'compile_inputs',lambda _:values)
    monkeypatch.setattr(managed_pool,'pool_contract',lambda _:{'members':[]})
    defaults=yaml.safe_load((REPO/'deploy/ansible/group_vars/all.yml').read_text())
    value={'environment':{'namespace':'another-namespace'},'consumer':{'generalRunnerPool':{'desiredCapacity':1}}}
    release=install/'codex-runtime/package-home/packages/standalone/releases/0.180.0-fixture/bin'
    release.mkdir(parents=True)
    binary=release/'codex';binary.write_text('#!/bin/sh\nprintf "codex-cli 0.180.0\\n"\n');binary.chmod(0o755)
    command=install/'codex-runtime/bin/codex';command.parent.mkdir();command.symlink_to(binary)
    listener=install/'runner/bin/Runner.Listener';listener.parent.mkdir(parents=True);listener.write_text('fixture')
    active={}
    for name in ['config/private.json','systemd/existing.service','helpers/existing']:
        path=root/'active'/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(b'old working bytes\n')
        active[path]=(path.read_bytes(),path.stat().st_mode)
    return root,install,cache,value,defaults,command,listener,active


def preserved(active):
    assert all((path.read_bytes(),path.stat().st_mode)==before for path,before in active.items())


def test_healthy_existing_packages_need_no_network_or_active_rewrite(prepared,monkeypatch):
    _,_,cache,value,defaults,_,_,active=prepared
    monkeypatch.setattr(preflight,'download',lambda *_a,**_k:pytest.fail('healthy packages must not reacquire'))
    assert preflight.packages(value,'a'*40,REPO,defaults)=={'preparedCli':None,'runnerArchive':None}
    assert cache.is_dir()
    preserved(active)


def test_nondefault_namespace_stages_the_exact_runner_archive_apply_consumes(prepared,monkeypatch):
    _,_,cache,value,defaults,_,listener,active=prepared
    listener.unlink()
    payload=io.BytesIO()
    with tarfile.open(fileobj=payload,mode='w:gz') as archive:
        for name in ['config.sh','run.sh','bin/Runner.Listener']:
            data=b'#!/bin/sh\nexit 0\n';info=tarfile.TarInfo(name);info.size=len(data);info.mode=0o755
            archive.addfile(info,io.BytesIO(data))
    raw=payload.getvalue()
    defaults['relay_runner_package_sha256']=hashlib.sha256(raw).hexdigest()
    calls=[]
    def acquire(url,destination,*,digest):
        calls.append((url,destination,digest))
        preflight.directory(destination.parent);destination.write_bytes(raw);destination.chmod(0o600)
    monkeypatch.setattr(preflight,'download',acquire)
    result=preflight.packages(value,'a'*40,REPO,defaults)
    expected=cache/('actions-runner-linux-x64-'+defaults['relay_runner_package_version']+'.tar.gz')
    assert result=={'preparedCli':None,'runnerArchive':str(expected)}
    assert len(calls)==1 and calls[0][1]==expected and expected.read_bytes()==raw
    preserved(active)


def test_corrupt_cached_artifact_refuses_before_downloading_or_active_changes(prepared,monkeypatch):
    root,_,_,_,_,_,_,active=prepared
    path=root/'cached-package';path.write_bytes(b'corrupt');path.chmod(0o600)
    monkeypatch.setattr(preflight.subprocess,'run',lambda *_a,**_k:pytest.fail('invalid cache must refuse'))
    with pytest.raises(ValueError,match='CACHED_PACKAGE_DIGEST_CHANGED'):
        preflight.download('https://example.invalid/package',path,digest='e'*64)
    assert path.read_bytes()==b'corrupt'
    preserved(active)


def test_failed_official_package_preparation_leaves_active_bytes_untouched(prepared,monkeypatch):
    _,_,_,value,defaults,command,_,active=prepared
    command.unlink()
    def acquire(url,path,**_):path.write_text('#!/bin/sh\nexit 23\n');path.chmod(0o600)
    monkeypatch.setattr(preflight,'download',acquire)
    with pytest.raises(ValueError,match='CODEX_PACKAGE_ACQUISITION_FAILED'):
        preflight.packages(value,'a'*40,REPO,defaults)
    assert not os.path.lexists(command)
    preserved(active)


@pytest.mark.parametrize('fault',['symlink','hardlink','public','empty'])
def test_credential_preflight_reads_no_values_and_rejects_unsafe_inputs(prepared,fault):
    root,*_=prepared
    path=root/'credential';path.write_bytes(b'private-value-never-in-diagnostics');path.chmod(0o600)
    if fault=='symlink':
        original=root/'original';path.rename(original);path.symlink_to(original)
    elif fault=='hardlink':os.link(path,root/'alias')
    elif fault=='public':path.chmod(0o644)
    else:path.write_bytes(b'')
    with pytest.raises(ValueError) as error:preflight.credential(path)
    assert 'private-value' not in str(error.value)


def test_prepared_cli_promotion_reuses_verified_bytes_without_network(prepared,monkeypatch):
    root,install,_,_,_,command,_,active=prepared
    staged=root/'prepared'
    shutil.copytree(install/'codex-runtime/package-home',staged/'package-home')
    (staged/'package-bin').mkdir()
    (staged/'package-bin/codex').symlink_to(staged/'package-home/packages/standalone/releases/0.180.0-fixture/bin/codex')
    target=root/'new-install'
    monkeypatch.setattr(preflight,'download',lambda *_a,**_k:pytest.fail('promotion must be offline'))
    preflight.promote_cli(staged,target,REPO)
    actual=target/'codex-runtime/bin/codex'
    assert actual.is_symlink() and actual.read_bytes()==command.read_bytes()
    preflight.promote_cli(staged,target,REPO)
    preserved(active)
