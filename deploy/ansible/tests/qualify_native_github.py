#!/usr/bin/env python3
"""Qualify Native component lifecycle in an explicitly owned systemd container.

Real production roles, broker, Git/gh, Standard Codex and activation helper;
synthetic loopback GitHub and release identifiers only; actual Native deployment
operation records preserve the original service intent, without an admission fixture.
This is component/namespace proof, not a routed execution or consumer install.
"""
import argparse
import copy
from concurrent.futures import ThreadPoolExecutor
import hashlib
import grp
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

import yaml
from jinja2 import Environment, StrictUndefined

SOURCE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(SOURCE / 'deploy'))
import app_server_adoption as adoption
from config import app_server_identity
from native_github_lifecycle import Installation, FILES, LEGACY_FILES, LEGACY_LAUNCHER

ROOT = Path('/qualification/native-github')
REPO = 'example/shared'
NAMES = ['codex-relay', 'fixture-a', 'fixture-b', 'fixture-standard', 'codex-relay-native-github']


def run(argv, *, success=True, **kwargs):
    result = subprocess.run(list(map(str, argv)), text=True, capture_output=True, timeout=120, **kwargs)
    if success and result.returncode:
        raise AssertionError(f'Command failed: {argv}\n{result.stdout}\n{result.stderr}')
    return result


def write(path, content, mode=0o644):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    path.chmod(mode)


def apps(ns):
    i = NAMES.index(ns) * 10 + 1
    return {name: {'appId': str(1000 + i + n), 'installationId': str(2000 + i + n),
                   'privateKeyFile': '/etc/' + ns + '/keys/' + name + '.pem', 'repositories': [REPO]}
            for n, name in enumerate(['writer', 'reviewer'])}


def payload(ns, revision, enabled=True, default=False, legacy=False):
    return {'namespace': ns, 'revision': revision, 'source': str(ROOT / 'release/reviewed-source'),
            'enabled': enabled, 'default': default, 'adoptLegacy': legacy, 'users': ['root'], 'apps': apps(ns)}


def play(p, *, standard=False, binary=None, check=False, success=True, namespace_roots=False):
    ns = p['namespace']
    variables = {'relay_namespace': ns, 'relay_install_root': '/opt/' + ns,
                 'relay_config_root': '/etc/' + ns, 'relay_state_root': '/var/lib/' + ns,
                 'relay_release_commit': p['revision'], 'relay_release_path': str(ROOT / 'release'),
                 'relay_app_server_manage': standard, 'relay_native_github_enabled': p['enabled'],
                 'relay_native_github_default': p['default'], 'relay_native_github_adopt_legacy': p['adoptLegacy'],
                 'relay_native_github_users': p.get('users', ['root']), 'relay_github_repository': REPO,
                 'relay_writer_repositories': [REPO], 'relay_reviewer_repositories': [REPO]}
    for identity, app in p['apps'].items():
        for field, suffix in [('appId', 'app_id'), ('installationId', 'app_installation_id'),
                              ('privateKeyFile', 'credential_key_file')]:
            variables['relay_' + identity + '_' + suffix] = app[field]
    tasks = []
    if namespace_roots:
        # Exercise the actual owning metadata task for the namespace roots. In
        # particular, a valid namespace must not become the public registry or
        # the adopted owner's active credential state.
        source_tasks = yaml.safe_load((SOURCE / 'deploy/ansible/roles/relay_runtime/tasks/main.yml').read_text())
        roots = copy.deepcopy(next(task for task in source_tasks if task.get('name') == 'Create the protected Native installation namespaces'))
        roots['loop'] = [row for row in roots['loop'] if row['path'] in [
            '{{ relay_install_root }}', '{{ relay_config_root }}', '{{ relay_state_root }}']]
        assert len(roots['loop']) == 3
        variables.update(relay_group='root', relay_user='root')
        tasks.append(roots)
    if standard:
        runner = ns + '-run'
        work = ns + '-work'
        executable = Path('/opt', ns, 'bin/codex')
        executable.parent.mkdir(parents=True, exist_ok=True)
        if not executable.exists():
            shutil.copyfile(binary, executable)
            executable.chmod(0o755)
        variables.update(relay_general_runner_user=runner, relay_dispatch_user=runner,
                         relay_codex_work_group=work, relay_codex_binary_path=str(executable),
                         relay_codex_install_dir=str(executable.parent))
        tasks += [{'ansible.builtin.group': {'name': work, 'system': True}},
                  {'ansible.builtin.user': {'name': runner, 'system': True, 'create_home': False}},
                  {'ansible.builtin.file': {'path': '{{ item }}', 'state': 'directory', 'mode': '0755'},
                   'loop': ['/etc/' + ns, '/var/lib/' + ns]},
                  {'ansible.builtin.include_role': {'name': 'relay_codex_runtime', 'tasks_from': 'app-server.yml'}}]
    tasks += [{'ansible.builtin.include_role': {'name': 'relay_native_github'}}]
    document = [{'hosts': 'localhost', 'gather_facts': False, 'vars': variables, 'tasks': tasks}]
    with tempfile.NamedTemporaryFile(mode='w', dir=SOURCE / 'deploy/ansible', suffix='.yml') as fixture:
        yaml.safe_dump(document, fixture)
        fixture.flush()
        result = run([shutil.which('ansible-playbook'), '-i', 'localhost,', '-c', 'local',
                      *(['--check'] if check else []), fixture.name], success=success)
    (ROOT / (ns + ('-check.log' if check else '-apply.log'))).write_text(result.stdout)
    return result


