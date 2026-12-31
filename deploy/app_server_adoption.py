"""Native systemd/process evidence for the dedicated App Server during Apply.

The launch fingerprint is a systemd Environment drop-in, not an update receipt.
No journal, version selection or admission policy is created here. Existing
deployment operation lock and record own activation and its recovery.
"""
import fcntl
import hashlib
import grp
import json
import os
from pathlib import Path
import pwd
import re
import stat
import subprocess
import sys
import time

TOKEN = 'RELAY_APP_SERVER_INPUTS'
DROPIN = '50-relay-loaded-inputs.conf'
FIELDS = 'LoadState,ActiveState,SubState,MainPID,ExecMainStartTimestampMonotonic,NeedDaemonReload,User,Group,SupplementaryGroups,FragmentPath,DropInPaths'


def require(value, reason='APP_SERVER_LOADED_INPUTS_UNPROVEN'):
    if not value:
        raise ValueError(reason)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()


def digest(value):
    return hashlib.sha256(value).hexdigest()


def file_identity(info):
    return (info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid, info.st_nlink,
            info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def protected(path):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as stream:
        info = os.fstat(stream.fileno())
        require(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and not info.st_mode & 0o022)
        content = stream.read()
        require(file_identity(os.fstat(stream.fileno())) == file_identity(info))
        return content


def optional(path):
    return digest(protected(path)) if os.path.lexists(path) else None


def unit_path(payload, unit):
    require(isinstance(unit, str) and re.fullmatch(r'[A-Za-z0-9_.@-]+\.(?:service|socket)', unit))
    return Path(payload.get('unitRoot', '/etc/systemd/system')) / unit


def launch_unit(payload, key):
    unit = payload[key]
    path = unit_path(payload, unit)
    result = systemctl('show', unit, '--property=FragmentPath,DropInPaths')
    state = dict(line.split('=', 1) for line in result.stdout.decode().splitlines())
    require(state.get('FragmentPath') == str(path))
    paths = [str(path), *state.get('DropInPaths', '').split()]
    return {name: digest(protected(name)) for name in paths if Path(name).name != DROPIN}


def fingerprint(payload):
    """Use the shared installer's immutable release and native unit selection."""
    binary = Path(payload['binary']).resolve(strict=True)
    runtime = binary.stat()
    require(stat.S_ISREG(runtime.st_mode))
    aliases = Path(payload['alternatives'])
    selections = {name: os.readlink(aliases / name) for name in ['cc', 'c++', 'awk']
                  if os.path.lexists(aliases / name)}
    identity = {key: payload[key] for key in ['user', 'home', 'codexHome', 'nativeSocket']}
    inputs = {'binary': str(binary), 'runtime': (runtime.st_dev, runtime.st_ino, runtime.st_size, runtime.st_mtime_ns),
              'unit': launch_unit(payload, 'unit'),
              'requirements': digest(protected(payload['requirements'])),
              'managedConfig': optional('/etc/codex/managed_config.toml'),
              'alternatives': selections, 'identity': identity}
    control = {'unit': launch_unit(payload, 'proxyUnit'), 'identity': identity}
    return {'inputs': digest(canonical(inputs)), 'controlInputs': digest(canonical(control))}


def systemctl(*arguments, check=True):
    return subprocess.run(['/bin/systemctl', *arguments], capture_output=True, check=check,
                          timeout=60, env={**os.environ, 'LC_ALL': 'C'})


def service(payload, key):
    unit = payload[key]
    unit_path(payload, unit)
    result = systemctl('show', unit, '--property=' + FIELDS)
    values = dict(line.split('=', 1) for line in result.stdout.decode().splitlines())
    require(values.get('LoadState') == 'loaded' and values.get('NeedDaemonReload') == 'no')
    require(values.get('FragmentPath') == str(unit_path(payload, unit)))
    return values


def active(state, socket=False):
    return (state.get('ActiveState') == 'active' and
            state.get('SubState') in (['listening', 'running'] if socket else ['running']))


def start_ticks(pid):
    return Path('/proc', str(pid), 'stat').read_text().rsplit(') ', 1)[1].split()[19]


def environment(pid):
    pairs = [part.split(b'=', 1) for part in Path('/proc', str(pid), 'environ').read_bytes().split(b'\0') if part]
    require(all(len(pair) == 2 for pair in pairs) and len({pair[0] for pair in pairs}) == len(pairs))
    return {key.decode(): value.decode() for key, value in pairs}


def process(payload, state, inputs, proxy=False):
    require(active(state) and re.fullmatch('[1-9][0-9]*', state.get('MainPID', '')) is not None)
    pid = int(state['MainPID'])
    root = Path('/proc', str(pid))
    account = pwd.getpwnam(payload['user'])
    uid = account.pw_uid
    require(uid != 0 and state['User'] == payload['user'] and root.stat().st_uid == uid)
    primary = grp.getgrnam(state['Group']).gr_gid if state['Group'] else account.pw_gid
    groups = set(os.getgrouplist(payload['user'], primary))
    groups.update(grp.getgrnam(name).gr_gid for name in state['SupplementaryGroups'].split())
    status = dict(line.split(':', 1) for line in root.joinpath('status').read_text().splitlines())
    require(set(map(int, status['Uid'].split())) == {uid}
            and set(map(int, status['Gid'].split())) == {primary}
            and set(map(int, status['Groups'].split())) == groups)
    ticks = start_ticks(pid)
    env = environment(pid)
    require(env.get(TOKEN) == inputs)
    if proxy:
        expected_binary = Path('/lib/systemd/systemd-socket-proxyd').resolve(strict=True)
        expected_command = ['/lib/systemd/systemd-socket-proxyd', payload['nativeSocket']]
    else:
        expected_binary = Path(payload['binary']).resolve(strict=True)
        expected_command = [payload['binary'], 'app-server', '--listen', 'unix://', '--remote-control',
                            '--config', 'default_permissions=:danger-full-access']
        require(env.get('HOME') == payload['home'] and env.get('CODEX_HOME') == payload['codexHome'])
    loaded = root / 'exe'
    expected_info, loaded_info = expected_binary.stat(), loaded.stat()
    require((loaded_info.st_dev, loaded_info.st_ino) == (expected_info.st_dev, expected_info.st_ino))
    require(root.joinpath('cmdline').read_bytes().split(b'\0') ==
            [*map(str.encode, expected_command), b''])
    # Native systemd selects the effective drop-ins. The process token binds
    # their selected bytes at launch, including additions and removals.
    dropins = {name: digest(protected(name)) for name in state.get('DropInPaths', '').split()}
    require(str(unit_path(payload, payload['proxyUnit'] if proxy else payload['unit'])) + '.d/' + DROPIN in dropins)
    require(start_ticks(pid) == ticks)
    return {'pid': pid, 'startTicks': ticks, 'inputs': inputs, 'dropins': dropins}


def native_socket(payload, pid):
    alias = Path('/proc', str(pid), 'root') / payload['nativeSocket'].lstrip('/')
    target = os.readlink(alias)
    require(target.startswith('/tmp/') and '..' not in Path(target).parts)
    native = Path('/proc', str(pid), 'root') / target.lstrip('/')
    info = native.stat()
    require(stat.S_ISSOCK(info.st_mode) and info.st_uid == pwd.getpwnam(payload['user']).pw_uid)
    # The listening socket must belong to this exact native process, rather
    # than another daemon with a compatible handshake and similar HOME.
    inodes = set()
    for fd in Path('/proc', str(pid), 'fd').iterdir():
        try:
            link = os.readlink(fd)
        except FileNotFoundError:
            continue
        match = re.fullmatch(r'socket:\[([0-9]+)\]', link)
        if match:
            inodes.add(match[1])
    rows = Path('/proc', str(pid), 'net/unix').read_text().splitlines()[1:]
    require(any(len(columns := row.split()) == 8 and columns[6] in inodes and columns[7] == target
                and columns[3] == '00010000' for row in rows))
    return {'path': target, 'device': info.st_dev, 'inode': info.st_ino}


# Only the probe's closed diagnostic vocabulary may cross into Ansible.
PROBE_DIAGNOSTIC = (
    r'APP_SERVER_(?:PROBE_CONNECTIVITY_UNVERIFIED|IDENTITY_UNPROVEN|HOME_MISMATCH|CONFIG_UNPROVEN|'
    r'PROFILE_MISMATCH;expected=:danger-full-access;observed=(?:relay-developer|:danger-full-access|unknown)'
    r'(?:;alsoEnabled=relay-developer)?)'
)


class ProbeFailure(ValueError):
    pass


PROBE = r'''
import { realpath, stat } from 'node:fs/promises';
import { pathToFileURL } from 'node:url';
import { createHash } from 'node:crypto';
let text = ''; for await (const chunk of process.stdin) text += chunk;
const p = JSON.parse(text);
const { connectAppServer, MANAGED_PERMISSION_PROFILE, PREDECESSOR_PERMISSION_PROFILE,
  verifyManagedTarget, selectAppServerPermissionProfile, appServerCommandPermissions } = await import(pathToFileURL(p.clientModule).href);
let connection;
try {
  connection = await connectAppServer(p.direct ? await realpath(p.nativeSocket) : p.controlSocket,
    { onNotification() {}, ownsRequest() { return false; } });
} catch {
  process.stderr.write('APP_SERVER_PROBE_CONNECTIVITY_UNVERIFIED\n');
  process.exit(1);
}
try {
  if (p.codexHome !== undefined && connection.codexHome !== p.codexHome) throw new Error('APP_SERVER_HOME_MISMATCH');
  const home = p.home ?? (p.discoverHome ? connection.codexHome : undefined);
  const owner = p.uid ?? (p.discoverHome ? (await stat(connection.codexHome)).uid : undefined);
  if (home === undefined || owner === undefined) throw new Error('APP_SERVER_IDENTITY_UNPROVEN');
  const privileged = p.environment === 'privileged';
  let requirements, defaultPermissions;
  if (privileged) {
    defaultPermissions = await selectAppServerPermissionProfile(connection, p);
  } else {
    requirements = await verifyManagedTarget(connection);
    const config = await connection.request('config/read', { includeLayers: false });
    defaultPermissions = config?.config?.default_permissions;
    if (defaultPermissions !== MANAGED_PERMISSION_PROFILE) {
      throw Object.assign(new Error('APP_SERVER_CONFIG_UNPROVEN'),
        { code: 'APP_SERVER_TARGET_UNQUALIFIED', observedProfile: defaultPermissions });
    }
    if (config.config.sandbox_mode != null && config.config.sandbox_mode !== 'danger-full-access')
      throw new Error('APP_SERVER_CONFIG_UNPROVEN');
  }
  const permissions = appServerCommandPermissions(defaultPermissions);
  const identity = await connection.request('command/exec', {
    cwd: home, ...permissions, timeoutMs: 5000,
    outputBytesCap: 128, command: ['/usr/bin/id', '-u']
  });
  if (identity.exitCode !== 0 || identity.stdout !== `${owner}\n` || identity.stderr !== '') {
    throw new Error('APP_SERVER_IDENTITY_UNPROVEN');
  }
  const canonical = value => Array.isArray(value) ? value.map(canonical) :
    value && typeof value === 'object' ? Object.fromEntries(Object.keys(value).sort().map(key => [key, canonical(value[key])])) : value;
  const hash = value => createHash('sha256').update(JSON.stringify(canonical(value))).digest('hex');
  process.stdout.write(JSON.stringify(privileged
    ? { codexHome: connection.codexHome, ...permissions }
    : { codexHome: connection.codexHome, requirements: hash(requirements), defaultPermissions }));
} catch (error) {
  const identityCodes = ['APP_SERVER_HOME_MISMATCH', 'APP_SERVER_IDENTITY_UNPROVEN', 'APP_SERVER_CONFIG_UNPROVEN'];
  let code = identityCodes.includes(error.message) ? error.message : 'APP_SERVER_PROBE_CONNECTIVITY_UNVERIFIED';
  if (error.code === 'APP_SERVER_TARGET_UNQUALIFIED') {
    const observed = [MANAGED_PERMISSION_PROFILE, PREDECESSOR_PERMISSION_PROFILE].includes(error.observedProfile)
      ? error.observedProfile : 'unknown';
    const conflict = error.predecessorEnabled && observed !== PREDECESSOR_PERMISSION_PROFILE
      ? ';alsoEnabled=' + PREDECESSOR_PERMISSION_PROFILE : '';
    code = `APP_SERVER_PROFILE_MISMATCH;expected=${MANAGED_PERMISSION_PROFILE};observed=${observed}${conflict}`;
  }
  process.stderr.write(code + '\n');
  process.exitCode = 1;
} finally { connection.close(); }
'''


def probe(payload, pid, direct):
    command = [payload.get('node', '/usr/bin/node'), '--input-type=module', '--eval', PROBE]
    if direct:
        command = ['/usr/bin/nsenter', '--target', str(pid), '--mount', '--', *command]
    result = subprocess.run(command, input=canonical({**payload, 'environment': 'standard',
                            'direct': direct, 'uid': pwd.getpwnam(payload['user']).pw_uid}),
                            capture_output=True,
                            timeout=max(0.01, min(20, payload.get('_probeDeadline', time.monotonic() + 20) - time.monotonic())))
    if result.returncode:
        reason = result.stderr.decode(errors='replace').strip()
        raise ProbeFailure(reason if re.fullmatch(PROBE_DIAGNOSTIC, reason) else 'APP_SERVER_PROBE_CONNECTIVITY_UNVERIFIED')
    require(len(result.stdout) <= 8192)
    return json.loads(result.stdout)


def socket_loaded(payload, state):
    if not active(state, socket=True):
        return False
    try:
        endpoint = Path(payload['controlSocket']).lstat()
        selected = systemctl('show', payload['socketUnit'], '--property=Listen,Triggers,SocketMode,SocketUser,SocketGroup')
        properties = dict(line.split('=', 1) for line in selected.stdout.decode().splitlines())
        require(properties['Listen'] == payload['controlSocket'] + ' (Stream)'
                and properties['Triggers'] == payload['proxyUnit'])
        require(properties['SocketUser'] in ['root', '0'])
        group = properties['SocketGroup']
        gid = int(group) if group.isdecimal() else grp.getgrnam(group).gr_gid
        return (stat.S_ISSOCK(endpoint.st_mode) and endpoint.st_uid == 0
                and endpoint.st_gid == gid and stat.S_IMODE(endpoint.st_mode) == int(properties['SocketMode'], 8))
    except (OSError, ValueError, KeyError):
        return False


def native_bind_inputs(payload, pid):
    """Use systemd's selected binds, including optional and remapped paths."""
    def read(arguments):
        result = subprocess.run(['/bin/busctl', '--system', '--json=short', '--timeout=5s', *arguments],
                                capture_output=True, check=True, timeout=8)
        return json.loads(result.stdout)
    location = read(['call', 'org.freedesktop.systemd1', '/org/freedesktop/systemd1',
                     'org.freedesktop.systemd1.Manager', 'GetUnit', 's', payload['unit']])
    require(isinstance(location, dict) and location.get('type') == 'o' and len(location.get('data', [])) == 1)
    path = location['data'][0]
    require(isinstance(path, str) and path.startswith('/org/freedesktop/systemd1/unit/'))
    definition = read(['get-property', 'org.freedesktop.systemd1', path,
                       'org.freedesktop.systemd1.Service', 'BindReadOnlyPaths'])
    require(isinstance(definition, dict) and definition.get('type') == 'a(ssbt)' and isinstance(definition.get('data'), list))
    observed = {}
    for binding in definition['data']:
        require(isinstance(binding, list) and len(binding) == 4)
        source, destination, optional_path, flags = binding
        require(isinstance(source, str) and source.startswith('/')
                and isinstance(destination, str) and destination.startswith('/')
                and type(optional_path) is bool and type(flags) is int)
        visible = Path('/proc', str(pid), 'root') / destination.lstrip('/')
        if not Path(source).exists():
            require(optional_path and not visible.exists())
            observed[source + ':' + destination] = None
            continue
        selected, actual = Path(source).stat(), visible.stat()
        selected_identity = (selected.st_dev, selected.st_ino)
        require(selected.st_nlink > 0 and actual.st_nlink > 0 and
                selected_identity == (actual.st_dev, actual.st_ino))
        observed[source + ':' + destination] = list(selected_identity)
    return observed


def native_evidence(payload, inputs):
    state = service(payload, 'unit')
    native = process(payload, state, inputs['inputs'])
    pid = native['pid']
    # Bind mounts can retain the old inode after the installer replaces a file.
    # Inspect the bytes actually presented in this native mount namespace.
    root = Path('/proc', str(pid), 'root')
    require(digest((root / 'etc/codex/requirements.toml').read_bytes()) == digest(protected(payload['requirements'])))
    managed = root / 'etc/codex/managed_config.toml'
    require((digest(managed.read_bytes()) if managed.exists() else None) == optional('/etc/codex/managed_config.toml'))
    socket = native_socket(payload, pid)
    native['binds'] = native_bind_inputs(payload, pid)
    # Lifetime copies remain linked after a neighbor replaces host NSS files.
    # Own maintenance still refreshes stale bytes through the idle restart path.
    native['accounts'] = {}
    for name in ['passwd', 'group']:
        visible = root / 'etc' / name
        info = visible.stat()
        expected = Path('/etc', name).read_bytes()
        require(info.st_nlink > 0 and visible.read_bytes() == expected)
        native['accounts'][name] = digest(expected)
    require(service(payload, 'unit') == state)
    return state, native, socket


def native_loaded(payload):
    # Distinguish a failed exposed proxy from a failed native endpoint before
    # choosing a control-only rebind. A short local readiness window avoids
    # replacing an otherwise matching process during transient startup.
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        try:
            _, native, _ = native_evidence(payload, fingerprint(payload))
            probe({**payload, '_probeDeadline': deadline}, native['pid'], True)
            return True
        except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.SubprocessError):
            time.sleep(0.25)
    return False


