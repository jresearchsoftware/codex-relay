"""Loaded native state, preserved intent and drained same-operation recovery."""
import importlib.util
import json
import os
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

SPEC = importlib.util.spec_from_file_location('app_server_adoption', Path(__file__).parents[1] / 'app_server_adoption.py')
adoption = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(adoption)


@pytest.fixture
def selected(tmp_path, monkeypatch):
    units = tmp_path / 'systemd'
    units.mkdir()
    payload = {'unitRoot': str(units), 'unit': 'fixture-app-server.service',
               'proxyUnit': 'fixture-app-server-control.service', 'socketUnit': 'fixture-app-server-control.socket',
               'user': 'fixture-server', 'home': str(tmp_path / 'home'), 'codexHome': str(tmp_path / 'codex-home'),
               'binary': str(tmp_path / 'codex'), 'requirements': str(tmp_path / 'requirements.toml'),
               'alternatives': str(tmp_path / 'alternatives'), 'nativeSocket': str(tmp_path / 'native.sock'),
               'controlSocket': str(tmp_path / 'control.sock')}
    for key in ['unit', 'proxyUnit', 'socketUnit']:
        (units / payload[key]).write_text('[Unit]\nDescription=synthetic fixture\n')
    Path(payload['binary']).write_bytes(b'synthetic immutable official payload')
    Path(payload['codexHome']).mkdir()
    Path(payload['codexHome'], 'config.toml').write_text('default_permissions=":danger-full-access"\n')
    Path(payload['requirements']).write_text('default_permissions=":danger-full-access"\n')
    Path(payload['alternatives']).mkdir()
    Path(payload['alternatives'], 'cc').symlink_to('/usr/bin/gcc')
    payload.update(operationLock=str(tmp_path / 'operation.lock'), operationRecord=str(tmp_path / 'operation.json'),
                   operation='fixture-operation', target='a' * 40, admission=['fixture-admission'],
                   wasActive=True, socketWasActive=True)
    Path(payload['operationLock']).write_bytes(b'')
    Path(payload['operationRecord']).write_text(json.dumps({'state': 'RECOVERY_REQUIRED', 'phase': 'apply',
                                                           'target_head': payload['target']}))
    if os.geteuid() != 0:
        # These tests model the protected installation and use real file/lock
        # operations. Supply root ownership only for this fixture's descriptors.
        def fixture_fstat(fd):
            info = os.fstat(fd)
            path = Path(os.readlink(f'/proc/self/fd/{fd}'))
            if not path.is_relative_to(tmp_path):
                return info
            metadata = {name: getattr(info, name) for name in dir(info) if name.startswith('st_')}
            return SimpleNamespace(**{**metadata, 'st_uid': 0})

        class FixtureOS:
            fstat = staticmethod(fixture_fstat)

            def __getattr__(self, name):
                return getattr(os, name)

        monkeypatch.setattr(adoption, 'os', FixtureOS())
    return payload


def native_units(payload, *arguments, **kwargs):
    assert arguments[:1] == ('show',)
    unit = arguments[1]
    path = adoption.unit_path(payload, unit)
    dropins = sorted(path.parent.glob(path.name + '.d/*.conf'))
    return SimpleNamespace(stdout=('FragmentPath=' + str(path) + '\nDropInPaths=' + ' '.join(map(str, dropins)) + '\n').encode())


def test_fingerprint_uses_native_dropins_and_shared_payload_without_scanning_binary(selected):
    with patch.object(adoption, 'systemctl', side_effect=lambda *a, **k: native_units(selected, *a, **k)), \
         patch.object(adoption, 'optional', return_value=None):
        first = adoption.fingerprint(selected)
        assert adoption.fingerprint(selected) == first
        # Unrelated application files are outside native selected inputs.
        Path(selected['binary']).parent.joinpath('unrelated.txt').write_text('changed')
        assert adoption.fingerprint(selected) == first
        Path(selected['requirements']).write_text('default_permissions="revised-profile"\n')
        assert adoption.fingerprint(selected)['inputs'] != first['inputs']
        assert adoption.fingerprint(selected)['controlInputs'] == first['controlInputs']


