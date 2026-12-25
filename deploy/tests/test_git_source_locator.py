"""Preserve only proven TEST qualification through verify/replay/resume."""
import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
from types import SimpleNamespace

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'deploy'))
from test_model_consumer import installed as installed_model, native_read
import config as configuration
import installed_config
from git_source_locator import expected_locator, resume_receipt
from workflow_fixture import copy_workflow_source

spec = importlib.util.spec_from_file_location('locator_backend', ROOT / 'deploy/relay-deploy.py')
backend = importlib.util.module_from_spec(spec)
spec.loader.exec_module(backend)

HEAD, CONFIG_HEAD, BLOB = 'a' * 40, 'b' * 40, 'c' * 40
SNAPSHOT_DIGEST = 'd' * 64


@pytest.fixture
def pair():
    config = {'source': {'repository': 'https://github.com/example/product.git', 'revision': HEAD},
              'consumer': {'owner': 'Owner'}, 'environment': {'localApply': {
                  'source': 'git', 'repository': 'example-org/private-config', 'configPath': 'test/relay.json'}}}
    raw = (json.dumps(config, indent=2) + '\n').encode()
    receipt = {'product_repository': 'example/product', 'product_sha': HEAD,
               'config_repository': 'example-org/private-config', 'config_path': 'test/relay.json',
               'config_sha': CONFIG_HEAD, 'config_blob_sha': BLOB,
               'config_sha256': hashlib.sha256(raw).hexdigest(),
               'source_policy': 'test-qualified-exact', 'workflow_run_id': 123, 'action': 'apply'}
    manifest = {'commit': HEAD, 'resolvedRevision': HEAD, 'installedRevision': HEAD,
                'deploymentConfigSha256': SNAPSHOT_DIGEST, 'gitConfigReceipt': copy.deepcopy(receipt)}
    return config, raw, receipt, manifest


def test_exact_test_evidence_preserves_pin_without_mutating_input_or_receipt(pair):
    config, raw, receipt, _ = pair
    before = copy.deepcopy((config, receipt))
    locator = expected_locator(config, HEAD, receipt, raw)
    assert locator == {'repository': 'example-org/private-config', 'configPath': 'test/relay.json',
                       'owner': 'Owner', 'productRepository': 'example/product', 'qualificationProductSha': HEAD}
    assert (config, receipt) == before


@pytest.mark.parametrize('receipt', [None, {}, {'source': 'owner-file'},
    {'source_policy': 'accepted-main'}, {'source_policy': 'accepted-ancestor'}])
def test_ordinary_sources_never_create_pin(pair, receipt):
    config, raw, _, _ = pair
    assert 'qualificationProductSha' not in expected_locator(config, HEAD, receipt, raw)
    config['environment']['localApply'] = {'source': 'installed'}
    assert expected_locator(config, HEAD, receipt, raw) == {}


@pytest.mark.parametrize('field,value', [
    ('product_sha', 'e' * 40), ('product_repository', 'example/other'),
    ('config_repository', 'example/other'), ('config_path', '../test/relay.json'),
    ('config_sha256', 'e' * 64), ('config_sha', 'main'), ('config_blob_sha', 'refs/pull/1/head')])
def test_wrong_receipt_binding_fails_without_disclosing_values(pair, field, value):
    config, raw, receipt, _ = pair
    receipt[field] = value
    with pytest.raises(ValueError, match='^git-source-locator-receipt-binding$'):
        expected_locator(config, HEAD, receipt, raw)


def test_changed_raw_bytes_revision_or_non_git_source_cannot_retain_pin(pair):
    config, raw, receipt, _ = pair
    for revision, content in [(HEAD, raw + b' '), ('f' * 40, raw), ('main', raw), (HEAD, None)]:
        with pytest.raises(ValueError, match='^git-source-locator-receipt-binding$'):
            expected_locator(config, revision, receipt, content)
    for source_revision in ['main', 'refs/pull/1/head', 'f' * 40]:
        config['source']['revision'] = source_revision
        with pytest.raises(ValueError, match='^git-source-locator-receipt-binding$'):
            expected_locator(config, HEAD, receipt, raw)
    config['environment']['localApply'] = {'source': 'installed'}
    with pytest.raises(ValueError, match='^git-source-locator-receipt-binding$'):
        expected_locator(config, HEAD, receipt, raw)


