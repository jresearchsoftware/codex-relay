#!/usr/bin/env python3
"""Disposable TEST inputs for the public installer; no live GitHub mutation.

GitHub App/API, accepted-main and private config/workflow reads, registration
effects and the Actions Runner package are modeled. Product Git fetch, real
Ansible/systemd/Unix identities, Codex, App Servers and Broker remain real.
No product maintenance, admission, recovery or verification endpoint is modeled.

Optional prepare/configure-github --github-inputs JSON selects the modeled API:
  productRepository, productMain (actual published SHA), configRepository,
  owner, configPath, activeSnapshot, snapshots.
Each snapshot supplies name, configFile, workflowFile and runId; commitSha and
runAttempt are optional. Relative files resolve beside the input JSON. A supplied
commitSha represents the operator's real synthetic private Git checkout; blob
and tree identities always derive from exact supplied bytes. Optional ownerId,
configRepositoryId and productRepositoryId default to stable positive IDs.
productAncestors explicitly lists modeled accepted product ancestors; no product
Git objects or source bytes are served. writerReadPermissions can explicitly add
actions/checks/statuses read for Native Broker qualification; defaults retain the
original e75 App permission shapes. configure-github changes only this declared
external model and prints the frozen snapshot IDs for the owner dispatch.
"""
import argparse
import base64
import datetime
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
from pathlib import Path
import re
import shutil
import ssl
import subprocess
import tarfile
import threading
import time
from urllib.parse import parse_qs, urlsplit

ROOT = Path('/qualification-external')
CONFIG = ROOT / 'config.json'
SOURCE = ROOT / 'source'
GITHUB_INPUTS = ROOT / 'github-inputs.json'
WORKFLOW = '.github/workflows/manual-main-production-deploy.yml'
WORKFLOW_TOKEN = 'synthetic-owner-workflow'
TOKENS = {}
TOKEN_LOCK = threading.Lock()
REPOSITORY = r'[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9][A-Za-z0-9_.-]{0,99}'
SHA = r'[0-9a-f]{40}'
APP_PERMISSIONS = {
    'reviewer': {'metadata': 'read', 'actions': 'read', 'checks': 'write',
                 'issues': 'write', 'pull_requests': 'write'},
    'writer': {'metadata': 'read', 'contents': 'write', 'issues': 'write',
               'pull_requests': 'write', 'workflows': 'write'},
    'pool': {'organization_self_hosted_runners': 'write'},
}


def git_object(kind, raw):
    return hashlib.sha1(kind.encode() + b' ' + str(len(raw)).encode() + b'\0' + raw).hexdigest()


def private_snapshot(files):
    """Content-bound private Git API data, independent of product source."""
    root, trees, blobs = {}, {}, {}
    for path, raw in files.items():
        assert re.fullmatch(r'[A-Za-z0-9_./-]{1,240}', path)
        parts = path.split('/')
        assert len(parts) <= 16 and all(part not in ('', '.', '..') for part in parts)
        current = root
        for part in parts[:-1]:
            current = current.setdefault(part, {})
            assert isinstance(current, dict)
        assert parts[-1] not in current
        digest = git_object('blob', raw)
        current[parts[-1]] = digest
        blobs[digest] = {'sha': digest, 'encoding': 'base64', 'size': len(raw),
                         'content': base64.b64encode(raw).decode()}

    def tree(value):
        entries, packed = [], bytearray()
        for name, child in sorted(value.items(), key=lambda row: row[0] + ('/' if isinstance(row[1], dict) else '')):
            directory = isinstance(child, dict)
            digest = tree(child) if directory else child
            mode = '040000' if directory else '100644'
            entries.append({'path': name, 'mode': mode, 'type': 'tree' if directory else 'blob', 'sha': digest})
            packed.extend(('40000' if directory else mode).encode() + b' ' + name.encode()
                          + b'\0' + bytes.fromhex(digest))
        digest = git_object('tree', bytes(packed))
        trees[digest] = {'sha': digest, 'truncated': False, 'tree': entries}
        return digest

    tree_sha = tree(root)
    commit = ('tree ' + tree_sha + '\nauthor Native TEST <fixture@example.invalid> 0 +0000\n'
              'committer Native TEST <fixture@example.invalid> 0 +0000\n\n'
              'Modeled private configuration snapshot\n').encode()
    return {'commitSha': git_object('commit', commit), 'treeSha': tree_sha, 'trees': trees, 'blobs': blobs}


