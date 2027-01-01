"""Repository authority, isolated projection and independent optional ACL proof."""
import copy
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'deploy'))
import config
import project_root_refresh as refresh
import project_root_refresh_policy as policy
from managed_pool import pool_contract, PROJECT_ROOT_REFRESH_WORKFLOW, GitHub, PoolError


def configured():
    value = json.loads((ROOT / 'deploy/example.json').read_text())
    repository = value['consumer']['repository']
    value['consumer']['projectRootRefreshRepositories'] = [repository]
    value['consumer']['repositoryAppServerTargets'] = {repository: {
        'socketPath': '/run/example-standard/control.sock', 'workspaceRoot': '/srv/standard/work',
        'codexHome': '/srv/standard/home', 'projectRoot': '/srv/standard/main',
        'privileged': {'socketPath': '/run/example-owner/control.sock', 'workspaceRoot': '/srv/owner/work',
                       'codexHome': '/srv/owner/home', 'projectRoot': '/srv/owner/main'}}}
    value['environment']['projectRootRefreshRunner'] = {
        'user': 'relay-refresh', 'name': 'relay-refresh', 'group': 'isolated-refresh',
        'label': 'relay-refresh', 'workflowRestriction': 'repositories'}
    return value


def test_enabled_isolated_configuration_preserves_the_lifecycle_only_pool():
    value = configured()
    value['environment']['localApply'] = {'source': 'installed'}
    repository = value['consumer']['repository']
    value['source']['repository'] = 'https://github.com/' + repository + '.git'
    config.validate(value, ROOT)
    contract = pool_contract(value)
    assert contract['workflowRefs'] == [repository + '/.github/workflows/manual-main-production-deploy.yml@refs/heads/main']
    enabled = copy.deepcopy(contract)
    value['consumer'].pop('projectRootRefreshRepositories')
    value['environment'].pop('projectRootRefreshRunner')
    config.validate(value, ROOT)
    assert pool_contract(value) == enabled
    assert config.compile_inputs(value)['relay_project_root_refresh_enabled'] is False


def test_closed_unused_general_pool_preserves_owner_file_mode_without_refresh():
    value = configured()
    config.validate(value, ROOT)
    contract = pool_contract(value)
    repository = value['consumer']['repository']
    github = GitHub('synthetic-token-never-transmitted', contract['organization'])
    group = {'id': 5, 'name': contract['group'], 'visibility': 'selected',
             'restricted_to_workflows': True, 'selected_workflows': []}
    github.pages = lambda path, field: [group] if field == 'runner_groups' else [{'full_name': repository}]
    github.request = lambda *args: group
    assert github.qualify(contract, {repository: []}) == 5
    with pytest.raises(PoolError, match='GROUP_WORKFLOWS_UNPROVEN'):
        github.qualify(contract, {repository: [repository + '/.github/workflows/lifecycle.yml@refs/heads/main']})
    group['restricted_to_workflows'] = False
    with pytest.raises(PoolError, match='GROUP_RESTRICTIONS_UNPROVEN'): github.qualify(contract, {repository: []})
    group['restricted_to_workflows'] = True
    group['selected_workflows'] = [repository + '/.github/workflows/foreign.yml@refs/heads/main']
    with pytest.raises(PoolError, match='GROUP_UNTRUSTED_WORKFLOW_REF'): github.qualify(contract, {repository: []})


@pytest.mark.parametrize('bad', ['general-user', 'broker-user', 'general-group', 'runner-name',
                               'missing-runner', 'unknown-mode', 'unknown-repository', 'missing-pair'])
def test_isolated_configuration_refuses_ambiguous_authority(bad):
    value = configured()
    runner = value['environment']['projectRootRefreshRunner']
    if bad == 'general-user': runner['user'] = value['environment']['generalRunner']['user']
    elif bad == 'broker-user': value['environment']['nativeGithub'] = {'users': [runner['user']]}
    elif bad == 'general-group': runner['group'] = value['environment']['generalRunner']['group']
    elif bad == 'runner-name': runner['name'] = value['environment']['generalRunner']['name']
    elif bad == 'missing-runner': del value['environment']['projectRootRefreshRunner']
    elif bad == 'unknown-mode': runner['workflowRestriction'] = 'unrestricted'
    elif bad == 'unknown-repository': value['consumer']['projectRootRefreshRepositories'] = ['example-org/foreign']
    else: value['consumer']['repositoryAppServerTargets'] = {}
    with pytest.raises(config.InvalidConfig): config.validate(value, ROOT)


