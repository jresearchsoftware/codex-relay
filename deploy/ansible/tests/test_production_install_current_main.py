"""Step 2: execute real Ansible scope, package and lifecycle decisions locally.

The runner fixture uses only temporary paths, a synthetic runner distribution,
and a recording systemctl substitute. It never contacts Debian or registers a
runner. Native privilege/systemd tests remain separate exact-head checks.
"""
import io
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import tarfile
import tempfile
import unittest

import yaml



ROOT = Path(__file__).resolve().parents[1]
ANSIBLE = os.name != 'nt' and shutil.which('ansible-playbook') is not None
HEAD = 'a' * 40


def write_yaml(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(value, sort_keys=False), encoding='utf-8')


def run_play(directory, tasks, values, extra=None, check=False):
    play = directory / 'test.yml'
    defaults = yaml.safe_load((ROOT / 'group_vars/all.yml').read_text())
    write_yaml(play, [{'hosts': 'localhost', 'connection': 'local', 'gather_facts': False,
                      'vars': {**defaults, **values}, 'tasks': tasks}])
    env = {**os.environ, 'ANSIBLE_NOCOLOR': '1', 'ANSIBLE_LOCALHOST_WARNING': 'False',
           'ANSIBLE_ROLES_PATH': str(directory / 'roles'), 'ANSIBLE_CONFIG': str(ROOT / 'ansible.cfg')}
    command = ['ansible-playbook', '-i', 'localhost,', str(play)]
    if check:
        command.append('--check')
    if extra:
        write_yaml(directory / 'extra.yml', extra)
        command += ['--extra-vars', '@' + str(directory / 'extra.yml')]
    return subprocess.run(command, env=env, capture_output=True, text=True, timeout=120)


