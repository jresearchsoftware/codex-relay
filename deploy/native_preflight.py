"""Prepare immutable dependencies while the old installation remains usable.

Only protected release/cache staging is writable here. Active helpers, config,
units, users, runtime selection and runner eligibility belong to later Apply.
Dynamic Native/legacy work and operation state are checked again by prepare.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import stat
import subprocess
import sys
import tempfile
import urllib.request

sys.dont_write_bytecode = True
if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from native_operation import protected, require


def parent(path):
    for item in [Path(path), *Path(path).parents]:
        if os.path.lexists(item):
            protected(item, directory=True)


def directory(path, mode=0o700):
    path = Path(path)
    parent(path)
    path.mkdir(parents=True, mode=mode, exist_ok=True)
    protected(path, directory=True)
    return path


def download(url, destination, *, digest=None):
    destination = Path(destination)
    directory(destination.parent)
    if os.path.lexists(destination):
        protected(destination)
        if digest is not None:
            require(hashlib.sha256(destination.read_bytes()).hexdigest() == digest,
                    'PREFLIGHT_CACHED_PACKAGE_DIGEST_CHANGED')
        return
    descriptor, temporary = tempfile.mkstemp(prefix='.acquire-', dir=destination.parent)
    try:
        # Match the owning Ansible get_url agent. The official endpoint refuses
        # generic urllib's default agent. This needs no not-yet-installed curl.
        request = urllib.request.Request(url, headers={'User-Agent': 'ansible-httpget'})
        try:
            with os.fdopen(descriptor, 'wb') as stream, urllib.request.urlopen(request, timeout=600) as response:
                shutil.copyfileobj(response, stream)
                stream.flush()
                os.fsync(stream.fileno())
        except OSError:
            require(False, 'PREFLIGHT_PACKAGE_ACQUISITION_FAILED')
        with open(temporary, 'rb') as stream:
            stream.flush()
            os.fsync(stream.fileno())
        require(digest is None or hashlib.sha256(Path(temporary).read_bytes()).hexdigest() == digest,
                'PREFLIGHT_ACQUIRED_PACKAGE_DIGEST_MISMATCH')
        os.chmod(temporary, 0o600)
        os.replace(temporary, destination)
    finally:
        if os.path.lexists(temporary):os.unlink(temporary)


def credential(path, *, owner=0, modes={0o400, 0o600}, maximum=16384):
    """Metadata only: credentials are never returned or copied into a report."""
    path = Path(path)
    for ancestor in path.parents:
        info = ancestor.lstat()
        require(stat.S_ISDIR(info.st_mode) and info.st_uid in [0, owner]
                and not info.st_mode & 0o022, 'PREFLIGHT_CREDENTIAL_PARENT_UNSAFE')
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_uid == owner
            and stat.S_IMODE(info.st_mode) in modes and 0 < info.st_size <= maximum,
            'PREFLIGHT_CREDENTIAL_MISSING_OR_UNSAFE')


def broker_payload(config, revision, source):
    from config import compile_inputs, app_server_identity
    values = compile_inputs(config)
    namespace = config['environment']['namespace']
    selected = config['environment'].get('nativeGithub', {})
    apps = {}
    for role in ['writer', 'reviewer']:
        apps[role] = {'appId': str(values['relay_' + role + '_app_id']),
            'installationId': str(values['relay_' + role + '_app_installation_id']),
            'privateKeyFile': values['relay_' + role + '_credential_key_file'],
            'repositories': values['relay_' + role + '_repositories']}
    return {'namespace': namespace, 'revision': revision, 'source': str(source),
        'enabled': selected.get('enabled', False), 'default': selected.get('default', False),
        'adoptLegacy': selected.get('adoptLegacy', False),
        'users': sorted(set(selected.get('users', []) +
            ([app_server_identity(namespace)] if config['environment'].get('appServer') else []))), 'apps': apps}


def package_guard(source, home, binary, version, *, normalize=False):
    module = source / 'deploy/ansible/roles/relay_codex_runtime/files/relay-codex-package-guard.py'
    return runpy.run_path(str(module))['qualify'](str(home), str(binary), version, normalize=normalize)


def packages(config, revision, source, defaults, *, fresh=False):
    from config import compile_inputs
    values = compile_inputs(config)
    install = Path(values['relay_install_root'])
    cache_root = Path(values['relay_runner_package_cache_root'])
    cache = directory(cache_root / 'native-preflight'
                      / config['environment']['namespace'] / revision)
    version = defaults['relay_codex_cli_version']
    current_binary = install / 'codex-runtime/bin/codex'
    prepared = None
    deferred = False
    reusable = False
    if os.path.lexists(current_binary):
        # A known existing immutable package is reusable without network. Do not
        # quietly repair unknown executable bytes while claiming early refusal.
        link = os.readlink(current_binary) if current_binary.is_symlink() else ''
        selected = re.search(r'/packages/standalone/releases/([0-9]+[.][0-9]+[.][0-9]+)-[a-z0-9_-]+/(?:bin/)?codex$', link)
        require(selected is not None, 'PREFLIGHT_EXISTING_CODEX_PACKAGE_UNPROVEN')
        installed_version = selected[1]
        package_guard(source, install / 'codex-runtime/package-home', current_binary, installed_version)
        require(subprocess.run([str(current_binary), '--version'], capture_output=True, timeout=30,
            env={'PATH': '/usr/bin:/bin', 'HOME': '/nonexistent'}).stdout.strip() ==
                ('codex-cli ' + installed_version).encode(), 'PREFLIGHT_CODEX_VERSION_UNPROVEN')
        reusable = installed_version == version
    if not reusable:
        available = shutil.which('curl', path='/usr/bin:/bin') or shutil.which('wget', path='/usr/bin:/bin')
        require(available or fresh, 'PREFLIGHT_OFFICIAL_INSTALLER_DOWNLOADER_UNAVAILABLE')
        if not available:
            # Normal fresh Apply installs curl through relay_base before the
            # official installer. No old runtime is being quiesced on this path.
            deferred = True
    if not reusable and not deferred:
        prepared = directory(cache / 'codex')
        installer = prepared / 'install.sh'
        download(defaults['relay_codex_installer_url'], installer)
        home, command = prepared / 'package-home', prepared / 'package-bin/codex'
        if not os.path.lexists(command):
            directory(home)
            directory(command.parent)
            result = subprocess.run(['/bin/sh', str(installer), '--release', version],
                env={'HOME': str(home), 'CODEX_HOME': str(home), 'CODEX_INSTALL_DIR': str(command.parent),
                     'CODEX_NON_INTERACTIVE': '1', 'PATH': '/usr/bin:/bin'},
                capture_output=True, timeout=570)
            require(result.returncode == 0, 'PREFLIGHT_CODEX_PACKAGE_ACQUISITION_FAILED')
            package_guard(source, home, command, version, normalize=True)
        package_guard(source, home, command, version)
        result = subprocess.run([str(command), '--version'], capture_output=True, timeout=30,
                                env={'PATH': '/usr/bin:/bin', 'HOME': '/nonexistent'})
        require(result.returncode == 0 and result.stdout.strip() == ('codex-cli ' + version).encode(),
                'PREFLIGHT_CODEX_PACKAGE_VERSION_UNPROVEN')
    # Existing healthy native-updating runners need no download of an older
    # bootstrap package. Fresh slots acquire the exact cache Apply consumes.
    from managed_pool import pool_contract
    roots = [install / 'runner'] + [Path(member['root']) for member in pool_contract(config)['members']
        [:config['consumer']['generalRunnerPool']['desiredCapacity']]]
    runner_archive = None
    if any(not (path / 'bin/Runner.Listener').is_file() for path in roots):
        runner_version = defaults['relay_runner_package_version']
        name = 'actions-runner-linux-x64-' + runner_version + '.tar.gz'
        runner_archive = cache_root / name
        download('https://github.com/actions/runner/releases/download/v' + runner_version + '/' + name,
                 runner_archive, digest=defaults['relay_runner_package_sha256'])
        result = subprocess.run(['/usr/bin/python3', '-I', str(source /
            'deploy/ansible/roles/relay_runner/files/relay-runner-archive-check.py'), str(runner_archive), runner_version],
            capture_output=True, timeout=90)
        require(result.returncode == 0, 'PREFLIGHT_RUNNER_ARCHIVE_UNPROVEN')
    return {'preparedCli': str(prepared) if prepared else None,
            'runnerArchive': str(runner_archive) if runner_archive else None,
            **({'deferredCli': 'normal-fresh-base-package-setup'} if deferred else {})}


def inspect(config, revision, source, defaults, *, acquire=True, token_supplied=False, fresh=False,
            ordinary=False):
    from config import compile_inputs
    from native_maintenance import installed, idle
    from native_github_lifecycle import Installation
    from native_transition import original_context, legacy_call, manual_publication_processes_stopped, preserve_stop_boundary
    import native_operation
    import pwd
    require(isinstance(defaults, dict) and set(defaults) == {'relay_codex_cli_version',
        'relay_codex_installer_url', 'relay_runner_package_version', 'relay_runner_package_sha256'}
        and all(isinstance(value, str) for value in defaults.values())
        and re.fullmatch(r'[0-9]+[.][0-9]+[.][0-9]+', defaults['relay_codex_cli_version'])
        and re.fullmatch(r'[0-9]+[.][0-9]+[.][0-9]+', defaults['relay_runner_package_version'])
        and re.fullmatch('[a-f0-9]{64}', defaults['relay_runner_package_sha256'])
        and defaults['relay_codex_installer_url'] == 'https://chatgpt.com/codex/install.sh'
        and type(token_supplied) is bool and type(fresh) is bool, 'PREFLIGHT_PIN_BINDING_INVALID')
    values = compile_inputs(config)
    require(os.geteuid() == 0 and re.fullmatch('[a-f0-9]{40}', revision), 'PREFLIGHT_ROOT_AND_EXACT_TARGET_REQUIRED')
    install = Path(values['relay_install_root'])
    record_path = Path('/var/lib') / (config['environment']['namespace'] + '-production-operation.json')
    record = native_operation.read(record_path) if os.path.lexists(record_path) else None
    try:selected = installed(source, current_required=False)
    except ValueError:
        require(record is not None, 'PREFLIGHT_SELECTED_SOURCE_UNPROVEN')
        selected = installed(source, current_required=False, recovery_operation=record['operationId'])
    require(selected['revision'] == revision and selected['manifest'].get('runtime') == 'native',
            'PREFLIGHT_SELECTED_SOURCE_UNPROVEN')
    original = original_context(install, record)
    plan = None
    if ordinary:
        from native_apply_plan import select
        from native_maintenance import verify
        require(record is None and original is not None
                and original['manifest'].get('runtime') == 'native', 'ORDINARY_NATIVE_INSTALLATION_REQUIRED')
        plan = select(original, {**selected, 'config': config})
        require('runner' not in plan['components'], 'ORDINARY_RUNNER_MAINTENANCE_REQUIRED_USE_ADMIN_INSTALL')
        # Health is a fresh supported-interface observation, not an earlier
        # receipt, package version or live PID. It need not reject unaffected
        # active Native work when no endpoint/runtime change is selected.
        verify(original)
    require(not fresh or original is None and (record is None or record['previousRevision'] == 'none'),
            'PREFLIGHT_FRESH_BINDING_CHANGED')
    if original:
        if plan is None or plan['idleRequired']:
            idle(original)
        if original['manifest'].get('runtime') != 'native' and (original['source'] / 'controller/src/admission-cli.mjs').exists():
            observed = legacy_call(original, 'status')
            require(observed.get('active') == [] and observed.get('unknown') == []
                and (observed.get('phase') == 'open' or record is not None and observed.get('operationId') ==
                     native_operation.settlement_operation(record)), 'PREFLIGHT_LEGACY_WORK_UNSETTLED')
            manual_publication_processes_stopped(original)
            preserve_stop_boundary(original)
    for name in ['relay-native-maintenance', 'relay-codex-smoke', 'relay-production-local-apply']:
        path = install / name
        if os.path.lexists(path):protected(path)
    for role in ['writer', 'reviewer']:
        supplied = values.get('relay_' + role + '_credential_source_file')
        path = supplied or values['relay_' + role + '_credential_key_file']
        if supplied or config['environment'].get('nativeGithub', {}).get('enabled'):
            credential(path, modes={0o400, 0o600} if supplied else {0o600, 0o640})
    supplied = values.get('relay_codex_credential_source_file')
    if supplied:
        credential(supplied)
    elif config['environment']['codexTokenRequired'] and not token_supplied:
        try:owner = pwd.getpwnam(config['consumer']['runtimeUser']).pw_uid
        except KeyError:require(False, 'PREFLIGHT_CODEX_TOKEN_NOT_PROVISIONED')
        credential(values['relay_codex_access_token_file'], owner=owner, modes={0o600})
    # The Broker owns adoption/default/lease/ownership rules. Use its read-only
    # check, retaining its protected paths and exact legacy source predicates.
    Installation(broker_payload(config, revision, source)).reconcile(check=True)
    prepared = packages(config, revision, source, defaults, fresh=fresh) if acquire else {}
    return {'status': 'NATIVE_PREFLIGHT_VERIFIED', 'revision': revision, **prepared,
        **({'applyPlan': plan} if plan is not None else {}),
        'remainingChecks': ['activation', 'installed-runtime-and-broker', 'paired-app-servers', 'runner-readiness']}


def promote_cli(prepared, install, source, version):
    """Consume the already verified package; never reacquire it after quiesce."""
    require(isinstance(version, str) and re.fullmatch(r'[0-9]+[.][0-9]+[.][0-9]+', version),
            'PREFLIGHT_CLI_VERSION_INVALID')
    prepared, install = Path(prepared), Path(install)
    qualified = package_guard(source, prepared / 'package-home', prepared / 'package-bin/codex', version)
    source_home = prepared / 'package-home'
    home = directory(install / 'codex-runtime/package-home')
    relative = Path(qualified['binary']).relative_to(source_home)
    release_relative = Path(*relative.parts[:4])
    destination = home / release_relative
    if not os.path.lexists(destination):
        directory(destination.parent, 0o755)
        shutil.copytree(source_home / release_relative, destination, symlinks=True)
    # Refuse a conflicting same-name payload rather than extracting over it.
    for original in (source_home / release_relative).rglob('*'):
        actual = destination / original.relative_to(source_home / release_relative)
        require(actual.is_symlink() == original.is_symlink()
            and (os.readlink(actual) == os.readlink(original) if original.is_symlink()
                 else actual.is_dir() if original.is_dir() else actual.is_file()
                    and actual.read_bytes() == original.read_bytes()), 'PREFLIGHT_CODEX_PROMOTION_CONFLICT')
    for command in [install / 'codex-runtime/bin/codex', install / 'codex-runtime/package-bin/codex']:
        directory(command.parent, 0o755)
        if os.path.lexists(command):
            require(command.is_symlink() and command.lstat().st_uid == 0, 'PREFLIGHT_CODEX_COMMAND_CONFLICT')
        temporary = command.with_name('.codex-prepared-' + str(os.getpid()))
        temporary.symlink_to(home / relative)
        os.replace(temporary, command)
    # A protected owner route may inherit umask 077. Keep publication private
    # until the existing whole-package owner normalizes every created ancestor;
    # chmod of the home alone would leave packages/standalone unreadable.
    home.chmod(0o700)
    package_guard(source, home, install / 'codex-runtime/bin/codex', version, normalize=True)


def main():
    source = Path(__file__).resolve().parents[1]
    payload = json.load(sys.stdin)
    if payload.get('action') == 'promote-cli':
        promote_cli(payload['prepared'], payload['install'], source, payload.get('version'))
        print(json.dumps({'status': 'NATIVE_PREPARED_CLI_PROMOTED'}))
    else:
        print(json.dumps(inspect(payload['config'], payload['revision'], source, payload.get('defaults'),
            acquire=payload.get('acquire', True), token_supplied=payload.get('tokenSupplied', False),
            fresh=payload.get('fresh', False), ordinary=payload.get('ordinary', False)), sort_keys=True))


if __name__ == '__main__':
    try:main()
    except Exception as error:
        code = str(error)
        print(code if re.fullmatch('[A-Z_]{1,120}', code) else 'NATIVE_PREFLIGHT_UNPROVEN', file=sys.stderr)
        raise SystemExit(1)
