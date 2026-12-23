"""Compose native managed policy without weakening inherited host clauses.

This install-time serializer has no runtime policy interpretation. Native Codex
remains the authority for the complete requirements schema and enforcement.
"""
import copy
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


def project_metadata_permissions(project_roots):
    """Grant only real common stores of the configured Standard projects."""
    permissions = {}
    for root in project_roots:
        project = Path(root)
        if (not project.is_absolute() or str(project) != root or root.startswith('//')
                or project == Path('/') or '..' in project.parts
                or any(char in root for char in '*?[]{}\\')):
            raise ValueError('APP_SERVER_PROJECT_GIT_PATH_INVALID')
        common = project / '.git'
        if (common.resolve() != common or not common.is_dir()
                or any(not (common / name).is_file() or (common / name).is_symlink()
                       for name in ('HEAD', 'config'))):
            raise ValueError('APP_SERVER_PROJECT_GIT_DIRECTORY_UNSAFE')
        permissions[str(common)] = 'read'
        # Git uses worktrees/<id> for each linked worktree's HEAD, index and
        # FETCH_HEAD. Common HEAD, index, config and hooks stay read-only.
        for name in ('objects', 'refs', 'logs/refs', 'worktrees'):
            directory = common / name
            if (directory.resolve() != directory
                    or directory.exists() and not directory.is_dir()
                    or name in ('objects', 'refs') and not directory.is_dir()):
                raise ValueError('APP_SERVER_PROJECT_GIT_DIRECTORY_UNSAFE')
            permissions[str(directory)] = 'write'
    return permissions


def compose(existing, addition, *, project_roots=()):
    base, selected = tomllib.loads(existing), tomllib.loads(addition)
    # Requirements are stronger than instance/user defaults. A preexisting host
    # default or profile allowlist must already permit this exact managed route;
    # adding it to a restrictive owner list would silently broaden that policy.
    if ('default_permissions' in base and base['default_permissions'] != selected['default_permissions']
            or 'allowed_permission_profiles' in base and
            (not isinstance(base['allowed_permission_profiles'], dict)
             or base['allowed_permission_profiles'].get('relay-developer') is not True)):
        raise ValueError('APP_SERVER_REQUIREMENTS_HOST_POLICY_CONFLICT')
    profile = selected['permissions']['relay-developer']
    profile['filesystem'].update(project_metadata_permissions(project_roots))
    profiles = base.setdefault('permissions', {})
    if not isinstance(profiles, dict):
        raise ValueError('APP_SERVER_REQUIREMENTS_INVALID')
    if 'relay-developer' in profiles and profiles['relay-developer'] != profile:
        # An existing native profile may carry a different owner policy. Do not
        # silently replace it or pretend that a general dictionary merge is a
        # correct intersection of native filesystem/network permissions.
        raise ValueError('APP_SERVER_REQUIREMENTS_PROFILE_CONFLICT')
    result = copy.deepcopy(base)
    result['default_permissions'] = selected['default_permissions']
    result.setdefault('allowed_permission_profiles', selected['allowed_permission_profiles'])
    result['permissions']['relay-developer'] = profile
    # Native requirements define mandatory filesystem denials as an additive
    # union. Preserve the administrator's order and every existing restriction.
    filesystem = result['permissions'].setdefault('filesystem', {})
    if not isinstance(filesystem, dict):
        raise ValueError('APP_SERVER_REQUIREMENTS_INVALID')
    denied = filesystem.setdefault('deny_read', [])
    required = selected['permissions'].get('filesystem', {}).get('deny_read', [])
    if (not isinstance(denied, list) or not isinstance(required, list)
            or any(not isinstance(path, str) for path in [*denied, *required])):
        raise ValueError('APP_SERVER_REQUIREMENTS_INVALID')
    for path in required:
        if path not in denied:
            denied.append(path)
    # Keep native administrator integration policy unchanged, including the
    # distinction between an absent MCP allowlist and an explicitly empty one.
    rendered = '\n'.join(json.dumps(key, ensure_ascii=False) + ' = ' + toml_value(value)
                         for key, value in result.items()) + '\n'
    if tomllib.loads(rendered) != result:
        raise ValueError('APP_SERVER_REQUIREMENTS_SERIALIZATION_INVALID')
    return rendered


def install(source, destination, addition, *, check=False, project_roots=()):
    source, destination = Path(source), Path(destination)
    existing = ''
    if source.exists() or source.is_symlink():
        info = source.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
            raise ValueError('APP_SERVER_HOST_REQUIREMENTS_UNSAFE')
        existing = source.read_text()
    content = compose(existing, addition, project_roots=project_roots)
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
        if len(sys.argv) != 5 or sys.argv[3] not in ['check', 'install'] or os.geteuid() != 0:
            raise ValueError('APP_SERVER_REQUIREMENTS_INSTALL_INVALID')
        checking = sys.argv[3] == 'check'
        project_roots = json.loads(sys.argv[4])
        if not isinstance(project_roots, list) or not all(isinstance(root, str) for root in project_roots):
            raise ValueError('APP_SERVER_PROJECT_GIT_PATH_INVALID')
        changed = install(sys.argv[1], sys.argv[2], sys.stdin.read(), check=checking, project_roots=project_roots)
        print(('APP_SERVER_REQUIREMENTS_CHANGE_REQUIRED' if checking else 'APP_SERVER_REQUIREMENTS_UPDATED')
              if changed else 'APP_SERVER_REQUIREMENTS_UNCHANGED')
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as error:
        message = str(error)
        print(message if message.startswith('APP_SERVER_') and message.replace('_', '').isalnum()
              else 'APP_SERVER_REQUIREMENTS_INSTALL_FAILED', file=sys.stderr)
        raise SystemExit(1)
