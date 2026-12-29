#!/usr/bin/env python3
"""One-off #424 hosted experiment; removed after evidence is recorded."""
import json
from pathlib import Path
import runpy
import shutil
import signal
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
API = runpy.run_path(str(ROOT / 'scripts/run-deployment-ci.py'))
PROFILE = API['PROFILE']
BASE = '8e6bf0ccf439dc15c8e23c2693812f3615807244'
def interrupt(*_):
    raise KeyboardInterrupt
signal.signal(signal.SIGTERM, interrupt)
output = Path(sys.argv[1]).resolve()
output.mkdir(parents=True, exist_ok=True)
with tempfile.TemporaryDirectory(prefix='relay-baseline-') as scratch:
    baseline = Path(scratch) / 'source'
    subprocess.run(['git', 'worktree', 'add', '--detach', str(baseline), BASE], check=True)
    try:
        # Reporting-only overlay: same entrypoint/phase and fixture instrumentation
        # for both sources; all baseline production and test inputs stay accepted.
        shutil.copyfile(ROOT / 'scripts/test-deployment.py', baseline / 'scripts/test-deployment.py')
        API['execute'].__globals__['ROOT'] = baseline
        before, a = API['execute'](output / 'baseline', 'sequential')
    finally:
        subprocess.run(['git', 'worktree', 'remove', '--force', str(baseline)], check=True)
API['execute'].__globals__['ROOT'] = ROOT
sequential, b = API['execute'](output / 'sequential', 'sequential')
parallel, c = API['execute'](output / 'parallel', 'parallel')
PROFILE['reconcile'](PROFILE['inventory'](sequential), PROFILE['inventory'](parallel))
old, new = PROFILE['inventory'](before), PROFILE['inventory'](sequential)
assert not set(old) - set(new), 'baseline cases removed'
PROFILE['reconcile'](old, {node: new[node] for node in old})
print('ARRANGEMENT_COMPARISON=' + json.dumps({'baseline': a, 'sequential': b, 'parallel': c,
      'added_cases': sorted(set(new) - set(old)), 'removed_cases': []}, sort_keys=True))
