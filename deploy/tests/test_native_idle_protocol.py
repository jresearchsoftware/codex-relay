"""Exercise the shared probe and real connection against a synthetic 0.180.0 peer.

The protocol facts are version-bound, not inferred from error text:
https://github.com/openai/codex/blob/rust-v0.180.0/codex-rs/app-server/src/request_processors/thread_queue_processor.rs
https://github.com/openai/codex/blob/rust-v0.180.0/codex-rs/app-server/src/request_processors/thread_goal_processor.rs
https://github.com/openai/codex/blob/rust-v0.180.0/codex-rs/app-server-protocol/schema/typescript/v2/ThreadStatus.ts
"""
import base64
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).parents[1]))
import app_server_adoption as adoption
import native_maintenance as maintenance
import native_preflight as preflight

DEPLOY = Path(__file__).parents[1]
EPHEMERAL = '00000000-0000-7000-8000-000000000001'
PERSISTENT = '00000000-0000-7000-8000-000000000002'
HOME = '/synthetic/codex-home'


def thread(identity, ephemeral):
    # Idle has no activeFlags field in the supported protocol.
    return {'id': identity, 'ephemeral': ephemeral, 'status': {'type': 'idle'}}


def page(data=(), cursor=None):
    return {'data': list(data), 'nextCursor': cursor}


@pytest.fixture
def peer():
    """Only the App Server is modeled; HTTP/WS/JSON-RPC and the client are real."""
    calls, failures = [], []
    state = {'threads': {EPHEMERAL: thread(EPHEMERAL, True), PERSISTENT: thread(PERSISTENT, False)},
             'loaded': {None: page([EPHEMERAL, PERSISTENT])}, 'overrides': {}}

    def handle(rpc):
        method, params = rpc['method'], rpc.get('params', {})
        calls.append((method, params))
        if method in state['overrides']:
            value = state['overrides'][method]
            return value(params) if callable(value) else value
        if method == 'initialize':
            return {'result': {'platformOs': 'linux', 'codexHome': HOME}}
        if method == 'thread/loaded/list':
            return {'result': state['loaded'][params.get('cursor')]}
        if method == 'thread/read':
            assert params == {'threadId': params['threadId']}
            return {'result': {'thread': state['threads'][params['threadId']]}}
        if method == 'thread/queue/list':
            assert params == {'threadId': params['threadId'], 'limit': 1}
            if params['threadId'] == EPHEMERAL:
                # This is the actual upstream refusal that the old probe hit.
                return {'error': {'code': -32600, 'message':
                    'ephemeral thread does not support queued submissions: ' + EPHEMERAL}}
            return {'result': page()}
        if method == 'thread/goal/get':
            assert params['threadId'] == PERSISTENT
            return {'result': {'goal': None}}
        raise AssertionError('unexpected synthetic method: ' + method)

    def receive(connection, count):
        data = bytearray()
        while len(data) < count:
            part = connection.recv(count - len(data))
            if not part:
                raise EOFError
            data.extend(part)
        return data

    def serve(connection):
        headers = bytearray()
        while not headers.endswith(b'\r\n\r\n'):
            headers.extend(receive(connection, 1))
        key = next(line.split(b':', 1)[1].strip() for line in headers.split(b'\r\n')
                   if line.lower().startswith(b'sec-websocket-key:'))
        accept = base64.b64encode(hashlib.sha1(key + b'258EAFA5-E914-47DA-95CA-C5AB0DC85B11').digest())
        connection.sendall(b'HTTP/1.1 101 Switching Protocols\r\nConnection: Upgrade\r\n'
                           b'Upgrade: websocket\r\nSec-WebSocket-Accept: ' + accept + b'\r\n\r\n')
        while True:
            header = receive(connection, 2)
            assert header[0] == 0x81 and header[1] & 0x80
            size = header[1] & 0x7f
            if size == 126:
                size = struct.unpack('!H', receive(connection, 2))[0]
            elif size == 127:
                size = struct.unpack('!Q', receive(connection, 8))[0]
            mask = receive(connection, 4)
            body = receive(connection, size)
            rpc = json.loads(bytes(byte ^ mask[index % 4] for index, byte in enumerate(body)))
            if 'id' not in rpc:
                continue
            encoded = json.dumps({'id': rpc['id'], **handle(rpc)}).encode()
            prefix = bytes([0x81, len(encoded)]) if len(encoded) < 126 else b'\x81\x7e' + struct.pack('!H', len(encoded))
            connection.sendall(prefix + encoded)

    # A short private path avoids the Unix socket path limit independently of
    # pytest's checkout/scratch location, retaining the actual client trust checks.
    with tempfile.TemporaryDirectory(prefix='relay-idle-', dir='/tmp') as scratch:
        endpoint = Path(scratch) / 'rpc.sock'
        with socket.socket(socket.AF_UNIX) as listener:
            listener.bind(str(endpoint))
            endpoint.chmod(0o600)
            listener.listen()
            listener.settimeout(0.1)
            stopped = threading.Event()

            def loop():
                while not stopped.is_set():
                    try:
                        connection, _ = listener.accept()
                    except socket.timeout:
                        continue
                    with connection:
                        if stopped.is_set():
                            break
                        connection.settimeout(10)
                        try:
                            serve(connection)
                        except (EOFError, ConnectionResetError, BrokenPipeError):
                            pass
                        except Exception as error:
                            failures.append(error)

            worker = threading.Thread(target=loop, daemon=True)
            worker.start()
            payload = {'clientModule': str(DEPLOY / 'app-server-connection.mjs'),
                       'nativeSocket': str(endpoint), 'codexHome': HOME}

            def run(**overrides):
                return subprocess.run(['node', '--input-type=module', '--eval', adoption.IDLE_PROBE],
                    input=json.dumps({**payload, **overrides}).encode(), capture_output=True, timeout=15)

            yield SimpleNamespace(state=state, calls=calls, payload=payload, run=run)
            stopped.set()
            # Wake accept immediately instead of paying its polling interval in
            # every fixture teardown. Request and cleanup deadlines stay intact.
            try:
                with socket.socket(socket.AF_UNIX) as wake:
                    wake.connect(str(endpoint))
            finally:
                worker.join(timeout=12)
            assert not worker.is_alive()
            assert not failures, failures


