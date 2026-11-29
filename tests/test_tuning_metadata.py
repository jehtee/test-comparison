"""Recorded gate/metadata discovery, including reduced legal setup counts."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from comparison.isolation import TestFault
from comparison.page import _tuning_cell
from comparison.tuning import ELIGIBLE, Tuning, checked_manifest, classify_worker, dump, planning_fixture
from comparison.tuning_metadata import measured_baselines, route

FIXTURES = Path(__file__).parent / 'fixtures/tuning'


class MetadataDiscoveryTests(unittest.TestCase):
    def test_uncapped_first_result_still_grades_and_finite_cap_still_applies(self):
        telemetry = json.loads((FIXTURES / 'gate-telemetry.json').read_text())
        completion = next(e for e in telemetry['events'] if e['kind'] == 'completion')
        tokens = completion['tokens']
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            dump(root / 'worker-result.json', {'status': 'completed', 'samples': [
                {'complete': True, 'usage': {'completion_tokens': tokens}}]})
            fixture = planning_fixture('planning-small')
            # No submitted plan fails grading, rather than crashing on None or
            # being misclassified as exceeding a nonexistent bootstrap cap.
            self.assertEqual(classify_worker(root, fixture, None), ('model_failure', tokens, False))
            self.assertEqual(classify_worker(root, fixture, tokens), ('model_failure', tokens, True))

    def test_recorded_metadata_and_gate_to_checked_manifest_and_page(self):
        telemetry = json.loads((FIXTURES / 'gate-telemetry.json').read_text())
        metadata = json.loads((FIXTURES / 'model-metadata.json').read_text())
        options = {'agent_parameters': ['request_overrides'],
                   'config_parameters': ['context_length'],
                   'subagents': {'supported': False, 'reason': 'registered broker excludes delegation'}}
        events = telemetry['events']
        measured = measured_baselines(events)
        self.assertTrue(all(measured.values()))
        start = next(e['monotonic'] for e in events if e['kind'] == 'request')
        end = next(e['monotonic'] for e in events if e['kind'] == 'completion')
        self.assertEqual(measured['request'], [end - start])
        discovered = route(metadata, events, telemetry['source'], options, 1000)
        self.assertEqual(discovered['setup_count'], 6)
        self.assertEqual(discovered['options']['context'][-1], {'context_length': 1048576})
        self.assertEqual(discovered['options']['sampling'][1]['request_overrides']['temperature'], 1.0)
        self.assertEqual(discovered['baselines'], measured)
        # A metadata fixture lacking selectable thinking/sampling must use only
        # defaults, not invented values; two published contexts remain legal.
        unsupported = copy.deepcopy(metadata)
        unsupported.update(template='', generation={})
        reduced = route(unsupported, events, telemetry['source'], options, 1000)
        self.assertEqual(reduced['setup_count'], 2)
        for axis in ('thinking', 'sampling', 'subagents'):
            self.assertEqual(reduced['options'][axis], [{}])
            self.assertFalse(reduced['sources'][axis][0]['supported'])
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            manifest = {'routes': {m: copy.deepcopy(reduced) for m in ELIGIBLE}}
            path = root / 'manifest.json'
            dump(path, manifest)
            with patch('comparison.tuning.ARTIFACTS', root):
                checked = checked_manifest(path, options)
                controller = Tuning(root, checked)
                self.assertTrue(all(r['total'] == 12 and r['setup_count'] == 2
                                    for r in controller.progress.values()))
                self.assertIn('2 setups', _tuning_cell(controller.progress[ELIGIBLE[0]], False))
                self.assertTrue(all(r['setup_count'] == 2 for r in checked['routes'].values()))
                for change in ('missing-source', 'missing-phase', 'generation-axis'):
                    broken = copy.deepcopy(manifest)
                    subject = broken['routes'][ELIGIBLE[0]]
                    if change == 'missing-source':
                        subject['sources']['context'][0]['source'] = None
                    elif change == 'missing-phase':
                        subject['baselines']['decode'] = []
                    else:
                        subject['options']['session'] = [{'max_tokens': 100}]
                        subject['sources']['session'][0]['value'] = {'max_tokens': 100}
                    dump(path, broken)
                    with self.subTest(change=change), self.assertRaises(TestFault):
                        checked_manifest(path, options)
