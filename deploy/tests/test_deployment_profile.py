"""Profiles are diagnostic; incomplete/mismatched execution is never success."""
import copy
import json
from pathlib import Path
import runpy
import subprocess
import sys

import pytest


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
