"""Shared failure evidence regression; synthetic fixtures, no inference."""
import json
import os
from pathlib import Path
import tempfile
import unittest

from comparison import coding, planning
from comparison.pilot import grade, prepare, selection
from comparison.runner import grade_submission, grading_reason
from comparison.tuning import classify_worker, dump, planning_fixture


class FailureReasonTests(unittest.TestCase):
    def test_failing_fixtures_name_checks_in_shared_grading_and_summaries(self):
        with tempfile.TemporaryDirectory(dir=os.environ['TMPDIR']) as temp:
            root = Path(temp)
            fixture = planning_fixture('planning-small')
            dump(root / 'hidden-fixture.json', fixture)
            collected = root / 'collected'
            collected.mkdir()
            submission = collected / 'plan.json'
            dump(submission, {'chain': []})
            shared: dict = grade_submission(root, {'family': 'P'}, submission)
            self.assertEqual(shared['failed_tests'], ['chain_tile_coverage'])
            self.assertIn('chain_tile_coverage', shared['reason'])
            dump(root / 'worker-result.json', dict(status='completed', samples=[
                {'usage': {'completion_tokens': 5}}]))
            self.assertEqual(classify_worker(root, fixture, None), ('model_failure', 5, False))
            self.assertEqual(json.loads((root / 'grading-summary.json').read_text())['reason'], shared['reason'])
            dump(root / 'worker-result.json', dict(grading=shared, reason='normal_exit',
                                                   evidence={'tokens_used': 5}))
            self.assertEqual(grade(root, {'family': 'P'})['reason'], shared['reason'])

            (root / 'hidden-fixture.json').unlink()
            scored, _, _ = planning.generate(1, 1811001)
            dump(root / 'fixture.json', scored)
            dump(submission, {})
            graded: dict = grade_submission(root, {'family': 'P'}, submission)
            self.assertEqual(graded['status'], 'model_failure')
            self.assertTrue(graded['violations'])
            self.assertIn(graded['violations'][0], graded['reason'])

            coding.generate(1, root / 'bundle', 1811101)
            dump(root / 'exposure.json', {'level': 1})
            code = collected / 'ledger.py'
            code.write_text('def apply(*args, **kwargs): return {}\n')
            graded = grade_submission(root, {'family': 'C'}, code)
            self.assertEqual(graded['status'], 'model_failure')
            self.assertNotEqual(graded['reason'], 'hidden checks passed')
            if graded.get('failed_tests'):
                self.assertIn(graded['failed_tests'][0], graded['reason'])
            for field in ('failed_tests', 'violations'):
                reason = grading_reason({'status': 'model_failure', field: ['fixture_check'],
                                         'reason': 'hidden checks passed'})
                self.assertIn('fixture_check', reason)

    def test_qwen4_smoke_uses_frozen_setup_smoke_seeds_and_shared_backstop(self):
        setups = json.loads(Path('results/setups.json').read_text())
        model = 'qwen4:35b-a3b-nvfp4'
        cells = selection('qwen4-smoke', setups, smoke=True, smoke_models=(model,))
        self.assertEqual([(c['model'], c['family'], c['level'], c['seed']) for c in cells],
                         [(model, 'P', 1, 1811001), (model, 'C', 1, 1811101)])
        with tempfile.TemporaryDirectory(dir=os.environ['TMPDIR']) as temp:
            for index, cell in enumerate(cells):
                root = Path(temp) / str(index)
                prepare(root, cell, setups[model]['setup'])
                config = json.loads((root / 'config.json').read_text())
                self.assertEqual(config['generation_ceiling'], 300000)
                self.assertEqual(config['tuning_setup'], setups[model]['setup'])
