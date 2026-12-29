#!/usr/bin/env python3
"""Check candidate paths/modes, JSON, Markdown links and every introduced blob.

Only paths, object identities and line numbers are reported for marker findings.
Frozen historical links are resolved against their independently accepted Git
snapshot only when the explicit manifest binds the unchanged source bytes/mode.
"""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import posixpath
import re
import stat
import subprocess
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = Path('scripts/historical-links.json')
CANDIDATE_EXTRA_MARKERS = re.compile(rb'(?:AKIA[0-9A-Z]{16}|sk-(?:proj-)?[A-Za-z0-9_-]{40,})')
SPEC = importlib.util.spec_from_file_location('secret_scan', Path(__file__).with_name('secret-scan.py'))
SCANNER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(SCANNER)


def git(root, *arguments):
    return subprocess.check_output(['git', *arguments], cwd=root, stderr=subprocess.DEVNULL)


def anchors(text):
    result = set(re.findall(r'(?i)<a\s+id=["\']([^"\']+)["\']\s*>', text))
    counts = {}
    for title in re.findall(r'^#{1,6}\s+(.+?)\s*#*$', text, re.M):
        name = re.sub(r'[^\w\- ]', '', title.lower()).replace(' ', '-')
        count = counts.get(name, 0)
        counts[name] = count + 1
        result.add(f'{name}-{count}' if count else name)
    return result


def historical_link(root, relative, data, mode, url, manifest):
    """An exact historical source may reference its exact original target."""
    binding = manifest.get('sources', {}).get(relative)
    baseline = manifest.get('baseline', '')
    if (binding != {'sha256': hashlib.sha256(data).hexdigest(), 'mode': mode}
            or not re.fullmatch('[0-9a-f]{40}', baseline)):
        return False
    try:
        original = git(root, 'show', baseline + ':' + relative)
        entry = git(root, 'ls-tree', '-z', baseline, '--', relative).split(b' ', 1)[0].decode()
        if original != data or entry != mode:
            return False
        target = posixpath.normpath(posixpath.join(posixpath.dirname(relative), unquote(url.path))) if url.path else relative
        if target.startswith(('/', '../')) or target == '..':
            return False
        kind = git(root, 'cat-file', '-t', baseline + ':' + target).strip()
        if kind not in [b'blob', b'tree']:
            return False
        if url.fragment:
            if kind != b'blob':
                return False
            # Preserve the accepted checker semantics for GitHub code-line
            # fragments; only Markdown heading fragments are locally parsed.
            if not target.endswith('.md'):
                return True
            return unquote(url.fragment) in anchors(git(root, 'show', baseline + ':' + target).decode('utf-8'))
        return True
    except (subprocess.CalledProcessError, UnicodeError, IndexError):
        return False


def marked(data):
    return bool(SCANNER.MARKER.search(data) or CANDIDATE_EXTRA_MARKERS.search(data))


def introduced(root, base):
    """Include blobs added and removed again before the final head."""
    if not base:
        try:
            base = git(root, 'merge-base', 'HEAD', 'origin/main').decode().strip()
        except subprocess.CalledProcessError:
            try:
                base = git(root, 'rev-parse', 'HEAD^').decode().strip()
            except subprocess.CalledProcessError:
                base = git(root, 'rev-parse', 'HEAD').decode().strip()
    if not re.fullmatch('[0-9a-f]{40}', base):
        raise ValueError('candidate base must be an exact full Git revision')
    git(root, 'cat-file', '-e', base + '^{commit}')
    revisions = git(root, 'rev-list', base + '..HEAD').decode().splitlines()
    objects = git(root, 'rev-list', '--objects', '--no-object-names', base + '..HEAD').decode().splitlines()
    blobs, failures = set(), []
    for oid in objects:
        if git(root, 'cat-file', '-t', oid).strip() == b'blob':
            blobs.add(oid)
    for revision in revisions:
        for entry in git(root, 'ls-tree', '-rz', revision).split(b'\0'):
            if not entry:
                continue
            metadata, path = entry.split(b'\t', 1)
            if metadata.split(b' ', 1)[0] not in [b'100644', b'100755']:
                failures.append(os.fsdecode(path) + ': unsupported introduced Git mode')
    return blobs, failures


