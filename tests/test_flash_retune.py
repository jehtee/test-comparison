"""Flash-only retune configuration and resident-context evidence."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from comparison import qwen4_retune as run, tuning


class FlashRetuneTests(unittest.TestCase):
    def test_existing_axes_legal_coverage_and_engaged_selection(self):
        model = 'qwen3.8-flash-next:125b-mlx'
        axes = dict(context=[{'context_length': 87772}, {'context_length': 262144}],
                    thinking=[{}], sampling=[{'request_overrides': {'temperature': 0}},
                                            {'request_overrides': {'temperature': 1}}],
                    session=[{}], subagents=[{}])
        with tempfile.TemporaryDirectory() as folder:
            prior = Path(folder) / 'manifest.json'
            prior.write_text(json.dumps({'routes': {model: {'options': axes}}}))
            with patch.object(run, 'MODEL', model), patch.object(run, 'PRIOR', prior), patch.object(
                    run, 'checked_tuning_kwargs', side_effect=lambda s, _: {
                        'request_overrides': s['thinking']['request_overrides']}):
                route: dict = run.build_manifest({})['routes'][model]
        setups = tuning.candidates(route['options'])
        self.assertTrue(route['require_thinking'])
        self.assertEqual(len(setups), 7)
        self.assertEqual({s['thinking']['request_overrides']['extra_body']['think'] for s in setups},
                         {False, True, 'low', 'medium', 'high', 'xhigh', 'max'})
        self.assertFalse(any(tuning.thinking_with_greedy(s) for s in setups))
        for axis in ('context', 'sampling', 'session', 'subagents'):
            self.assertEqual(route['options'][axis], axes[axis])

    def test_context_readback_rejects_wrong_resident_context(self):
        import io
        model = 'qwen3.8-flash-next:125b-mlx'
        with tempfile.TemporaryDirectory() as folder, patch.object(run, 'MODEL', model):
            root = Path(folder)
            controller = run.ShimTuning(root, {}, subjects=(model,))
            setup = {'context': {'context_length': 65536}}
            for context, passed in ((262144, False), (65536, True)):
                ps = {'models': [{'model': model, 'context_length': context}]}
                with patch.object(run, 'urlopen', return_value=io.StringIO(json.dumps(ps))):
                    if passed:
                        controller.record_context(0, setup, 'tasks')
                    else:
                        with self.assertRaises(tuning.TestFault):
                            controller.record_context(0, setup, 'tasks')
                self.assertEqual(json.loads((root / 'ps-0-tasks.json').read_text())['passed'], passed)
