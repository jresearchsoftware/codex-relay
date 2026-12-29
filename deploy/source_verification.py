"""Read-only verification of protected installed source and historical evidence.

Shared by Native installation and the bounded historical migration readers.
No runtime admission, execution, publication or deployment state is owned here.
"""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat

from managed_pool import require


MAX_BYTES = 1024 * 1024
MAX_SOURCE_FILES = 10000
MAX_SOURCE_BYTES = 64 * 1024 * 1024


def encoded(value):
    """Match JSON.stringify for the contract's JSON objects and integer IDs."""
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _stamp(info):
    return (info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid,
            info.st_nlink, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


class ProtectedFiles:
    """Descriptor-relative no-follow reads of retained protected evidence."""
    def __init__(self, root=Path('/'), owner_uid=0):
        self.root, self.owner_uid = Path(root), owner_uid

    def _directory(self, info):
        require(stat.S_ISDIR(info.st_mode) and info.st_uid == self.owner_uid
                and not info.st_mode & 0o022, 'SERIAL_TRANSITION_PARENT_UNSAFE')

    @contextmanager
    def parent(self, logical):
        path = PurePosixPath(logical)
        require(path.is_absolute() and str(path) == str(logical)
                and all(part not in ['', '.', '..'] for part in path.parts[1:]),
                'SERIAL_TRANSITION_PATH_UNSAFE')
        descriptors = []
        try:
            current = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            descriptors.append(current)
            self._directory(os.fstat(current))
            for part in path.parts[1:-1]:
                current = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                                  dir_fd=current)
                descriptors.append(current)
                self._directory(os.fstat(current))
            yield current, path.name
        finally:
            for descriptor in reversed(descriptors):
                os.close(descriptor)

    def read(self, logical, *, modes=None, optional=False, allow_empty=False, max_bytes=MAX_BYTES):
        try:
            with self.parent(logical) as (parent, name):
                descriptor = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                                     dir_fd=parent)
                with os.fdopen(descriptor, 'rb') as stream:
                    info = os.fstat(stream.fileno())
                    require(stat.S_ISREG(info.st_mode) and info.st_uid == self.owner_uid
                            and info.st_nlink == 1 and not info.st_mode & 0o022
                            and (modes is None or stat.S_IMODE(info.st_mode) in modes)
                            and (allow_empty or info.st_size > 0) and info.st_size <= max_bytes,
                            'SERIAL_TRANSITION_FILE_UNSAFE')
                    raw = stream.read(max_bytes + 1)
                    require(len(raw) <= max_bytes and _stamp(info) == _stamp(os.fstat(stream.fileno()))
                            and _stamp(info) == _stamp(os.stat(name, dir_fd=parent, follow_symlinks=False)),
                            'SERIAL_TRANSITION_FILE_CHANGED')
                    return raw
        except FileNotFoundError:
            if optional:
                return None
            raise


    def tree_sha256(self, logical, *, source_links=None, original_source_root=None):
        rows = []
        total_bytes = 0
        links = {} if source_links is None else source_links
        components = {'controller', 'consumer', 'contracts', 'runtime', 'reviewer'}
        require(isinstance(links, dict) and len(links) <= 8 and all(
            isinstance(alias, str) and re.fullmatch(r'[A-Za-z0-9_./-]+', alias)
            and '/' in alias and all(part and part not in ['.', '..'] for part in alias.split('/'))
            and alias.split('/')[0] not in components | {'deploy'}
            and isinstance(component, str) and component in components
            for alias, component in links.items()), 'SERIAL_TRANSITION_SOURCE_LINKS_INVALID')
        if links:
            require(isinstance(original_source_root, str) and re.fullmatch(
                r'/opt/[a-z][a-z0-9-]{0,30}/releases/[0-9a-f]{40}/reviewed-source', original_source_root),
                'SERIAL_TRANSITION_SOURCE_LINKS_INVALID')
        observed_links = set()
        with self.parent(logical + '/.tree-boundary') as (root, _):
            def visit(directory, prefix):
                nonlocal total_bytes
                before = _stamp(os.fstat(directory))
                for name in os.listdir(directory):
                    relative = prefix + name
                    info = os.stat(name, dir_fd=directory, follow_symlinks=False)
                    if stat.S_ISLNK(info.st_mode):
                        require(relative in links and info.st_uid == self.owner_uid and info.st_nlink == 1,
                                'SERIAL_TRANSITION_SOURCE_LINK_UNPROVEN')
                        target = os.readlink(name, dir_fd=directory)
                        require(target == original_source_root + '/' + links[relative],
                                'SERIAL_TRANSITION_SOURCE_LINK_CHANGED')
                        with self.parent(target + '/.link-target-boundary'):
                            pass  # The fixed canonical component directory is protected.
                        require(_stamp(info) == _stamp(os.stat(name, dir_fd=directory, follow_symlinks=False))
                                and os.readlink(name, dir_fd=directory) == target,
                                'SERIAL_TRANSITION_SOURCE_LINK_CHANGED')
                        total_bytes += len(target.encode('utf-8'))
                        require(len(rows) < MAX_SOURCE_FILES and total_bytes <= MAX_SOURCE_BYTES,
                                'SERIAL_TRANSITION_SOURCE_LIMIT')
                        rows.append((relative.encode(), f'{relative}\0symlink\0{sha(target.encode())}\n'.encode()))
                        observed_links.add(relative)
                    elif stat.S_ISDIR(info.st_mode):
                        child = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                                        dir_fd=directory)
                        try:
                            self._directory(os.fstat(child))
                            visit(child, relative + '/')
                            require(_stamp(info) == _stamp(os.fstat(child)),
                                    'SERIAL_TRANSITION_SOURCE_CHANGED')
                        finally:
                            os.close(child)
                    else:
                        # Source blobs share the bounded tree budget. The small
                        # default read limit remains for protected control files.
                        require(info.st_size <= MAX_SOURCE_BYTES - total_bytes,
                                'SERIAL_TRANSITION_SOURCE_LIMIT')
                        raw = self.read(logical + '/' + relative, allow_empty=True,
                                        max_bytes=MAX_SOURCE_BYTES - total_bytes)
                        total_bytes += len(raw)
                        require(len(rows) < MAX_SOURCE_FILES and total_bytes <= MAX_SOURCE_BYTES,
                                'SERIAL_TRANSITION_SOURCE_LIMIT')
                        require(_stamp(info) == _stamp(os.stat(name, dir_fd=directory, follow_symlinks=False)),
                                'SERIAL_TRANSITION_SOURCE_CHANGED')
                        rows.append((relative.encode(), f'{relative}\0{info.st_mode & 0o777:o}\0{sha(raw)}\n'.encode()))
                require(before == _stamp(os.fstat(directory)), 'SERIAL_TRANSITION_SOURCE_CHANGED')
            visit(root, '')
        require(observed_links == set(links), 'SERIAL_TRANSITION_SOURCE_LINK_MISSING')
        require(rows, 'SERIAL_TRANSITION_SOURCE_EMPTY')
        return sha(b''.join(row for _, row in sorted(rows)))


