"""Signed APT acquisition failure preserves the original Native operation."""
import os
from pathlib import Path
import shutil
import sys
import pytest
sys.path.insert(0,str(Path(__file__).parents[1]))
import apt_preflight
import native_operation as operation

pytestmark=pytest.mark.skipif(sys.platform!='linux' or os.geteuid()!=0 or not all(shutil.which(x) for x in ['apt-get','gpg','dpkg-deb']),reason='Linux/root signed APT fixture required')


def test_signed_metadata_failure_and_repair_preserve_original_operation(tmp_path):
    from apt_fixture import signed_repository
    with __import__('contextlib').closing(signed_repository(tmp_path)) as fixture:
        name,index,original,runner=next(fixture)
        with __import__('tempfile').TemporaryDirectory(prefix='native-apt-operation-',dir='/run') as directory:
            record=Path(directory)/'operation.json'
            before=operation.begin(record,'a'*40,'b'*40,{'fixture.service':{'active':True,'enabled':True}},config_digest='c'*64,previous_config='{"original":true}')
            index.write_bytes(original+b'interrupted mirror publication')
            with pytest.raises(ValueError,match='INTEGRITY_OR_ACQUISITION_UNPROVEN') as failure:
                apt_preflight.verify([name],runner=runner,parent=tmp_path)
            assert failure.value.__cause__.returncode!=0
            assert any('unexpected size' in text or 'Hash Sum mismatch' in text for text in runner.diagnostics)
            assert operation.read(record)==before
            index.write_bytes(original)
            assert apt_preflight.verify([name],runner=runner,parent=tmp_path)['status']=='PASS'
            assert operation.begin(record,'a'*40,'ignored',{},config_digest='c'*64,recover=before['operationId'])==before
