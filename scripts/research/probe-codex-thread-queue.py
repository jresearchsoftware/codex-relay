#!/usr/bin/env python3
"""Exercise Relay's native Coordinator wake with a synthetic loopback model.

Runs the given Codex binary in an isolated home on a private Unix socket.
The probe touches only disposable threads and a loopback HTTP listener.
It runs outside required checks and sends no GitHub or hosted model requests.
"""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import queue
import subprocess
import tempfile
import threading
import time

TIMEOUT = 30
REPO = Path(__file__).resolve().parents[2]
NODE_ENV = {'PATH': os.environ.get('PATH', os.defpath)}

RPC_DRIVER = '''
import { createInterface } from 'node:readline';
import { connectAppServer } from './controller/src/app-server-connection.mjs';

const output = value => console.log(JSON.stringify(value));
const connection = await connectAppServer(process.argv[1], {
  onNotification(method, params) { output({ method, params }); },
  ownsRequest() { return false; }
});
const lines = createInterface({ input: process.stdin });
lines.on('line', async line => {
  const { id, method, params } = JSON.parse(line);
  try { output({ id, result: await connection.request(method, params) }); }
  catch (error) { output({ id, error: { code: error.protocolCode, message: error.message } }); }
});
lines.on('close', () => connection.close());
'''

WAKE_DRIVER = '''
import { writeFileSync } from 'node:fs';
import { deliverCoordinatorWake } from './controller/src/app-server-coordinator.mjs';
import { connectAppServer } from './controller/src/app-server-connection.mjs';

const { reservation, loseReply, ...input } = JSON.parse(process.argv[1]);
let reservations = 0;
if (reservation) {
  input.reserve = ({ messageId }) => {
    reservations++;
    try { writeFileSync(reservation + '-' + messageId, '', { flag: 'wx' }); }
    catch (error) {
      if (error.code === 'EEXIST') return false;
      throw error;
    }
    return true;
  };
}
let sends = 0;
input.connect = async (...args) => {
  const connection = await connectAppServer(...args);
  return { ...connection, async request(method, params) {
    if (method !== 'thread/queue/add') return connection.request(method, params);
    sends++;
    const reply = await connection.request(method, params);
    if (!loseReply) return reply;
    connection.close();
    throw new Error('Discarded the native enqueue acknowledgement in the fixture');
  } };
};
try {
  console.log(JSON.stringify({ ...await deliverCoordinatorWake(input), sends, reservations }));
} catch (error) {
  console.log(JSON.stringify({ error: error.code ?? error.message, sends, reservations }));
}
'''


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
    def __init__(self, stderr, socket):
        self.proc = subprocess.Popen(['node', '--input-type=module', '-e', RPC_DRIVER, str(socket.resolve(strict=True))],
                                     cwd=REPO, env=NODE_ENV, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=stderr, text=True)
        self.events = queue.Queue()
        self.saved = []
        self.id = 0

        def read():
            for line in self.proc.stdout:
                value = json.loads(line)
                self.events.put(value)
            self.events.put(None)

        threading.Thread(target=read, daemon=True).start()

    def send(self, value):
        self.proc.stdin.write(json.dumps(value) + '\n')
        self.proc.stdin.flush()

    def request(self, method, params):
        self.id += 1
        self.send(dict(id=self.id, method=method, params=params))
        return self.id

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
            if pred(value):
                return value
            self.saved.append(value)

    def call(self, method, params):
        request_id = self.request(method, params)
        reply = self.wait(lambda v: v.get('id') == request_id and 'method' not in v)
        if 'error' in reply:
            raise RuntimeError(f'{method}: {reply["error"]}')
        return reply['result']

    def event(self, method, thread):
        return self.wait(lambda v: v.get('method') == method and
                         v['params'].get('threadId') == thread)

    def complete(self, thread):
        turn = self.event('turn/completed', thread)['params']['turn']
        assert turn['status'] == 'completed', turn
        return turn['id']

    def completed_turn_after(self, thread, prior_turns):
        deadline = time.monotonic() + TIMEOUT
        while time.monotonic() < deadline:
            turns = self.call('thread/turns/list', dict(threadId=thread))['data']
            completed = [turn['id'] for turn in turns if turn['id'] not in prior_turns and turn['status'] == 'completed']
            if completed:
                assert len(completed) == 1, turns
                return completed[0]
            time.sleep(0.05)
        raise TimeoutError('No completed turn for the resumed fixture receiver')

    def close(self):
        self.proc.stdin.close()
        try:
            self.proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.proc.terminate()
            self.proc.wait(timeout=5)
        self.proc.stdout.close()


