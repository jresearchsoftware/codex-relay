"""Regression checks for relay fresh-host systemd lifecycle gates."""

import os
import shutil
import subprocess
import unittest
from pathlib import Path

from jinja2 import Environment, StrictUndefined
import yaml


ROOT = Path(__file__).resolve().parents[1]
RUNNER_TASKS = ROOT / "roles" / "relay_runner" / "tasks" / "main.yml"
RUNNER_SERVICE = ROOT / "roles" / "relay_runner" / "templates" / "relay-runner.service.j2"
RUNNER_REGISTRATION = ROOT / "roles" / "relay_runner" / "templates" / "relay-runner-registration.j2"
RUNNER_ARCHIVE_CHECK = ROOT / "roles" / "relay_runner" / "files" / "relay-runner-archive-check.py"


def planned_service_action(check_mode, unit_exists):
    """Model the systemd boundary without invoking a live service manager."""
    if check_mode and not unit_exists:
        return "VALIDATE_PLAN_ONLY"
    return "ENFORCE_DESIRED_STATE"


class RunnerLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.lifecycle_tasks = {'runner': RUNNER_TASKS.read_text(encoding='utf-8')}

    def test_fresh_absent_unit_check_mode_validates_plan_without_systemd_call(self):
        self.assertEqual(planned_service_action(True, False), "VALIDATE_PLAN_ONLY")
        self.assertIn('RUNNER_CHECK_MODE_PLANNED_STATE', self.lifecycle_tasks['runner'])
        self.assertIn('ansible.builtin.stat', self.lifecycle_tasks['runner'])

    def test_post_apply_reconcile_check_mode_enforces_existing_unit_state(self):
        self.assertEqual(planned_service_action(True, True), "ENFORCE_DESIRED_STATE")
        self.assertIn("relay_runner_unit.stat.exists", self.lifecycle_tasks["runner"])
        self.assertIn("relay_runner_service_enabled", self.lifecycle_tasks["runner"])

    def test_registration_and_enablement_remain_gated(self):
        for marker in (
            "relay_runner_registration_authorized",
            "relay_runner_registration_completed",
            "relay_runner_repository == relay_github_repository",
        ):
            self.assertIn(marker, self.lifecycle_tasks["runner"])

    def test_pinned_package_and_mutable_state_are_source_controlled(self):
        tasks = self.lifecycle_tasks["runner"]
        for marker in (
            "relay_runner_package_version",
            "relay_runner_package_sha256",
            "relay_runner_package_url",
            "relay-runner-archive-check.py",
            "RUNNER_PACKAGE_ARCHIVE_INVALID",
            "RUNNER_INSTALLED_VERSION_MISMATCH",
            "relay_runner_root",
            "relay_runner_work_root",
        ):
            self.assertIn(marker, tasks)
        self.assertNotIn("current/bin/actions-runner", tasks)
        self.assertIn("ReadWritePaths={{ relay_runner_root }} {{ relay_runner_work_root }} {{ relay_runner_home }} {{ relay_log_root }}", RUNNER_SERVICE.read_text(encoding="utf-8"))

    def test_runner_diagnostics_are_mutable_runner_owned_state(self):
        tasks = self.lifecycle_tasks["runner"]
        for marker in (
            "{{ relay_runner_root }}/_diag",
            "relay_runner_diagnostic_files",
            "relay_runner_post_probe_diagnostic_files",
            "Enforce runner ownership of all diagnostic files after probes",
            "mode: '0750'",
            '"0600" if item.mode == "0600" else "0640"',
        ):
            self.assertIn(marker, tasks)
        self.assertIn("ReadWritePaths={{ relay_runner_root }} {{ relay_runner_work_root }} {{ relay_runner_home }} {{ relay_log_root }}", RUNNER_SERVICE.read_text(encoding="utf-8"))
        self.assertLess(tasks.index("Create runner diagnostic namespace"), tasks.index("Verify installed runner reports a valid native version"))
        self.assertIn("become_user: '{{ relay_runner_user }}'", tasks)
        self.assertLess(tasks.index("Enforce runner ownership of all diagnostic files after probes"), tasks.index("Install owner-mediated runner registration helper"))

    def test_registration_helper_never_places_token_in_argv_or_persists_it(self):
        helper = RUNNER_REGISTRATION.read_text(encoding="utf-8")
        for marker in ("ACTIONS_RUNNER_INPUT_TOKEN", "read -r -s", "RUNNER_REGISTRATION_PASS", "REGISTRATION_STATE_AMBIGUOUS", "normalize_diagnostics", "runuser --preserve-environment --user '{{ relay_runner_user }}'", "disable_update=$disable_update", "version=$runner_version"):
            self.assertIn(marker, helper)
        self.assertNotIn("--disableupdate", helper)
        self.assertNotIn("--token", helper)
        self.assertNotIn("GITHUB_APP", helper)
        self.assertIn("unset registration_value ACTIONS_RUNNER_INPUT_TOKEN", helper)

    def test_production_registration_targets_only_the_restricted_org_group(self):
        environment = Environment(undefined=StrictUndefined)
        template = environment.from_string(RUNNER_REGISTRATION.read_text(encoding="utf-8"))
        variables = yaml.safe_load((ROOT / "group_vars" / "all.yml").read_text(encoding="utf-8"))
        for profile, url, group_args in (
            ("production", "https://github.com/example",
             "registration_group_args=(--runnergroup 'relay-production')"),
        ):
            with self.subTest(profile=profile):
                helper = template.render(
                    variables, relay_deployment_profile=profile,
                    relay_runner_registration_scope='organization' if profile == 'production' else 'repository',
                )
                if os.name != "nt" and shutil.which("bash"):
                    syntax = subprocess.run(["bash", "-n"], input=helper, text=True,
                                            capture_output=True, check=False)
                    self.assertEqual(syntax.returncode, 0, syntax.stderr)
                self.assertIn(f"--url '{url}'", helper)
                self.assertIn(group_args, helper)
                self.assertEqual(helper.count("exec ./config.sh"), 1)
                self.assertIn('"${registration_group_args[@]}"', helper)
                self.assertNotIn("--token", helper)
                self.assertIn("state=reused", helper)
                if profile == "qualification":
                    self.assertNotIn("--runnergroup", helper)
                else:
                    self.assertNotIn("--url 'https://github.com/example/relay-consumer'", helper)

    def test_registration_binding_rejects_the_old_production_repository_scope(self):
        tasks = yaml.safe_load(self.lifecycle_tasks["runner"])
        binding = next(task for task in tasks if task["name"] ==
                       "Detect and validate factual runner registration completion")
        expressions = [Environment(undefined=StrictUndefined).compile_expression(expression)
                       for expression in binding["ansible.builtin.assert"]["that"]]
        for profile in ("production",):
            expected_url = ("https://github.com/example" if profile == "production"
                            else "https://github.com/example/relay-consumer")
            for url in ("https://github.com/example",
                        "https://github.com/example/relay-consumer",
                        "https://github.com/untrusted"):
                for name, work in (("expected-runner", "/work"), ("wrong", "/work"),
                                   ("expected-runner", "/wrong")):
                    with self.subTest(profile=profile, url=url, name=name, work=work):
                        values = {
                            "relay_github_repository": "example/relay-consumer",
                            "relay_deployment_profile": profile,
                            "relay_runner_registration_scope": "organization" if profile == "production" else "repository",
                            "relay_runner_name": "expected-runner",
                            "relay_runner_work_root": "/work",
                            "relay_runner_registration_state": {
                                "gitHubUrl": url, "agentName": name, "workFolder": work,
                            },
                        }
                        self.assertEqual(all(expression(**values) for expression in expressions),
                                         url == expected_url and name == "expected-runner" and work == "/work")

    def test_archive_validator_rejects_links_and_path_traversal(self):
        validator = RUNNER_ARCHIVE_CHECK.read_text(encoding="utf-8")
        for marker in ("UNSAFE_MEMBER_PATH", "UNSAFE_LINK_TARGET", "MALFORMED_ARCHIVE", "REQUIRED_ENTRYPOINT_MISSING", "RUNNER_ARCHIVE_VALID version={sys.argv[2]}"):
            self.assertIn(marker, validator)