def test_real_probe_accepts_mixed_idle_threads_and_all_loaded_pages(peer):
    peer.state['loaded'] = {None: page([EPHEMERAL], 'second'), 'second': page([PERSISTENT])}
    result = peer.run()
    assert result.returncode == 0, result.stderr
    assert result.stdout == b'APP_SERVER_NATIVE_IDLE\n'
    assert [(method, params.get('threadId')) for method, params in peer.calls] == [
        ('initialize', None), ('thread/loaded/list', None), ('thread/read', EPHEMERAL),
        ('thread/loaded/list', None), ('thread/read', PERSISTENT),
        ('thread/queue/list', PERSISTENT), ('thread/goal/get', PERSISTENT)]


def test_empty_active_flags_remain_compatible_with_idle_evidence(peer):
    for value in peer.state['threads'].values():
        value['status']['activeFlags'] = []
    assert peer.run().returncode == 0


@pytest.mark.parametrize('ephemeral', [True, False])
@pytest.mark.parametrize('evidence', [
    {'status': {'type': 'active', 'activeFlags': []}},
    {'status': {'type': 'notLoaded'}}, {'status': {'type': 'systemError'}},
    {'status': {'type': 'idle', 'activeFlags': ['waitingOnApproval']}},
    {'status': {'type': 'idle', 'activeFlags': ['waitingOnUserInput']}},
    {'status': {'type': 'idle', 'activeFlags': {}}},
    {'status': {'type': 'idle', 'activeFlags': None}},
    {'status': {}}, {'status': None}, {'status': {'type': None}},
    {'ephemeral': None}, {'ephemeral': 'true'}, {'ephemeral': 1},
    {'id': PERSISTENT}, {'id': None},
])
def test_unproven_or_busy_thread_never_reaches_queue_or_goal(peer, ephemeral, evidence):
    peer.state['loaded'] = {None: page([EPHEMERAL])}
    peer.state['threads'][EPHEMERAL] = {**thread(EPHEMERAL, ephemeral), **evidence}
    result = peer.run()
    assert result.returncode != 0
    assert result.stdout == b''
    assert all(method not in ['thread/queue/list', 'thread/goal/get'] for method, _ in peer.calls)


@pytest.mark.parametrize('missing', ['id', 'ephemeral', 'status'])
def test_missing_authoritative_thread_evidence_is_not_idle(peer, missing):
    del peer.state['threads'][EPHEMERAL][missing]
    assert peer.run().returncode != 0


