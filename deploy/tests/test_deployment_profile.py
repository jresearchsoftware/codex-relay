"""Profiles are diagnostic; incomplete/mismatched execution is never success."""
import copy
import json
from pathlib import Path
import runpy
import subprocess
import sys

import pytest
import yaml


SCRIPT = Path(__file__).resolve().parents[2] / 'scripts/deployment-profile.py'
API = runpy.run_path(str(SCRIPT))
NODE = 'deploy/tests/test_probe.py::test_case[private-parameter]'


def report():
    return {'exit_status': 0, 'collection_issues': [], 'cases': {NODE: {'selected': True, 'phases': {
        phase: {'outcome': 'passed', 'duration_seconds': .1} for phase in ('setup', 'call', 'teardown')}}}}


@pytest.mark.parametrize('fault', ['exit', 'empty', 'collection', 'deselected', 'no-call', 'failed', 'xfail',
                                   'unattributed-skip', 'negative', 'nan'])
def test_unexecuted_or_unsuccessful_inventory_is_rejected(fault):
    value = report()
    case = value['cases'][NODE]
    if fault == 'exit': value['exit_status'] = 130
    elif fault == 'empty': value['cases'] = {}
    elif fault == 'collection': value['collection_issues'] = [{'outcome': 'skipped'}]
    elif fault == 'deselected': case['selected'] = False
    elif fault == 'no-call': del case['phases']['call']
    elif fault == 'failed': case['phases']['call']['outcome'] = 'failed'
    elif fault == 'xfail': case['phases']['call']['xfail'] = 'private'
    elif fault == 'unattributed-skip': case['phases']['call']['outcome'] = 'skipped'
    elif fault == 'negative': case['phases']['call']['duration_seconds'] = -1
    elif fault == 'nan': case['phases']['call']['duration_seconds'] = float('nan')
    with pytest.raises(ValueError): API['inventory']([value])


def test_two_reports_must_be_disjoint_and_match_the_sequential_inventory():
    left = report()
    right = report()
    right['cases'] = {NODE + '-second': right['cases'].pop(NODE)}
    combined = {**left['cases'], **right['cases']}
    API['reconcile'](combined, API['inventory']([left, right]))
    with pytest.raises(ValueError): API['inventory']([left, left])
    with pytest.raises(ValueError): API['reconcile'](combined, left['cases'])
    changed = copy.deepcopy(combined)
    changed[NODE]['phases']['call'] = {'outcome': 'skipped', 'reason': 'requires-root', 'duration_seconds': 0}
    with pytest.raises(ValueError): API['reconcile'](combined, changed)


def test_safe_summary_excludes_private_parameters_reasons_identity_and_diagnostics(tmp_path):
    value = report()
    value['identity'] = {'private': 'private-identity'}
    value['cases'][NODE]['phases']['call'].update(outcome='skipped', reason='private-secret-reason')
    path = tmp_path / 'case.json'
    path.write_text(json.dumps(value))
    result = subprocess.run([sys.executable, str(SCRIPT), str(path)], text=True, capture_output=True)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)['outcomes'] == {'skipped': 1}
    assert 'private-' not in result.stdout
    assert subprocess.run([sys.executable, str(SCRIPT), str(path), '--require-no-skips'],
                          capture_output=True).returncode != 0
    # Missing/malformed reports cannot be mistaken for an empty success.
    path.unlink()
    assert subprocess.run([sys.executable, str(SCRIPT), str(path)], capture_output=True).returncode != 0
    path.write_text('{')
    assert subprocess.run([sys.executable, str(SCRIPT), str(path)], capture_output=True).returncode != 0


def test_collection_is_an_inventory_only_and_cannot_supply_execution_proof():
    collected = report()
    collected['cases'][NODE]['phases'] = {}
    API['reconcile'](API['inventory']([collected], collection=True), API['inventory']([report()]))
    with pytest.raises(ValueError): API['inventory']([collected])


@pytest.mark.parametrize('fault', ['', 'missing-report', 'failed-report', 'missing-phase', 'command-failure'])
def test_extracted_bounded_ci_branch_profiles_only_selected_scope_and_preserves_failures(tmp_path, fault):
    """Modeled executor around the real workflow branch and profile command.

    No dependencies, sudo, GitHub or installed runtime are invoked by this
    fixture. The separate real bounded command supplies actual execution proof.
    """
    root = SCRIPT.parents[1]
    workflow = yaml.safe_load((root / '.github/workflows/relay-exact-head-validation.yml').read_text())
    command = next(step['run'] for step in workflow['jobs']['deployment']['steps'] if step.get('id') == 'tests')
    command = command.replace('${{ steps.scope.outputs.scope }}', 'documentation')
    value = report()
    if fault == 'failed-report': value['exit_status'] = 1
    if fault == 'missing-phase': del value['cases'][NODE]['phases']['call']
    fixture = tmp_path / 'fixture.py'
    fixture.write_text('import json,pathlib,sys\n'
                      + 'pathlib.Path(' + repr(str(tmp_path / 'arguments')) + ').write_text(json.dumps(sys.argv[1:]))\n'
                      + ('sys.exit(7)\n' if fault == 'command-failure' else '')
                      + ('' if fault == 'missing-report' else 'pathlib.Path(sys.argv[sys.argv.index("--case-report")+1]).write_text('
                         + repr(json.dumps(value)) + ')\n'))
    shell = '''python3() {
      if [ "$1" = -m ]; then return 0; fi
      if [ "$1" = scripts/test-deployment.py ]; then
        ACTUAL_PYTHON FIXTURE "$@"
      else
        ACTUAL_PYTHON "$@"
      fi
    }
    sudo() { return 0; }
    '''.replace('ACTUAL_PYTHON', json.dumps(sys.executable)).replace('FIXTURE', json.dumps(str(fixture)))
    import os
    result = subprocess.run(['bash', '--noprofile', '--norc', '-euo', 'pipefail', '-c', shell + command],
                            cwd=root, env={**os.environ, 'RUNNER_TEMP': str(tmp_path),
                                           'GITHUB_STEP_SUMMARY': str(tmp_path / 'summary')},
                            text=True, capture_output=True)
    assert (result.returncode == 0) == (not fault), result.stdout + result.stderr
    args = json.loads((tmp_path / 'arguments').read_text())
    assert args[args.index('--') + 1:] == [
        'deploy/tests/test_local_codex_roles.py', 'deploy/tests/test_consumer_workflows.py',
        'deploy/tests/test_validation_scope.py', 'deploy/tests/test_validation_evidence_reuse.py']
