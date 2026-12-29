"""Read the fixed Native namespace before any target mutation."""
import json
import hashlib
import os
from pathlib import Path
import re
import stat
import sys


def require(value, code):
    if not value:
        raise ValueError('NATIVE_INVENTORY_' + code)


def stamp(info):
    return tuple(getattr(info, 'st_' + field) for field in
                 ('dev', 'ino', 'mode', 'uid', 'gid', 'nlink', 'size', 'mtime_ns', 'ctime_ns'))


def inventory(namespace, pool, production_service, *, root=Path('/')):
    require(isinstance(namespace,str) and re.fullmatch('[a-z][a-z0-9-]{0,30}',namespace), 'NAMESPACE_INVALID')
    require(isinstance(pool,str) and re.fullmatch('[a-z][a-z0-9-]{0,30}',pool), 'POOL_INVALID')
    require(production_service in ['relay-runner.service',namespace+'-runner.service'], 'PRODUCTION_UNIT_INVALID')
    install=root/'opt'/namespace;current=install/'current'
    result={'namespace':namespace,'revision':None,'pool':False,'operationPending':False,'operation':None,
            'productionService':production_service}
    for path in [install,root/'etc'/namespace,root/'var/lib'/namespace,root/'var/log'/namespace,root/'run'/namespace]:
        for parent in [path,*path.parents]:
            if not os.path.lexists(parent):continue
            info=parent.lstat()
            require(stat.S_ISDIR(info.st_mode) and info.st_uid==0 and not info.st_mode&0o022,'NAMESPACE_PARENT_UNSAFE')
    record=root/'var/lib'/(namespace+'-production-operation.json')
    if os.path.lexists(record):
        before=record.lstat()
        require(stat.S_ISREG(before.st_mode) and before.st_uid==0 and stat.S_IMODE(before.st_mode)==0o600
                and before.st_nlink==1 and before.st_size<=1048576,'OPERATION_FILE_UNSAFE')
        descriptor=os.open(record,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        with os.fdopen(descriptor,'rb') as stream:
            require(stamp(os.fstat(stream.fileno()))==stamp(before),'OPERATION_CHANGED')
            raw=stream.read(1048577)
            require(stamp(os.fstat(stream.fileno()))==stamp(before),'OPERATION_CHANGED')
        require(stamp(record.lstat())==stamp(before),'OPERATION_CHANGED')
        value=json.loads(raw)
        require(isinstance(value,dict),'OPERATION_INVALID')
        result['operationPending']=True
        result['operation']={key:value.get(key) for key in ['schemaVersion','operationId','target_head','configSha256']}
    if os.path.lexists(current):
        info=current.lstat()
        require(stat.S_ISLNK(info.st_mode) and info.st_uid==0,'CURRENT_UNSAFE')
        release=current.resolve(strict=True)
        require(release.parent==install/'releases' and re.fullmatch('[a-f0-9]{40}',release.name),'CURRENT_BINDING_INVALID')
        result['revision']=release.name
        def protected_json(path,modes):
            before=path.lstat()
            require(stat.S_ISREG(before.st_mode) and before.st_uid==0 and before.st_nlink==1
                    and stat.S_IMODE(before.st_mode) in modes and before.st_size<=262144,'SNAPSHOT_UNSAFE')
            descriptor=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
            with os.fdopen(descriptor,'rb') as stream:
                require(stamp(os.fstat(stream.fileno()))==stamp(before),'SNAPSHOT_CHANGED')
                raw=stream.read(262145)
                require(stamp(os.fstat(stream.fileno()))==stamp(before),'SNAPSHOT_CHANGED')
            require(stamp(path.lstat())==stamp(before),'SNAPSHOT_CHANGED')
            return json.loads(raw),raw
        manifest,_=protected_json(release/'artifact-manifest.json',{0o600,0o640})
        original,raw=protected_json(release/'deployment-config.json',{0o600})
        require(all(manifest.get(key)==release.name for key in ['commit','installedRevision','resolvedRevision'])
                and manifest.get('deploymentConfigSha256')==hashlib.sha256(raw).hexdigest()
                and original['environment']['namespace']==namespace,'ORIGINAL_IDENTITY_UNPROVEN')
        if manifest.get('runtime')=='native':
            selected=manifest.get('nativeServices',{}).get('productionRunner',production_service)
        else:
            selected=namespace+'-runner.service' if 'instance' in original['environment'] else 'relay-runner.service'
        require(selected in ['relay-runner.service',namespace+'-runner.service'],'ORIGINAL_SERVICE_INVALID')
        production_service=selected
        result['productionService']=selected
    elif install.exists():
        require(not any(install.iterdir()) or result['operationPending']
                or {path.name for path in install.iterdir()}=={'releases'},'UNOWNED_PARTIAL_INSTALLATION')
    units=[production_service,*[namespace+suffix for suffix in [
        '-app-server.service','-app-server-control.service','-app-server-control.socket',
        '-owner-app-server-proxy.service','-owner-app-server-proxy.socket',
        '-native-github-broker.service','-native-github-broker.socket']]]
    for unit in units:
        path=root/'etc/systemd/system'/unit
        if not os.path.lexists(path):continue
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
    return result


if __name__=='__main__':
    try:
        payload=json.load(sys.stdin)
        print(json.dumps(inventory(payload['namespace'],payload['pool'],payload['productionService']),sort_keys=True))
    except Exception as error:
        code=str(error)
        print(code if re.fullmatch('NATIVE_INVENTORY_[A-Z_]{1,100}',code) else 'NATIVE_INVENTORY_UNPROVEN',file=sys.stderr)
        raise SystemExit(1)