@pytest.mark.parametrize('status,body,link', [
    (200, {'total_count': 1, 'repositories': [{'full_name': 'example-org/sample-project'}]}, None),
    (200, {'total_count': 1, 'repositories': [{'full_name': 'example-org/foreign'}]}, None),
    (200, {'total_count': 2, 'repositories': [{'full_name': 'example-org/sample-project'}]}, None),
    (200, {'total_count': True, 'repositories': [{'full_name': 'example-org/sample-project'}]}, None),
    (200, {'total_count': 1, 'repositories': []}, None),
    (200, {'total_count': 1, 'repositories': [{'full_name': 'example-org/sample-project'}]}, '<next>'),
    (302, {}, None), (401, {}, None), (403, {}, None),
])
def test_fixed_authenticated_api_scope_is_exact_and_never_redirected(monkeypatch, status, body, link):
    calls = []
    class Connection:
        def __init__(self, host, **kwargs):
            assert host == 'api.github.com' and kwargs['context'].check_hostname
        def request(self, method, path, *, headers):
            assert method == 'GET' and path == '/installation/repositories?per_page=2'
            assert headers['Authorization'] == 'Bearer synthetic-token'
            calls.append(path)
        def getresponse(self):
            return SimpleNamespace(status=status, getheader=lambda name: link,
                                   read=lambda maximum: json.dumps(body).encode())
        def close(self): calls.append('closed')
    monkeypatch.setattr(refresh.http.client, 'HTTPSConnection', Connection)
    if status == 200 and body == {'total_count': 1, 'repositories': [{'full_name': 'example-org/sample-project'}]} and not link and type(body['total_count']) is int:
        refresh.authorize_repository('example-org/sample-project', b'synthetic-token')
    else:
        with pytest.raises(refresh.RefreshError, match='CALLER_REPOSITORY_UNPROVEN'):
            refresh.authorize_repository('example-org/sample-project', b'synthetic-token')
    assert calls == ['/installation/repositories?per_page=2', 'closed']


def test_disabled_and_unregistered_requests_stop_before_external_or_git_access(monkeypatch):
    monkeypatch.setattr(refresh, 'authorize_repository', lambda *args: pytest.fail('must not contact GitHub'))
    with pytest.raises(refresh.RefreshError, match='REFRESH_NOT_ENABLED'):
        refresh.refresh_authorized_roots({'repository': 'example-org/sample-project'}, 'example-org/sample-project', b'x')
    with pytest.raises(refresh.RefreshError, match='REPOSITORY_NOT_CONFIGURED'):
        refresh.refresh_authorized_roots({'projectRootRefreshRepositories': ['example-org/foreign']}, 'example-org/foreign', b'x')


class Github:
    organization = 'example-org'
    def __init__(self, value):
        self.runner = value['environment']['projectRootRefreshRunner']
        self.repositories = value['consumer']['projectRootRefreshRepositories']
        self.group = {'id': 5, 'name': self.runner['group'], 'visibility': 'selected',
                      'restricted_to_workflows': self.runner['workflowRestriction'] == 'selected-workflows',
                      'selected_workflows': [r + '/' + PROJECT_ROOT_REFRESH_WORKFLOW + '@refs/heads/main' for r in self.repositories]}
        self.workflow_reads = []
        self.workflow_state = 'active'
    def pages(self, path, field):
        if field == 'runner_groups': return [self.group]
        if field == 'repositories': return [{'full_name': r} for r in self.repositories]
        if field == 'runners': return [{'name': self.runner['name'], 'status': 'online', 'labels': [{'name': self.runner['label']}]}]
        pytest.fail(field)
    def request(self, method, path):
        assert method == 'GET'
        if '/actions/workflows/' in path:
            self.workflow_reads.append(path)
            return {'state': self.workflow_state, 'path': PROJECT_ROOT_REFRESH_WORKFLOW}
        return self.group


@pytest.mark.parametrize('mode', ['repositories', 'selected-workflows'])
def test_optional_refresh_readiness_owns_each_acl_mode_separately(mode):
    value = configured()
    value['environment']['projectRootRefreshRunner']['workflowRestriction'] = mode
    github = Github(value)
    assert policy.qualify(value, github)['status'] == 'ready'
    assert len(github.workflow_reads) == (1 if mode == 'selected-workflows' else 0)
    github.group['visibility'] = 'all'
    with pytest.raises(refresh.RefreshError, match='GROUP_UNPROVEN'): policy.qualify(value, github)


def test_explicit_workflow_mode_requires_published_active_exact_refs_only_for_refresh():
    value = configured()
    value['environment']['projectRootRefreshRunner']['workflowRestriction'] = 'selected-workflows'
    github = Github(value)
    github.workflow_state = 'disabled_manually'
    with pytest.raises(refresh.RefreshError, match='WORKFLOW_UNAVAILABLE'): policy.qualify(value, github)
    github.workflow_state = 'active'
    github.group['selected_workflows'] = ['example-org/sample-project/.github/workflows/other.yml@refs/heads/main']
    with pytest.raises(refresh.RefreshError, match='WORKFLOWS_UNPROVEN'): policy.qualify(value, github)
    config.validate(value, ROOT)
    assert all(not refs for refs in pool_contract(value)['workflowRefsByRepository'].values())
