"""Synthetic tuning tests only: no provider, model or controller is contacted."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from comparison import tuning as t
from comparison.isolation import TestFault
from comparison.runner import LocalSink, Notifier
from comparison.runtime import GenerationCeiling, Recorder, tuning_kwargs, tuning_options


class TuningTests(unittest.TestCase):
    def setUp(self):
        base = t.ARTIFACTS / 'synthetic-tests'
        base.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(prefix='tuning-', dir=base)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def setup_options(self):
        return {'context': [{}], 'thinking': [{'reasoning_config': {'effort': x}} for x in ('low', 'high')],
                'sampling': [{}], 'session': [{'max_iterations': x} for x in (10, 20, 30)], 'subagents': [{}]}

    def test_six_distinct_setups_and_unsupported_singletons(self):
        options = self.setup_options()
        actual = t.candidates(options)
        self.assertEqual(len(actual), 6)
        self.assertEqual(len({t.fingerprint(s) for s in actual}), 6)
        self.assertEqual(actual, t.candidates(options))
        self.assertTrue(all(s['subagents'] == {} for s in actual))
        with self.assertRaises(TestFault):
            t.candidates({'context': [{}]})

    def test_plan_witnesses_and_disjoint_holdouts(self):
        for cell in t.CELLS[:2]:
            search, unseen = t.planning_fixture(cell), t.planning_fixture(cell, True)
            self.assertFalse({e['tile'] for e in search['tiles']} & {e['tile'] for e in unseen['tiles']})
            for fixture in (search, unseen):
                good = t.plan_reference(fixture)
                self.assertTrue(t.check_plan(fixture, good))
                self.assertFalse(t.check_plan(fixture, {'chain': good['chain'][:-1]}))
                self.assertFalse(t.check_plan(fixture, {'chain': list(reversed(good['chain']))}))
                self.assertFalse(t.check_plan(fixture, {'chain': good['chain'], 'extra': 1}))

    def test_unseen_coding_inputs_have_no_exact_search_overlap(self):
        for cell in t.CELLS[2:]:
            search = t.coding_fixture(cell)
            holdout = t.coding_fixture(cell, True)
            a = {json.dumps(x, sort_keys=True) for x in search['cases']}
            b = {json.dumps(x, sort_keys=True) for x in holdout['cases']}
            self.assertFalse(a & b)
            self.assertEqual(search, t.coding_fixture(cell))
            self.assertNotIn('ledger accounts', t.RULES['cat'])

    def test_every_reference_and_clause_mutant_runs_in_real_sandbox(self):
        evidence = t.validate_corpus(self.root / 'validation')
        self.assertEqual(len(evidence), 8)
        self.assertTrue(all(all(row['checks'].values()) for row in evidence))
        self.assertTrue((self.root / 'validation/search-coding-large/mutant-wrap/start/ledger.py').is_file())

    def test_checker_cannot_accept_exit_zero_without_outputs(self):
        fixture = t.coding_fixture('coding-small')
        self.assertFalse(t.grade_code('import os\nos._exit(0)\n', fixture, self.root / 'exit'))

    def test_trial_snapshots_hide_checker_and_unseen_cases(self):
        setup = t.candidates(self.setup_options())[0]
        for cell in t.CELLS:
            root = self.root / cell
            t.prepare_trial(root, t.ELIGIBLE[0], cell, setup)
            names = {f.name for f in (root / 'start').iterdir()}
            self.assertFalse({'hidden-fixture.json', 'reference.py', 'check.json'} & names)
            config = json.loads((root / 'config.json').read_text())
            self.assertEqual(config['family'], 'C' if cell.startswith('coding') else 'P')
            self.assertEqual(config['tuning_setup'], setup)
            self.assertNotIn('unseen-only', (root / 'start/contract.txt').read_text())

    def test_checks_precede_speed_and_threshold(self):
        rows = [dict(candidate=i, holdout=False, cell=cell, outcome='pass' if i == 0 else 'model_failure',
                     tokens_per_second=20 if i == 0 else 100) for i in range(2) for cell in t.CELLS]
        self.assertEqual(t.select_candidate(rows, 2), 0)
        for row in rows:
            row['tokens_per_second'] = 14
        with self.assertRaises(TestFault):
            t.select_candidate(rows, 2)


if __name__ == '__main__':
    unittest.main()


class ThinkingGreedyTests(unittest.TestCase):
    def test_pairing_rule(self):
        from comparison.tuning import thinking_with_greedy as bad
        on = {'request_overrides': {'extra_body': {'chat_template_kwargs': {'enable_thinking': True}}}}
        off = {'request_overrides': {'reasoning_effort': 'none', 'extra_body': {'chat_template_kwargs': {'enable_thinking': False}}}}
        greedy = {'request_overrides': {'temperature': 0}}
        rec = {'request_overrides': {'temperature': 1.0, 'top_p': 0.95}}
        self.assertTrue(bad({'thinking': on, 'sampling': greedy}))
        self.assertTrue(bad({'thinking': {'request_overrides': {'reasoning_effort': 'low'}}, 'sampling': greedy}))
        self.assertFalse(bad({'thinking': on, 'sampling': rec}))
        self.assertFalse(bad({'thinking': off, 'sampling': greedy}))
        self.assertFalse(bad({'thinking': {'request_overrides': {'reasoning_effort': 'minimal'}}, 'sampling': {}}))

    def test_selection_skips_the_pairing(self):
        from comparison import tuning as t
        on = {'request_overrides': {'extra_body': {'chat_template_kwargs': {'enable_thinking': True}}}}
        setups = [{'thinking': on, 'sampling': {'request_overrides': {'temperature': 0}}},
                  {'thinking': on, 'sampling': {'request_overrides': {'temperature': 1.0}}}]
        rows = [dict(candidate=i, cell=c, holdout=False, outcome='pass', tokens_per_second=50 - i)
                for i in (0, 1) for c in t.CELLS]
        self.assertEqual(t.select_candidate(rows, 2), 0)
        self.assertEqual(t.select_candidate(rows, 2, setups), 1)
