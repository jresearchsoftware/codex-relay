"""Deterministic checks for the bounded production operator boundary."""

from contextlib import contextmanager
import os
from pathlib import Path
import shutil
import subprocess
import unittest

from jinja2 import Environment, StrictUndefined, meta
import yaml


ROOT = Path(__file__).resolve().parents[1]
PRODUCTION_HOST = "192.0.2.10"
PRODUCTION_RUNNER = "relay-production-relay"


def privileged_linux_fixture_available():
    if os.environ.get("RELAY_TEST_DISPOSABLE") != "1":
        return False
    if os.name == "nt" or shutil.which("bash") is None or shutil.which("sudo") is None:
        return False
    if subprocess.run(
        ["bash", "-c", '[[ "$(uname -s)" == "Linux" ]]'], check=False, capture_output=True
    ).returncode != 0:
        return False
    return (
        subprocess.run(["sudo", "-n", "true"], check=False, capture_output=True).returncode == 0
        and subprocess.run(["id", "nobody"], check=False, capture_output=True).returncode == 0
    )


@contextmanager
def protected_fixture_directory():
    """Use a fixed protected ancestor even when pytest itself is unprivileged."""
    directory = Path(subprocess.check_output(
        ["sudo", "-n", "mktemp", "-d", "/run/relay-production-boundary-XXXXXXXX"], text=True).strip())
    try:
        subprocess.run(["sudo", "-n", "chown", f"{os.getuid()}:{os.getgid()}", str(directory)], check=True)
        directory.chmod(0o755)
        yield directory
    finally:
        subprocess.run(["sudo", "-n", "chown", "-R", "--no-dereference",
                        f"{os.getuid()}:{os.getgid()}", str(directory)], check=True)
        subprocess.run(["sudo", "-n", "chmod", "-R", "u+rwX", str(directory)], check=True)
        shutil.rmtree(directory)




class ProductionBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.group_vars = (ROOT / "group_vars" / "all.yml").read_text(encoding="utf-8")
        self.runner = (ROOT / "roles" / "relay_runner" / "tasks" / "main.yml").read_text(encoding="utf-8")
        self.local_apply = (ROOT / "roles" / "relay_runner" / "templates" / "relay-production-local-apply.j2").read_text(encoding="utf-8")
        self.local_apply_sudoers = (ROOT / "roles" / "relay_runner" / "templates" / "relay-production-local-apply.sudoers.j2").read_text(encoding="utf-8")
        self.local_apply_tasks = (ROOT / "roles" / "relay_runner" / "tasks" / "production-local-apply.yml").read_text(encoding="utf-8")








    def render_runner_policy(self, profile):
        source = (ROOT / "roles/relay_runner/templates/relay-runner.service.j2").read_text(encoding="utf-8")
        if profile == "production":
            source += (ROOT / "roles/relay_runner/templates/relay-runner-production-local-apply.conf.j2").read_text(encoding="utf-8")
        environment = Environment(undefined=StrictUndefined)
        context = {
            name: f"/fixture/{name}" for name in meta.find_undeclared_variables(environment.parse(source))
        }
        context.update(relay_deployment_profile=profile, relay_runner_labels=["fixture"])
        return environment.from_string(source).render(context)

    def test_production_sandbox_adds_only_root_owned_staging(self):
        policies = {profile: self.render_runner_policy(profile) for profile in ("production", "qualification")}
        writable = {
            profile: set(" ".join(line.split("=", 1)[1] for line in policy.splitlines()
                                 if line.startswith("ReadWritePaths=")).split())
            for profile, policy in policies.items()
        }
        self.assertEqual(writable["production"] - writable["qualification"],
                         {"/fixture/relay_production_local_apply_stage_root"})
        self.assertTrue(writable["qualification"] <= writable["production"])
        for policy in policies.values():
            for directive in ("ProtectSystem=strict", "ProtectHome=true", "PrivateTmp=true",
                              "User=/fixture/relay_runner_user", "Group=/fixture/relay_runner_group"):
                self.assertIn(directive, policy.splitlines())
        self.assertIn("mode: '0700'", self.local_apply_tasks)
        self.assertIn("owner: root\n    group: root\n    mode: '0700'", self.local_apply_tasks)

    def test_host_namespace_transition_is_fixed_and_after_root_staging(self):
        transition = "/usr/bin/nsenter --mount=/proc/1/ns/mnt --"
        self.assertEqual(self.local_apply.count(transition), 1)
        self.assertLess(self.local_apply.index("runner_git archive"), self.local_apply.index(transition))
        self.assertLess(self.local_apply.index("STAGED_HEAD_MARKER_INVALID"), self.local_apply.index(transition))
        self.assertIn("/usr/bin/env -i HOME=/root PATH=/usr/bin:/bin", self.local_apply)
        self.assertNotIn("nsenter", self.local_apply_sudoers)

    def test_apply_reconciles_runner_sandbox_without_restarting_its_job(self):
        template_name = "relay-runner-production-local-apply.conf.j2"
        self.assertIn(f"src: {template_name}", self.local_apply_tasks)
        self.assertLess(self.local_apply_tasks.index("mode: '0700'"),
                        self.local_apply_tasks.index(f"src: {template_name}"))
        unit = next(task for task in yaml.safe_load(self.local_apply_tasks)
                    if task.get("ansible.builtin.template", {}).get("src") == template_name)
        self.assertEqual(Environment(undefined=StrictUndefined).from_string(
            unit["ansible.builtin.template"]["dest"]).render(
                relay_production_runner_service_name="relay-runner.service"),
                         "/etc/systemd/system/relay-runner.service.d/production-local-apply.conf")
        handlers = yaml.safe_load((ROOT / "roles/relay_runner/handlers/main.yml").read_text(encoding="utf-8"))
        selected = [handler for handler in handlers if handler["name"] in unit["notify"]]
        self.assertEqual(len(selected), 1)
        self.assertEqual(selected[0]["ansible.builtin.systemd"], {"daemon_reload": True})
        self.assertNotIn("try-restart", str(handlers))

    @unittest.skipUnless(
        privileged_linux_fixture_available(),
        "Linux passwordless sudo and the nobody identity are required for the privilege-boundary fixture",
    )
    def test_hostile_runner_git_config_never_executes_across_the_root_boundary(self):
        """A real root helper must stage as root without consulting runner Git metadata."""
        self.run_local_apply_fixture(sandbox=False)

    @unittest.skipUnless(privileged_linux_fixture_available(),
                         "authorized disposable Linux TEST with passwordless sudo is required")
    def test_runner_mount_namespace_staging_and_privileged_host_apply(self):
        """Reproduce EROFS, expose just staging, retain DAC, then exercise the fixed helper."""
        self.run_local_apply_fixture(sandbox=True)

    def run_local_apply_fixture(self, *, sandbox):
        # All code ancestors are genuinely protected. The runner can traverse
        # the fixture and owns only its checkout; root owns the selected release.
        with protected_fixture_directory() as fixture_root:
            checkout_root = fixture_root / "checkout"
            stage_root = fixture_root / "stage"
            audit_root = fixture_root / "audit"
            checkout_root.mkdir()
            stage_root.mkdir()
            audit_root.mkdir()
            runner_script = checkout_root / "deploy" / "relay.json"
            runner_script.parent.mkdir(parents=True)
            runner_script.write_text('{}\n')
            product = fixture_root / 'product'
            product_input = fixture_root / 'product-input'
            probe = product_input / 'deploy/relay-deploy.py'
            probe.parent.mkdir(parents=True)
            probe.write_text(
                'import os,sys,subprocess\n'
                'from pathlib import Path\n'
                'assert os.geteuid()==0 and os.environ["HOME"]=="/root" and os.environ["PATH"]=="/usr/bin:/bin"\n'
                'assert "ANSIBLE_CONFIG" not in os.environ\n'
                'source=Path(__file__).resolve().parents[1]\n'
                'product_head=source.parent.name\n'
                f'assert source==Path({str(product)!r})/"releases"/product_head/"reviewed-source"\n'
                'assert len(product_head)==40 and all(c in "0123456789abcdef" for c in product_head)\n'
                'config=Path(sys.argv[2]);head=sys.argv[-1]\n'
                'assert sys.argv[1:]==["--config",str(config),"--phase","apply","--local-reconcile",'
                '"--expected-installed-head",product_head,"--workflow-consumer-revision",head,"--consumer-revision",head]\n'
                'assert config.name=="relay.json" and config.parent.name=="deploy"\n'
                'stage=config.parent.parent\n'
                f'assert stage.parent==Path({str(stage_root)!r}) and stage.name.startswith(head+".")\n'
                'assert stage.stat().st_uid==0 and stage.stat().st_mode & 0o777==0o700\n'
                'marker=stage/".production-local-apply-head"\n'
                'assert marker.read_text()==head+"\\n" and marker.stat().st_mode & 0o777==0o400\n'
                'os.chdir(stage)\n'
                'assert subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip()==head\n'
                'assert subprocess.check_output(["git","rev-list","--count","HEAD"],text=True).strip()=="1"\n'
                'assert not subprocess.run(["git","config","--get","core.fsmonitor"],capture_output=True).stdout\n'
                'assert Path(".git/config").stat().st_uid==0 and not Path(".git/objects/info/alternates").exists()\n'
                f'Path({str(audit_root / "staged-execution-identity")!r}).write_text("root")\n'
                f'Path({str(audit_root / "staged-tree-identity")!r}).write_text(subprocess.check_output(["git","ls-tree","-r",head,"--","deploy/relay.json"],text=True))\n'
                f'Path({str(audit_root / "product-execution-identity")!r}).write_text(product_head)\n'
                'print("PRODUCTION_APPLY_VALIDATED="+head)\n')
            # Only the final product callee is a probe. The generated shell,
            # protected source checks, Git export and kernel transport are real.
            for name in ['deploy/config.py', 'deploy/installed_config.py', 'deploy/deployment_lock.py',
                         'deploy/ansible_transport.py', 'consumer/consumer-config.mjs',
                         'deploy/native_installation.py', 'deploy/native_maintenance.py']:
                path = product_input / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text('/* protected fixture */\n' if name.endswith('.mjs') else '# protected fixture\n')
            for command in [
                ['git', 'init', '-q', '--template='], ['git', 'add', '.'],
                ['git', '-c', 'user.name=fixture', '-c', 'user.email=fixture@example.invalid',
                 'commit', '-qm', 'fixed protected product probe'],
            ]:
                subprocess.run(command, cwd=product_input, check=True)
            product_head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=product_input, text=True).strip()
            release = product / 'releases' / product_head
            shutil.copytree(product_input, release / 'reviewed-source', ignore=shutil.ignore_patterns('.git'))
            (product / 'current').symlink_to(release)
            for command in (
                ["git", "init", "-q"],
                ["git", "-c", "user.name=fixture", "-c", "user.email=fixture@example.invalid", "commit", "--allow-empty", "-qm", "parent omitted from staging"],
                ["git", "add", "deploy/relay.json"],
                ["git", "-c", "user.name=fixture", "-c", "user.email=fixture@example.invalid", "commit", "-qm", "fixture"],
                ["git", "remote", "add", "origin", "https://github.com/example/relay-consumer.git"],
            ):
                subprocess.run(command, cwd=checkout_root, check=True)
            actual_head = subprocess.run(
                ["git", "rev-parse", "HEAD"], cwd=checkout_root, capture_output=True, text=True, check=True
            ).stdout.strip()
            expected_tree = subprocess.run(
                ["git", "ls-tree", "-r", actual_head, "--", "deploy/relay.json"],
                cwd=checkout_root, capture_output=True, text=True, check=True,
            ).stdout
            helper = self.local_apply.replace("{{ relay_production_local_apply_checkout_root }}", str(checkout_root))
            helper = helper.replace("{{ relay_production_local_apply_stage_root }}", str(stage_root))
            helper = helper.replace("{{ relay_runner_user }}", "nobody")
            helper = helper.replace("{{ relay_github_repository }}", "example/relay-consumer")
            helper = helper.replace("{{ relay_consumer_deployment_config_relative }}", "deploy/relay.json")
            helper = helper.replace("{{ relay_install_root }}", str(product))
            helper = Environment(undefined=StrictUndefined).from_string(helper).render()
            helper_path = fixture_root / "relay-production-local-apply"
            helper_path.write_text(helper, encoding="utf-8")
            helper_path.chmod(0o750)
            sandbox_path = fixture_root / "sandbox.sh"
            sandbox_path.write_text(
                "#!/bin/bash\nset -euo pipefail\n"
                "fixture=$1; stage=$2; helper=$3; head=$4\n"
                "mount --make-rprivate /\n"
                "mount --bind \"$fixture\" \"$fixture\"\n"
                "mount --bind \"$stage\" \"$stage\"\n"
                "mount -o remount,bind,ro \"$fixture\"\n"
                "mount -o remount,bind,ro \"$stage\"\n"
                "set +e\noutput=$(\"$helper\" \"$head\" 2>&1); rc=$?\nset -e\n"
                "[[ $rc != 0 && $output == *'Read-only file system'* ]]\n"
                "printf 'ORIGINAL_STAGING_EROFS_REPRODUCED\\n'\n"
                "mount -o remount,bind,rw \"$stage\"\n"
                "if runuser -u nobody -- ls \"$stage\"; then exit 91; fi\n"
                "if runuser -u nobody -- mktemp -d \"$stage/runner.XXXXXXXX\"; then exit 92; fi\n"
                "[[ $(stat -c '%U:%G:%a' \"$stage\") == root:root:700 ]]\n"
                "if touch \"$fixture/audit/forbidden\"; then exit 93; fi\n"
                "printf 'RUNNER_DAC_AND_SIBLING_READ_ONLY_VALIDATED\\n'\n"
                "ANSIBLE_CONFIG=/untrusted \"$helper\" \"$head\"\n"
                "[[ -z $(ls -A \"$stage\") ]]\n"
                "if touch \"$fixture/audit/after-helper\"; then exit 94; fi\n",
                encoding="utf-8",
            )
            # This location is writable by both identities: execution as either
            # runner or root must leave observable evidence, rather than EACCES.
            fsmonitor_identity = checkout_root / "fsmonitor-identity"
            fsmonitor = fixture_root / "hostile-fsmonitor"
            fsmonitor.write_text("#!/bin/sh\n/usr/bin/id -u > " + str(fsmonitor_identity) + "\n", encoding="utf-8")
            fsmonitor.chmod(0o755)
            subprocess.run(["git", "config", "core.fsmonitor", str(fsmonitor)], cwd=checkout_root, check=True)
            for path in [fixture_root, *fixture_root.rglob('*')]:
                if not path.is_symlink():
                    path.chmod(0o755 if path.is_dir() else 0o644)
            helper_path.chmod(0o750)
            fsmonitor.chmod(0o755)
            subprocess.run(["sudo", "-n", "chown", "-R", "--no-dereference", "root:root", str(fixture_root)], check=True)
            subprocess.run(["sudo", "-n", "chown", "-R", "nobody:nogroup", str(checkout_root)], check=True)
            subprocess.run(["sudo", "-n", "chown", "root:root", str(stage_root)], check=True)
            subprocess.run(["sudo", "-n", "chmod", "0700", str(stage_root)], check=True)
            command = ["sudo", "-n", str(helper_path), actual_head]
            if sandbox:
                command = ["sudo", "-n", "unshare", "--mount", "/bin/bash", str(sandbox_path),
                           str(fixture_root), str(stage_root), str(helper_path), actual_head]
            result = subprocess.run(command, capture_output=True, text=True, timeout=60)
            self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
            self.assertIn(f"PRODUCTION_APPLY_VALIDATED={actual_head}", result.stdout)
            self.assertEqual(result.stdout.count(f"PRODUCTION_APPLY_VALIDATED={actual_head}"), 1)
            if sandbox:
                self.assertIn("ORIGINAL_STAGING_EROFS_REPRODUCED", result.stdout)
                self.assertIn("RUNNER_DAC_AND_SIBLING_READ_ONLY_VALIDATED", result.stdout)
            self.assertFalse(fsmonitor_identity.exists(), "runner Git config executed during the root helper path")
            # The staged root script inherits umask 077; keep its evidence private.
            identity = subprocess.run(
                ["sudo", "-n", "cat", str(audit_root / "staged-execution-identity")],
                capture_output=True, text=True, check=True,
            ).stdout
            self.assertEqual(identity, "root")
            tree_identity = subprocess.run(
                ["sudo", "-n", "cat", str(audit_root / "staged-tree-identity")],
                capture_output=True, text=True, check=True,
            ).stdout
            self.assertEqual(tree_identity, expected_tree)
            product_identity = subprocess.check_output(
                ["sudo", "-n", "cat", str(audit_root / "product-execution-identity")], text=True)
            self.assertEqual(product_identity, product_head)







if __name__ == "__main__":
    unittest.main()