@pytest.mark.parametrize('placement', ['localApply', 'source', 'root'])
def test_git_input_cannot_introduce_qualification_or_receipt_policy(placement):
    config = json.loads((ROOT / 'deploy/example.json').read_text())
    config['environment']['localApply'] = {'source': 'git', 'repository': 'example-org/private-config',
                                         'configPath': 'test/relay.json'}
    target = {'localApply': config['environment']['localApply'], 'source': config['source'], 'root': config}[placement]
    target['qualificationProductSha' if placement == 'localApply' else 'source_policy'] = (
        HEAD if placement == 'localApply' else 'test-qualified-exact')
    with pytest.raises(configuration.InvalidConfig):
        configuration.loads(json.dumps(config), ROOT)


def test_resume_uses_original_pair_and_distinct_snapshot_and_git_hashes(pair):
    config, raw, receipt, manifest = pair
    assert SNAPSHOT_DIGEST != receipt['config_sha256']
    original = resume_receipt(config, HEAD, manifest, SNAPSHOT_DIGEST, raw)
    assert original == receipt and original is not receipt
    assert expected_locator(config, HEAD, original, raw)['qualificationProductSha'] == HEAD
    original['workflow_run_id'] = 999
    assert manifest['gitConfigReceipt']['workflow_run_id'] == 123


@pytest.mark.parametrize('change', ['head', 'snapshot', 'raw', 'receipt', 'policy'])
def test_resume_rejects_unbound_installed_evidence(pair, change):
    config, raw, receipt, manifest = pair
    if change == 'head':
        manifest['resolvedRevision'] = 'e' * 40
    elif change == 'snapshot':
        manifest['deploymentConfigSha256'] = 'e' * 64
    elif change == 'raw':
        raw += b' '
    elif change == 'receipt':
        manifest['gitConfigReceipt']['config_repository'] = 'example/other'
    else:
        manifest['gitConfigReceipt']['source_policy'] = 'unverified'
    with pytest.raises(ValueError, match='^git-source-locator-receipt-binding$'):
        resume_receipt(config, HEAD, manifest, SNAPSHOT_DIGEST, raw)


def test_backend_reads_original_protected_manifest_only_after_installed_verification(pair, monkeypatch):
    config, raw, receipt, manifest = pair
    events = []
    source = Path('/opt/fixture/releases') / HEAD / 'reviewed-source'

    def verify(path, revision, **kwargs):
        assert path == source and revision == HEAD and kwargs == {'require_local_apply': False}
        events.append('verify')
        return copy.deepcopy(config), SNAPSHOT_DIGEST, 'e' * 40

    def read(path, modes):
        assert events == ['verify']
        assert path == source.parent / 'artifact-manifest.json' and modes == {0o640, 0o600}
        events.append('protected-manifest')
        return json.dumps(manifest).encode(), None

    monkeypatch.setattr(installed_config, 'verify', verify)
    monkeypatch.setattr(installed_config, 'read_protected', read)
    consumer, original, anchored = backend.resume_configuration(config, raw, HEAD, '/opt/fixture', {})
    assert consumer == 'e' * 40 and original == receipt and not anchored
    assert events == ['verify', 'protected-manifest']


def test_backend_failed_verification_or_changed_installed_values_prevents_manifest_read(pair, monkeypatch):
    config, raw, _, _ = pair
    reads = []
    monkeypatch.setattr(installed_config, 'read_protected', lambda *args: reads.append(args))

    def blocked(*args, **kwargs):
        raise ValueError('installed-source-head')

    monkeypatch.setattr(installed_config, 'verify', blocked)
    with pytest.raises(ValueError, match='installed-source-head'):
        backend.resume_configuration(config, raw, HEAD, '/opt/fixture', {})
    monkeypatch.setattr(installed_config, 'verify', lambda *args, **kwargs: ({}, SNAPSHOT_DIGEST, 'e' * 40))
    with pytest.raises(configuration.InvalidConfig, match='git-resume-installed-config-binding'):
        backend.resume_configuration(config, raw, HEAD, '/opt/fixture', {})
    assert reads == []


