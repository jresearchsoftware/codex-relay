"""Preserve only proven TEST qualification through verify/replay/resume."""
import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
from types import SimpleNamespace

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'deploy'))
import config as configuration
import installed_config
from git_source_locator import expected_locator, resume_receipt
from workflow_fixture import copy_workflow_source

spec = importlib.util.spec_from_file_location('locator_backend', ROOT / 'deploy/relay-deploy.py')
backend = importlib.util.module_from_spec(spec)
spec.loader.exec_module(backend)

HEAD, CONFIG_HEAD, BLOB = 'a' * 40, 'b' * 40, 'c' * 40
SNAPSHOT_DIGEST = 'd' * 64


@pytest.fixture
def pair():
    config = {'source': {'repository': 'https://github.com/example/product.git', 'revision': HEAD},
              'consumer': {'owner': 'Owner'}, 'environment': {'localApply': {
                  'source': 'git', 'repository': 'example-org/private-config', 'configPath': 'test/relay.json'}}}
    raw = (json.dumps(config, indent=2) + '\n').encode()
    receipt = {'product_repository': 'example/product', 'product_sha': HEAD,
               'config_repository': 'example-org/private-config', 'config_path': 'test/relay.json',
               'config_sha': CONFIG_HEAD, 'config_blob_sha': BLOB,
               'config_sha256': hashlib.sha256(raw).hexdigest(),
               'source_policy': 'test-qualified-exact', 'workflow_run_id': 123, 'action': 'apply'}
    manifest = {'commit': HEAD, 'resolvedRevision': HEAD, 'installedRevision': HEAD,
                'deploymentConfigSha256': SNAPSHOT_DIGEST, 'gitConfigReceipt': copy.deepcopy(receipt)}
    return config, raw, receipt, manifest


def test_exact_test_evidence_preserves_pin_without_mutating_input_or_receipt(pair):
    config, raw, receipt, _ = pair
    before = copy.deepcopy((config, receipt))
    locator = expected_locator(config, HEAD, receipt, raw)
    assert locator == {'repository': 'example-org/private-config', 'configPath': 'test/relay.json',
                       'owner': 'Owner', 'productRepository': 'example/product', 'qualificationProductSha': HEAD}
    assert (config, receipt) == before


@pytest.mark.parametrize('receipt', [None, {}, {'source': 'owner-file'},
    {'source_policy': 'accepted-main'}, {'source_policy': 'accepted-ancestor'}])
def test_ordinary_sources_never_create_pin(pair, receipt):
    config, raw, _, _ = pair
    assert 'qualificationProductSha' not in expected_locator(config, HEAD, receipt, raw)
    config['environment']['localApply'] = {'source': 'installed'}
    assert expected_locator(config, HEAD, receipt, raw) == {}


@pytest.mark.parametrize('field,value', [
    ('product_sha', 'e' * 40), ('product_repository', 'example/other'),
    ('config_repository', 'example/other'), ('config_path', '../test/relay.json'),
    ('config_sha256', 'e' * 64), ('config_sha', 'main'), ('config_blob_sha', 'refs/pull/1/head')])
def test_wrong_receipt_binding_fails_without_disclosing_values(pair, field, value):
    config, raw, receipt, _ = pair
    receipt[field] = value
    with pytest.raises(ValueError, match='^git-source-locator-receipt-binding$'):
        expected_locator(config, HEAD, receipt, raw)


def test_changed_raw_bytes_revision_or_non_git_source_cannot_retain_pin(pair):
    config, raw, receipt, _ = pair
    for revision, content in [(HEAD, raw + b' '), ('f' * 40, raw), ('main', raw), (HEAD, None)]:
        with pytest.raises(ValueError, match='^git-source-locator-receipt-binding$'):
            expected_locator(config, revision, receipt, content)
    for source_revision in ['main', 'refs/pull/1/head', 'f' * 40]:
        config['source']['revision'] = source_revision
        with pytest.raises(ValueError, match='^git-source-locator-receipt-binding$'):
            expected_locator(config, HEAD, receipt, raw)
    config['environment']['localApply'] = {'source': 'installed'}
    with pytest.raises(ValueError, match='^git-source-locator-receipt-binding$'):
        expected_locator(config, HEAD, receipt, raw)


@pytest.mark.parametrize('placement', ['localApply', 'source', 'root'])
def test_git_input_cannot_introduce_qualification_or_receipt_policy(placement):
    config = json.loads((ROOT / 'deploy/example.json').read_text())
    config['environment']['localApply'] = {'source': 'git', 'repository': 'example-org/private-config',
                                         'configPath': 'test/relay.json'}
    target = {'localApply': config['environment']['localApply'], 'source': config['source'], 'root': config}[placement]
    target['qualificationProductSha' if placement == 'localApply' else 'source_policy'] = (
        HEAD if placement == 'localApply' else 'test-qualified-exact')
    with pytest.raises(configuration.InvalidConfig):
        configuration.loads(json.dumps(config), ROOT)


def test_resume_uses_original_pair_and_distinct_snapshot_and_git_hashes(pair):
    config, raw, receipt, manifest = pair
    assert SNAPSHOT_DIGEST != receipt['config_sha256']
    original = resume_receipt(config, HEAD, manifest, SNAPSHOT_DIGEST, raw)
    assert original == receipt and original is not receipt
    assert expected_locator(config, HEAD, original, raw)['qualificationProductSha'] == HEAD
    original['workflow_run_id'] = 999
    assert manifest['gitConfigReceipt']['workflow_run_id'] == 123


@pytest.mark.parametrize('change', ['head', 'snapshot', 'raw', 'receipt', 'policy'])
def test_resume_rejects_unbound_installed_evidence(pair, change):
    config, raw, receipt, manifest = pair
    if change == 'head':
        manifest['resolvedRevision'] = 'e' * 40
    elif change == 'snapshot':
        manifest['deploymentConfigSha256'] = 'e' * 64
    elif change == 'raw':
        raw += b' '
    elif change == 'receipt':
        manifest['gitConfigReceipt']['config_repository'] = 'example/other'
    else:
        manifest['gitConfigReceipt']['source_policy'] = 'unverified'
    with pytest.raises(ValueError, match='^git-source-locator-receipt-binding$'):
        resume_receipt(config, HEAD, manifest, SNAPSHOT_DIGEST, raw)