def test_native_config_ownership_and_trust_do_not_change_loaded_inputs(selected):
    config = Path(selected['codexHome']) / 'config.toml'
    config.chmod(0o640)
    with patch.object(adoption, 'systemctl', side_effect=lambda *a, **k: native_units(selected, *a, **k)), \
         patch.object(adoption, 'optional', return_value=None):
        first = adoption.fingerprint(selected)
        replacement = config.with_suffix('.tmp')
        replacement.write_text(config.read_text() + '[projects."/fixture/new"]\ntrust_level="trusted"\n')
        replacement.chmod(0o600)
        replacement.replace(config)
        assert adoption.fingerprint(selected) == first
        config.unlink()
        assert adoption.fingerprint(selected) == first
        adoption.unit_path(selected, selected['unit']).write_text(
            '[Service]\nExecStart=/fixture/codex app-server --config default_permissions=:workspace\n')
        assert adoption.fingerprint(selected)['inputs'] != first['inputs']


def test_control_only_change_preserves_native_runtime_fingerprint(selected):
    with patch.object(adoption, 'systemctl', side_effect=lambda *a, **k: native_units(selected, *a, **k)), \
         patch.object(adoption, 'optional', return_value=None):
        first = adoption.fingerprint(selected)
        adoption.unit_path(selected, selected['proxyUnit']).write_text('[Service]\nTimeoutStopSec=15\n')
        changed = adoption.fingerprint(selected)
        assert changed['inputs'] == first['inputs']
        assert changed['controlInputs'] != first['controlInputs']


def test_added_changed_and_deleted_effective_dropins_are_detected_but_token_is_not_recursive(selected):
    directory = Path(selected['unitRoot']) / (selected['unit'] + '.d')
    directory.mkdir()
    managed = directory / adoption.DROPIN
    with patch.object(adoption, 'systemctl', side_effect=lambda *a, **k: native_units(selected, *a, **k)), \
         patch.object(adoption, 'optional', return_value=None):
        first = adoption.fingerprint(selected)
        managed.write_text('[Service]\nEnvironment=RELAY_APP_SERVER_INPUTS=initial\n')
        assert adoption.fingerprint(selected) == first
        custom = directory / '90-owner.conf'
        custom.write_text('[Service]\nEnvironment=OWNER_SETTING=one\n')
        added = adoption.fingerprint(selected)
        assert added['inputs'] != first['inputs']
        custom.write_text('[Service]\nEnvironment=OWNER_SETTING=two\n')
        assert adoption.fingerprint(selected)['inputs'] != added['inputs']
        custom.unlink()
        assert adoption.fingerprint(selected) == first
        managed.write_text('[Service]\nEnvironment=RELAY_APP_SERVER_INPUTS=other\n')
        assert adoption.fingerprint(selected) == first


def gate(payload):
    return {'operationId': payload['operation'], 'target': payload['target'], 'phase': 'applying',
            'active': [], 'unknown': [], 'previousActive': {'appServer': {'active': payload['wasActive']},
                                                         'appServerSocket': {'active': payload['socketWasActive']}}}


def test_admission_reuses_exact_existing_operation_and_rejects_live_or_unknown_work(selected):
    value = gate(selected)
    with patch.object(adoption.subprocess, 'run', side_effect=lambda *a, **k: SimpleNamespace(stdout=json.dumps(value).encode())):
        assert adoption.admission(selected) == value
        for key, changed in [('active', [42]), ('unknown', [42]), ('operationId', 'foreign'),
                             ('target', 'b' * 40), ('phase', 'quiesced')]:
            old = value[key]
            value[key] = changed
            with pytest.raises(ValueError):
                adoption.admission(selected)
            value[key] = old


def test_absent_optional_legacy_snapshot_only_retains_inactive_intent(selected):
    value = gate(selected)
    value['previousActive'] = {}
    with patch.object(adoption.subprocess, 'run', side_effect=lambda *a, **k: SimpleNamespace(stdout=json.dumps(value).encode())):
        assert adoption.admission({**selected, 'wasActive': False, 'socketWasActive': False}) == value
        with pytest.raises(ValueError):
            adoption.admission(selected)
        value['previousActive']['appServer'] = {'active': False}
        with pytest.raises(ValueError):
            adoption.admission({**selected, 'wasActive': False, 'socketWasActive': False})


