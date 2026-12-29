"""Bounded disposable TEST evidence for the original SERIAL reader context.

Inputs are a protected Core source at /qualification-core-probes, the exact
public e75 source at /qualification-frozen-e75 and a synthetic original consumer
snapshot at /qualification-original-consumer.json. Run only inside owned TEST.
The outer child privately masks /etc, /var/lib and network access. The inner
product bridge retains canonical consumer/receipt paths and read-only original
bytes. Foreign/tampered receipts must reach and be rejected by the real frozen
parser. This does not qualify a successful SERIAL installation or settlement.
"""
import json,os,subprocess,sys,tempfile,hashlib
from pathlib import Path
sys.path.insert(0,'/qualification-core-probes/deploy')
import native_transition as t
assert os.geteuid()==0
with tempfile.TemporaryDirectory(prefix='relay414-serial-view-',dir='/run') as directory:
 root=Path(directory);etc=root/'etc';varlib=root/'varlib';ns='relay414-legacy';settings=etc/ns;settings.mkdir(parents=True)
 original=Path('/qualification-original-consumer.json').read_bytes();native=b'{"nativeReplacement":"parent remains unchanged"}\n';canonical=settings/'consumer.json';canonical.write_bytes(native);canonical.chmod(0o644)
 (settings/'serial-pool-target-consumer-v1.json').write_bytes(original);(settings/'serial-pool-target-consumer-v1.json').chmod(0o644)
 claims=varlib/ns/'writer-claims';claims.mkdir(parents=True);lock=claims/'publication-v2.lock';lock.write_bytes(b'');lock.chmod(0o600)
 archive=root/'archive/files/config';archive.mkdir(parents=True);p=archive/'consumer.json';p.write_bytes(original);p.chmod(0o600)
 record=root/'operation.json';record.write_bytes(b'{"operationId":"unchanged-original-operation"}\n');before=record.read_bytes()
 input_file=root/'inputs.json';input_file.write_text(json.dumps({'etc':str(etc),'varlib':str(varlib),'archive':str(root/'archive'),'record':str(record)}))
 script=r'''
import sys,json,subprocess,hashlib
from pathlib import Path
v=json.loads(Path(sys.argv[1]).read_text());subprocess.run(['/usr/bin/mount','--bind',v['etc'],'/etc'],check=True);subprocess.run(['/usr/bin/mount','--bind',v['varlib'],'/var/lib'],check=True)
sys.path.insert(0,'/qualification-core-probes/deploy');import native_transition as t
t.retirement_root=lambda _:Path(v['archive'])
context={'source':Path('/qualification-frozen-e75'),'install':Path('/opt/relay414-legacy'),'revision':'e75fe9a1bee20cdac82d573949ad0d89afbb4c42','config':{'environment':{}}}
canonical=Path('/etc/relay414-legacy/consumer.json');before=canonical.read_bytes();state=Path(v['record']).read_bytes();reports=[]
for name,body in [('foreign',b'{"namespace":"foreign","schemaVersion":1}\n'),('tampered',b'{"schemaVersion":"changed-seal"}\n')]:
 receipt=canonical.with_name('serial-pool-compat-v1.json');receipt.write_bytes(body);receipt.chmod(0o644)
 try:t.legacy_call(context,'status');raise AssertionError('foreign/tampered original receipt accepted')
 except ValueError as e:
  assert 'LEGACY_SETTLEMENT_UNPROVEN' in str(e),str(e)
  stderr=e.__cause__.stderr.decode();assert 'SERIAL_POOL_COMPATIBILITY' in stderr,stderr
  assert canonical.read_bytes()==before and receipt.read_bytes()==body and Path(v['record']).read_bytes()==state
  reports.append({'case':name,'actualOriginalParser':'e75 admission-cli + SERIAL adapter','refusal':'SERIAL_POOL_COMPATIBILITY','parentConfigUnchanged':True,'operationUnchanged':True})
print(json.dumps({'status':'PASS','receiptCases':reports,'scope':'canonical private view plus actual original parser refusal; no successful SERIAL installation or settlement claimed'},sort_keys=True))
'''
 result=subprocess.run(['/usr/bin/unshare','--mount','--net','--propagation','private','--','/usr/bin/python3','-I','-c',script,str(input_file)],capture_output=True,text=True,timeout=45)
 assert result.returncode==0,result.stderr
 assert canonical.read_bytes()==native and record.read_bytes()==before
 print(result.stdout.strip())
