import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from comparison.pilot import Pilot, SETUPS, selection
from comparison.rerun_fixtures import (
    FixtureRerun, NoFaultRetries, TARGETS, dump, merge, select, tree_hashes)
from comparison.runner import Journal, Runner
from comparison.tuning import Tuning, fingerprint


class FixtureRerunTests(unittest.TestCase):
    def fixture(self, root):
        setups = json.loads(SETUPS.read_text())
        cells = [c for c in selection('scored-20261202T1858', setups, scored=True)
                 if c['family'] == 'C' and
                 (c['model'], c['level'], c['replicate']) in TARGETS]
        cells += [selection('scored-20261202T1858', setups, scored=True)[0]]
        dump(root / 'manifest.json', dict(cells=cells, setups_sha256=fingerprint(setups)))
        dump(root / 'setups.json', setups)
        rows = []
        for i, cell in enumerate(cells):
            trial = root / f'trial-{i:04}'
            trial.mkdir()
            old = dict(status='test_fault_rerun' if i < 10 else 'pass', reason='retained')
            dump(trial / 'classification.json', old)
            (trial / 'evidence.txt').write_text('immutable evidence')
            rows.append(dict(cell, **old))
        dump(root / 'summary.json', dict(cells=rows, outcomes={'test_fault_rerun': 10, 'pass': 1}))
        Runner(Journal(root / 'journal.jsonl')).enqueue(cells)
        return setups, cells

    def test_exact_selection_and_guard(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            setups, cells = self.fixture(root)
            chosen = select(root, setups)
            self.assertEqual(len(chosen), 10)
            self.assertEqual({(c['model'], c['level'], c['replicate']) for _, c, _ in chosen}, TARGETS)
            dump(root / 'trial-0000/classification.json', dict(status='model_failure'))
            with self.assertRaisesRegex(Exception, 'unauthorized'):
                select(root, setups)

    def test_merge_preserves_other_cells_and_old_evidence(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            setups, cells = self.fixture(root)
            selected = select(root, setups)
            untouched = tree_hashes(root, {f'trial-{i:04}' for i in range(10)})
            rerun = root / 'rerun'
            for i in range(10):
                trial = rerun / f'trial-{i:04}'
                trial.mkdir(parents=True)
                dump(trial / 'classification.json', dict(
                    status='test_fault' if i == 9 else ('pass' if i % 2 else 'model_failure'),
                    reason='test reason'))
            # Keep the separate rerun tree outside the source preservation comparison.
            with patch('comparison.rerun_fixtures.REPO', root):
                lines, summary = merge(root, rerun, selected)
            self.assertEqual(len(lines), 13)
            self.assertEqual(summary['cells'][-1], dict(cells[-1], status='pass', reason='retained'))
            self.assertEqual(summary['outcomes']['test_fault'], 1)
            for i in range(10):
                old = json.loads((root / f'trial-{i:04}/classification.json').read_text())
                self.assertEqual(old['fixture_previous_classification']['status'], 'test_fault_rerun')
                self.assertEqual((root / f'trial-{i:04}/evidence.txt').read_text(), 'immutable evidence')
            after = tree_hashes(root, {f'trial-{i:04}' for i in range(10)} | {'rerun'})
            self.assertEqual(untouched, after)
            state = Runner(Journal(root / 'journal.jsonl')).state()
            self.assertEqual(state['cells'][cells[-1]['cell_id']]['state'], 'queued')
            self.assertEqual(state['cells'][cells[9]['cell_id']]['outcome'], 'test_fault')

    def test_shared_worker_and_no_new_fault_retry(self):
        self.assertIs(FixtureRerun.launch, Tuning.launch)
        self.assertIs(FixtureRerun.execute, Pilot.execute)
        with tempfile.TemporaryDirectory() as folder:
            runner = NoFaultRetries(Journal(Path(folder) / 'journal.jsonl'))
            runner.retry_faults(lambda cell: self.fail('must not retry new faults'))


if __name__ == '__main__':
    unittest.main()
