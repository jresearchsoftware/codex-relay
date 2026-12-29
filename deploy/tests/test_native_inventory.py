"""Exercise the actual pre-mutation inventory against protected TEST files."""
import json
import os
from pathlib import Path
import sys
import tempfile
import pytest
sys.path.insert(0,str(Path(__file__).parents[1]))
from native_inventory import inventory


@pytest.fixture
def contour():
    if os.getuid()!=0:pytest.skip('root-owned target filesystem fixture')
    with tempfile.TemporaryDirectory(prefix='native-inventory-',dir='/run') as directory:
        root=Path(directory)
        for path in ['opt','etc/systemd/system','var/lib','var/log','run']:(root/path).mkdir(parents=True,exist_ok=True)
        yield root


def inspect(root):return inventory('fixture','general','fixture-runner.service',root=root)


def test_fresh_namespace_is_read_only_and_has_no_synthetic_runtime(contour):
    before=set(contour.rglob('*'))
    assert inspect(contour)=={'namespace':'fixture','revision':None,'pool':False,'operationPending':False,'operation':None,'productionService':'fixture-runner.service'}
    assert set(contour.rglob('*'))==before


@pytest.mark.parametrize('fault',['alias','writable','foreign-unit','unit-alias','unowned-partial','foreign-current'])
def test_foreign_or_unprotected_targets_cannot_be_overwritten(contour,fault):
    install=contour/'opt/fixture'
    if fault=='alias':install.symlink_to(contour/'etc',target_is_directory=True)
    elif fault=='writable':install.mkdir(mode=0o777);install.chmod(0o777)
    elif fault.startswith('unit') or fault=='foreign-unit':
        path=contour/'etc/systemd/system/fixture-runner.service'
        if fault=='unit-alias':path.symlink_to('/etc/hostname')
        else:path.write_text('[Service]\nExecStart=/opt/another/runner/run.sh\n')
    else:
        install.mkdir()
        if fault=='unowned-partial':(install/'foreign-data').write_text('preserve')
        else:
            foreign=contour/'opt/foreign';foreign.mkdir();(install/'current').symlink_to(foreign)
    with pytest.raises(ValueError):inspect(contour)


def test_interrupted_first_install_remains_inspectable_without_retargeting(contour):
    install=contour/'opt/fixture';install.mkdir();(install/'runner').mkdir()
    record=contour/'var/lib/fixture-production-operation.json'
    original={'schemaVersion':'2','operationId':'00000000-0000-0000-0000-000000000001','target_head':'a'*40,'configSha256':'b'*64,'previousConfig':'private original bytes'}
    record.write_text(json.dumps(original));record.chmod(0o600)
    result=inspect(contour)
    assert result['operationPending'] and result['revision'] is None
    assert result['operation']=={key:original[key] for key in ['schemaVersion','operationId','target_head','configSha256']}
    assert 'private original bytes' not in json.dumps(result)
    assert json.loads(record.read_text())==original


@pytest.mark.parametrize('kind,instance,expected', [('legacy',False,'relay-runner.service'),('legacy',True,'fixture-runner.service'),('native',False,'relay-runner.service'),('native',True,'fixture-runner.service')])
def test_original_physical_production_identity_survives_retired_instance_field(contour,kind,instance,expected):
    import hashlib
    release=contour/'opt/fixture/releases'/('a'*40);release.mkdir(parents=True)
    config={'environment':{'namespace':'fixture'}}
    if instance:config['environment']['instance']={'reviewerPort':8787}
    raw=json.dumps(config);(release/'deployment-config.json').write_text(raw);(release/'deployment-config.json').chmod(0o600)
    manifest={'commit':'a'*40,'installedRevision':'a'*40,'resolvedRevision':'a'*40,'deploymentConfigSha256':hashlib.sha256(raw.encode()).hexdigest()}
    if kind=='native':manifest.update(runtime='native',nativeServices={'productionRunner':expected})
    (release/'artifact-manifest.json').write_text(json.dumps(manifest));(release/'artifact-manifest.json').chmod(0o640)
    (contour/'opt/fixture/current').symlink_to(release)
    assert inspect(contour)['productionService']==expected
