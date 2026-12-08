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
