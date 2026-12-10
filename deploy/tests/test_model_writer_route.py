"""Bounded accepted Writer source and actual fixed-wrapper integrity proof."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import pytest
import yaml
from jinja2 import Environment, StrictUndefined

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'deploy'))
import config
import model_consumer


@pytest.fixture
def route():
    if sys.platform != 'linux' or os.geteuid() != 0:
        pytest.skip('root Linux installed Writer boundary')
    with tempfile.TemporaryDirectory(prefix='relay-writer-route-', dir='/root') as temporary:
        root = Path(temporary)
        trusted = root / 'trusted'
        trusted.mkdir()
        paths = ['consumer/consumer.mjs', 'consumer/consumer-config.mjs', 'controller/src',
                 'runtime/src', 'runtime/config', 'contracts/src', 'reviewer/src/executable-cr-v2.json',
                 'deploy/writer_lock_lease.py', 'deploy/ansible/group_vars/all.yml',
                 'deploy/ansible/roles/relay_controller/templates/relay-writer-controller.j2']
        for name in paths:
            source, destination = ROOT / name, trusted / name
            if name == 'runtime/config' and not source.exists():
                continue
            destination.parent.mkdir(parents=True, exist_ok=True)
            if source.is_dir():
                shutil.copytree(source, destination)
            else:
                shutil.copyfile(source, destination)
                destination.chmod(source.stat().st_mode & 0o777)
        def git(*args):
            result = subprocess.run(['/usr/bin/git', '-C', str(trusted), *args],
                capture_output=True, text=True, timeout=30)
            assert result.returncode == 0, result.stderr
            return result.stdout.strip()
        git('init', '-b', 'main')
        git('add', '.')
        git('-c', 'user.name=fixture', '-c', 'user.email=fixture@example.test', 'commit', '-m', 'accepted Writer fixture')
        revision = git('rev-parse', 'HEAD')
        desired = config.load(ROOT / 'deploy/example.json', ROOT)
        namespace = desired['environment']['namespace']
        release = root / 'opt' / namespace / 'releases' / revision
        installed = release / 'reviewed-source'
        shutil.copytree(trusted, installed, ignore=shutil.ignore_patterns('.git'))
        (release.parent.parent / 'current').symlink_to(release)
        values = config.compile_inputs(desired)
        defaults = yaml.safe_load((trusted / 'deploy/ansible/group_vars/all.yml').read_text())
        renderer = Environment(undefined=StrictUndefined, keep_trailing_newline=True)
        for field in ['relay_consumer_config_path', 'relay_writer_helper_release_path']:
            values[field] = renderer.from_string(defaults[field]).render(values)
        template = trusted / 'deploy/ansible/roles/relay_controller/templates/relay-writer-controller.j2'
        wrapper = root / Path(desired['consumer']['paths']['writerHelper']).relative_to('/')
        wrapper.parent.mkdir(parents=True, exist_ok=True)
        wrapper.write_text(renderer.from_string(template.read_text()).render(values))
        wrapper.chmod(0o750)
        yield dict(root=root, trusted=trusted, config=desired, revision=revision, release=release,
                   installed=installed, wrapper=wrapper)


def verify(route):
    return model_consumer.verify_installed_model_route(route['config'], route['revision'],
        route['trusted'], route['release'], root=route['root'])


def test_actual_wrapper_and_accepted_writer_bytes_are_verified_without_installed_git(route, monkeypatch):
    calls = []
    run = subprocess.run
    def observe(argv, **kwargs):
        calls.append(argv)
        assert argv[0] == '/usr/bin/git'
        assert argv[argv.index('-C') + 1] == str(route['trusted'])
        return run(argv, **kwargs)
    monkeypatch.setattr(subprocess, 'run', observe)
    assert verify(route)
    assert len(calls) == 3


@pytest.mark.parametrize('name', ['consumer/consumer-config.mjs', 'controller/src/privileged-writer-entrypoint.mjs',
    'controller/src/publication-broker.mjs', 'controller/src/admission-control.mjs', 'runtime/src/codex-profile.mjs',
    'contracts/src/github-authority-v4.json', 'deploy/writer_lock_lease.py'])
def test_relevant_installed_source_drift_refuses_before_execution(route, name):
    path = route['installed'] / name
    path.write_bytes(path.read_bytes() + b'\n/* changed */\n')
    with pytest.raises(ValueError, match='MODEL_WRITER_INSTALLED_SOURCE_DRIFT'):
        verify(route)


@pytest.mark.parametrize('alteration', ['consumer', 'lock', 'helper', 'mode', 'symlink'])
def test_actual_fixed_wrapper_binding_and_mode_are_required(route, alteration):
    wrapper = route['wrapper']
    if alteration == 'consumer':
        wrapper.write_text(wrapper.read_text().replace('consumer.json', 'different-consumer.json'))
    elif alteration == 'lock':
        wrapper.write_text(wrapper.read_text().replace('publication-v2.lock', 'different.lock'))
    elif alteration == 'helper':
        wrapper.write_text(wrapper.read_text().replace('privileged-writer-entrypoint.mjs', 'different-helper.mjs'))
    elif alteration == 'mode':
        wrapper.chmod(0o755)
    else:
        saved = wrapper.with_name('saved-wrapper')
        wrapper.rename(saved); wrapper.symlink_to(saved)
    with pytest.raises(ValueError):
        verify(route)


def test_unrelated_site_package_and_credentials_are_outside_selected_proof(route):
    for name in ['deploy/ansible/site.yml', 'reviewer/target/release/reviewer-mcp', 'credentials/private.pem']:
        path = route['installed'] / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('unrelated changed bytes')
        path.chmod(0)
    assert verify(route)


def test_installed_git_metadata_cannot_supply_trusted_source(route):
    with pytest.raises(ValueError, match='MODEL_WRITER_TRUSTED_SOURCE_REQUIRED'):
        model_consumer.verify_installed_model_route(route['config'], route['revision'],
            route['installed'], route['release'], root=route['root'])