def check(root=ROOT, *, base=None, manifest=None):
    root = Path(root).resolve()
    if manifest is None:
        manifest = json.loads((root / MANIFEST).read_text())
        if manifest.get('baseline') != 'c7460990234cd046b95fe33218a1c0fcc4d83c17':
            raise ValueError('historical links must retain the independently accepted baseline')
    failures, links, frozen_links = [], 0, 0
    indexed = []
    for row in git(root, 'ls-files', '--stage', '-z').split(b'\0'):
        if row:
            metadata, raw_path = row.split(b'\t', 1)
            mode, oid, stage = metadata.decode().split()
            indexed.append((os.fsdecode(raw_path), mode, oid, stage))
    blobs, introduced_failures = introduced(root, base)
    failures.extend(introduced_failures)
    for relative, mode, oid, stage in indexed:
        blobs.add(oid)
        if stage != '0' or mode not in ['100644', '100755']:
            failures.append(relative + ': unmerged or unsupported candidate Git mode')
            continue
        path = root / relative
        try:
            info = path.lstat()
            if not stat.S_ISREG(info.st_mode) or any(parent.is_symlink() for parent in path.parents if parent != root):
                failures.append(relative + ': non-regular or aliased candidate file')
                continue
            data = path.read_bytes()
        except OSError:
            failures.append(relative + ': missing candidate file; stage intended deletions before scanning')
            continue
        if marked(data):
            failures.append(relative + ': credential marker')
        try:
            text = data.decode('utf-8')
        except UnicodeDecodeError:
            if path.suffix in ['.md', '.json']:
                failures.append(relative + ': invalid text encoding')
            continue
        if path.suffix == '.json':
            try:
                json.loads(text)
            except ValueError:
                failures.append(relative + ': invalid JSON')
        if path.suffix != '.md':
            continue
        prose = re.sub(r'^```[^\n]*\n.*?^```\s*$', lambda match: '\n' * match[0].count('\n'), text, flags=re.M | re.S)
        for match in re.finditer(r'\[[^\]\n]*\]\(([^)\s]+)\)', prose):
            url = urlsplit(match.group(1).strip('<>'))
            if url.scheme or url.netloc:
                continue
            links += 1
            target = (path.parent / unquote(url.path)).resolve() if url.path else path.resolve()
            valid = target.is_relative_to(root) and target.exists()
            if valid and url.fragment and target.suffix == '.md':
                valid = unquote(url.fragment) in anchors(target.read_text(encoding='utf-8'))
            if not valid:
                if historical_link(root, relative, data, mode, url, manifest):
                    frozen_links += 1
                else:
                    failures.append(relative + ': broken local link at line ' + str(prose[:match.start()].count('\n') + 1))
    for oid in sorted(blobs):
        if marked(git(root, 'cat-file', 'blob', oid)):
            failures.append('blob ' + oid + ': introduced or indexed credential marker')
    return {'candidate': 'FAIL' if failures else 'PASS', 'trackedFiles': len(indexed),
            'localLinks': links, 'frozenHistoricalLinks': frozen_links, 'scannedBlobs': len(blobs),
            'scope': 'candidate/index/introduced blobs and modes, JSON, local links, bounded credential markers',
            'failures': sorted(set(failures))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', default=os.environ.get('BASE_SHA'), help='exact accepted comparison commit')
    args = parser.parse_args()
    try:
        report = check(base=args.base)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(json.dumps({'candidate': 'FAIL', 'error': type(error).__name__}))
        return 1
    print(json.dumps(report, sort_keys=True))
    return report['candidate'] != 'PASS'


if __name__ == '__main__':
    raise SystemExit(main())
