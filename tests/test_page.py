"""Page-only regressions: pilot isolation, durable cell clocks and check state."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from comparison import page


class PageTests(unittest.TestCase):
    def test_durable_cell_clock_and_separate_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            run = root / page.CHECK
            run.mkdir()
            cells = [dict(attempt_id=str(i), cell_id=str(i), model='model',
                          family='C', level=i + 1, replicate=1) for i in range(3)]
            (run / 'manifest.json').write_text(json.dumps({'cells': cells}))
            events = [dict(kind='transition', timestamp=10,
                           data=dict(attempt_id='0', state='running')),
                      dict(kind='provisional', timestamp=20,
                           data=dict(attempt_id='0', outcome='pass',
                                     grading=dict(reason='pass_on_change'))),
                      dict(kind='transition', timestamp=30,
                           data=dict(attempt_id='1', state='running')),
                      dict(kind='transition', timestamp=49,
                           data=dict(attempt_id='1', state='running'))]
            (run / 'journal.jsonl').write_text('\n'.join(map(json.dumps, events)) + '\n{')
            with patch.object(page, 'ARTIFACTS', root):
                result = page.run_cells(page.CHECK, now=150)
            self.assertEqual([c['status'] for c in result], ['pass', 'running', 'queued'])
            self.assertEqual(result[1]['seconds'], 120)
            html, active = page.check_section(result, result)
            self.assertIn('1 of 3 done', html)
            self.assertIn('pass_on_change', html)
            self.assertIn('2.00 min', active or '')
            self.assertEqual(html.count('data-state='), 3)

    def test_pilot_regrade_not_partial_check(self):
        cells = [dict(model='model', family='C', level=i, replicate=1,
                      status='model_failure') for i in range(1, 17)]
        with patch.object(page, '_load', return_value={'model': {'9': 'pass'}}):
            records = page.pilot_records(cells)['model']['coding']
        self.assertEqual(len(records), 16)
        self.assertEqual(records[8]['status'], 'pass')
        text = page._grid(records)[1] or ''
        self.assertIn('16/16 done', text)
        self.assertIn('1 passed', text)
