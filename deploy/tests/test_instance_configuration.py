"""Native configuration namespaces preserve real credential and Runner identities."""
import copy
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'deploy'))
import config


def inputs(namespace='codex-relay'):
    value = config.load(ROOT / 'deploy/example.json', ROOT)
    value['environment']['namespace'] = namespace
    value['consumer']['paths'] = {
        'credentialEnv': '/etc/' + namespace + '/writer-credentials/github-app.env',
        'credentialKeyFile': '/etc/' + namespace + '/writer-credentials/github-app-private-key.pem'}
    return value


def test_isolated_consumer_cannot_point_privileged_paths_at_another_namespace():
    value = inputs()
    value['consumer']['paths']['credentialEnv'] = '/etc/other-relay/writer-credentials/github-app.env'
    with pytest.raises(config.InvalidConfig, match='native.credential-path-namespace'):
        config.validate(value, ROOT)


@pytest.mark.parametrize('field,foreign', [
    ('credentialEnv', '/etc/foreign/writer-credentials/github-app.env'),
    ('credentialKeyFile', '/etc/foreign/writer-credentials/github-app-private-key.pem'),
    ('credentialKeyFile', '/etc/global-key.pem'),
])
def test_native_writer_paths_keep_the_configured_namespace_without_instance(field, foreign):
    value = inputs()
    assert 'instance' not in value['environment']
    value['consumer']['paths'][field] = foreign
    with pytest.raises(config.InvalidConfig, match='native.credential-path-namespace'):
        config.validate(value, ROOT)


@pytest.mark.parametrize('namespace,service', [
    ('codex-relay', 'relay-runner.service'),
    ('native-test', 'native-test-runner.service'),
    ('another-relay', 'another-relay-runner.service'),
])
def test_legacy_production_identity_is_only_migration_data(namespace, service):
    value = inputs(namespace)
    value['environment']['runner'] = {'user':'legacy-production','name':'legacy-production','scope':'organization','group':'legacy-production','labels':['legacy']}
    config.validate(value, ROOT)
    compiled = config.compile_inputs(value)
    assert compiled['relay_legacy_production_runner_service_name'] == service
    assert 'relay_runner_service_name' not in compiled
    assert compiled['relay_legacy_production_runner'] == value['environment']['runner']
    assert compiled['relay_install_root'] == '/opt/' + namespace
    assert compiled['relay_config_root'] == '/etc/' + namespace
    assert compiled['relay_state_root'] == '/var/lib/' + namespace
    assert compiled['relay_production_operation_lock_path'] == '/run/' + namespace + '/production-operation.lock'
    assert compiled['relay_writer_credential_key_file'].startswith('/etc/' + namespace + '/')
    assert not any(key in compiled for key in ['relay_controller_service_name','relay_reviewer_service_name',
                                              'relay_reviewer_recovery_timer_name','relay_manual_outcome_socket'])


def test_changing_consumer_namespace_does_not_resize_or_duplicate_the_shared_general_pool():
    first, second = inputs(), inputs('another-relay')
    for value in [first, second]:
        config.validate(value, ROOT)
    left, right = config.compile_inputs(first), config.compile_inputs(second)
    assert left['relay_general_runner_pool']['members'] == right['relay_general_runner_pool']['members']
    assert left['relay_general_runner_pool']['desiredCapacity'] == right['relay_general_runner_pool']['desiredCapacity']
    assert len(left['relay_general_runner_pool']['members']) == 32
    assert left['relay_app_server_user'] != right['relay_app_server_user']


@pytest.mark.parametrize('namespace', ['n', 'namespace-with-a-long-name-123456'])
def test_app_server_account_is_stable_bounded_and_distinct_from_root(namespace):
    identity = config.app_server_identity(namespace)
    assert identity == config.app_server_identity(namespace)
    assert identity != 'root' and len(identity) <= 32