def test_legacy_resume_keeps_existing_installed_policy_check_without_manifest_read(pair, monkeypatch):
    config, raw, _, _ = pair
    config['environment']['localApply'] = {'source': 'installed'}
    calls = []

    def verify(*args, **kwargs):
        calls.append(kwargs)
        return config, SNAPSHOT_DIGEST, 'e' * 40

    monkeypatch.setattr(installed_config, 'verify', verify)
    monkeypatch.setattr(installed_config, 'read_protected', lambda *args: pytest.fail('unexpected manifest read'))
    assert backend.resume_configuration(config, raw, HEAD, '/opt/fixture', {}) == ('e' * 40, None, False)
    assert calls == [{}]


def test_model_only_apply_stop_resume_checks_effective_model_and_live_gate(installed_model, pair, monkeypatch, capsys):
    from contextlib import nullcontext
    import tempfile
    from jinja2 import Template
    import owner_lifecycle as owner
    from model_transition import desired_manifest, canonical

    f = installed_model
    source = f['source']
    install = source.parents[2]
    config, _, receipt, manifest = pair
    config['consumer'] = f['desired']['consumer']
    config['environment']['namespace'] = install.name
    raw = canonical(config)
    receipt.update(config_sha256=hashlib.sha256(raw).hexdigest(),
                   config_repository_id=1, product_repository_id=2)
    manifest.update(consumerRevision=CONFIG_HEAD, gitTree=BLOB)
    (source / '.relay-source.json').write_text(json.dumps({'revision': HEAD, 'tree': BLOB}))
    shutil.copyfile(ROOT / 'deploy/installation-contract.json', source / 'deploy/installation-contract.json')
    gate = install / 'relay-admission'
    template = ROOT / 'deploy/ansible/roles/relay_controller/templates/relay-admission.j2'
    consumer_file = f['config_root'] / 'consumer.json'
    gate.write_text(Template(template.read_text()).render(relay_install_root=str(install),
        relay_consumer_config_path=str(consumer_file), relay_github_repository=config['consumer']['repository'],
        relay_writer_claim_root=str(f['claims'])))
    gate.chmod(0o750)
    def status():
        return json.loads(subprocess.check_output([gate, 'status'], text=True, timeout=30))

    # Substitute Git transport, namespace paths and service checks. Use the
    # installed publisher, admission CLI, consumer parser and pair readbacks.
    binding = expected_locator(config, HEAD, receipt, raw)
    monkeypatch.setattr(owner, 'git_anchor', lambda *_: (install, binding, manifest))
    monkeypatch.setattr(owner.git_intent, 'resolve_pair', lambda *_: {'config_bytes': raw, 'receipt': receipt})
    monkeypatch.setattr(owner, 'acquire_source', lambda *_args, **_kw: source)
    monkeypatch.setattr(owner.repository_source, 'consumer_access',
                        lambda *_: nullcontext(SimpleNamespace(head=HEAD, token=None)))
    temporary = tempfile.TemporaryDirectory
    monkeypatch.setattr(tempfile, 'TemporaryDirectory', lambda **_: temporary(dir=f['root']))
    monkeypatch.setattr(owner, 'selected_config', lambda *_: (config, {'relay_install_root': str(install)}))
    monkeypatch.setattr(installed_config, 'loads', lambda content, _: json.loads(content))
    read = installed_config.read_protected
    monkeypatch.setattr(owner, 'read_protected',
                        lambda path, *a, **kw: read(consumer_file if path == Path('/etc') / install.name / 'consumer.json'
                                                   else path, *a, **kw))
    parents = installed_config.protected_parents
    monkeypatch.setattr(owner, 'protected_parents', lambda path: parents(f['root'] / 'entry' if
                        path.parent.name == 'production-apply' else path))
    acquire = owner.acquire
    monkeypatch.setattr(owner, 'acquire', lambda path: acquire(f['root'] / Path(path).name))
    postchecks = []
    def primitive(argv, **kwargs):
        if argv[argv.index('--phase') + 1] == 'install':
            assert f['apply']()
            manifest.update(desired_manifest(manifest, receipt, raw, '12345678-1234-1234-1234-123456789abc'))
            for name, data, mode in [('artifact-manifest.json', canonical(manifest), 0o640),
                                     ('deployment-config.json', raw, 0o600)]:
                (source.parent / name).write_bytes(data)
                (source.parent / name).chmod(mode)
            return SimpleNamespace(stdout_proofs={f'RELAY_INSTALL_MODEL_VERIFIED={HEAD};config={CONFIG_HEAD}'})
        state = status()
        assert state['phase'] == 'applying'
        _, _, anchored = backend.resume_configuration(config, raw, HEAD, install, state)
        assert anchored
        postchecks.append(state)
    monkeypatch.setattr(owner, 'public_primitive', primitive)

    def invoke(action):
        owner.run_git(f'git:{action}:{HEAD}:{CONFIG_HEAD}:31', 'synthetic')
    invoke('apply')
    invoke('stop')
    assert status()['phase'] == 'drained'
    invoke('resume')
    assert len(postchecks) == 1 and status()['phase'] == 'open'
    assert f'RELAY_OWNER_LIFECYCLE_RESULT=OPEN;requested={HEAD}' in capsys.readouterr().out
    loaded = native_read(f)
    assert loaded['profile']['cliModelId'] == config['consumer']['defaultProfile']['cliModelId']
    assert loaded['digest'] == f['initial']['consumerDigest'] == status()['consumerDigest']
    with pytest.raises(ValueError, match='git-consumer-readback-mismatch'):
        backend.resume_configuration(config, raw, HEAD, install, {'consumerDigest': '0' * 64})
    invoke('stop')
    current = json.loads(consumer_file.read_bytes())
    current['defaultProfile']['cliModelId'] = f['old']['consumer']['defaultProfile']['cliModelId']
    consumer_file.write_text(json.dumps(current))
    with pytest.raises(ValueError, match='git-consumer-readback-mismatch'):
        invoke('resume')
    assert status()['phase'] == 'recovery-required'


