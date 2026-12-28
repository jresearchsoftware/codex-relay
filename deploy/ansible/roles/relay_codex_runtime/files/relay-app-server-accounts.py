"""Prepare installation-owned NSS copies before the dedicated service starts.

Never replace a source pinned by a live service. Neighbors and external account
tools can replace host NSS files without unlinking this service's source files.
"""
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile

NAMES = ('passwd', 'group')


def require(value):
    if not value:
        raise ValueError('APP_SERVER_ACCOUNTS_UNSAFE')


def refresh(destination, *, source=Path('/etc'), in_use=False, owner_uid=0):
    destination = Path(destination)
    if in_use:
        return False
    for parent in [*reversed(destination.parents), destination]:
        info = parent.lstat()
        require(stat.S_ISDIR(info.st_mode) and info.st_uid == owner_uid and not info.st_mode & 0o022)
    rows = {}
    for name in NAMES:
        with (source / name).open('rb') as stream:
            before = os.fstat(stream.fileno())
            require(stat.S_ISREG(before.st_mode))
            content = stream.read()
            after = os.fstat(stream.fileno())
        stamp = lambda value: (value.st_dev, value.st_ino, value.st_size, value.st_mtime_ns, value.st_ctime_ns)
        require(stamp(before) == stamp(after) == stamp((source / name).stat()))
        rows[name] = (content, before.st_uid, before.st_gid, (stat.S_IMODE(before.st_mode) & 0o444) | 0o200)
    changed = False
    for name, (content, uid, gid, mode) in rows.items():
        path = destination / name
        if path.exists() or path.is_symlink():
            info = path.lstat()
            require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and not info.st_mode & 0o022)
            if (path.read_bytes(), info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode)) == (content, uid, gid, mode):
                continue
        descriptor, temporary = tempfile.mkstemp(prefix='.' + name, dir=destination)
        try:
            with os.fdopen(descriptor, 'wb') as stream:
                stream.write(content)
                os.fchown(stream.fileno(), uid, gid)
                os.fchmod(stream.fileno(), mode)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)
        changed = True
    descriptor = os.open(destination, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
    return changed


def main():
    try:
        require(os.geteuid() == 0 and len(sys.argv) == 3)
        destination, unit = Path(sys.argv[1]), sys.argv[2]
        require(destination.is_absolute() and '..' not in destination.parts and
                re.fullmatch('[a-zA-Z0-9_.@-]+[.]service', unit))
        result = subprocess.run(['/bin/systemctl', 'show', unit, '-p', 'MainPID', '--value'],
                                check=True, capture_output=True, timeout=10)
        pid = result.stdout.decode().strip()
        require(re.fullmatch('[0-9]+', pid))
        changed = refresh(destination, in_use=pid != '0')
        print('APP_SERVER_ACCOUNTS_UPDATED' if changed else 'APP_SERVER_ACCOUNTS_UNCHANGED')
    except (OSError, ValueError, subprocess.SubprocessError):
        print('APP_SERVER_ACCOUNTS_UNPROVEN', file=sys.stderr)
        raise SystemExit(1)


if __name__ == '__main__':
    main()
