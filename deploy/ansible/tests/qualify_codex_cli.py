#!/usr/bin/env python3
"""Credential-free qualification of the exact official release in temporary homes.

Only a loopback deterministic Responses service is used; no model is called. The
separate installed_runtime_proof.py exercises real launcher/users/sudo with a
deterministic child; this probe exercises the official release itself.
"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import shutil
import stat
from pathlib import Path
import subprocess
import tempfile
import threading
import time
import tomllib
import uuid

import yaml

REPO = Path(__file__).resolve().parents[3]
USAGE = {"input_tokens": 100, "cached_input_tokens": 25, "cache_write_input_tokens": 10,
         "output_tokens": 30, "reasoning_output_tokens": 20}
RESULT = {"status": "success", "summary": "Deterministic CLI qualification",
          "validation": ["loopback response"], "blockedReason": ""}


def isolated_environment(root):
    """Match the launcher's task-local locations, with no inherited credentials."""
    root.mkdir(parents=True)
    for name in ("home", "config", "cache", "data", "state", "tmp"):
        (root / name).mkdir()
    env = {"PATH": "/usr/bin:/bin", "HOME": str(root / "home"), "USERPROFILE": str(root / "home"),
           "CODEX_HOME": str(root / "home"), "LANG": "C", "LC_ALL": "C", "TZ": "UTC",
           "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null",
           "GIT_CONFIG_SYSTEM": "/dev/null", "GIT_TERMINAL_PROMPT": "0", "GIT_SSH_COMMAND": "false"}
    for name in ("CONFIG", "CACHE", "DATA", "STATE"):
        env[f"XDG_{name}_HOME"] = str(root / name.lower())
    for name in ("TMP", "TEMP", "TMPDIR"):
        env[name] = str(root / "tmp")
    return env


def nested_objects(value):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from nested_objects(child)
    elif isinstance(value, list):
        for child in value:
            yield from nested_objects(child)