def build_github_inputs(path):
    """Read only explicitly named fixture files; never discover credentials."""
    raw = path.read_bytes()
    assert 0 < len(raw) <= 262144
    value = json.loads(raw)
    required = {'productRepository', 'productMain', 'configRepository', 'owner',
                'configPath', 'activeSnapshot', 'snapshots'}
    optional = {'ownerId', 'configRepositoryId', 'productRepositoryId',
                'productAncestors', 'writerReadPermissions'}
    assert isinstance(value, dict) and required <= value.keys() <= required | optional
    for key in ['productRepository', 'configRepository']:
        assert isinstance(value[key], str) and re.fullmatch(REPOSITORY, value[key])
    assert value['productRepository'] != value['configRepository']
    assert isinstance(value['owner'], str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9-]{0,38}', value['owner'])
    assert re.fullmatch(SHA, value['productMain'])
    assert isinstance(value['configPath'], str) and value['configPath'] != WORKFLOW
    for key, default in [('ownerId', 1001), ('configRepositoryId', 2001), ('productRepositoryId', 3001)]:
        value.setdefault(key, default)
        assert type(value[key]) is int and value[key] > 0
    assert value['configRepositoryId'] != value['productRepositoryId']
    value.setdefault('productAncestors', [])
    assert isinstance(value['productAncestors'], list) and all(
        isinstance(sha, str) and re.fullmatch(SHA, sha) for sha in value['productAncestors'])
    value.setdefault('writerReadPermissions', [])
    assert isinstance(value['writerReadPermissions'], list) and set(value['writerReadPermissions']) <= {
        'actions', 'checks', 'statuses'}
    assert isinstance(value['snapshots'], list) and 1 <= len(value['snapshots']) <= 16
    snapshots, commits, runs, namespaces = {}, set(), set(), set()
    for selected in value['snapshots']:
        assert isinstance(selected, dict) and {'name', 'configFile', 'workflowFile', 'runId'} <= selected.keys() <= {
            'name', 'configFile', 'workflowFile', 'runId', 'commitSha', 'runAttempt'}
        name = selected['name']
        assert isinstance(name, str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9-]{0,63}', name) and name not in snapshots
        files = {}
        for field, destination, limit in [('configFile', value['configPath'], 65536),
                                           ('workflowFile', WORKFLOW, 1048576)]:
            file = Path(selected[field])
            if not file.is_absolute():
                file = path.parent / file
            data = file.read_bytes()
            assert 0 < len(data) <= limit
            files[destination] = data
        desired = json.loads(files[value['configPath']])
        assert WORKFLOW_TOKEN.encode() not in files[value['configPath']] and not re.search(
            rb'PRIVATE KEY|(?:github_pat_|gh[pousr]_)[A-Za-z0-9_]{20,}', files[value['configPath']])
        product = desired['source']['repository'].removeprefix('https://github.com/').removeprefix(
            'git@github.com:').removesuffix('.git')
        assert product == value['productRepository']
        local = desired['environment']['localApply']
        assert local['source'] == 'git' and local['repository'] == value['configRepository']
        assert local['configPath'] == value['configPath']
        assert desired['consumer']['owner'].casefold() == value['owner'].casefold()
        namespace = desired['environment']['namespace']
        assert namespace.startswith('relay414-')
        namespaces.add(namespace)
        snapshot = private_snapshot(files)
        snapshot['commitSha'] = selected.get('commitSha', snapshot['commitSha'])
        assert re.fullmatch(SHA, snapshot['commitSha']) and snapshot['commitSha'] not in commits
        snapshot['runId'], snapshot['runAttempt'] = selected['runId'], selected.get('runAttempt', 1)
        assert type(snapshot['runId']) is int and snapshot['runId'] > 0 and snapshot['runId'] not in runs
        assert type(snapshot['runAttempt']) is int and snapshot['runAttempt'] > 0
        commits.add(snapshot['commitSha']);runs.add(snapshot['runId'])
        snapshots[name] = snapshot
    assert len(namespaces) == 1 and value['activeSnapshot'] in snapshots
    value['snapshots'] = snapshots
    return value


