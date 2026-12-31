"""The selected installer's bounded Native cutover and historical withdrawal.

One existing deployment operation record preserves the original service intent.
Historical source is used only to inspect/quiesce/drain its own old obligations.
"""
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import hashlib

if __name__ == '__main__':
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import native_operation as operation
import native_maintenance as maintenance


ORIGINAL_CONSUMER_VIEW = r'''
import os,subprocess,sys
source,destination=sys.argv[1:3]
subprocess.run(['/usr/bin/mount','--bind',source,destination],check=True,capture_output=True)
subprocess.run(['/usr/bin/mount','-o','remount,bind,ro',destination],check=True,capture_output=True)
os.execv(sys.argv[3],sys.argv[3:])
'''


def original_consumer_view(source, canonical, argv):
    """Keep the old adapter's canonical paths in one child-private mount view."""
    return ['/usr/bin/unshare', '--mount', '--propagation', 'private', '--',
            '/usr/bin/python3', '-I', '-c', ORIGINAL_CONSUMER_VIEW, str(source), str(canonical), *argv]


def services(config, identities):
    from config import compile_inputs
    values = compile_inputs(config)
    names = [identities['productionRunner']]
    names += [member['service'] for member in values['relay_general_runner_pool']['members']]
    namespace = config['environment']['namespace']
    if config['environment'].get('appServer'):
        names += [namespace + '-app-server.service', namespace + '-app-server-control.socket']
    if config['environment'].get('ownerAppServerProxy'):
        names += [namespace + '-owner-app-server-proxy.socket']
    return sorted(set(names))


def original_context(install, record=None):
    current = install / 'current'
    if not os.path.lexists(current):
        return None
    try:
        context = maintenance.installed(current / 'reviewed-source')
    except ValueError:
        operation.require(record is not None, 'ORIGINAL_SOURCE_UNPROVEN')
        context = maintenance.installed(current / 'reviewed-source', recovery_operation=record['operationId'])
    if record and record['previousRevision'] not in ['none', context['revision']]:
        source = install / 'releases' / record['previousRevision'] / 'reviewed-source'
        # transition-policy verifies the original full tree against its frozen
        # manifest after current moves; use that same protected evidence here.
        files = maintenance.ProtectedFiles()
        config_raw = files.read(str(source.parent / 'deployment-config.json'), modes={0o600})
        manifest = json.loads(files.read(str(source.parent / 'artifact-manifest.json')))
        identity = json.loads(files.read(str(source / '.relay-source.json')))
        config = json.loads(config_raw)
        aliases = {alias: str(source / target) for alias, target in config['environment'].get('compatibilityLinks', {}).items()}
        operation.require(manifest.get('commit') == record['previousRevision']
            and manifest.get('gitTree') == identity.get('tree')
            and manifest.get('deploymentConfigSha256') == __import__('hashlib').sha256(config_raw).hexdigest()
            and maintenance.git_tree_identity(files, str(source), aliases=aliases,
                generated=maintenance.historical_generated(files, source, config, manifest)) == identity['tree'],
            'ORIGINAL_SOURCE_UNPROVEN')
        context = {'install': install, 'release': source.parent, 'source': source, 'revision': source.parent.name,
                   'config': config, 'manifest': manifest, 'configRaw': config_raw.decode()}
    if record and record['previousConfig'] is not None:
        context = {**context, 'config': json.loads(record['previousConfig']), 'configRaw': record['previousConfig']}
    return context


