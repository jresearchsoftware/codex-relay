"""Read the fixed Native namespace before any target mutation."""
import json
import hashlib
import os
from pathlib import Path
import re
import stat
import sys
import grp
import pwd
import subprocess


def legacy_production_status(namespace, unit, *, root=Path('/'), observed=None):
    """Report retirement progress without stopping, deleting or registering.

    A new manifest deliberately does not own this service. Existing resources
    can still support a frozen operation or an external caller; their removal
    belongs to the separately authorized staged operator transition.
    """
    install = root / 'opt' / namespace
    paths = {
        'unit': root / 'etc/systemd/system' / unit,
        'dropIn': root / 'etc/systemd/system' / (unit + '.d/production-local-apply.conf'),
        'helper': install / 'relay-production-local-apply',
        'sudoers': root / 'etc/sudoers.d' / (namespace + '-production-apply'),
        'package': install / 'runner',
    }
    present = {key: os.path.lexists(path) for key, path in paths.items()}
    unavailable = False
    if observed is None and root == Path('/'):
        result = subprocess.run(['/usr/bin/systemctl', 'show', unit,
            '--property=LoadState,ActiveState,MainPID,ControlPID,UnitFileState'],
            capture_output=True, text=True, timeout=30)
        if result.returncode in [0, 4]:
            observed = dict(row.split('=', 1) for row in result.stdout.splitlines() if '=' in row)
        unavailable = not observed or 'LoadState' not in observed
    if unavailable:
        state = 'unproven'
    elif observed and (observed.get('ActiveState') == 'active' or observed.get('MainPID', '0') != '0'
                     or observed.get('ControlPID', '0') != '0'):
        state = 'retained-active'
    elif not any(present.values()) and (not observed or observed.get('LoadState') == 'not-found'):
        state = 'absent'
    elif not present['unit']:
        state = 'partially-retired'
    elif observed and observed.get('ActiveState') in ['inactive', 'failed']:
        state = 'retained-inactive'
    else:
        state = 'unproven'
    return {'state': state, 'service': unit, 'resources': present,
            'managed': False, 'retirement': 'separate-owner-operation'}


def require(value, code):
    if not value:
        raise ValueError('NATIVE_INVENTORY_' + code)


def stamp(info):
    return tuple(getattr(info, 'st_' + field) for field in
                 ('dev', 'ino', 'mode', 'uid', 'gid', 'nlink', 'size', 'mtime_ns', 'ctime_ns'))


