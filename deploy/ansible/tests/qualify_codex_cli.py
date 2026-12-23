#!/usr/bin/env python3
"""Credential-free qualification of the exact official release in temporary homes.

Only a loopback deterministic Responses service is used; no model is called. The
separate installed_runtime_proof.py exercises real launcher/users/sudo with a
deterministic child; this probe exercises the official release itself.
"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import argparse
import importlib.util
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


def qualify_execution(binary, root, version, requirements):
    """Exercise the owner-smoke argv against a deterministic local provider.

    The fake supplies responses and never executes model-selected tools.
    Rollouts verify effective policy, not OS enforcement;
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
        for index, (effort, mode, optional_mcp) in enumerate([
            ("low", "success", False), ("ultra", "missing-usage", False),
            ("xhigh", "invalid-result", False), ("xhigh", "failure", False),
            ("xhigh", "success", True), ("xhigh", "failure", True)
        ]):
            work = root / f"work-{index}"
            work.mkdir()
            sandbox = work / ".codex-sandbox"
            env = isolated_environment(sandbox)
            subprocess.run(["git", "init", "-q", str(work)], env=env, check=True)
            schema_path = sandbox / "codex-result-schema.json"
            schema_path.write_text(json.dumps(schema))
            prompt = "Synthetic smoke input: Unicode \u041c\u0430\u0440\u043a\u0435\u0440, literal $() and `quotes`.\n"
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

            # Keep the fixed smoke launcher's sandbox and approval choices.
            # A conflicting user default ensures the rollout tests the override.
            (sandbox / "home/config.toml").write_text('approval_policy = "on-request"\n')
            argv = [str(binary), "exec", "--json", "--sandbox", "danger-full-access",
                    "--output-schema", str(schema_path),
                    "--model", "gpt-6-astra", "-c", f"model_reasoning_effort={effort}",
                    "-c", 'approval_policy="never"',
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
            expected_effort = "xhigh" if effort == "ultra" else effort
            assert request["reasoning"]["effort"] == expected_effort, (effort, request["reasoning"])
            assert request["text"]["format"] == {
                "name": "codex_output_schema", "type": "json_schema", "strict": True, "schema": schema}
            assert any(item.get("role") == "user" and item.get("content") == [
                {"type": "input_text", "text": prompt}] for item in request["input"])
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
                assert ('server_name="qualification_optional" reason="HTTP response error"' in child.stderr
                        or ("HTTP 401" in child.stderr and "no_matching_rule" in child.stderr))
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
        # The same credential-free provider drives one turn in each fresh or
        # preconfigured App Server home. Policy rejections and recovery must
        # not cause new model requests.
        requests.clear()
        response = {"id": "resp-app-server", "usage": {
            "input_tokens": 100, "output_tokens": 30, "total_tokens": 130}}
        response_events[:] = [
            {"type": "response.created", "response": response},
            {"type": "response.output_item.done", "item": {
                "type": "message", "role": "assistant", "id": "msg-app-server",
                "content": [{"type": "output_text", "text": "Managed fixture result"}]}},
            {"type": "response.completed", "response": response},
        ]
        qualify_app_server(binary, root, server.server_port, requirements)
        assert [request["model"] for request in requests] == ["gpt-6.2-sol"] * 2
        for request in requests:
            assert request["reasoning"]["effort"] == "medium"
            assert any(item.get("text") == "Managed fixture input"
                       for item in nested_objects(request["input"]))
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def qualify_app_server(binary, root, provider_port, requirements):
    """Check native trust and effective managed policy in two isolated Codex homes."""
    for existing in (False, True):
        fixture = root / ('upgrade' if existing else 'fresh')
        fixture.mkdir()
        qualify_app_server_home(binary, fixture, provider_port, requirements, existing)


def make_linked_worktree_fixture(root, env):
    projects = [root / f"project-{index}" for index in range(5)]
    project = projects[0]
    sibling = root / "sibling"
    for path in (*projects, sibling):
        subprocess.run(["git", "init", "--quiet", str(path)], check=True, env=env)
    for index, path in enumerate(projects):
        (path / "tracked.txt").write_text("linked fixture\n" if not index else f"project {index}\n")
        git_fixture(path, env, "add", "tracked.txt")
        git_fixture(path, env, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                    "commit", "--quiet", "-m", "Fixture")
    # Establish the registered paths and commit outside the sandbox under
    # the same UID. A sandbox failure must not mask a broken Git fixture.
    common = project / ".git"
    head = git_fixture(project, env, "rev-parse", "HEAD").strip()
    worktrees = []
    for name in ("linked", "linked-peer"):
        linked = root / name
        git_fixture(project, env, "worktree", "add", "--quiet", "--detach", str(linked), "HEAD")
        assert (linked / ".git").is_file()
        admin = common / "worktrees" / name
        paths = git_fixture(linked, env, "rev-parse", "--path-format=absolute",
                            "--show-toplevel", "--absolute-git-dir", "--git-common-dir", "HEAD").splitlines()
        assert paths == [str(linked), str(admin), str(common), head], paths
        worktrees.append({"cwd": str(linked), "admin": str(admin), "paths": paths})
    return {**worktrees[0], "peer": worktrees[1], "projectRoot": str(project),
            "projects": [{"root": str(path), "head": git_fixture(path, env, "rev-parse", "HEAD").strip()}
                         for path in projects],
            "mainFile": str(project / "tracked.txt"),
            "mainWrite": str(project / "unexpected-write"), "siblingHead": str(sibling / ".git/HEAD"),
            "siblingWrite": str(sibling / ".git/unexpected-write")}


def git_fixture(cwd, env, *args):
    return subprocess.check_output(["git", "-C", str(cwd), *args], text=True, env=env)


def qualify_app_server_home(binary, root, provider_port, requirements, existing):
    env = isolated_environment(root / "app-server")
    home = Path(env["CODEX_HOME"])
    binary = binary.resolve(strict=True)
    release = binary.parent.parent
    config = home / "config.toml"
    previous_checkout = root / "already-trusted"
    linked = make_linked_worktree_fixture(root, env) if existing else None
    trusted_projects = [str(previous_checkout), linked["projectRoot"]] if linked else []
    if existing:
        config.write_text('default_permissions = "relay-developer"\n'
                          + ''.join(f'[projects.{json.dumps(path)}]\ntrust_level = "trusted"\n'
                                    for path in trusted_projects))
        config.chmod(0o640)
    else:
        assert not config.exists()

    # The writable fixture path is an alias of the read-only, real native
    # requirements location in this private mount namespace.
    work = root / "app-server-work"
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
    command = [str(binary), "app-server", "--listen", f"unix://{socket_alias}",
               "--config", "default_permissions=relay-developer",
               "--config", 'model_provider="qualification"',
               "--config", 'model_providers.qualification={name="qualification",'
               f'base_url="http://127.0.0.1:{provider_port}/v1",wire_api="responses",'
               'requires_openai_auth=false,supports_websockets=false}']
    run_app_server_probe(command, env, root, work, socket_alias, profile_mode="default", linked=linked)
    if linked:
        assert not Path(linked["mainWrite"]).exists()
        assert not Path(linked["siblingWrite"]).exists()
    records = [json.loads(line) for path in (home / "sessions").rglob("*.jsonl")
               for line in path.read_text().splitlines()]
    context, = (record["payload"] for record in records if record["type"] == "turn_context")
    assert context["cwd"] == str(work)
    assert context["approval_policy"] == "never"
    assert context["sandbox_policy"]["type"] == "workspace-write"
    persisted = config.read_bytes()
    projects = tomllib.loads(persisted.decode())["projects"]
    expected_projects = {path: {"trust_level": "trusted"} for path in [str(work), *trusted_projects]}
    assert projects == expected_projects
    assert config.stat().st_uid == os.getuid()
    assert stat.S_IMODE(config.stat().st_mode) == 0o600

    run_app_server_probe(command, env, root, work, socket_alias, profile_mode="explicit")
    assert config.read_bytes() == persisted
    if existing:
        recipe = "deploy/ansible/roles/relay_codex_runtime/files/relay-app-server-requirements.py"
        spec = importlib.util.spec_from_file_location("managed_requirements", REPO / recipe)
        managed_requirements = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(managed_requirements)
        original_requirements = requirements.read_text()
        project = Path(linked["projectRoot"])
        protected = {project / name: (project / name).read_bytes() for name in (
            "tracked.txt", ".git/HEAD", ".git/index", ".git/config", ".git/logs/HEAD")}
        shared = {}
        for configured in linked["projects"]:
            common = configured["root"] + "/.git"
            shared[common] = "read"
            for subpath in ("objects", "refs", "logs/refs", "worktrees/**"):
                shared[f"{common}/{subpath}"] = "write"
        # A trailing /** compiles to the parent directory. Only an explicit
        # rule for each resolved admin directory cancels its native read mask.
        exact = {**shared, linked["admin"]: "write", linked["peer"]["admin"]: "write"}
        workspace_header = '[permissions.relay-developer.filesystem.":workspace_roots"]'
        for mode, grants in [("managed-git-parent", shared), ("managed-git-exact", exact)]:
            fixture_rules = "\n".join(f"{json.dumps(path)} = {json.dumps(access)}" for path, access in grants.items())
            requirements.write_text(managed_requirements.compose(
                'allowed_approval_policies = ["never"]',
                original_requirements.replace(workspace_header, fixture_rules + "\n\n" + workspace_header)))
            run_app_server_probe(command, env, root, work, socket_alias, profile_mode=mode, linked=linked)
        assert all(path.read_bytes() == content for path, content in protected.items())
        assert not Path(linked["mainWrite"]).exists()
        assert not Path(linked["siblingWrite"]).exists()
        assert not (project / ".git/hooks/qualification-write").exists()
        requirements.write_text(original_requirements.replace(
            'default_permissions = "relay-developer"', 'default_permissions = ":read-only"'))
        run_app_server_probe(command, env, root, work, socket_alias, profile_mode="managed-mismatch")


def run_app_server_probe(command, env, root, work, socket_alias, *, profile_mode, linked=None):
    socket_alias.unlink(missing_ok=True)
    server_log = root / "app-server.stderr"
    with server_log.open("wb") as log:
        server = subprocess.Popen(command, env=env, cwd=env["HOME"], stdin=subprocess.DEVNULL,
                                  stdout=subprocess.DEVNULL, stderr=log, umask=0o077)
    try:
        deadline = time.monotonic() + 15
        while not socket_alias.is_symlink():
            if server.poll() is not None or time.monotonic() >= deadline:
                raise RuntimeError("The qualification App Server did not open its Unix control socket")
            time.sleep(0.05)
        physical_socket = socket_alias.readlink()
        assert physical_socket.parent == Path(f"/tmp/codex-daemon-{os.getuid()}")
        # Reuse the production WebSocket/initialize implementation. Exercise a
        # thread with the adapter's named profile, workspace and history mode.
        subprocess.run([shutil.which("node"), "--input-type=module", "-e", r"""
import assert from 'node:assert/strict';
import { readFile, writeFile } from 'node:fs/promises';
const [module, socket, home, cwd, profileMode, savedTurn, linkedJson] = process.argv.slice(1);
const linked = JSON.parse(linkedJson);
const { connectAppServer, verifyManagedTarget } = await import(module);
const terminalTurns = new Map();
const client = await connectAppServer(socket, {
  onNotification(method, params) {
    if (method === 'turn/completed') terminalTurns.set(params.turn.id, params.turn.status);
  },
  ownsRequest() { return false; }
});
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
    const threadInput = {
      cwd, model: 'gpt-6.2-sol', allowProviderModelFallback: false,
      ...(profileMode === 'explicit' ? { permissions: 'relay-developer' } : {}),
      approvalPolicy: 'never', ephemeral: false, historyMode: 'paginated',
      config: {model_reasoning_effort: 'medium', allow_login_shell: false, 'features.shell_snapshot': false},
      daybreakEnabled: false, daybreakProgramPropagationEnrolled: false,
      runtimeWorkspaceRoots: [cwd], environments: [{ environmentId: 'local', cwd, runtimeWorkspaceRoots: [cwd] }]
    };
    if (profileMode === 'explicit') {
      const { threadId, turnId } = JSON.parse(await readFile(savedTurn, 'utf8'));
      await checkTurn(threadId, turnId);
      assert.equal((await client.request('thread/read', { threadId, includeTurns: false })).thread.cwd, cwd);
      // Native thread/start falls back to the managed default for a disallowed profile.
      const fallback = await client.request('thread/start', { ...threadInput, permissions: 'unlisted' });
      assert.equal(fallback.activePermissionProfile.id, 'relay-developer');
      await assert.rejects(client.request('command/exec', {
        cwd, permissionProfile: 'unlisted', command: ['/usr/bin/true']
      }), { code: 'APP_SERVER_REQUEST_REJECTED' });
    }
    const started = await client.request('thread/start', threadInput);
    assert.equal(started.activePermissionProfile.id, 'relay-developer');
    assert.equal(started.activePermissionProfile.extends, null);
    assert.equal(started.model, 'gpt-6.2-sol');
    assert.equal(started.approvalPolicy, 'never');
    assert.equal(started.reasoningEffort, 'medium');
    assert.equal(started.sandbox.type, 'workspaceWrite');
    const commandPolicy = { cwd, permissionProfile: 'relay-developer' };
    const readable = await client.request('command/exec', {
      ...commandPolicy, command: ['/usr/bin/cat', 'readable.txt']
    });
    assert.equal(readable.exitCode, 0, readable.stderr);
    assert.equal(readable.stdout, 'public fixture\n');
    const denied = await client.request('command/exec', {
      ...commandPolicy, command: ['/usr/bin/cat', 'denied.txt']
    });
    assert.notEqual(denied.exitCode, 0);
    assert.equal(denied.stdout, '');
    const writable = await client.request('command/exec', {
      ...commandPolicy, command: ['/usr/bin/touch', 'ordinary-write', '.git/qualification-write']
    });
    assert.equal(writable.exitCode, 0, writable.stderr);
    const checkoutGit = await client.request('command/exec', {
      ...commandPolicy, command: ['/usr/bin/git', 'rev-parse', '--show-toplevel', '--absolute-git-dir']
    });
    assert.equal(checkoutGit.exitCode, 0, checkoutGit.stderr);
    assert.deepEqual(checkoutGit.stdout.trim().split('\n'), [cwd, cwd + '/.git']);
    if (profileMode === 'managed-git-parent' || profileMode === 'managed-git-exact') {
      await checkSharedWorktreeGit(commandPolicy, profileMode === 'managed-git-exact');
    } else if (linked) {
      const linkedPolicy = { ...commandPolicy, cwd: linked.cwd };
      const { config } = await client.request('config/read', { cwd: linked.cwd, includeLayers: false });
      assert.equal(config.projects[linked.projectRoot].trust_level, 'trusted');
      const readable = await client.request('command/exec', {
        ...linkedPolicy, command: ['/usr/bin/cat', 'tracked.txt']
      });
      assert.equal(readable.exitCode, 0, readable.stderr);
      assert.equal(readable.stdout, 'linked fixture\n');
      const writable = await client.request('command/exec', {
        ...linkedPolicy, command: ['/usr/bin/touch', 'ordinary-write']
      });
      assert.equal(writable.exitCode, 0, writable.stderr);
      const linkedGit = await client.request('command/exec', {
        ...linkedPolicy, command: ['/usr/bin/git', 'rev-parse', '--path-format=absolute',
          '--show-toplevel', '--absolute-git-dir', '--git-common-dir', 'HEAD']
      });
      assert.equal(linkedGit.exitCode, 128, linkedGit.stderr);
      assert.equal(linkedGit.stdout, '');
      // Git 2.56 reports the pointer file; earlier Git reports its target.
      assert.ok(linkedGit.stderr.includes(`not a git repository: ${linked.admin}`) ||
        linkedGit.stderr.includes(`gitfile does not point to a valid repository: ${linked.cwd}/.git`), linkedGit.stderr);
      for (const path of [linked.admin + '/HEAD', linked.mainFile, linked.siblingHead]) {
        const denied = await client.request('command/exec', {
          ...linkedPolicy, command: ['/usr/bin/cat', path]
        });
        assert.notEqual(denied.exitCode, 0, path);
        assert.equal(denied.stdout, '', path);
      }
      for (const path of [linked.mainWrite, linked.siblingWrite]) {
        const denied = await client.request('command/exec', {
          ...linkedPolicy, command: ['/usr/bin/touch', path]
        });
        assert.notEqual(denied.exitCode, 0, path);
      }
    }
    const { thread } = await client.request('thread/read', { threadId: started.thread.id, includeTurns: false });
    assert.equal(thread.cwd, cwd);
    assert.equal(thread.historyMode, 'paginated');
    try {
      const page = await client.request('thread/turns/list', { threadId: thread.id, limit: 2, itemsView: 'notLoaded' });
      assert.deepEqual(page.data, []);
    } catch (error) {
      assert.equal(error.code, 'APP_SERVER_THREAD_UNMATERIALIZED');
    }
    if (profileMode === 'default') {
      const { turn } = await client.request('turn/start', {
        threadId: thread.id, cwd, environments: threadInput.environments, model: started.model, effort: 'medium',
        approvalPolicy: 'never', permissions: 'relay-developer', clientUserMessageId: 'managed-fixture-input',
        input: [{ type: 'text', text: 'Managed fixture input', text_elements: [] }]
      });
      const deadline = Date.now() + 12000;
      while (!terminalTurns.has(turn.id)) {
        assert.ok(Date.now() < deadline, 'fixture turn did not settle');
        await new Promise(resolve => setTimeout(resolve, 50));
      }
      assert.equal(terminalTurns.get(turn.id), 'completed');
      await checkTurn(thread.id, turn.id);
      await writeFile(savedTurn, JSON.stringify({ threadId: thread.id, turnId: turn.id }));
    }
  }
} finally { client.close(); }

async function checkSharedWorktreeGit(commandPolicy, exactAdminWritable) {
  const [first, second] = [linked, linked.peer];
  const discovery = ['rev-parse', '--path-format=absolute', '--show-toplevel', '--absolute-git-dir',
    '--git-common-dir', 'HEAD'];
  const run = (cwd, command, connection = client) => connection.request('command/exec',
    { ...commandPolicy, cwd, command });
  const git = async (exec, ...args) => {
    const result = await exec(['/usr/bin/git', ...args]);
    assert.equal(result.exitCode, 0, result.stderr);
    return result.stdout.trim();
  };
  for (const project of linked.projects) {
    const common = '--git-dir=' + project.root + '/.git';
    const exec = command => run(first.cwd, command);
    assert.equal(await git(exec, common, 'rev-parse', 'HEAD'), project.head);
    await git(exec, common, 'update-ref', 'refs/heads/qualification-shared', project.head);
    assert.equal(await git(exec, common, 'rev-parse', 'qualification-shared'), project.head);
  }
  for (const path of [linked.mainFile, linked.siblingHead]) {
    const denied = await run(first.cwd, ['/usr/bin/cat', path]);
    assert.notEqual(denied.exitCode, 0, path);
    assert.equal(denied.stdout, '', path);
  }
  for (const path of [linked.mainWrite, linked.siblingWrite, linked.projectRoot + '/.git/config.lock',
    linked.projectRoot + '/.git/hooks/qualification-write']) {
    const denied = await run(first.cwd, ['/usr/bin/touch', path]);
    assert.notEqual(denied.exitCode, 0, path);
  }
  const remote = linked.projects.at(-1);
  const peer = await connectAppServer(socket, { onNotification() {}, ownsRequest() { return false; } });
  try {
    const heads = await Promise.all([[first, client], [second, peer]].map(async ([worktree, connection], index) => {
      const { cwd, paths } = worktree;
      const exec = command => run(cwd, command, connection);
      const branch = 'qualification-' + index;
      const file = branch + '.txt';
      assert.deepEqual((await git(exec, ...discovery)).split('\n'), paths);
      if (!exactAdminWritable) {
        const denied = await exec(['/usr/bin/git', 'switch', '-c', branch + '-parent']);
        assert.equal(denied.exitCode, 128, denied.stderr);
        assert.ok(denied.stderr.includes(worktree.admin + '/HEAD.lock'), denied.stderr);
        return await git(exec, 'rev-parse', 'HEAD');
      }
      await git(exec, 'switch', '-c', branch);
      assert.equal((await exec(['/usr/bin/touch', file])).exitCode, 0);
      await git(exec, 'add', file);
      assert.equal(await git(exec, 'diff', '--cached', '--name-only'), file);
      await git(exec, '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
        'commit', '-m', branch);
      const remoteRef = 'refs/remotes/qualification/' + branch;
      await git(exec, '-c', 'gc.auto=0', 'fetch', remote.root + '/.git', 'HEAD:' + remoteRef);
      assert.equal(await git(exec, 'rev-parse', remoteRef), remote.head);
      assert.equal(await git(exec, 'rev-parse', 'FETCH_HEAD'), remote.head);
      assert.equal(await git(exec, 'ls-files', 'qualification-*.txt'), file);
      assert.equal(await git(exec, 'branch', '--show-current'), branch);
      return await git(exec, 'rev-parse', 'HEAD');
    }));
    if (exactAdminWritable) {
      assert.notEqual(heads[0], heads[1]);
      assert.ok(heads.every(head => head !== first.paths.at(-1)));
    } else {
      assert.deepEqual(heads, [first.paths.at(-1), second.paths.at(-1)]);
    }
  } finally { peer.close(); }
}

async function checkTurn(threadId, turnId) {
  const { data: turns } = await client.request('thread/turns/list', {
    threadId, limit: 2, sortDirection: 'asc', itemsView: 'notLoaded'
  });
  assert.deepEqual(turns.map(turn => [turn.id, turn.status]), [[turnId, 'completed']]);
  const { data } = await client.request('thread/items/list', {
    threadId, turnId, limit: 25, sortDirection: 'asc', deferOutput: { commandExecution: true, mcpToolCall: true }
  });
  assert.ok(data.every(row => row.turnId === turnId));
  const items = data.map(row => row.item);
  const input = items.find(item => item.type === 'userMessage');
  assert.equal(input.clientId, 'managed-fixture-input');
  assert.equal(input.content[0].text, 'Managed fixture input');
  assert.equal(items.find(item => item.type === 'agentMessage').text, 'Managed fixture result');
}
""", (REPO / "controller/src/app-server-connection.mjs").as_uri(),
                        str(physical_socket), env["CODEX_HOME"], str(work), profile_mode,
                        str(root / "completed-turn.json"), json.dumps(linked)],
                       env=env, cwd=work, check=True, timeout=90 if profile_mode.startswith("managed-git-") else 40)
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


def qualify(managed_etc):
    assert os.geteuid() != 0, "The native qualification must run under an ordinary UID"
    assert managed_etc.samefile("/etc"), "The synthetic etc must be mounted at /etc"
    assert os.statvfs("/etc").f_flag & os.ST_RDONLY, "The synthetic /etc must be mounted read-only"
    requirements = managed_etc / "codex/requirements.toml"
    assert not requirements.exists(), "Use a fresh managed policy fixture"
    variables = yaml.safe_load((REPO / "deploy/ansible/group_vars/all.yml").read_text())
    version = variables["relay_codex_cli_version"]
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
        # A poisonous installed-user config must not enter the task's new home.
        # No existing user configuration or credentials are read or modified.
        (home / "config.toml").write_text("invalid = [\n")
        qualify_execution(binary, root, version, requirements)
        assert (home / "config.toml").read_text() == "invalid = [\n"
        assert not (home / "sessions").exists()
        print(f"CODEX_CLI_QUALIFICATION_PASS=version={version}; official-installer; release-symlink; deploy-umask=0077; package-roots=0700; real-jsonl; schema-request-and-semantic-parser; thread-id; native-usage-and-zero-default; model-effort-request; stdin; isolated-home; explicit-approval-and-sandbox-policy; nonzero-exit; optional-mcp-401-success-and-provider-failure; protected-native-errors; native-app-server-unix-managed-profile-trust-turn-and-restart-readback; linked-worktree-sandbox-isolation; model-call=none")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--managed-etc", type=Path, required=True,
                        help="writable path to the etc fixture mounted by qualify_codex_cli.sh")
    qualify(parser.parse_args().managed_etc)