def legacy_call(context, *arguments):
    """Use exactly the frozen installed parser and its original consumer view."""
    operation.require(arguments and arguments[0] in ['status', 'quiesce', 'drain'],
                      'LEGACY_SETTLEMENT_COMMAND_INVALID')
    source = context['source']
    archived = retirement_root(context) / 'files/config/consumer.json'
    actual = archived if archived.exists() else Path('/etc') / context['install'].name / 'consumer.json'
    operation.protected(actual)
    raw = actual.read_bytes()
    operation.require(0 < len(raw) <= 262144, 'ORIGINAL_CONSUMER_UNPROVEN')
    consumer = json.loads(raw)
    with tempfile.TemporaryDirectory(prefix='relay-native-legacy-', dir='/run') as temporary:
        path = Path(temporary) / 'consumer.json'
        # The original parser owns JSON validation, including duplicate keys.
        # Reserializing here would erase evidence it is required to reject.
        path.write_bytes(raw)
        path.chmod(0o600)
        argv = ['/usr/bin/node', str(source / 'controller/src/admission-cli.mjs'), *arguments]
        if arguments[0] != 'drain':
            # Mirror the original fixed helper's Writer mutex; drain acquires
            # that same lock inside its original CLI. Never invent another lock.
            lock = Path(consumer['paths']['claimRoot']) / 'publication-v2.lock'
            operation.protected(lock)
            argv = ['/usr/bin/flock', '-w', '180', str(lock), *argv]
        canonical = Path('/etc') / context['install'].name / 'consumer.json'
        receipt = canonical.with_name('serial-pool-compat-v1.json')
        archived_receipt = retirement_root(context) / 'files/config/serial-pool-compat-v1.json'
        known_receipt = os.path.lexists(archived_receipt)
        if os.path.lexists(receipt) or known_receipt:
            # The frozen SERIAL adapter discovers this real adjacent receipt
            # and validates canonical /etc paths, source seals and both stores.
            # Preserve those inputs; never silently bypass it by relocation.
            operation.protected(receipt)
            operation.protected(canonical)
            if known_receipt:
                files = maintenance.ProtectedFiles()
                operation.require(files.read(str(receipt)) == files.read(str(archived_receipt)),
                                  'LEGACY_SERIAL_RECEIPT_CHANGED')
            path.chmod(0o644)
            argv = original_consumer_view(path, canonical, argv)
            selected = canonical
        else:
            selected = path
        result = subprocess.run(argv,
            capture_output=True, timeout=330, env={'PATH': '/usr/bin:/bin', 'LANG': 'C', 'LC_ALL': 'C',
                'RELAY_CONSUMER_CONFIG': str(selected),
                'RELAY_REPOSITORY': context['config']['environment'].get('repository', consumer.get('repository', ''))})
    if result.returncode:
        try:
            operation.require(False, 'LEGACY_SETTLEMENT_UNPROVEN')
        except ValueError as error:
            raise error from subprocess.CalledProcessError(result.returncode, argv,
                output=result.stdout, stderr=getattr(result, 'stderr', b''))
    operation.require(len(result.stdout) <= 65536, 'LEGACY_SETTLEMENT_UNPROVEN')
    value = json.loads(result.stdout)
    operation.require(isinstance(value, dict), 'LEGACY_SETTLEMENT_UNPROVEN')
    return value


def retirement_root(context, root=Path('/')):
    return root / 'var/lib' / context['install'].name / 'retired-runtime' / context['revision']