if __name__ == "__main__":
    unittest.main()

# Executing the actual fixed owner activation wrapper substitutes only its
# service/registration I/O. It never invokes a real service manager or API.
import tempfile
import pytest
@pytest.mark.skipif(os.name!='posix' or os.geteuid()!=0,reason='native protected owner fixture required')
@pytest.mark.parametrize('failed',['none','maintenance','registration','systemctl'])
def test_fixed_native_runner_activation_stops_at_first_failed_owner_boundary(failed):
    with tempfile.TemporaryDirectory(prefix='relay-native-runner-enable-',dir='/run') as tmp:
        root=Path(tmp)
        trace=root/'trace'
        for name in ('relay-native-maintenance','relay-runner-registration','systemctl'):
            path=root/name
            stage={'relay-native-maintenance':'maintenance','relay-runner-registration':'registration','systemctl':'systemctl'}[name]
            path.write_text('#!/bin/bash\nset -eu\nprintf "%s\\n" "'+stage+':$*" >> '+str(trace)+'\n'+
                ('exit 7\n' if failed==stage else 'if [[ "${1:-}" == is-active ]]; then printf "active\\n"; fi\n'))
            path.chmod(0o750)
        source=(ROOT/'roles/relay_runtime/templates/relay-runner-enable-start.j2').read_text()
        helper=root/'enable'
        helper.write_text(Environment(undefined=StrictUndefined).from_string(source).render(
            relay_install_root=str(root),relay_production_operation_state_path=str(root/'operation'),
            relay_production_runner_service_name='fixture-runner.service').replace('/usr/bin/systemctl',str(root/'systemctl')))
        helper.chmod(0o750)
        result=subprocess.run([str(helper)],capture_output=True,text=True)
        calls=trace.read_text().splitlines()
        all_calls=['maintenance:verify','registration:','systemctl:enable --now fixture-runner.service','systemctl:is-active fixture-runner.service']
        expected={'maintenance':1,'registration':2,'systemctl':3,'none':4}[failed]
        assert calls==all_calls[:expected]
        assert (result.returncode==0)==(failed=='none'),result.stdout+result.stderr
        assert ('RELAY_PRODUCTION_RUNNER_ACTIVE' in result.stdout)==(failed=='none')
