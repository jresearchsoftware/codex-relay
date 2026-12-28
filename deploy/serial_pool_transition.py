"""Read-only evidence for already completed SERIAL-to-pool cutovers.

No new transition, receipt, gate, source copy or runner mutation is supported.
The retained source/configuration seals still bind exact historical readers.
"""
from contextlib import contextmanager
import copy
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat

from managed_pool import require


# Retained historical readers share the same source boundary as Native Apply.
from source_verification import MAX_BYTES, MAX_SOURCE_BYTES, MAX_SOURCE_FILES, ProtectedFiles, encoded, sha


def validate_delta(original, target):
    """Verify the policy boundary of an already retired cutover."""
    from config import derive_managed_pool_slots
    old, new = copy.deepcopy(original), copy.deepcopy(target)
    require('generalRunnerPool' not in old['consumer'] and 'executionSlots' not in old['consumer'],
            'SERIAL_TRANSITION_ORIGINAL_NOT_SERIAL')
    pool = new['consumer'].get('generalRunnerPool')
    require(isinstance(pool, dict) and set(pool) == {'desiredCapacity'}
            and type(pool['desiredCapacity']) is int and 1 <= pool['desiredCapacity'] <= 32,
            'SERIAL_TRANSITION_TARGET_NOT_POOL')
    # The original configuration is bound by its retained seals; the current
    # deployment validator validates the target. This is only a read boundary.
    derive_managed_pool_slots(new)
    require(original['environment']['generalRunner']['name'] not in {
        slot['runnerName'] for slot in new['consumer']['executionSlots']},
        'SERIAL_TRANSITION_REGISTRATION_NAME_COLLISION')
    new['consumer'].pop('generalRunnerPool')
    new['consumer'].pop('executionSlots')
    if 'repositories' in new['consumer']:
        anchor = old['consumer'].get('repository')
        repositories = new['consumer']['repositories']
        require(isinstance(anchor, str) and isinstance(repositories, list)
                and bool(repositories) and all(isinstance(repo, str) for repo in repositories)
                and len(set(repositories)) == len(repositories) and anchor in repositories
                and all(repo.split('/')[0] == anchor.split('/')[0] for repo in repositories)
                and 'repository' not in new['consumer']
                and new['environment'].get('repository') == anchor,
                'SERIAL_TRANSITION_REPOSITORY_SET_CHANGED')
        old_reviewers = old['environment'].get('reviewerRepositories', [anchor])
        new_reviewers = new['environment'].get('reviewerRepositories', repositories)
        require(isinstance(new_reviewers, list)
                and all(isinstance(repo, str) for repo in new_reviewers)
                and set(old_reviewers) <= set(new_reviewers) == set(repositories),
                'SERIAL_TRANSITION_REVIEWER_TARGETS_CHANGED')
        new['consumer'].pop('repositories')
        new['consumer']['repository'] = anchor
        for key in ['repository', 'reviewerRepositories']:
            if key in old['environment']:
                new['environment'][key] = copy.deepcopy(old['environment'][key])
            else:
                new['environment'].pop(key, None)
    for value in (old, new):
        value['source'].pop('revision', None)
        general = value['environment']['generalRunner']
        for key in ['name', 'scope', 'group', 'poolApp']:
            general.pop(key, None)
    require(old == new, 'SERIAL_TRANSITION_OWNER_INTENT_CHANGED')
    require(original['environment']['generalRunner']['user'] == target['environment']['generalRunner']['user'],
            'SERIAL_TRANSITION_RUNNER_IDENTITY_CHANGED')
    return True