@pytest.fixture
def resume_cli(tmp_path, monkeypatch):
    """Execute cli.run and real projection logic with synthetic protected state."""
    import workflow_projection
    real_lstat = Path.lstat
    real_fstat = os.fstat
    config = configuration.load(ROOT / 'deploy/example.json', ROOT)
    config['source'] = {'repository': 'https://github.com/' + config['consumer']['repository'], 'revision': 'main'}
    config['environment']['localApply'] = {'source': 'git', 'repository': 'example-org/private-config',
                                         'configPath': 'test/relay.json'}
    config_path = tmp_path / 'desired.json'
    source = copy_workflow_source(tmp_path / 'source')
    consumer = tmp_path / 'consumer'
    consumer.mkdir()
    lock_path = tmp_path / 'synthetic-host.lock'
    lock_path.touch(mode=0o600)
    lock_fd = os.open(lock_path, os.O_RDWR)
    operation = '01234567-89ab-cdef-0123-456789abcdef'
    state = {'backend': [], 'projection': [], 'verify': [], 'manifest': [], 'mismatch': False}
    real_command = backend.command
    monkeypatch.setattr(backend, 'root_owned', lambda path: None)
    monkeypatch.setattr(backend.os, 'geteuid', lambda: 0)
    monkeypatch.setattr(backend, 'source_identity', lambda root: {'revision': HEAD, 'tree': 'f' * 40})
    monkeypatch.setattr(backend, 'command', lambda argv, **kwargs:
        json.dumps({'phase': 'applying', 'target': HEAD}) if str(argv[0]).endswith('/relay-admission')
        else real_command(argv, **kwargs))
    monkeypatch.setattr(backend.tempfile, 'gettempdir', lambda: str(tmp_path))
    expected_host_lock = Path('/var/lib/' + config['environment']['namespace'] + '-deployment.lock')

    def lock_metadata(fd):
        info = real_fstat(fd)
        return SimpleNamespace(st_mode=stat.S_IFREG | 0o600, st_uid=0, st_gid=0,
            st_nlink=1, st_dev=info.st_dev, st_ino=info.st_ino) if fd == lock_fd else info

    monkeypatch.setattr(backend.os, 'fstat', lock_metadata)
    monkeypatch.setattr(Path, 'lstat', lambda path, *args, **kwargs:
                        lock_metadata(lock_fd) if path == expected_host_lock else real_lstat(path, *args, **kwargs))
    strict_projection = backend.committed_projection

    def projection(*args, **kwargs):
        state['projection'].append('strict')
        return strict_projection(*args, **kwargs)

    monkeypatch.setattr(backend, 'committed_projection', projection)

    def verify(source, revision, **kwargs):
        state['verify'].append(kwargs)
        installed = copy.deepcopy(config)
        if state['mismatch']:
            installed['environment']['codexTokenRequired'] = not installed['environment']['codexTokenRequired']
        return installed, SNAPSHOT_DIGEST, state['consumer_revision']

    monkeypatch.setattr(installed_config, 'verify', verify)

    def protected_manifest(path, modes):
        assert state['verify'] and modes == {0o640, 0o600}
        state['manifest'].append('read')
        raw = config_path.read_bytes()
        receipt = {'product_repository': config['source']['repository'].removeprefix('https://github.com/'),
            'product_sha': HEAD, 'config_repository': 'example-org/private-config', 'config_path': 'test/relay.json',
            'config_sha': CONFIG_HEAD, 'config_blob_sha': BLOB, 'config_sha256': hashlib.sha256(raw).hexdigest(),
            'source_policy': 'accepted-main', 'workflow_run_id': 12, 'action': 'apply'}
        return json.dumps({'commit': HEAD, 'resolvedRevision': HEAD, 'installedRevision': HEAD,
            'deploymentConfigSha256': SNAPSHOT_DIGEST, 'gitConfigReceipt': receipt}).encode(), None

    monkeypatch.setattr(installed_config, 'read_protected', protected_manifest)

    def protected_postcheck(argv, cwd, env, log, guard=None, extra_guard=None):
        assert '--check' in argv and str(ROOT / 'deploy/ansible/site.yml') in argv
        values = json.loads(Path(argv[argv.index('-i') + 1]).read_text())['all']['children']['relay']['hosts']
        state['backend'].append(next(iter(values.values())))
        log.write('localhost : ok=1 changed=0 unreachable=0 failed=0\n'
                  + f"RELAY_INSTALLED_REVISION={HEAD};consumer={state['consumer_revision']};previous=none\n")
        return 0

    monkeypatch.setattr(backend, 'run_backend', protected_postcheck)

    def invoke(integration, *, git_mode=True, mismatch=False):
        config['environment']['localApply'] = ({'source': 'git', 'repository': 'example-org/private-config',
            'configPath': 'test/relay.json'} if git_mode else {'source': 'installed'})
        config_path.write_text(json.dumps(config))
        if integration == 'stale-compatible':
            previous = copy.deepcopy(config)
            previous['consumer'].pop('executionSlots')
            previous['environment']['generalRunner']['name'] += '-previous'
            workflow_projection.project(previous, 'e' * 40, ROOT, consumer)
        else:
            (consumer / 'README.md').write_text('Synthetic consumer without managed workflow publication.\n')
        env = {**os.environ, 'GIT_CONFIG_NOSYSTEM': '1', 'GIT_CONFIG_GLOBAL': '/dev/null'}
        for args in [('init', '--quiet', '--template=', '--initial-branch=main'), ('add', '.'),
                     ('-c', 'user.name=fixture', '-c', 'user.email=fixture@example.invalid',
                      'commit', '--quiet', '-m', 'synthetic consumer')]:
            subprocess.run(['git', '-C', str(consumer), *args], check=True, env=env, capture_output=True)
        state['consumer_revision'] = backend.clean_git(consumer)
        state['mismatch'] = mismatch
        proposed = workflow_projection.integration(config, HEAD, source, consumer, tmp_path / 'integration')
        assert proposed['compatibility'] == integration
        # Demonstrate that the obsolete strict gate rejects this real baseline.
        with pytest.raises(configuration.InvalidConfig, match='workflow-projection-target-mismatch'):
            strict_projection(config, HEAD, ROOT, consumer, state['consumer_revision'])
        monkeypatch.setattr(sys, 'argv', ['relay-deploy', '--config', str(config_path),
            '--consumer-root', str(consumer), '--phase', 'post-check', '--connection', 'local',
            '--resolved-revision', HEAD, '--local-lifecycle', '--lifecycle-operation', operation,
            '--lifecycle-lock-fd', str(lock_fd), '--log-root', str(tmp_path / 'logs')])
        previous_umask = os.umask(0o077)
        try:
            return backend.run(backend.arguments())
        finally:
            os.umask(previous_umask)

    try:
        yield invoke, state
    finally:
        os.close(lock_fd)