def wake(socket, project, target, event, *, reserve=True, lose_reply=False):
    params = dict(socketPath=str(socket.resolve(strict=True)), projectRoot=str(project), threadId=target, event=event,
                  reservation=str(socket.parent / 'intent') if reserve else None, loseReply=lose_reply)
    result = subprocess.check_output(['node', '--input-type=module', '-e', WAKE_DRIVER, json.dumps(params)],
                                     cwd=REPO, env=NODE_ENV, text=True, timeout=TIMEOUT)
    return json.loads(result)


def notice(kind, run=123, **kwargs):
    return dict(repository='example-org/test', task=315, runId=run, kind=kind, **kwargs)


def assert_delivery(rpc, socket, cwd, target, event, result, turn):
    replay = wake(socket, cwd, target, event, reserve=False)
    assert replay == dict(threadId=target, messageId=result['messageId'],
                          status='consumed', turnId=turn, sends=0, reservations=0), replay
    items = rpc.call('thread/items/list', dict(threadId=target, turnId=turn))['data']
    delivered = [row['item'] for row in items if row['item'].get('clientId') == result['messageId']]
    assert len(delivered) == 1, items
    assert event['kind'] in delivered[0]['content'][0]['text'], items
    assert any(row['item']['type'] == 'agentMessage' and row['item']['text'].startswith('fixture result ')
               for row in items), items


def wake_loaded(rpc, socket, cwd, target, event, lose_reply=False):
    assert rpc.call('thread/read', dict(threadId=target))['thread']['status']['type'] == 'idle'
    result = wake(socket, cwd, target, event, lose_reply=lose_reply)
    assert result.get('sends') == result.get('reservations') == 1 and 'error' not in result, result
    turn = rpc.complete(target)
    assert_delivery(rpc, socket, cwd, target, event, result, turn)
    return turn, result


def probe_loaded(rpc, project, requests, socket):
    target = rpc.call('thread/start', project)['thread']['id']
    rpc.call('turn/start', dict(threadId=target, input=text('Establish the receiver conversation.')))
    first = rpc.complete(target)
    assert rpc.call('thread/read', dict(threadId=target))['thread']['status']['type'] == 'idle'
    print(f'receiver idle after completed turn: {target} / {first}', flush=True)
    sender = rpc.call('thread/start', project)['thread']['id']
    assert sender != target
    sender_turn = rpc.call('turn/start', dict(threadId=sender, input=text('Report the fixture activity.')))['turn']['id']
    assert rpc.complete(sender) == sender_turn
    activity = notice('developer-activity', attemptId='run-123',
                      developerThreadId=sender, developerTurnId=sender_turn)
    cwd = Path(project['cwd'])
    wrong = wake(socket, cwd / 'other-project', target, activity)
    assert wrong == {'error': 'COORDINATOR_WAKE_DESTINATION_UNVERIFIED', 'sends': 0, 'reservations': 0}, wrong
    print('wrong project refused before reservation or enqueue', flush=True)
    receiver_turn, submitted = wake_loaded(rpc, socket, cwd, target, activity, lose_reply=True)
    assert receiver_turn != first
    assert sender in json.dumps(requests[2]['input'])
    assert rpc.call('thread/queue/list', dict(threadId=target))['data'] == []
    print(f'queued and delivered with discarded add reply: {sender} / {sender_turn} -> {target} / {receiver_turn}', flush=True)
    assert len(requests) == 3
    replay = wake(socket, cwd, target, activity)
    assert replay == dict(threadId=target, messageId=submitted['messageId'],
                          status='consumed', turnId=receiver_turn, sends=0, reservations=0), replay
    stop = notice('pre-start-stop', 124)
    stopped_turn, _ = wake_loaded(rpc, socket, cwd, target, stop)
    assert 'routing run 124' in json.dumps(requests[3]['input'])
    manual = notice('manual-handoff', 125, attemptId='run-125', target='issue', number=315, commentId=1250)
    manual_turn, _ = wake_loaded(rpc, socket, cwd, target, manual)
    assert 'issue #315 comment 1250' in json.dumps(requests[4]['input'])
    print(f'independent pre-start and manual handoff wakes: {stopped_turn} / {manual_turn}', flush=True)
    assert len(requests) == 5
    return target, {first, receiver_turn, stopped_turn, manual_turn}, receiver_turn, activity, submitted