def git_tree_identity(files, logical, *, aliases=None, generated=None):
    """Verify every original Git blob, including large historical fixtures.

    Installed .relay-source.json, explicitly configured compatibility links and
    exact caller-proven generated projections are installation metadata.
    """
    aliases = {} if aliases is None else aliases
    generated = {} if generated is None else generated
    tree, total, count = {}, 0, 0

    def object_id(kind, raw):
        return hashlib.sha1(kind.encode() + b' ' + str(len(raw)).encode() + b'\0' + raw).digest()

    def add(name, mode, raw):
        current = tree
        parts = name.split('/')
        for part in parts[:-1]:
            current = current.setdefault(part, {})
        current[parts[-1]] = (mode, object_id('blob', raw))

    observed_aliases = set()
    observed_generated = set()
    with files.parent(logical + '/.git-tree-boundary') as (root, _):
        def visit(directory, prefix):
            nonlocal total, count
            before = _stamp(os.fstat(directory))
            for name in os.listdir(directory):
                relative = prefix + name
                info = os.stat(name, dir_fd=directory, follow_symlinks=False)
                if relative == '.relay-source.json':
                    files.read(logical + '/' + relative)
                elif relative in generated:
                    require(stat.S_IMODE(info.st_mode) == 0o644
                            and files.read(logical + '/' + relative) == generated[relative],
                            'INSTALLED_SOURCE_GENERATED_UNPROVEN')
                    observed_generated.add(relative)
                elif relative in aliases:
                    require(stat.S_ISLNK(info.st_mode) and info.st_uid == files.owner_uid
                            and os.readlink(name, dir_fd=directory) == aliases[relative],
                            'INSTALLED_SOURCE_ALIAS_UNPROVEN')
                    observed_aliases.add(relative)
                elif stat.S_ISDIR(info.st_mode):
                    child = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=directory)
                    try:
                        files._directory(os.fstat(child))
                        visit(child, relative + '/')
                        require(_stamp(info) == _stamp(os.fstat(child)), 'INSTALLED_SOURCE_CHANGED')
                    finally:
                        os.close(child)
                else:
                    raw = files.read(logical + '/' + relative, allow_empty=True,
                                     max_bytes=MAX_SOURCE_BYTES - total)
                    total += len(raw)
                    count += 1
                    require(total <= MAX_SOURCE_BYTES and count <= MAX_SOURCE_FILES, 'INSTALLED_SOURCE_LIMIT')
                    add(relative, '100755' if info.st_mode & 0o111 else '100644', raw)
                require(_stamp(info) == _stamp(os.stat(name, dir_fd=directory, follow_symlinks=False)),
                        'INSTALLED_SOURCE_CHANGED')
            require(before == _stamp(os.fstat(directory)), 'INSTALLED_SOURCE_CHANGED')
        visit(root, '')
    require(count and observed_aliases == set(aliases) and observed_generated == set(generated),
            'INSTALLED_SOURCE_INCOMPLETE')

    def digest(directory):
        rows = []
        for name, value in directory.items():
            folder = isinstance(value, dict)
            mode, identity = ('40000', digest(value)) if folder else value
            rows.append(((name + ('/' if folder else '')).encode(),
                         mode.encode() + b' ' + name.encode() + b'\0' + identity))
        return object_id('tree', b''.join(raw for _, raw in sorted(rows)))
    return digest(tree).hex()



