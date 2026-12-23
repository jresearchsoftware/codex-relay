"""Compose native managed policy without weakening inherited host clauses.

This install-time serializer has no runtime policy interpretation. Native Codex
remains the authority for the complete requirements schema and enforcement.
"""
import datetime
import json
import math
import os
from pathlib import Path
import stat
import sys
import tempfile
import tomllib


def toml_value(value):
    if isinstance(value, dict):
        return '{' + ', '.join(json.dumps(key, ensure_ascii=False) + ' = ' + toml_value(item)
                               for key, item in value.items()) + '}'
    if isinstance(value, list):
        return '[' + ', '.join(toml_value(item) for item in value) + ']'
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, bool):
        return 'true' if value else 'false'
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return ('nan' if math.isnan(value) else 'inf' if value > 0 else '-inf') if not math.isfinite(value) else repr(value)
    if isinstance(value, (datetime.datetime, datetime.date, datetime.time)):
        return value.isoformat()
    raise ValueError('APP_SERVER_REQUIREMENTS_VALUE_INVALID')


def compose(existing, addition):
    base, selected = tomllib.loads(existing), tomllib.loads(addition)
    profile = selected['default_permissions']
    # Full access cannot enforce host filesystem denials. Retain the host's
    # requirements and refuse installation if they exclude the selected policy.
    if ('default_permissions' in base and base['default_permissions'] != profile
            or 'allowed_permission_profiles' in base and
            (not isinstance(base['allowed_permission_profiles'], dict)
             or base['allowed_permission_profiles'].get(profile) is not True)):
        raise ValueError('APP_SERVER_REQUIREMENTS_HOST_POLICY_CONFLICT')
    modes = base.get('allowed_sandbox_modes', ['danger-full-access'])
    profiles = base.get('permissions', {})
    if not isinstance(profiles, dict):
        raise ValueError('APP_SERVER_REQUIREMENTS_INVALID')
    filesystem = profiles.get('filesystem', {})
    if not isinstance(filesystem, dict):
        raise ValueError('APP_SERVER_REQUIREMENTS_INVALID')
    denied = filesystem.get('deny_read', [])
    if (not isinstance(denied, list) or not isinstance(modes, list)
            or any(not isinstance(value, str) for value in [*denied, *modes])):
        raise ValueError('APP_SERVER_REQUIREMENTS_INVALID')
    if denied or 'danger-full-access' not in modes:
        raise ValueError('APP_SERVER_REQUIREMENTS_HOST_POLICY_CONFLICT')
    result = base
    result['default_permissions'] = profile
    result.setdefault('allowed_permission_profiles', selected['allowed_permission_profiles'])
    # Keep native administrator integration policy unchanged, including the
    # distinction between an absent MCP allowlist and an explicitly empty one.
    rendered = '\n'.join(json.dumps(key, ensure_ascii=False) + ' = ' + toml_value(value)
                         for key, value in result.items()) + '\n'
    if tomllib.loads(rendered) != result:
        raise ValueError('APP_SERVER_REQUIREMENTS_SERIALIZATION_INVALID')
    return rendered


def install(source, destination, addition, *, check=False):
    source, destination = Path(source), Path(destination)
    existing = ''
    if source.exists() or source.is_symlink():
        info = source.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
            raise ValueError('APP_SERVER_HOST_REQUIREMENTS_UNSAFE')
        existing = source.read_text()
    content = compose(existing, addition)
    if check and not destination.parent.exists():
        return True
    parent = destination.parent.lstat()
    if not stat.S_ISDIR(parent.st_mode) or parent.st_uid != 0 or parent.st_mode & 0o077:
        raise ValueError('APP_SERVER_REQUIREMENTS_DESTINATION_UNSAFE')
    if destination.exists() or destination.is_symlink():
        info = destination.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
            raise ValueError('APP_SERVER_REQUIREMENTS_DESTINATION_UNSAFE')
        if (destination.read_text() == content and info.st_gid == 0
                and stat.S_IMODE(info.st_mode) == 0o644):
            return False
    if check:
        return True
    descriptor, temporary = tempfile.mkstemp(prefix='.requirements-', dir=destination.parent)
    try:
        with os.fdopen(descriptor, 'w') as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, 0o644)
        os.replace(temporary, destination)
    finally:
        Path(temporary).unlink(missing_ok=True)
    return True


if __name__ == '__main__':
    try:
        if len(sys.argv) != 4 or sys.argv[3] not in ['check', 'install'] or os.geteuid() != 0:
            raise ValueError('APP_SERVER_REQUIREMENTS_INSTALL_INVALID')
        checking = sys.argv[3] == 'check'
        changed = install(sys.argv[1], sys.argv[2], sys.stdin.read(), check=checking)
        print(('APP_SERVER_REQUIREMENTS_CHANGE_REQUIRED' if checking else 'APP_SERVER_REQUIREMENTS_UPDATED')
              if changed else 'APP_SERVER_REQUIREMENTS_UNCHANGED')
    except (OSError, ValueError, KeyError, TypeError) as error:
        message = str(error)
        print(message if message.startswith('APP_SERVER_') and message.replace('_', '').isalnum()
              else 'APP_SERVER_REQUIREMENTS_INSTALL_FAILED', file=sys.stderr)
        raise SystemExit(1)
