"""Current installed paths omit dedicated resources; old inputs stay readable."""
import copy
import json
from pathlib import Path
import sys

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'deploy'))
import config
import native_inventory
import native_transition
import native_repair
import native_maintenance
from test_native_repair_service_intent import contour
from test_native_operation import record


def inputs():
    return config.load(ROOT / 'deploy/example.json', ROOT)


def test_new_configuration_and_service_selection_need_only_general_capacity():
    value = inputs()
    assert 'runner' not in value['environment']
    values = config.compile_inputs(value)
    assert not {'relay_production_runner_name', 'relay_runner_name'} & values.keys()
    names = native_transition.services(value, {})
    assert names == sorted(member['service'] for member in values['relay_general_runner_pool']['members'])
    legacy = copy.deepcopy(value)
    legacy['environment']['runner'] = {'name': 'old-production', 'user': 'old-production',
        'group': 'old-production', 'scope': 'organization', 'labels': ['old-production']}
    config.validate(legacy, ROOT)
    assert native_transition.services(legacy, {}) == names
    # Administrative correction is not implicit topology/identity migration.
    assert native_repair.boundary(legacy) != native_repair.boundary(value)


def test_current_activation_never_restarts_a_former_active_dedicated_listener(monkeypatch):
    value = inputs()
    monkeypatch.setattr(native_transition.operation, 'read', lambda _: {
        'target_head': 'a' * 40, 'previousActive': {'relay-runner.service': {'active': True, 'enabled': True}}})
    monkeypatch.setattr(native_transition.maintenance, 'command',
                        lambda *_a, **_k: pytest.fail('Dedicated listener is outside current activation'))
    result = native_transition.activate({'config': value, 'revision': 'a' * 40, 'nativeServices': {}})
    assert result == {'status': 'NATIVE_SERVICES_ACTIVATED', 'revision': 'a' * 40}


def test_current_service_readback_has_no_dedicated_registration_requirement(record, monkeypatch):
    context, retained, states = contour(record, monkeypatch, standard=False, legacy_managed=False)
    assert native_maintenance.verify_preserved_services(context, retained) == {
        'production': 'not-managed', 'serviceIntent': 'verified'}


def test_empty_manifest_cannot_erase_an_original_legacy_service_obligation(record, monkeypatch):
    context, retained, _ = contour(record, monkeypatch, production=True)
    context['manifest']['nativeServices'] = {}
    with pytest.raises(ValueError, match='RETIRED_PRODUCTION_INTENT_REQUIRES_ORIGINAL_ROUTE'):
        native_maintenance.verify_preserved_services(context, retained)


@pytest.mark.parametrize('shape,expected', [
    ('absent', 'absent'), ('active', 'retained-active'),
    ('inactive', 'retained-inactive'), ('partial', 'partially-retired'),
])
def test_retirement_inventory_distinguishes_absent_active_inactive_and_partial(tmp_path, shape, expected):
    namespace, unit = 'example', 'example-runner.service'
    observed = {'LoadState': 'not-found', 'ActiveState': 'inactive', 'MainPID': '0', 'ControlPID': '0'}
    if shape != 'absent':
        helper = tmp_path / 'opt/example/relay-production-local-apply'
        helper.parent.mkdir(parents=True)
        helper.write_text('retained exact original helper')
        if shape != 'partial':
            path = tmp_path / 'etc/systemd/system' / unit
            path.parent.mkdir(parents=True)
            path.write_text('retained exact original unit')
            observed.update(LoadState='loaded', ActiveState='active' if shape == 'active' else 'inactive')
    before = {str(path): path.read_bytes() for path in tmp_path.rglob('*') if path.is_file()}
    result = native_inventory.legacy_production_status(namespace, unit, root=tmp_path, observed=observed)
    assert result['state'] == expected and result['managed'] is False
    assert before == {str(path): path.read_bytes() for path in tmp_path.rglob('*') if path.is_file()}
