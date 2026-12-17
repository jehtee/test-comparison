"""Publication shares the live grid scorer and never imputes gate failures."""
import unittest

from comparison import page, publish_round


class PublicationTests(unittest.TestCase):
    def records(self, scores):
        return [dict(status='pass' if level <= score else 'model_failure',
                     note=f'P{level} replicate {rep}', seconds=level)
                for rep, score in enumerate(scores, 1) for level in range(1, 17)]

    def test_shared_grid_scorer(self):
        runs = self.records([8, 10, 9])
        self.assertEqual(page.replicate_scores(runs), [8, 10, 9])
        self.assertIn('median 9/16, spread 2', page._grid(runs)[1] or '')
        runs[0]['status'] = 'test_fault'
        self.assertEqual(page.replicate_scores(runs), [10, 9])
        self.assertNotIn('median', page._grid(runs)[1] or '')

    def test_committed_summary_is_reproducible(self):
        import json
        data = json.loads(publish_round.DATA.read_text())
        self.assertEqual(publish_round.SUMMARY.read_text(), publish_round.summary_text(data))
        qwen = [r for r in data['cells'] if r['cell']['model'] == publish_round.QWEN]
        self.assertEqual(len(qwen), 96)
        self.assertEqual(sum(r['status'] == 'pass' for r in qwen), 70)
        self.assertFalse(any(r['status'] == 'test_fault' for r in data['cells']))
        for kind in ('planning', 'coding'):
            self.assertEqual(len(publish_round.statistics_for(data)[kind]), 9)

    def test_details_include_all_subjects_controls_times_and_setup(self):
        model = publish_round.QWEN
        cells = [dict(model=model, family='P', level=level, replicate=rep,
                      status='pass', seconds=level)
                 for rep in range(1, 4) for level in range(1, 17)]
        setup = dict(context={'context_length': 65536}, sampling={'top_p': 0.8})
        html = page.scored_details(cells, {model: setup}, {model: 40}, {})
        self.assertIn('16, 16, 16', html)
        self.assertIn('top_p', html)
        self.assertIn('40.000', html)
        self.assertIn('Median time per level', html)
        self.assertIn('Sonnet', html)
        self.assertIn('Terra', html)
        self.assertIn('Devstral-Small-2', html)

    def test_shim_publication_counts_and_preserves_baseline(self):
        import json
        from collections import Counter
        data = publish_round.shim_data()
        baseline = json.loads(publish_round.DATA.read_text())
        expected = {publish_round.QWEN: (90, 6), 'inkling-2-mini': (84, 12),
                    'qwen3.8-flash-next:125b-mlx': (87, 9)}
        for model, (passed, failed) in expected.items():
            records = [r for r in data['cells'] if r['cell']['model'] == model]
            self.assertEqual(Counter(r['status'] for r in records),
                             {'pass': passed, 'model_failure': failed})
            self.assertTrue(all(r['classification_sha256'] for r in records))
        unchanged = lambda d: [r for r in d['cells'] if r['cell']['model'] not in expected]
        self.assertEqual(unchanged(data), unchanged(baseline))
        for key in ('setups', 'speeds', 'subjects', 'controls', 'verdicts'):
            if isinstance(baseline[key], dict):
                for model, value in baseline[key].items():
                    if model not in expected:
                        self.assertEqual(data[key][model], value)
            else:
                self.assertEqual(data[key], baseline[key])
        self.assertEqual(publish_round.SHIM_SUMMARY.read_text(),
                         publish_round.shim_summary_text(data))
        html = publish_round.shim_html(data)
        for kind, _ in page.FAMILIES:
            rows, cycles, tiers = publish_round.shim_rows(data, kind)
            self.assertFalse(cycles)
            self.assertEqual(len([r for r in rows if '(shim)' in r[0]]), 3)
            archived = [r for r in rows if 'thinking not engaged' in r[0]]
            self.assertEqual(len(archived), 3)
            self.assertTrue(all(r[1] == 'not ranked' for r in archived))
            self.assertTrue(all('thinking not engaged' not in m for t in tiers for m in t))
        self.assertIn('num_ctx=65536', html)
        self.assertIn('num_ctx=87772', html)
        self.assertEqual(html.count('(thinking not engaged)'), 6)
        self.assertEqual(html.count('(shim)'), 6)
        committed = (publish_round.RESULTS / f'round-results-{publish_round.ROUND}.html').read_text()
        self.assertIn(html, committed)

    def test_shim_groups_keep_overlaps_together_and_use_speed_only(self):
        stats = {'a': dict(median=16, spread=0, decode_tps=10),
                 'b': dict(median=15, spread=1, decode_tps=30),
                 'c': dict(median=13, spread=2, decode_tps=20),
                 'd': dict(median=7, spread=1, decode_tps=50)}
        self.assertEqual(publish_round.shim_groups(stats, list(stats)),
                         [['b', 'c', 'a'], ['d']])
        # Equality to either spread is not a counted gap.
        self.assertEqual(publish_round.shim_groups(stats, ['a', 'b']), [['b', 'a']])

    def test_capture_shims_uses_classification_not_journal_verdicts(self):
        import json
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            run = root / 'fixture' / 'run'
            run.mkdir(parents=True)
            cells = [dict(cell_id=f'{family}{level}:{rep}', model=publish_round.QWEN,
                          family=family, level=level, replicate=rep)
                     for family in ('P', 'C') for rep in range(1, 4) for level in range(1, 17)]
            (run / 'manifest.json').write_text(json.dumps(dict(
                round=publish_round.ROUND, scored=True, cells=cells)))
            (run / 'setups.json').write_text(json.dumps({publish_round.QWEN: {}}))
            (run / 'journal.jsonl').write_text('')
            for index in range(len(cells)):
                trial = run / f'trial-{index:04}'
                trial.mkdir()
                (trial / 'classification.json').write_text('{"status": "model_failure"}')
            clocks = [dict(c, status='pass', seconds=1) for c in cells]
            with patch.object(page, 'ARTIFACTS', root), \
                    patch.object(page, 'run_cells', return_value=clocks), \
                    patch.object(publish_round, 'SHIM_DATA', root / 'snapshot.json'), \
                    patch.object(publish_round, 'shim_data', side_effect=lambda payload: payload):
                payload = publish_round.capture_shims(['fixture'])
            self.assertTrue(all(r['status'] == 'model_failure' for r in payload['cells']))
