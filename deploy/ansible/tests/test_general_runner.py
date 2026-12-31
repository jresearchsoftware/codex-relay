"""Physical General capacity has distinct instances and no execution authority."""
from pathlib import Path
import sys
from jinja2 import Environment, StrictUndefined
import pytest
import yaml
ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'deploy'))
import config
ANSIBLE=ROOT/'deploy/ansible'

@pytest.mark.parametrize('capacity',[1,3,32])
def test_general_capacity_maps_to_distinct_actual_runner_instances(capacity):
    value=config.load(ROOT/'deploy/example.json',ROOT)
    value['consumer']['generalRunnerPool']['desiredCapacity']=capacity
    compiled=config.compile_inputs(value)
    pool=compiled['relay_general_runner_pool']
    assert pool['desiredCapacity']==capacity
    members=pool['members'][:capacity]
    for key in ('id','root','state','service','name'):
        assert len({m[key] for m in members})==capacity
    production=compiled['relay_legacy_production_runner_service_name']
    for member in members:
        assert member['service']!=production
        rendered=Environment(undefined=StrictUndefined).from_string((ANSIBLE/'roles/relay_runner/templates/relay-managed-pool.service.j2').read_text()).render(relay_general_runner_pool=pool,relay_pool_member=member)
        assert f"User={pool['runnerUser']}\n" in rendered
        assert f"ExecStart={member['root']}/run.sh\n" in rendered
        assert 'TimeoutStopSec=infinity' in rendered and 'SendSIGKILL=no' in rendered
        for retired in ('reviewer-mcp','relay-admission','relay-reviewer-readiness','PartOf='):
            assert retired not in rendered

def test_general_package_tasks_probe_native_version_as_owning_identity_without_activation():
    tasks=yaml.safe_load((ANSIBLE/'tasks/managed-pool-member.yml').read_text())
    version=next(t for t in tasks if t['name']=='Verify the physical runner native version as its own identity')
    assert version['become_user']=='{{ relay_general_runner_pool.runnerUser }}'
    assert 'relay_pool_install_plan.members[relay_pool_member.id].installPackage' in version['failed_when']
    extract=next(t for t in tasks if 'ansible.builtin.unarchive' in t)
    assert extract['become_user']=='{{ relay_general_runner_pool.runnerUser }}'
    assert extract['ansible.builtin.unarchive']['extra_opts']==['--no-overwrite-dir']
    assert not any('ansible.builtin.systemd' in t for t in tasks)
