"""Conservative Native Apply selection from verified releases and live readback.

This is a small role allowlist, not a second installer. Unknown inputs retain
the full installation path. Runner resources have their own administrative path;
ordinary Apply never repairs a runner while its lifecycle job is executing.
"""
import copy
import hashlib
import json
import os
from pathlib import Path
import stat

from native_operation import require


SERVICE_COMPONENTS = ['base', 'runtime', 'cli', 'broker', 'owner']
COMPONENTS = [*SERVICE_COMPONENTS, 'runner']


def source_files(source):
    result = {}
    for path in sorted(Path(source).rglob('*')):
        relative = path.relative_to(source).as_posix()
        parts = path.relative_to(source).parts
        if ('.git' in parts or '.pytest_cache' in parts or '__pycache__' in parts or 'tests' in parts or 'test' in parts
                or parts[0] in ['docs', '.github', 'vibevm', '.agents', '.codex']
                or relative == '.relay-source.json' or path.suffix in ['.md', '.pyc']):
            continue
        info = path.lstat()
        if stat.S_ISDIR(info.st_mode):
            continue
        result[relative] = (('link', os.readlink(path)) if stat.S_ISLNK(info.st_mode) else
            (bool(info.st_mode & 0o111), hashlib.sha256(path.read_bytes()).hexdigest()))
    return result


def select(original, selected):
    """Both contexts have already passed the owning complete release verifier."""
    if original is None or original['manifest'].get('runtime') != 'native':
        return {'kind': 'full', 'components': COMPONENTS, 'idleRequired': True,
                'brokerRevision': selected['revision']}
    from config import compile_inputs
    before, after = source_files(original['source']), source_files(selected['source'])
    changed = {path for path in set(before) | set(after) if before.get(path) != after.get(path)}
    components = set()
    for path in changed:
        if path.startswith('deploy/ansible/roles/relay_runtime/'):
            components.add('runtime')
        elif path.startswith('deploy/ansible/roles/relay_base/'):
            components.add('base')
        elif path.startswith('deploy/ansible/roles/relay_codex_runtime/'):
            components.add('cli')
        elif path.startswith(('deploy/native-github/', 'deploy/ansible/roles/relay_native_github/')):
            components.add('broker')
        elif path.startswith('deploy/ansible/roles/relay_runner/'):
            components.add('owner' if path.endswith(('relay-owner-lifecycle.j2', 'relay-owner-lifecycle.sudoers.j2',
                                                     '/tasks/owner-lifecycle.yml', 'relay-project-root-refresh.j2',
                                                     'relay-project-root-refresh.sudoers.j2',
                                                     '/tasks/project-root-refresh.yml'))
                           else 'runner')
        elif path in ['deploy/managed_pool.py', 'deploy/runner_self_update.py',
                      'deploy/ansible/tasks/managed-pool.yml']:
            components.add('runner')
        else:
            # A shared defaults/playbook/helper input can change General Runner
            # rendering outside the physical pool unit template.
            # Its absence from a component allowlist is no unchanged proof.
            components.update(COMPONENTS)
    old_values, new_values = compile_inputs(original['config']), compile_inputs(selected['config'])
    values = {key for key in old_values.keys() | new_values.keys()
              if old_values.get(key) != new_values.get(key)}
    # One supported bounded config owner: the Native consumer configuration is
    # read afresh by each refresh/helper request, not loaded by either App Server.
    refresh_values = {'relay_project_root_refresh_enabled', 'relay_project_root_refresh_runner'}
    if values and values <= {'relay_native_consumer', 'relay_repository_app_server_targets', *refresh_values}:
        components.add('consumer')
        if values & refresh_values:
            components.add('owner')
    elif values:
        components.update(COMPONENTS)
    old_config, new_config = copy.deepcopy(original['config']), copy.deepcopy(selected['config'])
    old_config['source'].pop('revision', None)
    new_config['source'].pop('revision', None)
    if old_config != new_config and not values:
        # Raw transport/provenance-only changes may alter no compiled value.
        # They still publish their exact snapshot and locator below.
        pass
    components = [name for name in [*COMPONENTS, 'consumer'] if name in components]
    return {'kind': ('runner-maintenance' if 'runner' in components else 'components' if changed
                     else 'configuration' if components else 'provenance'),
            'components': components, 'idleRequired': bool(set(components) & {'base', 'cli', 'broker'}),
            'brokerRevision': (selected['revision'] if 'broker' in components else
                original['manifest'].get('nativeComponentRevisions', {}).get('broker', original['revision']))}