def inventory(namespace, pool, production_service, *, root=Path('/'), recovery_operation=None):
    require(isinstance(namespace,str) and re.fullmatch('[a-z][a-z0-9-]{0,30}',namespace), 'NAMESPACE_INVALID')
    require(isinstance(pool,str) and re.fullmatch('[a-z][a-z0-9-]{0,30}',pool), 'POOL_INVALID')
    require(production_service in ['relay-runner.service',namespace+'-runner.service'], 'PRODUCTION_UNIT_INVALID')
    legacy_service = production_service
    install=root/'opt'/namespace;current=install/'current'
    log_root=root/'var/log'/namespace
    historical_log=None
    snapshots=[]
    current_stamp=None
    result={'namespace':namespace,'revision':None,'pool':False,'operationPending':False,'operation':None,
            'productionService':production_service}

    def protected_parents(path):
        for parent in path.parents:
            info=parent.lstat()
            require(stat.S_ISDIR(info.st_mode) and info.st_uid==0 and not info.st_mode&0o022,
                    'NAMESPACE_PARENT_UNSAFE')

    for path in [install,root/'etc'/namespace,root/'var/lib'/namespace,log_root,root/'run'/namespace]:
        for parent in [path,*path.parents]:
            if not os.path.lexists(parent):continue
            info=parent.lstat()
            safe=stat.S_ISDIR(info.st_mode) and info.st_uid==0 and not info.st_mode&0o022
            if parent==log_root and not safe:
                # Only this leaf can have the original service ownership. It
                # remains untrusted until the protected original snapshot below
                # proves the historical role and exact UID/GID/mode contract.
                require(stat.S_ISDIR(info.st_mode),'NAMESPACE_PARENT_UNSAFE')
                historical_log=info
            else:
                require(safe,'NAMESPACE_PARENT_UNSAFE')
    record=root/'var/lib'/(namespace+'-production-operation.json')
    if os.path.lexists(record):
        before=record.lstat()
        require(stat.S_ISREG(before.st_mode) and before.st_uid==0 and stat.S_IMODE(before.st_mode)==0o600
                and before.st_nlink==1 and before.st_size<=4194304,'OPERATION_FILE_UNSAFE')
        descriptor=os.open(record,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        with os.fdopen(descriptor,'rb') as stream:
            require(stamp(os.fstat(stream.fileno()))==stamp(before),'OPERATION_CHANGED')
            raw=stream.read(4194305)
            require(stamp(os.fstat(stream.fileno()))==stamp(before),'OPERATION_CHANGED')
        require(stamp(record.lstat())==stamp(before),'OPERATION_CHANGED')
        value=json.loads(raw)
        require(isinstance(value,dict) and (value.get('schemaVersion')=='3' or len(raw)<=1048576),'OPERATION_INVALID')
        result['operationPending']=True
        result['operation']={key:value.get(key) for key in ['schemaVersion','operationId','target_head','configSha256']}
    if os.path.lexists(current):
        info=current.lstat()
        require(stat.S_ISLNK(info.st_mode) and info.st_uid==0,'CURRENT_UNSAFE')
        current_stamp=stamp(info)
        release=current.resolve(strict=True)
        require(release.parent==install/'releases' and re.fullmatch('[a-f0-9]{40}',release.name),'CURRENT_BINDING_INVALID')
        result['revision']=release.name
        def protected_json(path,modes):
            protected_parents(path)
            before=path.lstat()
            require(stat.S_ISREG(before.st_mode) and before.st_uid==0 and before.st_nlink==1
                    and stat.S_IMODE(before.st_mode) in modes and before.st_size<=262144,'SNAPSHOT_UNSAFE')
            descriptor=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
            with os.fdopen(descriptor,'rb') as stream:
                require(stamp(os.fstat(stream.fileno()))==stamp(before),'SNAPSHOT_CHANGED')
                raw=stream.read(262145)
                require(stamp(os.fstat(stream.fileno()))==stamp(before),'SNAPSHOT_CHANGED')
            require(stamp(path.lstat())==stamp(before),'SNAPSHOT_CHANGED')
            snapshots.append((path,stamp(before)))
            return json.loads(raw),raw
        manifest,_=protected_json(release/'artifact-manifest.json',{0o600,0o640})
        original,raw=protected_json(release/'deployment-config.json',{0o600})
        if recovery_operation is not None:
            # Only the explicit local root preparation supplies this binding.
            # The common reader proves the exact interrupted source-owned pair;
            # ordinary inventory and final verification retain strict snapshots.
            from native_maintenance import installed
            original_context=installed(release/'reviewed-source',recovery_operation=recovery_operation)
            original,raw=original_context['config'],original_context['configRaw'].encode()
        require(isinstance(manifest,dict) and isinstance(original,dict)
                and all(manifest.get(key)==release.name for key in ['commit','installedRevision','resolvedRevision'])
                and manifest.get('deploymentConfigSha256')==hashlib.sha256(raw).hexdigest()
                and original['environment']['namespace']==namespace,'ORIGINAL_IDENTITY_UNPROVEN')
        if historical_log is not None:
            require(manifest.get('schemaVersion')=='1.0' and 'runtime' not in manifest,
                    'HISTORICAL_LOG_IDENTITY_UNPROVEN')
            identity,_=protected_json(release/'reviewed-source/.relay-source.json',{0o600,0o640,0o644})
            require(isinstance(identity,dict) and identity.get('revision')==release.name
                    and isinstance(identity.get('tree'),str) and re.fullmatch('[a-f0-9]{40}',identity['tree'])
                    and manifest.get('gitTree')==identity['tree'],'HISTORICAL_LOG_IDENTITY_UNPROVEN')
            environment=original['environment']
            service,reviewer=environment.get('serviceUser'),environment.get('reviewerUser')
            require(all(isinstance(name,str) and re.fullmatch('[a-z][a-z0-9-]{0,30}',name)
                        and name!='root' for name in [service,reviewer]) and service!=reviewer,
                    'HISTORICAL_LOG_IDENTITIES_INVALID')
            try:
                service_uid=pwd.getpwnam(service).pw_uid
                reviewer_uid=pwd.getpwnam(reviewer).pw_uid
                reviewer_gid=grp.getgrnam(reviewer).gr_gid
            except KeyError:
                require(False,'HISTORICAL_LOG_IDENTITIES_UNPROVEN')
            require(service_uid!=0 and reviewer_uid!=0 and reviewer_gid!=0
                    and historical_log.st_uid==service_uid and historical_log.st_gid==reviewer_gid
                    and stat.S_IMODE(historical_log.st_mode)==0o770,'HISTORICAL_LOG_UNSAFE')
        if manifest.get('runtime')=='native':
            selected=manifest.get('nativeServices',{}).get('productionRunner') or manifest.get('legacyProductionRunner')
        else:
            selected=namespace+'-runner.service' if 'instance' in original['environment'] else 'relay-runner.service'
        require(selected is None or selected in ['relay-runner.service',namespace+'-runner.service'],'ORIGINAL_SERVICE_INVALID')
        production_service=selected
        legacy_service=selected or legacy_service
        result['productionService']=selected
    elif install.exists():
        require(not any(install.iterdir()) or result['operationPending']
                or {path.name for path in install.iterdir()}=={'releases'},'UNOWNED_PARTIAL_INSTALLATION')
    require(historical_log is None or result['revision'] is not None,'HISTORICAL_LOG_IDENTITY_UNPROVEN')
    units=[legacy_service,*[namespace+suffix for suffix in [
        '-app-server.service','-app-server-control.service','-app-server-control.socket',
        '-owner-app-server-proxy.service','-owner-app-server-proxy.socket',
        '-native-github-broker.service','-native-github-broker.socket']]]
    for unit in units:
        path=root/'etc/systemd/system'/unit
        if not os.path.lexists(path):continue
        protected_parents(path)
        info=path.lstat()
        require(stat.S_ISREG(info.st_mode) and info.st_uid==0 and not info.st_mode&0o022 and info.st_nlink==1,
                'SURVIVING_UNIT_UNSAFE')
        require(info.st_size<=65536,'SURVIVING_UNIT_OVERSIZED')
        text=path.read_text()
        proxy = unit == namespace+'-owner-app-server-proxy.service' and (
            'PartOf='+namespace+'-owner-app-server-proxy.socket\n' in text
            and 'ExecStart=/lib/systemd/systemd-socket-proxyd /root/.codex/app-server-control/app-server-control.sock\n' in text)
        require(proxy or any(prefix in text for prefix in ['/opt/'+namespace+'/', '/etc/'+namespace+'/',
                '/var/lib/'+namespace+'/', '/run/'+namespace+'-']),
                'FOREIGN_UNIT_COLLISION')
    result['pool']=(root/'var/lib/codex-relay-pools'/pool/'pool.json').exists()
    for path,before in snapshots:
        protected_parents(path)
        require(stamp(path.lstat())==before,'SNAPSHOT_CHANGED')
    if historical_log is not None:
        protected_parents(log_root)
        require(stamp(log_root.lstat())==stamp(historical_log),'HISTORICAL_LOG_CHANGED')
    if current_stamp is not None:
        require(stamp(current.lstat())==current_stamp,'CURRENT_CHANGED')
    result['legacyProduction'] = legacy_production_status(namespace, legacy_service, root=root)
    return result


if __name__=='__main__':
    try:
        payload=json.load(sys.stdin)
        print(json.dumps(inventory(payload['namespace'],payload['pool'],payload['productionService']),sort_keys=True))
    except Exception as error:
        code=str(error)
        print(code if re.fullmatch('NATIVE_INVENTORY_[A-Z_]{1,100}',code) else 'NATIVE_INVENTORY_UNPROVEN',file=sys.stderr)
        raise SystemExit(1)