@pytest.mark.parametrize('response', [
    {'result': page([{'id': 'synthetic-queued-work'}])}, {'result': page(cursor='more-work')},
    {'result': {'data': [], 'nextCursor': 3}}, {'result': {'data': []}},
    {'result': {'data': {}, 'nextCursor': None}},
    {'error': {'code': -32600, 'message': 'ephemeral thread does not support queued submissions: ' + PERSISTENT}},
    {'error': {'code': -32600, 'message': 'unknown private provider detail'}},
    {'error': {'code': -32603, 'message': 'unknown private provider detail'}},
])
def test_persistent_queue_work_pagination_and_all_errors_still_refuse(peer, response):
    peer.state['overrides']['thread/queue/list'] = response
    result = peer.run()
    assert result.returncode != 0
    assert result.stdout == b''
    assert b'private provider detail' not in result.stderr


@pytest.mark.parametrize('status,accepted', [('active', False), ('running', False),
    ('complete', True), ('paused', True), ('blocked', True), ('usageLimited', True), ('budgetLimited', True)])
def test_persistent_goal_checks_are_retained(peer, status, accepted):
    peer.state['overrides']['thread/goal/get'] = {'result': {'goal': {'status': status}}}
    assert (peer.run().returncode == 0) is accepted


@pytest.mark.parametrize('response', [
    {'result': {}}, {'result': {'goal': {}}}, {'result': {'goal': {'status': None}}},
    {'error': {'code': -32600, 'message': 'unknown private provider detail'}},
    {'error': {'code': -32603, 'message': 'goals feature is disabled'}},
])
def test_unproven_goal_or_unexpected_error_is_not_idle(peer, response):
    peer.state['overrides']['thread/goal/get'] = response
    result = peer.run()
    assert result.returncode != 0 and result.stdout == b''
    assert b'private provider detail' not in result.stderr


@pytest.mark.parametrize('features,accepted', [
    ({None: page([{'name': 'other', 'enabled': True}], 'next'),
      'next': page([{'name': 'goals', 'enabled': False}])}, True),
    ({None: page([{'name': 'goals', 'enabled': True}])}, False),
    ({None: page()}, False),
    ({None: page([{'name': 'goals', 'enabled': False}], 'next'),
      'next': page([{'name': 'goals', 'enabled': False}])}, False),
])
def test_disabled_goals_require_authoritative_paginated_feature_evidence(peer, features, accepted):
    peer.state['overrides']['thread/goal/get'] = {'error': {'code': -32600, 'message': 'goals feature is disabled'}}
    peer.state['overrides']['experimentalFeature/list'] = lambda params: {'result': features[params.get('cursor')]}
    assert (peer.run().returncode == 0) is accepted


@pytest.mark.parametrize('loaded', [
    {None: page([EPHEMERAL], 'next'), 'next': page([EPHEMERAL])},
    {None: page([EPHEMERAL], 'next'), 'next': page([], 'next')},
    {None: page([''])}, {None: {'data': [EPHEMERAL]}},
])
def test_loaded_pagination_identity_drift_and_missing_evidence_refuse(peer, loaded):
    peer.state['loaded'] = loaded
    assert peer.run().returncode != 0


def test_server_home_drift_and_unknown_read_error_refuse(peer):
    assert peer.run(codexHome='/synthetic/different-home').returncode != 0
    peer.state['overrides']['thread/read'] = {'error': {'code': -32600, 'message': 'private read detail'}}
    result = peer.run()
    assert result.returncode != 0 and b'private read detail' not in result.stderr


@pytest.mark.parametrize('busy', [False, True])
def test_adoption_wrapper_executes_the_shared_probe_before_disruption(peer, monkeypatch, busy):
    if busy:
        peer.state['threads'][EPHEMERAL]['status'] = {'type': 'active', 'activeFlags': []}
    monkeypatch.setattr(adoption, 'service', lambda *_: {'ActiveState': 'active', 'SubState': 'running', 'MainPID': '123'})
    executed = []

    def isolated_run(argv, **kwargs):
        assert argv[:6] == ['/usr/bin/nsenter', '--target', '123', '--mount', '--', '/usr/bin/node']
        assert argv[-1] == adoption.IDLE_PROBE
        executed.append(argv)
        # Model only the unavailable mount-namespace transport. The actual probe,
        # connection, socket and child process still run with the ordinary UID.
        # setup-node may install the qualified binary outside /usr/bin.
        return subprocess.run([shutil.which('node'), *argv[6:]], **kwargs)

    monkeypatch.setattr(adoption, 'subprocess', SimpleNamespace(run=isolated_run))
    if busy:
        with pytest.raises(ValueError, match='APP_SERVER_NATIVE_WORK_OR_IDLE_UNPROVEN'):
            adoption.native_idle({**peer.payload, 'unit': 'synthetic.service'})
    else:
        assert adoption.native_idle({**peer.payload, 'unit': 'synthetic.service'}) is None
    assert len(executed) == 1


