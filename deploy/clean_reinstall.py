"""Owner-authorized runtime retirement; retained state is never recursive cleanup.

The public controller holds the host deployment mutex across retirement, fresh
apply and post-check. This helper additionally reserves the ordinary production
operation before stopping units or moving files. An interrupted invocation is
evidence for diagnosis, never implicit permission to retry.
"""
from contextlib import contextmanager
import base64
import fcntl
import grp
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import stat
import subprocess
import sys


def require(condition, code, *, observation=None):
    if not condition:
        error = ValueError('REINSTALL_' + code)
        if observation is not None:
            error.observation = observation
        raise error


def present(path):
    return path.exists() or path.is_symlink()


def protected(path, root, owner_uid, *, directory=False):
    require(path.is_relative_to(root), 'UNSAFE_PATH')
    first = True
    while True:
        info = path.lstat()
        kind = stat.S_ISDIR if directory or not first else stat.S_ISREG
        require(kind(info.st_mode) and info.st_uid == owner_uid and not info.st_mode & 0o022
                and (not first or directory or info.st_nlink == 1), 'UNSAFE_PATH')
        if path == root:
            return
        first = False
        path = path.parent


def fsync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def write_new(path, value):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, 'w') as stream:
            json.dump(value, stream, sort_keys=True)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        fsync_dir(path.parent)


def update_journal(path, journal, stage):
    journal['stage'] = stage
    temporary = path.with_name(path.name + '.next')
    write_new(temporary, journal)
    os.replace(temporary, path)
    fsync_dir(path.parent)


def namespace_paths(config, root):
    namespace = config['environment']['namespace']
    require(isinstance(namespace, str) and re.fullmatch('[a-z][a-z0-9-]{0,30}', namespace), 'NAMESPACE')
    return {
        'install': root / 'opt' / namespace,
        'config': root / 'etc' / namespace,
        'state': root / 'var/lib' / namespace,
        'operation': root / 'var/lib' / (namespace + '-production-operation.json'),
        'journal': root / 'var/lib' / (namespace + '-clean-reinstall.json'),
        'lock': root / 'run' / namespace / 'production-operation.lock',
    }


def unit_names(config):
    namespace = config['environment']['namespace']
    if config['environment'].get('instance'):
        names = [namespace + suffix for suffix in [
            '-reviewer-recovery.timer', '-reviewer-recovery.service', '-reviewer.service',
            '-runner.service', '-general-runner.service', '-controller.service', '-openai-mtls-proxy.service']]
    else:
        names = ['reviewer-mcp-recovery.timer', 'reviewer-mcp-recovery.service', 'reviewer-mcp.service',
                 'relay-runner.service', 'relay-general-runner.service', 'relay-controller.service',
                 'relay-openai-mtls-proxy.service']
    # Physical pool services have a separate owner and serve other namespaces.
    # Their registrations and unit lifecycle are never namespace retirement.
    extra_slots = [] if 'generalRunnerPool' in config['consumer'] else config['consumer'].get('executionSlots', [])[1:]
    owner_proxy = [namespace + '-owner-app-server-proxy.' + kind for kind in ('socket', 'service')
                   if config['environment'].get('ownerAppServerProxy')]
    return names + owner_proxy + [namespace + '-slot-' + slot['id'] + '-runner.service'
                    for slot in extra_slots] + [
        names[2].removesuffix('.service') + '.socket',
        namespace + '-relay-manual-outcome.socket', namespace + '-relay-manual-outcome@.service']


def runner_specs(config):
    namespace = config['environment']['namespace']
    names = unit_names(config)
    if 'generalRunnerPool' in config['consumer']:
        return [('runner', config['environment']['runner']['user'], names[3])]
    return [('runner', config['environment']['runner']['user'], names[3]),
            ('general-runner', config['environment']['generalRunner']['user'], names[4])] + [
        ('slots/' + slot['id'] + '/runner', slot['runnerUser'],
         namespace + '-slot-' + slot['id'] + '-runner.service')
        for slot in config['consumer'].get('executionSlots', [])[1:]]


def managed_unit(config, name):
    return name in unit_names(config) or bool(re.fullmatch(
        re.escape(config['environment']['namespace'] + '-relay-manual-outcome@')
        + r'[A-Za-z0-9_.:\\-]{1,200}\.service', name))


def checked_systemctl(runner, *args):
    result = runner(['/bin/systemctl', *args], capture_output=True, text=True)
    checked_result(result, 'SERVICE_TRANSITION_FAILED')
    return result.stdout


def checked_result(result, code):
    """Retain native failure evidence for the existing protected reporter."""
    if result.returncode:
        raise ValueError('REINSTALL_' + code) from subprocess.CalledProcessError(
            result.returncode, getattr(result, 'args', None),
            output=getattr(result, 'stdout', None), stderr=getattr(result, 'stderr', None))


def unknown_unit_text(path, root, owner_uid, metadata=None):
    """Read bounded regular content through protected unit roots and link chains."""
    roots = [root / value for value in ['etc/systemd/system', 'usr/lib/systemd/system',
                                       'lib/systemd/system']]
    def identity(info):
        # A successful read may update atime; mutation checks need nanosecond
        # modification/change times, not the lossy stat_result tuple or atime.
        return (info.st_dev, info.st_ino, info.st_mode, info.st_nlink, info.st_uid,
                info.st_gid, info.st_size, info.st_mtime_ns, info.st_ctime_ns)
    try:
        for _ in range(16):
            # Debian's usr-merge alias is the sole accepted directory symlink.
            if path.is_relative_to(root / 'lib') and (root / 'lib').is_symlink():
                protected(root, root, owner_uid, directory=True)
                alias = root / 'lib'
                require(alias.lstat().st_uid == owner_uid and os.readlink(alias) in
                        ['usr/lib', '/usr/lib'], 'UNKNOWN_UNIT_UNCLASSIFIABLE')
                path = root / 'usr/lib' / path.relative_to(root / 'lib')
            require(any(path.is_relative_to(base) for base in roots)
                    and path.suffix in ['.service', '.socket'], 'UNKNOWN_UNIT_UNCLASSIFIABLE')
            protected(path.parent, root, owner_uid, directory=True)
            info = path.lstat()
            if stat.S_ISLNK(info.st_mode):
                require(info.st_uid == owner_uid, 'UNKNOWN_UNIT_UNCLASSIFIABLE')
                target = Path(os.readlink(path))
                logical = root / str(target).lstrip('/') if target.is_absolute() else path.parent / target
                path = Path(os.path.normpath(logical))
                # A systemd mask is classified by device identity, without reading it.
                if path == root / 'dev/null':
                    protected(path.parent, root, owner_uid, directory=True)
                    masked = path.lstat()
                    require(stat.S_ISCHR(masked.st_mode) and masked.st_uid == owner_uid
                            and masked.st_rdev == os.makedev(1, 3), 'UNKNOWN_UNIT_UNCLASSIFIABLE')
                    return ''
                continue
            require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1
                    and info.st_size <= 1024 * 1024, 'UNKNOWN_UNIT_UNCLASSIFIABLE')
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(fd, 'rb') as stream:
                require(identity(os.fstat(stream.fileno())) == identity(info), 'UNKNOWN_UNIT_UNCLASSIFIABLE')
                content = stream.read(1024 * 1024 + 1)
                require(len(content) <= 1024 * 1024 and identity(os.fstat(stream.fileno())) == identity(info)
                        and identity(path.lstat()) == identity(info), 'UNKNOWN_UNIT_UNCLASSIFIABLE')
                text = content.decode('utf-8')
                if metadata is not None:
                    metadata.update(path=path, info=info)
                return text
    except (OSError, UnicodeError, ValueError):
        raise ValueError('REINSTALL_UNKNOWN_UNIT_UNCLASSIFIABLE;inspect-top-level-systemd-service-links') from None
    raise ValueError('REINSTALL_UNKNOWN_UNIT_UNCLASSIFIABLE;inspect-top-level-systemd-service-links')


def foreign_unit_warning(unit, metadata, root, owner_uid):
    info = metadata.get('info')
    if info is None or (info.st_uid == owner_uid and not info.st_mode & 0o022):
        return None
    writers, lookup = [], 'not-group-writable'
    if info.st_mode & 0o020:
        try:
            group = grp.getgrgid(info.st_gid)
            writers = sorted({account.pw_uid for account in pwd.getpwall()
                              if (account.pw_gid == info.st_gid or account.pw_name in group.gr_mem)
                              and account.pw_uid != info.st_uid})
            lookup = 'listed-other-writers' if writers else 'no-other-listed-account'
        except KeyError:
            lookup = 'group-unavailable'
    return {'unit': '/' + str(unit.relative_to(root)),
            'inspectedPath': '/' + str(metadata['path'].relative_to(root)),
            'uid': info.st_uid, 'gid': info.st_gid, 'mode': format(stat.S_IMODE(info.st_mode), '04o'),
            'groupWriters': writers, 'groupLookup': lookup}


def emit_foreign_unit_warning(warning):
    print('REINSTALL_FOREIGN_UNIT_WARNING;' + json.dumps(warning, sort_keys=True)
          + ';review-unit-provenance-and-writers;current-content-unrelated;'
          'content-and-group-membership-can-change-after-inspection', file=sys.stderr)