@unittest.skipUnless(ANSIBLE, 'Linux Ansible required')
class ProductionInstallCompositionTests(unittest.TestCase):

    @unittest.skipUnless(os.name != 'nt' and os.geteuid() == 0, 'root ownership requires Linux root')
    def test_local_apply_bootstraps_missing_install_root_and_preserves_existing_group(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            role = directory / 'roles/relay_runner'
            shutil.copytree(ROOT / 'roles/relay_runner', role)
            systemd = directory / 'etc/systemd/system'
            sudoers = directory / 'etc/sudoers.d'
            sudoers.mkdir(parents=True)
            sbin = directory / 'usr/local/sbin'
            sbin.mkdir(parents=True)
            tasks_path = role / 'tasks/production-local-apply.yml'
            # Redirect host paths, preserving the real task order, templates,
            # root ownership checks and visudo validation. No runner is started.
            tasks_path.write_text(tasks_path.read_text().replace(
                '/etc/systemd/system/', str(systemd) + '/').replace(
                '/etc/sudoers.d/', str(sudoers) + '/').replace(
                '/usr/local/sbin/', str(sbin) + '/'))
            write_yaml(role / 'handlers/main.yml', [{
                'name': 'Reload runner unit',
                'ansible.builtin.debug': {'msg': 'fixture daemon reload'},
            }])
            install = directory / 'install'
            values = {
                'relay_deployment_profile': 'production',
                'relay_namespace': 'fixture-relay',
                'relay_install_root': str(install),
                'relay_state_root': str(directory / 'state'),
                'relay_github_repository': 'example/project',
                'relay_runner_user': 'root',
                'relay_production_runner_user': 'root',
                'relay_production_runner_service_name': 'fixture-relay-runner.service',
                'relay_production_local_apply_sudoers_file': str(sudoers / 'fixture-relay-production-apply'),
                'relay_owner_lifecycle_helper_path': str(sbin / 'fixture-relay-owner-lifecycle'),
                'relay_owner_lifecycle_sudoers_file': str(sudoers / 'fixture-relay-owner-lifecycle'),
            }
            tasks = [{'ansible.builtin.include_role': {
                'name': 'relay_runner', 'tasks_from': 'production-local-apply.yml',
            }}]
            planned = run_play(directory, tasks, values, check=True)
            self.assertEqual(planned.returncode, 0, planned.stdout + planned.stderr)
            self.assertFalse(install.exists())

            applied = run_play(directory, tasks, values)
            self.assertEqual(applied.returncode, 0, applied.stdout + applied.stderr)
            helper = install / 'relay-production-local-apply'
            self.assertTrue(helper.is_file())
            self.assertEqual(install.stat().st_uid, 0)
            self.assertEqual(stat.S_IMODE(install.stat().st_mode), 0o755)
            self.assertEqual(stat.S_IMODE(helper.stat().st_mode), 0o750)
            for owned, mode in ((sbin / 'fixture-relay-owner-lifecycle', 0o750),
                                (sudoers / 'fixture-relay-owner-lifecycle', 0o440)):
                self.assertTrue(owned.is_file())
                self.assertEqual(owned.stat().st_uid, 0)
                self.assertEqual(stat.S_IMODE(owned.stat().st_mode), mode)

            # The runtime later assigns its service group to this parent.
            # Early reconciliation must not reset that group on every apply.
            import pwd
            runtime_gid = pwd.getpwnam('nobody').pw_gid
            os.chown(install, 0, runtime_gid)
            repeated = run_play(directory, tasks, values)
            self.assertEqual(repeated.returncode, 0, repeated.stdout + repeated.stderr)
            self.assertRegex(repeated.stdout, r'changed=0\s')
            self.assertEqual(install.stat().st_gid, runtime_gid)







class RunnerPackageFixture:
    """Real shared role, with only network and systemd I/O substituted.

    Defaults use temporary paths/root identity. The installed-runtime proof
    supplies real instance identities and canonical paths in its private mounts.
    """

    def __init__(self, directory, instance_values=None):
        self.directory = directory
        role = directory / 'roles/relay_runner'
        self.role = role
        shutil.copytree(ROOT / 'roles/relay_runner', role)
        trace = directory / 'systemctl.jsonl'
        service_state = directory / 'state'
        self.trace, self.service_state = trace, service_state
        service_state.write_text('inactive')
        stub = directory / 'systemctl'
        stub.write_text('#!/usr/bin/python3\nimport json, sys\nfrom pathlib import Path\n'
                        f'with open({str(trace)!r}, "a") as f: f.write(json.dumps(sys.argv[1:])+"\\n")\n'
                        f'active=Path({str(service_state)!r}).read_text()=="active"\n'
                        'if sys.argv[1]=="is-active":\n print("active" if active else "inactive"); sys.exit(0 if active else 3)\n'
                        'if sys.argv[1]=="is-enabled":\n print("enabled" if active else "disabled"); sys.exit(0 if active else 1)\n')
        stub.chmod(0o755)
        # Only I/O boundaries are substituted: no download, no real systemd.
        tasks = yaml.safe_load((role / 'tasks/main.yml').read_text())
        for task in tasks:
            if 'ansible.builtin.get_url' in task:
                task.pop('ansible.builtin.get_url')
                task['ansible.builtin.debug'] = {'msg': 'synthetic checksum-independent package fixture'}
            if 'ansible.builtin.systemd' in task:
                spec = task.pop('ansible.builtin.systemd')
                task['ansible.builtin.command'] = {'argv': [str(stub), 'lifecycle', str(spec)]}
            if task.get('ansible.builtin.command', {}).get('argv', [''])[0] == 'systemctl':
                task['ansible.builtin.command']['argv'][0] = str(stub)
        write_yaml(role / 'tasks/main.yml', tasks)
        write_yaml(role / 'handlers/main.yml', [{'name': 'Reload runner unit',
            'ansible.builtin.command': {'argv': [str(stub), 'daemon-reload']}}])
        cache = directory / 'cache'
        cache.mkdir()
        archive = cache / 'runner.tar.gz'
        bootstrap_version = yaml.safe_load((ROOT / 'group_vars/all.yml').read_text())['relay_runner_package_version']
        with tarfile.open(archive, 'w:gz') as tar:
            # GNU tar restores this entry onto the destination itself.
            # Omitting it hid the fresh-install 0755 root regression.
            member = tarfile.TarInfo('./')
            member.type, member.mode = tarfile.DIRTYPE, 0o755
            tar.addfile(member)
            for name, content in {
                'config.sh': b'#!/bin/sh\nexit 99\n', 'run.sh': b'#!/bin/sh\nexit 99\n',
                'bin/Runner.Listener': ('#!/bin/sh\nprintf "' + bootstrap_version + '\\n"\n').encode(),
                'externals/node24/bin/node': b'#!/bin/sh\nexit 0\n',
            }.items():
                member = tarfile.TarInfo(name)
                member.mode, member.size = 0o755, len(content)
                tar.addfile(member, io.BytesIO(content))
        (directory / 'install').mkdir()
        (directory / 'units').mkdir()
        runner = directory / 'runner'
        values = {
            'relay_deployment_profile': 'production',
            'relay_runner_name': 'fixture-production', 'relay_production_runner_name': 'fixture-production',
            'relay_production_runner_user': 'root', 'relay_runner_registration_scope': 'organization',
            'relay_runner_user': 'root', 'relay_runner_group': 'root',
            'relay_user': 'root', 'relay_group': 'root', 'relay_runner_root': str(runner),
            'relay_install_root': str(directory / 'install'), 'relay_state_root': str(directory / 'state-root'),
            'relay_runner_package_cache_root': str(cache), 'relay_runner_package_archive': str(archive),
            'relay_runner_work_root': str(directory / 'mutable/work'), 'relay_runner_home': str(directory / 'mutable/home'),
            'relay_runner_service_unit_path': str(directory / 'units/runner.service'),
            'relay_runner_service_state_management': 'preserve',
        }
        values.update(instance_values or {})
        self.values = values
        self.runner = Path(values['relay_runner_root'])
        self.include = [
            {'ansible.builtin.assert': {'that': [
                f'{key} == {values[key]!r}' for key in (
                    'relay_runner_root', 'relay_install_root', 'relay_state_root',
                    'relay_runner_package_cache_root', 'relay_runner_user',
                )
            ]}},
            {'ansible.builtin.include_role': {'name': 'relay_runner'}},
            {'ansible.builtin.debug': {'msg': 'FIXTURE_PACKAGE_INSTALL_NEEDED={{ relay_runner_package_install_needed }}'}},
        ]

    def run(self, check=False):
        return run_play(self.directory, self.include, self.values, check=check)


@unittest.skipUnless(ANSIBLE and getattr(os, 'geteuid', lambda: 1)() == 0, 'root for temporary file ownership only')
class RunnerInstalledStateExecutionTests(unittest.TestCase):
    def test_fresh_bootstrap_native_version_retention_and_idempotent_reconciliation(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            fixture = RunnerPackageFixture(directory)
            runner, values = fixture.runner, fixture.values
            trace, service_state = fixture.trace, fixture.service_state
            result = fixture.run()
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertTrue((runner / 'bin/Runner.Listener').is_file())
            self.assertEqual(stat.S_IMODE(runner.stat().st_mode), 0o750)
            self.assertFalse((runner / '.runner').exists())
            self.assertFalse((runner / '.credentials').exists())
            self.assertNotIn('lifecycle', trace.read_text())
            listener = runner / 'bin/Runner.Listener'
            before = listener.stat()
            runner.chmod(0o755)
            result = fixture.run(check=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(stat.S_IMODE(runner.stat().st_mode), 0o755)
            result = fixture.run()
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(stat.S_IMODE(runner.stat().st_mode), 0o750)
            self.assertIn('FIXTURE_PACKAGE_INSTALL_NEEDED=False', result.stdout)
            self.assertEqual((listener.stat().st_ino, listener.stat().st_mtime_ns),
                             (before.st_ino, before.st_mtime_ns))
            self.assertFalse((runner / '.runner').exists())
            self.assertFalse((runner / '.credentials').exists())
            # Synthetic registration models existing state, without any real credential.
            marker = {'gitHubUrl': 'https://github.com/example',
                      'agentName': 'fixture-production', 'workFolder': values['relay_runner_work_root']}
            (runner / '.runner').write_text(json.dumps(marker))
            credential = runner / '.credentials'
            credential.write_bytes(b'synthetic-instance-state-not-a-credential\n')
            credential.chmod(0o600)
            identity = credential.stat().st_ino
            registration_before = (runner / '.runner').stat()
            service_state.write_text('active')
            (directory / 'units/runner.service').write_text('outdated unit fixture\n')
            result = fixture.run()
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertNotIn('outdated unit', (directory / 'units/runner.service').read_text())
            self.assertNotIn('lifecycle', trace.read_text())
            # Native software remains authoritative in active and inactive
            # instances, including versions below the newer bootstrap release.
            for installed in ('2.335.0', '2.400.0'):
                listener.write_text('#!/bin/sh\nprintf "' + installed + '\\n"\n')
                installed_before = (listener.stat().st_ino, listener.stat().st_mtime_ns, listener.read_bytes())
                for active_state in ('active', 'inactive'):
                    service_state.write_text(active_state)
                    result = fixture.run()
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertIn('FIXTURE_PACKAGE_INSTALL_NEEDED=False', result.stdout)
                    self.assertEqual((listener.stat().st_ino, listener.stat().st_mtime_ns, listener.read_bytes()),
                                     installed_before)
            # Corrupt registered software is an explicit repair boundary; neither
            # an inactive service nor the bootstrap archive authorizes overwrite.
            listener.write_text('#!/bin/sh\nexit 7\n')
            for active_state in ('active', 'inactive'):
                service_state.write_text(active_state)
                result = fixture.run()
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('RUNNER_REGISTERED_PACKAGE_REPAIR_REQUIRED', result.stdout)
                self.assertEqual(listener.read_text(), '#!/bin/sh\nexit 7\n')
            listener.write_text('#!/bin/sh\nprintf "2.400.0\\n"\n')
            self.assertEqual(stat.S_IMODE(runner.stat().st_mode), 0o750)
            self.assertEqual(credential.stat().st_ino, identity)
            self.assertEqual(stat.S_IMODE(credential.stat().st_mode), 0o600)
            self.assertEqual(credential.read_bytes(), b'synthetic-instance-state-not-a-credential\n')
            self.assertEqual(json.loads((runner / '.runner').read_text()), marker)
            self.assertEqual(((runner / '.runner').stat().st_ino, (runner / '.runner').stat().st_mode),
                             (registration_before.st_ino, registration_before.st_mode))
            result = fixture.run()
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertRegex(result.stdout, r'changed=0\s+unreachable=0\s+failed=0')
            self.assertNotIn('lifecycle', trace.read_text())

    def test_unsafe_root_is_rejected_before_namespace_mutation(self):
        for kind in ('file', 'symlink', 'dangling-symlink'):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as tmp:
                directory = Path(tmp)
                fixture = RunnerPackageFixture(directory)
                target = directory / 'outside'
                target.mkdir(mode=0o700)
                sentinel = target / 'preserved'
                sentinel.write_text('untouched')
                before = target.stat()
                if kind == 'file':
                    fixture.runner.write_text('not a directory')
                else:
                    fixture.runner.symlink_to(target if kind == 'symlink' else directory / 'missing')
                result = fixture.run()
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('RUNNER_NAMESPACE_UNSAFE', result.stdout)
                # A root replaced after the initial guard is also refused by
                # the final non-recursive file operation, without following it.
                source = yaml.safe_load((ROOT / 'roles/relay_runner/tasks/main.yml').read_text())
                converge = next(task for task in source if task['name'] ==
                                'Converge runner root metadata after package reconciliation')
                result = run_play(directory, [converge], fixture.values)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual((target.stat().st_mode, target.stat().st_uid, target.stat().st_gid),
                                 (before.st_mode, before.st_uid, before.st_gid))
                self.assertEqual(sentinel.read_text(), 'untouched')
                self.assertFalse(fixture.trace.exists())

    def test_final_contract_observes_metadata_independently_of_convergence(self):
        source = yaml.safe_load((ROOT / 'roles/relay_runner/tasks/main.yml').read_text())
        first = next(i for i, task in enumerate(source)
                     if task['name'] == 'Inspect final runner root without following links')
        tasks = source[first:first + 2]
        for kind in ('valid', 'mode', 'owner', 'group', 'file', 'symlink', 'absent'):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as tmp:
                directory = Path(tmp)
                runner = directory / 'runner'
                if kind == 'file':
                    runner.write_text('not a directory')
                elif kind == 'symlink':
                    runner.symlink_to(directory)
                elif kind != 'absent':
                    runner.mkdir(mode=0o755 if kind == 'mode' else 0o750)
                    # Numeric IDs intentionally need not have passwd/group entries.
                    os.chown(runner, 65534 if kind == 'owner' else 0, 65534 if kind == 'group' else 0)
                result = run_play(directory, tasks, {
                    'relay_runner_root': str(runner), 'relay_runner_user': 'root', 'relay_runner_group': 'root',
                })
                self.assertEqual(result.returncode == 0, kind == 'valid', result.stdout + result.stderr)
                if kind != 'valid':
                    self.assertIn('RUNNER_ROOT_OWNERSHIP_INVALID', result.stdout)

    def test_fresh_check_mode_does_not_claim_unmaterialized_root_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = RunnerPackageFixture(Path(tmp))
            Path(fixture.values['relay_runner_package_archive']).unlink()
            result = fixture.run(check=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertFalse(fixture.runner.exists())

    def test_full_runner_check_preserves_bootstrap_state_with_only_planned_identities(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            fixture = RunnerPackageFixture(directory, {
                'relay_deployment_profile': 'production',
                'relay_runner_registration_scope': 'organization',
                'relay_runner_name': 'fixture-production',
                'relay_production_runner_name': 'fixture-production',
                'relay_production_runner_user': 'relay-planned-runner',
                'relay_runner_service_name': 'fixture-production.service',
                'relay_group': 'relay-planned-state-group',
                'relay_runner_user': 'relay-planned-runner',
                'relay_runner_group': 'relay-planned-runner-group',
            })
            Path(fixture.values['relay_runner_package_archive']).unlink()
            state = Path(fixture.values['relay_state_root'])
            state.mkdir(mode=0o700)
            stage = state / 'production-apply'
            stage.mkdir(mode=0o700)
            archive_root = state / 'superseded-operations'
            archive_root.mkdir(mode=0o700)
            archive = archive_root / 'apply.json'
            archive.write_bytes(b'{"state":"SUPERSEDED"}\n')
            archive.chmod(0o600)

            def snapshot():
                result = {}
                for path in [state, *state.rglob('*')]:
                    info = path.lstat()
                    result[str(path.relative_to(state))] = (
                        info.st_ino, info.st_uid, info.st_gid, info.st_mode,
                        info.st_mtime_ns, info.st_ctime_ns,
                        path.read_bytes() if path.is_file() else None,
                    )
                return result

            # Both a permission change and a group-only change must remain a
            # changed plan, while every subsequent task in the real role runs.
            for mode in (0o700, 0o755):
                with self.subTest(mode=oct(mode)):
                    state.chmod(mode)
                    before = snapshot()
                    result = fixture.run(check=True)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertNotIn('RUNNER_SHARED_STATE_CHECK_MODE_PLAN=', result.stdout)
                    self.assertIn('RUNNER_CHECK_MODE_PACKAGE_PLAN=', result.stdout)
                    parent_task = result.stdout.split('TASK [relay_runner : Retain the protected Native state parent without a legacy service group]', 1)[1].split('TASK [', 1)[0]
                    self.assertEqual('changed: [localhost]' in parent_task, mode == 0o700)
                    self.assertEqual(snapshot(), before)
                    self.assertFalse(fixture.runner.exists())
                    self.assertFalse(Path(fixture.values['relay_runner_service_unit_path']).exists())
                    self.assertNotIn('lifecycle', fixture.trace.read_text())


    def test_shared_state_apply_enforces_root_ownership_real_group_and_mode(self):
        import grp
        import pwd
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            state = directory / 'state'
            state.mkdir(mode=0o700)
            os.chown(state, pwd.getpwnam('nobody').pw_uid, 0)
            evidence = state / 'preserved'
            evidence.write_bytes(b'original archive\n')
            evidence.chmod(0o600)
            before = evidence.stat()
            names = {'Retain the protected Native state parent without a legacy service group'}
            tasks = [task for task in yaml.safe_load((ROOT / 'roles/relay_runner/tasks/main.yml').read_text())
                     if task['name'] in names]
            values = {'relay_state_root': str(state), 'relay_group': 'nogroup'}
            for check in (False, True, False):
                result = run_play(directory, tasks, values, check=check)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                info = state.stat()
                self.assertEqual((info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode)),
                                 (0, 0, 0o755))
                self.assertEqual(evidence.read_bytes(), b'original archive\n')
                for field in ('st_ino', 'st_uid', 'st_gid', 'st_mode', 'st_mtime_ns', 'st_ctime_ns'):
                    self.assertEqual(getattr(evidence.stat(), field), getattr(before, field), field)
                if check:
                    self.assertRegex(result.stdout, r'changed=0\s')