def capture(payload):
    inputs = fingerprint(payload)
    state, native, socket = native_evidence(payload, inputs)
    pid = native['pid']
    control = None
    if payload.get('socketActive', False):
        listener = service(payload, 'socketUnit')
        require(socket_loaded(payload, listener))
        endpoint = Path(payload['controlSocket']).lstat()
        require(stat.S_ISSOCK(endpoint.st_mode) and endpoint.st_uid == 0 and not endpoint.st_mode & 0o007)
        endpoint_proof = probe(payload, pid, False)
        proxy_state = service(payload, 'proxyUnit')
        control = process(payload, proxy_state, inputs['controlInputs'], proxy=True)
        proxy_socket = native_socket_path(control['pid'], socket['path'])
        require(proxy_socket == (socket['device'], socket['inode']))
        final_listener = service(payload, 'socketUnit')
        require(active(final_listener, socket=True) and
                {key: value for key, value in final_listener.items() if key != 'SubState'} ==
                {key: value for key, value in listener.items() if key != 'SubState'})
        require(service(payload, 'proxyUnit') == proxy_state)
    else:
        require(not active(service(payload, 'socketUnit'), socket=True), 'APP_SERVER_SOCKET_INTENT_CHANGED')
        endpoint_proof = probe(payload, pid, True)
    require(service(payload, 'unit') == state and start_ticks(pid) == native['startTicks']
            and fingerprint(payload) == inputs
            and native_bind_inputs(payload, pid) == native['binds'])
    return {'native': native, 'proxy': control, 'socket': socket, 'endpoint': endpoint_proof}