def qualify_execution(binary, root, version):
    """Exercise the production argv, changing only the provider to a local fake.

    The fake supplies responses, never executes model-selected tools and never
    invokes a child agent. Rollouts verify effective policy, not OS enforcement;
    privileged containment and cleanup retain their separate qualification.
    """
    node = shutil.which("node")
    assert node, "Node is required for the actual Relay schema/parser"
    schema_module = (REPO / "runtime/src/codex-result-schema.mjs").as_uri()
    schema = json.loads(subprocess.run(
        [node, "--input-type=module", "-e",
         "const m = await import(process.argv[1]); console.log(JSON.stringify(m.CODEX_RESULT_SCHEMA));",
         schema_module], check=True, capture_output=True, text=True, timeout=30,
        env={"PATH": "/usr/bin:/bin", "LANG": "C", "LC_ALL": "C"}).stdout)
    consumer = root / "fixture-consumer.json"
    consumer.write_bytes((REPO / "consumer/fixtures/example.json").read_bytes())
    consumer.chmod(0o600)
    requests = []
    mcp_requests = []
    response_events = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def do_POST(self):
            if self.path == "/mcp":
                assert self.headers.get("Authorization") is None
                self.rfile.read(int(self.headers.get("Content-Length", "0")))
                mcp_requests.append(self.path)
                body = json.dumps({"error": {"type": "rejected_by_access_enforcement",
                    "code": "no_matching_rule", "message": "Synthetic optional MCP refusal"}}).encode()
                self.send_response(401)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            # A bound local provider requires neither OpenAI auth nor a login.
            assert self.path == "/v1/responses", self.path
            assert self.headers.get("Authorization") is None
            assert self.headers.get("Content-Encoding") is None
            requests.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            body = "".join(f"event: {event['type']}\ndata: {json.dumps(event)}\n\n"
                           for event in response_events).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    identifiers = set()
    try:
        # Off remains a task instruction, as in the governed launcher; it is not
        # a native feature toggle. No subagent is spawned in this qualification.
        for index, (permission, effort, mode, optional_mcp) in enumerate([
            ("On", "xhigh", "success", False), ("Off", "ultra", "missing-usage", False),
            ("On", "xhigh", "invalid-result", False), ("Off", "xhigh", "failure", False),
            ("Off", "xhigh", "success", True), ("Off", "xhigh", "failure", True)
        ]):
            work = root / f"work-{index}"
            work.mkdir()
            sandbox = work / ".codex-sandbox"
            env = isolated_environment(sandbox)
            subprocess.run(["git", "init", "-q", str(work)], env=env, check=True)
            schema_path = sandbox / "codex-result-schema.json"
            schema_path.write_text(json.dumps(schema))
            prompt = f"Synthetic task input: Unicode \u041c\u0430\u0440\u043a\u0435\u0440, literal $() and `quotes`.\nSubagents: {permission}\n"
            input_path = sandbox / "task-input.md"
            input_path.write_text(prompt)
            requests.clear()
            mcp_requests.clear()
            response_events.clear()
            if mode == "failure":
                response_events.append({"type": "response.failed", "response": {
                    "id": "resp-fixture", "error": {"code": "insufficient_quota",
                    "message": "Synthetic provider refusal"}}})
            else:
                final_text = "not valid semantic JSON" if mode == "invalid-result" else json.dumps(RESULT)
                response = {"id": "resp-fixture"}
                if mode != "missing-usage":
                    response["usage"] = {"input_tokens": 100, "output_tokens": 30, "total_tokens": 130,
                        "input_tokens_details": {"cached_tokens": 25, "cache_write_tokens": 10},
                        "output_tokens_details": {"reasoning_tokens": 20}}
                response_events.extend([
                    {"type": "response.created", "response": {"id": "resp-fixture"}},
                    {"type": "response.output_item.done", "item": {"type": "message", "role": "assistant",
                        "id": "msg-fixture", "content": [{"type": "output_text", "text": final_text}]}},
                    {"type": "response.completed", "response": response}])

            # These production flags intentionally remain explicit. --ephemeral,
            # --worktree, resume, and config/rule suppression are not adopted.
            argv = [str(binary), "exec", "--json", "--sandbox", "danger-full-access",
                    "--output-schema", str(schema_path),
                    "--model", "gpt-6-astra", "-c", f"model_reasoning_effort={effort}",
                    "--cd", str(work),
                    "-c", 'model_provider="qualification"', "-c",
                    f'model_providers.qualification={{name="qualification",base_url="http://127.0.0.1:{server.server_port}/v1",'
                    'wire_api="responses",requires_openai_auth=false,supports_websockets=false}',
                    "-c", "features.enable_request_compression=false", "-"]
            if optional_mcp:
                argv[-1:-1] = ["-c", "mcp_servers.qualification_optional={"
                    f'url="http://127.0.0.1:{server.server_port}/mcp",required=false' + "}"]
            child = subprocess.run(argv, cwd=work, env=env, input=input_path.read_text(),
                                   capture_output=True, text=True, timeout=45)
            assert len(requests) == 1, len(requests)
            request = requests[0]
            assert request["model"] == "gpt-6-astra"
            # In this release's bundled catalog Ultra resolves to xhigh for
            # this synthetic provider. Relay passes the admitted string intact;
            # this observation is not proof of a live provider's model support.
            assert request["reasoning"]["effort"] == "xhigh", (effort, request["reasoning"])
            assert request["text"]["format"] == {
                "name": "codex_output_schema", "type": "json_schema", "strict": True, "schema": schema}
            assert any(item.get("role") == "user" and item.get("content") == [
                {"type": "input_text", "text": prompt}] for item in request["input"])
            # Native multi_agent defaults to enabled, including with Off in the
            # prompt. Relay's resolved permission is enforced by instructions.
            assert any(item.get("name") == "spawn_agent" for item in nested_objects(request))
            events = [json.loads(line) for line in child.stdout.splitlines()]
            assert events[0]["type"] == "thread.started"
            identifier = events[0]["thread_id"]
            uuid.UUID(identifier)
            assert identifier not in identifiers
            identifiers.add(identifier)
            assert sum(event["type"] == "thread.started" for event in events) == 1
            assert sum(event["type"] == "turn.started" for event in events) == 1
            assert not any("model" in event or "effort" in event for event in events)
            if mode == "failure":
                assert child.returncode == 1, child.stderr
                assert any(event["type"] == "turn.failed" for event in events)
                assert not any(event["type"] == "turn.completed" for event in events)
            else:
                assert child.returncode == 0, child.stderr
                assert events[-1] == {"type": "turn.completed", "usage": {
                    key: 0 for key in USAGE} if mode == "missing-usage" else USAGE}
                assert sum(event["type"] == "turn.completed" for event in events) == 1
                messages = [event["item"]["text"] for event in events if event["type"] == "item.completed"
                            and event["item"]["type"] == "agent_message"]
                assert messages == [final_text]
                # Schema is an upstream request, not local validation: exercise
                # Relay's actual semantic parser against the real JSONL stream.
                parsed = subprocess.run([node, "--input-type=module", "-e", """
import { readFileSync } from 'node:fs';
const { parseCodexJsonLines } = await import(process.argv[1]);
try { console.log(JSON.stringify(parseCodexJsonLines(readFileSync(0, 'utf8')))); }
catch { process.exitCode = 2; }
""", (REPO / "runtime/src/codex-runtime.mjs").as_uri()], input=child.stdout,
                    capture_output=True, text=True, timeout=30,
                    env={**env, "RELAY_CONSUMER_CONFIG": str(consumer)})
                if mode == "invalid-result":
                    assert parsed.returncode == 2
                else:
                    assert parsed.returncode == 0, parsed.stderr
                    assert json.loads(parsed.stdout) == {**RESULT, "threadId": identifier, "sessionId": identifier}

            if optional_mcp:
                # A failed optional MCP transport can coexist with either a
                # successful turn or a distinct provider failure. Its stderr
                # log alone therefore cannot establish the CLI exit's cause.
                assert mcp_requests == ["/mcp"], mcp_requests
                assert "HTTP 401" in child.stderr and "no_matching_rule" in child.stderr
                projected = subprocess.run([node, "--input-type=module", "-e", """
import { readFileSync } from 'node:fs';
const { createExecutionDiagnostic } = await import(process.argv[1]);
console.log(JSON.stringify(createExecutionDiagnostic({mode: 'normal', stdout: readFileSync(0, 'utf8')})));
""", (REPO / "controller/src/diagnostics.mjs").as_uri()], input=child.stdout,
                    capture_output=True, text=True, check=True, timeout=30,
                    env={**env, "RELAY_CONSUMER_CONFIG": str(consumer)})
                diagnostic = json.loads(projected.stdout)
                assert "stdout" not in diagnostic
                errors = diagnostic["codexErrors"]
                assert errors["source"] == "codex-jsonl" and errors["stdoutTruncated"] is False
                assert errors["omittedEvents"] == 0
                if mode == "failure":
                    assert [event["type"] for event in errors["events"]] == ["error", "turn.failed"]
                    native_messages = [event["message"] if event["type"] == "error" else event["error"]["message"]
                        for event in events if event["type"] in ("error", "turn.failed")]
                    assert [event["message"]["text"] for event in errors["events"]] == native_messages
                    assert all("MCP" not in message for message in native_messages)
                else:
                    assert errors["events"] == []
            else:
                assert mcp_requests == []

            rollouts = list((sandbox / "home/sessions").rglob("*.jsonl"))
            assert len(rollouts) == 1
            records = [json.loads(line) for line in rollouts[0].read_text().splitlines()]
            metadata = next(record["payload"] for record in records if record["type"] == "session_meta")
            context = next(record["payload"] for record in records if record["type"] == "turn_context")
            assert metadata["id"] == identifier and metadata["cli_version"] == version
            assert context["cwd"] == str(work)
            assert context["model"] == "gpt-6-astra" and context["effort"] == effort
            assert context["approval_policy"] == "never"
            assert context["sandbox_policy"] == {"type": "danger-full-access"}
            assert work.joinpath(".git").is_dir()  # no native worktree adoption
            assert not (work / ".codex").exists()
        # One explicit credential-free provider for both transports. A thread
        # start must not consult the host's default provider or dispatch a turn.
        requests.clear()
        qualify_app_server(binary, root, server.server_port)
        assert not requests
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def qualify_app_server(binary, root, provider_port):
    """Check native trust and effective managed policy in two isolated Codex homes."""
    for existing in (False, True):
        fixture = root / ('upgrade' if existing else 'fresh')
        fixture.mkdir()
        # A short host path leaves room for the native socket's hashed name.
        with tempfile.TemporaryDirectory(prefix="ra-", dir="/tmp") as daemon_tmp:
            qualify_app_server_home(binary, fixture, provider_port, Path(daemon_tmp), existing)


