"""Run only inside test_native_legacy_preflight's private synthetic root.

Protection checks, files-only NSS, Preflight and Broker lifecycle are real.
Release attestation and legacy content seals explicitly stand in for upstream
qualification; no historical artifact, package, service or credential is used.
"""
import contextlib
import copy
import ctypes
import hashlib
import io
import json
import os
from pathlib import Path
import sys

sys.dont_write_bytecode = True
SOURCE = Path('/source')
sys.path.insert(0, str(SOURCE / 'deploy'))
import config
import native_github_lifecycle as lifecycle
import native_maintenance
import native_preflight as preflight


def put(path, content, mode=0o644):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content if isinstance(content, bytes) else content.encode())
    path.chmod(mode)
    return path


def snapshot():
    """All fixture installation/account bytes and metadata, except read atime."""
    result = {}
    for base in ['/etc', '/var', '/opt', '/usr/local', '/run/lock']:
        root = Path(base)
        for path in [root, *root.rglob('*')]:
            info = path.lstat()
            result[str(path)] = (info.st_ino, info.st_uid, info.st_gid,
                info.st_mode, info.st_mtime_ns, info.st_ctime_ns,
                path.read_bytes() if path.is_file() else None)
    return result


def effective_capabilities(value=None):
    """Drop DAC bypass in this namespace to obtain actual kernel read denial."""
    class Header(ctypes.Structure):
        _fields_ = [('version', ctypes.c_uint32), ('pid', ctypes.c_int)]
    class Data(ctypes.Structure):
        _fields_ = [('effective', ctypes.c_uint32), ('permitted', ctypes.c_uint32),
                   ('inheritable', ctypes.c_uint32)]
    libc = ctypes.CDLL(None, use_errno=True)
    header, data = Header(0x20080522, 0), (Data * 2)()
    assert libc.capget(ctypes.byref(header), data) == 0
    previous = [entry.effective for entry in data]
    if value is not None:
        for entry, selected in zip(data, value):
            entry.effective = selected
        assert libc.capset(ctypes.byref(header), data) == 0
    return previous


def forbidden(*_args, **_kwargs):
    raise AssertionError('Crossed Broker/package/credential mutation boundary')


