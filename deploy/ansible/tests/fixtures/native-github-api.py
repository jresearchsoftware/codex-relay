"""Loopback-only GitHub fixture for real broker/Git/gh qualification in TEST."""
import base64
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import ssl
import sys
import threading
from urllib.parse import urlsplit

root = Path(sys.argv[1])
apps = json.loads((root / 'apps.json').read_text())
tokens = {}
mutex = threading.Lock()
events = []


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def reply(self, body, status=200, kind='application/json'):
        data = json.dumps(body).encode() if kind == 'application/json' else body
        self.send_response(status)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(data)))
        if status == 401:
            self.send_header('WWW-Authenticate', 'Basic realm="Native TEST"')
        self.end_headers()
        self.wfile.write(data)

    def record(self, **event):
        with mutex:
            events.append(event)
            (root / 'events.json').write_text(json.dumps(events))

    def do_POST(self):
        try:
            installation = self.path.split('/')[3]
            app = apps[installation]
            jwt = self.headers['Authorization'].split()[1].split('.')[1]
            assert json.loads(base64.urlsafe_b64decode(jwt + '=' * (-len(jwt) % 4)))['iss'] == app['appId']
            body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            assert body['repositories'] == ['shared']
            with mutex:
                token = 'synthetic-command-' + str(len(tokens) + 1)
                tokens[token] = app
            self.record(kind='issue', **app)
            self.reply({'token': token, 'expires_at': (datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat(),
                        'permissions': body['permissions']}, 201)
        except Exception:
            self.reply({'message': 'Invalid synthetic issuance'}, 403)

    def do_DELETE(self):
        token = self.headers.get('Authorization', '').split()[-1]
        if token not in tokens:
            return self.reply({}, 401)
        self.record(kind='retire', **tokens[token])
        self.send_response(204)
        self.end_headers()

    def do_GET(self):
        authorization = self.headers.get('Authorization', '')
        try:
            token = base64.b64decode(authorization[6:]).decode().split(':', 1)[1] if authorization.startswith('Basic ') else authorization.split()[-1]
            actor = tokens[token]
        except Exception:
            return self.reply({}, 401)
        path = urlsplit(self.path).path
        if path == '/installation/repositories':
            return self.reply({'total_count': 1, 'repositories': [{'full_name': 'example/shared'}]})
        if path == '/repos/example/shared':
            self.record(kind='gh', **actor)
            return self.reply({'full_name': 'example/shared', 'fixtureActor': actor['instance'] + '/' + actor['identity']})
        if path == '/example/shared.git/info/refs':
            self.record(kind='git', **actor)
            return self.reply(b'a' * 40 + b'\trefs/heads/main\n', kind='text/plain')
        if path == '/example/shared.git/HEAD':
            return self.reply(b'ref: refs/heads/main\n', kind='text/plain')
        self.reply({}, 404)


server = ThreadingHTTPServer(('127.0.0.1', 443), Handler)
context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
context.load_cert_chain(root / 'server.crt', root / 'server.key')
server.socket = context.wrap_socket(server.socket, server_side=True)
server.serve_forever()
