"""Installation-owned Native broker provisioning, invoked by ordinary Apply.

No credentials are returned. The shared dispatcher is an immutable v1 interface;
each installation owns its descriptor, exact runtime, units, group and state.
"""
import argparse
import fcntl
import grp
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import shutil
import socket
import stat
import subprocess
import sys
import tempfile

FILES = ['deploy/native-github/client.mjs', 'deploy/native-github/protocol.mjs',
         'deploy/native-github/broker.mjs', 'deploy/native-github/github-app-auth.mjs']
LEGACY_LAUNCHER = b'#!/bin/sh\nexec /usr/bin/node /opt/codex-relay-native-github/deploy/native-github/client.mjs "$@"\n'
# Accepted 36984fb8 runtime closure of the separately installed broker. Its
# files stay in place during adoption, so bounded rollback needs no download.
# Keep this independent of FILES: the historical broker imports its original
# Controller path, whereas the managed broker has no Controller dependency.
LEGACY_FILES = {
    'deploy/native-github/client.mjs': 'bc120f8acad2a432a0d280ad031a2a29a10ea5ef1721a1d9cecf617b041910e7',
    'deploy/native-github/protocol.mjs': '217b4503b065d5aeeae139ccebf8aa41ba7ebe224b32428fb2e8e05e4c7e4636',
    'deploy/native-github/broker.mjs': '5bc979d8567a35967992d9c9c91385e3e24b88a3e08d3d0ac15a6eb8ebae8cc4',
    'controller/src/github-app-auth.mjs': 'afa35553f7c043e20898ed9e24ac7934ef923f5d825a50b1373f0e2170eddee5'}


def require(value, code='OWNERSHIP_CONFLICT'):
    if not value:
        raise ValueError('NATIVE_GITHUB_' + code)


def protected(path, directory=False):
    info = path.lstat()
    require(info.st_uid == 0 and not info.st_mode & 0o022 and
            (stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode)))
    return info


def safe_parents(path):
    for parent in reversed(path.parents):
        if parent.exists():
            protected(parent, directory=True)


def write(path, content, mode=0o644):
    safe_parents(path)
    if path.exists() or path.is_symlink():
        info = protected(path)
        if path.read_bytes() == content and stat.S_IMODE(info.st_mode) == mode:
            return False
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix='.' + path.name, dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            os.fchmod(stream.fileno(), mode)
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return True


def encoded(value):
    return (json.dumps(value, sort_keys=True, indent=2) + '\n').encode()


def systemctl(*args):
    return subprocess.run(['/bin/systemctl', *args], check=True, capture_output=True, timeout=70)


