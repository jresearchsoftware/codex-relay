"""Exercise complete Git comparisons and actual CI evidence failure paths."""
import copy
import importlib.util
import json
import os
from pathlib import Path
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('validation_scope', ROOT / 'scripts/validation-scope.py')
scope = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scope)


@pytest.mark.parametrize(('paths', 'expected'), [
    (['README.md'], 'documentation'),
    (['docs/qualification/example.md'], 'documentation'),
    (['docs/codex/developer.md', '.codex/agents/reviewer.toml'], 'roles'),
    (['packages/notification-dispatcher/skill/SKILL.md',
      'packages/notification-dispatcher/test/dispatcher.test.mjs'], 'dispatcher'),
    (['README.md', 'docs/codex/reviewer.md'], 'bounded'),
    (['packages/notification-dispatcher/skill/SKILL.md', 'deploy/native-github/client.mjs'], 'full'),
    (['scripts/validation-scope.py'], 'full'),
    (['deploy/tests/test_validation_scope.py'], 'full'),
    (['.github/workflows/relay-exact-head-validation.yml'], 'full'),
    (['scripts/qualify-notification-dispatcher.py'], 'dispatcher'),
    (['docs/validation.md'], 'full'),
    (['AGENTS.md'], 'full'),
    (['vibevm/vibespecs/boot/90-user.md'], 'full'),
    (['docs/codex/native-workflow.md'], 'full'),
    (['docs/vibevm.md'], 'full'),
    (['unknown.md'], 'full'),
    (['docs/qualification/../execution-policy.md'], 'full'),
    ([], 'full'),
])
def test_conservative_behavior_categories(paths, expected):
    assert scope.select(paths)[0] == expected
    assert scope.select(paths, event='push')[0] == 'full'
    assert scope.select(paths, complete=False)[0] == 'full'


def test_complete_component_and_documentation_union_keeps_its_checks():
    paths = ['packages/notification-dispatcher/skill/scripts/dispatcher.js',
             *sorted(scope.DISPATCHER_SCRIPTS), 'docs/qualification/component-result.md',
             'README.md', 'docs/codex/developer.md']
    selected, reason = scope.select(paths)
    assert selected == 'bounded'
    assert reason == 'known check union: dispatcher, documentation, roles'
    # A common or unknown dependency changes the guarantees, not just the label.
    for shared in ('scripts/test-deployment.py', 'toolchain/vibevm-development.json',
                   'docs/codex/native-workflow.md', 'scripts/unclassified-component.mjs'):
        assert scope.select([*paths, shared])[0] == 'full'
    assert scope.select(paths, event='push')[0] == 'full'
    assert scope.select(paths, complete=False)[0] == 'full'
    # Every required non-runtime command is identical to each individual narrow
    # category's checks. Runtime exclusions still require an executed diagnostic.
    for job, checks in scope.REQUIRED_STEPS.items():
        actual = {name: {'outcome': 'success'} for name in (*checks, 'scope', 'exclusions')}
        scope.verify_job(job, selected, actual)
        for individual in ('documentation', 'roles', 'dispatcher'):
            scope.verify_job(job, individual, actual)


def test_pinned_real_whole_component_changes_and_sensitive_dependency():
    fixture = json.loads((ROOT / 'deploy/tests/fixtures/validation-component-changes.json').read_text())
    first, second = fixture['cases']
    assert (first['head'], first['changed_files']) == ('633a5f5bd429662c4265514ecdd71828fac6ff8d', 20)
    assert (second['head'], second['changed_files']) == ('2967d52d4ce4042febcf1c8e78f86afc9431435d', 12)
    for example in fixture['cases']:
        paths = [entry['path'] for entry in example['files']]
        assert len(paths) == len(set(paths)) == example['changed_files']
        assert scope.select(paths)[0] == example['expected_scope']
        assert scope.select(paths, event='push')[0] == 'full'
    first_paths = [entry['path'] for entry in first['files']]
    assert sum(path.startswith('packages/notification-dispatcher/') for path in first_paths) == 15
    assert scope.DISPATCHER_SCRIPTS.issubset(first_paths)
    second_paths = [entry['path'] for entry in second['files']]
    assert 'docs/codex/native-workflow.md' in second_paths
    # Removing that shared workflow input gives a known bounded union; no PR
    # number or report filename is used by production selection.
    assert scope.select([p for p in second_paths if p != 'docs/codex/native-workflow.md'])[0] == 'bounded'