def configure_github(path):
    value = build_github_inputs(path)
    temporary = GITHUB_INPUTS.with_suffix('.tmp')
    with temporary.open('w') as stream:
        os.fchmod(stream.fileno(), 0o600)
        json.dump(value, stream, sort_keys=True)
    os.replace(temporary, GITHUB_INPUTS)
    active = value['snapshots'][value['activeSnapshot']]
    print(json.dumps({'productMain': value['productMain'], 'configRepository': value['configRepository'],
        'activeSnapshot': value['activeSnapshot'], 'configSha': active['commitSha'],
        'runId': active['runId'], 'workflowToken': WORKFLOW_TOKEN,
        'snapshots': {name: {'configSha': snapshot['commitSha'], 'runId': snapshot['runId'],
                            'runAttempt': snapshot['runAttempt']} for name, snapshot in value['snapshots'].items()}},
        sort_keys=True), flush=True)


def app_models(raw, contract, github):
    repositories = sorted(set(contract['workflowRefsByRepository']) | {raw['consumer']['repository']})
    result = {}
    for role in ['writer', 'reviewer', 'pool']:
        value = (raw['environment']['generalRunner']['poolApp'] if role == 'pool'
                 else raw['consumer'][role + 'App'])
        permissions = dict(APP_PERMISSIONS[role])
        if role == 'writer':
            permissions.update({name: 'read' for name in (github or {}).get('writerReadPermissions', [])})
        app_id, installation = str(value['appId']), str(value['installationId'])
        assert app_id not in result and re.fullmatch(r'[1-9][0-9]{0,19}', app_id)
        assert re.fullmatch(r'[1-9][0-9]{0,19}', installation)
        result[app_id] = {'id': int(app_id), 'installationId': installation, 'role': role,
            'slug': value.get('slug', 'relay-qualification-pool'), 'permissions': permissions,
            'repositories': repositories, 'organization': contract['organization']}
    assert len({app['installationId'] for app in result.values()}) == 3
    return result


def authorization(header):
    """Decode only this loopback model's selector; no real JWT validation."""
    scheme, _, value = header.partition(' ')
    if scheme.lower() == 'basic':
        try:
            return base64.b64decode(value, validate=True).decode().split(':', 1)[1]
        except (ValueError, UnicodeError, IndexError):
            return None
    return value if scheme.lower() in ['bearer', 'token'] and value else None


def jwt_app(token, apps):
    try:
        encoded = token.split('.')
        assert len(encoded) == 3 and all(encoded) and len(token) <= 16384
        payload = json.loads(base64.urlsafe_b64decode(encoded[1] + '=' * (-len(encoded[1]) % 4)))
        return apps.get(str(payload['iss']))
    except (AttributeError, ValueError, UnicodeError, KeyError, TypeError, AssertionError):
        return None


def issued_token(token):
    with TOKEN_LOCK:
        value = TOKENS.get(token)
        return value if value is not None and not value['revoked'] and value['expires'] > time.time() else None


def installation(app):
    return {'id': int(app['installationId']), 'app_id': app['id'], 'app_slug': app['slug'],
        'account': {'login': app['organization'], 'type': 'Organization'},
        'permissions': app['permissions'], 'repository_selection': 'selected'}


def repo_metadata(repository, github):
    private = github is not None and repository == github['configRepository']
    identity = ((github['configRepositoryId'] if private else github['productRepositoryId'])
                if github and repository in [github['configRepository'], github['productRepository']] else
                int(hashlib.sha256(repository.encode()).hexdigest()[:10], 16) + 1)
    return {'id': identity, 'full_name': repository, 'name': repository.split('/')[1],
            'private': private, 'default_branch': 'main', 'owner': {'login': repository.split('/')[0]}}


