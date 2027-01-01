#!/usr/bin/env python3
"""Installed refresh-only boundary in an owned disposable privileged container.

GitHub API and Git HTTPS are local TLS fixtures. Sudo authorization, Unix
identities, installed source/config protection, Git updates and locks are real.
Never invoke this fixture against a host or an existing installation.
"""
import argparse
import base64
import fcntl
import http.server
import json
import os
from pathlib import Path
import pwd
import shutil
import socket
import ssl
import subprocess
import sys
import threading
from urllib.parse import urlsplit

from jinja2 import Environment, StrictUndefined

SOURCE = Path(__file__).resolve().parents[3]
NAMESPACE = 'relay-refresh-qualification'
REPOSITORY = 'example-org/sample-project'
CALLER = 'relay-refresh-caller'
STANDARD = 'relay-refresh-standard'
TOKEN = 'synthetic-refresh-token'


def command(argv, *, expected=0, **kwargs):
    result = subprocess.run(list(map(str, argv)), capture_output=True, text=True, **kwargs)
    assert result.returncode == expected, (list(map(str, argv)), result.returncode, result.stderr)
    return result


def git(root, *args):
    owner = Path(root).stat()
    return command(['/usr/bin/git', '-C', root, '-c', 'safe.directory=' + str(root),
                    '-c', 'user.name=Refresh qualification', '-c', 'user.email=fixture@example.invalid', *args],
                   user=owner.st_uid, group=owner.st_gid, extra_groups=[],
                   env={'PATH': '/usr/bin:/bin', 'HOME': '/nonexistent',
                        'GIT_CONFIG_NOSYSTEM': '1', 'GIT_CONFIG_GLOBAL': '/dev/null'}).stdout.strip()


def write(path, content, mode=0o644):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    path.chmod(mode)