def activate(selected, observations, *, native_matches=False):
    calls = []
    with patch.object(adoption, 'admission', return_value=gate(selected)), \
         patch.object(adoption, 'native_idle'), \
         patch.object(adoption, 'observe', side_effect=observations), \
         patch.object(adoption, 'native_loaded', return_value=native_matches), \
         patch.object(adoption, 'systemctl', side_effect=lambda *args: calls.append(args)), \
         patch.object(adoption.time, 'sleep'):
        result = adoption.activate(selected)
    return result, calls


def test_unchanged_native_and_control_processes_survive_apply_and_recovery(selected):
    proof = {'native': {'pid': 42}, 'proxy': {'pid': 43}}
    for recovery in [False, True]:
        result, calls = activate({**selected, 'recovery': recovery}, [{'eligible': True, 'proof': proof}])
        assert result == {'eligible': True, 'proof': proof, 'restarted': False}
        assert calls == [('daemon-reload',)]


@pytest.mark.parametrize('socket_active', [False, True])
def test_retry_replaces_stale_native_process_even_without_current_run_change_flags(selected, socket_active):
    selected['socketWasActive'] = socket_active
    proof = {'native': {'pid': 84}}
    result, calls = activate(selected, [{'eligible': False}, {'eligible': True, 'proof': proof}])
    assert result['restarted'] is True and result['proof'] == proof
    assert calls[:3] == [('daemon-reload',), ('stop', selected['socketUnit'], selected['proxyUnit']),
                         ('restart', selected['unit'])]
    assert ('start', selected['socketUnit']) in calls if socket_active else ('start', selected['socketUnit']) not in calls


def test_changed_proxy_rejoins_native_namespace_without_restarting_daemon(selected):
    result, calls = activate(selected, [{'eligible': False}, {'eligible': True, 'proof': {}}], native_matches=True)
    assert result['restarted'] is True
    assert ('stop', selected['socketUnit'], selected['proxyUnit']) in calls
    assert ('restart', selected['unit']) not in calls
    assert ('start', selected['socketUnit']) in calls


def test_failed_control_endpoint_never_becomes_an_accepted_activation(selected):
    with patch.object(adoption, 'admission', return_value=gate(selected)), \
         patch.object(adoption, 'native_idle'), \
         patch.object(adoption, 'observe', return_value={'eligible': False}), \
         patch.object(adoption, 'native_loaded', return_value=True), \
         patch.object(adoption, 'systemctl') as ctl, patch.object(adoption.time, 'sleep'), \
         patch.object(adoption.time, 'monotonic', side_effect=[0, 0, 31]):
        with pytest.raises(ValueError, match='APP_SERVER_ACTIVATION_UNPROVEN'):
            adoption.activate(selected)
        assert not any('resume' in call.args for call in ctl.call_args_list)
        assert ('restart', selected['unit']) not in [call.args for call in ctl.call_args_list]


@pytest.mark.parametrize('socket_active', [False, True])
def test_inactive_daemon_intent_never_probes_or_activates_native_server(selected, socket_active):
    selected.update(wasActive=False, socketWasActive=socket_active)
    states = {'unit': {'ActiveState': 'inactive', 'SubState': 'dead'},
              'socketUnit': {'ActiveState': 'active' if socket_active else 'inactive', 'SubState': 'listening'}}
    with patch.object(adoption, 'admission', return_value=gate(selected)), \
         patch.object(adoption, 'observe') as observed, patch.object(adoption, 'probe') as probe, \
         patch.object(adoption, 'service', side_effect=lambda p, key: states[key]), \
         patch.object(adoption, 'socket_loaded', return_value=socket_active), \
         patch.object(adoption, 'systemctl') as ctl:
        assert adoption.activate(selected)['eligible'] is True
        observed.assert_not_called()
        probe.assert_not_called()
        assert not any(call.args[:1] in [('restart',), ('start',)] for call in ctl.call_args_list)


def test_unknown_or_changed_loaded_proof_is_fail_closed_and_never_exposes_native_error():
    with patch.object(adoption, 'capture', side_effect=OSError('private native error')):
        assert adoption.observe({}) == {'eligible': False, 'reason': 'APP_SERVER_LOADED_INPUTS_UNPROVEN'}
    with patch.object(adoption, 'capture', return_value={'native': {'pid': 2}}):
        assert adoption.observe({'before': {'native': {'pid': 1}}})['eligible'] is False