def pool_guard(config, source):
    """Hold the existing physical pool mutex until ordinary Apply readback."""
    import fcntl
    from managed_pool import pool_contract
    contract = pool_contract(config)
    path = Path('/var/lib/codex-relay-pools') / contract['name'] / 'pool.lock'
    from native_operation import protected
    protected(path)
    descriptor = os.open(path, os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        info = os.fstat(descriptor)
        require(stat.S_IMODE(info.st_mode) == 0o600, 'ORDINARY_POOL_LOCK_UNSAFE')
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return descriptor
    except BaseException:
        os.close(descriptor)
        raise


def verify_pool(config, source, *, workflow=None, token=None, retained=None):
    """Read local resources and actual registration without withdrawing labels.

    An unrelated peer may be busy: no peer package, unit, registration or service
    is mutated on this path. All writers of these resources take pool.lock.
    """
    import managed_pool as pool
    from pool_authorization import installation_authorization
    from source_verification import require_unchanged_pool_plan
    contract = pool.pool_contract(config)
    template = (Path(source) / 'deploy/ansible/roles/relay_runner/templates/relay-managed-pool.service.j2').read_text()
    require_unchanged_pool_plan(pool.installation_plan(contract, template))
    state = pool.State(Path('/var/lib/codex-relay-pools') / contract['name']).read()
    require(state is not None and state.get('maintenance') is None
            and state['binding'] == pool.binding(contract)
            and state['desiredCapacity'] == contract['desiredCapacity'], 'ORDINARY_POOL_MAINTENANCE_REQUIRED')
    authorization = installation_authorization(config)
    github = pool.GitHub(authorization['installationToken'], contract['organization'])
    require(all(authorization[key] == contract[key] for key in ['organization', 'appId', 'installationId']),
            'ORDINARY_POOL_AUTHORIZATION_CHANGED')
    host = pool.Host(contract)
    remote = github.runners()
    group_id = github.qualify(contract, maintenance_reader={'source': str(source)})
    holders = {}
    for member in contract['members'][:contract['desiredCapacity']]:
        saved = state['members'].get(member['id'])
        require(saved is not None and saved['phase'] == 'ready', 'ORDINARY_POOL_MEMBER_NOT_READY')
        registration = host.registration(member)
        matches = [row for row in remote if row.get('id') == registration]
        require(registration == saved['runnerId'] and len(matches) == 1, 'ORDINARY_POOL_REGISTRATION_CHANGED')
        runner = matches[0]
        labels = {row['name'] for row in runner.get('labels', [])}
        require(runner.get('name') == member['name'] and runner.get('status') == 'online'
                and {contract['label'], member['label']} <= labels
                and github.in_group(group_id, registration), 'ORDINARY_POOL_REMOTE_STATE_CHANGED')
        observed = host.service(member)
        require(observed.get('ActiveState') == 'active' and observed.get('MainPID', '0') != '0',
                'ORDINARY_POOL_LISTENER_UNPROVEN')
        import pwd
        holder = {'runnerRoot': member['root'], 'runnerUid': pwd.getpwnam(contract['runnerUser']).pw_uid}
        from runner_reservation import process_identity, runner_binary, verify_process_binding
        group = '/system.slice/' + member['service']
        require(observed.get('ControlGroup') == group, 'ORDINARY_POOL_CGROUP_CHANGED')
        listeners = []
        for value in (Path('/sys/fs/cgroup' + group) / 'cgroup.procs').read_text().split():
            process = Path('/proc') / value
            try:
                executable = os.readlink(process / 'exe')
                if runner_binary(executable, holder, 'Runner.Listener'):
                    before = process_identity(process)
                    verify_process_binding(process, holder, group, member['id'])
                    require(before is not None and before == process_identity(process),
                            'ORDINARY_POOL_LISTENER_CHANGED')
                    listeners.append(value)
            except FileNotFoundError:
                continue
        require(len(listeners) == 1, 'ORDINARY_POOL_LISTENER_UNPROVEN')
        if member['id'] == 'primary' and workflow is not None:
            holders['primary'] = {'runnerId': registration, 'runnerName': member['name'],
                'runnerGroupId': group_id, 'runnerLabel': member['label'], 'service': member['service'],
                'runnerRoot': member['root'], 'runnerUid': pwd.getpwnam(contract['runnerUser']).pw_uid,
                'ownerTransport': host.owner_transport(member, os.getpid())}
    if workflow is not None:
        from runner_reservation import verify_runner_reservation
        require(verify_runner_reservation(token=token, workflow_run=workflow, holders=holders) is not None,
                'ORDINARY_PRIMARY_TRANSPORT_UNPROVEN')
    if retained is not None:
        from native_maintenance import installed, verify_ordinary_services
        context = installed('/opt/' + config['environment']['namespace'] + '/current/reviewed-source')
        verify_ordinary_services(context, retained, remote_runners=remote)
    return {'status': 'NATIVE_UNCHANGED_POOL_VERIFIED'}