def protected_read(path, *, limit=1024 * 1024, owner_uid=0, boundary=Path('/')):
    path = Path(path)
    for parent in path.parents:
        info = parent.lstat()
        require(stat.S_ISDIR(info.st_mode) and info.st_uid == owner_uid and not info.st_mode & 0o022,
                'SOURCE_UPGRADE_PARENT_UNSAFE')
        if parent == boundary:
            break
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, 'rb') as stream:
        before = os.fstat(stream.fileno())
        require(stat.S_ISREG(before.st_mode) and before.st_uid == owner_uid
                and not before.st_mode & 0o022 and before.st_nlink == 1 and before.st_size <= limit,
                'SOURCE_UPGRADE_FILE_UNSAFE')
        raw = stream.read(limit + 1)
        require(len(raw) == before.st_size and file_stamp(os.fstat(stream.fileno())) == file_stamp(before),
                'SOURCE_UPGRADE_FILE_MOVED')
    require(file_stamp(path.lstat()) == file_stamp(before), 'SOURCE_UPGRADE_FILE_MOVED')
    return raw, file_stamp(before)

def file_stamp(info):
    return [info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid,
            info.st_nlink, info.st_size, info.st_mtime_ns, info.st_ctime_ns]

def require_unchanged_pool_plan(plan):
    require(plan.get('status') == 'PASS' and not plan['createParents'] and bool(plan['members']) and all(
        not row['createDirectories'] and not row['installPackage']
        and not row['installUnit'] and not row['retiring'] for row in plan['members'].values()),
        'SOURCE_UPGRADE_POOL_RECONCILIATION_REQUIRED')