def inspect_units(config, paths, root, owner_uid, runner, *, stopped=False, listeners=None, warnings=None):
    units = {}
    names = unit_names(config)
    prefix = '/opt/' + config['environment']['namespace'] + '/'
    systemd_root = root / 'etc/systemd/system'
    protected(systemd_root, root, owner_uid, directory=True)
    template = names[-1]
    for path in [*systemd_root.glob('*.service'), *systemd_root.glob('*.socket')]:
        if path.name in names:
            continue
        # A missing deployment snapshot cannot let a newly selected unit name
        # hide a differently named service still using this runtime namespace.
        metadata = {}
        unknown_lines = unknown_unit_text(path, root, owner_uid, metadata).splitlines()
        if ('# relay-install-root=' + prefix.rstrip('/') in unknown_lines or any((prefix in line or line == 'ListenStream=/run/' + config['environment']['namespace'] + '-manual-outcome.sock')
               and not line.lstrip().startswith(('#', ';'))
               for line in unknown_lines)):
            raise ValueError('REINSTALL_UNSUPPORTED_RUNTIME_UNIT')
        warning = foreign_unit_warning(path, metadata, root, owner_uid)
        if warning is not None:
            identity = json.dumps(warning, sort_keys=True)
            if warnings is None or identity not in warnings:
                emit_foreign_unit_warning(warning)
                if warnings is not None:
                    warnings.add(identity)
    for name in names:
        instance = name not in unit_names(config)
        fragment = template if instance else name
        path = systemd_root / fragment
        if name == template:
            # A bare template is a protected source file, not a running
            # service. Inspect each actual socket-created Writer instance.
            if not present(path):
                continue
            protected(path, root, owner_uid)
            lines = path.read_text().splitlines()
            require('ExecStart=' + prefix + 'relay-manual-outcome-writer' in lines
                    and 'User=root' in lines, 'UNIT_IDENTITY_UNPROVEN')
            for base in ['etc/systemd/system', 'run/systemd/system', 'usr/lib/systemd/system', 'lib/systemd/system']:
                require(not present(root / base / (template + '.d')), 'UNIT_OVERRIDE_UNSUPPORTED')
            result = runner(['/bin/systemctl', 'list-units', template.replace('@.', '@*.'),
                             '--all', '--plain', '--no-legend', '--no-pager'], capture_output=True, text=True)
            checked_result(result, 'UNIT_OBSERVATION_UNAVAILABLE')
            for line in result.stdout.splitlines():
                instance_name = line.split()[0]
                require(managed_unit(config, instance_name) and instance_name not in unit_names(config), 'UNIT_IDENTITY_UNPROVEN')
                if instance_name not in names:
                    names.append(instance_name)
            continue
        result = runner(['/bin/systemctl', 'show', name, '--no-pager',
                         '--property=LoadState,ActiveState,SubState,MainPID,ControlPID,FragmentPath,DropInPaths,ControlGroup'],
                        capture_output=True, text=True)
        checked_result(result, 'UNIT_OBSERVATION_UNAVAILABLE')
        fields = dict(line.split('=', 1) for line in result.stdout.splitlines() if '=' in line)
        if fields.get('LoadState') == 'not-found':
            require(not present(path), 'UNIT_IDENTITY_UNPROVEN')
            continue
        require(fields.get('LoadState') == 'loaded' and present(path), 'UNIT_IDENTITY_UNPROVEN')
        protected(path, root, owner_uid)
        lines = path.read_text().splitlines()
        socket = name.endswith('.socket')
        if name == names[2].removesuffix('.service') + '.socket':
            binding = ('# managed-by: codex-relay-reviewer-socket' in lines
                       and '# relay-install-root=' + prefix.rstrip('/') in lines
                       and 'Service=' + names[2] in lines and 'Accept=no' in lines)
        else:
            binding = ('Unit=' + name.removesuffix('.timer') + '.service' in lines if name.endswith('.timer')
                       else 'ListenStream=/run/' + config['environment']['namespace'] + '-manual-outcome.sock' in lines
                       and 'Accept=yes' in lines and 'SocketUser=root' in lines
                       and 'SocketGroup=' + config['environment']['reviewerUser'] in lines and 'SocketMode=0660' in lines if socket
                       else any(line.startswith('ExecStart=' + prefix) for line in lines))
        if fragment == template:
            binding = binding and 'ExecStart=' + prefix + 'relay-manual-outcome-writer' in lines and 'User=root' in lines
        require(binding and fields.get('FragmentPath') == '/etc/systemd/system/' + fragment,
                'UNIT_IDENTITY_UNPROVEN')
        identities = {names[2]: config['environment']['reviewerUser'],
                      **{unit: identity for _, identity, unit in runner_specs(config)}}
        if name in identities:
            require('User=' + identities[name] in lines, 'UNIT_IDENTITY_UNPROVEN')
        # The sole supported drop-in belongs to the fixed production-apply
        # boundary. Unknown persistent or transient overrides block retirement.
        allowed = '/etc/systemd/system/' + names[3] + '.d/production-local-apply.conf'
        drops = fields.get('DropInPaths', '').split()
        require(all(value == allowed for value in drops), 'UNIT_OVERRIDE_UNSUPPORTED')
        for drop in drops:
            protected(root / drop.lstrip('/'), root, owner_uid)
        require(fields.get('ActiveState') in ['active', 'inactive', 'failed'], 'UNIT_TRANSITION_PENDING')
        timer = name.endswith('.timer')
        activation_unit = timer or socket
        if activation_unit:
            # Timer units expose timing state, not service PID properties. A
            # listening socket may retain its own canonical systemd cgroup;
            # socket-created service instances are checked independently.
            require((fields['ActiveState'], fields.get('SubState')) in [
                        *([('active', 'listening')] if socket else [('active', 'waiting'), ('active', 'elapsed')]),
                        ('inactive', 'dead'), ('failed', 'failed')]
                    and fields.get('MainPID', '0') == '0' and fields.get('ControlPID', '0') == '0'
                    and fields.get('ControlGroup', '') in
                        (['', '/system.slice/' + name] if socket else ['']), 'UNIT_TRANSITION_PENDING')
        else:
            require(fields.get('ControlPID') == '0', 'UNIT_TRANSITION_PENDING')
            require(re.fullmatch('[0-9]+', fields.get('MainPID', '')), 'UNIT_IDENTITY_UNPROVEN')
        if stopped:
            require(fields.get('ActiveState') in ['inactive', 'failed']
                    and (activation_unit or fields.get('MainPID') == '0'),
                    'WORKERS_NOT_QUIESCENT')
        elif name in {unit for _, _, unit in runner_specs(config)} and fields['ActiveState'] == 'active':
            runner_root = '/opt/' + config['environment']['namespace'] + '/' + next(
                relative for relative, _, unit in runner_specs(config) if unit == name)
            require('ExecStart=' + runner_root + '/run.sh' in lines
                    and fields['MainPID'] != '0'
                    and fields.get('ControlGroup') == '/system.slice/' + name,
                    'WORKERS_NOT_QUIESCENT')
            if listeners is not None:
                listeners[name] = {'pid': fields['MainPID'], 'root': runner_root,
                                   'user': identities[name], 'cgroup': fields['ControlGroup']}
        elif name in {unit for _, _, unit in runner_specs(config)}:
            require(fields['MainPID'] == '0', 'WORKERS_NOT_QUIESCENT')
        elif not activation_unit and name in [names[1], *names[5:]]:
            require(fields['ActiveState'] in ['inactive', 'failed'] and fields['MainPID'] == '0',
                    'WORKERS_NOT_QUIESCENT')
        units[name] = fields['ActiveState']
    return units


def workers_quiescent(config, root, user_ids=None, *, listeners=None, stopped_units=None):
    if 'generalRunnerPool' not in config['consumer']:
        return _legacy_workers_quiescent(config, root, user_ids, listeners=listeners, stopped_units=stopped_units)
    # Keep the exact original idle-chain proof for this namespace's dedicated
    # Production Runner. Shared General Runner/model UIDs can legitimately be
    # busy for another repository and are not a whole-host stop authority.
    production = config['environment']['runner']['user']
    selected = {**config, 'consumer': {**config['consumer'], 'runtimeUser': production, 'executionSlots': []},
                'environment': {**config['environment'], 'generalRunner': {'user': production}}}
    _legacy_workers_quiescent(selected, root, user_ids, listeners=listeners, stopped_units=stopped_units)
    allowed = {value['cgroup'] for value in (listeners or {}).values()}
    if not stopped_units:
        allowed.add('/system.slice/' + unit_names(config)[2])  # separately proved managed Reviewer, stopped below
    _recovery_processes(config, namespace_paths(config, Path(root)), Path(root), idle_cgroups=allowed)


def _legacy_workers_quiescent(config, root, user_ids=None, *, listeners=None, stopped_units=None):
    names = [config['consumer']['runtimeUser'], config['environment']['runner']['user'],
             config['environment']['generalRunner']['user']]
    names += [slot[key] for slot in config['consumer'].get('executionSlots', [])[1:]
              for key in ['runnerUser', 'runtimeUser']]
    ids = {}
    for name in names:
        try:
            value = user_ids[name] if user_ids is not None else pwd.getpwnam(name).pw_uid
            ids[name] = value[0] if isinstance(value, tuple) else value
        except KeyError:
            raise ValueError('REINSTALL_WORKER_IDENTITY_UNPROVEN') from None
    require(0 not in ids.values(), 'WORKER_IDENTITY_UNPROVEN')
    proc = root / 'proc'
    require(proc.is_dir(), 'PROCESS_OBSERVATION_UNAVAILABLE')
    observed = {}
    members = {name: set() for name in listeners or {}}
    for path in proc.iterdir():
        if not path.name.isdecimal():
            continue
        protected_process = False
        try:
            uid = path.stat().st_uid
            protected_process = uid in ids.values()
            groups = (path / 'cgroup').read_text().splitlines() if listeners or stopped_units else []
            for line in groups:
                group = line.split(':', 2)[2]
                for name, listener in (listeners or {}).items():
                    if group == listener['cgroup'] or group.startswith(listener['cgroup'] + '/'):
                        # Account for every managed member before filtering by
                        # UID, including foreign identities and child cgroups.
                        members[name].add(path.name)
                        protected_process = True
            status = dict(line.split(':', 1) for line in (path / 'status').read_text().splitlines() if ':' in line)
            uids = [int(value) for value in status['Uid'].split()]
            if stopped_units:
                # MainPID zero does not prove that a unit has no surviving
                # children (including Reviewer/root-owned service children).
                for line in groups:
                    group = line.split(':', 2)[2]
                    require(not any(group == '/system.slice/' + name or
                                    group.startswith('/system.slice/' + name + '/')
                                    for name in stopped_units), 'WORKERS_NOT_QUIESCENT')
            protected_process = protected_process or bool(set(uids) & set(ids.values()))
            if not protected_process:
                continue
            require(listeners, 'WORKERS_NOT_QUIESCENT')
            # Only the fixed idle runner chain, in its proven systemd cgroup,
            # may survive admission. Names alone do not establish idle state.
            def birth():
                fields = (path / 'stat').read_text().rsplit(') ', 1)[1].split()
                require(fields[0] not in ['Z', 'X'], 'WORKERS_NOT_QUIESCENT')
                return fields[19]
            before = birth()
            require(uids == [uid] * 4,
                    'WORKERS_NOT_QUIESCENT')
            argv = (path / 'cmdline').read_bytes().rstrip(b'\0').decode().split('\0')
            exe = os.readlink(path / 'exe')
            cwd = os.readlink(path / 'cwd')
            matches = [value for value in listeners.values() if ids[value['user']] == uid
                       and any(line == '0::' + value['cgroup'] or
                               line.split(':', 2)[1:] == ['name=systemd', value['cgroup']]
                               for line in groups)]
            require(len(matches) == 1, 'WORKERS_NOT_QUIESCENT')
            listener = matches[0]
            base = listener['root']
            # The supported run.sh unit has no arguments. Relative paths are
            # resolved only against that exact runner working directory.
            require(cwd == base and argv, 'WORKERS_NOT_QUIESCENT')
            executable = argv[0] if argv[0].startswith('/') else base + '/' + argv[0].removeprefix('./')
            shell = exe in ['/usr/bin/bash', '/bin/bash']
            if shell:
                require(len(argv) == 2 and argv[0] in ['/bin/bash', '/usr/bin/bash', 'bash'],
                        'WORKERS_NOT_QUIESCENT')
                script = argv[1] if argv[1].startswith('/') else base + '/' + argv[1].removeprefix('./')
                require(script in [base + '/run.sh', base + '/run-helper.sh'], 'WORKERS_NOT_QUIESCENT')
                role = script.removeprefix(base + '/')
            else:
                require(exe == base + '/bin/Runner.Listener' and executable == exe
                        and argv[1:] == ['run'], 'WORKERS_NOT_QUIESCENT')
                role = 'listener'
            require(birth() == before and path.stat().st_uid == uid,
                    'WORKERS_NOT_QUIESCENT')
            observed[path.name] = (status['PPid'].strip(), listener['pid'], role)
        except FileNotFoundError:
            # A disappearing protected identity or managed cgroup member
            # leaves its execution state ambiguous; guessing is not safe.
            require(not protected_process, 'WORKERS_NOT_QUIESCENT')
        except (OSError, KeyError, UnicodeError, IndexError):
            raise ValueError('REINSTALL_WORKERS_NOT_QUIESCENT') from None
    if listeners:
        for name, listener in listeners.items():
            require(listener['pid'] in observed and observed[listener['pid']][2] == 'run.sh',
                    'WORKERS_NOT_QUIESCENT')
            require(len(members[name]) == 3 and all(
                pid in observed and observed[pid][1] == listener['pid'] for pid in members[name]),
                'WORKERS_NOT_QUIESCENT')
            require({observed[pid][2] for pid in members[name]} == {'run.sh', 'run-helper.sh', 'listener'},
                    'WORKERS_NOT_QUIESCENT')
        for pid, (parent, main, role) in observed.items():
            if pid != main:
                require(parent in observed and (role, observed[parent][2]) in [
                    ('run-helper.sh', 'run.sh'), ('listener', 'run-helper.sh')], 'WORKERS_NOT_QUIESCENT')
            visited = set()
            while pid != main:
                require(pid in observed and pid not in visited and observed[pid][1] == main,
                        'WORKERS_NOT_QUIESCENT')
                visited.add(pid)
                pid = observed[pid][0]


