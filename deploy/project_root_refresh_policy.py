"""Read-only qualification of the owner-provisioned refresh-only runner group.

This is deliberately separate from lifecycle Preflight and Apply: unpublished
consumer workflows can delay automatic refresh without delaying deployment.
"""
from managed_pool import PROJECT_ROOT_REFRESH_WORKFLOW
from project_root_refresh import check


def qualify(config, github):
    consumer = config['consumer']
    repositories = consumer.get('projectRootRefreshRepositories', [])
    if not repositories:
        return {'status': 'disabled', 'repositories': []}
    runner = config['environment']['projectRootRefreshRunner']
    groups = github.pages('/orgs/' + github.organization + '/actions/runner-groups', 'runner_groups')
    matches = [group for group in groups if group.get('name') == runner['group']]
    check(len(matches) == 1, 'PROJECT_ROOT_REFRESH_GROUP_UNPROVEN')
    path = '/orgs/' + github.organization + '/actions/runner-groups/' + str(matches[0]['id'])
    group = github.request('GET', path)
    check(group.get('visibility') == 'selected', 'PROJECT_ROOT_REFRESH_GROUP_UNPROVEN')
    selected = github.pages(path + '/repositories', 'repositories')
    check(len(selected) == len(repositories)
          and {row.get('full_name') for row in selected} == set(repositories),
          'PROJECT_ROOT_REFRESH_REPOSITORIES_UNPROVEN')
    restricted = runner['workflowRestriction'] == 'selected-workflows'
    check(group.get('restricted_to_workflows') is restricted, 'PROJECT_ROOT_REFRESH_WORKFLOWS_UNPROVEN')
    if restricted:
        refs = {repository + '/' + PROJECT_ROOT_REFRESH_WORKFLOW + '@refs/heads/main'
                for repository in repositories}
        workflows = group.get('selected_workflows')
        check(isinstance(workflows, list) and len(workflows) == len(refs) and set(workflows) == refs,
              'PROJECT_ROOT_REFRESH_WORKFLOWS_UNPROVEN')
        for repository in repositories:
            workflow = github.request('GET', '/repos/' + repository + '/actions/workflows/'
                                      + PROJECT_ROOT_REFRESH_WORKFLOW.rsplit('/', 1)[-1])
            check(workflow.get('path') == PROJECT_ROOT_REFRESH_WORKFLOW and workflow.get('state') == 'active',
                  'PROJECT_ROOT_REFRESH_WORKFLOW_UNAVAILABLE')
    members = github.pages(path + '/runners', 'runners')
    check(len(members) == 1 and members[0].get('name') == runner['name']
          and members[0].get('status') == 'online'
          and runner['label'] in {row.get('name') for row in members[0].get('labels', [])},
          'PROJECT_ROOT_REFRESH_RUNNER_UNPROVEN')
    return {'status': 'ready', 'repositories': repositories,
            'workflowRestriction': runner['workflowRestriction'], 'runner': runner['name']}


def owner_check(config):
    import os
    from managed_pool import GitHub
    from pool_authorization import installation_authorization
    check(os.geteuid() == 0, 'PROJECT_ROOT_REFRESH_OWNER_REQUIRED')
    if not config['consumer'].get('projectRootRefreshRepositories'):
        return {'status': 'disabled', 'repositories': []}
    authorization = installation_authorization(config)
    return qualify(config, GitHub(authorization['installationToken'], authorization['organization']))