class Installation:
    def __init__(self, payload, root=Path('/'), inspect_existing=True):
        self.p = payload
        self.root = root
        self.ns = payload['namespace']
        require(re.fullmatch(r'[a-z][a-z0-9-]{0,30}', self.ns) is not None, 'INSTANCE_INVALID')
        require(re.fullmatch('[a-f0-9]{40}', payload['revision']) is not None, 'REVISION_INVALID')
        require(all(type(payload.get(key, False)) is bool for key in ['enabled', 'default', 'adoptLegacy']),
                'CONFIGURATION_INVALID')
        require(isinstance(payload.get('users', []), list) and all(
            isinstance(name, str) and re.fullmatch('[a-z_][a-z0-9_-]{0,30}', name)
            for name in payload.get('users', [])), 'CONFIGURATION_INVALID')
        self.source = Path(payload['source'])
        # A dot is outside the installation namespace alphabet. The shared
        # public registry must never become another installation's config root.
        self.registry = self.path('/etc/codex-relay-native-github.d')
        self.descriptor = self.registry / 'instances' / (self.ns + '.json')
        self.launcher = self.path('/usr/local/bin/relay-native-github')
        # Reuse the ordinary sealed release closure. This keeps source-only
        # promotion and full Apply under the same artifact owner and revision.
        self.runtime = self.path('/opt/' + self.ns + '/releases/' + payload['revision'] + '/reviewed-source')
        self.config = self.path('/etc/' + self.ns + '/native-github/config.json')
        self.state = self.path('/var/lib/' + self.ns + '/native-github')
        self.group = 'relay-ngh-' + hashlib.sha256(self.ns.encode()).hexdigest()[:12]
        self.socket = '/run/' + self.ns + '-native-github-broker.sock'
        self.unit = self.ns + '-native-github-broker'
        self.legacy = False
        self.rolled_back = False
        if inspect_existing and self.descriptor.exists():
            protected(self.descriptor)
            previous = json.loads(self.descriptor.read_bytes())
            require(previous.get('instance') == self.ns and previous.get('schemaVersion') == 1)
            self.legacy = previous.get('ownsLegacy') is True
            self.rolled_back = previous.get('legacyRuntime') is True
            require(not self.references_legacy(previous) or self.legacy, 'LEGACY_OWNERSHIP_CONFLICT')
            require(type(previous.get('enabled')) is bool and type(previous.get('ownsLegacy')) is bool and
                    type(previous.get('legacyRuntime', False)) is bool, 'INSTANCE_INVALID')
            require(previous.get('socket') == self.socket, 'INSTANCE_LAYOUT_CONFLICT')
            if self.rolled_back:
                require(previous.get('client') == str(self.legacy_runtime() / FILES[0]) and
                        previous.get('clientState') == str(self.legacy_runtime() / 'client-state') and
                        previous.get('revision') == 'legacy-runtime-content-verified', 'INSTANCE_LAYOUT_CONFLICT')
            else:
                prior_revision = previous.get('revision', '')
                require(isinstance(prior_revision, str) and re.fullmatch('[a-f0-9]{40}', prior_revision),
                        'INSTANCE_LAYOUT_CONFLICT')
                prior = self.path('/opt/' + self.ns + '/releases/' + prior_revision + '/reviewed-source')
                require(previous.get('client') == str(prior / FILES[0]) and previous.get('clientState') ==
                        str(self.path('/opt/' + self.ns + '/native-github/client-state')), 'INSTANCE_LAYOUT_CONFLICT')
            require(not self.legacy or payload.get('adoptLegacy'), 'LEGACY_ADOPTION_REQUIRED')
        if inspect_existing and (self.legacy or payload.get('adoptLegacy')):
            self.legacy_owner(require_owned=self.legacy)

    def path(self, path):
        return self.root / path.lstrip('/')

    def references_legacy(self, entry):
        return (entry.get('ownsLegacy') is True or entry.get('legacyRuntime') is True or
                entry.get('client') == str(self.legacy_runtime() / FILES[0]))

    def legacy_owner(self, require_owned=False):
        """The lifecycle lock serializes the exclusive retained-resource claim."""
        owned = False
        for path in (self.registry / 'instances').glob('*.json'):
            safe_parents(path)
            protected(path)
            entry = json.loads(path.read_bytes())
            require(entry.get('schemaVersion') == 1 and entry.get('instance') == path.stem,
                    'LEGACY_OWNERSHIP_CONFLICT')
            if self.references_legacy(entry):
                require(path == self.descriptor and entry.get('ownsLegacy') is True,
                        'LEGACY_OWNERSHIP_CONFLICT')
                owned = True
        require(not require_owned or owned, 'LEGACY_OWNERSHIP_CONFLICT')
        return owned

    def legacy_runtime(self):
        return self.path('/opt/codex-relay-native-github')

    def legacy_preflight(self):
        """Only an explicitly selected installation can adopt the known layout."""
        if self.legacy or self.p.get('adoptLegacy'):
            self.legacy_owner(require_owned=self.legacy)
        if not self.launcher.exists():
            require(not self.p.get('adoptLegacy') and not self.path('/etc/codex-relay-native-github.json').exists() and
                    not self.path('/etc/systemd/system/codex-relay-native-github.socket').exists(),
                    'LEGACY_ADOPTION_REQUIRED')
            return False
        protected(self.launcher)
        current = self.launcher.read_bytes()
        desired = (self.source / 'deploy/native-github/relay-native-github').read_bytes()
        if current == desired and not self.rolled_back:
            require(not self.p.get('adoptLegacy') or self.legacy, 'LEGACY_ADOPTION_REQUIRED')
            return False
        require(current == LEGACY_LAUNCHER or current == desired and self.rolled_back)
        require(self.p.get('adoptLegacy'),
                'LEGACY_ADOPTION_REQUIRED')
        require(self.legacy or not self.descriptor.exists() and not list((self.registry / 'instances').glob('*.json')))
        self.verify_legacy_runtime()
        for suffix in ['socket', 'service']:
            path = self.path('/etc/systemd/system/codex-relay-native-github.' + suffix)
            protected(path)
            require(path.read_bytes() == (self.source / ('deploy/native-github/codex-relay-native-github.' + suffix)).read_bytes())
        legacy_config = self.path('/etc/codex-relay-native-github.json')
        require(stat.S_IMODE(protected(legacy_config).st_mode) == 0o600)
        require(json.loads(legacy_config.read_bytes()) == self.p['apps'], 'LEGACY_CONFIGURATION_CONFLICT')
        if not self.rolled_back:
            protected(self.path('/var/lib/codex-relay-native-github'), directory=True)
        self.legacy = True
        return True

    def verify_legacy_runtime(self):
        for name, digest in LEGACY_FILES.items():
            path = self.path('/opt/codex-relay-native-github') / name
            safe_parents(path)
            protected(path)
            require(hashlib.sha256(path.read_bytes()).hexdigest() == digest, 'LEGACY_RUNTIME_CONFLICT')

    def legacy_adoption_ready(self):
        """Read dynamic adoption evidence before preview success or effects."""
        old_state = self.state if self.rolled_back else self.path('/var/lib/codex-relay-native-github')
        safe_parents(old_state)
        protected(old_state, directory=True)
        # Path.glob suppresses some enumeration errors. Missing/unreadable
        # required evidence must not look like an empty retirement store.
        with os.scandir(old_state) as records:
            require(not any('.lease' in entry.name for entry in records),
                    'LEGACY_COMMANDS_OR_RETIREMENT_PENDING')
        if not self.rolled_back:
            old_group = grp.getgrnam('codex-relay-native-github')
            accounts = pwd.getpwall()
            # NSS may return an empty enumeration instead of raising when its
            # account source is unreadable. A running installation has accounts;
            # an unknown primary-membership set cannot establish safe adoption.
            require(bool(accounts), 'LEGACY_MEMBERSHIP_UNPROVEN')
            members = set(old_group.gr_mem) | {user.pw_name for user in accounts
                                               if user.pw_gid == old_group.gr_gid}
            require(members <= set(self.p.get('users', [])),
                    'LEGACY_MEMBERSHIP_SELECTION_REQUIRED')

    def units(self, legacy_runtime=False):
        runtime = self.legacy_runtime() if legacy_runtime else self.runtime
        revision = 'legacy-runtime-content-verified' if legacy_runtime else self.p['revision']
        service = f'''[Unit]
Description=Relay Native GitHub broker ({self.ns})
Requires={self.unit}.socket
After={self.unit}.socket

[Service]
ExecStart=/usr/bin/node {runtime}/deploy/native-github/broker.mjs {self.config}
Environment=RELAY_NATIVE_GITHUB_REVISION={revision}
StateDirectory={self.state.relative_to(self.path('/var/lib'))}
StateDirectoryMode=0700
UMask=0077
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
LimitCORE=0
# The caller bounds its wait; systemd keeps a timed-out caller's drain alive
# until credentialed commands finish or reach their existing token expiry.
TimeoutStopSec=infinity
SendSIGKILL=no
'''
        socket = f'''[Unit]
Description=Relay Native GitHub socket ({self.ns})

[Socket]
ListenStream={self.socket}
SocketUser=root
SocketGroup={self.group}
SocketMode=0660
RemoveOnStop=yes

[Install]
WantedBy=sockets.target
'''
        return {self.path('/etc/systemd/system/' + self.unit + '.service'): service.encode(),
                self.path('/etc/systemd/system/' + self.unit + '.socket'): socket.encode()}

    def binding(self):
        return {'schemaVersion': 1, 'instance': self.ns, 'enabled': self.p.get('enabled', False),
                'client': str(self.runtime / 'deploy/native-github/client.mjs'), 'socket': self.socket,
                'clientState': str(self.path('/opt/' + self.ns + '/native-github/client-state')),
                'revision': self.p['revision'], 'ownsLegacy': self.legacy}

    def desired_files(self):
        files = {self.runtime / name: ((self.source / name).read_bytes(), 0o644) for name in FILES}
        files.update({path: (content, 0o644) for path, content in self.units().items()})
        files[self.descriptor] = (encoded(self.binding()), 0o644)
        if self.p.get('enabled'):
            files[self.config] = (encoded(self.p['apps']), 0o600)
        return files

    def public_directories(self):
        client = self.path('/opt/' + self.ns + '/native-github')
        return [self.registry, self.registry / 'instances', client, client / 'client-state']

    def public_metadata_changed(self):
        changed = False
        for directory in self.public_directories():
            safe_parents(directory / 'placeholder')
            if directory.exists() or directory.is_symlink():
                changed |= stat.S_IMODE(protected(directory, directory=True).st_mode) != 0o755
            else:
                changed = True
        return changed

    def normalize_public_directory(self, directory):
        # These four paths contain only public selection/client metadata. Never
        # normalize arbitrary ancestors or secret configuration/revocation state.
        require(directory in self.public_directories(), 'PUBLIC_METADATA_PATH_INVALID')
        safe_parents(directory / 'placeholder')
        directory.mkdir(mode=0o755, exist_ok=True)
        before = protected(directory, directory=True)
        if stat.S_IMODE(before.st_mode) != 0o755:
            descriptor = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                opened = os.fstat(descriptor)
                require((opened.st_dev, opened.st_ino, opened.st_uid, opened.st_gid, opened.st_mode) ==
                        (before.st_dev, before.st_ino, before.st_uid, before.st_gid, before.st_mode))
                os.fchmod(descriptor, 0o755)
                require((directory.lstat().st_dev, directory.lstat().st_ino) == (opened.st_dev, opened.st_ino))
            finally:
                os.close(descriptor)

    def reconcile(self, check=False):
        if check and not self.source.is_dir():
            return {'changed': True, 'instance': self.ns, 'planned': True,
                    'runtimeMaterialized': False}
        adopting = self.legacy_preflight()
        if not self.descriptor.exists():
            require(not any(path.exists() or path.is_symlink() for path in [*self.units(), self.config]),
                    'OWNERSHIP_CONFLICT')
        default = self.registry / 'default'
        if default.exists() or default.is_symlink():
            protected(default)
        if self.p.get('default'):
            if default.exists():
                protected(default)
                require(default.read_text().strip() == self.ns, 'DEFAULT_OWNERSHIP_CONFLICT')
        for name in FILES + ['deploy/native-github/relay-native-github']:
            safe_parents(self.source / name)
            protected(self.source / name)
        desired = self.desired_files()
        for path in desired:
            safe_parents(path)
            if path.exists() or path.is_symlink():
                protected(path)
        files_changed = any(not path.exists() or
            path.read_bytes() != content or stat.S_IMODE(path.stat().st_mode) != mode
            for path, (content, mode) in desired.items())
        public_changed = self.public_metadata_changed()
        changed = adopting or self.default_changed() or not self.launcher.exists() or files_changed or public_changed
        if adopting:
            # Execution calls this again under the lifecycle lock; a successful
            # earlier preview grants no lease or group-membership exemption.
            self.legacy_adoption_ready()
        if check:
            # A preview can plan unmaterialized/changed files. When they match,
            # use the same live verifier as Apply, without repairing drift.
            # Public post-check already refuses any nonzero Ansible change recap.
            if not changed:
                try:
                    self.verify()
                except (OSError, ValueError, KeyError, subprocess.SubprocessError):
                    changed = True
            return {'changed': changed, 'instance': self.ns, 'planned': True}
        # Retained lease records are never discarded, including on disablement.
        # Old brokers cannot drain safely: adoption waits for all old commands
        # and cleanup obligations before touching their socket or process.
        if adopting:
            if not self.descriptor.exists():
                # Persist the owner before effects; a failed adoption can only
                # be resumed by this namespace, even before dispatcher install.
                for directory in self.public_directories()[:2]:
                    self.normalize_public_directory(directory)
                write(self.descriptor, encoded(self.binding()))
            self.legacy_owner(require_owned=True)
            backup = self.path('/etc/' + self.ns + '/native-github/legacy')
            for suffix in ['socket', 'service']:
                old = self.path('/etc/systemd/system/codex-relay-native-github.' + suffix)
                write(backup / old.name, old.read_bytes())
            write(backup / 'relay-native-github', LEGACY_LAUNCHER, 0o755)
            old_unit = self.unit if self.rolled_back else 'codex-relay-native-github'
            systemctl('disable', '--now', old_unit + '.socket')
            systemctl('stop', old_unit + '.service')
        elif files_changed or not self.p.get('enabled'):
            # Stop through the previous unit before replacing its selected code.
            if self.path('/etc/systemd/system/' + self.unit + '.socket').exists():
                systemctl('stop', self.unit + '.socket', self.unit + '.service')
                require(systemctl('show', self.unit + '.service', '-p', 'MainPID', '--value').stdout.strip() == b'0',
                        'DRAIN_INCOMPLETE')
        try:
            group = grp.getgrnam(self.group)
        except KeyError:
            subprocess.run(['/usr/sbin/groupadd', '--system', self.group], check=True, capture_output=True)
            group = grp.getgrnam(self.group)
        require(group.gr_gid > 0, 'ACCESS_GROUP_CONFLICT')
        desired_members = sorted(set(self.p.get('users', []))) if self.p.get('enabled') else []
        for user in desired_members:
            pwd.getpwnam(user)
        if set(group.gr_mem) != set(desired_members):
            subprocess.run(['/usr/bin/gpasswd', '-M', ','.join(desired_members), self.group], check=True, capture_output=True)
            changed = True
        safe_parents(self.runtime / 'placeholder')
        self.runtime.mkdir(parents=True, exist_ok=True, mode=0o755)
        protected(self.runtime, directory=True)
        for directory in self.public_directories():
            self.normalize_public_directory(directory)
        safe_parents(self.state / 'placeholder')
        self.state.mkdir(parents=True, exist_ok=True, mode=0o700)
        protected(self.state, directory=True)
        require(stat.S_IMODE(self.state.stat().st_mode) == 0o700)
        for path, (content, mode) in desired.items():
            write(path, content, mode)
        # No installation may rewrite a different version of the shared command.
        # Its stable v1 bytes have no installation paths, defaults or credentials.
        write(self.launcher, (self.source / 'deploy/native-github/relay-native-github').read_bytes(), 0o755)
        if self.p.get('default'):
            changed = write(default, (self.ns + '\n').encode()) or changed
        elif default.exists() and default.read_text().strip() == self.ns:
            default.unlink()
            changed = True
        systemctl('daemon-reload')
        if self.p.get('enabled'):
            systemctl('enable', '--now', self.unit + '.socket')
            systemctl('start', self.unit + '.service')
        else:
            systemctl('disable', self.unit + '.socket')
        pending = False
        if not self.p.get('enabled'):
            pending = not self.recover()
        return {**self.verify(), 'changed': changed, 'adoptedLegacy': adopting,
                'retirementPending': pending}

    def recover(self):
        # Revocation needs the retained credential, not an enabled listener or
        # current App configuration. Never delete a record to unblock removal.
        if self.legacy:
            self.legacy_owner(require_owned=True)
        require(systemctl('show', self.unit + '.service', '-p', 'MainPID', '--value').stdout.strip() == b'0' and
                systemctl('show', self.unit + '.socket', '-p', 'ActiveState', '--value').stdout.strip() in [b'inactive', b'failed'],
                'RECOVERY_REQUIRES_DISABLED_LISTENER')
        result = subprocess.run(['/usr/bin/node', str(self.runtime / 'deploy/native-github/broker.mjs'),
                                 '--recover-only'], env={**os.environ, 'STATE_DIRECTORY': str(self.state)},
                                capture_output=True, timeout=65)
        return result.returncode == 0

    def remove(self):
        require(self.descriptor.exists(), 'INSTANCE_UNKNOWN')
        require(not self.rolled_back, 'LEGACY_ADOPTION_REQUIRED')
        if self.legacy:
            self.legacy_owner(require_owned=True)
        systemctl('disable', '--now', self.unit + '.socket')
        systemctl('stop', self.unit + '.service')
        require(systemctl('show', self.unit + '.service', '-p', 'MainPID', '--value').stdout.strip() == b'0',
                'DRAIN_INCOMPLETE')
        require(self.recover(), 'REVOCATION_PENDING')
        for path in self.units():
            protected(path)
            path.unlink()
        # Leave protected retained state, keys and unrelated group membership
        # alone. Disabled/removed instances cannot route through another broker.
        if self.legacy:
            # Retained legacy provenance keeps its exclusive owner through removal.
            write(self.descriptor, encoded({**self.binding(), 'enabled': False}))
        else:
            # Keys and revocation state remain. The owned generated config must
            # not masquerade as foreign state on the next ordinary installation.
            if self.config.exists():
                protected(self.config)
                self.config.unlink()
            self.descriptor.unlink()
        default = self.registry / 'default'
        if default.exists() and default.read_text().strip() == self.ns:
            protected(default)
            default.unlink()
        systemctl('daemon-reload')
        return {'instance': self.ns, 'removed': True, 'retirementPending': False}

    def rollback_legacy(self):
        require(self.legacy and not self.rolled_back and self.p.get('enabled'), 'LEGACY_ROLLBACK_INVALID')
        self.legacy_owner(require_owned=True)
        self.verify_legacy_runtime()
        legacy_config = self.path('/etc/codex-relay-native-github.json')
        protected(legacy_config)
        require(json.loads(legacy_config.read_bytes()) == self.p['apps'], 'LEGACY_CONFIGURATION_CONFLICT')
        backup = self.path('/etc/' + self.ns + '/native-github/legacy')
        for suffix in ['socket', 'service']:
            old = self.path('/etc/systemd/system/codex-relay-native-github.' + suffix)
            protected(old)
            require(old.read_bytes() == (backup / old.name).read_bytes())
        systemctl('disable', '--now', self.unit + '.socket')
        systemctl('stop', self.unit + '.service')
        require(systemctl('show', self.unit + '.service', '-p', 'MainPID', '--value').stdout.strip() == b'0',
                'DRAIN_INCOMPLETE')
        require(self.recover(), 'REVOCATION_PENDING')
        binding = {**self.binding(), 'legacyRuntime': True,
                   'client': str(self.legacy_runtime() / FILES[0]),
                   'clientState': str(self.legacy_runtime() / 'client-state'),
                   'revision': 'legacy-runtime-content-verified'}
        service_path = self.path('/etc/systemd/system/' + self.unit + '.service')
        write(service_path, self.units(legacy_runtime=True)[service_path])
        write(self.descriptor, encoded(binding))
        systemctl('daemon-reload')
        systemctl('enable', '--now', self.unit + '.socket')
        systemctl('start', self.unit + '.service')
        self.verify_process(self.legacy_runtime(), 'legacy-runtime-content-verified')
        # Keep the namespace's service/socket/group/state; only the selected
        # code returns to the retained legacy closure. Global old units stay off.
        return {'instance': self.ns, 'legacyRollback': True, 'runtimeContentVerified': True}

    def default_changed(self):
        default = self.registry / 'default'
        present = default.exists() or default.is_symlink()
        if present:
            protected(default)
        if self.p.get('default'):
            return not present or default.read_bytes() != (self.ns + '\n').encode()
        return present and default.read_text().strip() == self.ns

    def verify(self):
        if self.legacy:
            self.legacy_owner(require_owned=True)
        require(not self.public_metadata_changed(), 'PUBLIC_METADATA_UNPROVEN')
        for path, (content, mode) in self.desired_files().items():
            require(stat.S_IMODE(protected(path).st_mode) == mode and path.read_bytes() == content,
                    'INSTALLED_REVISION_UNPROVEN')
        require(not self.default_changed(), 'DEFAULT_SELECTION_UNPROVEN')
        group = grp.getgrnam(self.group)
        members = set(self.p.get('users', [])) if self.p.get('enabled') else set()
        require(group.gr_gid > 0 and set(group.gr_mem) == members, 'ACCESS_GROUP_UNPROVEN')
        socket = systemctl('show', self.unit + '.socket', '-p', 'ActiveState', '--value').stdout.strip()
        require(socket == (b'active' if self.p.get('enabled') else b'inactive'), 'ACTIVATION_UNPROVEN')
        self.verify_process(self.runtime, self.p['revision'])
        return {'instance': self.ns, 'revision': self.p['revision'], 'enabled': self.p.get('enabled', False),
                'verified': True}

    def verify_access(self):
        """Use each installed App client for bounded read-only repository access.

        Token issuance, permission checks and retirement remain Broker-owned.
        No credential material or repository response is returned to the caller.
        Disabled installations make no functional App-access claim.
        """
        if not self.p.get('enabled'):
            return {'writer': 'disabled', 'reviewer': 'disabled'}
        result = {}
        for role in ['writer', 'reviewer']:
            repositories = self.p['apps'][role]['repositories']
            require(bool(repositories), 'APP_REPOSITORIES_UNPROVEN')
            for repository in repositories:
                observed = subprocess.run([str(self.launcher), '--instance', self.ns, role, repository,
                    'gh', 'api', '--method', 'GET', 'repos/' + repository, '--jq', '.full_name'],
                    env={'PATH': '/usr/bin:/bin', 'HOME': '/nonexistent', 'LANG': 'C.UTF-8'},
                    capture_output=True, timeout=120)
                if observed.returncode:
                    raise ValueError('NATIVE_GITHUB_' + role.upper() + '_ACCESS_OR_RETIREMENT_UNPROVEN') from subprocess.CalledProcessError(
                        observed.returncode, 'installed-native-' + role + '-read',
                        output=observed.stdout, stderr=observed.stderr)
                require(observed.stdout.strip().lower() == repository.encode().lower(), role.upper() + '_REPOSITORY_READBACK_UNPROVEN')
            result[role] = 'verified'
        return result

    def verify_process(self, runtime, revision):
        state = systemctl('show', self.unit + '.service', '-p', 'MainPID', '--value').stdout.strip()
        require(bool(re.fullmatch(b'[1-9][0-9]*', state)) if self.p.get('enabled') else state == b'0',
                'ACTIVE_REVISION_UNPROVEN' if self.p.get('enabled') else 'DRAIN_INCOMPLETE')
        if state != b'0':
            pid = int(state)
            env = Path('/proc', str(pid), 'environ').read_bytes().split(b'\0')
            require(('RELAY_NATIVE_GITHUB_REVISION=' + revision).encode() in env,
                    'ACTIVE_REVISION_UNPROVEN')
            command = Path('/proc', str(pid), 'cmdline').read_bytes().split(b'\0')
            require(command == [b'/usr/bin/node', str(runtime / 'deploy/native-github/broker.mjs').encode(),
                                str(self.config).encode(), b''], 'ACTIVE_REVISION_UNPROVEN')
            # Do not let a read-only check activate a known stopped service by
            # connecting to its systemd socket. Probe only the verified process.
            self.probe()
            require(systemctl('show', self.unit + '.service', '-p', 'MainPID', '--value').stdout.strip() == state,
                    'ACTIVE_REVISION_UNPROVEN')

    def probe(self):
        # A deliberately invalid selector cannot issue credentials. The closed
        # diagnostic proves the selected broker loaded configuration and serves
        # this instance; systemd/process readback below proves its exact revision.
        with socket.socket(socket.AF_UNIX) as connection:
            connection.settimeout(10)
            connection.connect(str(self.path(self.socket)))
            connection.sendall(b'{}\n')
            data = b''
            while not data.endswith(b'\n') and len(data) < 8192:
                part = connection.recv(8192)
                require(bool(part), 'ACTIVATION_UNPROVEN')
                data += part
            require(json.loads(data) == {'code': 'NATIVE_GITHUB_IDENTITY_REQUIRED'}, 'ACTIVATION_UNPROVEN')