def test_systemd_socket_can_be_listening_or_running_after_proxy_activation():
    assert adoption.active({'ActiveState': 'active', 'SubState': 'listening'}, socket=True)
    assert adoption.active({'ActiveState': 'active', 'SubState': 'running'}, socket=True)
    assert not adoption.active({'ActiveState': 'inactive', 'SubState': 'dead'}, socket=True)


def test_native_config_rpc_tracks_managed_policy_across_project_trust_changes(tmp_path):
    if not shutil.which('node'):
        pytest.skip('Node native control client runtime unavailable')
    client = tmp_path / 'fixture-client.mjs'
    payload = {'clientModule': str(client), 'codexHome': '/fixture/codex-home',
               'controlSocket': '/fixture/control.sock', 'direct': False, 'uid': 501, 'home': '/fixture/home'}
    def probe(requirements, config, uid=501):
        requirements = {'defaultPermissions': ':danger-full-access',
                        'allowedPermissionProfiles': {':danger-full-access': True}, **requirements}
        config = {'default_permissions': ':danger-full-access', **config}
        shared = Path(__file__).parents[2] / 'controller/src/app-server-connection.mjs'
        client.write_text('export { MANAGED_PERMISSION_PROFILE, PREDECESSOR_PERMISSION_PROFILE, verifyManagedTarget } from '
            + json.dumps(shared.as_uri()) + ';\n'
            + 'export async function connectAppServer() { return { codexHome: "/fixture/codex-home", '
            + 'async request(method, params) { switch (method) {'
            + 'case "configRequirements/read": return ' + json.dumps({'requirements': requirements}) + ';'
            + 'case "config/read": return ' + json.dumps({'config': config}) + ';'
            + 'case "command/exec": if (params.permissionProfile !== ":danger-full-access" || '
            + 'params.cwd !== "/fixture/home" || params.command.join(" ") !== "/usr/bin/id -u") throw Error(); '
            + 'return ' + json.dumps({'exitCode': 0, 'stdout': f'{uid}\n', 'stderr': ''})
            + '; } }, close() {} }; }')
        result = subprocess.run(['node', '--input-type=module', '--eval', adoption.PROBE],
                                input=json.dumps(payload), text=True, capture_output=True, check=True)
        return json.loads(result.stdout)
    first = probe({'nested': {'allow': True, 'profiles': ['one', 'two']}}, {})
    trusted = probe({'nested': {'profiles': ['one', 'two'], 'allow': True}},
                    {'projects': {'/fixture/new': {'trust_level': 'trusted'}}})
    assert trusted == first
    assert probe({'nested': {'profiles': ['two', 'one'], 'allow': True}}, {}) != first
    for requirements, config, diagnostic in [
            ({'defaultPermissions': None}, {}, 'PROFILE_MISMATCH;expected=:danger-full-access;observed=unknown'),
            ({'defaultPermissions': 'relay-developer'}, {},
             'PROFILE_MISMATCH;expected=:danger-full-access;observed=relay-developer'),
            ({'allowedPermissionProfiles': {':danger-full-access': False}}, {},
             'PROFILE_MISMATCH;expected=:danger-full-access;observed=:danger-full-access'),
            ({'allowedPermissionProfiles': {':danger-full-access': True, 'relay-developer': True}}, {},
             'PROFILE_MISMATCH;expected=:danger-full-access;observed=:danger-full-access;alsoEnabled=relay-developer'),
            ({}, {'default_permissions': 'different'}, 'PROFILE_MISMATCH;expected=:danger-full-access;observed=unknown'),
            ({}, {'sandbox_mode': 'workspace-write'}, 'CONFIG_UNPROVEN')]:
        with pytest.raises(subprocess.CalledProcessError) as failed:
            probe(requirements, config)
        assert failed.value.stderr == f'APP_SERVER_{diagnostic}\n'
        if diagnostic.startswith('PROFILE_MISMATCH'):
            assert adoption.re.fullmatch(adoption.PROBE_DIAGNOSTIC, failed.value.stderr.strip())
    with pytest.raises(subprocess.CalledProcessError) as failed:
        probe({}, {}, uid=0)
    assert failed.value.stderr == 'APP_SERVER_IDENTITY_UNPROVEN\n'



