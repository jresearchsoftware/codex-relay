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
    result=inspect(contour)
    assert result.pop('legacyProduction')['state']=='absent'
    assert result=={'namespace':'fixture','revision':None,'pool':False,'operationPending':False,'operation':None,'productionService':'fixture-runner.service'}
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
    # Current service ownership is empty after cutover, but the same existing
    # manifest retains the exact inherited physical identity as audit evidence.
    manifest.update(runtime='native',nativeServices={},legacyProductionRunner=expected)
    (release/'artifact-manifest.json').write_text(json.dumps(manifest))
    assert inspect(contour)['productionService']==expected


@pytest.mark.parametrize('unit',['relay-runner.service','codex-relay-runner.service'])
@pytest.mark.parametrize('active',[True,False])
def test_default_namespace_retains_original_identity_and_state_after_empty_manifest_cutover(contour,monkeypatch,unit,active):
    import hashlib
    import native_inventory
    release=contour/'opt/codex-relay/releases'/('a'*40)
    release.mkdir(parents=True)
    raw=json.dumps({'environment':{'namespace':'codex-relay'}})
    (release/'deployment-config.json').write_text(raw)
    (release/'deployment-config.json').chmod(0o600)
    manifest={'runtime':'native','commit':'a'*40,'installedRevision':'a'*40,'resolvedRevision':'a'*40,
        'deploymentConfigSha256':hashlib.sha256(raw.encode()).hexdigest(),
        'nativeServices':{'productionRunner':unit}}
    path=release/'artifact-manifest.json'
    path.write_text(json.dumps(manifest));path.chmod(0o640)
    (contour/'opt/codex-relay/current').symlink_to(release)
    definition=contour/'etc/systemd/system'/unit
    definition.write_text('[Service]\nExecStart=/opt/codex-relay/runner/run.sh\n')
    observed={'LoadState':'loaded','ActiveState':'active' if active else 'inactive','MainPID':'123' if active else '0'}
    classify=native_inventory.legacy_production_status
    monkeypatch.setattr(native_inventory,'legacy_production_status',
        lambda namespace,selected,**kwargs:classify(namespace,selected,observed=observed,**kwargs))
    for cutover in [False,True,True]:
        if cutover:
            manifest.update(nativeServices={},legacyProductionRunner=unit)
            path.write_text(json.dumps(manifest))
        before=definition.read_bytes()
        result=native_inventory.inventory('codex-relay','pool','relay-runner.service',root=contour)
        assert result['productionService']==result['legacyProduction']['service']==unit
        assert result['legacyProduction']['state']==('retained-active' if active else 'retained-inactive')
        assert definition.read_bytes()==before
    manifest['legacyProductionRunner']='foreign.service'
    path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError,match='ORIGINAL_SERVICE_INVALID'):
        native_inventory.inventory('codex-relay','pool','relay-runner.service',root=contour)


@pytest.fixture
def historical_log(contour):
    """Historical protected snapshot shape and actual e75 role UID/GID/mode.

    This is a synthetic original release envelope, not a full e75 source tree.
    The real system account database supplies both identities; no NSS responses
    or filesystem ownership checks are replaced.
    """
    import grp
    import hashlib
    import pwd
    service=pwd.getpwnam('nobody')
    reviewer=pwd.getpwnam('daemon')
    group=grp.getgrnam(reviewer.pw_name)
    assert service.pw_uid!=0 and reviewer.pw_uid!=0 and group.gr_gid!=0
    release=contour/'opt/fixture/releases'/('a'*40)
    source=release/'reviewed-source'
    source.mkdir(parents=True)
    config={'environment':{'namespace':'fixture','serviceUser':service.pw_name,'reviewerUser':reviewer.pw_name}}
    manifest={'schemaVersion':'1.0','commit':release.name,'installedRevision':release.name,
              'resolvedRevision':release.name,'gitTree':'b'*40}
    snapshot=release/'deployment-config.json'
    manifest_path=release/'artifact-manifest.json'
    identity_path=source/'.relay-source.json'
    identity_path.write_text(json.dumps({'revision':release.name,'tree':'b'*40}))
    identity_path.chmod(0o644)
    def save():
        raw=json.dumps(config).encode()
        snapshot.write_bytes(raw);snapshot.chmod(0o600)
        manifest['deploymentConfigSha256']=hashlib.sha256(raw).hexdigest()
        manifest_path.write_text(json.dumps(manifest));manifest_path.chmod(0o640)
    save()
    current=contour/'opt/fixture/current';current.symlink_to(release)
    logs=contour/'var/log/fixture';logs.mkdir()
    os.chown(logs,service.pw_uid,group.gr_gid);logs.chmod(0o770)
    retained=logs/'original.log';retained.write_text('private-historical-log-content\n');retained.chmod(0o640)
    os.chown(retained,service.pw_uid,group.gr_gid)
    yield {'root':contour,'release':release,'source':source,'current':current,'config':config,'manifest':manifest,
           'snapshot':snapshot,'manifestPath':manifest_path,'identityPath':identity_path,'logs':logs,'retained':retained,
           'serviceUid':service.pw_uid,'reviewerUid':reviewer.pw_uid,'reviewerGid':group.gr_gid,'save':save}


