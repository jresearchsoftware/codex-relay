"""Deterministic tests for the host-local read-only GitHub App gate."""

import contextlib
import importlib.util
import io
import json
import os
import pathlib
import unittest
from unittest import mock


ROOT = pathlib.Path(__file__).resolve().parents[1]
HELPER = ROOT / "roles" / "relay_runtime" / "files" / "relay-app-qualification.py"


def load_helper():
    spec = importlib.util.spec_from_file_location("relay_app_qualification", HELPER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class AppQualificationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.helper = load_helper()

    def test_wrong_app_identity_fails_closed(self):
        with self.assertRaises(self.helper.QualificationFailure):
            self.helper.validate_app_identity({"id": 1002, "slug": "wrong"}, {"app_id": "1001", "slug": "expected"})

    def test_wrong_installation_or_repository_app_fails_closed(self):
        config = {"app_id": "1001", "slug": "expected", "installation_id": "2001"}
        with self.assertRaises(self.helper.QualificationFailure):
            self.helper.validate_installation({"id": 1, "app_id": 1001, "app_slug": "expected"}, config, "REPOSITORY_INSTALLATION")
        with self.assertRaises(self.helper.QualificationFailure):
            self.helper.validate_installation({"id": 2001, "app_id": 1002, "app_slug": "other"}, config, "APP_INSTALLATION")

    def test_insufficient_and_broader_permissions_fail_closed(self):
        required = {"metadata": "read"}
        with self.assertRaises(self.helper.QualificationFailure):
            self.helper.validate_permissions({"metadata": "none"}, required, "TOKEN")
        with self.assertRaises(self.helper.QualificationFailure):
            self.helper.validate_permissions({"metadata": "read", "pull_requests": "write", "administration": "write"}, required, "TOKEN")
        with self.assertRaises(self.helper.QualificationFailure):
            self.helper.validate_permissions({"metadata": "read", "pull_requests": "admin"}, required, "TOKEN")

    def test_installation_token_repository_selector_uses_name_not_owner_name(self):
        self.assertEqual(self.helper.repository_name("example/relay-consumer"), "relay-consumer")

    def test_static_contract_has_no_mutation_endpoints_or_secret_output(self):
        source = HELPER.read_text(encoding="utf-8")
        self.assertIn('"GET"', source)
        self.assertIn('"POST"', source)
        self.assertIn("access_tokens", source)
        self.assertNotIn("/pulls/", source)
        self.assertNotIn("/check-runs", source)
        self.assertNotIn("/contents", source)
        self.assertNotIn("print(token", source)
        self.assertNotIn("print(app_jwt", source)
        self.assertIn("PERSISTENT_TOKEN_VARIABLE_FORBIDDEN", source)

    def test_wrappers_keep_separate_boundaries_and_read_only_contract(self):
        reviewer = (ROOT / "roles" / "relay_runtime" / "templates" / "relay-reviewer-app-qualification.j2").read_text(encoding="utf-8")
        writer = (ROOT / "roles" / "relay_controller" / "templates" / "relay-writer-app-qualification.j2").read_text(encoding="utf-8")
        self.assertIn("relay_reviewer_credential_env_file", reviewer)
        self.assertIn("relay_writer_credential_env_file", writer)
        self.assertIn("id -un", reviewer)
        self.assertIn("id -u", writer)
        self.assertIn("RELAY_EXPECTED_WRITE_PERMISSION_NAMES", reviewer)
        self.assertIn("RELAY_EXPECTED_WRITE_PERMISSION_NAMES", writer)
        self.assertIn("RELAY_TOKEN_PERMISSIONS='metadata:read'", reviewer)
        self.assertIn("RELAY_TOKEN_PERMISSIONS='metadata:read'", writer)
        self.assertNotIn("GITHUB_WRITER_TOKEN=", reviewer)
        self.assertNotIn("GITHUB_REVIEWER_TOKEN=", writer)

    def test_writer_contract_includes_only_admitted_routing_write_permissions(self):
        self.assertEqual(
            self.helper.EXPECTED_WRITE_PERMISSION_NAMES["writer"],
            {"contents", "issues", "pull_requests", "workflows"},
        )
        writer = (ROOT / "roles" / "relay_controller" / "templates" / "relay-writer-app-qualification.j2").read_text(encoding="utf-8")
        self.assertIn("RELAY_EXPECTED_WRITE_PERMISSION_NAMES='contents,issues,pull_requests,workflows'", writer)
        self.assertNotIn("RELAY_EXPECTED_WRITE_PERMISSION_NAMES='contents,issues,pull_requests'", writer)

    def reviewer_permissions(self):
        with mock.patch.dict(os.environ, {"RELAY_EXPECTED_WRITE_PERMISSION_NAMES": "pull_requests,checks,issues"}, clear=False):
            return self.helper.expected_installation_permissions({"role": "reviewer"})

    def test_reviewer_contract_requires_actions_read_and_issues_write(self):
        self.assertEqual(
            self.helper.EXPECTED_WRITE_PERMISSION_NAMES["reviewer"],
            {"pull_requests", "checks", "issues"},
        )
        self.assertEqual(
            self.helper.EXPECTED_READ_PERMISSION_NAMES["reviewer"],
            {"metadata", "actions"},
        )
        reviewer = (ROOT / "roles" / "relay_runtime" / "templates" / "relay-reviewer-app-qualification.j2").read_text(encoding="utf-8")
        self.assertIn("RELAY_EXPECTED_WRITE_PERMISSION_NAMES='pull_requests,checks,issues'", reviewer)
        required = self.reviewer_permissions()
        self.assertEqual(required, {
            "metadata": "read", "actions": "read", "pull_requests": "write",
            "checks": "write", "issues": "write",
        })
        self.assertEqual(self.helper.validate_permissions(required, required, "APP_INSTALLATION", exact=True), required)

    def test_reviewer_missing_or_weaker_permission_fails_closed(self):
        required = self.reviewer_permissions()
        for name, level in required.items():
            with self.subTest(name=name, case="missing"):
                actual = {key: value for key, value in required.items() if key != name}
                with self.assertRaisesRegex(self.helper.QualificationFailure, "PERMISSION_INSUFFICIENT"):
                    self.helper.validate_permissions(actual, required, "APP_INSTALLATION", exact=True)
            with self.subTest(name=name, case="weaker"):
                actual = {**required, name: "read" if level == "write" else "none"}
                with self.assertRaisesRegex(self.helper.QualificationFailure, "PERMISSION_INSUFFICIENT"):
                    self.helper.validate_permissions(actual, required, "APP_INSTALLATION", exact=True)

    def test_reviewer_unexpected_or_stronger_permission_fails_closed(self):
        required = self.reviewer_permissions()
        for name in ("contents", "workflows", "administration", "repository_projects"):
            for level in ("none", "read", "write", "admin"):
                with self.subTest(name=name, level=level):
                    with self.assertRaises(self.helper.QualificationFailure):
                        self.helper.validate_permissions({**required, name: level}, required, "APP_INSTALLATION", exact=True)
        for name in ("metadata", "actions"):
            with self.subTest(name=name, case="stronger"):
                with self.assertRaisesRegex(self.helper.QualificationFailure, "PERMISSION_SCOPE_TOO_BROAD"):
                    self.helper.validate_permissions({**required, name: "write"}, required, "APP_INSTALLATION", exact=True)

    def test_writer_additional_read_permission_remains_accepted(self):
        with mock.patch.dict(os.environ, {"RELAY_EXPECTED_WRITE_PERMISSION_NAMES": "contents,issues,pull_requests,workflows"}, clear=False):
            required = self.helper.expected_installation_permissions({"role": "writer"})
        actual = {**required, "actions": "read"}
        self.assertEqual(self.helper.validate_permissions(actual, required, "APP_INSTALLATION"), actual)

    def test_reviewer_qualification_checks_exact_installation_and_probe_permissions(self):
        required = self.reviewer_permissions()
        config = {"role": "reviewer", "app_id": "1001", "slug": "expected",
                  "installation_id": "2001", "repository": "example/relay-consumer",
                  "expected_actor": "expected[bot]"}
        installation = {"id": 2001, "app_id": 1001, "app_slug": "expected",
                        "repository_selection": "selected", "permissions": required}
        for unexpected_at in (None, "installation", "token"):
            with self.subTest(unexpected_at=unexpected_at):
                responses = [
                    {"id": 1001, "slug": "expected"},
                    {**installation, "permissions": {**required, "contents": "read"}} if unexpected_at == "installation" else installation,
                    installation,
                    {"token": "synthetic-token", "expires_at": "synthetic-expiry",
                     "permissions": {"metadata": "read", "actions": "read"} if unexpected_at == "token" else {"metadata": "read"}},
                    {"full_name": config["repository"]},
                ]
                with mock.patch.dict(os.environ, {
                    "RELAY_EXPECTED_WRITE_PERMISSION_NAMES": "pull_requests,checks,issues",
                    "RELAY_TOKEN_PERMISSIONS": "metadata:read",
                }, clear=False), mock.patch.object(self.helper, "create_app_jwt", return_value="synthetic-jwt"), \
                        mock.patch.object(self.helper, "parse_expiry", return_value=3600), \
                        mock.patch.object(self.helper, "request_json", side_effect=responses) as request:
                    if unexpected_at:
                        with self.assertRaisesRegex(self.helper.QualificationFailure, "PERMISSION_SCOPE_TOO_BROAD"):
                            self.helper.qualify(config)
                    else:
                        result = self.helper.qualify(config)
                        self.assertEqual(result["token_permissions"], "metadata:read")
                        self.assertEqual(request.call_args_list[3].kwargs["body"], {
                            "repositories": ["relay-consumer"], "permissions": {"metadata": "read"},
                        })
                        self.assertEqual(request.call_args_list[-1].args[:2], ("GET", "/repos/example/relay-consumer"))

    def test_writer_missing_workflow_permission_fails_closed(self):
        with mock.patch.dict(os.environ, {"RELAY_EXPECTED_WRITE_PERMISSION_NAMES": "contents,issues,pull_requests,workflows"}, clear=False):
            required = self.helper.expected_installation_permissions({"role": "writer"})
        self.assertEqual(
            required,
            {"metadata": "read", "contents": "write", "issues": "write", "pull_requests": "write", "workflows": "write"},
        )
        with self.assertRaises(self.helper.QualificationFailure):
            self.helper.validate_permissions(
                {"metadata": "read", "contents": "write", "issues": "write", "pull_requests": "write"},
                required,
                "APP_INSTALLATION",
            )

    def test_preflight_batches_shared_requests_and_keeps_each_repository_probe(self):
        repositories = [f"example/{name}" for name in ("one", "two", "three", "four")]
        configured_names = "contents,issues,pull_requests,workflows"
        pool = {"appId": "1001", "installationId": "2001", "organization": "example", "repositories": repositories}
        config = {"role": "writer", "app_id": "1001", "installation_id": "2001", "slug": "expected",
                  "expected_actor": "expected[bot]", "repository": repositories[0]}
        environment = {"RELAY_MANAGED_POOL_BINDING": json.dumps(pool),
                       "RELAY_EXPECTED_WRITE_PERMISSION_NAMES": configured_names, "RELAY_TOKEN_PERMISSIONS": "metadata:read"}
        with mock.patch.dict(os.environ, environment, clear=True):
            required = self.helper.expected_installation_permissions(config)
            installation = {"id": 2001, "app_id": 1001, "app_slug": "expected", "repository_selection": "selected",
                            "account": {"login": "example", "type": "Organization"}, "permissions": required}
            common = [(mock.call("GET", "/app", "synthetic-jwt"), {"id": 1001, "slug": "expected"}),
                      (mock.call("GET", "/app/installations/2001", "synthetic-jwt"), installation)]
            targets = []
            for index, repository in enumerate(repositories):
                token = f"synthetic-token-{index}"
                permissions = {"metadata": "read"}
                targets.append([
                    (mock.call("GET", f"/repos/{repository}/installation", "synthetic-jwt"), installation),
                    (mock.call("POST", "/app/installations/2001/access_tokens", "synthetic-jwt",
                               body={"repositories": [repository.split("/")[1]], "permissions": permissions}),
                     {"token": token, "expires_at": "synthetic-expiry", "permissions": permissions}),
                    (mock.call("GET", f"/repos/{repository}", token), {"full_name": repository}),
                ])
            individual = [request for target in targets for request in common + target]
            batch = common + [request for target in targets for request in target]
            with mock.patch.object(self.helper, "create_app_jwt", return_value="synthetic-jwt") as sign, \
                    mock.patch.object(self.helper, "parse_expiry", return_value=3600), \
                    mock.patch.object(self.helper, "request_json", side_effect=[result for _, result in individual]) as request:
                for repository in repositories:
                    self.helper.qualify({**config, "repository": repository})
                self.assertEqual(request.call_args_list, [call for call, _ in individual])
                self.assertEqual(request.call_count, 20)
                self.assertEqual(sign.call_count, 4)

            for invalid_response, replacement, expected in (
                (None, None, "APP_QUALIFICATION_PASS repositories=4\n"),
                (5, {**installation, "id": 999}, "APP_QUALIFICATION_FAIL code=REPOSITORY_INSTALLATION_INSTALLATION_MISMATCH\n"),
                (6, {"token": "synthetic-token", "expires_at": "synthetic-expiry",
                     "permissions": {"metadata": "read", "actions": "write"}},
                 "APP_QUALIFICATION_FAIL code=TOKEN_PERMISSION_SCOPE_TOO_BROAD\n"),
                (7, {"full_name": "other/two"}, "APP_QUALIFICATION_FAIL code=REPOSITORY_PROBE_SCOPE_MISMATCH\n"),
            ):
                with self.subTest(invalid_response=invalid_response):
                    responses = [result for _, result in batch]
                    if invalid_response is not None:
                        responses[invalid_response] = replacement
                    stdin = mock.Mock(buffer=io.BytesIO(json.dumps(repositories).encode()))
                    output = io.StringIO()
                    with mock.patch.object(self.helper.sys, "stdin", stdin), contextlib.redirect_stdout(output), \
                            mock.patch.object(self.helper, "validate_configuration", return_value=config) as validate, \
                            mock.patch.object(self.helper, "create_app_jwt", return_value="synthetic-jwt") as sign, \
                            mock.patch.object(self.helper, "parse_expiry", return_value=3600), \
                            mock.patch.object(self.helper, "request_json", side_effect=responses) as request:
                        self.assertEqual(self.helper.main(["--batch"]), int(invalid_response is not None))
                    validate.assert_called_once_with(repositories[0])
                    self.assertEqual(sign.call_count, 1)
                    expected_requests = batch if invalid_response is None else batch[:invalid_response + 1]
                    self.assertEqual(request.call_args_list, [call for call, _ in expected_requests])
                    self.assertEqual(request.call_count, 14 if invalid_response is None else invalid_response + 1)
                    self.assertEqual(output.getvalue(), expected)

    def test_pool_binding_cannot_expand_reviewer_permissions(self):
        with mock.patch.dict(os.environ, {"RELAY_MANAGED_POOL_BINDING": json.dumps({
            "appId": "1001", "installationId": "2001", "organization": "example",
            "repositories": ["example/relay-consumer"],
        })}):
            required = self.reviewer_permissions()
            with self.assertRaisesRegex(self.helper.QualificationFailure, "PERMISSION_SCOPE_TOO_BROAD"):
                self.helper.validate_permissions(
                    {**required, "organization_self_hosted_runners": "write"},
                    required, "APP_INSTALLATION", exact=True)

    def test_invalid_or_out_of_scope_pool_binding_fails_closed(self):
        config = {"role": "writer", "app_id": "1001", "installation_id": "2001",
                  "repository": "example/relay-consumer"}
        binding = {"appId": "1001", "installationId": "2001", "organization": "example",
                   "repositories": ["example/relay-consumer"]}
        for raw in ("{", "true", "[]", json.dumps({**binding, "appId": 1001}),
                    json.dumps({**binding, "repositories": []}),
                    json.dumps({**binding, "repositories": ["foreign/relay-consumer"]}),
                    json.dumps({**binding, "repositories": ["example/other"]}),
                    json.dumps({**binding, "organization": "foreign"}),
                    json.dumps({**binding, "permission": "administration"})):
            with self.subTest(raw=raw), mock.patch.dict(os.environ, {"RELAY_MANAGED_POOL_BINDING": raw}):
                with self.assertRaisesRegex(self.helper.QualificationFailure, "MANAGED_POOL_BINDING_INVALID"):
                    self.helper.managed_pool_binding(config)


if __name__ == "__main__":
    unittest.main()