def archive_legacy_settings(context, *, root=Path('/')):
    """Preserve original recovery inputs without retaining a running endpoint.

    SQLite and WAL remain at their original paths and are never opened here.
    RESERVED is a replay permission state, not evidence of live publication.
    """
    destination = retirement_root(context, root)
    if destination.exists():
        receipt_path = destination / 'manifest.json'
        operation.protected(receipt_path)
        receipt = json.loads(receipt_path.read_bytes())
        operation.require(receipt['productRevision'] == context['revision']
            and receipt['gitTree'] == context['manifest']['gitTree'], 'ORIGINAL_ARCHIVE_UNPROVEN')
        for item in receipt['files']:
            relative = Path(item['archivePath'])
            operation.require(not relative.is_absolute() and '..' not in relative.parts, 'ORIGINAL_ARCHIVE_UNPROVEN')
            path = destination / relative
            operation.protected(path)
            operation.require(hashlib.sha256(path.read_bytes()).hexdigest() == item['sha256'], 'ORIGINAL_ARCHIVE_CHANGED')
        return
    destination.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    operation.protected(destination.parent, directory=True)
    namespace = context['install'].name
    candidates = [(root / 'etc' / namespace / name, 'config/' + name) for name in [
        'consumer.json', 'controller.json', 'reviewer-mcp.json', 'diagnostics.json', 'relay.env',
        'reviewer-maintenance.json', 'reviewer-activation-authorized', 'reviewer-recovery-requires-activation',
        'serial-pool-compat-v1.json', 'serial-consumer-v1.json', 'serial-pool-target-consumer-v1.json']]
    candidates += [(root / 'etc/systemd/system' / unit, 'units/' + unit) for unit in old_units(context)]
    with tempfile.TemporaryDirectory(prefix='.original-', dir=destination.parent) as temporary:
        stage = Path(temporary)
        files = []
        for path, name in candidates:
            if not os.path.lexists(path):
                continue
            info = operation.protected(path)
            operation.require(info.st_size <= 1024 * 1024, 'ORIGINAL_SETTING_OVERSIZED')
            raw = path.read_bytes()
            operation.require(operation.stamp(path.lstat()) == operation.stamp(info), 'ORIGINAL_SETTING_CHANGED')
            target = stage / 'files' / name
            target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            with target.open('xb') as stream:
                stream.write(raw);stream.flush();os.fchmod(stream.fileno(),0o600);os.fsync(stream.fileno())
            files.append({'sourcePath':str(path), 'archivePath':'files/'+name, 'uid':info.st_uid, 'gid':info.st_gid,
                          'mode':stat.S_IMODE(info.st_mode), 'sha256':hashlib.sha256(raw).hexdigest()})
        receipt = {'schemaVersion':1, 'productRevision':context['revision'], 'gitTree':context['manifest']['gitTree'],
            'originalSource':str(context['source']), 'files':files,
            'databasePreservedInPlace':'/var/lib/'+namespace+'/reviewer/reviewer-relay.sqlite3',
            'walAndCredentials':'preserved-in-place', 'publicationCompletion':'not-inferred-from-containment'}
        with (stage / 'manifest.json').open('x') as stream:
            json.dump(receipt,stream,sort_keys=True);stream.flush();os.fchmod(stream.fileno(),0o600);os.fsync(stream.fileno())
        # Rename an owned child, then let TemporaryDirectory clean only its
        # now-empty original parent. Existing archives are never overwritten.
        published = stage / 'published'
        published.mkdir(mode=0o700)
        for child in list(stage.iterdir()):
            if child != published:os.rename(child,published/child.name)
        os.rename(published,destination)
        descriptor=os.open(destination.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        try:os.fsync(descriptor)
        finally:os.close(descriptor)


def manual_publication_processes_stopped(context):
    namespace = context['install'].name
    result = maintenance.command(['/usr/bin/systemctl','list-units','--all','--plain','--no-legend','--full',
                                  namespace+'-relay-manual-outcome@*.service'])
    operation.require(len(result.stdout)<=65536,'LEGACY_MANUAL_TRANSPORT_UNPROVEN')
    for row in result.stdout.decode().splitlines():
        unit = row.split()[0]
        operation.require(re.fullmatch(re.escape(namespace)+r'-relay-manual-outcome@[A-Za-z0-9_.-]+[.]service',unit),
                          'LEGACY_MANUAL_TRANSPORT_UNPROVEN')
        observed = maintenance.service(unit)
        operation.require(observed.get('ActiveState') in ['inactive','failed']
            and observed.get('MainPID','0')=='0' and observed.get('ControlPID','0')=='0',
            'LEGACY_PUBLICATION_PROCESS_UNSETTLED')


def old_units(context):
    namespace = context['install'].name
    named = 'instance' in context['config']['environment']
    reviewer = namespace + '-reviewer' if named else 'reviewer-mcp'
    recovery = namespace + '-reviewer-recovery' if named else 'reviewer-mcp-recovery'
    return [reviewer + '.socket', reviewer + '.service', recovery + '.timer', recovery + '.service',
            namespace + '-relay-manual-outcome.socket', namespace + '-relay-manual-outcome@.service',
            (namespace + '-controller.service' if named else 'relay-controller.service')]


def preserve_stop_boundary(context):
    from config import compile_inputs
    units = old_units(context)
    original = context['config']['environment']
    production = context['manifest'].get('nativeServices',{}).get('productionRunner')
    if production is None:
        production = context['install'].name+'-runner.service' if 'instance' in original else 'relay-runner.service'
    allowed = set(units) | {production}
    for unit in units:
        path = Path('/etc/systemd/system') / unit
        if not path.exists():
            continue
        operation.protected(path)
        raw = path.read_text()
        operation.require(legacy_unit_owned(context, unit, raw), 'LEGACY_UNIT_OWNER_UNPROVEN')
        # A template is an on-disk definition, not an addressable systemd
        # instance. Live instantiated publishers are inspected independently
        # and held; never pass @.service to show/stop as if it were a process.
        if unit.endswith('@.service'):
            continue
        dependencies = maintenance.command(['/usr/bin/systemctl', 'show', unit,
            '--property=ConsistsOf,RequiredBy,BoundBy,RequisiteOf,PropagatesStopTo'], codes=(0, 4)).stdout.decode()
        reached = {name for row in dependencies.splitlines() if '=' in row for name in row.split('=', 1)[1].split()}
        operation.require(reached <= allowed, 'LEGACY_FOREIGN_STOP_PROPAGATION')


def legacy_unit_owned(context, unit, raw):
    namespace = context['install'].name
    if unit == namespace + '-relay-manual-outcome@.service':
        template = context['source'] / 'deploy/ansible/roles/relay_controller/templates/relay-manual-outcome@.service.j2'
        expected = template.read_text().replace('{{ relay_install_root }}', str(context['install'])).replace(
            '{{ relay_writer_claim_root }}', context['config']['consumer']['paths']['claimRoot'])
        return '{{' not in expected and '{%' not in expected and raw == expected
    if unit == namespace + '-relay-manual-outcome.socket':
        # This genuine historical listener has no /opt marker. Match its exact
        # immutable source template and the original credential-owner group;
        # never infer ownership from a socket name or a comment alone.
        template = context['source'] / 'deploy/ansible/roles/relay_controller/templates/relay-manual-outcome.socket.j2'
        expected = template.read_text().replace('{{ relay_namespace }}', namespace).replace(
            '{{ relay_reviewer_group }}', context['config']['environment']['reviewerUser'])
        return '{{' not in expected and '{%' not in expected and raw == expected
    return str(context['install']) in raw or unit.endswith('.timer') and (
        '\nUnit=' + unit.removesuffix('.timer') + '.service\n') in raw


def prepare(payload):
    config, target = payload['config'], payload['revision']
    namespace = config['environment']['namespace']
    install = Path('/opt') / namespace
    record = Path('/var/lib') / (namespace + '-production-operation.json')
    retained = operation.read(record) if os.path.lexists(record) else None
    operation.require(retained is None or payload.get('recover') == retained['operationId'],
                      'PENDING_INSPECT_BEFORE_RECOVERY')
    original = original_context(install, retained)
    if original:
        plan = payload.get('applyPlan')
        if plan is not None:
            from native_apply_plan import select
            selected = maintenance.installed(install / 'releases' / target / 'reviewed-source', current_required=False)
            operation.require(retained is None and original['manifest'].get('runtime') == 'native'
                and select(original, {**selected, 'config': config}) == plan,
                'ORDINARY_APPLY_PLAN_CHANGED')
            maintenance.verify(original)
        if plan is None or plan['idleRequired']:
            maintenance.idle(original)
        if original['manifest'].get('runtime') != 'native' and (original['source'] / 'controller/src/admission-cli.mjs').exists():
            observed = legacy_call(original, 'status')
            operation.require(observed.get('active') == [] and observed.get('unknown') == [],
                              'LEGACY_OBLIGATIONS_UNSETTLED')
            operation.require(observed.get('phase') == 'open' or retained is not None
                              and observed.get('operationId') == operation.settlement_operation(retained),
                              'LEGACY_OPERATION_UNSETTLED')
            manual_publication_processes_stopped(original)
            preserve_stop_boundary(original)
    previous = original['revision'] if original else 'none'
    states = {}
    identities = payload['nativeServices']
    operation.require(set(identities)=={'productionRunner'} and identities['productionRunner'] in [
        'relay-runner.service',namespace+'-runner.service'], 'SERVICE_IDENTITY_INVALID')
    for unit in services(config, identities):
        observed = maintenance.service(unit)
        operation.require(observed.get('ActiveState') in ['active', 'inactive', 'failed']
                          or observed.get('LoadState') == 'not-found', 'SERVICE_STATE_UNPROVEN')
        states[unit] = {'active': observed.get('ActiveState') == 'active',
                        'enabled': observed.get('UnitFileState') in ['enabled', 'enabled-runtime']}
    value = operation.begin(record, target, previous, states, config_digest=payload['configSha256'],
                            previous_config=original['configRaw'] if original else None, recover=payload.get('recover'),
                            desired_inputs=payload.get('desiredInputs'), repair=payload.get('repair', False))
    if original and original['manifest'].get('runtime') != 'native' and (original['source'] / 'controller/src/admission-cli.mjs').exists():
        observed = legacy_call(original, 'status')
        if observed['phase'] == 'open':
            legacy_call(original, 'quiesce', '--operation', operation.settlement_operation(value), '--target', original['revision'])
        legacy_call(original, 'drain', '--operation', operation.settlement_operation(value), '--timeout', '300')
        helper = install / 'relay-reviewer-maintenance'
        reviewer = next(unit for unit in old_units(original) if unit.endswith('.service') and 'recovery' not in unit)
        # Contain the original automatic starters before assessing a stopped
        # daemon. Successful historical RESERVED rows are not a live counter.
        starters = [unit for unit in old_units(original) if 'recovery' in unit
                    or unit == namespace+'-relay-manual-outcome.socket']
        existing_starters = [unit for unit in starters if (Path('/etc/systemd/system')/unit).exists()]
        if existing_starters:
            maintenance.command(['/usr/bin/systemctl','stop',*existing_starters])
        observed_reviewer = maintenance.service(reviewer)
        if observed_reviewer.get('ActiveState') != 'active':
            listener = reviewer.removesuffix('.service')+'.socket'
            if (Path('/etc/systemd/system')/listener).exists():
                maintenance.command(['/usr/bin/systemctl','stop',listener])
            observed_reviewer = maintenance.service(reviewer)
        if observed_reviewer.get('ActiveState') == 'active':
            operation.protected(helper)
            maintenance.command([str(helper), 'pause', '--operation', operation.settlement_operation(value)])
            maintenance.command([str(helper), 'wait', '--scope', 'all', '--timeout', '300'], timeout=330)
        else:
            operation.require(observed_reviewer.get('ActiveState') in ['inactive','failed']
                and observed_reviewer.get('MainPID','0')=='0' and observed_reviewer.get('ControlPID','0')=='0',
                'LEGACY_REVIEWER_ACTIVITY_UNPROVEN')
        manual_publication_processes_stopped(original)
        existing = [unit for unit in old_units(original) if not unit.endswith('@.service')
                    and (Path('/etc/systemd/system') / unit).exists()]
        if existing:
            maintenance.command(['/usr/bin/systemctl', 'stop', *existing])
        archive_legacy_settings(original)
    return value


def activate(payload):
    from config import compile_inputs
    import app_server_adoption as adoption
    config, revision = payload['config'], payload['revision']
    values = compile_inputs(config)
    namespace = config['environment']['namespace']
    record = operation.read(Path('/var/lib') / (namespace + '-production-operation.json'))
    operation.require(record['target_head'] == revision, 'TARGET_CHANGED')
    install = Path('/opt') / namespace
    components = payload.get('components', ['base', 'runtime', 'cli', 'broker', 'runner', 'owner'])
    if config['environment'].get('appServer') and 'cli' in components:
        state = Path('/var/lib') / namespace / 'app-server'
        control = Path('/run') / (namespace + '-app-server')
        settings = Path('/etc') / namespace / 'app-server'
        unit, proxy, socket = namespace + '-app-server.service', namespace + '-app-server-control.service', namespace + '-app-server-control.socket'
        adopted = adoption.activate({'unit': unit, 'proxyUnit': proxy, 'socketUnit': socket,
            'binary': str(install / 'codex-runtime/bin/codex'), 'user': values.get('relay_app_server_user') or __import__('config').app_server_identity(namespace),
            'home': str(state / 'home'), 'codexHome': str(state / 'codex-home'),
            'requirements': str(settings / 'requirements.toml'), 'alternatives': str(settings / 'alternatives'),
            'controlSocket': str(control / 'control.sock'),
            'nativeSocket': str(state / 'codex-home/app-server-control/app-server-control.sock'),
            'node': '/usr/bin/node', 'clientModule': str(install / 'current/reviewed-source/deploy/app-server-connection.mjs'),
            'operationLock': '/run/' + namespace + '/production-operation.lock',
            'operationRecord': '/var/lib/' + namespace + '-production-operation.json',
            'operation': record['operationId'], 'target': revision,
            'wasActive': record['previousActive'][unit]['active'], 'socketWasActive': record['previousActive'][socket]['active']})
        operation.require(adopted['eligible'], 'APP_SERVER_ACTIVATION_UNPROVEN')
    production = payload['nativeServices']['productionRunner']
    before = record['previousActive'][production]
    if before['active'] and 'runner' in components:
        maintenance.command(['/usr/bin/systemctl', 'restart', production])
    if config['environment'].get('ownerAppServerProxy') and 'cli' in components:
        socket = namespace + '-owner-app-server-proxy.socket'
        if record['previousActive'][socket]['active']:
            maintenance.command(['/usr/bin/systemctl', 'restart', socket])
    return {'status': 'NATIVE_SERVICES_ACTIVATED', 'revision': revision}


LEGACY_HELPERS = ['relay-admission', 'relay-writer-controller', 'relay-writer-app-qualification',
    'relay-writer-credential-check', 'relay-reviewer-app-qualification', 'relay-reviewer-credential-check',
    'relay-reviewer-maintenance', 'relay-reviewer-readiness', 'relay-reviewer-recovery',
    'relay-reviewer-start-guard', 'relay-reviewer-activation-start', 'relay-reviewer-operation-restart',
    'relay-reviewer-stop-runner', 'relay-codex-dispatch', 'relay-codex',
    'relay-codex.mjs', 'relay-codex-cleanup.py', 'relay-codex-isolation.mjs', 'relay-codex-diagnostic.mjs',
    'relay-manual-outcome', 'relay-manual-outcome-writer', 'relay-diagnostics-control', 'relay-diagnostics-store',
    'relay-qualification-codex-probe', 'relay-qualification-diagnostic-snapshot', 'relay-general-runner-smoke',
    'relay-credential-provision', 'relay-app-qualification.py']


def ingress_template_matches(original, text):
    pattern, offset = '', 0
    for expression in re.finditer(r'{{.*?}}', original):
        pattern += re.escape(original[offset:expression.start()]) + r'[^\r\n;{}]+'
        offset = expression.end()
    pattern += re.escape(original[offset:])
    return re.fullmatch(pattern, text) is not None


def retire_ingress(context):
    """Remove only the source-shaped namespace fragment; retain shared TLS/nginx."""
    namespace = context['install'].name
    environment = context['config']['environment']
    ingress = environment['ingress']
    source = context['source']
    candidates = [
        (Path(ingress['ownershipRoot']) / 'nginx-conf' / (namespace + '.conf'),
         source / 'deploy/ansible/roles/relay_docker_nginx/templates/codex-relay-docker.conf.j2', True),
        (Path('/etc/nginx/conf.d') / (namespace + '.conf'),
         source / 'deploy/ansible/roles/relay_nginx/templates/codex-relay.conf.j2', False)]
    for path, template, docker in candidates:
        if not path.exists():
            continue
        operation.protected(path)
        raw = path.read_bytes()
        text = raw.decode()
        operation.require(re.search(r'(?m)^\s*server_name\s+' + re.escape(ingress['serverName']) + r';\s*$', text),
                          'INGRESS_NAMESPACE_UNPROVEN')
        originals = [template.read_text()]
        if docker:
            # Some direct upgrades retain the earlier reviewed Docker fragment
            # even though their original release ships the later template.
            # Accept only this frozen full shape, never arbitrary host history.
            originals.append((Path(__file__).parent / 'legacy-templates' /
                'codex-relay-docker-c0e0b5c.conf.j2').read_text())
        operation.require(any(ingress_template_matches(original, text) for original in originals),
                          'INGRESS_SOURCE_SHAPE_CHANGED')
        info = path.stat()
        path.unlink()
        check = (['/usr/bin/docker', 'exec', environment['reviewerBind']['container'], 'nginx', '-t'] if docker else
                 ['/usr/sbin/nginx', '-t'])
        reload = (['/usr/bin/docker', 'exec', environment['reviewerBind']['container'], 'nginx', '-s', 'reload'] if docker else
                  ['/usr/bin/systemctl', 'reload', 'nginx.service'])
        try:
            maintenance.command(check)
            maintenance.command(reload)
        except BaseException:
            descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, stat.S_IMODE(info.st_mode))
            with os.fdopen(descriptor, 'wb') as stream:
                os.fchown(stream.fileno(), info.st_uid, info.st_gid)
                os.fchmod(stream.fileno(), stat.S_IMODE(info.st_mode))
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            maintenance.command(check)
            maintenance.command(reload)
            raise