def test_original_e75_log_leaf_is_inspectable_without_chown_migration_or_log_reads(historical_log):
    from native_inventory import stamp
    fixture=historical_log
    # Inventory must leave arbitrary original log children untouched, including
    # links. Only the exact historical directory leaf is part of this exception.
    alias=fixture['logs']/'original.link';alias.symlink_to(fixture['root']/'missing')
    before={path:stamp(path.lstat()) for path in fixture['root'].rglob('*')}
    result=inspect(fixture['root'])
    assert result.pop('legacyProduction')['state']=='absent'
    assert result=={'namespace':'fixture','revision':'a'*40,'pool':False,'operationPending':False,
                    'operation':None,'productionService':'relay-runner.service'}
    assert {path:stamp(path.lstat()) for path in fixture['root'].rglob('*')}==before
    assert fixture['retained'].read_text()=='private-historical-log-content\n'
    assert 'private-historical-log-content' not in json.dumps(result)


@pytest.mark.parametrize('fault',['uid','gid','mode','public','alias','parent','state','source-parent'])
def test_historical_log_exception_cannot_cover_foreign_leaf_or_any_other_path(historical_log,fault):
    fixture=historical_log;logs=fixture['logs']
    if fault=='uid':os.chown(logs,fixture['reviewerUid'],fixture['reviewerGid'])
    elif fault=='gid':os.chown(logs,fixture['serviceUid'],0)
    elif fault=='mode':logs.chmod(0o750)
    elif fault=='public':logs.chmod(0o777)
    elif fault=='alias':
        actual=logs.with_name('original');logs.rename(actual);logs.symlink_to(actual)
    elif fault=='parent':logs.parent.chmod(0o775)
    elif fault=='state':
        path=fixture['root']/'var/lib/fixture';path.mkdir();os.chown(path,fixture['serviceUid'],fixture['reviewerGid']);path.chmod(0o770)
    elif fault=='source-parent':fixture['source'].chmod(0o775)
    with pytest.raises(ValueError):inspect(fixture['root'])


@pytest.mark.parametrize('fault',['native','unknown-runtime','schema','namespace','digest','head','tree','source-head',
                                  'missing-source','manifest-alias','manifest-hardlink','snapshot-mode','release-parent',
                                  'missing-current','root-service','missing-service','same-role','unknown-service'])
def test_historical_log_requires_exact_protected_original_provenance(historical_log,fault):
    fixture=historical_log
    if fault in ['native','unknown-runtime']:fixture['manifest']['runtime']='native' if fault=='native' else 'unknown'
    elif fault=='schema':fixture['manifest']['schemaVersion']='future'
    elif fault=='namespace':fixture['config']['environment']['namespace']='foreign'
    elif fault=='head':fixture['manifest']['commit']='c'*40
    elif fault=='tree':fixture['manifest']['gitTree']='c'*40
    elif fault=='source-head':fixture['identityPath'].write_text(json.dumps({'revision':'c'*40,'tree':'b'*40}))
    elif fault=='root-service':fixture['config']['environment']['serviceUser']='root'
    elif fault=='missing-service':del fixture['config']['environment']['serviceUser']
    elif fault=='same-role':fixture['config']['environment']['serviceUser']=fixture['config']['environment']['reviewerUser']
    elif fault=='unknown-service':fixture['config']['environment']['serviceUser']='relay-fixture-unknown-identity'
    fixture['save']()
    if fault=='digest':fixture['snapshot'].write_bytes(fixture['snapshot'].read_bytes()+b'\n')
    elif fault=='missing-source':fixture['identityPath'].unlink()
    elif fault=='manifest-alias':
        original=fixture['manifestPath'].with_suffix('.original');fixture['manifestPath'].rename(original);fixture['manifestPath'].symlink_to(original)
    elif fault=='manifest-hardlink':os.link(fixture['manifestPath'],fixture['manifestPath'].with_suffix('.alias'))
    elif fault=='snapshot-mode':fixture['snapshot'].chmod(0o640)
    elif fault=='release-parent':fixture['release'].chmod(0o775)
    elif fault=='missing-current':fixture['current'].unlink()
    with pytest.raises((ValueError,OSError)):inspect(fixture['root'])


def test_fresh_namespace_never_adopts_a_service_owned_log_leaf(contour):
    import grp
    import pwd
    logs=contour/'var/log/fixture';logs.mkdir()
    os.chown(logs,pwd.getpwnam('nobody').pw_uid,grp.getgrnam('daemon').gr_gid);logs.chmod(0o770)
    with pytest.raises(ValueError,match='HISTORICAL_LOG_IDENTITY_UNPROVEN'):inspect(contour)


@pytest.mark.parametrize('changed',['log','config','manifest','source','current'])
def test_historical_log_snapshot_or_identity_change_during_inspection_fails_closed(historical_log,monkeypatch,changed):
    import native_inventory
    fixture=historical_log
    get_group=native_inventory.grp.getgrnam
    def mutate(name):
        group=get_group(name)
        if changed=='log':fixture['logs'].chmod(0o750)
        elif changed=='current':
            fixture['current'].unlink();fixture['current'].symlink_to(fixture['release'])
        else:
            path=fixture[{'config':'snapshot','manifest':'manifestPath','source':'identityPath'}[changed]]
            path.write_bytes(path.read_bytes()+b'\n')
        return group
    monkeypatch.setattr(native_inventory.grp,'getgrnam',mutate)
    with pytest.raises(ValueError,match='CHANGED'):inspect(fixture['root'])