@pytest.fixture
def repository(tmp_path):
    def git(*args):
        return subprocess.check_output(['git', '-C', str(tmp_path), *args],
                                       stderr=subprocess.PIPE).decode().strip()
    git('init', '-b', 'main')
    git('config', 'user.name', 'Synthetic fixture')
    git('config', 'user.email', 'fixture@example.invalid')
    def commit(path, contents):
        target = tmp_path / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(contents)
        git('add', '-A')
        git('commit', '-m', 'fixture input')
        return git('rev-parse', 'HEAD')
    base = commit('README.md', 'first\n')
    return tmp_path, git, commit, base


def test_full_pr_not_last_commit_and_main_changes_are_excluded(repository):
    root, git, commit, base = repository
    commit('docs/codex/developer.md', 'role\n')
    head = commit('docs/codex/reviewer.md', 'review\n')
    git('checkout', '-b', 'base-advance', base)
    advanced_base = commit('deploy/runtime.py', 'unrelated main input\n')
    git('checkout', '--detach', head)
    paths = scope.comparison(advanced_base, head, root=root)
    assert paths == ['docs/codex/developer.md', 'docs/codex/reviewer.md']
    assert scope.select(paths)[0] == 'roles'


def test_rename_checks_both_old_and_new_paths_and_deletion(repository):
    root, git, commit, base = repository
    git('mv', 'README.md', 'unrecognized.md')
    git('commit', '-m', 'rename fixture')
    paths = scope.comparison(base, git('rev-parse', 'HEAD'), root=root)
    assert paths == ['README.md', 'unrecognized.md']
    assert scope.select(paths)[0] == 'full'
    head = commit('docs/codex/developer.md', 'role\n')
    git('rm', 'unrecognized.md')
    git('commit', '-m', 'delete fixture')
    assert scope.comparison(head, git('rev-parse', 'HEAD'), root=root) == ['unrecognized.md']


def test_incomplete_or_wrong_revision_cannot_select_narrow(repository):
    root, git, commit, base = repository
    head = commit('docs/codex/reviewer.md', 'review\n')
    for bad_base, bad_head in [(None, head), ('0' * 40, head), ('f' * 40, head), (head, base)]:
        with pytest.raises((ValueError, subprocess.SubprocessError)):
            scope.comparison(bad_base, bad_head, root=root)
    (root / '.git/shallow').write_text(base + '\n')
    with pytest.raises(ValueError, match='shallow'):
        scope.comparison(base, head, root=root)


@pytest.mark.parametrize('job', scope.REQUIRED_STEPS)
@pytest.mark.parametrize('selection', scope.SCOPES)
def test_success_without_required_execution_is_not_proof(job, selection):
    steps = {name: {'outcome': 'success'} for name in
             (*scope.REQUIRED_STEPS[job], 'scope', 'exclusions', 'refresh')}
    scope.verify_job(job, selection, steps)
    # Keep a misleading green conclusion: outcome is authoritative even when
    # continue-on-error, missing, cancelled or skipped work looks successful.
    required = list(scope.REQUIRED_STEPS[job])
    if job in ('runtime', 'installed-runtime') and selection != 'full':
        required = ['exclusions']
    if job == 'deployment' and selection == 'full':
        required.append('refresh')
    for name in ['scope', *required]:
        missing = copy.deepcopy(steps)
        del missing[name]
        with pytest.raises(ValueError):
            scope.verify_job(job, selection, missing)
        for outcome in ('failure', 'cancelled', 'skipped', ''):
            changed = copy.deepcopy(steps)
            changed[name] = {'outcome': outcome, 'conclusion': 'success'}
            with pytest.raises(ValueError):
                scope.verify_job(job, selection, changed)


def test_unknown_selection_and_job_never_verify():
    for selection in ('', 'unknown'):
        with pytest.raises(ValueError):
            scope.verify_job('source', selection, {})
    with pytest.raises(ValueError):
        scope.verify_job('missing', 'full', {})


def test_cli_unavailable_diff_falls_back_and_explains(tmp_path):
    output, summary = tmp_path / 'output', tmp_path / 'summary'
    result = subprocess.run(['python3', str(ROOT / 'scripts/validation-scope.py')],
                            env={**os.environ, 'BASE_SHA': '', 'HEAD_SHA': '',
                                 'GITHUB_EVENT_NAME': 'pull_request', 'GITHUB_OUTPUT': str(output),
                                 'GITHUB_STEP_SUMMARY': str(summary)}, capture_output=True, text=True)
    assert result.returncode == 0
    assert output.read_text() == 'scope=full\n'
    assert 'comparison unavailable' in summary.read_text()
    assert '"comparison_error": "ValueError"' in result.stdout
