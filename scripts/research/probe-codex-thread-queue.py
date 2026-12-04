#!/usr/bin/env python3
"""Exercise native cross-thread queue delivery with a synthetic loopback model.

Runs the given Codex binary in an isolated home and uses App Server stdio.
The probe touches only two disposable threads and a loopback HTTP listener.
It runs outside required checks and sends no GitHub or hosted model requests.
"""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import queue
import subprocess
import tempfile
import threading
import time

TOOL = 'send_chat_message'
DELIVERY = 'delivery-315-probe'
PAYLOAD = 'Synthetic cross-chat delivery marker.'
TIMEOUT = 30


class NativeRefusal(RuntimeError):
    def __init__(self, method, error):
        self.code = error['code']
        self.detail = error['message']
        super().__init__(f'{method} ({self.code}): {self.detail}')


class FixtureModel(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_POST(self):
        assert self.path == '/v1/responses'
        assert self.headers.get('Authorization') is None
        request = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        requests = self.server.model_requests
        requests.append(request)
        index = len(requests)
        if index == 2:
            assert any(item.get('name') == TOOL for item in request['tools'])
            item = dict(type='function_call', id='fc-probe', call_id='send-probe',
                        name=TOOL, arguments=json.dumps({'message': PAYLOAD}))
        else:
            item = dict(type='message', id=f'msg-{index}', role='assistant',
                        content=[dict(type='output_text', text=f'fixture result {index}')])
        response = dict(id=f'resp-{index}')
        events = [dict(type='response.created', response=response),
                  dict(type='response.output_item.done', item=item),
                  dict(type='response.completed', response=response)]
        body = ''.join(f'event: {event["type"]}\ndata: {json.dumps(event)}\n\n' for event in events).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'text/event-stream')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def text(value):
    return [dict(type='text', text=value, text_elements=[])]


class RPC:
    def __init__(self, binary, cwd, env, stderr):
        self.proc = subprocess.Popen([str(binary), 'app-server'], cwd=cwd, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=stderr, text=True)
        self.events = queue.Queue()
        self.saved = []
        self.discarded = set()
        self.id = 0

        def read():
            for line in self.proc.stdout:
                value = json.loads(line)
                self.events.put(value)
            self.events.put(None)

        threading.Thread(target=read, daemon=True).start()
        try:
            self.call('initialize', dict(clientInfo=dict(name='relay-queue-probe', title='Relay queue probe',
                      version='1.0'), capabilities=dict(experimentalApi=True)))
            self.send(dict(method='initialized'))
        except Exception:
            self.close()
            raise

    def send(self, value):
        self.proc.stdin.write(json.dumps(value) + '\n')
        self.proc.stdin.flush()

    def request(self, method, params):
        self.id += 1
        self.send(dict(id=self.id, method=method, params=params))
        return self.id

    def submit_without_reply(self, method, params):
        self.discarded.add(self.request(method, params))

    def wait(self, pred):
        deadline = time.monotonic() + TIMEOUT
        for index, value in enumerate(self.saved):
            if pred(value):
                return self.saved.pop(index)
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError('Timed out waiting for App Server')
            value = self.events.get(timeout=remaining)
            if value is None:
                raise RuntimeError('App Server exited')
            if 'method' not in value and value.get('id') in self.discarded:
                continue
            if 'method' in value and 'id' in value and value['method'] != 'item/tool/call':
                raise RuntimeError(f'Unexpected server request: {value["method"]}')
            if pred(value):
                return value
            self.saved.append(value)

    def call(self, method, params):
        request_id = self.request(method, params)
        reply = self.wait(lambda v: v.get('id') == request_id and 'method' not in v)
        if 'error' in reply:
            raise NativeRefusal(method, reply['error'])
        return reply['result']

    def event(self, method, thread):
        return self.wait(lambda v: v.get('method') == method and
                         v['params'].get('threadId') == thread)

    def complete(self, thread):
        turn = self.event('turn/completed', thread)['params']['turn']
        assert turn['status'] == 'completed', turn
        return turn['id']

    def close(self):
        self.proc.stdin.close()
        try:
            self.proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.proc.terminate()
            self.proc.wait(timeout=5)
        self.proc.stdout.close()