def main(scenario):
    assert os.geteuid() == 0 and Path('/private-fixture').read_text() == 'synthetic-only'
    revision = 'a' * 40
    value = json.loads((SOURCE / 'deploy/example.json').read_text())
    value['consumer']['repository'] = 'example-org/one'
    value['consumer']['repositories'] = ['example-org/one', 'example-org/two']
    value['environment']['nativeGithub'] = {'enabled': True, 'default': True,
        'adoptLegacy': True, 'users': ['primary', 'supplementary']}
    defaults = json.loads(Path('/defaults.json').read_text())
    payload = preflight.broker_payload(value, revision, SOURCE)
    legacy_apps = copy.deepcopy(payload['apps'])
    # Synthetic App key references have harmless placeholder content; Preflight
    # checks metadata only. No signing/token/Broker process is ever started.
    for role in ['writer', 'reviewer']:
        put(payload['apps'][role]['privateKeyFile'], 'synthetic-placeholder', 0o600)
    put('/etc/passwd', 'root:x:0:0:root:/root:/bin/false\n'
        'primary:x:1001:733:primary:/nonexistent:/bin/false\n'
        'supplementary:x:1002:1002:supplementary:/nonexistent:/bin/false\n')
    put('/etc/group', 'root:x:0:\ncodex-relay-native-github:x:733:supplementary\n')
    put('/etc/nsswitch.conf', 'passwd: files\ngroup: files\n')
    put('/usr/local/bin/relay-native-github', lifecycle.LEGACY_LAUNCHER, 0o755)
    put('/etc/codex-relay-native-github.json', json.dumps(legacy_apps), 0o600)
    old_state = Path('/var/lib/codex-relay-native-github')
    old_state.mkdir(parents=True, mode=0o700)
    for suffix in ['socket', 'service']:
        put('/etc/systemd/system/codex-relay-native-github.' + suffix,
            (SOURCE / ('deploy/native-github/codex-relay-native-github.' + suffix)).read_bytes())
    seals = {}
    for name in lifecycle.LEGACY_FILES:
        path = put(Path('/opt/codex-relay-native-github') / name,
            ('synthetic legacy ' + name).encode())
        seals[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    lifecycle.LEGACY_FILES = seals
    put('/run/lock/relay-native-github.lock', b'', 0o600)
    selected_calls = []
    def selected(source, *, current_required):
        assert source == SOURCE and current_required is False
        selected_calls.append('modeled-selected-release')
        return {'revision': revision, 'manifest': {'runtime': 'native'}}
    native_maintenance.installed = selected
    lifecycle.write = forbidden
    lifecycle.systemctl = forbidden
    lifecycle.Installation.normalize_public_directory = forbidden
    lifecycle.subprocess.run = forbidden
    preflight.packages = forbidden
    preflight.download = forbidden
    if scenario.startswith('rollback-'):
        instance = lifecycle.Installation(payload)
        binding = instance.binding()
        binding.update(ownsLegacy=True, legacyRuntime=True,
            client=str(instance.legacy_runtime() / lifecycle.FILES[0]),
            clientState=str(instance.legacy_runtime() / 'client-state'),
            revision='legacy-runtime-content-verified')
        put(instance.descriptor, json.dumps(binding))
        instance.state.mkdir(parents=True, mode=0o700)
        put(old_state / 'unrelated.lease-retirement', 'retained unrelated old state', 0o600)
        # Rollback adoption uses namespaced state and does not consult the old
        # global group; removing it must not block supported rollback recovery.
        put('/etc/group', 'root:x:0:\n')
        if scenario == 'rollback-lease':
            put(instance.state / 'active.lease.json', '{}', 0o600)
    error = None
    if scenario == 'adoption-omitted':
        value['environment']['nativeGithub']['adoptLegacy'] = False
        error = 'NATIVE_GITHUB_LEGACY_ADOPTION_REQUIRED'
    elif scenario == 'writer-order':
        value['consumer']['repositories'].reverse()
        error = 'NATIVE_GITHUB_LEGACY_CONFIGURATION_CONFLICT'
    elif scenario in ['primary', 'supplementary']:
        value['environment']['nativeGithub']['users'].remove(scenario)
        error = 'NATIVE_GITHUB_LEGACY_MEMBERSHIP_SELECTION_REQUIRED'
    elif scenario.startswith('lease:'):
        put(old_state / scenario.split(':', 1)[1], '{}', 0o600)
        error = 'NATIVE_GITHUB_LEGACY_COMMANDS_OR_RETIREMENT_PENDING'
    elif scenario == 'rollback-lease':
        error = 'NATIVE_GITHUB_LEGACY_COMMANDS_OR_RETIREMENT_PENDING'
    elif scenario == 'state-missing':
        old_state.rmdir()
        error = FileNotFoundError
    elif scenario.endswith('-unreadable'):
        Path({'state-unreadable': str(old_state), 'passwd-unreadable': '/etc/passwd',
              'group-unreadable': '/etc/group'}[scenario]).chmod(0)
        error = {'state-unreadable': PermissionError,
                 'passwd-unreadable': 'NATIVE_GITHUB_LEGACY_MEMBERSHIP_UNPROVEN',
                 'group-unreadable': KeyError}[scenario]
    before = snapshot()
    previous = effective_capabilities()
    if scenario.endswith('-unreadable'):
        # Keep permitted capabilities to restore fixture inspection afterward;
        # no host identity, account, permission or capability changes occur.
        effective_capabilities([0, 0])
        denied = {'state-unreadable': old_state, 'passwd-unreadable': Path('/etc/passwd'),
                  'group-unreadable': Path('/etc/group')}[scenario]
        try:
            list(denied.iterdir()) if denied.is_dir() else denied.read_bytes()
        except PermissionError:
            pass
        else:
            raise AssertionError('Fixture did not establish kernel read denial')
        if scenario == 'passwd-unreadable':
            assert lifecycle.pwd.getpwall() == [], 'Expected files-only NSS unknown enumeration'
    try:
        try:
            result = preflight.inspect(value, revision, SOURCE, defaults, acquire=False)
        except (OSError, ValueError, KeyError) as observed:
            assert error is not None
            assert isinstance(observed, error) if isinstance(error, type) else str(observed) == error
        else:
            assert error is None, (scenario, result)
            assert result['status'] == 'NATIVE_PREFLIGHT_VERIFIED'
    finally:
        effective_capabilities(previous)
    assert selected_calls == ['modeled-selected-release']
    assert snapshot() == before, 'Preview mutated installation/account evidence'
    if scenario.startswith('drift-'):
        if scenario == 'drift-lease':
            put(old_state / 'arrived.lease-retirement', '{}', 0o600)
            diagnostic = 'NATIVE_GITHUB_LEGACY_COMMANDS_OR_RETIREMENT_PENDING'
        else:
            path = Path('/etc/passwd' if scenario == 'drift-primary' else '/etc/group')
            content = (path.read_text() + 'late:x:1003:733:late:/nonexistent:/bin/false\n'
                if scenario == 'drift-primary' else path.read_text().replace(':733:supplementary', ':733:supplementary,late'))
            put(path, content)
            diagnostic = 'NATIVE_GITHUB_LEGACY_MEMBERSHIP_SELECTION_REQUIRED'
        before = snapshot()
        # Enter the real lifecycle CLI: a fresh Installation is evaluated under
        # its actual protected fcntl lock, without any cached preview verdict.
        sys.argv = ['native_github_lifecycle.py']
        sys.stdin = io.StringIO(json.dumps(payload))
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            try:
                lifecycle.main()
            except SystemExit as observed:
                assert observed.code == 1
            else:
                raise AssertionError('Execution accepted dynamic drift')
        assert stdout.getvalue() == '' and stderr.getvalue() == diagnostic + '\n'
        assert snapshot() == before, 'Execution mutated Broker before refusing drift'
    print(json.dumps({'scenario': scenario, 'protectedRoot': True, 'preflight': 'real',
        'accounts': 'files-only-NSS', 'previewMutation': False,
        'executionDriftRechecked': scenario.startswith('drift-')}))


if __name__ == '__main__':
    main(sys.argv[1])