def retained_paths_outside_runtime(config, install):
    paths = config['consumer']['paths']
    retained = [paths[key] for key in ['credentialEnv', 'credentialKeyFile', 'attemptRoot',
                                      'claimRoot', 'workRoot', 'diagnosticsRoot']]
    environment = config['environment']
    for name, field in [('reviewerCredential', 'sourceKeyFile'), ('writerCredential', 'sourceKeyFile'),
                        ('codexCredential', 'sourceTokenFile')]:
        if name in environment:
            retained.append(environment[name][field])
    retained.extend(environment.get('tls', {}).get('source', {}).values())
    retained.extend(environment['ingress']['protectedPaths'])
    logical_install = Path('/opt') / environment['namespace']
    for value in retained:
        path = Path(value)
        require(not path.is_relative_to(logical_install) and not logical_install.is_relative_to(path),
                'PROTECTED_STATE_OVERLAPS_RUNTIME')


def runtime_layout(install, root, owner_uid, config=None):
    """Unknown namespace contents need owner diagnosis; never silently absorb them."""
    directories = {'releases', 'codex-runtime', 'runner', 'general-runner'}
    if (config or {}).get('consumer', {}).get('executionSlots'):
        directories.add('slots')
    for path in install.iterdir():
        if path.name == 'current' or path.name in ['runner', 'general-runner']:
            continue
        if path.name in directories:
            protected(path, root, owner_uid, directory=True)
        else:
            require(path.name.startswith('relay-'), 'UNSUPPORTED_RUNTIME_ENTRY')
            protected(path, root, owner_uid)
    if 'slots' in directories and present(install / 'slots'):
        slots = {slot['id'] for slot in config['consumer']['executionSlots'][1:]}
        for path in (install / 'slots').iterdir():
            require(path.name in slots, 'UNSUPPORTED_RUNTIME_SLOT')
            protected(path, root, owner_uid, directory=True)
            for child in path.iterdir():
                if child.name == 'runner':
                    continue
                require(child.name.startswith('relay-'), 'UNSUPPORTED_RUNTIME_SLOT_ENTRY')
                protected(child, root, owner_uid)


@contextmanager
def operation_lock(path, root, owner_uid):
    protected(path.parent, root, owner_uid, directory=True)
    try:
        fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
        os.fchmod(fd, 0o644)
    except FileExistsError:
        fd = os.open(path, os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        info = os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_uid == owner_uid and info.st_nlink == 1
                and stat.S_IMODE(info.st_mode) in [0o600, 0o644], 'OPERATION_LOCK_UNSAFE')
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError('REINSTALL_OPERATION_BUSY') from None
        require(path.lstat().st_ino == info.st_ino, 'OPERATION_LOCK_CHANGED')
        yield
    finally:
        os.close(fd)