def probe_loaded(rpc, project, requests):
    target = rpc.call('thread/start', project)['thread']['id']
    rpc.call('turn/start', dict(threadId=target, input=text('Establish the receiver conversation.')))
    first = rpc.complete(target)
    assert rpc.call('thread/read', dict(threadId=target))['thread']['status']['type'] == 'idle'
    print(f'receiver idle after completed turn: {target} / {first}', flush=True)
    spec = dict(type='function', name=TOOL, description='Send to the bound probe receiver.',
                inputSchema=dict(type='object', properties={'message': {'type': 'string'}},
                                 required=['message'], additionalProperties=False))
    sender = rpc.call('thread/start', dict(project, dynamicTools=[spec]))['thread']['id']
    assert sender != target
    rpc.call('turn/start', dict(threadId=sender, input=text('Send the probe message.')))
    event = rpc.event('item/tool/call', sender)
    assert event['params']['tool'] == TOOL and event['params']['arguments'] == {'message': PAYLOAD}
    rpc.submit_without_reply('thread/queue/add',
                             dict(threadId=target, input=text(PAYLOAD), clientUserMessageId=DELIVERY))
    receiver_item = rpc.wait(lambda v: v.get('method') == 'item/started' and
        v['params'].get('threadId') == target and v['params']['item'].get('clientId') == DELIVERY)
    item = receiver_item['params']['item']
    assert item['type'] == 'userMessage' and item['content'][0]['text'] == PAYLOAD
    receiver_turn = rpc.complete(target)
    assert receiver_turn != first
    assert PAYLOAD in json.dumps(requests[2]['input'])
    assert rpc.call('thread/queue/list', dict(threadId=target))['data'] == []
    rpc.send(dict(id=event['id'], result=dict(success=True, contentItems=[
        dict(type='inputText', text='Receiver turn observed.')])))
    sender_turn = rpc.complete(sender)
    print(f'queued and delivered with discarded add reply: {sender} / {sender_turn} -> {target} / {receiver_turn}', flush=True)
    assert len(requests) == 4
    return target, first, receiver_turn


def probe_recovery(rpc, target, first, receiver_turn, requests):
    assert rpc.call('thread/read', dict(threadId=target))['thread']['status']['type'] == 'notLoaded'
    turns = rpc.call('thread/turns/list', dict(threadId=target))['data']
    assert {turn['id'] for turn in turns} == {first, receiver_turn}, turns
    items = rpc.call('thread/items/list', dict(threadId=target, turnId=receiver_turn))['data']
    deliveries = [row['item'] for row in items if row['item'].get('clientId') == DELIVERY]
    assert len(deliveries) == 1 and deliveries[0]['content'][0]['text'] == PAYLOAD, items
    assert any(row['item']['type'] == 'agentMessage' and row['item']['text'] == 'fixture result 3'
               for row in items), items
    assert len(requests) == 4
    print('replacement client read exact persisted delivery without starting a turn', flush=True)
    cold = 'delivery-315-cold'
    cold_payload = 'Synthetic queued marker for unloaded recipient.'
    rpc.call('thread/queue/add', dict(threadId=target, input=text(cold_payload), clientUserMessageId=cold))
    queued = rpc.call('thread/queue/list', dict(threadId=target))['data']
    assert [entry['clientUserMessageId'] for entry in queued] == [cold], queued
    assert rpc.call('thread/read', dict(threadId=target))['thread']['status']['type'] == 'notLoaded'
    assert len(requests) == 4
    try:
        rpc.call('thread/resume', dict(threadId=target, excludeTurns=True))
    except NativeRefusal as error:
        if error.code != -32603 or 'error building bubblewrap command' not in error.detail:
            raise
        queued = rpc.call('thread/queue/list', dict(threadId=target))['data']
        assert [entry['clientUserMessageId'] for entry in queued] == [cold], queued
        assert len(requests) == 4
        print('cold-resume boundary: Bubblewrap failed before model access; queue item retained', flush=True)
        return
    cold_turn = rpc.complete(target)
    items = rpc.call('thread/items/list', dict(threadId=target, turnId=cold_turn))['data']
    assert any(row['item'].get('clientId') == cold for row in items), items
    assert cold_payload in json.dumps(requests[4]['input'])
    assert len(requests) == 5
    print(f'unloaded recipient retained the queued message and dispatched it after resume: {cold_turn}', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('binary', type=Path, help='path to the pinned Codex binary')
    binary = parser.parse_args().binary.resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix='relay-queue-') as scratch:
        root = Path(scratch)
        cwd, home, tmp = [root / name for name in ('project', 'home', 'tmp')]
        for path in (cwd, home, tmp):
            path.mkdir()
        env = {'PATH': '/usr/bin:/bin', 'HOME': str(home), 'CODEX_HOME': str(home), 'TMPDIR': str(tmp)}
        version = subprocess.check_output([str(binary), '--version'], env=env, text=True).strip()
        print(version, flush=True)
        with ThreadingHTTPServer(('127.0.0.1', 0), FixtureModel) as server:
            server.model_requests = []
            (home / 'config.toml').write_text(f'''model_provider="fixture"
[features]
enable_request_compression=false
[model_providers.fixture]
name="Fixture"
wire_api="responses"
base_url="http://127.0.0.1:{server.server_port}/v1"
requires_openai_auth=false
supports_websockets=false
''')
            thread = threading.Thread(target=server.serve_forever)
            thread.start()
            try:
                # The first experiment needs no shell, filesystem tool or AGENTS.md.
                project = dict(cwd=str(cwd), approvalPolicy='never', sandbox='read-only',
                               environments=[], model='gpt-5.2', modelProvider='fixture')
                with (root / 'server.stderr').open('w+') as stderr:
                    rpc = RPC(binary, cwd, env, stderr)
                    try:
                        identity = probe_loaded(rpc, project, server.model_requests)
                    finally:
                        rpc.close()
                    rpc = RPC(binary, cwd, env, stderr)
                    try:
                        probe_recovery(rpc, *identity, server.model_requests)
                    finally:
                        rpc.close()
            finally:
                server.shutdown()
                thread.join()


if __name__ == '__main__':
    main()