@pytest.mark.skipif(sys.platform != 'linux', reason='Linux lifecycle CLI')
@pytest.mark.parametrize('integration', ['stale-compatible', 'missing'])
def test_git_resume_cli_reaches_protected_postcheck_without_consumer_publication(resume_cli, integration):
    invoke, state = resume_cli
    invoke(integration)
    assert state['projection'] == []
    assert state['verify'] == [{'require_local_apply': False}] and state['manifest'] == ['read']
    assert len(state['backend']) == 1
    assert state['backend'][0]['relay_git_config_receipt']['product_sha'] == HEAD


@pytest.mark.skipif(sys.platform != 'linux', reason='Linux lifecycle CLI')
@pytest.mark.parametrize('integration', ['stale-compatible', 'missing'])
def test_legacy_resume_cli_keeps_strict_consumer_publication_gate(resume_cli, integration):
    invoke, state = resume_cli
    with pytest.raises(configuration.InvalidConfig, match='workflow-projection-target-mismatch'):
        invoke(integration, git_mode=False)
    assert state['projection'] == ['strict']
    assert state['verify'] == state['backend'] == []


@pytest.mark.skipif(sys.platform != 'linux', reason='Linux lifecycle CLI')
def test_git_resume_cli_rejects_changed_installed_snapshot_before_backend(resume_cli):
    invoke, state = resume_cli
    with pytest.raises(configuration.InvalidConfig, match='git-resume-installed-config-binding'):
        invoke('stale-compatible', mismatch=True)
    assert state['projection'] == state['manifest'] == state['backend'] == []
    assert state['verify'] == [{'require_local_apply': False}]


