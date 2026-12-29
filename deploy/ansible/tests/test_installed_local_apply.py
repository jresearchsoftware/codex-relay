"""Execute the installed helper's code admission with native protected fixtures."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from jinja2 import Environment, StrictUndefined
import pytest

ROOT = Path(__file__).resolve().parents[1]
HEAD = 'a' * 40
WORKFLOW_HEAD = 'b' * 40
CODE = ['deploy/relay-deploy.py', 'deploy/config.py', 'deploy/installed_config.py',
        'deploy/deployment_lock.py', 'deploy/ansible_transport.py', 'consumer/consumer-config.mjs',
        'deploy/native_installation.py', 'deploy/native_maintenance.py']


@pytest.fixture
def helper():
    if sys.platform != 'linux' or os.geteuid() != 0:
        pytest.skip('native root filesystem required')
    with tempfile.TemporaryDirectory(prefix='relay-installed-helper-', dir='/run') as temporary:
        root = Path(temporary)
        install = root / 'relay'
        release = install / 'releases' / HEAD
        deploy = release / 'reviewed-source/deploy'
        deploy.mkdir(parents=True)
        (install / 'current').symlink_to(release)
        marker = root / 'executed'
        for name in CODE:
            path = deploy.parent / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('')
            path.chmod(0o644)
        (deploy / 'relay-deploy.py').write_text(
            'import os,sys\nfrom pathlib import Path\n'
            'assert os.geteuid()==0 and os.environ["HOME"]=="/root"\n'
            f'assert sys.argv[1:] == ["--config", {str(release / "deployment-config.json")!r}, '
            f'"--phase", "apply", "--local-reconcile", "--expected-installed-head", {HEAD!r}, '
            f'"--workflow-consumer-revision", {WORKFLOW_HEAD!r}]\n'
            f'Path({str(marker)!r}).write_text("called")\n')
        template = (ROOT / 'roles/relay_runner/templates/relay-production-local-apply.j2').read_text()
        script = Environment(undefined=StrictUndefined).from_string(template).render(
            relay_local_apply_source='installed', relay_install_root=str(install))
        # This suite exercises the unmodified admission and fixed argv. The
        # mount-namespace transition is separately covered by the independent host-namespace
        # production-boundary fixture and requires host namespace capability.
        script = script.replace('/usr/bin/nsenter --mount=/proc/1/ns/mnt --', '/usr/bin/env')
        executable = root / 'helper'
        executable.write_text(script)
        executable.chmod(0o750)
        yield executable, deploy, marker


def test_installed_helper_uses_only_fixed_snapshot_and_exact_sha(helper):
    executable, _, marker = helper
    result = subprocess.run([str(executable), HEAD + ":" + WORKFLOW_HEAD], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert marker.read_text() == 'called'


@pytest.mark.parametrize('name', CODE)
@pytest.mark.parametrize('unsafe', ['writable', 'owner', 'symlink', 'hardlink'])
def test_unsafe_imported_code_is_rejected_before_execution(helper, name, unsafe):
    executable, deploy, marker = helper
    target = deploy.parent / name
    if unsafe == 'writable':
        target.chmod(0o664)
    elif unsafe == 'owner':
        os.chown(target, 65534, 65534)
    elif unsafe == 'symlink':
        original = target.with_suffix('.original')
        target.rename(original)
        target.symlink_to(original)
    else:
        os.link(target, target.with_suffix('.alias'))
    result = subprocess.run([str(executable), HEAD + ":" + WORKFLOW_HEAD], capture_output=True, text=True)
    assert result.returncode != 0
    assert 'INSTALLED_CODE_UNSAFE' in result.stderr
    assert not marker.exists()


@pytest.mark.parametrize('arguments', [[], [HEAD], [HEAD, '--authorize-apply-recovery'], ['main'],
                                       [HEAD + ':main'], ['c' * 40 + ':' + WORKFLOW_HEAD]])
def test_installed_helper_has_no_extra_argument_surface(helper, arguments):
    executable, _, marker = helper
    result = subprocess.run([str(executable), *arguments], capture_output=True, text=True)
    assert result.returncode != 0
    assert not marker.exists()


@pytest.fixture
def native_composition(request):
    """Real helper/export/Native callee; external target/backend effects stop at staging."""
    import json
    import shutil
    import tarfile
    import grp
    if sys.platform != 'linux' or os.geteuid() != 0:
        pytest.skip('root protected installed-source and cross-UID helper proof')
    temporary = tempfile.TemporaryDirectory(prefix='relay-native-local-composition-', dir='/run')
    request.addfinalizer(temporary.cleanup)
    base = Path(temporary.name);base.chmod(0o755)
    project = ROOT.parents[1]
    def git(directory, *args):
        return subprocess.check_output(['/usr/bin/git', '-c', 'core.hooksPath=/dev/null',
            '-c', 'core.fsmonitor=false', '-C', str(directory), *args], text=True,
            env={'PATH':'/usr/bin:/bin','HOME':'/nonexistent','GIT_CONFIG_NOSYSTEM':'1','GIT_CONFIG_GLOBAL':'/dev/null'}).strip()
    def construct(policy='checkout', original_consumer='b'*40, fault=None):
        directory = base / ('case-' + str(len(list(base.iterdir()))));directory.mkdir(mode=0o755)
        install = directory / 'opt/relay414-local'
        checkout, stage = directory/'checkout', directory/'state/production-apply'
        stage.mkdir(parents=True, mode=0o700)
        checkpoint, control, untrusted = directory/'composition.json', directory/'control.json', directory/'untrusted-executed'
        control.write_text(json.dumps({'fault':fault}));control.chmod(0o600)
        product = directory/'product';product.mkdir()
        for path in (project/'deploy').glob('*.py'):
            target=product/'deploy'/path.name;target.parent.mkdir(exist_ok=True);shutil.copyfile(path,target);target.chmod(0o644)
        for relative in ['deploy/installation-contract.json','deploy/ansible/group_vars/all.yml']:
            target=product/relative;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(project/relative,target)
        for path in (project/'consumer').glob('*.mjs'):
            target=product/'consumer'/path.name;target.parent.mkdir(exist_ok=True);shutil.copyfile(path,target)
        # Only external observation and the backend I/O are substituted. The
        # original CLI arguments, Native local binding and installed full-tree
        # verification run unchanged before the first composition checkpoint.
        entry=product/'deploy/relay-deploy.py'
        code=entry.read_text().rsplit("if __name__ == '__main__':",1)
        entry.write_text(code[0]+'if False:'+code[1]+'''
from types import SimpleNamespace
import native_installation as native
import installed_config as installed_checks
fixture_control=Path('''+repr(str(control))+''')
fixture_checkpoint=Path('''+repr(str(checkpoint))+''')
fixture_stage=Path('''+repr(str(stage))+''')
original_compile=native.compile_inputs
original_arguments=arguments
observed_main=[]
def compile_fixture(value):
    compiled=original_compile(value)
    compiled['relay_production_local_apply_stage_root']=str(fixture_stage)
    return compiled
native.compile_inputs=compile_fixture
def fixture_arguments():
    args=original_arguments()
    args.log_root=fixture_control.parent/'private-logs'
    fault=json.loads(fixture_control.read_text()).get('fault')
    if fault=='expected-head':args.expected_installed_head='e'*40
    elif fault=='consumer-head':args.consumer_revision='e'*40
    elif fault=='workflow-head':args.workflow_consumer_revision='e'*40
    elif fault=='config-bytes':args.config.write_bytes(args.config.read_bytes()+b'\\n')
    elif fault=='marker':
        marker=args.config.parent.parent/'.production-local-apply-head'
        marker.chmod(0o600);marker.write_text('e'*40+'\\n');marker.chmod(0o400)
    elif fault=='unsafe-git':
        (args.config.parent.parent/'.git/config').write_text('[core]\\nrepositoryformatversion=0\\nbare=false\\n[include]\\npath=/private/unrelated\\n')
    elif fault=='ssh-override':args.connection='ssh'
    elif fault=='stage-mode':args.config.parent.parent.chmod(0o750)
    elif fault=='config-mode':args.config.chmod(0o640)
    elif fault=='config-symlink':
        alternate=args.config.with_suffix('.original');args.config.rename(alternate);args.config.symlink_to(alternate)
    elif fault=='git-symlink':
        directory=args.config.parent.parent/'.git'
        alternate=directory.with_name('.git-original');directory.rename(alternate);directory.symlink_to(alternate)
    elif fault=='consumer-root':args.consumer_root=args.config.parent.parent
    return args
arguments=fixture_arguments
def public_main(repository,head):
    if json.loads(fixture_control.read_text()).get('fault')=='stale-main':raise ValueError('main-head-mismatch')
    observed_main.append([repository,head])
    if json.loads(fixture_control.read_text()).get('fault')=='snapshot-race':
        snapshot=Path(ROOT).parent/'deployment-config.json'
        snapshot.write_bytes(snapshot.read_bytes()+b'\\n')
    elif json.loads(fixture_control.read_text()).get('fault')=='config-race':
        path=fixture_arguments().config
        path.write_bytes(path.read_bytes()+b'\\n')
installed_checks.check_public_main=public_main
def qualify(target,key):
    assert target['connection']=='local'
native.qualify_identity=qualify
def target(argv_target,key,argv,**options):
    payload=json.loads(options.get('input') or '{}')
    value={'revision':Path(ROOT).parent.name,'operationPending':False,'operation':None,'pool':False}
    if 'packages' in payload:value={'status':'PASS'}
    return SimpleNamespace(returncode=0,stdout=json.dumps(value),stderr='')
native.run_target=target
apply_guard=lambda *_:SimpleNamespace(poll=lambda:None)
release_guard=lambda *_:None
report_failure=lambda *args,**kwargs:{'status':'unavailable'}
def checkpoint_backend(argv,cwd,env,log,*guards):
    inventory=Path(argv[argv.index('-i')+1])
    values=next(iter(json.loads(inventory.read_text())['all']['children']['relay']['hosts'].values()))
    fixture_checkpoint.write_text(json.dumps({'consumer':values['relay_consumer_revision'],
        'source':values['relay_source_identity']['revision'],'config':values['relay_installed_deployment_config'],
        'connection':values['ansible_connection'],'phase':values['relay_native_phase'],
        'mainReads':observed_main}))
    print('FIXTURE_NATIVE_COMPOSITION_REACHED')
    raise SystemExit(0)
run_backend=checkpoint_backend
raise SystemExit(main())
''')
        git(product,'init','--quiet','--template=');git(product,'add','.')
        git(product,'-c','user.name=Fixture','-c','user.email=fixture@example.invalid','commit','--quiet','-m','protected product')
        revision=git(product,'rev-parse','HEAD');tree=git(product,'rev-parse','HEAD^{tree}')
        release=install/'releases'/revision;source=release/'reviewed-source';source.mkdir(parents=True)
        archive=directory/'product.tar'
        subprocess.run(['/usr/bin/git','-C',str(product),'archive','--format=tar','--output='+str(archive),revision],check=True)
        with tarfile.open(archive) as stream:stream.extractall(source)
        for path in [directory/'opt',install,install/'releases',release,source,*source.rglob('*')]:
            path.chmod(0o755 if path.is_dir() or path.stat().st_mode&0o111 else 0o644)
        (install/'current').symlink_to(release)
        original=json.loads((project/'deploy/example.json').read_text())
        original['environment']['namespace']='relay414-local'
        original['environment']['runner']['user']='nobody'
        original['source']={'repository':'https://github.com/example/codex-relay.git','revision':'main'}
        original['consumer']['repository']='example/codex-relay' if policy=='installed' else 'example/consumer'
        for key,value in original['consumer']['paths'].items():original['consumer']['paths'][key]=value.replace('/codex-relay/','/relay414-local/')
        original['environment']['localApply']={'source':'installed'} if policy=='installed' else {'configPath':'deploy/relay.json'}
        snapshot=release/'deployment-config.json';snapshot.write_text(json.dumps(original)+'\n');snapshot.chmod(0o600)
        manifest={'runtime':'native','commit':revision,'resolvedRevision':revision,'installedRevision':revision,
            'gitTree':tree,'consumerRevision':original_consumer,
            'deploymentConfigSha256':__import__('hashlib').sha256(snapshot.read_bytes()).hexdigest()}
        (release/'artifact-manifest.json').write_text(json.dumps(manifest));(release/'artifact-manifest.json').chmod(0o640)
        (source/'.relay-source.json').write_text(json.dumps({'revision':revision,'tree':tree}));(source/'.relay-source.json').chmod(0o644)
        checkout.mkdir(mode=0o755)
        desired=json.loads(json.dumps(original))
        if policy=='checkout':desired['consumer']['generalRunnerPool']['desiredCapacity']=2
        if fault=='target-binding':desired['target']['host']='foreign.example.invalid'
        elif fault=='namespace-binding':
            desired['environment']['namespace']='foreign-relay'
            desired['consumer']['paths']={key:value.replace('/relay414-local/','/foreign-relay/')
                for key,value in desired['consumer']['paths'].items()}
        elif fault=='policy-binding':desired['environment']['localApply']['configPath']='deploy/other.json'
        elif fault=='product-binding':desired['source']['repository']='https://github.com/example/other.git'
        elif fault=='repository-binding':desired['consumer']['repository']='example/other'
        elif fault=='owner-binding':desired['consumer']['owner']='foreign'
        elif fault=='revision-binding':desired['source']['revision']='e'*40
        config_file=checkout/'deploy/relay.json';config_file.parent.mkdir();config_file.write_text(json.dumps(desired)+'\n');config_file.chmod(0o644)
        for name in ['sitecustomize.py','native_installation.py','deploy/config.py']:
            candidate=checkout/name;candidate.parent.mkdir(parents=True,exist_ok=True)
            candidate.write_text('from pathlib import Path\nPath('+repr(str(untrusted))+').touch()\nraise RuntimeError("untrusted consumer code")\n')
        git(checkout,'init','--quiet','--template=');git(checkout,'add','.')
        git(checkout,'-c','user.name=Fixture','-c','user.email=fixture@example.invalid','commit','--quiet','-m','exact consumer')
        consumer=git(checkout,'rev-parse','HEAD')
        git(checkout,'remote','add','origin','https://github.com/'+original['consumer']['repository']+'.git')
        if fault=='uncommitted':config_file.write_bytes(config_file.read_bytes()+b'\n')
        for path in [checkout,*checkout.rglob('*')]:os.chown(path,65534,grp.getgrnam('nogroup').gr_gid,follow_symlinks=False)
        if fault=='product-tamper':
            path=source/'deploy/native_inventory.py';path.write_text(path.read_text()+'\n# changed after source proof\n')
        template=(ROOT/'roles/relay_runner/templates/relay-production-local-apply.j2').read_text()
        script=Environment(undefined=StrictUndefined).from_string(template).render(
            relay_install_root=str(install),relay_local_apply_source=policy,
            relay_production_local_apply_checkout_root=str(checkout),relay_production_local_apply_stage_root=str(stage),
            relay_runner_user='nobody',relay_github_repository=original['consumer']['repository'],
            relay_consumer_deployment_config_relative='deploy/relay.json')
        script=script.replace('/usr/bin/nsenter --mount=/proc/1/ns/mnt --','/usr/bin/env')
        executable=directory/'local-apply';executable.write_text(script);executable.chmod(0o750)
        args=[revision+':'+consumer] if policy=='installed' else [consumer]
        result=subprocess.run([str(executable),*args],capture_output=True,text=True,timeout=30)
        return {'result':result,'checkpoint':json.loads(checkpoint.read_text()) if checkpoint.exists() else None,
            'consumer':consumer,'originalConsumer':original_consumer,'snapshot':snapshot,'original':original,
            'desired':desired,'revision':revision,'untrusted':untrusted,'stage':stage}
    return construct


@pytest.mark.parametrize('policy,original_consumer',[('checkout','b'*40),('checkout',None),('installed','b'*40),('installed',None)])
def test_rendered_helper_reaches_actual_native_callee_with_correct_consumer_provenance(native_composition,policy,original_consumer):
    observed=native_composition(policy,original_consumer)
    result=observed['result']
    assert result.returncode==0,result.stdout+result.stderr
    checkpoint=observed['checkpoint']
    assert checkpoint['phase']=='stage' and checkpoint['connection']=='local'
    assert checkpoint['source']==observed['revision']
    assert checkpoint['consumer']==(observed['consumer'] if policy=='checkout' else original_consumer)
    assert json.loads(checkpoint['config'])==observed['desired']
    assert checkpoint['mainReads']==[[observed['original']['consumer']['repository'],observed['consumer']]]
    assert not observed['untrusted'].exists() and list(observed['stage'].iterdir())==[]
    assert json.loads(observed['snapshot'].read_text())==observed['original']


@pytest.mark.parametrize('fault',['expected-head','consumer-head','workflow-head','config-bytes','marker',
                                  'unsafe-git','ssh-override','stale-main','uncommitted','stage-mode','config-mode',
                                  'config-symlink','git-symlink','consumer-root','snapshot-race','config-race',
                                  'target-binding','namespace-binding','policy-binding','product-binding',
                                  'repository-binding','owner-binding','revision-binding','product-tamper'])
def test_rendered_checkout_helper_refuses_unbound_or_changed_inputs_before_native_backend(native_composition,fault):
    observed=native_composition(fault=fault)
    result=observed['result']
    assert result.returncode!=0,result.stdout+result.stderr
    if fault.endswith('-binding'):
        assert 'LOCAL_CHECKOUT_BINDING_INVALID' in result.stderr,result.stdout+result.stderr
    elif fault=='product-tamper':
        assert 'INSTALLED_SOURCE_TREE_CHANGED' in result.stderr,result.stdout+result.stderr
    assert observed['checkpoint'] is None and not observed['untrusted'].exists()
    assert list(observed['stage'].iterdir())==[]
    assert json.loads(observed['snapshot'].read_text())==observed['original']