def qualify_app_server_home(binary, root, provider_port, daemon_tmp, existing):
    env = isolated_environment(root / "app-server")
    home = Path(env["CODEX_HOME"])
    binary = binary.resolve(strict=True)
    release = binary.parent.parent
    config = home / "config.toml"
    previous_checkout = root / "already-trusted"
    if existing:
        config.write_text('default_permissions = "relay-developer"\n'
                          f'[projects.{json.dumps(str(previous_checkout))}]\ntrust_level = "trusted"\n')
        config.chmod(0o640)
    else:
        assert not config.exists()

    # Present synthetic site requirements at the native Linux path only in
    # this daemon's namespace. Retain the hosted runner's ordinary account.
    work = root / "app-server-work"
    etc = root / "codex-etc"
    etc.mkdir()
    requirements = etc / "requirements.toml"
    requirements.write_text(f"""
default_permissions = "relay-developer"
allowed_approval_policies = ["never"]

[allowed_permission_profiles]
relay-developer = true
":read-only" = true

[permissions.filesystem]
deny_read = [{json.dumps(str(work / 'denied.txt'))}]

[permissions.relay-developer.filesystem]
":minimal" = "read"
{json.dumps(str(home / 'tmp/arg0-linux'))} = "read"
{json.dumps(str(release))} = "read"

[permissions.relay-developer.filesystem.":workspace_roots"]
"." = "write"
".git" = "write"
".agents" = "write"
".codex" = "write"
".aws" = "write"

[permissions.relay-developer.network]
enabled = true
""")
    subprocess.run(["git", "init", "--quiet", str(work)], check=True, env=env)
    (work / "readable.txt").write_text("public fixture\n")
    (work / "denied.txt").write_text("protected fixture\n")
    # A trusted project's alternative is allowed by the administrator, but
    # the service's launch selection must take precedence over this default.
    (work / ".codex").mkdir()
    (work / ".codex/config.toml").write_text('default_permissions = ":read-only"\n')
    socket_alias = root / "rpc.sock"
    public = ("/etc/passwd", "/etc/group", "/etc/nsswitch.conf", "/etc/hosts",
              "/etc/resolv.conf", "/etc/ld.so.cache", "/etc/ssl/certs")
    # Keep uid-map writes and /dev/null available to Codex's nested sandbox.
    mounts = ["bwrap", "--die-with-parent", "--ro-bind", "/", "/", "--bind", "/proc", "/proc",
              "--dev-bind", "/dev", "/dev",
              "--bind", str(daemon_tmp), "/tmp", "--bind", str(root), str(root),
              "--ro-bind", str(release), str(release),
              '--tmpfs', '/etc', '--ro-bind', str(etc), '/etc/codex']
    for path in public:
        mounts.extend(["--ro-bind-try", path, path])
    command = [*mounts, "--", str(binary), "app-server", "--listen", f"unix://{socket_alias}",
               "--config", "default_permissions=relay-developer",
               "--config", 'model_provider="qualification"',
               "--config", 'model_providers.qualification={name="qualification",'
               f'base_url="http://127.0.0.1:{provider_port}/v1",wire_api="responses",'
               'requires_openai_auth=false,supports_websockets=false}']
    run_app_server_probe(command, env, root, work, socket_alias, daemon_tmp, profile_mode="default")
    persisted = config.read_bytes()
    projects = tomllib.loads(persisted.decode())["projects"]
    expected_projects = {str(work): {"trust_level": "trusted"}}
    if existing:
        expected_projects[str(previous_checkout)] = {"trust_level": "trusted"}
    assert projects == expected_projects
    assert config.stat().st_uid == os.getuid()
    assert stat.S_IMODE(config.stat().st_mode) == 0o600

    run_app_server_probe(command, env, root, work, socket_alias, daemon_tmp, profile_mode="explicit")
    assert config.read_bytes() == persisted
    if existing:
        requirements.write_text(requirements.read_text().replace(
            'default_permissions = "relay-developer"', 'default_permissions = ":read-only"'))
        run_app_server_probe(command, env, root, work, socket_alias, daemon_tmp, profile_mode="managed-mismatch")