def native_socket_path(pid, target):
    info = (Path('/proc', str(pid), 'root') / target.lstrip('/')).stat()
    require(stat.S_ISSOCK(info.st_mode))
    return info.st_dev, info.st_ino


def observe(payload):
    try:
        proof = capture(payload)
        if payload.get('before') is not None:
            require(proof == payload['before'])
        return {'eligible': True, 'proof': proof}
    except ProbeFailure as error:
        return {'eligible': False, 'reason': str(error)}
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.SubprocessError):
        return {'eligible': False, 'reason': 'APP_SERVER_LOADED_INPUTS_UNPROVEN'}


def maintenance_operation(payload):
    """The existing deployment record owns preserved service intent."""
    record = json.loads(protected(payload['operationRecord']))
    repairing = isinstance(record, dict) and record.get('schemaVersion') == '3'
    if repairing:
        from native_operation import validate
        try:
            validate(record)
        except ValueError:
            require(False, 'APP_SERVER_OPERATION_BINDING_UNPROVEN')
    require(isinstance(record, dict) and (repairing or record.get('schemaVersion') == '2'
                and record.get('phase') == 'apply')
            and record.get('state') == 'RECOVERY_REQUIRED'
            and record.get('operationId') == payload['operation']
            and record.get('target_head') == payload['target'], 'APP_SERVER_OPERATION_BINDING_UNPROVEN')
    previous = record.get('previousActive')
    require(isinstance(previous, dict) and all(key in previous for key in [payload['unit'], payload['socketUnit']]),
            'APP_SERVER_OPERATION_BINDING_UNPROVEN')
    require(previous[payload['unit']].get('active') is payload['wasActive']
            and previous[payload['socketUnit']].get('active') is payload['socketWasActive'],
            'APP_SERVER_OPERATION_BINDING_UNPROVEN')
    return record


