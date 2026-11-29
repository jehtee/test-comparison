"""Tuning roster, bootstrap budgets and the sponsor page contract."""
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from comparison.runner import SUBJECTS, Watchdog
from comparison.site_state import update_site
from comparison.tuning import ELIGIBLE, Tuning, allowance


class TuningIntegrationTests(unittest.TestCase):
    def test_default_bootstrap_then_own_fourfold(self):
        watchdog = Watchdog({'decode': [10]}, 4, None, clock=lambda: 0)
        self.assertIsNone(watchdog.observe('decode', {'generated_tokens': 1000000}))
        self.assertEqual(allowance([70, 90], None)['tokens'], 360)
        capped = Watchdog({'decode': [10]}, 4, 360, clock=lambda: 0)
        self.assertEqual(capped.observe('decode', {'generated_tokens': 360}),
                         'generation_ceiling')

    def test_six_subjects_and_page_records(self):
        self.assertEqual(set(ELIGIBLE), set(SUBJECTS))
        self.assertEqual(len(ELIGIBLE), 6)
        self.assertIn('qwen3.8-flash-next:125b-mlx', ELIGIBLE)
        with tempfile.TemporaryDirectory() as folder:
            controller = Tuning(Path(folder), {'routes': {m: {} for m in ELIGIBLE}})
            controller.current = {'model': ELIGIBLE[0], 'attempt': 'first trial'}
            controller.progress[ELIGIBLE[0]]['running'] = True
            with patch('comparison.site_state.update_site') as update:
                controller.site()
        state = update.call_args.kwargs['tuning']
        self.assertEqual(len(state), 6)
        self.assertEqual(sum(r['running'] for r in state.values()), 1)
        self.assertTrue(all(r['total'] == 28 and r['done'] == 0 for r in state.values()))
        self.assertEqual(update.call_args.args[:2], ('tuning', 'running'))

    def test_atomic_state_renders_each_change(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            with patch('comparison.site_state.subprocess.run') as render:
                update_site('initial gate', 'complete', 'gate done', root=root)
                update_site('tuning', 'running', 'first trial', root=root,
                            tuning={'model': {'done': 0, 'total': 28, 'running': True,
                                              'setup': None, 'note': 'trial'}})
            state = json.loads((root / 'site-state.json').read_text())
            self.assertEqual(state['steps']['initial gate']['status'], 'complete')
            self.assertEqual(state['steps']['tuning']['status'], 'running')
            self.assertEqual(state['tuning']['model']['total'], 28)
            self.assertEqual(render.call_count, 2)
            self.assertTrue(all(c.args[0][-2:] == ['-m', 'comparison.page']
                                for c in render.call_args_list))
