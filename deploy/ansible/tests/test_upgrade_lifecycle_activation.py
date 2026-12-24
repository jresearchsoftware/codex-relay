"""Run managed activation tasks locally without changing host services or users."""
import json
import os
from pathlib import Path
import shutil
import shlex
import subprocess
import tempfile
import unittest

from jinja2 import Environment, StrictUndefined
import yaml

from test_developer_github_preflight import copy_qualification_tasks
from test_general_runner import instance


ROOT = Path(__file__).resolve().parents[1]
ANSIBLE = os.name != 'nt' and shutil.which('ansible-playbook') is not None
HEAD = 'a' * 40
OPERATION = '12345678-1234-1234-1234-123456789abc'


def service(pid=0, *, active=False, enabled='disabled', loaded=True):
    return '\n'.join((
        f'MainPID={pid}', 'ActiveState=' + ('active' if active else 'inactive'),
        f'ExecMainStartTimestampMonotonic={pid * 100}',
        'SubState=' + ('running' if active else 'dead'), f'UnitFileState={enabled}',
        'LoadState=' + ('loaded' if loaded else 'not-found'), 'NeedDaemonReload=no',
    ))


def socket_state(*, active=False, enabled='disabled', loaded=True):
    return service(active=active, enabled=enabled, loaded=loaded).replace('SubState=running', 'SubState=listening')