IDLE_PROBE = r'''
import { realpath } from 'node:fs/promises';
import { pathToFileURL } from 'node:url';
let input = ''; for await (const chunk of process.stdin) input += chunk;
const p = JSON.parse(input);
const { connectAppServer } = await import(pathToFileURL(p.clientModule).href);
const c = await connectAppServer(await realpath(p.nativeSocket),
  { onNotification() {}, ownsRequest() { return false; } });
const busy = () => { process.stderr.write('NATIVE_MAINTENANCE_APP_SERVER_BUSY\n'); throw Error('Native work is active'); };
try {
  if (p.codexHome !== undefined && c.codexHome !== p.codexHome) throw Error();
  let cursor;
  const seen = new Set();
  do {
    const page = await c.request('thread/loaded/list', { limit: 100, ...(cursor ? { cursor } : {}) });
    if (!Array.isArray(page?.data) || !('nextCursor' in page)) throw Error();
    for (const id of page.data) {
      if (typeof id !== 'string' || !id || seen.has(id)) throw Error();
      seen.add(id);
      const { thread } = await c.request('thread/read', { threadId: id });
      if (thread?.id !== id || typeof thread.ephemeral !== 'boolean' || typeof thread.status?.type !== 'string') throw Error();
      if (thread.status.type !== 'idle') busy();
      if (thread.status.activeFlags !== undefined) {
        if (!Array.isArray(thread.status.activeFlags)) throw Error();
        if (thread.status.activeFlags.length) busy();
      }
      // The pinned App Server cannot queue submissions or persist goals for an
      // ephemeral thread. Only authoritative typed, loaded/idle thread evidence
      // permits omitting those APIs; protocol errors never establish its type.
      if (thread.ephemeral) continue;
      const queue = await c.request('thread/queue/list', { threadId: id, limit: 1 });
      if (!Array.isArray(queue?.data) || !('nextCursor' in queue)) throw Error();
      if (queue.data.length || queue.nextCursor !== null) busy();
      try {
        const { goal } = await c.request('thread/goal/get', { threadId: id });
        if (goal !== null && (!goal || typeof goal.status !== 'string')) throw Error();
        if (goal !== null && !['complete', 'paused', 'blocked', 'usageLimited', 'budgetLimited'].includes(goal.status)) busy();
      } catch (error) {
        if (error.code !== 'APP_SERVER_GOALS_DISABLED') throw error;
        let found = false, featureCursor;
        do {
          const features = await c.request('experimentalFeature/list',
            { threadId: id, limit: 100, ...(featureCursor ? { cursor: featureCursor } : {}) });
          if (!Array.isArray(features?.data) || !('nextCursor' in features)) throw Error();
          for (const feature of features.data) if (feature.name === 'goals') {
            if (found || feature.enabled !== false) throw Error();
            found = true;
          }
          if (features.nextCursor !== null && (typeof features.nextCursor !== 'string' || features.nextCursor === featureCursor)) throw Error();
          featureCursor = features.nextCursor;
        } while (featureCursor !== null);
        if (!found) throw Error();
      }
    }
    if (page.nextCursor !== null && (typeof page.nextCursor !== 'string' || page.nextCursor === cursor)) throw Error();
    cursor = page.nextCursor;
  } while (cursor !== null);
  process.stdout.write('APP_SERVER_NATIVE_IDLE\n');
} finally { c.close(); }
'''


