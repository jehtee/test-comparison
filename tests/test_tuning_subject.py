"""Single-subject tuning isolation; no inference."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from comparison import tuning as t
from comparison.isolation import TestFault


class SubjectFilterTests(unittest.TestCase):
    def test_qwen4_only_manifest_and_controller(self):
        model = 'qwen4:35b-a3b-nvfp4'
        options = {axis: [{}] for axis in t.OPTION_ORDER}
        setup = t.candidates(options)[0]
        route = {'hard_limit': None, 'options': options,
                 'sources': {axis: [{'value': {}, 'source': 'synthetic'}]
                             for axis in t.OPTION_ORDER},
                 'probe_overrides': {t.fingerprint(setup): {}}}
        runtime_options = {'agent_parameters': [], 'config_parameters': ['context_length']}
        base = t.ARTIFACTS / 'synthetic-tests'
        base.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=base) as directory:
            root = Path(directory)
            manifest = root / 'manifest.json'
            t.dump(manifest, {'routes': {model: route}})
            checked = t.checked_manifest(manifest, runtime_options, (model,))
            with self.assertRaises(TestFault):
                t.checked_manifest(manifest, runtime_options)
            controller = t.Tuning(root, checked, subjects=(model,))
            self.assertEqual(set(controller.progress), {model})
            self.assertEqual(controller.progress[model]['total'], 8)
            def trial(subject, index, cell, candidate, route, completed, holdout=False):
                self.assertEqual(subject, model)
                row = dict(model=model, candidate=index, cell=cell, holdout=holdout,
                           outcome='pass', evidence=str(root), aggregate_tokens=1)
                controller.trials.append(row)
                return row
            with patch.object(t, 'validate_corpus'), patch.object(controller, 'notice'), \
                    patch.object(controller, 'safe_trial', side_effect=trial) as trials, \
                    patch.object(controller, 'speed', return_value=75), \
                    patch.object(controller, 'retry_faults'), \
                    patch('comparison.gates.controller') as switch, \
                    patch('comparison.gates.telemetry', return_value={'engine': 'ollama'}):
                controller.run()
            self.assertEqual(trials.call_count, 8)
            switch.assert_called_once_with(root / 'subject-0', 'switch', 'switch',
                                           '--engine', 'ollama', model)
            self.assertEqual(set(controller.frozen), {model})
            report = controller.finalize()
            self.assertIn(model, report)
            self.assertNotIn(t.ELIGIBLE[0], report)
            self.assertEqual(t.Tuning(root, {}).subjects, t.ELIGIBLE)
            t.dump(manifest, {'routes': {model: route, t.ELIGIBLE[0]: route}})
            with self.assertRaises(TestFault):
                t.checked_manifest(manifest, runtime_options, (model,))
