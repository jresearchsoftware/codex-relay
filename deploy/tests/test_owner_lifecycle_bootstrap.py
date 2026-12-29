"""Exercise the separate fixed-helper bootstrap in an isolated Linux root tree."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from unittest.mock import patch

import pytest
from ansible.parsing.dataloader import DataLoader
from ansible.template import Templar

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import owner_lifecycle_bootstrap as bootstrap


REPO = Path(__file__).resolve().parents[2]
HEAD, OLD = 'a' * 40, 'b' * 40


def test_render_preserves_regular_route_and_selects_bootstrap_for_git_lifecycle():
    normal = bootstrap.render(REPO, Path('/opt/example')).decode()
    recovered = bootstrap.render(REPO, Path('/opt/example'), '/var/lib/example/controllers/' + HEAD).decode()
    assert '--installed-source' not in normal
    assert 'if [[ "$1" == git-result-v1:* || "$1" == git-available-v1:* || "$1" == recover:* ]]' in recovered
    assert '--installed-source "$PRODUCT_ROOT"' in recovered
    assert 'root = release /' in recovered
    for content in [normal, recovered]:
        assert subprocess.run(['/bin/bash', '-n'], input=content, text=True).returncode == 0


@pytest.mark.parametrize('recovery_root', ['', '/var/lib/example/controllers/' + HEAD])
def test_recognized_helpers_are_exact_ansible_or_bootstrap_projections(recovery_root):
    values = {'relay_install_root': '/opt/example', 'relay_owner_lifecycle_recovery_root': recovery_root}
    actual = Templar(loader=DataLoader(), variables=values).template(
        (REPO / bootstrap.TEMPLATE).read_text(), preserve_trailing_newlines=True).encode()
    candidates = bootstrap.recognized_renders(REPO, Path('/opt/example'), recovery_root)
    assert actual in candidates
    assert bootstrap.render(REPO, Path('/opt/example'), recovery_root) in candidates
    assert actual + b'\n' not in candidates
    assert actual.replace(b'cd /\n', b'cd /tmp\n') not in candidates


@pytest.fixture
def protected_root():
    if os.geteuid() != 0:
        pytest.skip('native root protected-filesystem proof')
    with tempfile.TemporaryDirectory(prefix='relay-owner-bootstrap-', dir='/run') as directory:
        yield Path(directory)


@pytest.mark.parametrize('normal_helper_refreshed,ancestor_result', [(False, 0), (True, 0), ('prior', 0), ('prior', 1)])
@pytest.mark.parametrize('installed_renderer', ['bootstrap', 'ansible'])
def test_bootstrap_only_refreshes_transport_and_rejects_drift(
        protected_root, normal_helper_refreshed, ancestor_result, installed_renderer):
    root = protected_root
    install = root / 'opt/fixture'
    installed_source = install / 'releases' / OLD / 'reviewed-source'
    installed_source.mkdir(parents=True)
    (root / 'var/lib/fixture').mkdir(parents=True)
    helper = root / 'usr/local/sbin/fixture-owner-lifecycle'
    helper.parent.mkdir(parents=True)
    (install / 'current').symlink_to(installed_source.parent)
    template = installed_source / bootstrap.TEMPLATE
    template.parent.mkdir(parents=True)
    # The actual retained release cannot understand the new recover grammar.
    template.write_bytes((REPO / 'deploy/tests/fixtures/historical-5cac/relay-owner-lifecycle.j2').read_bytes())
    original_template = template.read_bytes()
    names = ['owner_lifecycle.py', 'lifecycle.py', 'lifecycle_process.py', 'timing.py', 'config.py', 'installed_config.py',
             'deployment_lock.py', 'git_intent.py', 'repository_source.py']
    for name in names:
        shutil.copyfile(REPO / 'deploy' / name, installed_source / 'deploy' / name)
    prior_revision = 'c' * 40
    prior_root = root / 'var/lib/fixture/owner-lifecycle-controllers' / prior_revision
    helper_source = REPO if normal_helper_refreshed else installed_source
    recovery_root = str(prior_root) if normal_helper_refreshed == 'prior' else ''
    if installed_renderer == 'ansible':
        helper.write_text(Templar(loader=DataLoader(), variables={
            'relay_install_root': str(install), 'relay_owner_lifecycle_recovery_root': recovery_root,
        }).template((helper_source / bootstrap.TEMPLATE).read_text(), preserve_trailing_newlines=True))
    else:
        helper.write_bytes(bootstrap.render(helper_source, install, recovery_root))
    helper.chmod(0o750)
    config = {'source': {'repository': 'https://github.com/example/product'}, 'consumer': {'owner': 'owner'},
              'environment': {'localApply': {'source': 'git', 'repository': 'example/config', 'configPath': 'prod.json'}}}
    binding = {'productRepository': 'example/product', 'repository': 'example/config',
               'configPath': 'prod.json', 'owner': 'owner'}
    values = {'relay_install_root': str(install), 'relay_owner_lifecycle_helper_path': str(helper)}
    anchors, fetches = [], []

    def anchor(*args):
        anchors.append(args)
        return install, binding, {}

    def fetch(directory, repository, revision):
        fetches.append((repository, revision))
        (directory / 'deploy').mkdir(parents=True)
        for name in ['owner_lifecycle.py', 'lifecycle.py', 'lifecycle_process.py', 'timing.py', 'config.py', 'installed_config.py',
                     'deployment_lock.py', 'git_intent.py', 'repository_source.py', 'installation-contract.json']:
            shutil.copyfile(REPO / 'deploy' / name, directory / 'deploy' / name)
        (directory / 'deploy/owner_lifecycle.py').write_text(
            'import json,sys\nprint("BOOTSTRAP_SELECTED="+json.dumps(sys.argv[1:]))\n')
        target = directory / bootstrap.TEMPLATE
        target.parent.mkdir(parents=True)
        target.write_bytes(original_template if revision == OLD else (REPO / bootstrap.TEMPLATE).read_bytes())
        return directory

    before = (install / 'current').readlink()
    with patch.object(bootstrap, 'compile_inputs', return_value=values), \
         patch.object(bootstrap.owner, 'git_anchor', side_effect=anchor), \
         patch.object(bootstrap.owner, 'public_main', return_value=HEAD), \
         patch.object(bootstrap.owner, 'acquire_source', side_effect=fetch):
        template.write_text('{{ 1 / 0 }}\n')
        template.chmod(0o664)
        if normal_helper_refreshed == 'prior':
            initial = helper.read_bytes()
            with patch.object(bootstrap.owner, 'git', return_value='false'), \
                 patch.object(bootstrap.subprocess, 'run', return_value=subprocess.CompletedProcess([], ancestor_result)):
                if ancestor_result:
                    with pytest.raises(ValueError, match='previous-controller-not-accepted-ancestor'):
                        bootstrap.bootstrap(config, HEAD, filesystem_root=root)
                    assert helper.read_bytes() == initial
                    return
                assert bootstrap.bootstrap(config, HEAD, filesystem_root=root) == HEAD
        else:
            assert bootstrap.bootstrap(config, HEAD, filesystem_root=root) == HEAD
        final = helper.read_bytes()
        assert (install / 'current').readlink() == before
        controller = root / 'var/lib/fixture/owner-lifecycle-controllers' / HEAD
        assert final == bootstrap.render(controller, install, controller)
        for action in ['apply', 'recover']:
            request = 'git-result-v1:' + action + ':' + OLD + ':' + HEAD + ':31:2'
            selected = subprocess.run([str(helper), request], text=True, capture_output=True, timeout=15)
            assert selected.returncode == 0, selected.stderr
            assert json.loads(selected.stdout.removeprefix('BOOTSTRAP_SELECTED=')) == [
                request, '--installed-source', str(installed_source)]
        # Retired lifecycle verbs cannot select either executed source.
        normal = subprocess.run([str(helper), 'git:stop:' + OLD + ':' + HEAD + ':31'],
                                text=True, capture_output=True, timeout=15)
        assert 'BOOTSTRAP_SELECTED=' not in normal.stdout
        assert 'RELAY_OWNER_LIFECYCLE_BLOCKED=' in normal.stderr
        assert bootstrap.bootstrap(config, HEAD, filesystem_root=root) == HEAD
        assert helper.read_bytes() == final
        # An interrupted full Apply may refresh its helper before current moves.
        # Re-running the supported bootstrap reuses the already sealed source.
        helper.write_bytes(bootstrap.render(REPO, install))
        helper.chmod(0o750)
        assert bootstrap.bootstrap(config, HEAD, filesystem_root=root) == HEAD
        assert helper.read_bytes() == final and (install / 'current').readlink() == before
        expected_fetches = [('example/product', HEAD), ('example/product', OLD)]
        assert fetches == (expected_fetches + [('example/product', prior_revision)] + expected_fetches * 2
                           if normal_helper_refreshed == 'prior' else expected_fetches * 3)
        (controller / 'deploy/owner_lifecycle.py').write_text('# modified\n')
        with pytest.raises(ValueError, match='bootstrap-controller-drift'):
            bootstrap.bootstrap(config, HEAD, filesystem_root=root)
        assert helper.read_bytes() == final
        with patch.object(bootstrap.owner, 'public_main', return_value=OLD):
            with pytest.raises(ValueError, match='bootstrap-accepted-main-required'):
                bootstrap.bootstrap(config, HEAD, filesystem_root=root)
        helper.unlink()
        helper.symlink_to(root / 'foreign')
        with pytest.raises(OSError):
            bootstrap.bootstrap(config, HEAD, filesystem_root=root)