@unittest.skipUnless(ANSIBLE, 'Linux Ansible required')
class UpgradeActivationTests(unittest.TestCase):
    def run_play(self, root, tasks, values, *, handlers=None):
        play = root / 'play.yml'
        play.write_text(yaml.safe_dump([{
            'hosts': 'localhost', 'connection': 'local', 'gather_facts': False,
            'vars': values, 'tasks': tasks, **({'handlers': handlers} if handlers else {}),
        }], sort_keys=False))
        env = {**os.environ, 'ANSIBLE_NOCOLOR': '1', 'ANSIBLE_LOCALHOST_WARNING': 'False',
               'ANSIBLE_ROLES_PATH': str(root / 'roles')}
        return subprocess.run(['ansible-playbook', '-i', 'localhost,', str(play)],
                              env=env, text=True, capture_output=True, timeout=75)

    def fixture(self, root, initial, final, *, legacy_snapshot=False, execution_slots=False,
                gate_root=None, target=HEAD, initial_target=None):
        initial = {**initial, 'codex-relay-relay-manual-outcome.socket': initial.get(
            'codex-relay-relay-manual-outcome.socket', socket_state())}
        final = {**final, 'codex-relay-relay-manual-outcome.socket': final.get(
            'codex-relay-relay-manual-outcome.socket', socket_state())}
        state = root / 'state.json'
        state.write_text(json.dumps(initial))
        trace = root / 'calls'
        systemctl = root / 'systemctl'
        systemctl.write_text(
            '#!/usr/bin/python3\nimport json,sys\nfrom pathlib import Path\n'
            f'states=json.loads(Path({str(state)!r}).read_text())\n'
            'value=states[sys.argv[2]]\n'
            'if "--value" in sys.argv:\n'
            ' property_name=sys.argv[3].removeprefix("--property=") + "="\n'
            ' value=next(line.removeprefix(property_name) for line in value.splitlines() if line.startswith(property_name))\n'
            'print(value)\n'
        )
        systemctl.chmod(0o755)
        restart = root / 'restart'
        restart.write_text(
            '#!/usr/bin/python3\nimport json,sys\nfrom pathlib import Path\n'
            f'Path({str(trace)!r}).write_text("restart\\n")\n'
            'Path(__file__).with_suffix(".argv").write_text(json.dumps(sys.argv[1:]))\n'
            f'Path({str(state)!r}).write_text({json.dumps(final)!r})\n'
        )
        restart.chmod(0o755)
        gate_root = gate_root or root / 'gate'
        gate_root.mkdir(exist_ok=True, mode=0o700)
        admission = root / 'admission.mjs'
        admission.write_text(
            'import { createAdmissionControl } from ' + json.dumps(
                (ROOT.parents[1] / 'controller/src/admission-control.mjs').as_uri()) + ';\n'
            'import { readFile, access } from "node:fs/promises";\n'
            f'const root={json.dumps(str(gate_root))};\n'
            'const gate=createAdmissionControl({root,consumerDigest:"a".repeat(64),'
            'protectedRoot:false,store:{all:async()=>[]},journal:{}});\n'
            'const [action,flag,operationId,phaseFlag,phase]=process.argv.slice(2);\n'
            'if(flag!=="--operation") throw Error("fixture operation missing");\n'
            'try {await access(root+"/admission-v1.json");} catch {\n'
            'await gate.initialize(); await gate.quiesce({operationId,target:' + json.dumps(initial_target or target) + '});'
            'await gate.drained({operationId}); await gate.phase({operationId,phase:"applying"});}\n'
            'let output; if(action==="snapshot") {let input=""; for await(const chunk of process.stdin) input+=chunk;'
            'const services=JSON.parse(input);'
            # dbfea188's installed snapshot ABI accepted precisely these three
            # keys. Keep its rejection independent of the current validator.
            + ('if(Object.keys(services).sort().join(",")!=="general,production,reviewer") '
               'throw Object.assign(Error("ADMISSION_SNAPSHOT_INVALID"),{code:"ADMISSION_SNAPSHOT_INVALID"});'
               if legacy_snapshot else '') +
            'output=await gate.snapshot({operationId,services});}\n'
            'else if(action==="phase" && phaseFlag==="--phase") output=await gate.phase({operationId,phase,revision:phase==="verified"?' + json.dumps(target) + ':undefined});\n'
            'else if(action==="resume") output=await gate.resume({operationId});\n'
            'else if(action==="assert-open") await gate.assertOpen();\n'
            'else throw Error("fixture action invalid");\nconsole.log(JSON.stringify(output));\n')
        gate_helper = root / 'relay-admission'
        consumer_fixture = root / 'consumer.json'
        shutil.copyfile(ROOT.parents[1] / 'consumer/fixtures/example.json', consumer_fixture)
        if execution_slots:
            import sys
            sys.path.insert(0, str(ROOT.parents[1] / 'deploy/tests'))
            from test_execution_slots import inputs
            consumer = inputs()['consumer']
            # This service/gate unit fixture has two managed identities; full
            # compiler topology and installed capacity have separate proofs.
            consumer['executionSlots'] = consumer['executionSlots'][:2]
            consumer['generalRunnerPool']['desiredCapacity'] = 2
            consumer_fixture.write_text(json.dumps(consumer))
        consumer_fixture.chmod(0o600)
        gate_helper.write_text('#!/bin/sh\nexport RELAY_CONSUMER_CONFIG=' + shlex.quote(str(
            consumer_fixture)) + '\nexec ' + shlex.quote(shutil.which('node')) + ' '
                               + shlex.quote(str(admission)) + ' "$@"\n')
        gate_helper.chmod(0o755)
        tasks = []
        shared = 'upgrade-lifecycle-read-activity.yml'
        (root / shared).write_text((ROOT / 'tasks' / shared).read_text().replace('/bin/systemctl', str(systemctl)))
        for name in ('observe', 'snapshot', 'activate', 'validation'):
            source = (ROOT / f'tasks/upgrade-lifecycle-{name}.yml').read_text()
            path = root / ('upgrade-lifecycle-observe.yml' if name == 'observe' else f'{name}.yml')
            path.write_text(source.replace('/bin/systemctl', str(systemctl))
                           .replace('retries: 30', 'retries: 1').replace('delay: 1', 'delay: 0'))
            if name != 'observe':
                tasks.append({'ansible.builtin.include_tasks': str(path)})
        # The private listener remains the production health boundary. Use a
        # temporary local TCP listener so the real wait_for executes too.
        import socket
        listener = socket.socket()
        listener.bind(('127.0.0.1', 0))
        listener.listen(16)
        self.addCleanup(listener.close)
        values = {
            'relay_namespace': 'codex-relay',
            'relay_reviewer_service_name': 'reviewer.service',
            'relay_production_runner_service_name': 'production.service',
            'relay_general_runner_service_name': 'general.service',
            'relay_reviewer_operation_restart_path': str(restart),
            'relay_reviewer_bind_address': '127.0.0.1',
            'relay_reviewer_bind_port': listener.getsockname()[1],
            'relay_production_operation_target_head': target,
            'relay_install_root': str(root), 'relay_admission_operation_id': OPERATION,
        }
        if execution_slots:
            values['relay_additional_execution_slots'] = [{
                'relay_execution_slot': 'pool-2',
                'relay_runner_service_name': 'pool-2.service'}]
        return tasks, values, trace

    def app_server_fixture(self, root, initial, final, *, changed=False, fail_activation=False,
                           fail_validation=False, legacy_snapshot=False):
        tasks, values, trace = self.fixture(root, initial, final, legacy_snapshot=legacy_snapshot)
        helper = root / 'app-server-helper'
        helper.write_text(
            '#!/usr/bin/python3\nimport json,sys\nfrom pathlib import Path\n'
            'value=json.load(sys.stdin)\n'
            f'gate=json.loads(Path({str(root / "gate/admission-v1.json")!r}).read_text())\n'
            'assert gate["phase"]=="applying" and gate["operationId"]==value["operation"]\n'
            'assert gate["target"]==value["target"]\n'
            'previous=gate["previousActive"]\n'
            'assert value["wasActive"]==previous.get("appServer",{}).get("active",False)\n'
            'assert value["socketWasActive"]==previous.get("appServerSocket",{}).get("active",False)\n'
            f'with Path({str(root / "app-server-calls")!r}).open("a") as stream: stream.write(json.dumps(value)+"\\n")\n'
            'if value["action"]=="activate":\n'
            f' if {fail_activation!r}: sys.exit(1)\n'
            f' if value["wasActive"] and {changed!r}: Path({str(root / "state.json")!r}).write_text({json.dumps(final)!r})\n'
            f' print(json.dumps({{"eligible":value["wasActive"],"reason":"inactive" if not value["wasActive"] else "proved","restarted":value["wasActive"] and {changed!r},"proof":{{"pid":52}}}}))\n'
            'else:\n'
            ' assert value["before"]=={"pid":52}\n'
            f' print(json.dumps({{"eligible":not {fail_validation!r},"reason":"validation-failed" if {fail_validation!r} else "proved","proof":{{"pid":52}}}}))\n')
        helper.chmod(0o755)
        proof_tasks = yaml.safe_load((ROOT / 'tasks/upgrade-app-server.yml').read_text())
        # Native helper process/configuration proof has its own Linux fixture.
        # Here the actual includes and admission journal exercise orchestration.
        proof_tasks[0]['ansible.builtin.command']['argv'] = [str(helper)]
        (root / 'upgrade-app-server.yml').write_text(yaml.safe_dump(proof_tasks, sort_keys=False))
        values.update(relay_app_server_manage=True,
            relay_app_server_service_name='app-server.service',
            relay_app_server_proxy_service_name='app-server-control.service',
            relay_app_server_proxy_socket_name='app-server-control.socket',
            relay_codex_binary_path=str(root / 'codex'), relay_app_server_user='synthetic-server',
            relay_app_server_home=str(root / 'home'), relay_app_server_codex_home=str(root / 'codex-home'),
            relay_app_server_requirements_file=str(root / 'requirements.toml'),
            relay_app_server_alternatives_root=str(root / 'alternatives'),
            relay_app_server_control_socket=str(root / 'control.sock'),
            relay_app_server_native_socket=str(root / 'native.sock'),
            relay_production_operation_lock_path=str(root / 'operation.lock'),
            relay_production_operation_record_path=str(root / 'operation.json'))
        return tasks, values, trace

    def test_managed_app_server_adopts_changed_inputs_and_preserves_unchanged_or_inactive_intent(self):
        for active, changed, socket_active in ((True, True, True), (True, False, True),
                (True, True, False), (False, True, False), (False, True, True)):
            with self.subTest(active=active, changed=changed, socket=socket_active), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                initial = {'reviewer.service': service(), 'production.service': service(), 'general.service': service(),
                    'codex-relay-relay-manual-outcome.socket': socket_state(),
                    # Preserve manually started, disabled daemon intent too.
                    'app-server.service': service(51 if active else 0, active=active),
                    'app-server-control.socket': socket_state(active=socket_active, enabled='enabled' if socket_active else 'disabled')}
                if socket_active and not changed:
                    initial['app-server-control.socket'] = initial['app-server-control.socket'].replace('SubState=listening', 'SubState=running')
                final = {**initial, 'app-server.service': service(52, active=True)} if active and changed else initial
                tasks, values, _ = self.app_server_fixture(root, initial, final, changed=changed)
                result = self.run_play(root, tasks, values)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                saved = json.loads((root / 'gate/admission-v1.json').read_text())['previousActive']
                self.assertEqual(saved['appServer'], {'active': active, 'enabled': 'disabled', 'load': 'loaded'})
                calls = [json.loads(line) for line in (root / 'app-server-calls').read_text().splitlines()]
                self.assertEqual([call['action'] for call in calls], ['activate', 'observe'] if active else ['activate'])
                self.assertEqual(json.loads((root / 'state.json').read_text())['app-server.service'], final['app-server.service'])
                self.assertIn('RELAY_UPGRADE_ACTIVATION_VALIDATED=', result.stdout)

    def test_managed_standard_qualification_gates_the_real_activation_tasks_and_admission(self):
        site = yaml.safe_load((ROOT / 'site.yml').read_text())[1]
        early = next(t for t in site['pre_tasks']
                     if t.get('ansible.builtin.include_tasks') == 'tasks/preflight-developer-github.yml')
        runtime = yaml.safe_load((ROOT / 'roles/relay_codex_runtime/tasks/main.yml').read_text())
        prepare_index = next(i for i, t in enumerate(runtime)
                             if t.get('vars', {}).get('relay_developer_github_phase') == 'prepare')
        self.assertLess(prepare_index, next(i for i, t in enumerate(runtime)
                                           if t.get('ansible.builtin.include_tasks') == 'app-server.yml'))
        target_profile = ':danger-full-access'
        predecessor = 'relay-developer'
        mixed = 'mixed'
        verifier = ROOT.parents[1] / 'controller/src/app-server-connection.mjs'
        for source, active, failure, failure_phase in (
                (predecessor, target_profile, None, None),
                (target_profile, target_profile, None, None),
                ('unknown', target_profile, 'PROFILE_MISMATCH', 'prepare'),
                (mixed, target_profile, 'PROFILE_MISMATCH', 'prepare'),
                (predecessor, predecessor, 'PROFILE_MISMATCH', 'activated'),
                (predecessor, mixed, 'PROFILE_MISMATCH', 'activated'),
                (predecessor, target_profile, 'GIT_ACCESS_UNVERIFIED', 'activated'),
                (predecessor, target_profile, 'RENEWAL_UNVERIFIED', 'activated')):
            with self.subTest(source=source, active=active, failure=failure), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                initial = {'reviewer.service': service(), 'production.service': service(), 'general.service': service(),
                    'codex-relay-relay-manual-outcome.socket': socket_state(),
                    'app-server.service': service(51, active=True),
                    'app-server-control.socket': socket_state(active=True, enabled='enabled')}
                changing = source != target_profile
                final = {**initial, 'app-server.service': service(52, active=True)} if changing else initial
                tasks, values, _ = self.app_server_fixture(root, initial, final, changed=changing)
                qualification = copy_qualification_tasks(root / 'preflight-developer-github.yml')
                stage = root / 'stage'
                release = root / 'release'
                (root / 'current').symlink_to(release)
                target = {'socketPath': values['relay_app_server_control_socket'],
                          'workspaceRoot': str(root / 'work'), 'developerPublication': 'github-native-v1'}
                values.update(relay_deployment_profile='production', relay_production_operation_phase='apply',
                    relay_upgrade_lifecycle_managed=True, relay_intent_stage_root=str(stage),
                    relay_release_path=str(release), relay_consumer_config_path=str(root / 'consumer.json'),
                    relay_repository_app_server_targets={'example-org/example': target})
                github_failure = failure if failure != 'PROFILE_MISMATCH' else None
                for prefix in (stage / 'release', release):
                    script = prefix / 'reviewed-source/controller/src/developer-credential-qualification.mjs'
                    script.parent.mkdir(parents=True)
                    script.write_text(
                        'import assert from "node:assert/strict";\n'
                        'import { appendFileSync, existsSync, readFileSync } from "node:fs";\n'
                        f'import {{ verifyManagedRequirements }} from {json.dumps(verifier.as_uri())};\n'
                        'const [action, route] = process.argv.slice(3); assert.equal(route, "standard");\n'
                        f'assert.equal(action === "install", {json.dumps(prefix != release)});\n'
                        f'assert.equal(process.env.RELAY_CONSUMER_CONFIG, action === "verify" ? '
                        f'{json.dumps(str(root / "consumer.json"))} : {json.dumps(str(stage / "consumer.json"))});\n'
                        f'const calls = {json.dumps(str(root / "app-server-calls"))};\n'
                        'const activated = existsSync(calls);\n'
                        f'const profile = activated ? {json.dumps(active)} : {json.dumps(source)};\n'
                        f'const gate = {json.dumps(str(root / "gate/admission-v1.json"))};\n'
                        f'const trace = {json.dumps(str(root / "qualification-calls"))};\n'
                        'appendFileSync(trace, action + ":" + profile + String.fromCharCode(10));\n'
                        'if (action !== "install") assert.equal(JSON.parse(readFileSync(gate)).phase, "applying");\n'
                        'if (action === "verify") assert(activated); else assert(!activated);\n'
                        'const defaultProfile = profile === "mixed" ? ":danger-full-access" : profile;\n'
                        'const allowed = { [defaultProfile]: true };\n'
                        'if (profile === "mixed") allowed["relay-developer"] = true;\n'
                        'let failure;\n'
                        'try {\n'
                        '  if (!(action === "prepare" && profile === "relay-developer"))\n'
                        '    verifyManagedRequirements({ defaultPermissions: defaultProfile, allowedPermissionProfiles: allowed });\n'
                        f'  if (action === "verify") failure = {json.dumps(github_failure)};\n'
                        '} catch (error) {\n'
                        '  assert.equal(error.code, "APP_SERVER_TARGET_UNQUALIFIED");\n'
                        '  console.error("DEVELOPER_GITHUB_PROFILE_MISMATCH");\n'
                        '  const expected = action === "prepare" ? ":danger-full-access,relay-developer" : ":danger-full-access";\n'
                        '  const conflict = error.predecessorEnabled && error.observedProfile !== "relay-developer" ? ";alsoEnabled=relay-developer" : "";\n'
                        '  console.error("expected=" + expected + ";observed=" + error.observedProfile + conflict);\n'
                        '  process.exit(1);\n'
                        '}\n'
                        'if (failure) { console.error("DEVELOPER_GITHUB_" + failure); process.exitCode = 1; }\n'
                        'else console.log(action === "prepare" ? "DEVELOPER_GITHUB_CLIENT_PREPARED" : "DEVELOPER_GITHUB_SERVICE_QUALIFIED");\n')
                early_task = {**early, 'ansible.builtin.include_tasks': str(qualification)}
                # Reproduce the original staged-code gate with old requirements.
                if source == predecessor and active == target_profile and failure is None:
                    original = self.run_play(root, [early_task], {**values, 'relay_upgrade_lifecycle_managed': False})
                    self.assertNotEqual(original.returncode, 0)
                    self.assertIn('phase=preflight; DEVELOPER_GITHUB_PROFILE_MISMATCH', original.stdout)
                    (root / 'qualification-calls').unlink()
                prepare = {**runtime[prepare_index], 'ansible.builtin.include_tasks': str(qualification)}
                gate_helper = str(root / 'relay-admission')
                result = self.run_play(root, [early_task, tasks[0], prepare, *tasks[1:],
                    {'ansible.builtin.command': {'argv': [gate_helper, 'phase', '--operation', OPERATION, '--phase', 'verified']}},
                    {'ansible.builtin.command': {'argv': [gate_helper, 'resume', '--operation', OPERATION]}}
                ], values)
                gate = json.loads((root / 'gate/admission-v1.json').read_text())
                calls = (root / 'qualification-calls').read_text().splitlines()
                self.assertEqual(calls, ['prepare:' + source] + ([] if failure_phase == 'prepare' else ['verify:' + active]))
                self.assertEqual((root / 'app-server-calls').exists(), failure_phase != 'prepare')
                if failure:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn(f'phase={failure_phase}; DEVELOPER_GITHUB_{failure}', result.stdout)
                    if mixed in (source, active):
                        expected = target_profile + (',' + predecessor if failure_phase == 'prepare' else '')
                        self.assertIn(f'expected={expected};observed={target_profile};alsoEnabled={predecessor}', result.stdout)
                    self.assertNotIn('RELAY_UPGRADE_ACTIVATION_VALIDATED=', result.stdout)
                    self.assertEqual(gate['phase'], 'applying')
                    self.assertTrue(gate['previousActive']['appServer']['active'])
                    for action, error in [('resume', 'ADMISSION_VERIFICATION_REQUIRED'), ('assert-open', 'ADMISSION_QUIESCED')]:
                        denied = subprocess.run([gate_helper, action, '--operation', OPERATION], text=True, capture_output=True)
                        self.assertNotEqual(denied.returncode, 0)
                        self.assertIn(error, denied.stderr)
                else:
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertIn('RELAY_UPGRADE_ACTIVATION_VALIDATED=', result.stdout)
                    self.assertEqual(gate['phase'], 'open')
                    subprocess.run([gate_helper, 'assert-open', '--operation', OPERATION], check=True, capture_output=True)

    def test_managed_app_server_failed_restart_retains_original_intent_for_authorized_recovery(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            original = {'reviewer.service': service(), 'production.service': service(), 'general.service': service(),
                'codex-relay-relay-manual-outcome.socket': socket_state(),
                'app-server.service': service(51, active=True, enabled='enabled'),
                'app-server-control.socket': socket_state(active=True, enabled='enabled')}
            tasks, values, _ = self.app_server_fixture(root, original, original, fail_activation=True)
            failed = self.run_play(root, tasks, values)
            self.assertNotEqual(failed.returncode, 0, failed.stdout + failed.stderr)
            self.assertNotIn('RELAY_UPGRADE_ACTIVATION_VALIDATED=', failed.stdout)
            saved = json.loads((root / 'gate/admission-v1.json').read_text())['previousActive']
            for phase in ('recovery-required', 'applying'):
                subprocess.run([str(root / 'relay-admission'), 'phase', '--operation', OPERATION, '--phase', phase],
                    check=True, capture_output=True)
            stopped = {**original, 'app-server.service': service(enabled='enabled'),
                'app-server-control.socket': socket_state(enabled='enabled')}
            restored = {**original, 'app-server.service': service(52, active=True, enabled='enabled')}
            tasks, values, _ = self.app_server_fixture(root, stopped, restored, changed=True)
            refused = self.run_play(root, tasks, values)
            self.assertNotEqual(refused.returncode, 0, refused.stdout + refused.stderr)
            self.assertIn('RELAY_UPGRADE_RETAINED_ACTIVITY_RECOVERY_REQUIRED', refused.stdout)
            values['relay_admission_recovery_authorized'] = True
            accepted = self.run_play(root, tasks, values)
            self.assertEqual(accepted.returncode, 0, accepted.stdout + accepted.stderr)
            self.assertEqual(json.loads((root / 'gate/admission-v1.json').read_text())['previousActive'], saved)

    def test_app_server_uncertain_final_runtime_never_yields_complete_apply_proof(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            initial = {'reviewer.service': service(), 'production.service': service(), 'general.service': service(),
                'codex-relay-relay-manual-outcome.socket': socket_state(),
                'app-server.service': service(51, active=True, enabled='enabled'),
                'app-server-control.socket': socket_state(active=True, enabled='enabled')}
            tasks, values, _ = self.app_server_fixture(root, initial, initial, fail_validation=True)
            result = self.run_play(root, tasks, values)
            self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn('RELAY_UPGRADE_APP_SERVER_ADOPTION_UNPROVEN', result.stdout)
            self.assertNotIn('RELAY_UPGRADE_ACTIVATION_VALIDATED=', result.stdout)

    def test_absent_managed_app_server_uses_legacy_snapshot_without_activating_new_units(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            initial = {'reviewer.service': service(), 'production.service': service(), 'general.service': service(),
                'codex-relay-relay-manual-outcome.socket': socket_state(loaded=False),
                'app-server.service': service(loaded=False), 'app-server-control.socket': socket_state(loaded=False)}
            final = {**initial, 'codex-relay-relay-manual-outcome.socket': socket_state(),
                'app-server.service': service(), 'app-server-control.socket': socket_state()}
            tasks, values, _ = self.app_server_fixture(root, initial, final, legacy_snapshot=True)
            # Installation happens between the actual snapshot and activation.
            tasks.insert(1, {'ansible.builtin.copy': {'content': json.dumps(final), 'dest': str(root / 'state.json')}})
            result = self.run_play(root, tasks, values)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            saved = json.loads((root / 'gate/admission-v1.json').read_text())['previousActive']
            self.assertEqual(set(saved), {'reviewer', 'production', 'general'})
            self.assertFalse(json.loads((root / 'app-server-calls').read_text())['wasActive'])

    def test_old_snapshot_helper_cannot_drop_present_app_server_intent(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            initial = {'reviewer.service': service(), 'production.service': service(), 'general.service': service(),
                'codex-relay-relay-manual-outcome.socket': socket_state(loaded=False),
                'app-server.service': service(51, active=True),
                'app-server-control.socket': socket_state()}
            tasks, values, _ = self.app_server_fixture(root, initial, initial, legacy_snapshot=True)
            result = self.run_play(root, tasks, values)
            self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn('ADMISSION_SNAPSHOT_INVALID', result.stdout)
            self.assertIsNone(json.loads((root / 'gate/admission-v1.json').read_text())['previousActive'])
            self.assertFalse((root / 'app-server-calls').exists())

    def maintained_fixture(self, root, initial, final, declaration, *, backend=None):
        options = ({"gate_root": backend.paths["gate"].parent, "target": backend.binding["desiredRevision"],
                    "initial_target": backend.binding["retainedTarget"]} if backend else {})
        tasks, values, trace = self.fixture(root, initial, final, **options)
        import sys
        sys.path.insert(0, str(ROOT.parents[1] / 'deploy/tests'))
        from test_retained_activation import payload
        data = payload()
        if backend:
            data["binding"] = backend.binding
        consumer = dict(data['config']['consumer'])
        consumer['executionSlots'] = consumer['executionSlots'][:6]
        (root / 'consumer.json').write_text(json.dumps(consumer))
        values.update(relay_additional_execution_slots=[{
            'relay_execution_slot': 'pool-' + str(number),
            'relay_runner_service_name': 'pool-' + str(number) + '.service'} for number in range(2, 7)])
        if declaration:
            values.update(relay_admission_recovery_authorized=True,
                          relay_bounded_recovery_binding=data['binding'],
                          relay_installed_deployment_config=json.dumps(data['config']),
                          relay_intent_staged_release=str(root),
                          relay_intent_admission_prefix=[str(root / 'relay-admission')])
            probe = root / 'maintenance-probe.py'
            probe.write_text(
                'import json,sys\nfrom pathlib import Path\n'
                f'sys.path[:0]=[{str(ROOT.parents[1] / "deploy")!r},{str(ROOT.parents[1] / "deploy/tests")!r}]\n'
                'from retained_activation import prove\nfrom test_retained_activation import Evidence\n'
                'value=json.load(sys.stdin)\nnative=Evidence(value)\n'
                'runner=native.runner\n'
                f'services=Path({str(root / "state.json")!r})\n'
                'def observed_runner(component,expected,identity,contract):\n'
                ' proof=runner(component,expected,identity,contract)\n'
                ' unit="production.service" if component=="production" else component.removeprefix("slot-")+".service"\n'
                ' state=dict(line.split("=",1) for line in json.loads(services.read_text())[unit].splitlines())\n'
                ' proof.update(pid=state["MainPID"],startTicks=state["ExecMainStartTimestampMonotonic"])\n'
                ' return proof\n'
                'native.runner=observed_runner\n'
                f'gate=Path({str(backend.paths["gate"] if backend else root / "gate/admission-v1.json")!r})\n'
                'def authority():\n state=json.loads(gate.read_text())\n'
                ' assert state["operationId"]==value["binding"]["operationId"]\n'
                ' assert state["phase"]=="applying"\n'
                ' assert state["previousActive"]==value["previous"]\n'
                'native.authority=authority\n'
                'try: print(json.dumps(prove(value,native)))\n'
                'except ValueError as error:\n print(str(error),file=sys.stderr);sys.exit(1)\n')
            proof_tasks = yaml.safe_load((ROOT / 'tasks/upgrade-maintained-runners.yml').read_text())
            # This synthetic probe imports pytest-backed fixture Evidence.
            # Use the test environment's interpreter rather than assuming those
            # test-only dependencies exist in the host's production Python.
            proof_tasks[0]['ansible.builtin.command']['argv'] = [sys.executable, str(probe)]
            (root / 'upgrade-maintained-runners.yml').write_text(yaml.safe_dump(proof_tasks, sort_keys=False))
        return tasks, values, trace

    def test_owner_repaired_six_runners_complete_same_operation_without_restarting_them(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            original = {'reviewer.service': service(41, active=True, enabled='enabled'),
                        'production.service': service(enabled='enabled'),
                        'general.service': service(43, active=True, enabled='enabled'),
                        **{'pool-' + str(i) + '.service': service(enabled='enabled') for i in range(2, 7)}}
            tasks, values, _ = self.maintained_fixture(root, original, original, False)
            first = self.run_play(root, tasks[:1], values)
            self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
            saved = json.loads((root / 'gate/admission-v1.json').read_text())['previousActive']
            history = root / 'gate/historical-evidence'
            history.write_bytes(b'preserved original attempts\n')
            helper = root / 'relay-admission'
            for phase in ('recovery-required', 'applying'):
                subprocess.run([str(helper), 'phase', '--operation', OPERATION, '--phase', phase],
                               check=True, capture_output=True)
            repaired = {**original, 'production.service': service(52, active=True, enabled='enabled'),
                        **{'pool-' + str(i) + '.service': service(60 + i, active=True, enabled='enabled') for i in range(2, 7)}}
            tasks, values, trace = self.maintained_fixture(root, repaired, repaired, True)
            result = self.run_play(root, tasks, values)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn('RELAY_UPGRADE_ACTIVATION_VALIDATED=', result.stdout)
            self.assertFalse(trace.exists(), 'healthy repaired processes must not be restarted')
            self.assertEqual(json.loads((root / 'gate/admission-v1.json').read_text())['previousActive'], saved)
            subprocess.run([str(helper), 'phase', '--operation', OPERATION, '--phase', 'verified'],
                           check=True, capture_output=True)
            subprocess.run([str(helper), 'resume', '--operation', OPERATION], check=True, capture_output=True)
            self.assertEqual(json.loads((root / 'gate/admission-v1.json').read_text())['phase'], 'open')
            self.assertEqual(history.read_bytes(), b'preserved original attempts\n')

    def test_restored_runner_transport_loss_still_refuses_final_acceptance(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            original = {'reviewer.service': service(41, active=True, enabled='enabled'),
                        'production.service': service(enabled='enabled'),
                        'general.service': service(43, active=True, enabled='enabled'),
                        **{'pool-' + str(i) + '.service': service(enabled='enabled') for i in range(2, 7)}}
            tasks, values, _ = self.maintained_fixture(root, original, original, False)
            self.assertEqual(self.run_play(root, tasks[:1], values).returncode, 0)
            repaired = {**original, 'production.service': service(52, active=True, enabled='enabled'),
                        **{'pool-' + str(i) + '.service': service(60 + i, active=True, enabled='enabled') for i in range(2, 7)}}
            for phase in ('recovery-required', 'applying'):
                subprocess.run([str(root / 'relay-admission'), 'phase', '--operation', OPERATION, '--phase', phase],
                               check=True, capture_output=True)
            tasks, values, _ = self.maintained_fixture(root, repaired, repaired, True)
            # Inject a lost/replaced transport after the real snapshot/proof.
            changed = {**repaired, 'pool-2.service': service(99, active=True, enabled='enabled'),
                       'codex-relay-relay-manual-outcome.socket': socket_state()}
            tasks.insert(1, {'ansible.builtin.copy': {'dest': str(root / 'state.json'), 'content': json.dumps(changed)}})
            result = self.run_play(root, tasks, values)
            self.assertNotEqual(result.returncode, 0)
            self.assertTrue('RELAY_UPGRADE_SLOT_TRANSPORT_CHANGED' in result.stdout
                            or 'RELAY_RETAINED_ACTIVATION_MAINTAINED_RUNTIME_CHANGED' in result.stdout,
                            result.stdout + result.stderr)
            self.assertNotIn('RELAY_UPGRADE_ACTIVATION_VALIDATED=', result.stdout)
            self.assertEqual(json.loads((root / 'gate/admission-v1.json').read_text())['phase'], 'applying')

    def test_extra_slot_activity_and_live_transport_are_retained_in_the_same_operation(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            initial = {'reviewer.service': service(41, active=True, enabled='enabled'),
                       'production.service': service(), 'general.service': service(),
                       'pool-2.service': service(44, active=True, enabled='enabled')}
            final = {**initial, 'reviewer.service': service(51, active=True, enabled='enabled')}
            tasks, values, _ = self.fixture(root, initial, final, execution_slots=True)
            result = self.run_play(root, tasks, values)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            saved = json.loads((root / 'gate/admission-v1.json').read_text())['previousActive']
            self.assertEqual(saved['slot-pool-2'], {'active': True, 'enabled': 'enabled', 'load': 'loaded'})

    def test_replaced_extra_runner_transport_blocks_upgrade_completion(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            initial = {'reviewer.service': service(41, active=True, enabled='enabled'),
                       'production.service': service(), 'general.service': service(),
                       'pool-2.service': service(44, active=True, enabled='enabled')}
            final = {**initial, 'reviewer.service': service(51, active=True, enabled='enabled'),
                     'pool-2.service': service(54, active=True, enabled='enabled')}
            tasks, values, _ = self.fixture(root, initial, final, execution_slots=True)
            result = self.run_play(root, tasks, values)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('RELAY_UPGRADE_SLOT_TRANSPORT_CHANGED', result.stdout)
            self.assertNotIn('RELAY_UPGRADE_ACTIVATION_VALIDATED=', result.stdout)

    def test_active_reviewer_adopts_target_and_preserves_general_transport(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            initial = {'reviewer.service': service(41, active=True, enabled='enabled'),
                       'production.service': service(42, active=True, enabled='enabled'),
                       'general.service': service(43, active=True, enabled='enabled')}
            final = {**initial, 'reviewer.service': service(51, active=True, enabled='enabled'),
                     'production.service': service(52, active=True, enabled='enabled')}
            tasks, values, trace = self.fixture(root, initial, final)
            result = self.run_play(root, tasks, values)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(trace.read_text(), 'restart\n')
            self.assertIn('RELAY_UPGRADE_ACTIVATION_VALIDATED=' + HEAD, result.stdout)

    def test_inactive_and_unregistered_components_remain_off(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            initial = {'reviewer.service': service(), 'production.service': service(),
                       'general.service': service(43, active=True, enabled='enabled')}
            tasks, values, trace = self.fixture(root, initial, initial)
            result = self.run_play(root, tasks, values)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertFalse(trace.exists())

    def test_socket_activation_and_enabled_runtime_are_preserved(self):
        for active, enabled in ((True, 'enabled-runtime'), (True, 'disabled'), (False, 'disabled'), (False, 'enabled')):
            with self.subTest(active=active, enabled=enabled), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                states = {'reviewer.service': service(), 'production.service': service(), 'general.service': service(),
                          'codex-relay-relay-manual-outcome.socket': socket_state(active=active, enabled=enabled)}
                tasks, values, trace = self.fixture(root, states, states)
                result = self.run_play(root, tasks, values)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                saved = json.loads((root / 'gate/admission-v1.json').read_text())['previousActive']['manualOutcome']
                self.assertEqual(saved, {'active': active, 'enabled': enabled, 'load': 'loaded'})
                self.assertFalse(trace.exists())

    def test_absent_old_socket_remains_disabled_and_inactive_after_upgrade(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            initial = {'reviewer.service': service(41, active=True, enabled='enabled'),
                       'production.service': service(), 'general.service': service(),
                       'codex-relay-relay-manual-outcome.socket': socket_state(loaded=False)}
            final = {**initial, 'reviewer.service': service(51, active=True, enabled='enabled'),
                     'codex-relay-relay-manual-outcome.socket': socket_state()}
            tasks, values, _trace = self.fixture(root, initial, final)
            result = self.run_play(root, tasks, values)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            saved = json.loads((root / 'gate/admission-v1.json').read_text())['previousActive']
            self.assertEqual(set(saved), {'reviewer', 'production', 'general'})

    def test_old_three_component_snapshot_helper_upgrades_without_activating_new_socket(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            initial = {'reviewer.service': service(41, active=True, enabled='enabled'),
                       'production.service': service(), 'general.service': service(),
                       'codex-relay-relay-manual-outcome.socket': socket_state(loaded=False)}
            final = {**initial, 'reviewer.service': service(51, active=True, enabled='enabled'),
                     'codex-relay-relay-manual-outcome.socket': socket_state()}
            tasks, values, trace = self.fixture(root, initial, final, legacy_snapshot=True)
            result = self.run_play(root, tasks, values)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            saved = json.loads((root / 'gate/admission-v1.json').read_text())['previousActive']
            self.assertEqual(set(saved), {'reviewer', 'production', 'general'})
            self.assertEqual(trace.read_text(), 'restart\n')
            self.assertIn('RELAY_UPGRADE_ACTIVATION_VALIDATED=' + HEAD, result.stdout)

    def test_retained_apply_binds_first_reviewer_socket_migration_before_install(self):
        for socket_installed, helper_installed in ((False, False), (True, False), (True, True)):
            with (self.subTest(socket_installed=socket_installed, helper_installed=helper_installed),
                  tempfile.TemporaryDirectory() as temporary):
                root = Path(temporary)
                initial = {'reviewer.service': service(41, active=True, enabled='enabled'),
                           'production.service': service(), 'general.service': service(),
                           'reviewer.socket': socket_state(loaded=socket_installed)}
                final = {**initial, 'reviewer.service': service(51, active=True, enabled='enabled'),
                         'reviewer.socket': socket_state(active=True)}
                tasks, values, trace = self.fixture(root, initial, final)
                values.update(relay_reviewer_socket_activation=True, relay_reviewer_socket_service_name='reviewer.socket')
                if helper_installed:
                    helper = root / 'relay-reviewer-maintenance'
                    helper.write_text('#!/bin/sh\nexit 1\n')
                    helper.chmod(0o750)
                result = self.run_play(root, tasks, values)
                if socket_installed and not helper_installed:
                    self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertIn('RELAY_UPGRADE_REVIEWER_LEGACY_IDENTITY_UNPROVEN', result.stdout)
                    self.assertFalse((root / 'gate/admission-v1.json').exists())
                    self.assertFalse(trace.exists())
                else:
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    expected = [] if helper_installed else ['--migrate-legacy', '41']
                    self.assertEqual(json.loads((root / 'restart.argv').read_text()), expected)
                    self.assertIn('RELAY_UPGRADE_ACTIVATION_VALIDATED=' + HEAD, result.stdout)

    def test_old_helper_never_drops_present_socket_activity_or_enablement(self):
        for active, enabled in ((True, 'enabled-runtime'), (False, 'enabled'), (False, 'disabled')):
            with self.subTest(active=active, enabled=enabled), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                initial = {'reviewer.service': service(), 'production.service': service(), 'general.service': service(),
                           'codex-relay-relay-manual-outcome.socket': socket_state(active=active, enabled=enabled)}
                tasks, values, trace = self.fixture(root, initial, initial, legacy_snapshot=True)
                rejected = self.run_play(root, tasks, values)
                self.assertNotEqual(rejected.returncode, 0, rejected.stdout + rejected.stderr)
                self.assertIn('ADMISSION_SNAPSHOT_INVALID', rejected.stdout)
                self.assertIsNone(json.loads((root / 'gate/admission-v1.json').read_text())['previousActive'])
                self.assertFalse(trace.exists())

    def test_old_first_snapshot_remains_authority_after_new_socket_installation(self):
        for new_activity in (False, True):
            with self.subTest(new_activity=new_activity), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                original = {'reviewer.service': service(41, active=True, enabled='enabled'),
                            'production.service': service(), 'general.service': service(),
                            'codex-relay-relay-manual-outcome.socket': socket_state(loaded=False)}
                tasks, values, _trace = self.fixture(root, original, original, legacy_snapshot=True)
                first = self.run_play(root, tasks[:1], values)
                self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
                saved = json.loads((root / 'gate/admission-v1.json').read_text())['previousActive']
                helper = root / 'relay-admission'
                for phase in ('recovery-required', 'applying'):
                    subprocess.run([str(helper), 'phase', '--operation', OPERATION, '--phase', phase],
                                   check=True, text=True, capture_output=True)
                failed = {**original, 'reviewer.service': service(enabled='enabled'),
                          'codex-relay-relay-manual-outcome.socket': socket_state(active=new_activity)}
                restored = {**original, 'reviewer.service': service(51, active=True, enabled='enabled'),
                            'codex-relay-relay-manual-outcome.socket': socket_state()}
                tasks, values, trace = self.fixture(root, failed, restored)
                values['relay_admission_recovery_authorized'] = True
                recovered = self.run_play(root, tasks, values)
                self.assertEqual(recovered.returncode == 0, not new_activity, recovered.stdout + recovered.stderr)
                self.assertEqual(json.loads((root / 'gate/admission-v1.json').read_text())['previousActive'], saved)
                if new_activity:
                    self.assertIn('RELAY_UPGRADE_RETAINED_ACTIVITY_RECOVERY_REQUIRED', recovered.stdout)
                    self.assertFalse(trace.exists())
                else:
                    self.assertEqual(trace.read_text(), 'restart\n')
                    self.assertIn('RELAY_UPGRADE_ACTIVATION_VALIDATED=' + HEAD, recovered.stdout)

    def test_ambiguous_absent_socket_cannot_bypass_old_snapshot_contract(self):
        for old, new in (('SubState=dead', 'SubState=unknown'), ('UnitFileState=disabled', 'UnitFileState=unknown')):
            with self.subTest(field=new), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                initial = {'reviewer.service': service(), 'production.service': service(), 'general.service': service(),
                           'codex-relay-relay-manual-outcome.socket': socket_state(loaded=False).replace(old, new)}
                tasks, values, trace = self.fixture(root, initial, initial, legacy_snapshot=True)
                rejected = self.run_play(root, tasks, values)
                self.assertNotEqual(rejected.returncode, 0, rejected.stdout + rejected.stderr)
                self.assertIn('RELAY_UPGRADE_SERVICE_ACTIVITY_UNPROVEN', rejected.stdout)
                self.assertFalse((root / 'gate/admission-v1.json').exists())
                self.assertFalse(trace.exists())

    def test_lost_health_enablement_or_transport_never_yields_activation_proof(self):
        initial = {'reviewer.service': service(41, active=True, enabled='enabled'),
                   'production.service': service(42, active=True, enabled='enabled'),
                   'general.service': service(43, active=True, enabled='enabled')}
        final = {**initial, 'reviewer.service': service(51, active=True, enabled='enabled'),
                 'production.service': service(52, active=True, enabled='enabled')}
        for unit, changed, error in (
            ('production.service', service(), 'Require previously active services to become healthy in the same operation'),
            ('production.service', service(52, active=True), 'RELAY_UPGRADE_SERVICE_ACTIVATION_UNPROVEN'),
            ('general.service', service(53, active=True, enabled='enabled'), 'RELAY_UPGRADE_GENERAL_TRANSPORT_CHANGED'),
        ):
            with self.subTest(unit=unit), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                tasks, values, _trace = self.fixture(root, initial, {**final, unit: changed})
                result = self.run_play(root, tasks, values)
                self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn(error, result.stdout)
                self.assertNotIn('RELAY_UPGRADE_ACTIVATION_VALIDATED=', result.stdout)

    def test_unauthorized_activation_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            initial = {'reviewer.service': service(41, active=True, enabled='enabled'),
                       'production.service': service(), 'general.service': service()}
            final = {**initial, 'production.service': service(52, active=True, enabled='enabled')}
            tasks, values, _trace = self.fixture(root, initial, final)
            result = self.run_play(root, tasks, values)
            self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn('RELAY_UPGRADE_SERVICE_ACTIVATION_UNPROVEN', result.stdout)

    def test_successful_noop_restart_helper_cannot_claim_process_adoption(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            initial = {'reviewer.service': service(41, active=True, enabled='enabled'),
                       'production.service': service(), 'general.service': service()}
            tasks, values, _trace = self.fixture(root, initial, initial)
            result = self.run_play(root, tasks, values)
            self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn('RELAY_UPGRADE_ACTIVE_PROCESS_NOT_REPLACED', result.stdout)
            self.assertNotIn('RELAY_UPGRADE_ACTIVATION_VALIDATED=', result.stdout)

    def test_failed_activation_recovers_original_activity_and_never_starts_originally_off_runner(self):
        for production_active in (True, False):
            with self.subTest(production_active=production_active), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                original = {'reviewer.service': service(41, active=True, enabled='enabled'),
                            'production.service': service(42, active=True, enabled='enabled') if production_active else service(),
                            'general.service': service(43, active=True, enabled='enabled')}
                failed = {**original, 'reviewer.service': service(enabled='enabled'),
                          'production.service': service(enabled='enabled') if production_active else service()}
                tasks, values, _trace = self.fixture(root, original, failed)
                rejected = self.run_play(root, tasks, values)
                self.assertNotEqual(rejected.returncode, 0, rejected.stdout + rejected.stderr)
                saved = json.loads((root / 'gate/admission-v1.json').read_text())['previousActive']
                self.assertTrue(saved['reviewer']['active'])
                self.assertEqual(saved['production']['active'], production_active)
                helper = root / 'relay-admission'
                for phase in ('recovery-required', 'applying'):
                    subprocess.run([str(helper), 'phase', '--operation', OPERATION, '--phase', phase],
                                   check=True, text=True, capture_output=True)
                recovered = {**original, 'reviewer.service': service(51, active=True, enabled='enabled'),
                             'production.service': service(52, active=True, enabled='enabled') if production_active else service()}
                tasks, values, trace = self.fixture(root, failed, recovered)
                # Observed failed state cannot supply new activation authority.
                unauthorized = self.run_play(root, tasks, values)
                self.assertNotEqual(unauthorized.returncode, 0, unauthorized.stdout + unauthorized.stderr)
                self.assertIn('RELAY_UPGRADE_RETAINED_ACTIVITY_RECOVERY_REQUIRED', unauthorized.stdout)
                self.assertEqual(json.loads((root / 'gate/admission-v1.json').read_text())['previousActive'], saved)
                values['relay_admission_recovery_authorized'] = True
                accepted = self.run_play(root, tasks, values)
                self.assertEqual(accepted.returncode, 0, accepted.stdout + accepted.stderr)
                self.assertEqual(trace.read_text(), 'restart\n')
                self.assertEqual(json.loads((root / 'gate/admission-v1.json').read_text())['previousActive'], saved)
                self.assertIn('RELAY_UPGRADE_ACTIVATION_VALIDATED=' + HEAD, accepted.stdout)

    def test_recovery_never_restarts_a_lost_general_transport(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            original = {'reviewer.service': service(), 'production.service': service(),
                        'general.service': service(43, active=True, enabled='enabled')}
            tasks, values, _trace = self.fixture(root, original, original)
            first = self.run_play(root, tasks[:1], values)
            self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
            failed = {**original, 'general.service': service(enabled='enabled')}
            tasks, values, trace = self.fixture(root, failed, original)
            values['relay_admission_recovery_authorized'] = True
            result = self.run_play(root, tasks, values)
            self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn('RELAY_UPGRADE_RETAINED_ACTIVITY_RECOVERY_REQUIRED', result.stdout)
            self.assertFalse(trace.exists())

    def test_active_general_unit_allows_live_partof_removal_and_refuses_other_drift(self):
        source = yaml.safe_load((ROOT / 'roles/relay_runner/tasks/main.yml').read_text())
        selected = [task for task in source if task['name'] in (
            'Read the active general transport unit before managed reconciliation',
            'Refuse general transport changes that require process replacement',
        )]
        for drift in (False, True):
            with self.subTest(drift=drift), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                role = root / 'roles/relay_runner'
                (role / 'tasks').mkdir(parents=True)
                (role / 'templates').mkdir()
                (role / 'tasks/main.yml').write_text(yaml.safe_dump(selected, sort_keys=False))
                shutil.copy(ROOT / 'roles/relay_runner/templates/relay-runner.service.j2', role / 'templates')
                values = instance(True)
                values.update(relay_upgrade_lifecycle_managed=True,
                              relay_upgrade_lifecycle_general_was_active=True,
                              relay_runner_service_unit_path=str(root / 'general.service'))
                template = Environment(undefined=StrictUndefined, trim_blocks=True,
                                       keep_trailing_newline=True).from_string(
                    (role / 'templates/relay-runner.service.j2').read_text())
                candidate = template.render(values)
                old = candidate.replace('After=network-online.target reviewer-mcp.service\n',
                    'After=network-online.target reviewer-mcp.service\nPartOf=reviewer-mcp.service\n')
                if drift:
                    old = old.replace('Restart=on-failure', 'Restart=always')
                (root / 'general.service').write_text(old)
                result = self.run_play(root, [{'ansible.builtin.include_role': {'name': 'relay_runner'}}], values)
                self.assertEqual(result.returncode == 0, not drift, result.stdout + result.stderr)
                if drift:
                    self.assertIn('RELAY_UPGRADE_GENERAL_TRANSPORT_RESTART_REQUIRED', result.stdout)

    def test_commit_point_follows_installed_identity_and_transport_proof(self):
        site = (ROOT / 'site.yml').read_text()
        ordering = (
            'tasks/upgrade-lifecycle-snapshot.yml', 'tasks/production-operation-state-begin.yml',
            'ansible.builtin.meta: flush_handlers', 'tasks/upgrade-lifecycle-activate.yml',
            'tasks/production-reviewer-process-validation.yml', 'tasks/installed-identity.yml',
            'tasks/upgrade-lifecycle-validation.yml', 'tasks/production-operation-state-clear.yml',
            'PRODUCTION_APPLY_VALIDATED=',
        )
        positions = [site.index(marker) for marker in ordering]
        self.assertEqual(positions, sorted(positions))

    def test_live_general_identity_change_requires_recovery_instead_of_success(self):
        source = yaml.safe_load((ROOT / 'roles/relay_runner/tasks/general-runtime.yml').read_text())
        guard = next(task for task in source if task['name'] ==
                     'Refuse stale identity or supplementary groups in the live general transport')
        for active, changed in ((True, False), (True, True), (False, True)):
            with self.subTest(active=active, changed=changed), tempfile.TemporaryDirectory() as temporary:
                result = self.run_play(Path(temporary), [guard], {
                    'relay_upgrade_lifecycle_managed': True,
                    'relay_upgrade_lifecycle_general_was_active': active,
                    'relay_general_runtime_identity': {'changed': changed},
                })
                self.assertEqual(result.returncode == 0, not (active and changed), result.stdout + result.stderr)
                if active and changed:
                    self.assertIn('RELAY_UPGRADE_GENERAL_TRANSPORT_IDENTITY_RESTART_REQUIRED', result.stdout)