def harden_operation_directory(config, *, root=Path('/'), owner_uid=0, reviewer_gid=None):
    """Repair only the known legacy runtime directory before admission changes.

    No lock is created or replaced. Unknown directory contents, ownership and
    aliases remain a diagnostic boundary rather than an invitation to chmod.
    """
    root = Path(root)
    path = namespace_paths(config, root)['lock']
    if not present(path.parent):
        return False
    protected(path.parent.parent, root, owner_uid, directory=True)
    parent = os.open(path.parent.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    directory = lock = None
    try:
        before = os.stat(path.parent.name, dir_fd=parent, follow_symlinks=False)
        require(stat.S_ISDIR(before.st_mode) and before.st_uid == owner_uid,
                'OPERATION_DIRECTORY_UNSAFE')
        if stat.S_IMODE(before.st_mode) != 0o770:
            protected(path.parent, root, owner_uid, directory=True)
            return False
        reviewer_gid = (grp.getgrnam(config['environment']['reviewerUser']).gr_gid
                        if reviewer_gid is None else reviewer_gid)
        require(before.st_gid == reviewer_gid, 'OPERATION_DIRECTORY_UNSAFE')
        directory = os.open(path.parent.name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                            dir_fd=parent)
        stamp = lambda info: (info.st_dev, info.st_ino, info.st_uid, info.st_gid,
                              info.st_mode, info.st_nlink, info.st_mtime_ns, info.st_ctime_ns)
        require(stamp(os.fstat(directory)) == stamp(before)
                and set(os.listdir(directory)) == {path.name}, 'OPERATION_DIRECTORY_UNSAFE')
        lock_before = os.stat(path.name, dir_fd=directory, follow_symlinks=False)
        require(stat.S_ISREG(lock_before.st_mode) and lock_before.st_uid == owner_uid
                and lock_before.st_nlink == 1 and stat.S_IMODE(lock_before.st_mode) == 0o644
                and lock_before.st_dev == before.st_dev, 'OPERATION_LOCK_UNSAFE')
        lock = os.open(path.name, os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
        require(stamp(os.fstat(lock)) == stamp(lock_before), 'OPERATION_LOCK_CHANGED')
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError('REINSTALL_OPERATION_BUSY') from None
        require(stamp(os.stat(path.name, dir_fd=directory, follow_symlinks=False)) == stamp(lock_before)
                and stamp(os.fstat(lock)) == stamp(lock_before)
                and stamp(os.stat(path.parent.name, dir_fd=parent, follow_symlinks=False)) == stamp(before)
                and stamp(os.fstat(directory)) == stamp(before)
                and set(os.listdir(directory)) == {path.name}, 'OPERATION_DIRECTORY_CHANGED')
        os.fchmod(directory, 0o750)
        os.fsync(directory)
        return True
    finally:
        for descriptor in [lock, directory, parent]:
            if descriptor is not None:
                os.close(descriptor)


def resource_boundary(config):
    """Physical and privileged identities retained by a replacement install.

    Desired model profiles, repository allowlists and reviewer targets are not
    resource identity. Their normal config validation and capability checks
    remain the installer's responsibility.
    """
    consumer = config['consumer']
    return {
        'consumer': {key: consumer.get(key) for key in [
            'paths', 'runtimeUser', 'writerApp', 'writerIdentity', 'remediationIdentity',
            'executionSlots']},
        'managedPool': 'generalRunnerPool' in consumer,
    }


def prove_git_resource_boundary(config, *, root=Path('/'), owner_uid=0):
    """Prove live resource identities without consulting historical intent.

    An old deployment snapshot is diagnostic evidence, not a prerequisite. The
    live consumer and protected unit identities establish what can be retained;
    the remaining runner/process/credential checks still run independently.
    """
    paths = namespace_paths(config, Path(root))
    actual = _recovery_json(_recovery_bytes(paths['config'] / 'consumer.json', Path(root),
                                           owner_uid, owner_uid))
    prove_consumer_resources(config, actual, root=root, owner_uid=owner_uid)


def prove_consumer_resources(config, actual, *, root=Path('/'), owner_uid=0):
    """Check retained identities/units against a target-verified context.

    Ordinary callers read the live consumer above. Drift recovery can use only
    original bytes independently authenticated against the protected gate by the
    actual installed validator, while malformed live bytes remain preserved.
    """
    desired_boundary = resource_boundary(config)
    require(resource_boundary({'consumer': actual}) == desired_boundary,
            'RESOURCE_MIGRATION_UNSUPPORTED')
    names = unit_names(config)
    identities = {names[2]: config['environment']['reviewerUser'],
                  **{unit: identity for _, identity, unit in runner_specs(config)}}
    for name, identity in identities.items():
        path = Path(root) / 'etc/systemd/system' / name
        try:
            raw = _recovery_bytes(path, Path(root), owner_uid, owner_uid)
        except FileNotFoundError:
            raise ValueError('REINSTALL_RESOURCE_MIGRATION_UNSUPPORTED') from None
        require('User=' + identity in raw.decode().splitlines(), 'RESOURCE_MIGRATION_UNSUPPORTED')


def decommission(config, revision, report, *, root=Path('/'), owner_uid=0,
                 runner=subprocess.run, user_ids=None, operation_id=None, admission_probe=None,
                 git_desired=False):
    """Retire runtime under an already-held public host deployment mutex."""
    root = Path(root)
    require(type(git_desired) is bool, 'GIT_DESIRED_INVALID')
    require(re.fullmatch('[0-9a-f]{40}', revision or ''), 'TARGET_INVALID')
    require(not report.get('blockers') and report.get('installed', {}).get('status') == 'present'
            and (git_desired or (report.get('configuration', {}).get('consumer') == 'equivalent'
            and report.get('configuration', {}).get('deployment') in ['equivalent', 'unavailable'])),
            'INVENTORY_NOT_PROVEN')
    paths = namespace_paths(config, root)
    for key in ['install', 'config', 'state']:
        protected(paths[key], root, owner_uid, directory=True)
    protected(paths['operation'].parent, root, owner_uid, directory=True)
    require(not present(paths['journal']) and not present(paths['journal'].with_name(paths['journal'].name + '.next'))
            and not present(paths['operation']), 'RECOVERY_REQUIRED')
    retained_paths_outside_runtime(config, paths['install'])
    runtime_layout(paths['install'], root, owner_uid, config)
    current = paths['install'] / 'current'
    info = current.lstat()
    require(stat.S_ISLNK(info.st_mode) and info.st_uid == owner_uid, 'INSTALLED_IDENTITY_UNPROVEN')
    release = current.resolve(strict=True)
    require(release.parent == paths['install'] / 'releases' and re.fullmatch('[0-9a-f]{40}', release.name),
            'INSTALLED_IDENTITY_UNPROVEN')
    protected(release, root, owner_uid, directory=True)
    manifest_path = release / 'artifact-manifest.json'
    protected(manifest_path, root, owner_uid)
    manifest = json.loads(manifest_path.read_text())
    require(manifest.get('commit') == release.name and all(manifest.get(key, release.name) == release.name
            for key in ['installedRevision', 'resolvedRevision']),
            'INSTALLED_IDENTITY_UNPROVEN')
    identity_path = release / 'reviewed-source/.relay-source.json'
    protected(identity_path, root, owner_uid)
    identity = json.loads(identity_path.read_text())
    require(report['installed'].get('revision') == release.name and identity.get('revision') == release.name
            and isinstance(manifest.get('gitTree'), str) and re.fullmatch('[0-9a-f]{40}', manifest['gitTree'])
            and identity.get('tree') == manifest['gitTree'], 'INSTALLED_IDENTITY_UNPROVEN')
    if git_desired:
        prove_git_resource_boundary(config, root=root, owner_uid=owner_uid)
    require(release.name != revision, 'CURRENT_INSTALLATION_USE_APPLY')
    if 'generalRunnerPool' in config['consumer']:
        pool_admission_status(config, release, revision, operation_id, {'applying'},
                              root=root, owner_uid=owner_uid, probe=admission_probe)
    archive = paths['install'].parent / ('.' + paths['install'].name + '-retired-' + release.name + '-' + revision)
    require(not present(archive), 'RECOVERY_ARCHIVE_EXISTS')
    # Runner roots are retained as complete trees. Relative registration paths,
    # credential material and runner package identity therefore remain intact.
    runners = []
    for name, identity, _ in runner_specs(config):
        path = paths['install'] / name
        if present(path):
            metadata = path.lstat()
            value = user_ids[identity] if user_ids is not None else pwd.getpwnam(identity).pw_uid
            uid = value[0] if isinstance(value, tuple) else value
            require(stat.S_ISDIR(metadata.st_mode) and metadata.st_uid == uid
                    and not metadata.st_mode & 0o022, 'RUNNER_ROOT_UNSAFE')
            runners.append(name)
    markers = []
    for name in ['reviewer-activation-authorized', 'reviewer-recovery-requires-activation']:
        path = paths['config'] / name
        if present(path):
            protected(path, root, owner_uid)
            require(stat.S_IMODE(path.stat().st_mode) == 0o600, 'ACTIVATION_MARKER_UNSAFE')
            markers.append(name)
    listeners = {}
    warnings = set()
    units = inspect_units(config, paths, root, owner_uid, runner, listeners=listeners, warnings=warnings)
    workers_quiescent(config, root, user_ids, listeners=listeners)
    journal = {'schemaVersion': 1, 'stage': 'RESERVED', 'sourceRevision': release.name,
               'targetRevision': revision,
               'previousEnvironmentComparison': report['configuration']['deployment'],
               'configurationSha256': hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest(),
               'archive': '/' + str(archive.relative_to(root)), 'runners': runners,
               'activationMarkers': markers, 'units': units}
    if 'generalRunnerPool' in config['consumer']:
        journal['lifecycleOperation'] = operation_id
    with operation_lock(paths['lock'], root, owner_uid):
        require(not present(paths['operation']) and not present(paths['journal']), 'RECOVERY_REQUIRED')
        listeners = {}
        require(inspect_units(config, paths, root, owner_uid, runner, listeners=listeners, warnings=warnings) == units,
                'UNIT_STATE_CHANGED')
        workers_quiescent(config, root, user_ids, listeners=listeners)
        if git_desired:
            prove_git_resource_boundary(config, root=root, owner_uid=owner_uid)
        if 'generalRunnerPool' in config['consumer']:
            pool_admission_status(config, release, revision, operation_id, {'applying'},
                                  root=root, owner_uid=owner_uid, probe=admission_probe)
        # Any interruption from this point leaves a durable reservation. Neither
        # this helper nor public reinstall automatically resets or replays it.
        write_new(paths['journal'], journal)
        write_new(paths['operation'], {'schemaVersion': '1', 'state': 'RECOVERY_REQUIRED',
                                      'phase': 'apply', 'target_head': revision})
        # Stop activation sources before their services, otherwise an arriving
        # private TCP request can reactivate Reviewer during retirement.
        for name in sorted(units, key=lambda name: not name.endswith(('.timer', '.socket'))):
            for action in ['stop', 'disable']:
                journal['serviceTransition'] = {'unit': name, 'action': action}
                update_journal(paths['journal'], journal, 'RESERVED')
                checked_systemctl(runner, action, name)
        units_after = inspect_units(config, paths, root, owner_uid, runner, stopped=True, warnings=warnings)
        require(all(value in ['inactive', 'failed'] for value in units_after.values()), 'SERVICES_NOT_STOPPED')
        workers_quiescent(config, root, user_ids, stopped_units=units_after)
        journal.pop('serviceTransition')
        update_journal(paths['journal'], journal, 'SERVICES_STOPPED')
        archive.mkdir(mode=0o700)
        fsync_dir(archive.parent)
        for name in markers:
            os.rename(paths['config'] / name, archive / name)
        fsync_dir(paths['config'])
        fsync_dir(archive)
        metadata = paths['install'].stat()
        os.rename(paths['install'], archive / 'runtime')
        fsync_dir(archive)
        fsync_dir(paths['install'].parent)
        update_journal(paths['journal'], journal, 'RUNTIME_RETIRED')
        paths['install'].mkdir(mode=stat.S_IMODE(metadata.st_mode))
        os.chown(paths['install'], metadata.st_uid, metadata.st_gid)
        for name in runners:
            parent = (paths['install'] / name).parent
            if parent != paths['install']:
                parent.mkdir(parents=True, exist_ok=True, mode=0o755)
                os.chown(parent, owner_uid, paths['install'].stat().st_gid)
            os.rename(archive / 'runtime' / name, paths['install'] / name)
            fsync_dir(archive / 'runtime')
            fsync_dir(paths['install'])
        fsync_dir(paths['install'].parent)
        update_journal(paths['journal'], journal, 'DECOMMISSIONED')
        journal_digest = hashlib.sha256(paths['journal'].read_bytes()).hexdigest()
    return {'state': 'DECOMMISSIONED', 'sourceRevision': release.name, 'targetRevision': revision,
            'recoveryPath': '/' + str(paths['journal'].relative_to(root)), 'journalSha256': journal_digest}


def _complete(config, revision, *, root=Path('/'), owner_uid=0, operation_id=None, admission_probe=None):
    """Archive recovery evidence only after caller's clean apply/post-check proof."""
    root = Path(root)
    paths = namespace_paths(config, root)
    protected(paths['journal'], root, owner_uid)
    journal = json.loads(paths['journal'].read_text())
    require(journal.get('stage') == 'DECOMMISSIONED' and journal.get('targetRevision') == revision
            and journal.get('configurationSha256') == hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest(),
            'COMPLETION_BINDING_CHANGED')
    require(not present(paths['operation']), 'OPERATION_STILL_PENDING')
    current = paths['install'] / 'current'
    require(current.is_symlink() and current.lstat().st_uid == owner_uid, 'FINAL_IDENTITY_UNPROVEN')
    release = current.resolve(strict=True)
    require(release == paths['install'] / 'releases' / revision, 'FINAL_IDENTITY_UNPROVEN')
    protected(release / 'artifact-manifest.json', root, owner_uid)
    manifest = json.loads((release / 'artifact-manifest.json').read_text())
    require(all(manifest.get(key) == revision for key in ['commit', 'installedRevision', 'resolvedRevision']),
            'FINAL_IDENTITY_UNPROVEN')
    if 'generalRunnerPool' in config['consumer']:
        require(journal.get('lifecycleOperation') == operation_id, 'LIFECYCLE_OPERATION_MISMATCH')
        pool_admission_status(config, release, revision, operation_id, {'verified'},
                              root=root, owner_uid=owner_uid, probe=admission_probe)
    expected_archive = paths['install'].parent / ('.' + paths['install'].name + '-retired-' + journal['sourceRevision'] + '-' + revision)
    require(journal['archive'] == '/' + str(expected_archive.relative_to(root)), 'ARCHIVE_BINDING_CHANGED')
    protected(expected_archive, root, owner_uid, directory=True)
    require(not present(expected_archive / 'decommission.json'), 'ARCHIVE_RECORD_EXISTS')
    update_journal(paths['journal'], journal, 'COMPLETE')
    os.rename(paths['journal'], expected_archive / 'decommission.json')
    fsync_dir(expected_archive)
    fsync_dir(paths['journal'].parent)
    return {'state': 'COMPLETE', 'installedRevision': revision, 'archive': journal['archive']}


def complete(config, revision, *, root=Path('/'), owner_uid=0, operation_id=None, admission_probe=None):
    paths = namespace_paths(config, Path(root))
    with operation_lock(paths['lock'], Path(root), owner_uid):
        return _complete(config, revision, root=root, owner_uid=owner_uid,
                         operation_id=operation_id, admission_probe=admission_probe)


RECOVERY_LIMIT = 65536
# Normal install snapshots include the complete protected pre-cutover evidence.
# Match install_preflight.read's producer/reader bound without widening legacy
# retirement receipts, journals, admission state or other default reads.
INSTALL_SNAPSHOT_LIMIT = 32 * 1024 * 1024


def _recovery_json(raw, *, limit=RECOVERY_LIMIT):
    require(type(limit) is int and 0 < limit <= INSTALL_SNAPSHOT_LIMIT, 'RECOVERY_EVIDENCE_INVALID')
    def unique(pairs):
        value = {}
        for key, item in pairs:
            require(key not in value, 'RECOVERY_EVIDENCE_INVALID')
            value[key] = item
        return value
    require(len(raw) <= limit, 'RECOVERY_EVIDENCE_INVALID')
    value = json.loads(raw, object_pairs_hook=unique)
    require(isinstance(value, dict), 'RECOVERY_EVIDENCE_INVALID')
    return value


def _recovery_bytes(path, root, owner_uid, owner_gid, *, private=False, limit=RECOVERY_LIMIT):
    require(type(limit) is int and 0 < limit <= INSTALL_SNAPSHOT_LIMIT, 'RECOVERY_EVIDENCE_INVALID')
    protected(path, root, owner_uid)
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, 'rb') as stream:
        before = os.fstat(stream.fileno())
        require(stat.S_ISREG(before.st_mode) and before.st_nlink == 1
                and before.st_uid == owner_uid and before.st_size <= limit
                and (not private or (before.st_gid == owner_gid
                     and stat.S_IMODE(before.st_mode) == 0o600)), 'RECOVERY_EVIDENCE_UNSAFE',
                observation={'check': 'recovery-evidence.metadata',
                             'expected': {'regularFile': True, 'links': 1, 'uid': owner_uid, 'maxBytes': limit,
                                          **({'gid': owner_gid, 'mode': 0o600} if private else {})},
                             'observed': {'regularFile': stat.S_ISREG(before.st_mode), 'links': before.st_nlink,
                                          'uid': before.st_uid, 'gid': before.st_gid, 'mode': stat.S_IMODE(before.st_mode),
                                          'bytes': before.st_size}})
        raw = stream.read(limit + 1)
        def stamp(info):
            return (info.st_dev, info.st_ino, info.st_uid, info.st_gid, info.st_mode,
                    info.st_size, info.st_nlink, info.st_mtime_ns, info.st_ctime_ns)
        require(len(raw) <= limit and stamp(before) == stamp(os.fstat(stream.fileno()))
                and stamp(before) == stamp(path.lstat()), 'RECOVERY_EVIDENCE_CHANGED')
    return raw


def _recovery_identity(release, revision, root, owner_uid, owner_gid):
    protected(release, root, owner_uid, directory=True)
    manifest = _recovery_json(_recovery_bytes(release / 'artifact-manifest.json', root, owner_uid, owner_gid))
    identity = _recovery_json(_recovery_bytes(release / 'reviewed-source/.relay-source.json', root, owner_uid, owner_gid))
    require(manifest.get('commit') == revision and identity.get('revision') == revision
            and all(manifest.get(key, revision) == revision for key in ['installedRevision', 'resolvedRevision'])
            and isinstance(manifest.get('gitTree'), str) and re.fullmatch('[0-9a-f]{40}', manifest['gitTree'])
            and identity.get('tree') == manifest['gitTree'], 'RECOVERY_RUNTIME_IDENTITY_UNPROVEN')
    return manifest


def pool_admission_status(config, release, revision, operation_id, phases, *, root=Path('/'), owner_uid=0, probe=None):
    """Observe the existing protected namespace gate, never the shared pool gate."""
    require('generalRunnerPool' in config['consumer'] and isinstance(operation_id, str)
            and re.fullmatch(r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}', operation_id), 'LIFECYCLE_OPERATION_MISMATCH')
    require(probe is not None, 'LIFECYCLE_ADMISSION_PROBE_REQUIRED')
    state = probe(release, 'status', {'operationId': operation_id})
    require(isinstance(state, dict) and state.get('operationId') == operation_id and state.get('target') == revision
            and state.get('phase') in phases and state.get('active') == [] and state.get('unknown') == [],
            'LIFECYCLE_ADMISSION_NOT_DRAINED')
    if state['phase'] == 'verified':
        require(state.get('verifiedRevision') == revision, 'LIFECYCLE_VERIFICATION_MISMATCH')
    return state


def continuation(config, revision, operation_id, *, root=Path('/'), owner_uid=0, owner_gid=0, admission_probe=None):
    """Read-only exact pool reinstall continuation, including a failed final resume.

    The original journal and namespace admission UUID, config and target are
    mandatory. This does not retire runtime, rewrite records or reopen admission.
    """
    require('generalRunnerPool' in config['consumer'], 'POOL_CONTINUATION_ONLY')
    require(re.fullmatch('[0-9a-f]{40}', revision or ''), 'TARGET_INVALID')
    root = Path(root)
    paths = namespace_paths(config, root)
    for key in ['install', 'config', 'state']:
        protected(paths[key], root, owner_uid, directory=True)
    require(not present(paths['journal'].with_name(paths['journal'].name + '.next')), 'RECOVERY_JOURNAL_INTERRUPTED')
    completed = not present(paths['journal'])
    if completed:
        pattern = '.' + paths['install'].name + '-retired-*-'+ revision
        candidates = [path / 'decommission.json' for path in paths['install'].parent.glob(pattern)
                      if present(path / 'decommission.json')]
        matches = []
        for candidate in candidates:
            raw = _recovery_bytes(candidate, root, owner_uid, owner_gid, private=True)
            value = _recovery_json(raw)
            if value.get('lifecycleOperation') == operation_id:
                matches.append((candidate, raw, value))
        require(len(matches) == 1, 'CONTINUATION_JOURNAL_MISSING_OR_AMBIGUOUS')
        journal_path, journal_raw, journal = matches[0]
    else:
        journal_path = paths['journal']
        journal_raw = _recovery_bytes(journal_path, root, owner_uid, owner_gid, private=True)
        journal = _recovery_json(journal_raw)
    expected_keys = {'schemaVersion', 'stage', 'sourceRevision', 'targetRevision', 'previousEnvironmentComparison',
                     'configurationSha256', 'archive', 'runners', 'activationMarkers', 'units', 'lifecycleOperation'}
    require(journal.keys() == expected_keys and journal.get('schemaVersion') == 1
            and journal.get('stage') == ('COMPLETE' if completed else 'DECOMMISSIONED')
            and journal.get('targetRevision') == revision and journal.get('lifecycleOperation') == operation_id
            and re.fullmatch('[0-9a-f]{40}', journal.get('sourceRevision', ''))
            and journal['sourceRevision'] != revision
            and journal.get('configurationSha256') == hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest(),
            'CONTINUATION_BINDING_CHANGED')
    archive = paths['install'].parent / ('.' + paths['install'].name + '-retired-' + journal['sourceRevision'] + '-' + revision)
    require(journal['archive'] == '/' + str(archive.relative_to(root))
            and (not completed or journal_path == archive / 'decommission.json'), 'ARCHIVE_BINDING_CHANGED')
    protected(archive, root, owner_uid, directory=True)
    source_release = archive / 'runtime/releases' / journal['sourceRevision']
    _recovery_identity(source_release, journal['sourceRevision'], root, owner_uid, owner_gid)
    source_current = archive / 'runtime/current'
    require(source_current.is_symlink() and source_current.lstat().st_uid == owner_uid
            and os.readlink(source_current) in [str(paths['install'] / 'releases' / journal['sourceRevision']),
                                               'releases/' + journal['sourceRevision']], 'ARCHIVE_BINDING_CHANGED')
    require(set(journal['runners']) <= {name for name, _, _ in runner_specs(config)}
            and all(managed_unit(config, name) for name in journal['units']), 'CONTINUATION_BINDING_CHANGED')
    actual_consumer = _recovery_json(_recovery_bytes(paths['config'] / 'consumer.json', root, owner_uid, owner_gid))
    wanted_consumer = json.loads(json.dumps(config['consumer']))
    for consumer in [actual_consumer, wanted_consumer]:
        if 'defaultProfile' in consumer:
            consumer['defaultProfile'].setdefault('effort', 'xhigh')
    require(actual_consumer == wanted_consumer, 'RECOVERY_CONFIGURATION_CHANGED')
    allowed = []
    if not completed:
        allowed.append('clean-reinstall-recovery-present;inspect-before-retry')
    if present(paths['operation']):
        operation = _recovery_json(_recovery_bytes(paths['operation'], root, owner_uid, owner_gid, private=True))
        require(not completed and operation == {'schemaVersion': '1', 'state': 'RECOVERY_REQUIRED',
                'phase': 'apply', 'target_head': revision}, 'RECOVERY_OPERATION_MISMATCH')
        allowed.append('production-operation-recovery-present;inspect-before-retry')
    runtime_layout(paths['install'], root, owner_uid, config)
    current = paths['install'] / 'current'
    if present(current):
        require(current.is_symlink() and current.lstat().st_uid == owner_uid
                and current.resolve(strict=True) == paths['install'] / 'releases' / revision, 'FINAL_IDENTITY_UNPROVEN')
        _recovery_identity(current.resolve(strict=True), revision, root, owner_uid, owner_gid)
    else:
        require(not completed, 'FINAL_IDENTITY_UNPROVEN')
        releases = paths['install'] / 'releases'
        if present(releases):
            protected(releases, root, owner_uid, directory=True)
            require(all(path.name == revision for path in releases.iterdir()), 'UNRELATED_RUNTIME_PRESENT')
        allowed.append('installed-identity-invalid')
    # Admission's receipt classifier and live process containment are separate
    # proofs. An unchanged managed Reviewer may remain live during idempotent
    # apply, but a surviving target model/helper cannot be inferred away from
    # terminal records. Other namespaces and shared pool listeners are outside
    # this namespace's retirement authority.
    _recovery_processes(config, paths, root, idle_cgroups={'/system.slice/' + unit_names(config)[2]})
    pool_admission_status(config, source_release, revision, operation_id, {'applying', 'recovery-required', 'verified'},
                          root=root, owner_uid=owner_uid, probe=admission_probe)
    require(_recovery_bytes(journal_path, root, owner_uid, owner_gid, private=True) == journal_raw, 'RECOVERY_EVIDENCE_CHANGED')
    return {'state': 'CONTINUATION_READY', 'sourceRevision': journal['sourceRevision'], 'targetRevision': revision,
            'lifecycleOperation': operation_id, 'completed': completed,
            'journalSha256': '' if completed else hashlib.sha256(journal_raw).hexdigest(),
            'allowedInventoryBlockers': allowed}


def continuation_inventory(report, proof):
    """Filter only the exact root-validated retained records, never foreign errors."""
    require(isinstance(proof, dict) and proof.get('state') == 'CONTINUATION_READY', 'CONTINUATION_PROOF_REQUIRED')
    allowed = set(proof['allowedInventoryBlockers'])
    require(allowed <= {'clean-reinstall-recovery-present;inspect-before-retry',
                        'production-operation-recovery-present;inspect-before-retry', 'installed-identity-invalid'}, 'CONTINUATION_PROOF_INVALID')
    result = {**report, 'blockers': [code for code in report['blockers'] if code not in allowed]}
    result['status'] = 'blocked' if result['blockers'] else 'observed'
    return result


def _recovery_processes(config, paths, root, *, idle_cgroups=None):
    """Reject a namespace backend outside the governed service cgroups."""
    references = [str(path.relative_to(root)) for key, path in paths.items()
                  if key in ['install', 'config', 'state', 'operation', 'journal']]
    references = ['/' + value for value in references] + unit_names(config)
    patterns = [re.compile(r'(?:^|[= :])' + re.escape(reference) + r'(?:/|$|[ :])')
                for reference in references]
    for path in (root / 'proc').iterdir():
        if not path.name.isdecimal() or (root == Path('/') and int(path.name) == os.getpid()):
            continue
        try:
            if 'generalRunnerPool' in config['consumer']:
                groups = [line.split(':', 2)[2] for line in (path / 'cgroup').read_text().splitlines()]
                # Only the idle Production Runner chain already fully proved
                # above can refer to the target runtime before it is stopped.
                if idle_cgroups and any(group in idle_cgroups for group in groups):
                    continue
                require(not any(group == '/system.slice/' + unit or group.startswith('/system.slice/' + unit + '/')
                                for group in groups for unit in unit_names(config)), 'RECOVERY_NAMESPACE_PROCESS_PRESENT')
            raw = (path / 'cmdline').read_bytes()
            require(len(raw) <= 1048576, 'RECOVERY_PROCESS_OBSERVATION_UNAVAILABLE')
            arguments = raw.rstrip(b'\0').decode().split('\0')
            cwd = os.readlink(path / 'cwd')
            executable = os.readlink(path / 'exe')
            require(not any(pattern.search(argument) for pattern in patterns
                            for argument in [*arguments, cwd, executable]), 'RECOVERY_NAMESPACE_PROCESS_PRESENT')
        except FileNotFoundError:
            # A disappearing unrelated process is ordinary /proc churn. The
            # worker/cgroup observation independently rejects protected churn.
            continue
        except (OSError, UnicodeError):
            raise ValueError('REINSTALL_RECOVERY_PROCESS_OBSERVATION_UNAVAILABLE') from None


def _archive_recovery_bytes(path, raw):
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, 'wb') as stream:
        os.fchmod(stream.fileno(), 0o600)
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    fsync_dir(path.parent)


def recover(config, revision, *, root=Path('/'), owner_uid=0, owner_gid=0,
            runner=subprocess.run, user_ids=None, admission_probe=None):
    """Disposition a proven interrupted reinstall without applying its target.

    The caller holds the public host deployment mutex. Original evidence and
    runtime bytes remain in the existing retirement archive; no target, config,
    admission state or activation authority is rewritten. A partial archive or
    repeated invocation fails closed instead of replaying the transition.
    """
    root = Path(root)
    require(re.fullmatch('[0-9a-f]{40}', revision or ''), 'RECOVERY_TARGET_INVALID')
    paths = namespace_paths(config, root)
    for key in ['install', 'config', 'state']:
        protected(paths[key], root, owner_uid, directory=True)
    with operation_lock(paths['lock'], root, owner_uid):
        require(not present(paths['journal'].with_name(paths['journal'].name + '.next')),
                'RECOVERY_JOURNAL_INTERRUPTED')
        journal_raw = _recovery_bytes(paths['journal'], root, owner_uid, owner_gid, private=True)
        operation_raw = _recovery_bytes(paths['operation'], root, owner_uid, owner_gid, private=True)
        journal = _recovery_json(journal_raw)
        operation = _recovery_json(operation_raw)
        journal_fields = {'schemaVersion', 'stage', 'sourceRevision', 'targetRevision',
                'previousEnvironmentComparison', 'configurationSha256', 'archive', 'runners',
                'activationMarkers', 'units'}
        if 'generalRunnerPool' in config['consumer']:
            journal_fields.add('lifecycleOperation')
        require(journal.keys() == journal_fields and type(journal['schemaVersion']) is int
                and journal['schemaVersion'] == 1 and journal['stage'] == 'DECOMMISSIONED'
                and journal['targetRevision'] == revision
                and isinstance(journal['sourceRevision'], str)
                and re.fullmatch('[0-9a-f]{40}', journal['sourceRevision'])
                and journal['sourceRevision'] != revision
                and journal['previousEnvironmentComparison'] in ['equivalent', 'unavailable', 'different', 'invalid']
                and journal['configurationSha256'] == hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest(),
                'RECOVERY_BINDING_CHANGED')
        require(operation == {'schemaVersion': '1', 'state': 'RECOVERY_REQUIRED',
                              'phase': 'apply', 'target_head': revision}, 'RECOVERY_OPERATION_MISMATCH')
        require(isinstance(journal['runners'], list) and len(journal['runners']) == len(set(journal['runners']))
                and set(journal['runners']) <= {name for name, _, _ in runner_specs(config)}
                and isinstance(journal['activationMarkers'], list)
                and len(journal['activationMarkers']) == len(set(journal['activationMarkers']))
                and set(journal['activationMarkers']) <= {'reviewer-activation-authorized', 'reviewer-recovery-requires-activation'}
                and isinstance(journal['units'], dict) and all(managed_unit(config, name) for name in journal['units'])
                and all(value in ['active', 'inactive', 'failed'] for value in journal['units'].values()),
                'RECOVERY_BINDING_CHANGED')
        archive = paths['install'].parent / ('.' + paths['install'].name + '-retired-' + journal['sourceRevision'] + '-' + revision)
        require(journal['archive'] == '/' + str(archive.relative_to(root)), 'RECOVERY_ARCHIVE_BINDING_CHANGED')
        protected(archive, root, owner_uid, directory=True)
        require(archive.lstat().st_gid == owner_gid and stat.S_IMODE(archive.lstat().st_mode) == 0o700,
                'RECOVERY_ARCHIVE_UNSAFE')
        journal_archive, operation_archive = archive / 'recovery-journal.json', archive / 'failed-apply.json'
        require(not any(present(path) for path in [journal_archive, operation_archive, archive / 'decommission.json']),
                'RECOVERY_ARCHIVE_RECORD_EXISTS')
        for marker in ['reviewer-activation-authorized', 'reviewer-recovery-requires-activation']:
            require(not present(paths['config'] / marker), 'RECOVERY_ACTIVATION_MARKER_PRESENT')
            require(present(archive / marker) == (marker in journal['activationMarkers']),
                    'RECOVERY_ARCHIVE_BINDING_CHANGED')
            if marker in journal['activationMarkers']:
                _recovery_bytes(archive / marker, root, owner_uid, owner_gid, private=True)
        old_runtime = archive / 'runtime'
        runtime_layout(old_runtime, root, owner_uid, config)
        old_current = old_runtime / 'current'
        require(old_current.is_symlink() and old_current.lstat().st_uid == owner_uid
                and os.readlink(old_current) in [str(paths['install'] / 'releases' / journal['sourceRevision']),
                                                'releases/' + journal['sourceRevision']],
                'RECOVERY_ARCHIVE_IDENTITY_UNPROVEN')
        _recovery_identity(old_runtime / 'releases' / journal['sourceRevision'], journal['sourceRevision'],
                           root, owner_uid, owner_gid)
        runtime_layout(paths['install'], root, owner_uid, config)
        current = paths['install'] / 'current'
        require(current.is_symlink() and current.lstat().st_uid == owner_uid
                and current.resolve(strict=True) == paths['install'] / 'releases' / revision,
                'RECOVERY_RUNTIME_IDENTITY_UNPROVEN')
        release = paths['install'] / 'releases' / revision
        manifest = _recovery_identity(release, revision, root, owner_uid, owner_gid)
        require(all(manifest.get(key) == revision for key in ['commit', 'installedRevision', 'resolvedRevision']),
                'RECOVERY_RUNTIME_IDENTITY_UNPROVEN')
        snapshot_raw = _recovery_bytes(release / 'deployment-config.json', root, owner_uid, owner_gid, private=True)
        require(manifest.get('deploymentConfigSha256') == hashlib.sha256(snapshot_raw).hexdigest()
                and _recovery_json(snapshot_raw) == config, 'RECOVERY_CONFIGURATION_CHANGED')
        consumer = _recovery_json(_recovery_bytes(paths['config'] / 'consumer.json', root, owner_uid, owner_gid))
        expected_consumer = json.loads(json.dumps(config['consumer']))
        for value in [consumer, expected_consumer]:
            value['defaultProfile'].setdefault('effort', 'xhigh')
        require(consumer == expected_consumer, 'RECOVERY_CONFIGURATION_CHANGED')
        retained_paths_outside_runtime(config, paths['install'])
        for name, identity, _ in runner_specs(config):
            path = paths['install'] / name
            require(present(path) == (name in journal['runners']) and not present(old_runtime / name),
                    'RECOVERY_RUNNER_BINDING_CHANGED')
            if name in journal['runners']:
                value = user_ids[identity] if user_ids is not None else pwd.getpwnam(identity).pw_uid
                uid = value[0] if isinstance(value, tuple) else value
                info = path.lstat()
                require(stat.S_ISDIR(info.st_mode) and info.st_uid == uid and not info.st_mode & 0o022,
                        'RECOVERY_RUNNER_BINDING_CHANGED')
        def admission_contained():
            if admission_probe is not None:
                status = admission_probe()
            else:
                protected(paths['install'] / 'relay-admission', root, owner_uid)
                result = runner([str(paths['install'] / 'relay-admission'), 'status'], capture_output=True, text=True)
                checked_result(result, 'RECOVERY_ADMISSION_UNAVAILABLE')
                status = _recovery_json(result.stdout)
            require(isinstance(status, dict) and status.get('phase') in ['open', 'quiesced', 'drained', 'recovery-required']
                    and status.get('active') == [] and status.get('unknown') == [], 'ADMISSION_NOT_CONTAINED')
            if 'generalRunnerPool' in config['consumer']:
                require(status.get('phase') != 'open' and status.get('operationId') == journal['lifecycleOperation']
                        and status.get('target') == revision, 'LIFECYCLE_OPERATION_MISMATCH')
        warnings = set()
        units = inspect_units(config, paths, root, owner_uid, runner, warnings=warnings)
        require(set(units) == set(journal['units']) and all(value in ['inactive', 'failed']
                for name, value in units.items() if not name.endswith(('.timer', '.socket'))), 'RECOVERY_SERVICES_NOT_STOPPED')
        workers_quiescent(config, root, user_ids, stopped_units=units)
        _recovery_processes(config, paths, root)
        admission_contained()
        timer = unit_names(config)[0]
        if units.get(timer) == 'active':
            checked_systemctl(runner, 'stop', timer)
        for socket in (name for name in units if name.endswith('.socket')):
            if units.get(socket) == 'active':
                checked_systemctl(runner, 'stop', socket)
        stopped = inspect_units(config, paths, root, owner_uid, runner, stopped=True, warnings=warnings)
        require(set(stopped) == set(units), 'RECOVERY_UNIT_STATE_CHANGED')
        workers_quiescent(config, root, user_ids, stopped_units=stopped)
        _recovery_processes(config, paths, root)
        admission_contained()
        require(_recovery_bytes(paths['journal'], root, owner_uid, owner_gid, private=True) == journal_raw
                and _recovery_bytes(paths['operation'], root, owner_uid, owner_gid, private=True) == operation_raw,
                'RECOVERY_EVIDENCE_CHANGED')
        # Commit both unchanged evidence files without replacing a prior
        # archive. Only durable verified copies permit retiring active names.
        _archive_recovery_bytes(journal_archive, journal_raw)
        _archive_recovery_bytes(operation_archive, operation_raw)
        require(_recovery_bytes(journal_archive, root, owner_uid, owner_gid, private=True) == journal_raw
                and _recovery_bytes(operation_archive, root, owner_uid, owner_gid, private=True) == operation_raw,
                'RECOVERY_EVIDENCE_CHANGED')
        require(_recovery_bytes(paths['journal'], root, owner_uid, owner_gid, private=True) == journal_raw
                and _recovery_bytes(paths['operation'], root, owner_uid, owner_gid, private=True) == operation_raw,
                'RECOVERY_EVIDENCE_CHANGED')
        # Retire the journal first. An interrupted pair keeps the apply record
        # as a fail-closed reservation; recovery never replays a partial archive.
        paths['journal'].unlink()
        fsync_dir(paths['journal'].parent)
        paths['operation'].unlink()
        fsync_dir(paths['operation'].parent)
    return {'state': 'DISPOSITIONED', 'sourceRevision': journal['sourceRevision'], 'targetRevision': revision,
            'archive': journal['archive'], 'journalSha256': hashlib.sha256(journal_raw).hexdigest(),
            'operationSha256': hashlib.sha256(operation_raw).hexdigest(), 'units': journal['units'],
            'activationMarkers': journal['activationMarkers'], 'runners': journal['runners']}


def validate_remote_result(result, config, revision, report, action, operation_id=None):
    require(isinstance(result, dict), 'REMOTE_RESULT_INVALID')
    namespace = config['environment']['namespace']
    if action == 'prepare':
        require(result.keys() == {'state', 'namespace', 'hardened'}
                and result['state'] == 'PREPARED' and result['namespace'] == namespace
                and type(result['hardened']) is bool, 'REMOTE_RESULT_INVALID')
    elif action == 'decommission':
        require(result.keys() == {'state', 'sourceRevision', 'targetRevision', 'recoveryPath', 'journalSha256'}
                and result['state'] == 'DECOMMISSIONED' and result['targetRevision'] == revision
                and isinstance(report, dict) and report.get('installed', {}).get('status') == 'present'
                and result['sourceRevision'] == report['installed'].get('revision')
                and isinstance(result['journalSha256'], str)
                and re.fullmatch('[0-9a-f]{64}', result['journalSha256'])
                and result['recoveryPath'] == '/var/lib/' + namespace + '-clean-reinstall.json',
                'REMOTE_RESULT_INVALID')
    elif action in ['continuation', 'continue']:
        require(result.keys() == {'state', 'sourceRevision', 'targetRevision', 'lifecycleOperation', 'completed',
                                  'journalSha256', 'allowedInventoryBlockers'}
                and result['state'] == 'CONTINUATION_READY' and result['targetRevision'] == revision
                and result['lifecycleOperation'] == operation_id
                and isinstance(operation_id, str) and re.fullmatch(r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}', operation_id)
                and type(result['completed']) is bool and re.fullmatch('[0-9a-f]{40}', result['sourceRevision'])
                and result['sourceRevision'] != revision
                and (result['journalSha256'] == '' if result['completed'] else bool(re.fullmatch('[0-9a-f]{64}', result['journalSha256'])))
                and isinstance(result['allowedInventoryBlockers'], list), 'REMOTE_RESULT_INVALID')
        continuation_inventory({'blockers': []}, result)
    elif action == 'recover':
        require(result.keys() == {'state', 'sourceRevision', 'targetRevision', 'archive', 'journalSha256',
                                  'operationSha256', 'units', 'activationMarkers', 'runners'}
                and result['state'] == 'DISPOSITIONED' and result['targetRevision'] == revision
                and isinstance(result['sourceRevision'], str) and re.fullmatch('[0-9a-f]{40}', result['sourceRevision'])
                and result['sourceRevision'] != revision
                and result['archive'] == '/opt/.' + namespace + '-retired-' + result['sourceRevision'] + '-' + revision
                and all(isinstance(result[key], str) and re.fullmatch('[0-9a-f]{64}', result[key])
                        for key in ['journalSha256', 'operationSha256'])
                and isinstance(result['units'], dict) and all(managed_unit(config, name) for name in result['units'])
                and all(value in ['active', 'inactive', 'failed'] for value in result['units'].values())
                and isinstance(result['activationMarkers'], list)
                and len(result['activationMarkers']) == len(set(result['activationMarkers']))
                and set(result['activationMarkers']) <= {'reviewer-activation-authorized', 'reviewer-recovery-requires-activation'}
                and isinstance(result['runners'], list) and len(result['runners']) == len(set(result['runners']))
                and set(result['runners']) <= {name for name, _, _ in runner_specs(config)}, 'REMOTE_RESULT_INVALID')
    else:
        require(result.keys() == {'state', 'installedRevision', 'archive'}
                and result['state'] == 'COMPLETE' and result['installedRevision'] == revision
                and isinstance(report, dict) and report.get('installed', {}).get('status') == 'present'
                and result['archive'] == '/opt/.' + namespace + '-retired-' + report['installed']['revision'] + '-' + revision,
                'REMOTE_RESULT_INVALID')
    return result


def safe_reinstall_diagnostic(value):
    """Admit bounded codes and only the helper's established actionable hints."""
    if not isinstance(value, str) or not re.fullmatch(r'REINSTALL_[A-Z0-9_]{1,96}(?:;[^;\n\r]+)?', value):
        return None
    code, separator, hint = value.partition(';')
    default = 'inspect-retained-operation-and-reinstall-evidence'
    if separator and hint not in [default, 'inspect-top-level-systemd-service-links', 'inspect-before-retry']:
        return None
    return code + ';' + (hint if separator else default)


def parse_remote_warning(line):
    prefix = 'REINSTALL_FOREIGN_UNIT_WARNING;'
    suffix = (';review-unit-provenance-and-writers;current-content-unrelated;'
              'content-and-group-membership-can-change-after-inspection')
    if not line.startswith(prefix) or not line.endswith(suffix) or len(line) > 65536:
        return None

    def unique_fields(pairs):
        fields = {}
        for key, value in pairs:
            if key in fields:
                raise ValueError('duplicate warning field')
            fields[key] = value
        return fields

    try:
        warning = json.loads(line[len(prefix):-len(suffix)], object_pairs_hook=unique_fields)
    except (ValueError, RecursionError):
        return None
    keys = {'unit', 'inspectedPath', 'uid', 'gid', 'mode', 'groupWriters', 'groupLookup'}
    if not isinstance(warning, dict) or warning.keys() != keys:
        return None

    def unit_path(value, roots, *, nested=False):
        if not isinstance(value, str) or len(value) > 4096:
            return False
        for root in roots:
            if value.startswith(root):
                name = value[len(root):]
                parts = name.split('/')
                return ((nested or len(parts) == 1)
                        and all(0 < len(part) <= 255 and part not in ['.', '..']
                                and part.isprintable() for part in parts)
                        and parts[-1].endswith(('.service', '.socket')) and parts[-1] not in ['.service', '.socket'])
        return False

    roots = ['/etc/systemd/system/', '/usr/lib/systemd/system/', '/lib/systemd/system/']
    if not unit_path(warning['unit'], roots[:1]) or not unit_path(warning['inspectedPath'], roots, nested=True):
        return None
    if any(type(warning[key]) is not int or warning[key] < 0 for key in ['uid', 'gid']):
        return None
    if not isinstance(warning['mode'], str) or not re.fullmatch('[0-7]{4}', warning['mode']):
        return None
    writers = warning['groupWriters']
    if not isinstance(writers, list) or any(type(uid) is not int or uid < 0 for uid in writers):
        return None
    if warning['groupLookup'] not in ['not-group-writable', 'listed-other-writers',
                                     'no-other-listed-account', 'group-unavailable']:
        return None
    return warning


def forward_remote_diagnostics(error, returncode):
    """Forward validated warnings without reflecting arbitrary remote stderr."""
    lines = error.splitlines()
    diagnostics = []
    for line in lines:
        warning = parse_remote_warning(line)
        if warning is not None:
            emit_foreign_unit_warning(warning)
        elif returncode != 0:
            diagnostic = safe_reinstall_diagnostic(line)
            if diagnostic is not None:
                diagnostics.append(diagnostic)
    # SSH banners and opaque/malformed lines are never reflected or treated as
    # new blockers. Failure still needs one unambiguous final helper diagnostic.
    if returncode != 0:
        diagnostic = safe_reinstall_diagnostic(lines[-1]) if lines else None
        if diagnostic is None or len(diagnostics) != 1:
            raise ValueError('REINSTALL_REMOTE_ACTION_FAILED;inspect-retained-operation-and-reinstall-evidence')
        raise ValueError(diagnostic)


def recovery_admission_program(config, *, source_base=None):
    """Use the selected controller's classifier on protected existing receipts.

    Recovery can precede installation of a compatibility correction. Reuse the
    candidate admission implementation, with dependencies from the independently
    verified retained release; no attempt records or admission state are changed.
    """
    namespace = config['environment']['namespace']
    require(re.fullmatch('[a-z][a-z0-9-]{0,30}', namespace), 'NAMESPACE')
    base = source_base or '/opt/' + namespace + '/current/reviewed-source/'
    if 'repositories' in config.get('consumer', {}):
        # Current plural installations own one aggregate lifecycle gate. Their
        # qualified installed graph resolves every repository's publication and
        # journal roots; reconstructing a selected-repository store would miss
        # another repository's unresolved attempt.
        return ('import {assertRootConsumer} from ' + json.dumps(base + 'consumer/consumer-config.mjs') + ';\n'
                + 'import {installedAdmissionControl} from ' + json.dumps(base + 'controller/src/admission-cli.mjs') + ';\n'
                + 'assertRootConsumer(process.env.RELAY_CONSUMER_CONFIG);\n'
                + 'const admission = installedAdmissionControl();\n'
                + "process.stdout.write(JSON.stringify(await admission.status()) + '\\n');\n")
    controller = Path(__file__).resolve().parents[1] / 'controller/src'
    source = (controller / 'admission-control.mjs').read_text()
    # Embed the candidate's standalone completion classifier. It uses only
    # native Node imports, so retained releases need no new role modules or exports.
    completion = base64.b64encode((controller / 'execution-completion.mjs').read_bytes()).decode('ascii')
    for relative, absolute in [('../../consumer/consumer-config.mjs', base + 'consumer/consumer-config.mjs'),
                               ('../../consumer/consumer.mjs', base + 'consumer/consumer.mjs'),
                               ('./execution-contract.mjs', base + 'controller/src/execution-contract.mjs'),
                               ('./execution-completion.mjs', 'data:text/javascript;base64,' + completion),
                               ('../../contracts/src/github-authority.mjs', base + 'contracts/src/github-authority.mjs'),
                               ('./predispatch-recovery.mjs', base + 'controller/src/predispatch-recovery.mjs'),
                               ('./execution-effects.mjs', base + 'controller/src/execution-effects.mjs')]:
        require(source.count("'" + relative + "'") == 1, 'RECOVERY_ADMISSION_SOURCE_INVALID')
        source = source.replace("'" + relative + "'", json.dumps(absolute))
    # This branch is strictly singleton recovery. The retained CONSUMER is its
    # complete original installation view; do not require newer metadata/helper
    # exports from an older accepted release or substitute candidate config.
    consumer_import = 'import { CONSUMER, INSTALLATION_CONSUMER } from '
    require(source.count(consumer_import) == 1, 'RECOVERY_ADMISSION_SOURCE_INVALID')
    source = source.replace(consumer_import,
        'import { CONSUMER, CONSUMER_DIGEST, CONSUMER as INSTALLATION_CONSUMER } from ')
    config_import = 'import { parseConsumerJson, configuredRepositories } from '
    require(source.count(config_import) == 1
            and source.count('configuredRepositories(installation)') == 1,
            'RECOVERY_ADMISSION_SOURCE_INVALID')
    source = source.replace(config_import, 'import { parseConsumerJson } from ')
    source = source.replace('configuredRepositories(installation)', '[installation.repository]')
    source += 'import { assertRootConsumer } from ' + json.dumps(base + 'consumer/consumer-config.mjs') + ';\n'
    source += 'import { createAttemptStore } from ' + json.dumps(base + 'controller/src/attempt-store.mjs') + ';\n'
    source += "assertRootConsumer(process.env.RELAY_CONSUMER_CONFIG);\n"
    source += "const store = createAttemptStore(CONSUMER.paths.claimRoot + '/publication-v2');\n"
    source += "const journal = {async get(runId) {const record = await store.get(runId); if (!record?.envelope) return null; const id = record.envelope.executionSlot ?? 'primary'; const slot = CONSUMER.executionSlots?.find(slot => slot.id === id); if ((CONSUMER.executionSlots && !slot) || (!CONSUMER.executionSlots && id !== 'primary')) fail('EXECUTION_SLOT_INVALID'); return createAttemptStore(slot?.paths.attemptRoot ?? CONSUMER.paths.attemptRoot).get(runId);}};\n"
    source += "const admission = createAdmissionControl({root: CONSUMER.paths.claimRoot, consumerDigest: CONSUMER_DIGEST, store, journal});\n"
    source += 'const {existsSync} = await import("node:fs");\n'
    source += 'if (existsSync(join(dirname(process.env.RELAY_CONSUMER_CONFIG), "serial-pool-compat-v1.json"))) {\n'
    source += '  const {installedAdmissionControl} = await import(' + json.dumps(base + 'controller/src/admission-cli.mjs') + ');\n'
    source += '  Object.assign(admission, installedAdmissionControl());\n}\n'
    source += "process.stdout.write(JSON.stringify(await admission.status()) + '\\n');\n"
    return source


def remote_action(target, key, config, revision, report=None, *, action='decommission', guard=None,
                  operation_id=None, git_desired=False):
    """Transport config references only; helper never receives token material."""
    require(type(git_desired) is bool, 'GIT_DESIRED_INVALID')
    require(action in ['prepare', 'decommission', 'complete', 'recover', 'continuation', 'continue'], 'ACTION_INVALID')
    source = Path(__file__).read_text()
    inventory_source = Path(__file__).with_name('inventory.py').read_text()
    from lifecycle import failure_reporting_source
    program = failure_reporting_source() + source + '\nimport sys\ntry:\n'
    program += '    value = __relay_payload\n'
    if 'generalRunnerPool' in config.get('consumer', {}):
        adapter = recovery_admission_program(config, source_base='__REINSTALL_SOURCE_BASE__/')
        adapter = adapter.rsplit("process.stdout.write(JSON.stringify(await admission.status())", 1)[0]
        program += '    def pool_admission_probe(release, method, options):\n'
        program += '        require(method in ["status", "phase", "recoveryTarget", "resume"], "LIFECYCLE_ARGUMENTS_INVALID")\n'
        program += '        base = "/" + str(release.relative_to(Path("/"))) + "/reviewed-source/"\n'
        program += '        source = ' + repr(adapter) + '.replace("__REINSTALL_SOURCE_BASE__/", base)\n'
        program += '        source += "process.stdout.write(JSON.stringify(await admission[" + json.dumps(method) + "](" + json.dumps(options) + ")));"\n'
        program += '        config_path = "/etc/" + value["config"]["environment"]["namespace"] + "/consumer.json"\n'
        program += '        lock_path = value["config"]["consumer"]["paths"]["claimRoot"] + "/publication-v2.lock"\n'
        program += '        result = subprocess.run(["/usr/bin/flock", "-w", "180", lock_path, "/usr/bin/node", "--input-type=module", "-e", source], capture_output=True, text=True, env={"RELAY_CONSUMER_CONFIG": config_path, "RELAY_REPOSITORY": value["config"]["environment"].get("repository", value["config"]["consumer"].get("repository")), "PATH": "/usr/bin:/bin", "LANG": "C", "LC_ALL": "C"})\n'
        program += '        checked_result(result, "LIFECYCLE_ADMISSION_UNAVAILABLE")\n'
        program += '        return _recovery_json(result.stdout)\n'
        pool_arguments = ', operation_id=value["operation_id"], admission_probe=pool_admission_probe'
    else:
        pool_arguments = ''
    if action == 'prepare':
        program += '    paths = namespace_paths(value["config"], Path("/"))\n'
        program += '    if value["git_desired"] and present(paths["install"] / "current"):\n'
        program += '        prove_git_resource_boundary(value["config"])\n'
        program += '    result = {"state": "PREPARED", "namespace": value["config"]["environment"]["namespace"], "hardened": harden_operation_directory(value["config"])}\n'
    elif action == 'decommission':
        program += '    probe = {"__name__": "relay_inventory"}\n'
        program += '    exec(' + repr(inventory_source) + ', probe)\n'
        desired_argument = ', git_desired=True' if git_desired else ''
        program += '    current_report = probe["inspect"](value["config"]' + desired_argument + ')\n'
        program += '    result = decommission(value["config"], value["revision"], current_report' + desired_argument + pool_arguments + ')\n'
    elif action in ['continuation', 'continue']:
        require('generalRunnerPool' in config['consumer'], 'POOL_CONTINUATION_ONLY')
        program += '    result = continuation(value["config"], value["revision"], value["operation_id"], admission_probe=pool_admission_probe)\n'
        if action == 'continue':
            program += '    ns = value["config"]["environment"]["namespace"]\n'
            program += '    release = Path("/opt") / ("." + ns + "-retired-" + result["sourceRevision"] + "-" + value["revision"]) / "runtime/releases" / result["sourceRevision"]\n'
            program += '    operation = value["operation_id"]\n'
            program += '    pool_admission_probe(release, "phase", {"operationId": operation, "phase": "recovery-required"})\n'
            program += '    pool_admission_probe(release, "recoveryTarget", {"operationId": operation, "target": value["revision"]})\n'
            program += '    pool_admission_probe(release, "phase", {"operationId": operation, "phase": "applying"})\n'
    elif action == 'recover':
        admission_source = recovery_admission_program(config)
        program += '    def candidate_admission_probe():\n'
        program += '        config_path = "/etc/" + value["config"]["environment"]["namespace"] + "/consumer.json"\n'
        program += '        lock_path = value["config"]["consumer"]["paths"]["claimRoot"] + "/publication-v2.lock"\n'
        program += '        result = subprocess.run(["/usr/bin/flock", "-w", "180", lock_path, "/usr/bin/node", "--input-type=module", "-e", ' + repr(admission_source) + '], capture_output=True, text=True, env={"RELAY_CONSUMER_CONFIG": config_path, "RELAY_REPOSITORY": value["config"]["environment"].get("repository", value["config"]["consumer"].get("repository")), "PATH": "/usr/bin:/bin", "LANG": "C", "LC_ALL": "C"})\n'
        program += '        checked_result(result, "RECOVERY_ADMISSION_UNAVAILABLE")\n'
        program += '        return _recovery_json(result.stdout)\n'
        program += '    result = recover(value["config"], value["revision"], admission_probe=candidate_admission_probe)\n'
    else:
        program += '    result = complete(value["config"], value["revision"]' + pool_arguments + ')\n'
    program += '    print(json.dumps(result, sort_keys=True))\n'
    program += ('except (ValueError, OSError, KeyError, TypeError, AttributeError) as error:\n'
                '    report_failure(error,"clean-reinstall")\n'
                '    diagnostic = safe_reinstall_diagnostic(str(error)) or safe_reinstall_diagnostic("REINSTALL_BLOCKED")\n'
                '    print(diagnostic, file=sys.stderr)\n'
                '    raise SystemExit(1)\n')
    from ansible_transport import TargetProcess
    # Source plus retained admission code can exceed Linux's per-argument
    # MAX_ARG_STRLEN. Keep argv fixed and carry selected source through the same
    # private bounded stdin transport as its input, without a persistent file.
    bootstrap = ('import json,sys\nraw=sys.stdin.buffer.read(524289)\n'
        'if len(raw)>524288: raise SystemExit(1)\n'
        'payload=json.loads(raw);source=payload.pop("__relay_source")\n'
        'if not isinstance(source,str) or len(source.encode())>393216: raise SystemExit(1)\n'
        'exec(compile(source,"<relay-selected-retirement>","exec"),'
        '{"__name__":"relay_target_retirement","__relay_payload":payload})\n')
    process = TargetProcess(target, key, ['/usr/bin/python3', '-I', '-c', bootstrap])
    payload = json.dumps({'config': config, 'revision': revision, 'report': report,
                          'operation_id': operation_id, 'git_desired': git_desired,
                          '__relay_source': program})
    try:
        while True:
            if guard is not None and guard.poll() is not None:
                raise ValueError('REINSTALL_HOST_LOCK_LOST;inspect-before-retry')
            try:
                output, error = process.communicate(input=payload, timeout=1)
                break
            except subprocess.TimeoutExpired:
                payload = None
        forward_remote_diagnostics(error, process.returncode)
        require(guard is None or guard.poll() is None, 'HOST_LOCK_LOST;inspect-before-retry')
        return validate_remote_result(json.loads(output), config, revision, report, action, operation_id)
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