def main():
    try:
        require(os.geteuid() == 0, 'INSTALLATION_OWNER_REQUIRED')
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument('--instance')
        parser.add_argument('--action', choices=['recover', 'remove', 'rollback-legacy'])
        args = parser.parse_args()
        if args.instance is not None or args.action is not None:
            require(args.action is not None and args.instance is not None and
                    re.fullmatch('[a-z][a-z0-9-]{0,30}', args.instance), 'INSTANCE_INVALID')
            descriptor = Path('/etc/codex-relay-native-github.d/instances', args.instance + '.json')
            safe_parents(descriptor)
            protected(descriptor)
            binding = json.loads(descriptor.read_bytes())
            require(binding.get('instance') == args.instance and binding.get('schemaVersion') == 1, 'INSTANCE_INVALID')
            require(not binding.get('legacyRuntime'), 'LEGACY_ADOPTION_REQUIRED')
            config = Path('/etc', args.instance, 'native-github/config.json')
            if config.exists():
                safe_parents(config)
                protected(config)
            payload = {'namespace': args.instance, 'revision': binding['revision'], 'enabled': binding['enabled'],
                       'adoptLegacy': binding.get('ownsLegacy', False), 'action': args.action,
                       'source': '/opt/' + args.instance + '/current/reviewed-source',
                       'apps': json.loads(config.read_bytes()) if config.exists() else {}}
        else:
            payload = json.load(sys.stdin)
        action = payload.get('action', 'apply')
        require(action in ['apply', 'check', 'verify', 'recover', 'remove', 'rollback-legacy'], 'ACTION_INVALID')
        if action in ['check', 'verify']:
            install = Installation(payload)
            result = install.verify() if action == 'verify' else install.reconcile(check=True)
            print(json.dumps(result, sort_keys=True))
            return
        lock_path = Path('/run/lock/relay-native-github.lock')
        fd = os.open(lock_path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, 'rb') as lock:
            protected(lock_path)
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            if args.instance is not None:
                require(json.loads(descriptor.read_bytes()) == binding, 'INSTANCE_CHANGED')
            install = Installation(payload)
            if action == 'rollback-legacy':
                result = install.rollback_legacy()
            elif action == 'remove':
                result = install.remove()
            elif action == 'recover':
                require(install.recover(), 'REVOCATION_PENDING')
                result = {'instance': install.ns, 'retirementPending': False}
            else:
                result = install.reconcile()
            print(json.dumps(result, sort_keys=True))
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        code = str(error)
        print(code if re.fullmatch('NATIVE_GITHUB_[A-Z_]+', code) else
              'NATIVE_GITHUB_LIFECYCLE_UNPROVEN', file=sys.stderr)
        raise SystemExit(1)


if __name__ == '__main__':
    main()