@pytest.fixture
def activation_peer(peer, monkeypatch, tmp_path):
    """Run the actual activation verifier and connection; only the peer is modeled."""
    home = str(tmp_path)
    state = {'permissions': {'sandboxPolicy': {'type': 'dangerFullAccess'}},
             'response': {'result': {'exitCode': 0, 'stdout': f'{os.getuid()}\n', 'stderr': ''}}}
    peer.state['overrides'].update({
        'initialize': {'result': {'platformOs': 'linux', 'codexHome': home}},
        'configRequirements/read': {'result': {'requirements': {
            'defaultPermissions': ':danger-full-access',
            'allowedPermissionProfiles': {':danger-full-access': True}}}},
        'config/read': {'result': {'config': {'default_permissions': ':danger-full-access'}}}})

    def identity(params):
        assert params == {'cwd': home, **state['permissions'], 'timeoutMs': 5000,
                          'outputBytesCap': 128, 'command': ['/usr/bin/id', '-u']}
        return state['response']

    peer.state['overrides']['command/exec'] = identity
    results = []

    def native_node(argv, **kwargs):
        assert argv == ['/usr/bin/node', '--input-type=module', '--eval', adoption.PROBE]
        # Locate setup-node's binary without changing the configured endpoint,
        # verifier, protocol, effective UID or real socket trust checks.
        result = subprocess.run([shutil.which('node'), *argv[1:]], **kwargs)
        results.append(result)
        return result

    monkeypatch.setattr(maintenance, 'subprocess', SimpleNamespace(run=native_node))

    def verify(privileged=True, explicit_home=True):
        binding = {'socketPath': peer.payload['nativeSocket']}
        if explicit_home:
            binding['codexHome'] = home
        pair = {'socketPath': '/unselected/standard.sock', 'privileged': binding} if privileged else binding
        context = {'config': {'environment': {'namespace': 'synthetic'},
                             'consumer': {'repositoryAppServerTargets': {'example/project': pair}}}}
        state['permissions'] = ({'sandboxPolicy': {'type': 'dangerFullAccess'}} if privileged
                                else {'permissionProfile': ':danger-full-access'})
        return maintenance.verify_target(maintenance.native_targets(context)[-1])

    return SimpleNamespace(verify=verify, state=state, peer=peer, results=results, home=home)


def test_activation_verifier_accepts_existing_privileged_without_managed_policy(activation_peer):
    value = activation_peer
    value.peer.state['overrides']['configRequirements/read'] = {'result': {'requirements': None}}
    value.peer.state['overrides']['config/read'] = {'result': {'config': {}}}
    assert value.verify() == {'codexHome': value.home, 'sandboxPolicy': {'type': 'dangerFullAccess'}}
    assert [method for method, _ in value.peer.calls] == ['initialize', 'command/exec']


@pytest.mark.parametrize('explicit_home', [False, True])
def test_activation_verifier_keeps_external_standard_profile_and_home_discovery(activation_peer, explicit_home):
    value = activation_peer
    observed = value.verify(privileged=False, explicit_home=explicit_home)
    assert observed['codexHome'] == value.home
    assert observed['defaultPermissions'] == ':danger-full-access'
    assert len(observed['requirements']) == 64
    assert [method for method, _ in value.peer.calls] == [
        'initialize', 'configRequirements/read', 'config/read', 'command/exec']


@pytest.mark.parametrize('privileged', [False, True])
@pytest.mark.parametrize('fault', ['home', 'uid', 'refused', 'exit', 'stderr'])
def test_activation_verifier_refuses_wrong_identity_or_unsuccessful_command(activation_peer, privileged, fault):
    value = activation_peer
    if fault == 'home':
        value.peer.state['overrides']['initialize']['result']['codexHome'] = '/different/home'
    elif fault == 'uid':
        value.state['response']['result']['stdout'] = f'{os.getuid() + 1}\n'
    elif fault == 'refused':
        value.state['response'] = {'error': {'code': -32600, 'message': 'private command refusal'}}
    else:
        value.state['response']['result']['exitCode' if fault == 'exit' else 'stderr'] = (
            1 if fault == 'exit' else 'private command warning')
    with pytest.raises(ValueError, match='PAIRED_APP_SERVER_UNPROVEN'):
        value.verify(privileged=privileged)
    assert value.results[-1].returncode == 1
    diagnostic = ('HOME_MISMATCH' if fault == 'home' else 'PROBE_CONNECTIVITY_UNVERIFIED' if fault == 'refused'
                  else 'IDENTITY_UNPROVEN')
    assert value.results[-1].stderr == f'APP_SERVER_{diagnostic}\n'.encode()
    if fault == 'home':
        assert [method for method, _ in value.peer.calls] == ['initialize']


