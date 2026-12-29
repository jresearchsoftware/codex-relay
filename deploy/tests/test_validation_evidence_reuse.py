"""Bounded role/evidence replay for #26; every CI/privileged fact is modeled.

This fixture is not a production equivalence checker or automated reviewer.
It exercises the documented decisions with a counting executor and records the
observations separately from the real PR's CI and independent assessment.
"""
import copy
import json

import pytest


B, C = 'b' * 40, 'c' * 40
INPUTS = {'base': 'a' * 40, 'node': '22.20.0', 'python': '3.11.16',
          'configuration': 'synthetic-default', 'command': 'ordinary-full'}
PRODUCER = {'app': 'github-actions', 'workflow': '.github/workflows/relay-exact-head-validation.yml',
            'event': 'pull_request', 'check': 'Candidate checks'}


def modeled_ci(head):
    return {'head': head, 'inputs': copy.deepcopy(INPUTS), 'producer': copy.deepcopy(PRODUCER),
            'summary': 'success', 'cases': {
                'ordinary-node': {'capability': 'ordinary', 'phases': {'call': 'passed'}},
                'ordinary-pytest': {'capability': 'ordinary', 'phases': {
                    'setup': 'passed', 'call': 'passed', 'teardown': 'passed'}},
                'root-filesystem': {'capability': 'ordinary', 'phases': {
                    'setup': 'skipped'}, 'reason': 'requires root-owned fixture'},
            }}


class Replay:
    """Only this fixed synthetic example; never imported by the application."""
    def __init__(self):
        self.observed = []
        self.requests = []
        self.executions = []
        self.assessments = []
        self.trace = []

    def observe(self, proof):
        self.observed.append(copy.deepcopy(proof))

    def missing(self, head, *, root_required=False):
        required = {'ordinary-node': 'ordinary', 'ordinary-pytest': 'ordinary'}
        if root_required:
            required['root-filesystem'] = 'root'
        covered = set()
        for proof in self.observed:
            if (proof['head'] != head or proof['inputs'] != INPUTS
                    or proof['producer'] != PRODUCER or proof['summary'] != 'success'):
                continue
            for case, capability in required.items():
                actual = proof['cases'].get(case, {})
                phases = actual.get('phases', {})
                expected_phases = {'call'} if case == 'ordinary-node' else {'setup', 'call', 'teardown'}
                if (actual.get('capability') == capability and set(phases) == expected_phases
                        and all(outcome == 'passed' for outcome in phases.values())):
                    covered.add(case)
        return sorted(set(required) - covered)

    def request_missing(self, head, *, root_required=False):
        missing = self.missing(head, root_required=root_required)
        if missing:
            self.requests.append({'head': head, 'scope': missing})
        self.trace.append({'head': head[0], 'missing': missing,
                           'full_local_invocations': len(self.executions)})
        return missing

    def ordinary_feedback(self, head, full_local_executor):
        if self.missing(head):
            self.executions.append({'head': head, 'command': 'modeled-full-local'})
            self.observe(full_local_executor(head))
        return self.missing(head)

    def reassess_complete_result(self, head, *, root_required=False):
        # A modeled independent role decision. This never publishes a verdict.
        decision = 'pending' if self.missing(head, root_required=root_required) else 'assessed'
        self.assessments.append({'complete_head': head, 'decision': decision})
        return decision


def test_equivalent_proof_gap_correction_and_complete_revision_reassessment():
    replay = Replay()
    replay.observe(modeled_ci(B))
    # Exact head, input tuple, executed scope and producer satisfy ordinary work.
    # The counting executor receives no second full-local request.
    assert replay.request_missing(B) == []
    assert replay.requests == []
    def unexpected_repeat(head):
        pytest.fail('equivalent exact-revision proof triggered a redundant full local run')
    assert replay.ordinary_feedback(B, unexpected_repeat) == []
    assert replay.executions == []
    assert replay.reassess_complete_result(B) == 'assessed'

    # An explicit Task root guarantee is absent despite a green CI summary.
    assert replay.request_missing(B, root_required=True) == ['root-filesystem']
    assert replay.reassess_complete_result(B, root_required=True) == 'pending'
    assert replay.requests[-1]['scope'] == ['root-filesystem']

    # An exact-head capability supplement covers only that gap. This is modeled
    # fixture data, NOT an invocation or claim of real Privileged TEST.
    supplement = modeled_ci(B)
    supplement['cases'] = {'root-filesystem': {'capability': 'root', 'phases': {
        'setup': 'passed', 'call': 'passed', 'teardown': 'passed'}}}
    replay.observe(supplement)
    assert replay.request_missing(B, root_required=True) == []
    assert replay.reassess_complete_result(B, root_required=True) == 'assessed'

    # A correction publishes C. B's checks and assessment cannot accept C.
    assert replay.request_missing(C) == ['ordinary-node', 'ordinary-pytest']
    assert replay.reassess_complete_result(C) == 'pending'
    # The executor really gets called once for changed C in this fixture; its
    # returned data models the current successful checks after remediation.
    calls = []
    def corrected_current_run(head):
        calls.append(head)
        return modeled_ci(head)
    assert replay.ordinary_feedback(C, corrected_current_run) == []
    assert calls == [C]
    assert replay.request_missing(C) == []
    assert replay.reassess_complete_result(C) == 'assessed'
    assert replay.assessments[-1]['complete_head'] == C
    # Required root proof for C is still missing: never carry B's supplement.
    assert replay.reassess_complete_result(C, root_required=True) == 'pending'
    assert replay.executions == [{'head': C, 'command': 'modeled-full-local'}]
    print('MODELED_REUSE_TRACE=' + json.dumps({'trace': replay.trace,
          'requested_supplements': replay.requests, 'executions': replay.executions,
          'assessments': replay.assessments}))


@pytest.mark.parametrize('changed', ['head', 'base', 'configuration', 'command', 'producer', 'no-phases'])
def test_apparently_green_result_with_different_identity_or_scope_is_not_reused(changed):
    proof = modeled_ci(B)
    if changed == 'head':
        proof['head'] = C
    elif changed == 'producer':
        proof['producer']['workflow'] = '.github/workflows/unrelated.yml'
    elif changed == 'no-phases':
        proof['cases']['ordinary-pytest']['phases'] = {}
    else:
        proof['inputs'][changed] = 'different'
    replay = Replay()
    replay.observe(proof)
    assert replay.request_missing(B)
    assert replay.reassess_complete_result(B) == 'pending'