def test_unchanged_input_metadata_does_not_change_loaded_runtime_fingerprint(selected):
    with patch.object(adoption, 'systemctl', side_effect=lambda *a, **k: native_units(selected, *a, **k)), \
         patch.object(adoption, 'optional', return_value=None):
        first = adoption.fingerprint(selected)
        Path(selected['binary']).chmod(0o755)
        Path(selected['requirements']).chmod(0o640)
        assert adoption.fingerprint(selected) == first


def test_bounded_recovery_uses_existing_native_continuation_reader_for_original_target(selected):
    selected.update(recovery=True, boundedRecovery='/fixture/deploy/bounded_recovery.py')
    record = json.loads(Path(selected['operationRecord']).read_text())
    record['target_head'] = 'b' * 40
    Path(selected['operationRecord']).write_text(json.dumps(record))
    proof = {'operationId': selected['operation'], 'originalTarget': record['target_head'],
             'desiredTarget': selected['target']}
    with patch.object(adoption, 'admission', return_value=gate(selected)), \
         patch.object(adoption, 'observe', return_value={'eligible': True, 'proof': {}}), \
         patch.object(adoption, 'systemctl'), \
         patch.object(adoption.subprocess, 'run', return_value=SimpleNamespace(stdout=json.dumps(proof).encode())) as reader:
        assert adoption.activate(selected)['restarted'] is False
        assert reader.call_args.args[0] == ['/usr/bin/python3', '-I', selected['boundedRecovery'],
            'backend-validate-applying', selected['operationRecord'], selected['target'], selected['operation']]
        proof['operationId'] = 'foreign'
        reader.return_value = SimpleNamespace(stdout=json.dumps(proof).encode())
        with pytest.raises(ValueError):
            adoption.activate(selected)