def complete(payload):
    config = payload['config']
    namespace = config['environment']['namespace']
    install = Path('/opt') / namespace
    record_path = Path('/var/lib') / (namespace + '-production-operation.json')
    record = operation.read(record_path)
    operation.require(record['operationId'] == payload['operationId'] and record['target_head'] == payload['revision'],
                      'ORIGINAL_OPERATION_CHANGED')
    current = maintenance.installed(install / 'current/reviewed-source')
    maintenance.verify(current)
    original = original_context(install, record)
    if original and original['manifest'].get('runtime') != 'native':
        preserve_stop_boundary(original)
        retire_ingress(original)
        for unit in old_units(original):
            path = Path('/etc/systemd/system') / unit
            if not path.exists():
                continue
            if unit.endswith('@.service'):
                manual_publication_processes_stopped(original)
                operation.protected(path)
                path.unlink()
                continue
            state = maintenance.service(unit)
            operation.require(state.get('ActiveState') in ['inactive', 'failed']
                              and state.get('MainPID', '0') == '0' and state.get('ControlPID', '0') == '0',
                              'LEGACY_SERVICE_STILL_ACTIVE')
            maintenance.command(['/usr/bin/systemctl', 'disable', unit], codes=(0, 1))
            operation.protected(path)
            path.unlink()
        for name in LEGACY_HELPERS:
            path = install / name
            if path.exists() or path.is_symlink():
                operation.protected(path)
                path.unlink()
        for suffix in ['writer', 'codex', 'diagnostics']:
            path = Path('/etc/sudoers.d') / (namespace + '-' + suffix)
            if path.exists():
                operation.protected(path)
                path.unlink()
        for name in ['controller.json', 'reviewer-mcp.json', 'diagnostics.json', 'relay.env',
                     'reviewer-maintenance.json','reviewer-activation-authorized','reviewer-recovery-requires-activation']:
            path = Path('/etc') / namespace / name
            if path.exists():
                operation.protected(path)
                path.unlink()
        maintenance.command(['/usr/bin/systemctl', 'daemon-reload'])
    maintenance.verify(maintenance.installed(install / 'current/reviewed-source'))
    operation.complete(record_path, record)
    return {'status': 'NATIVE_INSTALLATION_VERIFIED', 'revision': payload['revision']}