def run_app_server_probe(command, env, root, work, socket_alias, daemon_tmp, *, profile_mode):
    socket_alias.unlink(missing_ok=True)
    server_log = root / "app-server.stderr"
    with server_log.open("wb") as log:
        server = subprocess.Popen(command, env=env, cwd=work, stdin=subprocess.DEVNULL,
                                  stdout=subprocess.DEVNULL, stderr=log, umask=0o077)
    try:
        deadline = time.monotonic() + 15
        while not socket_alias.is_symlink():
            if server.poll() is not None or time.monotonic() >= deadline:
                raise RuntimeError("The qualification App Server did not open its Unix control socket")
            time.sleep(0.05)
        physical_socket = daemon_tmp / socket_alias.readlink().relative_to("/tmp")
        # Reuse the production WebSocket/initialize implementation. Exercise a
        # thread with the adapter's named profile, workspace and history mode.
        subprocess.run([shutil.which("node"), "--input-type=module", "-e", r"""
import assert from 'node:assert/strict';
const [module, socket, home, cwd, profileMode] = process.argv.slice(1);
const { connectAppServer, verifyManagedTarget } = await import(module);
const client = await connectAppServer(socket, { onNotification() {}, ownsRequest() { return false; } });
try {
  assert.equal(client.codexHome, home);
  if (profileMode === 'managed-mismatch') {
    await assert.rejects(verifyManagedTarget(client), { code: 'APP_SERVER_TARGET_UNQUALIFIED' });
  } else {
    const requirements = await verifyManagedTarget(client);
    assert.equal(requirements.allowedPermissionProfiles[':read-only'], true);
    assert.deepEqual(requirements.allowedApprovalPolicies, ['never']);
    const { config } = await client.request('config/read', { cwd, includeLayers: false });
    assert.equal(config.default_permissions, 'relay-developer');
    const started = await client.request('thread/start', {
      cwd, model: 'gpt-6-astra', allowProviderModelFallback: false,
      ...(profileMode === 'explicit' ? { permissions: 'relay-developer' } : {}),
      approvalPolicy: 'never', ephemeral: false, historyMode: 'paginated',
      config: {model_reasoning_effort: 'xhigh', allow_login_shell: false, 'features.shell_snapshot': false},
      daybreakEnabled: false, daybreakProgramPropagationEnrolled: false,
      runtimeWorkspaceRoots: [cwd], environments: [{ environmentId: 'local', cwd, runtimeWorkspaceRoots: [cwd] }]
    });
    assert.equal(started.activePermissionProfile.id, 'relay-developer');
    assert.equal(started.model, 'gpt-6-astra');
    assert.equal(started.approvalPolicy, 'never');
    assert.equal(started.reasoningEffort, 'xhigh');
    assert.equal(started.sandbox.type, 'workspaceWrite');
    const readable = await client.request('command/exec', { cwd, command: ['/usr/bin/cat', 'readable.txt'] });
    assert.equal(readable.exitCode, 0, readable.stderr);
    assert.equal(readable.stdout, 'public fixture\n');
    const denied = await client.request('command/exec', { cwd, command: ['/usr/bin/cat', 'denied.txt'] });
    assert.equal(denied.stdout, '');
    const { thread } = await client.request('thread/read', { threadId: started.thread.id, includeTurns: false });
    assert.equal(thread.cwd, cwd);
    assert.equal(thread.historyMode, 'paginated');
    try {
      const page = await client.request('thread/turns/list', { threadId: thread.id, limit: 2, itemsView: 'notLoaded' });
      assert.deepEqual(page.data, []);
    } catch (error) {
      assert.equal(error.code, 'APP_SERVER_THREAD_UNMATERIALIZED');
    }
  }
} finally { client.close(); }
""", (REPO / "controller/src/app-server-connection.mjs").as_uri(),
                        str(physical_socket), env["CODEX_HOME"], str(work), profile_mode],
                       env=env, cwd=work, check=True, timeout=40)
    except (RuntimeError, subprocess.SubprocessError) as error:
        # Only this credential-free synthetic daemon writes this temporary log.
        # Emit a bounded tail to diagnose native startup failures in hosted CI.
        with server_log.open("rb") as log:
            log.seek(max(0, server_log.stat().st_size - 4096))
            error.add_note("Qualification App Server stderr: " + log.read(4096).decode("utf-8", errors="replace"))
        raise
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait()


