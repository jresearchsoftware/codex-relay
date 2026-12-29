"""Authenticate the selected product/configuration pair for Native installation."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
from ansible_transport import qualify_target
from config import unique_object

REVISION = re.compile(r'[0-9a-f]{40}')
REPOSITORY = re.compile(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+')


def require(value, code):
    if not value:
        raise ValueError('RELAY_INSTALL_' + code)


def contract(value):
    """Validate the existing portable installation-capability declaration."""
    require(isinstance(value, dict) and value.get('schemaVersion') == 1
            and type(value.get('epoch')) is int and value['epoch'] > 0, 'CONTRACT_INVALID')
    capabilities = value.get('capabilities')
    require(isinstance(capabilities, list) and len(capabilities) <= 64
            and all(isinstance(item, str) and re.fullmatch('[a-z][a-z0-9-]{0,127}', item)
                    for item in capabilities)
            and len(capabilities) == len(set(capabilities)), 'CONTRACT_INVALID')
    return value

def source_repository(config):
    value = config['source']['repository'].removeprefix('https://github.com/').removeprefix(
        'git@github.com:').removesuffix('.git')
    require(REPOSITORY.fullmatch(value), 'PRODUCT_REPOSITORY_INVALID')
    return value

def _git(root, *arguments):
    result = subprocess.run(['git', '-c', 'core.hooksPath=/dev/null', '-c', 'core.fsmonitor=false',
        '-C', str(root), *arguments], text=True, capture_output=True, timeout=120)
    if result.returncode:
        try:
            require(False, 'GIT_SOURCE_UNAVAILABLE')
        except Exception as error:
            raise error from subprocess.CalledProcessError(result.returncode, 'intent-git-source',
                output=result.stdout, stderr=result.stderr)
    return result.stdout.strip()

def qualify_identity(target, key):
    """Retain the existing owner SSH key and configured host identity checks."""
    if target.get('connection', 'ssh') == 'ssh':
        require(key.is_file() and not key.is_symlink(), 'OPERATOR_KEY_INVALID')
        identity = subprocess.run(['ssh-keygen', '-lf', str(key)], capture_output=True,
                                  check=True, text=True, timeout=30).stdout.split()
        require(len(identity) > 1 and identity[1] == target.get('identityFingerprint'),
                'OPERATOR_KEY_IDENTITY_INVALID')
        known = subprocess.run(['ssh-keygen', '-F', target['host']], capture_output=True,
                               check=True, text=True, timeout=30).stdout
        fingerprints = subprocess.run(['ssh-keygen', '-lf', '-'], input=known,
                                     capture_output=True, check=True, text=True, timeout=30).stdout
        require(any(len(row.split()) > 1 and row.split()[1] == target['hostFingerprint']
                    for row in fingerprints.splitlines()), 'HOST_IDENTITY_INVALID')
    qualify_target(target, key)

def _receipt(args, config, root, identity, config_raw):
    receipt = getattr(args, 'git_intent', None)
    path = getattr(args, 'git_config_receipt', None)
    if path is not None:
        require(receipt is None and os.geteuid() == 0, 'RECEIPT_INTERFACE_INVALID')
        from installed_config import read_protected
        raw, _ = read_protected(Path(path), {0o600}, group=0)
        receipt = json.loads(raw, object_pairs_hook=unique_object)
    raw = config_raw
    raw_digest = hashlib.sha256(raw).hexdigest()
    if receipt is None:
        # Ordinary consumers may still supply their existing owner-held file.
        # The private Git rule applies when that installation selected Git mode.
        if config['environment']['localApply'].get('source') != 'git':
            return {'source': 'owner-file', 'config_sha256': raw_digest,
                    'product_repository': source_repository(config), 'product_sha': identity['revision']}
        config_root = Path(_git(args.config.parent, 'rev-parse', '--show-toplevel')).resolve()
        require(not _git(config_root, 'status', '--porcelain', '--untracked-files=all'), 'CONFIG_CHECKOUT_DIRTY')
        config_head = _git(config_root, 'rev-parse', 'HEAD^{commit}')
        require(REVISION.fullmatch(config_head), 'CONFIG_COMMIT_INVALID')
        relative = args.config.resolve().relative_to(config_root).as_posix()
        policy = config['environment']['localApply']
        require(relative == policy['configPath'], 'CONFIG_PATH_MISMATCH')
        origin = _git(config_root, 'remote', 'get-url', 'origin')
        expected = policy['repository']
        require(origin in ['https://github.com/' + expected + '.git', 'https://github.com/' + expected,
                           'git@github.com:' + expected + '.git'], 'CONFIG_ORIGIN_MISMATCH')
        remote = _git(config_root, 'ls-remote', '--exit-code', 'origin', 'refs/heads/main').split()
        require(remote == [config_head, 'refs/heads/main'], 'CONFIG_ACCEPTED_MAIN_MISMATCH')
        product_main = _git(root, 'ls-remote', '--exit-code', config['source']['repository'], 'refs/heads/main').split()
        require(product_main == [identity['revision'], 'refs/heads/main'], 'PRODUCT_ACCEPTED_MAIN_MISMATCH')
        blob = _git(config_root, 'rev-parse', config_head + ':' + relative)
        committed = subprocess.run(['git', '-c', 'core.hooksPath=/dev/null', '-c', 'core.fsmonitor=false',
            '-C', str(config_root), 'cat-file', 'blob', config_head + ':' + relative],
            capture_output=True, check=True, timeout=30).stdout
        require(committed == raw and REVISION.fullmatch(blob), 'CONFIG_COMMIT_BYTES_MISMATCH')
        receipt = {'source': 'owner-checkout', 'config_repository': expected, 'config_sha': config_head,
                   'config_blob_sha': blob, 'config_path': relative, 'config_sha256': raw_digest,
                   'product_repository': source_repository(config), 'product_sha': identity['revision'],
                   'source_policy': 'accepted-main'}
    fields = {'source', 'config_repository', 'config_repository_id', 'config_sha', 'config_blob_sha',
              'config_path', 'config_sha256', 'product_repository', 'product_repository_id',
              'product_sha', 'workflow_run_id', 'action', 'source_policy'}
    require(isinstance(receipt, dict) and set(receipt) <= fields
            and receipt.get('product_sha') == identity['revision']
            and receipt.get('product_repository') == source_repository(config)
            and receipt.get('config_sha256') == raw_digest
            and receipt.get('source_policy') in ['accepted-main', 'accepted-ancestor', 'test-qualified-exact']
            and REVISION.fullmatch(receipt.get('config_sha', ''))
            and REVISION.fullmatch(receipt.get('config_blob_sha', ''))
            and REPOSITORY.fullmatch(receipt.get('config_repository', ''))
            and isinstance(receipt.get('config_path'), str)
            and not receipt['config_path'].startswith('/')
            and all(part not in ['', '.', '..'] for part in receipt['config_path'].split('/')),
            'GIT_PAIR_BINDING_INVALID')
    policy = config['environment']['localApply']
    if policy.get('source') == 'git':
        require(receipt['config_repository'] == policy['repository']
                and receipt['config_path'] == policy['configPath'], 'GIT_POLICY_BINDING_INVALID')
    return receipt
