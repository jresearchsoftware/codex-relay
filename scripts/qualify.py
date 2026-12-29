#!/usr/bin/env python3
"""Credential-free Native consumer portability qualification; no model or host effects."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def source_digest():
    paths = sorted([*ROOT.glob('consumer/*.mjs'), *ROOT.glob('consumer/fixtures/*.json'),
                    *ROOT.glob('deploy/native-github/*.mjs'), ROOT / 'deploy/app-server-connection.mjs'])
    digest = hashlib.sha256()
    for path in paths:
        digest.update(path.relative_to(ROOT).as_posix().encode() + b'\0' + path.read_bytes() + b'\0')
    return digest.hexdigest()


def main():
    before = source_digest()
    reports = []
    with tempfile.TemporaryDirectory(prefix='relay-native-consumers-') as directory:
        for name in ['example', 'canary', 'inventory']:
            fixture = Path(directory) / (name + '.json')
            fixture.write_bytes((ROOT / 'consumer/fixtures' / (name + '.json')).read_bytes())
            fixture.chmod(0o600)
            code = '''import assert from 'node:assert/strict';
import {loadConsumer,validateConsumer,selectRepositoryConsumer} from './consumer/consumer-config.mjs';
const config=loadConsumer(process.argv[1]);
assert.notEqual(config.writerApp.appId,config.reviewerApp.appId);
assert.notEqual(config.writerApp.installationId,config.reviewerApp.installationId);
assert.notEqual(config.writerApp.expectedActor,config.reviewerApp.expectedActor);
assert.equal(selectRepositoryConsumer(config,config.repository).repository,config.repository);
const {repository,...rest}=config;
const plural=validateConsumer({...rest,repositories:[repository,'synthetic-org/second-project']});
assert.equal(selectRepositoryConsumer(plural,'synthetic-org/second-project').repository,'synthetic-org/second-project');
assert.throws(()=>selectRepositoryConsumer(plural,'foreign/project'),{code:'CONSUMER_CONFIG_INVALID'});
assert.throws(()=>validateConsumer({...config,reviewerApp:config.writerApp}),{code:'CONSUMER_CONFIG_INVALID'});
console.log(JSON.stringify({repository:config.repository,separateApps:true,pluralSelection:true}));'''
            result = subprocess.run(['node', '--input-type=module', '-e', code, str(fixture)], cwd=ROOT,
                                    capture_output=True, text=True, timeout=30, check=True)
            reports.append(json.loads(result.stdout))
    if source_digest() != before:
        raise RuntimeError('Qualification candidate changed')
    print(json.dumps({'qualification': 'THREE_NATIVE_CONSUMER_PASS', 'sourceSha256': before,
                      'consumers': reports, 'modelCalls': 0,
                      'scope': 'actual Native consumer loader/validator, separate Apps, explicit repository selection; no installed runtime, credentials, publication or model calls'}))


if __name__ == '__main__':
    main()