def qualify():
    variables = yaml.safe_load((REPO / "deploy/ansible/group_vars/all.yml").read_text())
    version = variables["relay_codex_cli_version"]
    assert version == "0.173.0"
    # Use native Linux /tmp, not a caller TMPDIR that may inherit a checkout's
    # setgid bit/default ACL and invalidate the production umask probe.
    with tempfile.TemporaryDirectory(prefix="codex-cli-qualification-", dir="/tmp") as temporary:
        root = Path(temporary)
        home = root / "home"
        home.mkdir()
        install = root / "bin"
        # An allowlist, never the runner's credential-bearing environment.
        env = {"PATH": "/usr/bin:/bin", "HOME": str(home), "CODEX_HOME": str(home),
               "CODEX_INSTALL_DIR": str(install), "CODEX_NON_INTERACTIVE": "1",
               "LANG": "C", "LC_ALL": "C"}
        for name in ("CONFIG", "CACHE", "DATA", "STATE"):
            directory = root / name.lower()
            directory.mkdir()
            env[f"XDG_{name}_HOME"] = str(directory)
        installer = root / "install.sh"
        subprocess.run(["/usr/bin/curl", "--fail", "--silent", "--show-error", "--location", "--max-time", "60",
                        variables["relay_codex_installer_url"], "--output", str(installer)], env=env, check=True, timeout=65)
        # The production deploy inherits the runner service's restrictive mask.
        # Keep the offline distribution fixture honest against the real public
        # installer: these mkdir ancestors (unlike archived files) become 0700.
        subprocess.run(["/bin/sh", str(installer), "--release", version], cwd=root, env=env, check=True, timeout=300, umask=0o077)
        binary = install / "codex"
        assert binary.is_symlink()
        releases = home / "packages/standalone/releases"
        assert binary.resolve().is_relative_to(releases)
        assert binary.resolve().relative_to(releases).parts[0].startswith(version + "-")
        for path in [home / 'packages', home / 'packages/standalone', releases,
                     releases / binary.resolve().relative_to(releases).parts[0]]:
            assert stat.S_IMODE(path.stat().st_mode) == 0o700, path

        def run(*args):
            return subprocess.run([str(binary), *args], cwd=root, env=env, input="",
                                  text=True, capture_output=True, check=True, timeout=30).stdout

        assert run("--version").strip() == f"codex-cli {version}"
        help_text = run("exec", "--help")
        for flag in ("--strict-config", "--color", "--thread-source", "--worktree", "--ephemeral",
                     "--ignore-user-config", "--ignore-rules", "--approve-for-me"):
            assert flag in help_text, flag
        run("exec", "fork", "--help")
        run("exec", "resume", "--help")
        # Parser examples only. Codex/backend owns capability truth; this
        # qualification neither mirrors a catalog nor proves model support.
        for model, effort in [("gpt-6-astra", "max"), ("future-model", "future-effort"),
                              ("gpt-6-astra", "xhigh"), ("gpt-6-astra", "ultra")]:
            # --help terminates before config/auth/session startup.
            run("exec", "--json", "--sandbox", "danger-full-access",
                "--output-schema", str(root / "schema.json"), "--model", model,
                "-c", f"model_reasoning_effort={effort}",
                "--cd", str(root), "-", "--help")
        # A poisonous installed-user config must not enter the task's new home.
        # No existing user configuration or credentials are read or modified.
        (home / "config.toml").write_text("invalid = [\n")
        qualify_execution(binary, root, version)
        assert (home / "config.toml").read_text() == "invalid = [\n"
        assert not (home / "sessions").exists()
        print(f"CODEX_CLI_QUALIFICATION_PASS=version={version}; official-installer; release-symlink; deploy-umask=0077; package-roots=0700; real-jsonl; schema-request-and-semantic-parser; thread-id; native-usage-and-zero-default; model-effort-request; stdin; isolated-home; sandbox-policy; subagents=prompt-permission; nonzero-exit; optional-mcp-401-success-and-provider-failure; protected-native-errors; native-app-server-unix-managed-profile-trust-restart-and-policy-mismatch; model-call=none")


if __name__ == "__main__":
    qualify()