def probe_recovery(rpc, target, prior_turns, receiver_turn, activity, submitted, requests, socket, project):
    cwd = Path(project['cwd'])
    assert rpc.call('thread/read', dict(threadId=target))['thread']['status']['type'] == 'notLoaded'
    turns = rpc.call('thread/turns/list', dict(threadId=target))['data']
    assert {turn['id'] for turn in turns} == prior_turns, turns
    assert_delivery(rpc, socket, cwd, target, activity, submitted, receiver_turn)
    assert len(requests) == 5
    print('replacement client read exact persisted delivery without starting a turn', flush=True)

    cold = notice('pre-start-stop', 126, attemptId='run-126')
    result = wake(socket, cwd, target, cold)
    assert result.get('sends') == result.get('reservations') == 1 and 'error' not in result, result
    cold_pending = result.get('resume') == 'unconfirmed'
    if cold_pending:
        queued = rpc.call('thread/queue/list', dict(threadId=target))['data']
        assert [entry['clientUserMessageId'] for entry in queued] == [result['messageId']], queued
        assert len(requests) == 5
        print('cold recipient retained the queue item; native resume was unconfirmed', flush=True)
    else:
        completed = rpc.completed_turn_after(target, prior_turns)
        assert_delivery(rpc, socket, cwd, target, cold, result, completed)
        assert 'attempt run-126' in json.dumps(requests[5]['input'])
        print(f'unloaded recipient dispatched after native resume: {completed}', flush=True)

    # A replacement is an independent conversation. The fixture selects it
    # explicitly; the original attempt and published-result reference persist.
    before_replacement = len(requests)
    replacement = rpc.call('thread/start', project)['thread']['id']
    assert replacement != target
    rpc.call('turn/start', dict(threadId=replacement, input=text('Act as Coordinator and follow fixture Task #315.')))
    rpc.complete(replacement)
    outcome = notice('writer-outcome', attemptId='run-123', target='pull_request', number=31, commentId=1230)
    result_turn, result = wake_loaded(rpc, socket, cwd, replacement, outcome)
    assert 'pull_request #31 comment 1230' in json.dumps(requests[-1]['input'])
    previous = wake(socket, cwd, target, outcome, reserve=False)
    assert previous['status'] == 'unobserved' and previous['sends'] == 0, previous
    assert previous['messageId'] != result['messageId'], previous
    assert len(requests) == before_replacement + 2
    print(f'Writer result wake reached replacement chat only: {replacement} / {result_turn}', flush=True)
    if cold_pending:
        raise RuntimeError('Native cold resume was unconfirmed after the exact queue item persisted')


def start_server(binary, cwd, env, stderr, socket):
    proc = subprocess.Popen([str(binary), 'app-server', '--listen', f'unix://{socket}'],
                            cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=stderr)
    deadline = time.monotonic() + TIMEOUT
    while not socket.is_socket():
        if proc.poll() is not None or time.monotonic() >= deadline:
            stop_server(proc)
            stderr.seek(0)
            raise RuntimeError(f'Native App Server did not bind the fixture socket: {stderr.read()}')
        time.sleep(0.02)
    return proc


def stop_server(proc):
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=5)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('binary', type=Path, help='path to the pinned Codex binary')
    parser.add_argument('--scratch-dir', type=Path, help='short writable directory for the Unix socket')
    args = parser.parse_args()
    binary = args.binary.resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix='q-', dir=args.scratch_dir) as scratch:
        root = Path(scratch).resolve()
        socket = root / 'rpc'
        if len(os.fsencode(socket)) >= 108:
            parser.error('Unix socket path is too long; pass a shorter --scratch-dir')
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
                    proc = start_server(binary, cwd, env, stderr, socket)
                    try:
                        rpc = RPC(stderr, socket)
                        try:
                            identity = probe_loaded(rpc, project, server.model_requests, socket)
                        finally:
                            rpc.close()
                    finally:
                        stop_server(proc)
                    socket.unlink(missing_ok=True)
                    proc = start_server(binary, cwd, env, stderr, socket)
                    try:
                        rpc = RPC(stderr, socket)
                        try:
                            probe_recovery(rpc, *identity, server.model_requests, socket, project)
                        finally:
                            rpc.close()
                    finally:
                        stop_server(proc)
            finally:
                server.shutdown()
                thread.join()


if __name__ == '__main__':
    main()