class Github(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.headers.get('Host') == 'api.github.com' and self.path == '/installation/repositories?per_page=2':
            repo = REPOSITORY if self.headers.get('Authorization') == 'Bearer ' + TOKEN else 'example-org/foreign'
            body = json.dumps({'total_count': 1, 'repositories': [{'full_name': repo}]}).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.git()

    def do_POST(self):
        self.git()

    def git(self):
        target = urlsplit(self.path)
        authorization = 'Basic ' + base64.b64encode(('x-access-token:' + TOKEN).encode()).decode()
        if (self.headers.get('Host') != 'github.com' or self.headers.get('Authorization') != authorization
                or not target.path.startswith('/' + REPOSITORY + '.git/')
                or '..' in target.path or target.path.endswith('git-receive-pack')):
            self.send_error(403)
            return
        body = self.rfile.read(int(self.headers.get('Content-Length', '0')))
        env = {'PATH': '/usr/bin:/bin', 'GIT_PROJECT_ROOT': '/srv/relay-refresh-remotes',
               'GIT_HTTP_EXPORT_ALL': '1', 'PATH_INFO': target.path,
               'QUERY_STRING': target.query, 'REQUEST_METHOD': self.command,
               'CONTENT_TYPE': self.headers.get('Content-Type', ''), 'CONTENT_LENGTH': str(len(body)),
               'REMOTE_ADDR': '127.0.0.1'}
        backend = subprocess.run(['/usr/lib/git-core/git-http-backend'], input=body,
                                 env=env, capture_output=True, check=True)
        headers, payload = backend.stdout.split(b'\r\n\r\n', 1)
        rows = [line.decode().split(':', 1) for line in headers.split(b'\r\n')]
        status = next((int(value.strip().split()[0]) for name, value in rows if name == 'Status'), 200)
        self.send_response(status)
        for name, value in rows:
            if name != 'Status': self.send_header(name, value.strip())
        self.send_header('Content-Length', str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


def run(revision):
    assert os.geteuid() == 0 and Path('/.dockerenv').exists(), 'owned disposable Docker container required'
    assert not Path('/opt/' + NAMESPACE).exists(), 'fixture namespace must be fresh'
    work = Path('/srv/relay-refresh-fixture')
    work.mkdir(mode=0o755)
    for user in [CALLER, STANDARD]:
        command(['/usr/sbin/useradd', '--system', '--user-group', '--no-create-home',
                 '--home-dir', '/srv/' + user + '-home', '--shell', '/usr/sbin/nologin', user])
    caller, standard_user = pwd.getpwnam(CALLER), pwd.getpwnam(STANDARD)
    seed = work / 'seed'
    seed.mkdir()
    git(seed, 'init', '--initial-branch=main')
    write(seed / 'content', 'initial\n')
    git(seed, 'add', 'content')
    git(seed, 'commit', '-m', 'Initial fixture')
    old = git(seed, 'rev-parse', 'HEAD')
    remote = Path('/srv/relay-refresh-remotes') / (REPOSITORY + '.git')
    remote.parent.mkdir(parents=True)
    git(work, 'clone', '--bare', str(seed), str(remote))
    standard, privileged = work / 'standard', work / 'privileged'
    for root in [standard, privileged]:
        git(work, 'clone', str(remote), str(root))
        git(root, 'remote', 'set-url', 'origin', 'https://github.com/' + REPOSITORY + '.git')
    task = work / 'separate-task'
    git(privileged, 'worktree', 'add', '-b', 'separate-task', str(task))
    write(task / 'ongoing', 'preserve task work\n')
    for path in [standard, *standard.rglob('*')]: os.chown(path, standard_user.pw_uid, standard_user.pw_gid)
    write(seed / 'content', 'new canonical main\n')
    git(seed, 'commit', '-am', 'Advance canonical fixture')
    git(seed, 'push', str(remote), 'main')
    newest = git(seed, 'rev-parse', 'HEAD')
    remote_refs = git(remote, 'show-ref')

    release = Path('/opt') / NAMESPACE / 'releases' / revision
    installed = release / 'reviewed-source'
    (installed / 'deploy').mkdir(parents=True)
    for name in ['project_root_refresh.py', 'installed_config.py', 'config.py']:
        shutil.copyfile(SOURCE / 'deploy' / name, installed / 'deploy' / name)
    (release.parent.parent / 'current').symlink_to(release)
    config_root = Path('/etc') / NAMESPACE
    config_root.mkdir(mode=0o751)
    consumer = {'version': 1, 'repository': REPOSITORY, 'owner': 'example-owner', 'baseBranch': 'main',
                'projectRootRefreshRepositories': [REPOSITORY], 'repositoryAppServerTargets': {
                    REPOSITORY: {'projectRoot': str(standard), 'privileged': {'projectRoot': str(privileged)}}}}
    consumer_path = config_root / 'consumer.json'
    write(consumer_path, json.dumps(consumer), 0o600)
    write(release / 'deployment-config.json', json.dumps({'environment': {
        'namespace': NAMESPACE, 'generalRunner': {'user': 'nobody'}}}), 0o600)
    variables = {'relay_namespace': NAMESPACE, 'relay_install_root': str(release.parent.parent),
                 'relay_config_root': str(config_root), 'relay_project_root_refresh_runner': {'user': CALLER}}
    env = Environment(undefined=StrictUndefined, keep_trailing_newline=True)
    templates = SOURCE / 'deploy/ansible/roles/relay_runner/templates'
    helper = Path('/usr/local/sbin') / (NAMESPACE + '-project-root-refresh')
    write(helper, env.from_string((templates / 'relay-project-root-refresh.j2').read_text()).render(**variables), 0o750)
    sudoers = Path('/etc/sudoers.d') / (NAMESPACE + '-project-root-refresh')
    write(sudoers, env.from_string((templates / 'relay-project-root-refresh.sudoers.j2').read_text()).render(**variables), 0o440)
    command(['/usr/sbin/visudo', '-cf', sudoers])
    command(['/usr/sbin/visudo', '-c'])

    # Only the owned fixture container receives a local test CA and loopback
    # mapping. The exact candidate's fixed HTTPS endpoints remain unchanged.
    certificate, key = work / 'fixture.crt', work / 'fixture.key'
    command(['openssl', 'req', '-x509', '-nodes', '-newkey', 'rsa:2048', '-days', '1',
             '-subj', '/CN=Relay refresh fixture', '-addext', 'subjectAltName=DNS:api.github.com,DNS:github.com',
             '-keyout', key, '-out', certificate])
    shutil.copyfile(certificate, '/usr/local/share/ca-certificates/relay-refresh-fixture.crt')
    command(['/usr/sbin/update-ca-certificates'])
    with open('/etc/hosts', 'a') as stream: stream.write('\n127.0.0.1 api.github.com github.com\n')
    server = http.server.ThreadingHTTPServer(('127.0.0.1', 443), Github)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(certificate, key)
    server.socket = context.wrap_socket(server.socket, server_side=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    calls = []
    def invoke(repository=REPOSITORY, token=TOKEN, success=True):
        args = ['/usr/sbin/runuser', '-u', CALLER, '--', '/usr/bin/sudo', '-n', str(helper), repository]
        result = subprocess.run(args, input=token + '\n', capture_output=True, text=True,
                                env={'PATH': '/usr/bin:/bin', 'LANG': 'C.UTF-8'})
        assert (result.returncode == 0) is success, (result.returncode, result.stdout, result.stderr)
        calls.append(result.returncode)
        return json.loads(result.stdout) if result.stdout else result.stderr.strip()
    try:
        assert invoke() == dict.fromkeys(['standard', 'privileged'], {'status': 'updated', 'revision': newest})
        assert invoke() == dict.fromkeys(['standard', 'privileged'], {'status': 'unchanged', 'revision': newest})
        assert 'CALLER_REPOSITORY_UNPROVEN' in invoke(token='synthetic-foreign-token', success=False)
        assert 'REFRESH_NOT_ENABLED' in invoke('example-org/unregistered', success=False)
        assert 'ARGUMENT_CONTRACT_INVALID' in invoke('../arbitrary-path', success=False)
        fd = os.open(standard / '.git', os.O_RDONLY | os.O_DIRECTORY)
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        result = invoke(success=False)
        assert result['standard']['code'] == 'PROJECT_ROOT_REFRESH_ACTIVE'
        assert result['privileged']['revision'] == newest
        os.close(fd)
        failures = []
        for scenario in ['origin', 'branch', 'dirty', 'non-fast-forward']:
            if scenario == 'origin': git(standard, 'remote', 'set-url', 'origin', 'https://github.com/example-org/foreign.git')
            elif scenario == 'branch': git(standard, 'checkout', '-b', 'wrong-branch')
            elif scenario == 'dirty': write(standard / 'local-owner-note', 'preserve\n')
            else: git(standard, 'commit', '--allow-empty', '-m', 'Local divergent fixture')
            observed = invoke(success=False)
            assert observed['standard']['status'] == 'failed' and observed['privileged']['revision'] == newest
            failures.append(observed['standard']['code'])
            if scenario == 'origin': git(standard, 'remote', 'set-url', 'origin', 'https://github.com/' + REPOSITORY + '.git')
            elif scenario == 'branch': git(standard, 'checkout', 'main')
            elif scenario == 'dirty':
                assert (standard / 'local-owner-note').read_text() == 'preserve\n'
                (standard / 'local-owner-note').unlink()
            else: git(standard, 'reset', '--hard', newest)  # Owned disposable fixture only.
        assert failures == ['PROJECT_ROOT_REMOTE_MISMATCH', 'PROJECT_ROOT_WRONG_BRANCH',
                            'PROJECT_ROOT_DIRTY', 'PROJECT_ROOT_GIT_MERGE_BASE_FAILED']
        assert invoke() == dict.fromkeys(['standard', 'privileged'], {'status': 'unchanged', 'revision': newest})
        assert git(remote, 'show-ref') == remote_refs and git(task, 'rev-parse', 'HEAD') == old
        assert (task / 'ongoing').read_text() == 'preserve task work\n'

        def denied(argv):
            result = subprocess.run(['/usr/sbin/runuser', '-u', CALLER, '--', *map(str, argv)],
                                    capture_output=True, env={'PATH': '/usr/bin:/bin'})
            assert result.returncode != 0, 'refresh identity reached a forbidden interface'
        denied(['/usr/bin/sudo', '-n', '/usr/bin/id'])
        lifecycle = Path('/usr/local/sbin') / (NAMESPACE + '-owner-lifecycle')
        write(lifecycle, '#!/bin/sh\nexit 0\n', 0o750)
        denied(['/usr/bin/sudo', '-n', lifecycle, 'apply:' + 'a' * 40 + ':' + 'b' * 40])
        credentials = config_root / 'protected-fixture-credential'
        write(credentials, 'synthetic-fixture-only\n', 0o600)
        denied(['/usr/bin/cat', credentials])
        proxy = work / 'owner-control.sock'
        listener = socket.socket(socket.AF_UNIX)
        listener.bind(str(proxy))
        proxy.chmod(0o600)
        listener.listen(1)
        denied(['/usr/bin/python3', '-c', 'import socket,sys;s=socket.socket(socket.AF_UNIX);s.connect(sys.argv[1])', proxy])
        listener.close()
        denied(['/usr/bin/python3', '-c', 'import sys;open(sys.argv[1],"w")', consumer_path])
        denied(['/usr/bin/python3', '-c', 'import sys;open(sys.argv[1],"w")', installed / 'deploy/project_root_refresh.py'])
        source_file = installed / 'deploy/project_root_refresh.py'
        source_file.chmod(0o666)
        assert 'INSTALLED_CODE_UNSAFE' in invoke(success=False)
        source_file.chmod(0o644)
        consumer['projectRootRefreshRepositories'] = []
        write(consumer_path, json.dumps(consumer), 0o600)
        assert 'REFRESH_NOT_ENABLED' in invoke(success=False)
        print(json.dumps({'status': 'ISOLATED_REFRESH_PASS', 'sourceRevision': revision,
            'callerUid': caller.pw_uid, 'standardUid': standard_user.pw_uid, 'privilegedUid': 0,
            'canonicalMain': newest, 'endpointInvocations': len(calls), 'safeRefusals': failures,
            'forbiddenInterfacesDenied': 6, 'externalGitHub': 'local TLS API and smart HTTP fixtures',
            'remoteRefsAndSeparateWorktree': 'unchanged', 'cleanup': 'dispose of the owned container'}))
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--revision', required=True)
    args = parser.parse_args()
    assert len(args.revision) == 40 and all(c in '0123456789abcdef' for c in args.revision)
    run(args.revision)