def github_request(method, target, header, body, raw, contract, github):
    """Return one declared external response or None; unknown requests stay 404."""
    parsed = urlsplit(target)
    path, query = parsed.path, parse_qs(parsed.query, keep_blank_values=True)
    if parsed.scheme or parsed.netloc or parsed.fragment:
        return None
    apps = app_models(raw, contract, github)
    token = authorization(header)
    app, credential = jwt_app(token, apps), issued_token(token)
    if method == 'GET' and path == '/app' and app and not query:
        return 200, {'id': app['id'], 'slug': app['slug']}
    if method == 'GET' and path == '/app/installations' and app and not query:
        return 200, [installation(app)]
    if app and path == '/app/installations/' + app['installationId'] and method == 'GET' and not query:
        return 200, installation(app)
    if app and method == 'POST' and path == '/app/installations/' + app['installationId'] + '/access_tokens' and not query:
        if not isinstance(body, dict) or not {'permissions'} <= body.keys() <= {'permissions', 'repositories'}:
            return None
        permissions = body['permissions']
        levels = {'read': 1, 'write': 2}
        if not isinstance(permissions, dict) or not permissions or not all(
                access in levels and name in app['permissions']
                and levels[access] <= levels[app['permissions'][name]] for name, access in permissions.items()):
            return None
        selected = body.get('repositories')
        repositories = app['repositories']
        if selected is not None:
            if (not isinstance(selected, list) or not selected
                    or not all(isinstance(name, str) for name in selected)
                    or len(set(selected)) != len(selected)):
                return None
            repositories = [repository for repository in repositories if repository.split('/')[1] in selected]
            if len(repositories) != len(selected):
                return None
        expires = time.time() + 3600
        with TOKEN_LOCK:
            issued = 'synthetic-local-installation-' + str(app['id']) + '-' + str(len(TOKENS) + 1)
            TOKENS[issued] = {'appId': app['id'], 'role': app['role'], 'repositories': repositories,
                             'permissions': dict(permissions), 'expires': expires, 'revoked': False}
        return 201, {'token': issued,
            'expires_at': datetime.datetime.fromtimestamp(expires, datetime.timezone.utc).isoformat().replace('+00:00', 'Z'),
            'permissions': dict(permissions), 'repository_selection': 'selected'}
    if method == 'DELETE' and path == '/installation/token' and credential and not query:
        with TOKEN_LOCK:
            TOKENS[token]['revoked'] = True
        return 204, None
    if method == 'GET' and path == '/installation/repositories' and credential and (
            not query or query == {'per_page': ['2']}):
        repositories = [repo_metadata(repository, github) for repository in credential['repositories']]
        return 200, {'total_count': len(repositories), 'repositories': repositories}
    owner_token = github is not None and token == WORKFLOW_TOKEN

    def can_read(repository, content=False):
        if github and repository == github['productRepository'] and token is None:
            return True
        if owner_token:
            return repository == github['configRepository']
        return bool(credential and repository in credential['repositories']
                    and (not content or credential['permissions'].get('contents') in ['read', 'write']))

    match = re.fullmatch(r'/repos/(' + REPOSITORY + r')(/.*)?', path)
    if match:
        repository, suffix = match[1], match[2] or ''
        if method == 'GET' and suffix == '/installation' and app and repository in app['repositories'] and not query:
            return 200, installation(app)
        if method == 'GET' and not suffix and can_read(repository) and not query:
            return 200, repo_metadata(repository, github)
        if method != 'GET' or github is None or not can_read(repository, content=True):
            return None
        if repository == github['productRepository']:
            main, ancestors = github['productMain'], github['productAncestors']
            if suffix == '/git/ref/heads/main' and not query:
                return 200, {'ref': 'refs/heads/main', 'object': {'type': 'commit', 'sha': main}}
            if suffix.startswith('/git/commits/') and suffix[len('/git/commits/'):] in [main, *ancestors] and not query:
                return 200, {'sha': suffix[len('/git/commits/'):]}
            comparison = re.fullmatch(r'/compare/(' + SHA + r')\.\.\.(' + SHA + r')', suffix)
            if (comparison and comparison[1] in ancestors and comparison[2] == main
                    and query == {'per_page': ['1'], 'page': ['2']}):
                return 200, {'status': 'identical' if comparison[1] == main else 'ahead', 'base_commit': {'sha': comparison[1]},
                    'merge_base_commit': {'sha': comparison[1]}, 'behind_by': 0}
            return None
        if repository != github['configRepository']:
            return None
        snapshots = github['snapshots']
        active = snapshots[github['activeSnapshot']]
        if suffix == '/git/ref/heads/main' and not query:
            return 200, {'ref': 'refs/heads/main', 'object': {'type': 'commit', 'sha': active['commitSha']}}
        for snapshot in snapshots.values():
            if suffix == '/actions/runs/' + str(snapshot['runId']) and not query:
                repo = repo_metadata(repository, github)
                actor = {'id': github['ownerId'], 'login': github['owner']}
                return 200, {'id': snapshot['runId'], 'run_attempt': snapshot['runAttempt'],
                    'event': 'workflow_dispatch', 'path': WORKFLOW, 'head_branch': 'main',
                    'head_sha': snapshot['commitSha'], 'actor': actor, 'triggering_actor': actor,
                    'repository': repo, 'head_repository': repo}
            if suffix.startswith('/git/trees/') and not query:
                selected = suffix[len('/git/trees/'):]
                tree = snapshot['trees'].get(snapshot['treeSha'] if selected == snapshot['commitSha'] else selected)
                if tree is not None:
                    return 200, tree
            if suffix.startswith('/git/blobs/') and not query:
                blob = snapshot['blobs'].get(suffix[len('/git/blobs/'):])
                if blob is not None:
                    return 200, blob
            if suffix == '/contents/' + github['configPath'] and query == {'ref': [snapshot['commitSha']]}:
                blob = _config_blob(snapshot, github['configPath'])
                return 200, {'type': 'file', 'path': github['configPath'], **snapshot['blobs'][blob]}
    return None


