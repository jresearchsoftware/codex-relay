"""Fixed owner-local CLI smoke; no Task, result transport or routing API."""
import json
import os
from pathlib import Path
import pwd
import signal
import stat
import subprocess
import sys
import tempfile

if __name__ == '__main__':
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from native_operation import require
from native_maintenance import installed, verify

MARKER = 'relay-native-cli-smoke-complete'
PROMPT = ('Owner-authorized CLI smoke. Do not use tools, access services or modify files. '
          'Return exactly ' + MARKER + '. Subagents: Off. Do not delegate.\n')


def parse_events(output):
    require(len(output) <= 1024 * 1024, 'CLI_SMOKE_OUTPUT_OVERSIZED')
    events = [json.loads(line) for line in output.splitlines() if line]
    require(all(isinstance(event, dict) for event in events), 'CLI_SMOKE_RESULT_UNPROVEN')
    completed = sum(event.get('type') == 'turn.completed' for event in events)
    failed = any(event.get('type') in ['error', 'turn.failed'] for event in events)
    messages = [event.get('item', {}).get('text') for event in events if event.get('type') == 'item.completed'
                and event.get('item', {}).get('type') == 'agent_message']
    require(completed == 1 and not failed and messages == [MARKER], 'CLI_SMOKE_RESULT_UNPROVEN')
    return MARKER


def run(context, *, execute=subprocess.run):
    config, root = context['config'], context['install']
    verify(context)
    user = pwd.getpwnam(config['consumer']['runtimeUser'])
    require(user.pw_uid > 0, 'SMOKE_IDENTITY_INVALID')
    binary = root / 'codex-runtime/bin/codex'
    env = {'PATH': '/usr/bin:/bin', 'LANG': 'C', 'LC_ALL': 'C',
           'HOME': '/var/lib/' + root.name + '/codex-home',
           'CODEX_HOME': '/var/lib/' + root.name + '/codex-home', 'CODEX_NON_INTERACTIVE': '1'}
    args = sys.argv[1:]
    require(args in [['--check-runtime'], ['--owner-smoke']], 'SMOKE_ARGUMENT_INVALID')
    if args == ['--check-runtime']:
        result = execute([str(binary), '--version'], env=env, user=user.pw_uid, group=user.pw_gid,
                         extra_groups=[], capture_output=True, timeout=15)
        require(result.returncode == 0 and result.stdout.strip() == b'codex-cli 0.180.0', 'SMOKE_RUNTIME_UNPROVEN')
        return {'status': 'CLI_RUNTIME_VERIFIED', 'version': '0.180.0'}
    token_file = Path('/etc') / root.name / 'codex-credentials/access-token'
    descriptor = os.open(token_file, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, 'rb') as stream:
        info = os.fstat(stream.fileno())
        require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_uid == user.pw_uid
                and stat.S_IMODE(info.st_mode) == 0o600 and 0 < info.st_size <= 16384, 'SMOKE_CREDENTIAL_UNPROVEN')
        token = stream.read(16385).decode().strip()
        require(token and len(token) <= 16384, 'SMOKE_CREDENTIAL_UNPROVEN')
    env['CODEX_ACCESS_TOKEN'] = token
    model = 'gpt-6.1-sol'
    with tempfile.TemporaryDirectory(prefix='owner-smoke-', dir='/var/lib/' + root.name) as directory:
        os.chown(directory, user.pw_uid, user.pw_gid)
        os.chmod(directory, 0o700)
        process = subprocess.Popen([str(binary), 'exec', '--json', '--sandbox', 'danger-full-access', '--skip-git-repo-check',
            '--model', model, '-c', 'approval_policy="never"', '--cd', directory, '-'],
            env=env, user=user.pw_uid, group=user.pw_gid, extra_groups=[], start_new_session=True,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            output, errors = process.communicate(PROMPT.encode(), timeout=120)
        except BaseException:
            try:
                os.killpg(process.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                process.communicate(timeout=10)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                process.communicate()
            raise
        require(process.returncode == 0 and len(output) <= 1024 * 1024 and len(errors) <= 1024 * 1024,
                'CLI_SMOKE_FAILED')
        parse_events(output)
        return {'status': 'CLI_SMOKE_PASS', 'version': '0.180.0', 'model': model, 'execution': 'native-cli'}


if __name__ == '__main__':
    try:
        require(os.geteuid() == 0, 'ROOT_REQUIRED')
        print(json.dumps(run(installed(Path(__file__).resolve().parents[1]))))
    except Exception:
        print('CLI_SMOKE_UNPROVEN', file=sys.stderr)
        raise SystemExit(1)