def read_only(p, label, changed):
    result = play(p, check=True)
    (ROOT / ('read-only-' + label + '.log')).write_text(result.stdout)
    recap = re.findall(r'(?m)^localhost\s+:\s+ok=\d+\s+changed=(\d+)\s+unreachable=0\s+failed=0', result.stdout)
    assert len(recap) == 1 and (int(recap[0]) > 0) == changed, result.stdout


def client(ns, identity='writer', tool='gh', *, default=False, user=None, expect=True):
    command = ['/usr/local/bin/relay-native-github', *([] if default else ['--instance', ns]), identity, REPO, tool]
    command += ['api', 'repos/' + REPO, '--jq', '.fixtureActor'] if tool == 'gh' else ['ls-remote', 'https://github.com/' + REPO + '.git']
    if user:
        command = ['/usr/sbin/runuser', '-u', user, '--', *command]
    result = run(command, success=expect)
    if expect:
        assert result.stdout.strip() == ns + '/' + identity if tool == 'gh' else result.stdout.startswith('a' * 40)
    return result


RPC = r'''
import { pathToFileURL } from 'node:url';
let text=''; for await(const b of process.stdin) text+=b;
const p=JSON.parse(text);
const {connectAppServer}=await import(pathToFileURL(p.clientModule).href);
const c=await connectAppServer(p.controlSocket,{onNotification(){},ownsRequest(){return false;}});
try { console.log(JSON.stringify(await c.request('command/exec', {
  cwd:p.cwd,permissionProfile:':danger-full-access',timeoutMs:90000,outputBytesCap:2000000,command:p.command
}))); } finally {c.close();}
'''


def native(p, command):
    result = run(['/usr/bin/node', '--input-type=module', '--eval', RPC], input=json.dumps({
        **p, 'cwd': str(SOURCE), 'command': command}))
    return json.loads(result.stdout)


def pid(unit):
    return int(run(['systemctl', 'show', unit, '-p', 'MainPID', '--value']).stdout.strip())


