"""Bounded default-model publication under the existing protected Writer lease.

The caller holds the host operation lock and owns the original deployment
operation record. This module changes only consumer.json; it never pauses or
drains admitted work, mutates services, or rewrites their frozen profiles.
"""
import importlib.util
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import selectors
import stat
import subprocess
import sys


def verify_installed_model_route(config, revision, source_root, release, *, root=Path('/')):
    """Prove only the accepted Writer graph and its actual fixed entrypoint.

    Git reads the trusted caller checkout, never installed/model-controlled
    metadata. This uses the existing controller source identity scope, plus
    the small lease holder used by this transition. No package, site, service
    health or credential contents are inspected.
    """
    from config import compile_inputs
    import yaml
    from jinja2 import Environment, StrictUndefined

    p = _publisher()
    root, source_root, release = map(Path, (root, source_root, release))
    namespace = config['environment']['namespace']
    p.require(os.geteuid() == 0 and re.fullmatch(r'[a-z][a-z0-9-]{0,30}', namespace or '')
              and re.fullmatch(r'[a-f0-9]{40}', revision or '')
              and release == root / 'opt' / namespace / 'releases' / revision,
              'MODEL_WRITER_ROUTE_BINDING_UNPROVEN')
    installed = release / 'reviewed-source'
    p.require(source_root.resolve(strict=True) != installed.resolve(strict=True)
              and not source_root.resolve().is_relative_to(root / 'opt' / namespace),
              'MODEL_WRITER_TRUSTED_SOURCE_REQUIRED')
    options = {'owner_uid': 0, 'boundary': root}
    current = release.parent.parent / 'current'
    p._protected(current.parent, directory=True, **options)
    current_info = current.lstat()
    p.require(stat.S_ISLNK(current_info.st_mode) and current_info.st_uid == 0
              and os.readlink(current) == str(release), 'MODEL_WRITER_ROUTE_BINDING_UNPROVEN')
    prefixes = ['consumer/consumer.mjs', 'consumer/consumer-config.mjs', 'controller/src',
                'runtime/src', 'runtime/config', 'contracts/src', 'reviewer/src/executable-cr-v2.json',
                'deploy/writer_lock_lease.py']
    template = 'deploy/ansible/roles/relay_controller/templates/relay-writer-controller.j2'
    defaults = 'deploy/ansible/group_vars/all.yml'
    env = {'PATH': '/usr/bin:/bin', 'LANG': 'C', 'LC_ALL': 'C', 'GIT_CONFIG_NOSYSTEM': '1',
           'GIT_CONFIG_GLOBAL': '/dev/null', 'GIT_NO_REPLACE_OBJECTS': '1', 'GIT_OPTIONAL_LOCKS': '0'}

    def git(*args):
        result = subprocess.run(['/usr/bin/git', '-c', 'core.hooksPath=/dev/null',
            '-c', 'core.fsmonitor=false', '-C', str(source_root), *args], env=env,
            stdin=subprocess.DEVNULL, capture_output=True, timeout=30)
        p.require(result.returncode == 0 and len(result.stdout) <= 1024 * 1024,
                  'MODEL_WRITER_ACCEPTED_SOURCE_UNAVAILABLE')
        return result.stdout

    entries = {}
    for row in git('ls-tree', '-r', '-z', revision, '--', *prefixes, template, defaults).split(b'\0'):
        if not row:
            continue
        header, name = row.split(b'\t', 1)
        mode, kind, oid = header.split(b' ')
        name, oid = name.decode('ascii'), oid.decode('ascii')
        p.require(mode in (b'100644', b'100755') and kind == b'blob'
                  and re.fullmatch(r'[a-f0-9]{40}', oid) and name not in entries
                  and '..' not in Path(name).parts and not Path(name).is_absolute(),
                  'MODEL_WRITER_ACCEPTED_SOURCE_INVALID')
        entries[name] = (mode, oid)
    p.require(0 < len(entries) <= 512 and all(any(name == prefix or name.startswith(prefix + '/')
              for name in entries) for prefix in [*[value for value in prefixes if value != 'runtime/config'], template, defaults]),
              'MODEL_WRITER_ACCEPTED_SOURCE_INVALID')
    observed, total = [], 0
    for name, (mode, oid) in entries.items():
        if name in (template, defaults):
            continue
        path = installed / name
        info = p._protected(path, **options)
        raw = p._read(path, options, limit=1024 * 1024)
        total += len(raw)
        p.require(total <= 16 * 1024 * 1024
                  and bool(info.st_mode & 0o111) == (mode == b'100755')
                  and hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest() == oid,
                  'MODEL_WRITER_INSTALLED_SOURCE_DRIFT')
        observed.append((path, p._stamp(info)))
    rendering = Environment(undefined=StrictUndefined, keep_trailing_newline=True)
    variables = compile_inputs(config)
    default_values = yaml.safe_load(git('cat-file', 'blob', entries[defaults][1]))
    for field in ['relay_consumer_config_path', 'relay_writer_helper_release_path']:
        variables[field] = rendering.from_string(default_values[field]).render(variables)
    expected = rendering.from_string(git('cat-file', 'blob', entries[template][1]).decode()).render(variables).encode()
    wrapper = Path(config['consumer']['paths']['writerHelper'])
    if root != Path('/') and not wrapper.is_relative_to(root):
        wrapper = root / wrapper.relative_to('/')
    info = p._protected(wrapper, **options)
    p.require(stat.S_IMODE(info.st_mode) == 0o750 and info.st_gid == 0
              and p._read(wrapper, options) == expected, 'MODEL_WRITER_WRAPPER_DRIFT')
    p.require(p._stamp(current.lstat()) == p._stamp(current_info)
              and all(p._stamp(path.lstat()) == stamp for path, stamp in observed),
              'MODEL_WRITER_INSTALLED_SOURCE_CHANGED')
    return True