@pytest.mark.skipif(sys.platform != 'linux' or getattr(os, 'geteuid', lambda: 1)() != 0
                    or not shutil.which('ansible-playbook'), reason='native root localhost Ansible required')
@pytest.mark.parametrize('operation', ['no-op', 'replay', 'resume'])
def test_actual_locator_copy_check_mode_keeps_qualified_pair_unchanged(pair, tmp_path, operation):
    from ansible.plugins.filter.core import to_nice_json
    config, raw, receipt, manifest = pair
    actual = expected_locator(config, HEAD, receipt, raw)
    if operation == 'replay':
        receipt = {**receipt, 'workflow_run_id': 456}
    elif operation == 'resume':
        receipt = resume_receipt(config, HEAD, manifest, SNAPSHOT_DIGEST, raw)
    expected = expected_locator(config, HEAD, receipt, raw)
    target = tmp_path / 'deployment-source.json'
    target.write_text(to_nice_json(actual) + '\n')
    target.chmod(0o600)
    before = target.read_bytes()
    tasks = yaml.safe_load((ROOT / 'deploy/ansible/roles/relay_artifacts/tasks/installed-config.yml').read_text())
    task = next(t for t in tasks if t['name'] ==
                'Publish the protected Git source locator independently of installed desired values')
    play = tmp_path / 'play.yml'
    play.write_text(yaml.safe_dump([{'hosts': 'localhost', 'connection': 'local', 'gather_facts': False,
        'vars': {'relay_config_root': str(tmp_path), 'relay_deployment_source': expected,
                 'ansible_python_interpreter': '/usr/bin/python3', 'ansible_remote_tmp': str(tmp_path / 'remote')},
        'tasks': [task]}]))
    ansible_config = tmp_path / 'ansible.cfg'
    ansible_config.write_text('[defaults]\nretry_files_enabled=False\n')
    result = subprocess.run(['ansible-playbook', '-i', 'localhost,', '-c', 'local', '--check', str(play)],
        cwd=tmp_path, env={**os.environ, 'ANSIBLE_CONFIG': str(ansible_config), 'ANSIBLE_NOCOLOR': '1',
                          'ANSIBLE_LOCAL_TEMP': str(tmp_path / 'local'), 'HOME': str(tmp_path)},
        text=True, capture_output=True, timeout=60)
    assert result.returncode == 0, result.stdout + result.stderr
    assert re.search(r'localhost\s*:\s*ok=1\s+changed=0\s+unreachable=0\s+failed=0', result.stdout)
    assert target.read_bytes() == before