def test_busy_existing_transition_lock_prevents_any_service_mutation(selected):
    import fcntl
    with open(selected['operationLock'], 'rb') as current:
        fcntl.flock(current.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        with patch.object(adoption, 'systemctl') as ctl:
            with pytest.raises(BlockingIOError):
                adoption.activate(selected)
            ctl.assert_not_called()


def test_unchanged_native_direct_endpoint_failure_leaves_daemon_and_control_intact(selected):
    selected['socketWasActive'] = False
    with patch.object(adoption, 'admission', return_value=gate(selected)), \
         patch.object(adoption, 'observe', return_value={'eligible': False}), \
         patch.object(adoption, 'native_loaded', return_value=True), \
         patch.object(adoption, 'systemctl') as ctl:
        with pytest.raises(ValueError, match='APP_SERVER_NATIVE_ENDPOINT_UNPROVEN'):
            adoption.activate(selected)
        assert [call.args for call in ctl.call_args_list] == [('daemon-reload',)]


def test_native_bind_identity_detects_atomic_replacement_without_hashing_public_contents(tmp_path):
    source = tmp_path / 'host-resolver'
    source.write_text('synthetic resolver contents')
    namespace = tmp_path / 'namespace'
    visible = namespace / 'etc/resolv.conf'
    visible.parent.mkdir(parents=True)
    visible.hardlink_to(source)
    definition = {'type': 'a(ssbt)', 'data': [[str(source), '/etc/resolv.conf', True, 16384]]}
    replies = [{'type': 'o', 'data': ['/org/freedesktop/systemd1/unit/fixture_2eservice']}, definition]
    def path(*parts):
        return namespace if parts == ('/proc', '42', 'root') else Path(*parts)
    def read(arguments, **kwargs):
        return SimpleNamespace(stdout=json.dumps(replies[0] if 'GetUnit' in arguments else replies[1]).encode())
    with patch.object(adoption, 'Path', side_effect=path), patch.object(adoption.subprocess, 'run', side_effect=read):
        first = adoption.native_bind_inputs({'unit': 'fixture.service'}, 42)
        source.chmod(0o644)
        assert adoption.native_bind_inputs({'unit': 'fixture.service'}, 42) == first
        replacement = tmp_path / 'replacement'
        replacement.write_bytes(source.read_bytes())
        replacement.replace(source)
        with pytest.raises(ValueError):
            adoption.native_bind_inputs({'unit': 'fixture.service'}, 42)
        visible.unlink()
        visible.hardlink_to(source)
        assert adoption.native_bind_inputs({'unit': 'fixture.service'}, 42) != first
        source.unlink()
        with pytest.raises(ValueError):
            adoption.native_bind_inputs({'unit': 'fixture.service'}, 42)
        visible.unlink()
        assert adoption.native_bind_inputs({'unit': 'fixture.service'}, 42) == {str(source) + ':/etc/resolv.conf': None}


def test_failed_native_activation_is_contained_for_existing_snapshot_recovery(selected):
    with patch.object(adoption, 'admission', return_value=gate(selected)), \
         patch.object(adoption, 'native_idle'), \
         patch.object(adoption, 'observe', return_value={'eligible': False}), \
         patch.object(adoption, 'native_loaded', return_value=False), \
         patch.object(adoption, 'systemctl') as ctl, patch.object(adoption.time, 'sleep'), \
         patch.object(adoption.time, 'monotonic', side_effect=[0, 0, 31]):
        with pytest.raises(ValueError, match='APP_SERVER_ACTIVATION_UNPROVEN'):
            adoption.activate(selected)
        assert ctl.call_args_list[-1].args == ('stop', selected['socketUnit'], selected['proxyUnit'], selected['unit'])
        assert not any('resume' in call.args for call in ctl.call_args_list)


def test_native_work_refusal_precedes_every_disruptive_service_action(selected):
    with patch.object(adoption, 'native_idle', side_effect=ValueError('APP_SERVER_NATIVE_WORK_OR_IDLE_UNPROVEN')), \
         patch.object(adoption, 'systemctl') as ctl:
        with pytest.raises(ValueError, match='NATIVE_WORK_OR_IDLE_UNPROVEN'):
            adoption.replace_active(selected, False)
        ctl.assert_not_called()


@pytest.mark.parametrize('state,accepted', [('idle', True), ('active', False), ('approval', False),
    ('queued', False), ('goal-active', False), ('goal-paused', True), ('ephemeral', True),
    ('goals-disabled', True), ('goals-unknown', False), ('unreadable', False)])
def test_native_idle_probe_accounts_for_threads_inputs_goals_and_unknowns(tmp_path, state, accepted):
    client = tmp_path / 'fixture-client.mjs'
    alias = tmp_path / 'native.sock'
    alias.touch()
    thread = {'id': 'root-thread', 'status': {'type': 'active' if state == 'active' else 'idle',
              'activeFlags': ['waitingOnApproval'] if state == 'approval' else []}, 'ephemeral': state == 'ephemeral'}
    client.write_text('export async function connectAppServer(){return {codexHome:"/fixture",close(){},async request(method,p){'
        + 'switch(method){case "thread/loaded/list":return {data:["root-thread"],nextCursor:null};'
        + 'case "thread/read":return ' + json.dumps({'thread': thread}) + ';'
        + 'case "thread/queue/list":return ' + json.dumps({'data': [1] if state == 'queued' else [], 'nextCursor': None}) + ';'
        + 'case "thread/goal/get":' + ('throw Object.assign(Error(),{code:"APP_SERVER_GOALS_DISABLED"});'
            if state.startswith('goals-') else 'return ' + json.dumps({'goal': {'status': state[5:]} if state.startswith('goal-') else None}) + ';')
        + 'case "experimentalFeature/list":return ' + json.dumps({'data': [{'name': 'goals', 'enabled': False}]
            if state == 'goals-disabled' else [], 'nextCursor': None}) + ';default:throw Error();}}}}')
    if state == 'unreadable':
        client.write_text('export async function connectAppServer(){throw Error("private provider detail")}')
    result = subprocess.run(['node', '--input-type=module', '--eval', adoption.IDLE_PROBE],
                            input=json.dumps({'clientModule': str(client), 'nativeSocket': str(alias), 'codexHome': '/fixture'}),
                            capture_output=True, text=True, timeout=10)
    assert (result.returncode == 0) == accepted
    if accepted:
        assert result.stdout == 'APP_SERVER_NATIVE_IDLE\n'
