"""Use candidate templates with separate source, consumer and output paths."""

from pathlib import Path
import json
import shutil


def copy_workflow_source(source):
    shutil.copytree(Path(__file__).resolve().parents[1] / 'workflows', source / 'deploy/workflows')
    return source


def git_terminal(*, action='apply', product='a' * 40, config='c' * 40,
                 repository='example/private', run=123, attempt=2):
    value = json.loads((Path(__file__).parent / 'fixtures/owner-lifecycle-result-v1.json').read_text())
    value.update(action=action, product_sha=product, installed_product_sha=product,
                 config_sha=config, installed_config_sha=config, config_repository=repository,
                 workflow_run_id=run, workflow_run_attempt=attempt)
    return 'RELAY_OWNER_LIFECYCLE_RESULT=' + json.dumps(value, sort_keys=True, separators=(',', ':'))