def _config_blob(snapshot, path):
    tree = snapshot['trees'][snapshot['treeSha']]
    for index, part in enumerate(path.split('/')):
        entry = next(entry for entry in tree['tree'] if entry['path'] == part)
        if index == len(path.split('/')) - 1:
            return entry['sha']
        tree = snapshot['trees'][entry['sha']]


def require_container():
    assert os.geteuid() == 0 and Path('/.dockerenv').exists()
    assert Path('/run/systemd/private').is_socket()


def prepare(config, source):
    import yaml
    require_container()
    value = json.loads(config.read_bytes())
    assert value['environment']['namespace'].startswith('relay414-')
    ROOT.mkdir(mode=0o700)
    CONFIG.write_bytes(config.read_bytes());CONFIG.chmod(0o600)
    SOURCE.symlink_to(source.resolve())
    defaults = yaml.safe_load((source / 'deploy/ansible/group_vars/all.yml').read_text())
    version = defaults['relay_runner_package_version']
    public = Path('/var/cache/relay-native-qualification')
    public.mkdir(mode=0o755)
    archive = public / 'external-runner.tar.gz'
    configure = '''#!/usr/bin/python3
import hashlib,json,os,sys
from pathlib import Path
args=sys.argv[1:]
if args and args[0]=='remove':
 for name in ['.runner','.credentials','.qualification-labels.json']:Path(name).unlink(missing_ok=True)
else:
 def arg(name):return args[args.index(name)+1]
 name=arg('--name');identity=int(hashlib.sha256(name.encode()).hexdigest()[:10],16)+1
 value={'agentName':name,'agentId':identity,'gitHubUrl':arg('--url'),'poolName':arg('--runnergroup'),'workFolder':arg('--work'),'disableUpdate':False}
 for path,data in [('.runner',json.dumps(value)),('.credentials','synthetic-external-registration'),('.qualification-labels.json',json.dumps(arg('--labels').split(',')))]:
  Path(path).write_text(data);Path(path).chmod(0o600)
'''
    # Model the external listener as a native executable with the real process
    # name, so production drain can distinguish it from unknown job descendants.
    listener_source=ROOT/'listener.c'
    listener_source.write_text('#include <stdio.h>\n#include <string.h>\n#include <unistd.h>\nint main(int argc,char **argv){if(argc==2 && !strcmp(argv[1],"--version")){puts("'+version+'");return 0;}for(;;)pause();}\n')
    listener=ROOT/'Runner.Listener'
    subprocess.run(['cc','-O2','-o',str(listener),str(listener_source)],check=True)
    files = {'config.sh': configure, 'run.sh': '#!/bin/sh\nexec ./bin/Runner.Listener\n',
        'bin/Runner.Listener': listener.read_bytes(),
        'externals/node24/bin/node': '#!/bin/sh\nexec /usr/bin/node "$@"\n'}
    with tarfile.open(archive, 'w:gz') as stream:
        for name, content in files.items():
            raw = content.encode() if isinstance(content,str) else content
            info = tarfile.TarInfo(name);info.mode=0o755;info.size=len(raw)
            stream.addfile(info, io.BytesIO(raw))
    inputs = ROOT / 'external-inputs.json'
    inputs.write_text(json.dumps({'relay_runner_package_archive': str(archive),
        'relay_runner_package_sha256': hashlib.sha256(archive.read_bytes()).hexdigest()}))
    original = Path('/usr/bin/ansible-playbook')
    shutil.move(original, original.with_name('ansible-playbook.real'))
    original.write_text('#!/usr/bin/python3\nimport os,sys\nos.execv("/usr/bin/ansible-playbook.real",'
        '["/usr/bin/ansible-playbook.real",*sys.argv[1:],"--extra-vars","@/qualification-external/external-inputs.json"])\n')
    original.chmod(0o755)
    subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','2',
        '-keyout',str(ROOT/'api.key'),'-out',str(ROOT/'api.crt'),'-subj','/CN=api.github.com',
        '-addext','subjectAltName=DNS:api.github.com'],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    (ROOT/'api.key').chmod(0o600)
    shutil.copyfile(ROOT/'api.crt','/usr/local/share/ca-certificates/relay-native-qualification.crt')
    subprocess.run(['update-ca-certificates'],check=True,stdout=subprocess.DEVNULL)
    with Path('/etc/hosts').open('a') as stream:stream.write('\n127.0.0.1 api.github.com\n')
    key=Path(value['environment']['generalRunner']['poolApp']['privateKeyFile'])
    key.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    subprocess.run(['openssl','genrsa','-out',str(key),'2048'],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    key.chmod(0o600)
    (ROOT/'scope.json').write_text(json.dumps({'runnerPackage':'modeled', 'github':'loopback HTTPS only',
        'githubAppPermissions':'modeled three separate Apps; requested token permissions echoed exactly',
        'githubOwnerReads':'optional explicit accepted-main/private config/workflow API model',
        'productGitSource':'actual public Git fetch; not served by this fixture',
        'runnerArchiveSha256':hashlib.sha256(archive.read_bytes()).hexdigest(),
        'codexPackage':'unchanged official distribution', 'source':str(source)},indent=2))


def configuration():
    sys_path = str(SOURCE / 'deploy')
    import sys
    if sys_path not in sys.path:sys.path.insert(0,sys_path)
    import config, managed_pool
    raw = json.loads(CONFIG.read_bytes())
    return raw, managed_pool.pool_contract(config.loads(json.dumps(raw),SOURCE))


def runners(contract):
    result=[]
    for member in contract['members']:
        marker=Path(member['root'])/'.runner'
        if not marker.exists():continue
        value=json.loads(marker.read_text())
        labels=json.loads(marker.with_name('.qualification-labels.json').read_text())
        active=subprocess.run(['systemctl','is-active',member['service']],capture_output=True,text=True).stdout.strip()=='active'
        result.append({'id':value['agentId'],'name':value['agentName'],'status':'online' if active else 'offline',
            'busy':False,'labels':[{'name':label,'type':'custom'} for label in labels]})
    return result


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*unused):pass
    def __getattr__(self,name):
        if name.startswith('do_'):return self.dispatch
        raise AttributeError(name)
    def reply(self,value,status=200):
        raw=b'' if status==204 else json.dumps(value).encode()
        self.send_response(status);self.send_header('Content-Type','application/json')
        self.send_header('Content-Length',str(len(raw)));self.end_headers()
        if self.command!='HEAD':self.wfile.write(raw)
    def dispatch(self):
        try:
            return self.checked_dispatch()
        except (AssertionError, KeyError, ValueError, TypeError, OSError):
            return self.reply({'fixture':'unsupported external request'},404)
    def checked_dispatch(self):
        assert self.client_address[0]=='127.0.0.1'
        parsed=urlsplit(self.path)
        assert not parsed.scheme and not parsed.netloc and not parsed.fragment
        path=parsed.path
        with (ROOT/'requests.log').open('a') as stream:stream.write(self.command+' '+path+'\n')
        size=int(self.headers.get('Content-Length','0'));assert 0<=size<=262144
        body=json.loads(self.rfile.read(size)) if size else {}
        raw,contract=configuration()
        github=json.loads(GITHUB_INPUTS.read_bytes()) if GITHUB_INPUTS.exists() else None
        response=github_request(self.command,self.path,self.headers.get('Authorization',''),body,raw,contract,github)
        if response is not None:return self.reply(response[1],response[0])
        token=issued_token(authorization(self.headers.get('Authorization','')))
        if (token is None or str(token['appId'])!=contract['appId']
                or token['permissions'].get('organization_self_hosted_runners')!='write'):
            return self.reply({'fixture':'unsupported external request'},404)
        owner=contract['organization'];base='/orgs/'+owner+'/actions/'
        query=parse_qs(urlsplit(self.path).query,keep_blank_values=True)
        lists={base+'runner-groups',base+'runner-groups/1/repositories',base+'runners',base+'runner-groups/1/runners'}
        if query and not (self.command=='GET' and path in lists and query.keys()<={'per_page','page'}
                and all(len(values)==1 and values[0].isdigit() for values in query.values())
                and 1<=int(query.get('per_page',['100'])[0])<=100
                and query.get('page',['1'])==['1']):
            return self.reply({'fixture':'unsupported external request'},404)
        if self.command=='GET' and path==base+'runner-groups':
            return self.reply({'total_count':1,'runner_groups':[{'id':1,'name':contract['group']}]})
        if self.command=='GET' and path==base+'runner-groups/1':
            selected=ROOT/'selected-workflows.json'
            if selected.exists():
                # The historical driver models an independently owned ACL;
                # selecting a new installed source cannot withdraw its refs.
                workflows=json.loads(selected.read_bytes())
                assert isinstance(workflows,list) and all(isinstance(ref,str) for ref in workflows)
            else:
                workflows={ref for refs in contract['workflowRefsByRepository'].values() for ref in refs}
                # Original historical refs remain until actual legacy withdrawal;
                # the real product verifies this union against installed evidence.
                ns=raw['environment']['namespace'];current=Path('/opt')/ns/'current/deployment-config.json'
                if current.exists():
                    saved=json.loads(current.read_bytes());c=saved['consumer']
                    for key in ['routingWorkflow','recoveryWorkflow']:
                        if key in c:workflows.add(c.get('repository',contract['repository'])+'/'+c[key]+'@refs/heads/'+c['baseBranch'])
            return self.reply({'id':1,'name':contract['group'],'visibility':'selected','restricted_to_workflows':True,
                              'selected_workflows':sorted(workflows)})
        if self.command=='GET' and path==base+'runner-groups/1/repositories':
            return self.reply({'total_count':len(contract['workflowRefsByRepository']),
                'repositories':[{'full_name':name} for name in contract['workflowRefsByRepository']]})
        if self.command=='GET' and path in [base+'runners',base+'runner-groups/1/runners']:
            values=runners(contract);return self.reply({'total_count':len(values),'runners':values})
        if self.command=='POST' and path in [base+'runners/registration-token',base+'runners/remove-token']:
            return self.reply({'token':'synthetic-runner-registration'})
        match=re.fullmatch(re.escape(base)+r'runners/([0-9]+)/labels',path)
        if match and self.command=='PUT':
            for member in contract['members']:
                marker=Path(member['root'])/'.runner'
                if marker.exists() and json.loads(marker.read_text())['agentId']==int(match[1]):
                    marker.with_name('.qualification-labels.json').write_text(json.dumps(body['labels']))
                    return self.reply({'labels':[{'name':label,'type':'custom'} for label in body['labels']]})
        return self.reply({'fixture':'unsupported external request'},404)
    do_GET=dispatch
    do_POST=dispatch
    do_PUT=dispatch
    do_DELETE=dispatch
    do_PATCH=dispatch
    do_HEAD=dispatch
    do_OPTIONS=dispatch


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['prepare','serve','configure-github'])
    parser.add_argument('--config',type=Path);parser.add_argument('--source',type=Path)
    parser.add_argument('--github-inputs',type=Path)
    args=parser.parse_args();require_container()
    if args.action=='prepare':
        prepare(args.config,args.source)
        if args.github_inputs is not None:configure_github(args.github_inputs)
        return
    if args.action=='configure-github':
        assert args.github_inputs is not None
        return configure_github(args.github_inputs)
    server=ThreadingHTTPServer(('127.0.0.1',443),Handler)
    context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);context.load_cert_chain(ROOT/'api.crt',ROOT/'api.key')
    server.socket=context.wrap_socket(server.socket,server_side=True);server.serve_forever()

if __name__=='__main__':main()