def native_idle(payload):
    """Observe loaded Native threads, input queues and active goals."""
    state = service(payload, 'unit')
    if not active(state):
        return
    result = subprocess.run(['/usr/bin/nsenter', '--target', state['MainPID'], '--mount', '--',
                             payload.get('node', '/usr/bin/node'), '--input-type=module', '--eval', IDLE_PROBE],
                            input=canonical(payload), capture_output=True, timeout=30)
    require(result.returncode == 0 and result.stdout == b'APP_SERVER_NATIVE_IDLE\n',
            'APP_SERVER_NATIVE_WORK_OR_IDLE_UNPROVEN')


def replace_active(payload, native_matches):
    # This point-in-time check is immediately before disruption. Native users
    # must keep the dedicated instance drained throughout owner maintenance.
    native_idle(payload)
    native_attempted = False
    try:
        systemctl('stop', payload['socketUnit'], payload['proxyUnit'])
        if not native_matches:
            native_attempted = True
            systemctl('restart', payload['unit'])
        if payload['socketWasActive']:
            systemctl('start', payload['socketUnit'])
        deadline = time.monotonic() + 30
        observed = {'reason': 'APP_SERVER_ACTIVATION_UNPROVEN'}
        while time.monotonic() < deadline:
            observed = observe({**payload, 'socketActive': payload['socketWasActive'], '_probeDeadline': deadline})
            if observed['eligible']:
                return observed
            time.sleep(1)
        reason = observed.get('reason', '')
        if re.fullmatch(PROBE_DIAGNOSTIC, reason):
            raise ProbeFailure(reason)
        raise ValueError('APP_SERVER_ACTIVATION_UNPROVEN')
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.SubprocessError):
        # A failed native launch can otherwise remain in systemd auto-restart
        # and prevent the existing recovery snapshot from observing stable
        # intent. Contain only this helper's attempted activation; the original
        # deployment activity snapshot still owns subsequent recovery activity.
        try:
            systemctl('stop', payload['socketUnit'], payload['proxyUnit'],
                      *([payload['unit']] if native_attempted else []))
        except (OSError, subprocess.SubprocessError):
            raise ValueError('APP_SERVER_ACTIVATION_RECOVERY_STOP_UNPROVEN') from None
        raise