@pytest.mark.skipif(sys.platform != 'linux' or getattr(os, 'geteuid', lambda: 1)() != 0
                    or not shutil.which('ansible-playbook'), reason='native root localhost Ansible required')
def test_resume_postcheck_template_accepts_only_verified_model_publication(tmp_path):
    ansible = ROOT / 'deploy/ansible'
    role = ansible / 'roles/relay_controller'
    tasks = yaml.safe_load((role / 'tasks/runtime-entrypoints.yml').read_text())
    snapshot = next(t for t in tasks if t['name'] == 'Install the root-owned explicit consumer snapshot')
    # Standalone play retains the installed role task and its actual template.
    snapshot['ansible.builtin.template']['src'] = str(role / 'templates/consumer.json.j2')
    config = configuration.load(ROOT / 'deploy/example.json', ROOT)
    values = configuration.compile_inputs(config)
    current = copy.deepcopy(config['consumer'])
    current['defaultProfile']['executionDigestModel'] = 'synthetic-previous-model'
    target = tmp_path / 'consumer.json'
    target.write_text(json.dumps(current) + '\n')
    target.chmod(0o644)
    values.update(relay_consumer_config_path=str(target), relay_git_consumer_transition=False,
                  ansible_python_interpreter='/usr/bin/python3')
    play = tmp_path / 'play.yml'
    play.write_text(yaml.safe_dump([{'hosts': 'localhost', 'connection': 'local', 'gather_facts': False,
        'vars_files': [str(ansible / 'group_vars/all.yml')], 'vars': values, 'tasks': [snapshot]}]))
    before = target.read_bytes()
    for verified, changes in [(False, 1), (True, 0)]:
        result = subprocess.run(['ansible-playbook', '-i', 'localhost,', '--check', str(play),
            '-e', json.dumps({'relay_git_model_resume_verified': verified})], cwd=tmp_path,
            env={**os.environ, 'ANSIBLE_NOCOLOR': '1', 'ANSIBLE_LOCAL_TEMP': str(tmp_path / 'local'),
                 'ANSIBLE_REMOTE_TEMP': str(tmp_path / 'remote'), 'HOME': str(tmp_path)},
            text=True, capture_output=True, timeout=60)
        assert result.returncode == 0, result.stdout + result.stderr
        assert re.search(rf'localhost\s*:\s*ok=\d+\s+changed={changes}\s+unreachable=0\s+failed=0', result.stdout)
        assert target.read_bytes() == before
