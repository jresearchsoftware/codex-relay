"""Ephemeral desired-state catalogue for bounded source-only upgrades.

This is a verifier, not an Ansible executor. Explicit task owners below supply
the file recipes; unknown source/profile/recipes refuse the optimization.
"""
import base64
import copy
import grp
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import stat
import subprocess


class NotEligible(ValueError):
    def __init__(self, code='INSTALLED_STATE_UNPROVEN'):
        super().__init__(code)


def require(value, code='INSTALLED_STATE_UNPROVEN'):
    if not value:
        raise NotEligible(code)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()


def recipe_digest(source_root):
    root = Path(source_root) / 'deploy/ansible'
    rows = []
    for path in sorted(root.rglob('*')):
        relative = path.relative_to(root)
        if path.is_file() and 'tests' not in relative.parts and '__pycache__' not in relative.parts:
            rows.append([str(relative).replace('\\', '/'), hashlib.sha256(path.read_bytes()).hexdigest()])
    return hashlib.sha256(canonical(rows)).hexdigest()


# Frozen against the reviewed recipe surface, not an observed installation.
# Includes the Reviewer listener and maintenance control owned below. Managed
# App Server setup, owner proxy changes and Developer GitHub qualification use full Apply.
