#!/usr/bin/env python3
"""Exercise installed Native Unix boundaries in private filesystem/PID/network namespaces.

Ansible tasks, key/token ownership, fixed wrappers, source verification and CLI
smoke parsing execute product code. The external CLI distribution is a labeled
deterministic fixture; real official CLI/App Server/service proofs are separate.
No host account, service, installed path, credential or GitHub state is changed.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile

REPO=Path(__file__).resolve().parents[3]


def require_supported_node():
    prerequisite='INSTALLED_RUNTIME_NODE_REQUIRED: Node >=22 required'
    try:result=subprocess.run(['node','--version'],text=True,capture_output=True,timeout=10)
    except (OSError,subprocess.TimeoutExpired,UnicodeError):
        raise SystemExit(prerequisite+'; active node unavailable') from None
    match=re.fullmatch(r'v(\d+)\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?',result.stdout.strip())
    if result.returncode or not match:raise SystemExit(prerequisite+'; active node --version failed')
    if int(match[1])<22:raise SystemExit(prerequisite+'; active node reports '+result.stdout.strip())


def run(argv,**options):
    result = subprocess.run(list(map(str,argv)),text=True,capture_output=True,**options)
    if result.returncode:
        sys.stderr.write((result.stdout + result.stderr)[-24000:])
        result.check_returncode()
    return result


def write(path,text,mode=0o644):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(text);path.chmod(mode)


def proof(stage):
    assert os.geteuid()==0 and Path(stage).is_absolute()
    stage=Path(stage);source=stage/'source';fs=stage/'fs'
    # This process is PID1 in a fresh namespace; all writes below are private.
    assert Path('/proc/1/cmdline').read_bytes().startswith(os.fsencode(sys.executable))
    for name in ['etc','opt','var/lib','var/log','var/cache','run','tmp','root','usr/local/bin','usr/local/sbin']:
        target=Path('/')/name;private=fs/name;private.mkdir(parents=True,exist_ok=True)
        run(['mount','--bind',private,target])
    Path('/tmp').chmod(0o1777)
    Path('/run/lock').mkdir(mode=0o755)
    run(['mount','--bind',stage/'tools/systemctl','/bin/systemctl'])
    os.environ.update(PATH=stage.joinpath('tools').as_posix()+':'+os.environ['PATH'],HOME='/root',PYTHONDONTWRITEBYTECODE='1')
    sys.dont_write_bytecode=True
    sys.path.insert(0,str(source/'deploy'))
    import config
    from native_maintenance import installed,verify
    from source_verification import ProtectedFiles,git_tree_identity
    import native_operation
    import yaml
    value=json.loads((source/'deploy/example.json').read_text());ns='relay-native-proof'
    value['environment'].update(namespace=ns,reviewerUser='rproof-reviewer',codexWorkGroup='rproof-work',
        appServer=False,codexTokenRequired=True,localApply={'configPath':'deploy/relay.json'})
    value['environment'].pop('ingress',None)
    value['environment']['runner'].update(user='rproof-production',name='rproof-production')
    value['environment']['generalRunner'].update(user='rproof-general',name='rproof-general')
    value['consumer']['runtimeUser']='rproof-cli'
    value['consumer']['paths']={key:path.replace('/etc/codex-relay','/etc/'+ns)
                               for key,path in value['consumer']['paths'].items()}
    for role in ['writer','reviewer']:
        value['environment'][role+'Credential']={'sourceKeyFile':'/run/owner-fixture/'+role+'.pem'}
        write(Path('/run/owner-fixture')/(role+'.pem'),'synthetic-'+role+'-credential\n',0o600)
    value['environment']['codexCredential']={'sourceTokenFile':'/run/owner-fixture/cli-token'}
    write(Path('/run/owner-fixture/cli-token'),'synthetic-cli-access\n',0o600)
    value=config.loads(json.dumps(value),source);values=config.compile_inputs(value)
    for name in ['rproof-production','rproof-general']:
        run(['groupadd','--system',name]);run(['useradd','--system','--no-create-home','--gid',name,'--shell','/usr/sbin/nologin',name])
    # Supply only the external distribution. Preserve official package topology;
    # the real package guard qualifies and normalizes its Unix boundaries.
    release=Path('/opt')/ns/'codex-runtime/package-home/packages/standalone/releases/0.180.0-x86_64-unknown-linux-musl'
    binary=release/'bin/codex';release.mkdir(parents=True)
    write(binary,'''#!/usr/bin/node
import {readFileSync,writeFileSync} from 'node:fs';
if(process.argv.includes('--version')) {console.log('codex-cli 0.180.0');process.exit(0)}
let input='';for await(const chunk of process.stdin) input+=chunk;
const root=process.env.CODEX_HOME;
writeFileSync(root+'/last-smoke.json',JSON.stringify({uid:process.getuid(),gid:process.getgid(),argv:process.argv.slice(2),home:process.env.HOME,codexHome:root,tokenSeen:process.env.CODEX_ACCESS_TOKEN==='synthetic-cli-access',prompt:input}),{mode:0o600});
let mode='success';try{mode=readFileSync(root+'/fixture-mode','utf8').trim()}catch{}
console.log(JSON.stringify({type:'thread.started',thread_id:'00000000-0000-0000-0000-000000000001'}));
if(mode==='failure'){console.log(JSON.stringify({type:'turn.failed',error:{message:'private deterministic refusal'}}));process.exit(1)}
console.log(JSON.stringify({type:'item.completed',item:{type:'agent_message',text:mode==='wrong'?'unexpected':'relay-native-cli-smoke-complete'}}));
console.log(JSON.stringify({type:'turn.completed',usage:{}}));
''',0o755)
    for path in [release.parent.parent/'current',Path('/opt')/ns/'codex-runtime/package-bin/codex',Path('/opt')/ns/'codex-runtime/bin/codex']:
        path.parent.mkdir(parents=True,exist_ok=True);path.symlink_to(release if path.name=='current' else binary)
    revision=(stage/'identity.json').read_text();identity=json.loads(revision)
    destination=Path('/opt')/ns/'releases'/identity['revision']/'reviewed-source'
    shutil.copytree(source,destination)
    for path in [destination,*destination.rglob('*')]:
        if not path.is_symlink():path.chmod(path.stat().st_mode&~0o022)
    write(destination/'.relay-source.json',json.dumps(identity))
    raw=json.dumps(value)
    write(destination.parent/'deployment-config.json',raw,0o600)
    write(destination.parent/'artifact-manifest.json',json.dumps({'runtime':'native','commit':identity['revision'],
        'installedRevision':identity['revision'],'resolvedRevision':identity['revision'],'gitTree':identity['tree'],
        'deploymentConfigSha256':hashlib.sha256(raw.encode()).hexdigest(),'consumerRevision':None}),0o640)
    (destination.parents[2]/'current').symlink_to(destination.parent)
    assert git_tree_identity(ProtectedFiles(),str(destination))==identity['tree']
    backend=source/'deploy/ansible'
    defaults=yaml.safe_load((backend/'group_vars/all.yml').read_text())
    values.update(relay_deployment_profile='production',relay_upgrade_lifecycle_managed=True,
                  relay_runner_service_state_management='preserve')
    values.update(relay_release_commit=identity['revision'],relay_release_path=str(destination.parent))
    play=backend/'native-proof.yml'
    play.write_text(yaml.safe_dump([{'hosts':'localhost','connection':'local','gather_facts':False,
        'vars':{**defaults,**values},'roles':['relay_runtime','relay_codex_runtime','relay_native_github']}]))
    environment={**os.environ,'ANSIBLE_CONFIG':str(backend/'ansible.cfg'),'ANSIBLE_ROLES_PATH':str(backend/'roles'),
                 'ANSIBLE_NOCOLOR':'1','ANSIBLE_LOCAL_TEMP':str(stage/'ansible-local')}
    run(['ansible-playbook','-i','localhost,',play],env=environment,timeout=180)
    account=pwd.getpwnam('rproof-cli')
    assert Path('/etc/'+ns+'/codex-credentials/access-token').stat().st_uid==account.pw_uid
    def access(user,path,allowed):
        result=subprocess.run(['runuser','-u',user,'--','test','-r',path],capture_output=True)
        assert (result.returncode==0)==allowed
    for user in ['rproof-general','rproof-production','rproof-cli']:
        access(user,'/etc/'+ns+'/writer-credentials/github-app-private-key.pem',False)
        access(user,'/etc/'+ns+'/reviewer-credentials/github-app-private-key.pem',False)
        access(user,'/etc/'+ns+'/codex-credentials/access-token',user=='rproof-cli')
    context=installed(destination)
    assert json.loads(run([Path('/opt')/ns/'relay-native-maintenance','verify']).stdout)=={'status':'NATIVE_RUNTIME_VERIFIED','revision':identity['revision']}
    wrapper=Path('/opt')/ns/'relay-codex-smoke'
    assert json.loads(run([wrapper,'--owner-smoke']).stdout)['status']=='CLI_SMOKE_PASS'
    event=json.loads(Path('/var/lib/'+ns+'/codex-home/last-smoke.json').read_text())
    assert event['uid']==account.pw_uid and event['gid']==account.pw_gid and event['tokenSeen']
    assert event['home']==event['codexHome']=='/var/lib/'+ns+'/codex-home'
    assert 'synthetic-cli-access' not in json.dumps(event)
    for mode in ['wrong','failure']:
        write(Path(event['home'])/'fixture-mode',mode)
        result=subprocess.run([wrapper,'--owner-smoke'],capture_output=True,text=True)
        assert result.returncode!=0 and result.stdout=='' and result.stderr=='CLI_SMOKE_UNPROVEN\n'
    original=(destination/'README.md').read_bytes()
    (destination/'README.md').write_bytes(original+b'\nchanged source\n')
    result=subprocess.run([Path('/opt')/ns/'relay-native-maintenance','verify'],capture_output=True,text=True)
    assert result.returncode!=0 and result.stdout==''
    (destination/'README.md').write_bytes(original)
    record=Path('/var/lib')/(ns+'-production-operation.json')
    first=native_operation.begin(record,identity['revision'],'none',{},config_digest=hashlib.sha256(raw.encode()).hexdigest())
    assert native_operation.begin(record,identity['revision'],'ignored',{},config_digest=first['configSha256'],recover=first['operationId'])==first
    native_operation.complete(record,first)
    assert not record.exists()
    assert not any((Path('/opt')/ns/name).exists() for name in ['relay-admission','relay-writer-controller','relay-codex-dispatch','relay-reviewer-readiness'])
    print('INSTALLED_NATIVE_RUNTIME_PASS='+json.dumps({'revision':identity['revision'],'gitTree':identity['tree'],
        'effects':'actual Ansible/Unix identities/key+token boundaries/source verification/fixed smoke/operation recovery',
        'modeled':'external CLI distribution and deterministic response','activatedServices':False,'modelCalls':0},sort_keys=True),flush=True)


def main():
    require_supported_node()
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--stage',type=Path)
    args=parser.parse_args()
    if args.stage:return proof(args.stage)
    if os.geteuid()!=0:raise SystemExit('Installed Native proof requires root in an owned disposable TEST namespace')
    with tempfile.TemporaryDirectory(prefix='relay-native-installed-',dir='/var/tmp') as directory:
        stage=Path(directory);stage.chmod(0o755)
        source=stage/'source';source.mkdir()
        archive=stage/'source.tar'
        with archive.open('wb') as stream:subprocess.run(['git','-C',str(REPO),'archive','HEAD'],check=True,stdout=stream)
        with tarfile.open(archive) as stream:
            assert all((m.isfile() or m.isdir()) and not m.name.startswith('/') and '..' not in Path(m.name).parts for m in stream.getmembers())
            stream.extractall(source)
        git=lambda *a:run(['git','-C',REPO,*a]).stdout.strip()
        identity={'revision':git('rev-parse','HEAD'),'tree':git('rev-parse','HEAD^{tree}')}
        (stage/'identity.json').write_text(json.dumps(identity))
        for path in ['etc','opt','var/lib','var/log','var/cache','run','tmp','root','usr/local/bin','usr/local/sbin']:(stage/'fs'/path).mkdir(parents=True,exist_ok=True)
        for name in ['passwd','group','nsswitch.conf','hosts','resolv.conf','ld.so.cache','login.defs']:
            if Path('/etc',name).exists():shutil.copyfile(Path('/etc',name),stage/'fs/etc'/name)
        shutil.copytree('/etc/pam.d',stage/'fs/etc/pam.d',symlinks=True)
        (stage/'fs/etc/security').mkdir()
        shutil.copyfile('/etc/security/limits.conf',stage/'fs/etc/security/limits.conf')
        # Synthetic locked entries; never copy host password hashes.
        write(stage/'fs/etc/shadow', ''.join(row.split(':')[0] + ':!:20000:0:99999:7:::\n'
              for row in (stage/'fs/etc/passwd').read_text().splitlines()), 0o600)
        write(stage/'fs/etc/gshadow', ''.join(row.split(':')[0] + ':!::\n'
              for row in (stage/'fs/etc/group').read_text().splitlines()), 0o600)
        shutil.copytree('/etc/ssl',stage/'fs/etc/ssl',symlinks=True)
        shutil.copytree('/etc/alternatives',stage/'fs/etc/alternatives',symlinks=True)
        shutil.copy2(Path(shutil.which('node')).resolve(),stage/'fs/usr/local/bin/node')
        (stage/'tools').mkdir()
        # Sibling role tasks query service facts only; activation is deliberately
        # outside this no-systemd namespace and has its separate actual TEST.
        write(stage/'tools/systemctl', '''#!/bin/sh
case "$*" in
 *ActiveState*) printf 'inactive\\n';;
 *MainPID*) printf '0\\n';;
esac
exit 0
''',0o755)
        result=subprocess.call(['unshare','--mount','--pid','--net','--fork','--kill-child','--mount-proc',
            '--propagation','private',sys.executable,str(Path(__file__).resolve()),'--stage',str(stage)])
        if result:return result
    return 0

if __name__=='__main__':raise SystemExit(main())