def _publisher():
    spec = importlib.util.spec_from_file_location('relay_model_consumer_publication',
        Path(__file__).parent / 'ansible/scripts/publish_git_consumer.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def apply_model_consumer(config, previous_config, revision, operation_id, source_root, *, mode='publish'):
    """Return False only for a proven pre-mutation ineligible transition.

    The installed reader must support the anchor. Caller configuration cannot
    supply it. Exact replay uses this operation's protected original backup and
    still proves the gate, effective bytes and live kernel lease every time.
    """
    return _apply(config, previous_config, revision, operation_id, source_root, mode=mode)


def _apply(config, previous_config, revision, operation_id, source_root, *, mode='publish',
           root=Path('/'), owner_uid=0, project=None):
    p = _publisher()
    p.require(os.geteuid() == owner_uid == 0, 'CONSUMER_PUBLICATION_ROOT_REQUIRED')
    p.require(mode in ('preflight', 'publish', 'completed')
              and re.fullmatch(r'[a-f0-9]{40}', revision or '') is not None
              and re.fullmatch(r'[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}', operation_id or '') is not None,
              'CONSUMER_PUBLICATION_BINDING_INVALID')
    namespace = config['environment']['namespace']
    p.require(re.fullmatch(r'[a-z][a-z0-9-]{0,30}', namespace or '') is not None,
              'CONSUMER_PUBLICATION_BINDING_INVALID')
    if ('executionDigestModel' in config['consumer'].get('defaultProfile', {})
            or 'executionDigestModel' in previous_config['consumer'].get('defaultProfile', {})):
        return False
    source_root = Path(source_root)
    root = Path(root)
    source = root / 'opt' / namespace / 'releases' / revision / 'reviewed-source'
    config_root = root / 'etc' / namespace
    consumer = config_root / 'consumer.json'
    claims = Path(config['consumer']['paths']['claimRoot'])
    # Fixture roots remain an explicit Python seam, unavailable to operators.
    if root != Path('/') and not claims.is_relative_to(root):
        claims = root / claims.relative_to('/')
    options = {'owner_uid': owner_uid, 'boundary': root}
    try:
        for directory in (source, config_root, claims):
            p._protected(directory, directory=True, **options)
        identity = json.loads(p._read(source / '.relay-source.json', options))
        p.require(identity.get('revision') == revision, 'CONSUMER_PUBLICATION_SOURCE_MISMATCH')
        p.require((root / 'opt' / namespace / 'current').resolve(strict=True) == source.parent,
                  'CONSUMER_PUBLICATION_SOURCE_MISMATCH')
        for relative in ['deploy/writer_lock_lease.py', 'controller/src/admission-control.mjs',
                         'consumer/consumer-config.mjs']:
            p._protected(source / relative, **options)
        p._protected(claims / 'publication-v2.lock', **options)
        p._read(claims / 'admission-v1.json', options, limit=4096)
        if (config_root / 'serial-pool-compat-v1.json').exists():
            return False
        env = {'PATH': '/usr/bin:/bin', 'LANG': 'C', 'LC_ALL': 'C'}
        program = """import {pathToFileURL} from 'node:url';
const m=await import(pathToFileURL(process.argv[1]));
if(typeof m.prepareModelConsumer!=='function'||typeof m.verifyModelConsumer!=='function')process.exit(42);
console.log(JSON.stringify({digest:m.consumerDigest(m.loadConsumer(process.argv[2]))}));"""
        result = p._execute(['/usr/bin/node', '--input-type=module', '-e', program,
                             str(source / 'consumer/consumer-config.mjs'), str(consumer)], env)
        execution_digest = result.get('digest')
        p.require(isinstance(execution_digest, str) and re.fullmatch('[a-f0-9]{64}', execution_digest),
                  'CONSUMER_PUBLICATION_DIGEST_INVALID')
    except (OSError, ValueError, KeyError, TypeError):
        if mode == 'preflight':
            return False
        raise
    # Config loads already resolves managed slots and validates every consumer
    # field. The protected baseline supplies serving byte order, while the
    # owning Node validator compares the complete effective values canonically.
    desired_value, previous_value = ((project(config, source_root), project(previous_config, source_root))
                                    if project else (config['consumer'], previous_config['consumer']))
    desired = config_root / ('.consumer-' + operation_id + '.desired.json')
    previous = config_root / ('.consumer-' + operation_id + '.previous.json')
    lease = config_root / ('.consumer-' + operation_id + '.writer-lease.json')
    holder = None
    staged = []
    try:
        for path, value in [(desired, desired_value), (previous, previous_value)]:
            raw = (json.dumps(value, ensure_ascii=False, separators=(',', ':')) + '\n').encode()
            if path.exists():
                p.require(p._read(path, options) == raw, 'CONSUMER_PUBLICATION_INPUT_CHANGED')
            else:
                p._atomic(path, raw, 0o600)
            staged.append(path)
        if lease.exists():
            # A killed holder can leave its private rendezvous file behind.
            # The exclusive original lock, unchanged inode and exact bounded
            # receipt bind disposal; absence of a process alone is not proof.
            lock_path = claims / 'publication-v2.lock'
            lock_info = p._protected(lock_path, **options)
            descriptor = os.open(lock_path, os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK)
            try:
                fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
                p.require(p._stamp(os.fstat(descriptor)) == p._stamp(lock_info)
                          and p._stamp(lock_path.lstat()) == p._stamp(lock_info),
                          'CONSUMER_PUBLICATION_LOCK_CHANGED')
                parser = {'__name__': 'relay_model_consumer_lease', '__file__': str(source / 'deploy/writer_lock_lease.py')}
                exec(compile(p._read(source / 'deploy/writer_lock_lease.py', options), parser['__file__'], 'exec'), parser)
                stale_raw, _ = parser['_read'](lease, private=True, **options)
                stale = json.loads(stale_raw, object_pairs_hook=parser['unique'])
                p.require(isinstance(stale, dict) and set(stale) == parser['FIELDS']
                          and type(stale['version']) is int and stale['version'] == 1
                          and all(type(stale[key]) is int and stale[key] > 0
                                  for key in ['pid', 'startTicks', 'fd', 'lockIno'])
                          and stale.get('operationId') == operation_id and stale.get('target') == revision
                          and stale.get('consumerDigest') == execution_digest
                          and stale.get('lockDev') == lock_info.st_dev and stale.get('lockIno') == lock_info.st_ino,
                          'CONSUMER_PUBLICATION_WRITER_LEASE_UNPROVEN')
                lease.unlink()
            finally:
                os.close(descriptor)
        holder = subprocess.Popen([sys.executable, '-I', str(source / 'deploy/writer_lock_lease.py'),
            '--hold', str(claims / 'publication-v2.lock'), str(lease), operation_id, revision, execution_digest],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            env=env, start_new_session=True)
        with selectors.DefaultSelector() as streams:
            streams.register(holder.stdout, selectors.EVENT_READ)
            p.require(streams.select(10) and holder.stdout.readline() == b'WRITER_LOCK_READY\n'
                      and holder.poll() is None, 'CONSUMER_PUBLICATION_WRITER_LEASE_UNPROVEN')
        repository = config['consumer'].get('repository', config['consumer'].get('repositories', [None])[0])
        result = p.publish(source, config_root, desired, claims, repository, operation_id, revision,
            writer_lock_lease=lease, owner_uid=owner_uid, boundary=root,
            model_operation=mode, previous_desired=previous, execute=p._execute)
        p.require(holder.poll() is None, 'CONSUMER_PUBLICATION_WRITER_LEASE_UNPROVEN')
        return result.get('scope') == 'default-model-only'
    except (OSError, ValueError, KeyError, TypeError):
        if mode == 'preflight':
            return False
        raise
    finally:
        if holder is not None:
            holder.stdin.close()
            try:
                result = holder.wait(timeout=10)
            except subprocess.TimeoutExpired:
                holder.kill()
                holder.wait(timeout=10)
                raise ValueError('CONSUMER_PUBLICATION_WRITER_LEASE_LOST') from None
            finally:
                holder.stdout.close()
                holder.stderr.close()
            if result != 0 and sys.exc_info()[0] is None:
                raise ValueError('CONSUMER_PUBLICATION_WRITER_LEASE_LOST')
        for path in staged:
            path.unlink(missing_ok=True)