def ordinary_lifecycle(p):
    ns = p['namespace']
    disabled = {**p, 'enabled': False}
    play(disabled, namespace_roots=True)
    first = Installation(disabled)
    assert not first.legacy and not first.references_legacy(first.binding())
    assert first.socket != '/run/codex-relay-native-github.sock'
    assert first.state != Path('/var/lib/codex-relay-native-github')
    assert first.registry != Path('/etc', ns)
    read_only(disabled, ns + '-fresh-disabled', False)
    play(disabled)
    enabled = {**p, 'enabled': True}
    play(enabled)
    live = pid(first.unit + '.service')
    for identity in ['writer', 'reviewer']:
        for tool in ['gh', 'git']:
            client(ns, identity, tool, default=p.get('default', False))
    play(enabled)
    assert pid(first.unit + '.service') == live
    read_only(enabled, ns + '-healthy-repeat', False)
    sentinel = first.state / 'unrelated-fixture'
    write(sentinel, 'ordinary-state-preserved', 0o600)
    play(disabled)
    assert Installation(disabled).recover()
    Installation(disabled).remove()
    assert not first.descriptor.exists() and not first.config.exists()
    assert sentinel.read_text() == 'ordinary-state-preserved'
    play(enabled)
    client(ns, default=p.get('default', False))
    play(disabled)
    read_only(disabled, ns + '-disabled-again', False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--disposable-test', action='store_true', required=True)
    parser.add_argument('--binary', type=Path, required=True)
    parser.add_argument('--legacy-source', type=Path, required=True)
    parser.add_argument('--revision', required=True)
    parser.add_argument('--fresh-only', action='store_true')
    args = parser.parse_args()
    os.environ['PATH'] = str(Path(sys.executable).parent) + ':/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin'
    assert os.geteuid() == 0 and Path('/.dockerenv').exists()
    assert {p.name for p in Path('/sys/class/net').iterdir()} == {'lo'}, 'Isolate TEST networking before qualification'
    assert Path('/run/systemd/private').is_socket() and not ROOT.exists()
    assert not any(path.exists() for path in [Path('/usr/local/bin/relay-native-github'),
        Path('/etc/codex-relay-native-github.json'), Path('/var/lib/codex-relay-native-github'),
        *[Path('/etc', ns) for ns in NAMES], *[Path('/opt', ns) for ns in NAMES]]), 'Use a fresh owned TEST container'
    ROOT.mkdir(parents=True)
    source = ROOT / 'release/reviewed-source'
    for name in [*FILES, 'deploy/native-github/relay-native-github',
                 'deploy/native-github/codex-relay-native-github.socket', 'deploy/native-github/codex-relay-native-github.service']:
        destination = source / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(SOURCE / name, destination)
    assert not (source / 'controller').exists(), 'Managed Native closure must not require Controller executables'
    mock = ROOT / 'github'
    mock.mkdir(mode=0o700)
    run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '2', '-subj', '/CN=api.github.com',
         '-addext', 'subjectAltName=DNS:api.github.com,DNS:github.com', '-keyout', mock / 'server.key', '-out', mock / 'server.crt'])
    shutil.copyfile(mock / 'server.crt', '/usr/local/share/ca-certificates/native-fixture.crt')
    run(['update-ca-certificates'])
    with open('/etc/hosts', 'a') as hosts:
        hosts.write('\n127.0.0.1 api.github.com github.com\n')
    binding = {}
    for ns in NAMES:
        for identity, app in apps(ns).items():
            key = Path(app['privateKeyFile'])
            key.parent.mkdir(parents=True, exist_ok=True)
            run(['openssl', 'genrsa', '-out', key, '2048'])
            key.chmod(0o600)
            binding[app['installationId']] = {'instance': ns, 'identity': identity, 'appId': app['appId']}
        write(Path('/etc/systemd/system', ns + '-native-github-broker.service.d/fixture-ca.conf'),
              '[Service]\nEnvironment=NODE_EXTRA_CA_CERTS=/usr/local/share/ca-certificates/native-fixture.crt\n')
    write(mock / 'apps.json', json.dumps(binding), 0o600)
    api_log = open(ROOT / 'mock.log', 'w')
    api = subprocess.Popen([sys.executable, str(SOURCE / 'deploy/ansible/tests/fixtures/native-github-api.py'), str(mock)],
                           stdout=api_log, stderr=api_log)
    try:
        time.sleep(.5)
        assert api.poll() is None
        if args.fresh_only:
            for ns in ['codex-relay', 'codex-relay-native-github']:
                ordinary_lifecycle(payload(ns, args.revision, default=ns == 'codex-relay'))
            events = json.loads((mock / 'events.json').read_text())
            assert sum(e['kind'] == 'issue' for e in events) == sum(e['kind'] == 'retire' for e in events)
            report = {'candidate': args.revision, 'ordinaryNamespaceMatrix': 'PASS',
                      'controllerFreeManagedRuntime': True, 'githubTransport': 'synthetic-loopback',
                      'namespaces': ['codex-relay', 'codex-relay-native-github'],
                      'routedExecution': False, 'fullConsumerInstall': False}
            write(ROOT / 'report.json', json.dumps(report, indent=2))
            print(json.dumps(report, sort_keys=True))
            return
        # Reproduce the accepted separate installation before adopting it.
        for name in LEGACY_FILES:
            old = Path('/opt/codex-relay-native-github') / name
            old.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(args.legacy_source / name, old)
        write(Path('/usr/local/bin/relay-native-github'), LEGACY_LAUNCHER.decode(), 0o755)
        Path('/opt/codex-relay-native-github/client-state').mkdir(mode=0o755)
        write(Path('/etc/codex-relay-native-github.json'), json.dumps(apps('codex-relay')), 0o600)
        Path('/var/lib/codex-relay-native-github').mkdir(mode=0o700)
        legacy_sentinel = Path('/var/lib/codex-relay-native-github/unrelated-fixture')
        write(legacy_sentinel, 'legacy-unrelated-state-preserved', 0o600)
        run(['groupadd', '--system', 'codex-relay-native-github'])
        legacy_user = 'fixture-legacy-client'
        run(['useradd', '--system', '--gid', 'codex-relay-native-github', '--no-create-home',
             '--shell', '/usr/sbin/nologin', legacy_user])
        for suffix in ['socket', 'service']:
            shutil.copyfile(SOURCE / ('deploy/native-github/codex-relay-native-github.' + suffix),
                            '/etc/systemd/system/codex-relay-native-github.' + suffix)
        write(Path('/etc/systemd/system/codex-relay-native-github.service.d/fixture-ca.conf'),
              '[Service]\nEnvironment=NODE_EXTRA_CA_CERTS=/usr/local/share/ca-certificates/native-fixture.crt\n')
        run(['systemctl', 'daemon-reload'])
        run(['systemctl', 'enable', '--now', 'codex-relay-native-github.socket'])
        client('codex-relay', default=True)
        client('codex-relay', user=legacy_user, default=True)
        prod = payload('codex-relay', args.revision, default=True, legacy=True)
        prod['users'].append(legacy_user)
        initial_legacy_pid = pid('codex-relay-native-github.service')
        try:
            Installation({**prod, 'users': ['root']}).reconcile()
            raise AssertionError('Legacy primary-group access was silently dropped')
        except ValueError as error:
            assert str(error) == 'NATIVE_GITHUB_LEGACY_MEMBERSHIP_SELECTION_REQUIRED'
        assert pid('codex-relay-native-github.service') == initial_legacy_pid
        assert not Installation(prod).descriptor.exists()
        retained = Path('/var/lib/codex-relay-native-github/11111111-2222-4333-8444-555555555555.lease')
        write(retained, json.dumps({'token': 'synthetic-expired-never-delivered', 'expiresAt': 0}), 0o600)
        try:
            Installation(prod).reconcile()
            raise AssertionError('Legacy cleanup obligation was discarded')
        except ValueError as error:
            assert str(error) == 'NATIVE_GITHUB_LEGACY_COMMANDS_OR_RETIREMENT_PENDING'
        assert retained.exists() and Path('/usr/local/bin/relay-native-github').read_bytes() == LEGACY_LAUNCHER
        run(['systemctl', 'restart', 'codex-relay-native-github.service'])
        client('codex-relay', default=True)
        assert not retained.exists()
        play(prod)
        client('codex-relay', default=True)
        client('codex-relay', user=legacy_user, default=True)
        owner_before_prefix = pid(Installation(prod).unit + '.service')
        ordinary_lifecycle(payload('codex-relay-native-github', args.revision))
        assert pid(Installation(prod).unit + '.service') == owner_before_prefix
        assert legacy_sentinel.read_text() == 'legacy-unrelated-state-preserved'
        assert legacy_sentinel.stat().st_mode & 0o777 == 0o600
        launcher_hash = hashlib.sha256(Path('/usr/local/bin/relay-native-github').read_bytes()).hexdigest()
        default = Path('/etc/codex-relay-native-github.d/default').read_bytes()
        original_prod = pid('codex-relay-native-github-broker.service')
        a = payload('fixture-a', args.revision)
        b = payload('fixture-b', args.revision)
        play(a)
        play(b)
        # A second adoption, enabled or disabled, cannot touch a live owner's
        # group/socket/descriptor/default or retire its credentialed command.
        active_prod = subprocess.Popen(['/usr/local/bin/relay-native-github', 'writer', REPO,
            'git', 'cat-file', '--batch'], cwd=SOURCE, text=True, stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        active_prod.stdin.write('missing-owner-fixture\n')
        active_prod.stdin.flush()
        assert active_prod.stdout.readline() == 'missing-owner-fixture missing\n'
        owner = Installation(prod)
        owner_group = grp.getgrnam(owner.group)
        owner_descriptor = owner.descriptor.read_bytes()
        owner_default = Path('/etc/codex-relay-native-github.d/default').read_bytes()
        leases = {path: path.read_bytes() for path in owner.state.glob('*.lease*')}
        assert leases
        retirements = sum(e['kind'] == 'retire' for e in json.loads((mock / 'events.json').read_text()))
        for enabled in [False, True]:
            duplicate = {**prod, 'namespace': 'fixture-duplicate', 'enabled': enabled, 'default': False}
            rejected = play(duplicate, success=False)
            assert rejected.returncode and 'NATIVE_GITHUB_LEGACY_OWNERSHIP_CONFLICT' in rejected.stdout
            assert owner.descriptor.read_bytes() == owner_descriptor
            assert Path('/etc/codex-relay-native-github.d/default').read_bytes() == owner_default
            assert grp.getgrnam(owner.group) == owner_group and pid(owner.unit + '.service') == original_prod
            assert {path: path.read_bytes() for path in owner.state.glob('*.lease*')} == leases
            assert not Path('/etc/codex-relay-native-github.d/instances/fixture-duplicate.json').exists()
            assert sum(e['kind'] == 'retire' for e in json.loads((mock / 'events.json').read_text())) == retirements
            assert active_prod.poll() is None
        active_prod.stdin.close()
        assert active_prod.wait(timeout=15) == 0, active_prod.stderr.read()

        # Check-mode is a read-only preview; its actual recap also drives the
        # supported public post-check refusal without a separate health gate.
        read_only(prod, 'healthy-default', False)
        Path('/etc/codex-relay-native-github.d/default').unlink()
        read_only(prod, 'missing-default', True)
        assert not Path('/etc/codex-relay-native-github.d/default').exists()
        play(prod)
        assert pid(owner.unit + '.service') == original_prod
        read_only(prod, 'repaired-default', False)
        run(['systemctl', 'stop', 'fixture-b-native-github-broker.socket', 'fixture-b-native-github-broker.service'])
        read_only(b, 'stopped-listener', True)
        assert pid('fixture-b-native-github-broker.service') == 0
        run(['systemctl', 'start', 'fixture-b-native-github-broker.socket'])
        read_only(b, 'stopped-process', True)
        assert pid('fixture-b-native-github-broker.service') == 0
        play(b)
        current_b = pid('fixture-b-native-github-broker.service')
        run(['/usr/bin/gpasswd', '-M', '', Installation(b).group])
        read_only(b, 'membership', True)
        assert not grp.getgrnam(Installation(b).group).gr_mem
        play(b)
        assert pid('fixture-b-native-github-broker.service') == current_b
        bad_revision = Path('/etc/systemd/system/fixture-b-native-github-broker.service.d/99-fixture-revision.conf')
        write(bad_revision, '[Service]\nEnvironment=RELAY_NATIVE_GITHUB_REVISION=' + 'f' * 40 + '\n')
        run(['systemctl', 'daemon-reload'])
        run(['systemctl', 'restart', 'fixture-b-native-github-broker.service'])
        wrong_b = pid('fixture-b-native-github-broker.service')
        read_only(b, 'active-revision', True)
        assert pid('fixture-b-native-github-broker.service') == wrong_b
        bad_revision.unlink()
        run(['systemctl', 'daemon-reload'])
        run(['systemctl', 'restart', 'fixture-b-native-github-broker.service'])
        read_only(b, 'healthy-enabled', False)
        try:
            Installation(b).recover()
            raise AssertionError('External recovery touched an enabled broker')
        except ValueError as error:
            assert str(error) == 'NATIVE_GITHUB_RECOVERY_REQUIRES_DISABLED_LISTENER'
        try:
            Installation({**a, 'default': True}).reconcile()
            raise AssertionError('TEST replaced the PROD default')
        except ValueError as error:
            assert str(error) == 'NATIVE_GITHUB_DEFAULT_OWNERSHIP_CONFLICT'
        override = run(['/usr/local/bin/relay-native-github', '--instance', 'fixture-b', 'writer', REPO, 'git', 'version'],
                       success=False, env={**os.environ, 'RELAY_NATIVE_GITHUB_SOCKET': '/run/codex-relay-native-github-broker.sock'})
        assert override.returncode != 0 and 'SOCKET_OVERRIDE_CONFLICT' in override.stderr
        with ThreadPoolExecutor(max_workers=12) as pool:
            futures = [pool.submit(client, ns, identity, tool, default=ns == 'codex-relay')
                       for ns in NAMES[:3] for identity in ['writer', 'reviewer'] for tool in ['git', 'gh']]
            for future in futures:
                future.result()
        first_a = pid('fixture-a-native-github-broker.service')
        play(a)
        assert pid('fixture-a-native-github-broker.service') == first_a
        upgraded = {**a, 'revision': 'e' * 40}
        active = subprocess.Popen(['/usr/local/bin/relay-native-github', '--instance', 'fixture-a',
            'writer', REPO, 'git', 'cat-file', '--batch'], cwd=SOURCE,
            text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        active.stdin.write('missing-fixture-object\n')
        active.stdin.flush()
        assert active.stdout.readline() == 'missing-fixture-object missing\n'
        with ThreadPoolExecutor(max_workers=1) as pool:
            maintenance = pool.submit(play, upgraded)
            deadline = time.monotonic() + 30
            while run(['systemctl', 'show', 'fixture-a-native-github-broker.service', '-p', 'ActiveState', '--value']).stdout.strip() != 'deactivating':
                assert time.monotonic() < deadline and active.poll() is None
                time.sleep(.1)
            assert active.poll() is None
            active.stdin.close()
            assert active.wait(timeout=15) == 0, active.stderr.read()
            maintenance.result(timeout=90)
        assert pid('fixture-a-native-github-broker.service') != first_a
        assert pid('codex-relay-native-github-broker.service') == original_prod
        play({**upgraded, 'enabled': False})
        read_only({**upgraded, 'enabled': False}, 'healthy-disabled', False)
        run(['systemctl', 'start', 'fixture-a-native-github-broker.socket'])
        read_only({**upgraded, 'enabled': False}, 'disabled-listener', True)
        assert pid('fixture-a-native-github-broker.service') == 0
        play({**upgraded, 'enabled': False})
        assert client('fixture-a', expect=False).returncode != 0
        Installation({**upgraded, 'enabled': False}).remove()
        assert client('fixture-a', expect=False).returncode != 0
        assert Path('/etc/codex-relay-native-github.d/default').read_bytes() == default
        assert hashlib.sha256(Path('/usr/local/bin/relay-native-github').read_bytes()).hexdigest() == launcher_hash
        client('codex-relay', default=True)
        client('fixture-b', 'reviewer', 'git')
        Installation(prod).rollback_legacy()
        client('codex-relay', default=True)
        client('codex-relay', user=legacy_user, default=True)
        for identity in ['writer', 'reviewer']:
            client('codex-relay', identity, 'git', user=legacy_user, default=True)
        legacy_pid = pid(Installation(prod).unit + '.service')
        legacy_command = subprocess.Popen(['/usr/local/bin/relay-native-github', 'writer', REPO,
            'git', 'cat-file', '--batch'], cwd=SOURCE, text=True, stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        legacy_command.stdin.write('missing-rollback-fixture\n')
        legacy_command.stdin.flush()
        assert legacy_command.stdout.readline() == 'missing-rollback-fixture missing\n'
        assert list(Installation(prod).state.glob('*.lease*'))
        assert not list(Path('/var/lib/codex-relay-native-github').glob('*.lease*'))
        try:
            Installation(prod).reconcile()
            raise AssertionError('Re-adoption interrupted an active legacy-runtime command')
        except ValueError as error:
            assert str(error) == 'NATIVE_GITHUB_LEGACY_COMMANDS_OR_RETIREMENT_PENDING'
        assert pid(Installation(prod).unit + '.service') == legacy_pid and legacy_command.poll() is None
        legacy_command.stdin.close()
        assert legacy_command.wait(timeout=15) == 0, legacy_command.stderr.read()
        client('fixture-b', 'reviewer')
        play(prod)
        client('codex-relay', default=True)

        # Adoption remains a layout selection when the owner disables access or
        # deliberately moves the shared default; it does not force activation.
        play({**prod, 'enabled': False})
        assert client('codex-relay', default=True, expect=False).returncode != 0
        client('fixture-b', 'reviewer')
        play(prod)
        play({**prod, 'default': False})
        assert client('codex-relay', default=True, expect=False).returncode != 0
        client('codex-relay')
        client('fixture-b', 'reviewer')
        play(prod)

        # Removal cannot relinquish ownership of retained legacy state. The
        # original namespace can re-Apply and regain access without a new owner.
        before_remove_b = pid('fixture-b-native-github-broker.service')
        Installation(prod).remove()
        retained_owner = json.loads(Installation({**prod, 'enabled': False}).descriptor.read_bytes())
        assert retained_owner['ownsLegacy'] and not retained_owner['enabled']
        try:
            Installation({**prod, 'namespace': 'fixture-duplicate', 'enabled': False})
            raise AssertionError('Removed legacy state lost its exclusive owner')
        except ValueError as error:
            assert str(error) == 'NATIVE_GITHUB_LEGACY_OWNERSHIP_CONFLICT'
        play(prod)
        client('codex-relay', default=True)
        assert pid('fixture-b-native-github-broker.service') == before_remove_b

        # Start Standard before replacing account files or granting broker access.
        std = payload('fixture-standard', args.revision, enabled=False)
        play(std, standard=True, binary=args.binary)
        user = app_server_identity(std['namespace'])
        unit = 'fixture-standard-app-server.service'
        socket_unit = 'fixture-standard-app-server-control.socket'
        proxy = 'fixture-standard-app-server-control.service'
        p = {'unit': unit, 'proxyUnit': proxy, 'socketUnit': socket_unit, 'user': user,
             'home': '/var/lib/fixture-standard/app-server/home',
             'codexHome': '/var/lib/fixture-standard/app-server/codex-home',
             'requirements': '/etc/fixture-standard/app-server/requirements.toml',
             'alternatives': '/etc/fixture-standard/app-server/alternatives',
             'controlSocket': '/run/fixture-standard-app-server/control.sock',
             'nativeSocket': '/var/lib/fixture-standard/app-server/codex-home/app-server-control/app-server-control.sock',
             'binary': '/opt/fixture-standard/bin/codex', 'clientModule': str(SOURCE / 'deploy/app-server-connection.mjs'),
             'socketActive': True, 'wasActive': True, 'socketWasActive': True,
             'target': args.revision,
             'operationLock': str(ROOT / 'operation.lock'), 'operationRecord': str(ROOT / 'operation.json')}
        # Reproduce the accepted historical file binds before migrating through
        # the ordinary candidate role/activation. Never weaken the original case.
        old_template = args.legacy_source / 'deploy/ansible/roles/relay_codex_runtime/templates/relay-app-server.service.j2'
        old_values = {'relay_app_server_user': user, 'relay_app_server_group': user,
            'relay_codex_work_group': 'fixture-standard-work', 'relay_app_server_home': p['home'],
            'relay_app_server_codex_home': p['codexHome'], 'relay_codex_install_dir': '/opt/fixture-standard/bin',
            'relay_rust_toolchain_root': '/usr', 'relay_codex_binary_path': p['binary'],
            'relay_app_server_requirements_file': p['requirements'], 'relay_app_server_alternatives_root': p['alternatives'],
            'relay_codex_home': '/var/lib/fixture-standard/codex-home'}
        write(Path('/etc/systemd/system', unit), Environment(undefined=StrictUndefined).from_string(old_template.read_text()).render(old_values))
        run(['systemctl', 'daemon-reload'])
        run(['systemctl', 'start', unit, socket_unit])
        write(ROOT / 'operation.lock', '', 0o600)
        import native_operation
        operation = native_operation.begin(ROOT / 'operation.json', args.revision, args.revision,
            {unit: {'active': True, 'enabled': False}, socket_unit: {'active': True, 'enabled': False}},
            config_digest='c'*64)
        p['operation'] = operation['operationId']
        deadline = time.monotonic() + 30
        while True:
            try:
                assert native(p, ['/usr/bin/true'])['exitCode'] == 0
                break
            except Exception:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(.5)
        def group_probe(expected=None):
            # Compare actual host NSS bytes with the actual managed process view.
            # GitHub access separately proves Unix group admission after adoption.
            return ['/usr/bin/node', '--input-type=module', '-e',
                "import fs from 'node:fs'; import crypto from 'node:crypto'; "
                "if(crypto.createHash('sha256').update(fs.readFileSync('/etc/group')).digest('hex')!==process.argv[1])"
                "throw Error('group snapshot changed');console.log('NSS_GROUP_VIEW_PASS')",
                expected or hashlib.sha256(Path('/etc/group').read_bytes()).hexdigest()]
        baseline = native(p, group_probe())
        assert baseline['exitCode'] == 0, baseline
        (ROOT / 'standard-before.tap').write_text(baseline['stdout'])
        old_pid = pid(unit)
        replacement = Path('/etc/group.native-fixture')
        shutil.copyfile('/etc/group', replacement)
        replacement.replace('/etc/group')
        std['enabled'] = True
        play(std, standard=True, binary=args.binary)
        assert pid(unit) == old_pid
        visible = Path('/proc', str(old_pid), 'root/etc/group').stat()
        assert visible.st_nlink == 0 and visible.st_ino != Path('/etc/group').stat().st_ino
        stale = native(p, group_probe())
        assert stale['exitCode'] != 0 and 'group' in stale['stdout'] + stale['stderr'], stale
        (ROOT / 'standard-stale.tap').write_text(stale['stdout'] + stale['stderr'])
        assert adoption.observe(p)['eligible'] is False
        access_group = grp.getgrnam(Installation(std).group).gr_gid
        def groups(process_id):
            status = dict(line.split(':', 1) for line in Path('/proc', str(process_id), 'status').read_text().splitlines())
            return set(map(int, status['Groups'].split()))
        assert access_group not in groups(old_pid)
        inaccessible = native(p, ['/usr/local/bin/relay-native-github', 'writer', REPO, 'gh', 'api', 'repos/' + REPO])
        assert inaccessible['exitCode'] != 0
        # A foreign operation cannot restart this Standard process or replace
        # the original deployment identity, even when its configuration is stale.
        for field in ['operationId', 'target_head']:
            foreign = {**operation, field: 'a'*40 if field == 'target_head' else '00000000-0000-0000-0000-000000000001'}
            write(ROOT / 'operation.json', json.dumps(foreign), 0o600)
            try:
                adoption.activate(p)
                raise AssertionError('Foreign Native deployment operation was accepted')
            except ValueError:
                assert pid(unit) == old_pid
        write(ROOT / 'operation.json', json.dumps(operation), 0o600)
        recovered = adoption.activate(p)
        assert recovered['eligible'] and recovered['restarted'] and pid(unit) != old_pid
        current_pid = pid(unit)
        view = Path('/proc', str(current_pid), 'root/etc/group').stat()
        assert view.st_nlink > 0
        assert Path('/proc', str(current_pid), 'root/etc/group').read_bytes() == Path('/etc/group').read_bytes()
        assert access_group in groups(current_pid)
        fixed = native(p, ['/usr/local/bin/npm', 'run', 'test:deployment'])
        (ROOT / 'standard-recovered.tap').write_text(fixed['stdout'] + fixed['stderr'])
        assert fixed['exitCode'] == 0, fixed
        broker = native(p, ['/usr/local/bin/relay-native-github', 'writer', REPO, 'gh', 'api', 'repos/' + REPO, '--jq', '.fixtureActor'])
        assert broker['exitCode'] == 0 and broker['stdout'].strip() == 'fixture-standard/writer', broker
        repeated = adoption.activate(p)
        assert repeated['eligible'] and not repeated['restarted'] and pid(unit) == current_pid
        # A neighbor now changes the same host NSS database. Lifetime sources
        # and the protected Standard PID stay intact; own maintenance refreshes
        # content later, through the same retained idle activation path.
        copied_group = Path('/etc/fixture-standard/app-server/accounts/group')
        copied_before = copied_group.stat()
        neighbor = {**payload('fixture-b', args.revision, enabled=False), 'namespace': 'fixture-neighbor'}
        play(neighbor)
        assert pid(unit) == current_pid and copied_group.stat().st_ino == copied_before.st_ino
        assert copied_group.stat().st_nlink > 0
        concurrent = native(p, group_probe(hashlib.sha256(copied_group.read_bytes()).hexdigest()))
        (ROOT / 'standard-neighbor.tap').write_text(concurrent['stdout'] + concurrent['stderr'])
        assert concurrent['exitCode'] == 0, concurrent
        accounts_unit = unit.replace('.service', '-accounts.service')
        run(['systemctl', 'start', accounts_unit])
        assert copied_group.stat().st_ino == copied_before.st_ino and pid(unit) == current_pid
        assert adoption.observe(p)['eligible'] is False
        refreshed = adoption.activate(p)
        assert refreshed['eligible'] and refreshed['restarted'] and pid(unit) != current_pid
        assert copied_group.read_bytes() == Path('/etc/group').read_bytes()
        # systemd's automatic restart must run the same prerequisite again.
        # No foreground or routed work is active in this owned fixture.
        current_pid = pid(unit)
        replacement = Path('/etc/group.native-fixture')
        shutil.copyfile('/etc/group', replacement)
        with replacement.open('a') as stream:
            stream.write('fixture-auto-restart:x:499999:\n')
        replacement.replace('/etc/group')
        run(['systemctl', 'kill', '--kill-whom=main', '--signal=KILL', unit])
        deadline = time.monotonic() + 30
        while True:
            restarted_pid = pid(unit)
            if restarted_pid and restarted_pid != current_pid and adoption.observe(p)['eligible']:
                break
            assert time.monotonic() < deadline, 'Automatic restart did not refresh its account view'
            time.sleep(.5)
        assert copied_group.read_bytes() == Path('/etc/group').read_bytes()
        # A failed selected activation retains original intent for same-operation
        # recovery, rather than reporting a green inactive server.
        requirements = Path(p['requirements'])
        original_requirements = requirements.read_bytes()
        requirements.write_text('invalid toml [\n')
        try:
            adoption.activate(p)
            raise AssertionError('Invalid native activation was accepted')
        except ValueError:
            assert pid(unit) == 0
        assert native_operation.read(ROOT / 'operation.json') == operation
        requirements.write_bytes(original_requirements)
        play(std, standard=True, binary=args.binary)
        repaired = adoption.activate({**p, 'recovery': True})
        assert repaired['eligible'] and repaired['restarted']
        final = native(p, ['/usr/local/bin/npm', 'run', 'test:deployment'])
        (ROOT / 'standard-recovery.tap').write_text(final['stdout'] + final['stderr'])
        assert final['exitCode'] == 0, final
        # A failed snapshot prerequisite cannot launch the native daemon and
        # must preserve normal same-operation recovery.
        run(['systemctl', 'stop', socket_unit, proxy, unit])
        snapshot_bytes = copied_group.read_bytes()
        copied_group.unlink()
        copied_group.symlink_to('/etc/group')
        try:
            adoption.activate({**p, 'recovery': True})
            raise AssertionError('Unsafe snapshot prerequisite was accepted')
        except (ValueError, subprocess.SubprocessError):
            assert pid(unit) == 0
        copied_group.unlink()
        copied_group.write_bytes(snapshot_bytes)
        copied_group.chmod(0o644)
        assert adoption.activate({**p, 'recovery': True})['eligible']
        run(['systemctl', 'stop', socket_unit, proxy, unit])
        native_operation.complete(ROOT / 'operation.json', operation)
        inactive = native_operation.begin(ROOT / 'operation.json', args.revision, args.revision,
            {unit: {'active': False, 'enabled': False}, socket_unit: {'active': False, 'enabled': False}}, config_digest='c'*64)
        assert adoption.activate({**p, 'operation': inactive['operationId'], 'wasActive': False, 'socketWasActive': False})['eligible']
        native_operation.complete(ROOT / 'operation.json', inactive)
        assert pid(unit) == 0
        events = json.loads((mock / 'events.json').read_text())
        assert sum(e['kind'] == 'issue' for e in events) == sum(e['kind'] == 'retire' for e in events)
        assert {(e['instance'], e['identity'], e['kind']) for e in events if e['kind'] in ['gh', 'git']} >= {
            (ns, identity, tool) for ns in NAMES[:3] for identity in ['writer', 'reviewer'] for tool in ['gh', 'git']}
        for state in [Path('/var/lib/codex-relay-native-github'), *[Path('/var/lib', ns, 'native-github') for ns in NAMES]]:
            assert not list(state.glob('*.lease*'))
        report = {'candidate': args.revision, 'componentLifecycle': 'PASS', 'coexistence': 'PASS',
                  'controllerFreeManagedRuntime': True, 'githubTransport': 'synthetic-loopback',
                  'adoptionRollback': 'PASS', 'standardStaleReproduced': True, 'standardRecovered': True,
                  'repeatPreservedPid': True, 'inactivePreserved': True, 'originalDeploymentNode': 'PASS',
                  'failedActivationRecovery': 'PASS', 'foreignNativeOperationHeld': 'PASS',
                  'credentialedCommandDrain': 'PASS',
                  'neighborStandardUninterrupted': 'PASS', 'snapshotPrerequisiteRecovery': 'PASS',
                  'automaticRestartAccounts': 'PASS',
                  'exclusiveLegacyOwner': 'PASS', 'readOnlyVerification': 'PASS',
                  'retainedLegacyOwnershipAfterRemoval': 'PASS',
                  'defaultNamespaceAdoptionRollback': 'PASS', 'prefixNamespaceCoexistence': 'PASS',
                  'legacyUserAccessPreserved': 'PASS', 'legacyUnrelatedStatePreserved': 'PASS',
                  'legacyRuntimeActiveGuard': 'PASS', 'legacyRuntimeGitHelper': 'PASS',
                  'routedExecution': False, 'fullConsumerInstall': False, 'fixtureReleases': [args.revision, 'e' * 40],
                  'evidence': str(ROOT)}
        write(ROOT / 'report.json', json.dumps(report, indent=2))
        print(json.dumps(report, sort_keys=True))
    finally:
        api.terminate()
        api.wait(timeout=10)
        api_log.close()


if __name__ == '__main__':
    main()