def selected_source(payload, source, *, filesystem_root=Path('/')):
    helper = payload.get('recoveryHelper')
    if helper is None:
        return maintenance.installed(source, current_required=False)
    # Only the existing explicit root install-recovery preparation selects a
    # separate implementation. It cannot create a new operation, select another
    # pair, activate services or complete the original deployment from here.
    from native_reservation_recovery import protect_helper, desired_pair
    from config import loads
    from managed_pool import pool_contract, State
    operation.require(payload.get('action') == 'prepare' and isinstance(helper, dict)
        and set(helper) == {'revision', 'operationId'}
        and re.fullmatch('[a-f0-9]{40}', helper.get('revision', ''))
        and helper.get('operationId') == payload.get('recover'), 'RECOVERY_HELPER_BINDING_UNPROVEN')
    protect_helper(source)
    def git(*args):
        # This fixed child returns one JSON receipt; owner command progress
        # belongs to its caller and must never contaminate this stdout channel.
        return maintenance.command(['/usr/bin/git', '-c', 'core.hooksPath=/dev/null',
            '-c', 'core.fsmonitor=false', '-C', str(source), *args]).stdout.decode().strip()
    operation.require(git('rev-parse', 'HEAD^{commit}') == helper['revision']
        and not git('status', '--porcelain', '--untracked-files=all'), 'RECOVERY_HELPER_SOURCE_CHANGED')
    namespace = payload['config']['environment']['namespace']
    operation.require(isinstance(namespace, str) and re.fullmatch('[a-z][a-z0-9-]{0,30}', namespace),
                      'RECOVERY_HELPER_BINDING_UNPROVEN')
    record_path = filesystem_root / 'var/lib' / (namespace + '-production-operation.json')
    record = operation.read(record_path)
    operation.require(record['operationId'] == helper['operationId']
        and record['target_head'] == payload['revision']
        and record['configSha256'] == payload['configSha256'], 'RECOVERY_HELPER_ORIGINAL_CHANGED')
    selected = maintenance.installed(filesystem_root / 'opt' / namespace / 'releases'
        / record['target_head'] / 'reviewed-source', current_required=False,
        recovery_operation=record['operationId'])
    original = desired_pair(record_path, record, selected)
    operation.require(payload.get('desiredInputs') == original
        and loads(original['configRaw'], source) == payload['config'], 'RECOVERY_HELPER_INPUTS_CHANGED')
    current = maintenance.installed(filesystem_root / 'opt' / namespace / 'current/reviewed-source',
                                    recovery_operation=record['operationId'])
    operation.require(current['install'] == selected['install']
        and (current['revision'] == record['target_head'] and current['configRaw'] == original['configRaw']
             or current['revision'] == record['previousRevision']
                and current['configRaw'] == record['previousConfig']), 'RECOVERY_HELPER_CURRENT_CHANGED')
    contract = pool_contract(payload['config'])
    intent = (State(filesystem_root / 'var/lib/codex-relay-pools' / contract['name']).read() or {}).get('maintenance')
    operation.require(isinstance(intent, dict) and intent.get('operation') == record['operationId']
        and isinstance(intent.get('nativeReservation'), dict), 'RECOVERY_HELPER_FENCE_UNPROVEN')
    return selected


def main():
    operation.require(os.geteuid() == 0, 'ROOT_REQUIRED')
    payload = json.load(sys.stdin)
    selected = selected_source(payload, Path(__file__).resolve().parents[1])
    operation.require(selected['manifest'].get('runtime') == 'native'
                      and selected['revision'] == payload['revision'], 'SELECTED_SOURCE_UNPROVEN')
    action = payload['action']
    if action == 'prepare':
        result = prepare(payload)
    elif action == 'activate':
        result = activate(payload)
    else:
        operation.require(action == 'complete', 'ACTION_INVALID')
        result = complete(payload)
    print(json.dumps(result, sort_keys=True))


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        code = str(error)
        print(code if re.fullmatch('[A-Z_]{1,120}', code) else 'NATIVE_TRANSITION_UNPROVEN', file=sys.stderr)
        raise SystemExit(1)
