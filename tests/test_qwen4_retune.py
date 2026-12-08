"""Lifecycle and evidence checks only; no subject inference."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from comparison import qwen4_retune as run
from comparison import tuning


class RetuneTests(unittest.TestCase):
    def test_existing_space_and_explicit_native_controls(self):
        axes = dict(context=[{'context_length': run.NUM_CTX}],
                    thinking=[{}], sampling=[{'request_overrides': {'temperature': 1}},
                                            {'request_overrides': {'temperature': .7}}],
                    session=[{}], subagents=[{}])
        with tempfile.TemporaryDirectory() as folder:
            prior = Path(folder) / 'manifest.json'
            prior.write_text(json.dumps({'routes': {run.MODEL: {'options': axes}}}))
            with patch.object(run, 'PRIOR', prior), patch.object(
                    run, 'checked_tuning_kwargs', side_effect=lambda s, _: {
                        'request_overrides': {**s['thinking']['request_overrides'],
                                              **s['sampling']['request_overrides']}}):
                manifest = run.build_manifest({})
        route = manifest['routes'][run.MODEL]
        setups = tuning.candidates(route['options'])
        self.assertEqual(len(setups), 6)
        self.assertTrue({False, 'low', 'high', 'xhigh'} <= {
            s['thinking']['request_overrides']['extra_body']['think'] for s in setups})
        for axis in ('context', 'sampling', 'session', 'subagents'):
            self.assertEqual(route['options'][axis], axes[axis])
        for setup in setups:
            wire = route['probe_overrides'][tuning.fingerprint(setup)]
            self.assertNotIn('extra_body', wire)
            self.assertEqual(wire['think'], setup['thinking']['request_overrides']['extra_body']['think'])
            self.assertFalse(tuning.thinking_with_greedy(setup))

    def test_totals_exclude_speed_and_holdouts_and_reject_empty_thinking(self):
        setups = [{'thinking': {'request_overrides': {'extra_body': {'think': level}}}}
                  for level in (False, 'high')]
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for index, level in enumerate((False, 'high')):
                row = dict(think=level, num_ctx=run.NUM_CTX, complete=True,
                           thinking_chars=0 if level is False else 42)
                for phase in ('tasks', 'speed', 'holdout'):
                    (root / f'shim-{index}-{phase}.jsonl').write_text(json.dumps(row) + '\n')
            totals = run.engagement(root, setups)
            self.assertEqual([r['thinking_chars'] for r in totals], [0, 42])
            self.assertTrue(all(r['passed'] for r in totals))
            (root / 'shim-1-tasks.jsonl').write_text('')
            self.assertFalse(run.engagement(root, setups)[1]['passed'])

    def test_real_local_shim_liveness_and_cleanup_without_generation(self):
        with tempfile.TemporaryDirectory() as folder:
            controller = run.ShimTuning(Path(folder), {}, subjects=(run.MODEL,))
            setup = {'thinking': {'request_overrides': {'extra_body': {'think': 'high'}}}}
            try:
                controller.ensure_shim(0, setup, 'tasks')
                process = controller.process
                self.assertIsNone(process.poll())
                controller.ensure_shim(0, setup, 'tasks')
                self.assertIs(controller.process, process)
                live = json.loads((Path(folder) / 'shim-live.json').read_text())
                self.assertEqual(live['num_ctx'], run.NUM_CTX)
                controller.ensure_shim(1, setup, 'tasks')
                self.assertIsNotNone(process.poll())
                replacement = controller.process
            finally:
                controller.stop_shim()
            self.assertIsNotNone(replacement.poll())
