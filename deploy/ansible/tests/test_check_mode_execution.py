"""Backend check-mode execution lessons extracted from the consumer workflow."""
import copy, json, os, shutil, subprocess, tempfile, unittest
from pathlib import Path
import yaml
ROOT=Path(__file__).resolve().parents[3]
HEAD='a'*40
def linux_ansible_available():
    return os.name != 'nt' and shutil.which('ansible-playbook') is not None
class DeploymentCheckTests(unittest.TestCase):
    @unittest.skipUnless(linux_ansible_available(), "Linux Ansible is required for restore-only check fixtures")
    def test_check_mode_plans_cli_namespace_without_mutation(self):
        """Apply-only restore surfaces must contribute to the ordinary check plan."""
        runtime_include = (ROOT / "deploy" / "ansible" / "roles" / "relay_codex_runtime" / "tasks" / "runtime-namespace.yml").as_posix()

        def run_check(playbook_path):
            environment = os.environ.copy()
            environment.update({"ANSIBLE_NOCOLOR": "1", "ANSIBLE_LOCALHOST_WARNING": "False"})
            return subprocess.run(
                ["ansible-playbook", "-i", "localhost,", "-c", "local", "--check", str(playbook_path)],
                cwd=ROOT,
                env=environment,
                capture_output=True,
                text=True,
                check=False,
            )

        with tempfile.TemporaryDirectory() as temporary_directory:
            fixture_root = Path(temporary_directory)

            runtime_home = fixture_root / "codex-home"
            runtime_playbook = fixture_root / "runtime-namespace-check.yml"
            runtime_vars = {
                "relay_codex_home": str(runtime_home),
                "relay_codex_user": "root",
                "relay_codex_group": "root",
            }
            runtime_rendered_vars = "\n".join(
                f"    {name}: {json.dumps(value)}" for name, value in runtime_vars.items()
            )
            runtime_playbook.write_text(
                "---\n"
                "- name: Check the source-controlled Codex namespace reconciliation\n"
                "  hosts: localhost\n"
                "  connection: local\n"
                "  gather_facts: false\n"
                "  vars:\n"
                f"{runtime_rendered_vars}\n"
                "  tasks:\n"
                f"    - ansible.builtin.include_tasks: {json.dumps(runtime_include)}\n"
                "    - name: Prove check-mode did not create the missing namespace\n"
                "      ansible.builtin.stat:\n"
                f"        path: {json.dumps(str(runtime_home / 'tmp'))}\n"
                "      register: runtime_tmp_after_check\n"
                "    - ansible.builtin.assert:\n"
                "        that: not runtime_tmp_after_check.stat.exists\n",
                encoding="utf-8",
            )
            runtime_result = run_check(runtime_playbook)
            runtime_output = runtime_result.stdout + runtime_result.stderr
            self.assertEqual(runtime_result.returncode, 0, runtime_output)
            self.assertRegex(runtime_output, r"changed=[1-9][0-9]*")
            self.assertFalse((runtime_home / "tmp").exists())
