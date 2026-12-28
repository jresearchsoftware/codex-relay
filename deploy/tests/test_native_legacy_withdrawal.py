"""Historical service ownership is checked before any stop or withdrawal."""
from pathlib import Path
import subprocess
import sys
import pytest
sys.path.insert(0,str(Path(__file__).parents[1]))
import native_transition as transition

BASELINE='e75fe9a1bee20cdac82d573949ad0d89afbb4c42'
TEMPLATE='deploy/ansible/roles/relay_controller/templates/relay-manual-outcome.socket.j2'


@pytest.fixture
def original(tmp_path):
    import hashlib,json
    fixture=Path(__file__).parent/'fixtures/historical-e75'
    metadata=json.loads((fixture/'PROVENANCE.json').read_text())
    raw=(fixture/'relay-manual-outcome.socket.j2').read_bytes()
    assert metadata['revision']==BASELINE
    assert metadata['files']['relay-manual-outcome.socket.j2']=={'sourcePath':TEMPLATE,'sha256':hashlib.sha256(raw).hexdigest()}
    source=tmp_path/'original-source';path=source/TEMPLATE;path.parent.mkdir(parents=True);path.write_bytes(raw)
    context={'install':Path('/opt/fixture'),'source':source,'config':{'environment':{'reviewerUser':'fixture-reviewer'}}}
    rendered=raw.decode().replace('{{ relay_namespace }}','fixture').replace('{{ relay_reviewer_group }}','fixture-reviewer')
    return context,rendered


def test_genuine_historical_manual_socket_without_opt_marker_is_owned(original):
    context,rendered=original
    assert '/opt/fixture' not in rendered
    assert transition.legacy_unit_owned(context,'fixture-relay-manual-outcome.socket',rendered)


@pytest.mark.parametrize('fault',['socket','group','extra-directive','comment-only','other-unit'])
def test_foreign_manual_socket_cannot_be_adopted_for_withdrawal(original,fault):
    context,rendered=original
    unit='fixture-relay-manual-outcome.socket'
    if fault=='socket':rendered=rendered.replace('/run/fixture-manual-outcome.sock','/run/foreign.sock')
    elif fault=='group':rendered=rendered.replace('SocketGroup=fixture-reviewer','SocketGroup=foreign')
    elif fault=='extra-directive':rendered+='\nService=foreign.service\n'
    elif fault=='comment-only':rendered='# /opt/fixture\n[Socket]\nListenStream=/run/foreign.sock\n'
    else:unit='foreign-relay-manual-outcome.socket'
    assert not transition.legacy_unit_owned(context,unit,rendered)