def activate(payload):
    require(type(payload['wasActive']) is bool and type(payload['socketWasActive']) is bool)
    with os.fdopen(os.open(payload['operationLock'], os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as lock:
        info = os.fstat(lock.fileno())
        require(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and not info.st_mode & 0o022 and info.st_nlink == 1)
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        operation = maintenance_operation(payload)
        restarted = False
        systemctl('daemon-reload')
        observed = observe({**payload, 'socketActive': payload['socketWasActive']}) if payload['wasActive'] else None
        if payload['wasActive'] and not observed['eligible']:
            # Native identity is assessed independently of the control proxy.
            # Control-only changes rebind the proxy/socket without restarting
            # an unchanged native process or its PrivateTmp namespace.
            native_matches = native_loaded(payload)
            require(not native_matches or payload['socketWasActive'], 'APP_SERVER_NATIVE_ENDPOINT_UNPROVEN')
            observed = replace_active(payload, native_matches)
            restarted = True
        elif not payload['wasActive']:
            # A socket may be prepared before the owner's first authentication
            # and daemon activation. Inspect it without making a connection.
            require(not active(service(payload, 'unit')), 'APP_SERVER_INACTIVE_INTENT_CHANGED')
            socket_state = service(payload, 'socketUnit')
            if payload['socketWasActive']:
                if not socket_loaded(payload, socket_state):
                    systemctl('restart', payload['socketUnit'])
                    socket_state = service(payload, 'socketUnit')
                    restarted = True
                require(socket_loaded(payload, socket_state), 'APP_SERVER_SOCKET_ACTIVATION_UNPROVEN')
            else:
                require(not active(socket_state, socket=True), 'APP_SERVER_SOCKET_INTENT_CHANGED')
        require(maintenance_operation(payload) == operation)
        current = os.lstat(payload['operationLock'])
        require((current.st_dev, current.st_ino) == (info.st_dev, info.st_ino))
        return {'restarted': restarted, **(observed or {'eligible': True, 'proof': None})}


def main():
    try:
        payload = json.load(sys.stdin)
        action = payload.get('action', 'observe')
        if action == 'fingerprint':
            result = fingerprint(payload)
        elif action == 'idle':
            native_idle(payload)
            result = {'idle': True}
        elif action == 'observe':
            result = observe(payload)
        else:
            require(action == 'activate')
            result = activate(payload)
        print(json.dumps(result, sort_keys=True))
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.SubprocessError) as error:
        message = str(error)
        print(message if re.fullmatch('APP_SERVER_[A-Z_]+|' + PROBE_DIAGNOSTIC, message) else 'APP_SERVER_ACTIVATION_FAILED', file=sys.stderr)
        raise SystemExit(1)


if __name__ == '__main__':
    main()
