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
            self.assertIn('2.0 min', active or '')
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

    def test_journal_totals_include_retries_and_live_first_start(self):
        cells = [dict(attempt_id='a', cell_id='cell', model='model', family='C')]
        events = [dict(kind='queue', timestamp=0, data=dict(cells=cells)),
                  dict(kind='transition', timestamp=10, data=dict(attempt_id='a', state='running')),
                  dict(kind='transition', timestamp=15, data=dict(attempt_id='a', state='running')),
                  dict(kind='provisional', timestamp=70, data=dict(attempt_id='a')),
                  dict(kind='retry', timestamp=80, data=dict(attempt_id='b', cell_id='cell')),
                  dict(kind='transition', timestamp=90, data=dict(attempt_id='b', state='running'))]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'journal.jsonl'
            path.write_text('\n'.join(map(json.dumps, events)) + '\n{')
            timing = page.journal_times(path, now=210)[('model', 'C')]
        self.assertEqual(timing['total'], 180)
        self.assertEqual(timing['median'], 60)
        self.assertEqual(timing['levels'], 1)
        self.assertTrue(timing['running'])

    def test_duration_units_and_family_summary(self):
        self.assertEqual(page._duration(1794), '29.9 min')
        self.assertEqual(page._duration(3600), '1.0 h')
        self.assertEqual(page._duration(58680), '16.3 h')
        records = {family: [dict(status='pass', note=f'{letter}{i} replicate 1')
                           for i in range(1, 17)]
                   for family, letter in [('planning', 'P'), ('coding', 'C')]}
        cells, _ = page._family_cells(records, False, times={
            'planning': dict(total=1794), 'coding': dict(total=58680)})
        self.assertIn('16/16 done · 16 passed · score 16/16 · 29.9 min', cells[0])
        self.assertIn('16.3 h', cells[1])
        records['coding'][-1]['status'] = 'running'
        cells, _ = page._family_cells(records, False, times={'coding': dict(total=180, running=True)})
        self.assertIn('3.0 min (live)', cells[1])
        cells, _ = page._family_cells({'coding': [dict(status='pass', score=8, seconds=120)]}, False)
        self.assertIn('2.0 min', cells[1])

    def test_check_old_outcome_uses_regrade_evidence(self):
        model = 'mlx-community/gemma-4-31b-it-4bit'
        old = dict(model=model, family='C', level=1, status='model_failure', reason='ValueError')
        current = dict(old, seconds=120)
        def load(path):
            if path.name == 'repeat-pilot-regrade-20261202.json':
                return {model: {'1': 'model_failure', '2': 'pass'}}
            if path.name == 'summary.json':
                return {'cells': [dict(model=model, level=i, trial=f'trial-{i}') for i in (1, 2)]}
            if path.parent.name == 'trial-1':
                return {'grading': dict(passed_clauses=3, clause_results={str(i): i < 3 for i in range(6)},
                                        failed_tests=['C01', 'C04', 'C05'])}
            return {'grading': dict(passed_clauses=6, clause_results={str(i): True for i in range(6)})}
        with patch.object(page, '_load', side_effect=load):
            text, _ = page.check_section([current], [old])
            corrected = page.regraded_pilot([dict(old, level=2), dict(old, family='P')])
        before = text.split('<td>done</td><td>')[1].split('</td>')[0]
        self.assertIn('model_failure — behaviour failure: 3/6 clauses', before)
        self.assertIn('C01, C04, C05', before)
        self.assertNotIn('ValueError', before)
        self.assertEqual(corrected[0]['status'], 'pass')
        self.assertIn('6/6 clauses', corrected[0]['reason'])
        self.assertEqual(corrected[1]['reason'], 'ValueError')
        self.assertEqual(old['reason'], 'ValueError')

    def test_render_short_names_setup_and_both_round_clocks(self):
        model = page.MODELS[0][1]
        control = page.CONTROLS[0][1]
        records = {family: [dict(status='pass', note=f'{letter}{i} replicate 1') for i in range(1, 17)]
                   for family, letter in [('planning', 'P'), ('coding', 'C')]}
        state = dict(pilot={model: records}, scored={model: records, control: records},
                     tuning={model: dict(setup=dict(context=dict(context_length=8192)))},
                     steps={'pilot': dict(status='done'), 'scored round': dict(status='running')},
                     now=dict(step='scored round'))
        clocks = {'pilot': {(model, 'P'): dict(total=60), (model, 'C'): dict(total=120)},
                  'scored round': {(m, f): dict(total=180) for m in (model, control) for f in ('P', 'C')}}
        with patch.object(page, '_load', side_effect=lambda p: state if p.name == 'site-state.json' else {}), \
                patch.object(page, 'gate_cells', return_value=({}, {page.MODELS[1][1]: dict(verdict='out')})), \
                patch.object(page, 'run_cells', return_value=[]), \
                patch.object(page, 'result_times', return_value=clocks), \
                patch.object(page, '_timing_table', return_value=''):
            text = page.render()
        for short, full in page.MODELS + page.CONTROLS:
            self.assertIn(f'<b>{short}</b>', text)
            if short != full:
                self.assertNotIn(full, text)
        self.assertNotIn('Setup:', text)
        self.assertIn('context 8K', text)
        self.assertIn('score 16/16 · 1.0 min', text)
        self.assertIn('score 16/16 · 2.0 min', text)
        self.assertEqual(text.count('score 16/16 · 3.0 min'), 4)

    def test_result_times_do_not_use_check_journal(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            scored = root / 'scored-round-20261203' / 'journal.jsonl'
            scored.parent.mkdir()
            scored.touch()
            with patch.object(page, 'ARTIFACTS', root), patch.object(page, 'journal_times', return_value={}) as timing:
                page.result_times(dict(now=dict(step='cell-end check'), journal=str(root / page.CHECK / 'journal.jsonl')))
            self.assertEqual([call.args[0] for call in timing.call_args_list],
                             [root / page.PILOT / 'journal.jsonl', scored])