@pytest.mark.parametrize('fault', ['requirements', 'default', 'sandbox', 'predecessor'])
def test_activation_verifier_does_not_relax_standard_to_privileged(activation_peer, fault):
    value = activation_peer
    if fault == 'requirements':
        value.peer.state['overrides']['configRequirements/read'] = {'result': {'requirements': None}}
    elif fault == 'default':
        value.peer.state['overrides']['config/read'] = {'result': {'config': {}}}
    elif fault == 'sandbox':
        value.peer.state['overrides']['config/read']['result']['config']['sandbox_mode'] = 'workspace-write'
    else:
        value.peer.state['overrides']['configRequirements/read']['result']['requirements'][
            'allowedPermissionProfiles']['relay-developer'] = True
    with pytest.raises(ValueError, match='PAIRED_APP_SERVER_UNPROVEN'):
        value.verify(privileged=False)
    assert not any(method == 'command/exec' for method, _ in value.peer.calls)
    diagnostic = value.results[-1].stderr.decode().strip()
    assert adoption.re.fullmatch(adoption.PROBE_DIAGNOSTIC, diagnostic)
    assert diagnostic.startswith('APP_SERVER_CONFIG_UNPROVEN' if fault == 'sandbox' else 'APP_SERVER_PROFILE_MISMATCH;')


@pytest.mark.parametrize('busy', [False, True])
def test_upgrade_preflight_and_maintenance_execute_actual_shared_protocol(peer, monkeypatch, tmp_path, busy):
    import config
    import native_github_lifecycle
    import native_transition

    revision = 'a' * 40
    context = {'revision': revision, 'manifest': {'runtime': 'native'}, 'source': tmp_path, 'install': tmp_path}
    monkeypatch.setattr(maintenance, 'native_targets', lambda _: [peer.payload])
    executed = []

    def isolated_node(argv, **kwargs):
        assert argv[:3] == ['/usr/bin/node', '--input-type=module', '--eval']
        assert argv[-1] == adoption.IDLE_PROBE
        executed.append(argv)
        # Preserve the production command and protocol; only locate CI's actual
        # setup-node binary. No shared binary or filesystem path is changed.
        return subprocess.run([shutil.which('node'), *argv[1:]], **kwargs)

    monkeypatch.setattr(maintenance, 'subprocess', SimpleNamespace(run=isolated_node))
    # Protected installation/Broker evidence is modeled; this test claims the
    # actual Preflight -> maintenance -> probe -> real connection path only.
    monkeypatch.setattr(config, 'compile_inputs', lambda _: {'relay_install_root': str(tmp_path),
        'relay_writer_credential_key_file': '/synthetic/writer', 'relay_reviewer_credential_key_file': '/synthetic/reviewer'})
    monkeypatch.setattr(preflight, 'os', SimpleNamespace(geteuid=lambda: 0, path=SimpleNamespace(lexists=lambda _: False)))
    monkeypatch.setattr(maintenance, 'installed', lambda *_a, **_k: context)
    monkeypatch.setattr(native_transition, 'original_context', lambda *_: context)
    reconciled = []
    monkeypatch.setattr(preflight, 'broker_payload', lambda *_: {})
    monkeypatch.setattr(native_github_lifecycle, 'Installation', lambda _: SimpleNamespace(
        reconcile=lambda **kwargs: reconciled.append(kwargs)))
    defaults = {'relay_codex_cli_version': '0.180.0', 'relay_codex_installer_url': 'https://chatgpt.com/codex/install.sh',
                'relay_runner_package_version': '2.334.0', 'relay_runner_package_sha256': 'b' * 64}
    if busy:
        peer.state['threads'][EPHEMERAL]['status'] = {'type': 'active', 'activeFlags': []}
        with pytest.raises(ValueError, match='NATIVE_MAINTENANCE_APP_SERVER_BUSY'):
            preflight.inspect({'environment': {'namespace': 'synthetic', 'codexTokenRequired': False}},
                              revision, tmp_path, defaults, acquire=False)
        assert not reconciled
    else:
        observed = preflight.inspect({'environment': {'namespace': 'synthetic', 'codexTokenRequired': False}},
                                     revision, tmp_path, defaults, acquire=False)
        assert observed['status'] == 'NATIVE_PREFLIGHT_VERIFIED'
        assert reconciled == [{'check': True}]
    assert ('thread/read', {'threadId': EPHEMERAL}) in peer.calls
    assert len(executed) == 1
