"""Page-only regressions: pilot isolation, durable cell clocks and check state."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from comparison import page


class PageTests(unittest.TestCase):
    def setUp(self):
        self.command = ''
        command = patch.object(page.subprocess, 'check_output', side_effect=lambda *a, **k: self.command)
        command.start()
        self.addCleanup(command.stop)
        events = tempfile.TemporaryDirectory()
        self.addCleanup(events.cleanup)
        self.events = Path(events.name) / 'events.jsonl'
        supervisor = patch.object(page, 'SUPERVISOR_EVENTS', self.events)
        supervisor.start()
        self.addCleanup(supervisor.stop)

    def test_operations_work_without_runner(self):
        for now in ('Hermes working: retune inkling-2-mini through the shim',
                    'Sponsor reviewing inkling-2-mini', 'Waiting on the cap'):
            with self.subTest(now=now), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                updated = '2026-12-15T14:16:45-08:00'
                (root / 'ops-status.json').write_text(json.dumps(dict(now=now, updated=updated)))
                # An earlier end must not hide a restarted supervisor's current step.
                self.events.write_text('\n'.join(json.dumps(event) for event in (
                    dict(event='end', status='done'), dict(event='step', status='running'))))
                for pid in (None, '0'):
                    if pid is not None:
                        (root / 'runner.pid').write_text(pid)
                    with patch.object(page, 'ARTIFACTS', root):
                        text = page.render()
                    self.assertIn(f'<b>Running now:</b> {now} ({page._when(updated)})', text)
                    self.assertNotIn('nothing is running', text)

    def test_ended_supervisor_without_runner(self):
        for status in ('done', 'failed'):
            with self.subTest(status=status), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root / 'runner.pid').write_text('0')
                (root / 'ops-status.json').write_text(json.dumps(dict(
                    now='Hermes working: retune inkling-2-mini', updated='2026-12-15T14:16:45-08:00')))
                self.events.write_text('\n'.join(json.dumps(event) for event in (
                    dict(event='step', status='running'), dict(event='end', status=status))))
                with patch.object(page, 'ARTIFACTS', root):
                    text = page.render()
                self.assertIn('<b>Running now:</b> nothing is running', text)
                self.assertNotIn('Hermes working:', text)

    def test_durable_cell_clock_and_separate_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            run = root / 'arbitrary-check'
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
                result = page.run_cells('arbitrary-check', now=150)
            self.assertEqual([c['status'] for c in result], ['pass', 'running', 'queued'])
            self.assertEqual(result[1]['seconds'], 120)
            html, active = page.check_section(result, result)
            self.assertIn('1 of 3 done', html)
            self.assertIn('pass_on_change', html)
            self.assertIn('2.0 min', active or '')
            self.assertEqual(html.count('data-state='), 3)

    def test_stored_regrade_overrides_journal_without_changing_clock(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            run = root / 'scored-example'
            trial = run / 'trial-0000'
            trial.mkdir(parents=True)
            cell = dict(attempt_id='a', cell_id='a', model='model',
                        family='C', level=1, replicate=2)
            (run / 'manifest.json').write_text(json.dumps({'cells': [cell]}))
            events = [dict(kind='transition', timestamp=10,
                           data=dict(attempt_id='a', state='running')),
                      dict(kind='provisional', timestamp=20,
                           data=dict(attempt_id='a', outcome='model_failure', evidence=str(trial)))]
            (run / 'journal.jsonl').write_text('\n'.join(map(json.dumps, events)))
            classification = trial / 'classification.json'
            classification.write_text(json.dumps(dict(status='pass')))
            with patch.object(page, 'ARTIFACTS', root):
                self.assertEqual(page.run_cells(run.name)[0]['status'], 'model_failure')
                classification.write_text(json.dumps(dict(status='pass', regraded='message-insensitive check')))
                result = page.run_cells(run.name)[0]
            self.assertEqual(result['status'], 'pass')
            self.assertEqual(result['seconds'], 10)
            self.assertIn('message-insensitive', result['reason'])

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
                patch.object(page, 'discover_runs', return_value=[]), \
                patch.object(page, 'stage_runs', return_value=[]), \
                patch.object(page, 'result_times', return_value=clocks), \
                patch.object(page, '_timing_table', return_value=''):
            text = page.render()
        for short, full in page.MODELS + page.CONTROLS:
            self.assertIn(f'<b>{short}</b>', text)
            if short != full:
                self.assertNotIn(full, text)
        self.assertNotRegex(text.lower(), r'<meta\b[^>]*http-equiv\s*=\s*[\'\"]?refresh\b')
        self.assertNotIn('Setup:', text)
        self.assertIn('context 8K', text)
        self.assertIn('score 16/16 · 1.0 min', text)
        self.assertIn('score 16/16 · 2.0 min', text)
        self.assertEqual(text.count('score 16/16 · 3.0 min'), 4)

    def test_result_times_do_not_use_check_journal(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pilot = root / 'a' / 'journal.jsonl'
            scored = root / 'b' / 'journal.jsonl'
            runs = [dict(kind=kind, root=path.parent) for kind, path in
                    [('pilot', pilot), ('check', root / 'c' / 'journal.jsonl'), ('scored', scored)]]
            with patch.object(page, 'journal_times', return_value={}) as timing:
                page.result_times({}, runs)
            self.assertEqual([call.args[0] for call in timing.call_args_list], [pilot, scored])

    def make_run(self, root, name, cells, done=0, active=False, outcome='pass', **manifest):
        run = root / name
        run.mkdir()
        (run / 'manifest.json').write_text(json.dumps(dict(cells=cells, **manifest)))
        events = [dict(kind='queue', timestamp=1, data=dict(cells=cells))]
        for index, cell in enumerate(cells[:done + int(active)]):
            events.append(dict(kind='transition', timestamp=10 + index * 120,
                               data=dict(attempt_id=cell['attempt_id'], state='running')))
            if index < done:
                events.append(dict(kind='provisional', timestamp=70 + index * 120,
                                   data=dict(attempt_id=cell['attempt_id'], outcome=outcome)))
        (run / 'journal.jsonl').write_text('\n'.join(map(json.dumps, events)) + '\n{')
        self.command = f'python -m comparison.runner {run}'
        return run

    def scored_cells(self):
        models = [full for _, full in page.MODELS[:4]] + [full for _, full in page.CONTROLS]
        return [dict(cell_id=f'{model}:{family}:{level}:{rep}',
                     attempt_id=f'{model}:{family}:{level}:{rep}:1', model=model,
                     family=family, level=level, replicate=rep)
                for rep in range(1, 4) for model in models for family in ('P', 'C')
                for level in range(1, 17)]

    def test_round_merges_576_cells_and_ten_rerun_attempts(self):
        import os
        for done in (0, 10):
            with self.subTest(done=done), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                cells = [dict(c, round='original') for c in self.scored_cells()]
                original = self.make_run(root, 'original', cells, done=576, scored=True)
                rerun = [dict(c, attempt_id=c['attempt_id'] + ':rerun') for c in cells[:10]]
                self.make_run(root, 'rerun', rerun, done=done, active=not done,
                              outcome='model_failure', scored=True)
                os.utime(original / 'manifest.json', (1, 1))
                (root / 'runner.pid').write_text(str(os.getpid()))
                with patch.object(page, 'ARTIFACTS', root), \
                        patch.object(page, 'gate_cells', return_value=({}, {})):
                    merged = page.round_runs(page.discover_runs())
                    text = page.render()
                self.assertEqual(len(merged), 1)
                actual = {c['cell_id']: c for c in merged[0]['cells']}
                self.assertEqual(len(actual), 576)
                self.assertEqual(sum(c['attempt_id'].endswith(':rerun') for c in actual.values()), 10)
                for cell in cells[10:]:
                    self.assertEqual(actual[cell['cell_id']]['status'], 'pass')
                    self.assertEqual(actual[cell['cell_id']]['attempt_id'], cell['attempt_id'])
                self.assertEqual(text.split('<div class=wrap><table>')[1].split('</table>')[0].count("title='level"), 576)
                if done:
                    self.assertEqual(sum(c['status'] == 'model_failure' for c in actual.values()), 10)
                    self.assertIn('48/48 done · 38 passed', text)
                    self.assertIn('10 of 10 done', text)
                else:
                    self.assertIn('0 of 10 done', text)
                    self.assertEqual(text.count("superseded: pass'>"), 10)
                    self.assertIn('running; superseded: pass', text)

    def test_nested_runs_bind_artifacts_and_merge_scored_cells(self):
        import os
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            model = 'qwen4:35b-a3b-nvfp4'
            cells = [dict(cell_id=f'scored-20261202T1858:{model}:{f}{level}:{rep}',
                          attempt_id=f'{f}{level}:{rep}:1', model=model, family=f,
                          level=level, replicate=rep, round='scored-20261202T1858')
                     for rep in range(1, 4) for f in ('P', 'C') for level in range(1, 17)]
            old = self.make_run(root, 'old', cells, done=96, scored=True)
            (old / 'setups.json').write_text(json.dumps({model: dict(setup=dict(
                thinking=dict(request_overrides=dict(reasoning_effort='none'))))}))
            os.utime(old / 'manifest.json', (1, 1))
            for parent in ('pilot-shim', 'scored-shim', 'smoke-shim'):
                (root / parent).mkdir()
            pilot_cells = [dict(c, round='run', cell_id=str(c['cell_id']).replace(
                'scored-20261202T1858', 'run')) for c in cells[:32]]
            prior_model = page.MODELS[0][1]
            prior = self.make_run(root, 'prior-pilot', [dict(c, model=prior_model)
                                  for c in pilot_cells], done=32, smoke=False)
            os.utime(prior / 'manifest.json', (1, 1))
            smoke = self.make_run(root, 'smoke-shim/run', pilot_cells[:2], done=2, smoke=True)
            os.utime(smoke / 'manifest.json', (2, 2))
            pilot = self.make_run(root, 'pilot-shim/run', pilot_cells, done=28, smoke=False)
            with (pilot / 'journal.jsonl').open('a') as out:
                out.write('\n')
                for cell in pilot_cells[28:]:
                    out.write(json.dumps(dict(kind='provisional', timestamp=4000,
                        data=dict(attempt_id=cell['attempt_id'], outcome='model_failure'))) + '\n')
            os.utime(pilot / 'manifest.json', (3, 3))
            scored = self.make_run(root, 'scored-shim/run', cells, done=3, active=True, scored=True)
            os.utime(scored / 'manifest.json', (4, 4))
            setup = {model: dict(route=dict(shim='comparison.qwen4_shim'), setup=dict(
                thinking=dict(request_overrides=dict(extra_body=dict(think='xhigh')))))}
            (scored / 'setups.json').write_text(json.dumps(setup))
            (root / 'runner.pid').write_text(str(os.getpid()))
            # An unrelated run also named run must not match by basename or prefix.
            self.command = f'python -m comparison.qwen4_pilot --artifacts "{root / "scored-shim"}" --scored'
            with patch.object(page, 'ARTIFACTS', root):
                discovered = page.discover_runs()
                bound = page.runner_run(discovered)
                self.assertIsNotNone(bound)
                assert bound is not None
                self.assertEqual(bound['name'], 'scored-shim/run')
                merged = page.round_runs(discovered)
                scored_round = next(r for r in merged if r['kind'] == 'scored')
                self.assertEqual(len(scored_round['cells']), 96)
                self.assertTrue(all(c['source'] == scored for c in scored_round['cells']))
                self.assertEqual(sum(c['status'] == 'queued' for c in scored_round['cells']), 92)
                text = page.render()
                self.command = f'python --artifacts={root / "scored-shim-other"}'
                self.assertIsNone(page.runner_run(discovered))
            self.assertIn('scored round scored-shim/run: Qwen4, Planning level 4', text)
            self.assertIn('elapsed; 3 of 96 done', text)
            self.assertIn('thinking on', text)
            self.assertIn('through the shim', text)
            self.assertIn('earlier thinking-off scores are superseded', text)
            row = text.split('<b>Qwen4</b>', 1)[1].split('</tr>', 1)[0]
            self.assertIn('16/16 done · 16 passed', row)
            self.assertIn('16/16 done · 12 passed', row)
            self.assertIn('pilot-shim/run', text)
            prior_row = text.split(f'<b>{page.MODELS[0][0]}</b>', 1)[1].split('</tr>', 1)[0]
            self.assertIn('16/16 done · 16 passed', prior_row)

    def test_subjects_come_from_brief_and_unrun_subject_is_queued(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'BRIEF.md').write_text(
                '## Subjects\n\n| Model | Engine |\n|---|---|\n'
                '| qwen4:35b-a3b-nvfp4 | Ollama |\n| brand-new | MLX |\n\n## Other\n')
            with patch.object(page, 'REPO', root), patch.object(page, 'ARTIFACTS', root):
                text = page.render()
            self.assertIn('<b>Qwen4</b><div class=note>queued</div>', text)
            self.assertIn('<b>Brand-new</b><div class=note>queued</div>', text)
            self.assertNotIn('<b>Laguna-S-2.1</b>', text)

    def test_fixture_regrade_classification_overrides_journal(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cells = [dict(c, round='round') for c in self.scored_cells()[:1]]
            run = self.make_run(root, 'round', cells, done=1, scored=True)
            trial = run / 'trial-0000'
            trial.mkdir()
            (trial / 'classification.json').write_text(json.dumps(dict(
                status='model_failure', fixture_regrade={'output': 'offline-regrade.json'})))
            with patch.object(page, 'ARTIFACTS', root):
                result = page.run_cells('round')[0]
                text = page.render()
            self.assertEqual(result['status'], 'model_failure')
            self.assertEqual(result['seconds'], 60)
            self.assertIn('1/1 done · 0 passed', text)

    def test_live_scored_run_ignores_stale_page_state_and_older_scored(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cells = self.scored_cells()
            self.make_run(root, 'old', cells, done=len(cells), scored=True)
            run = self.make_run(root, 'unrelated-name', cells, done=31, active=True, scored=True)
            import os
            os.utime(root / 'old' / 'manifest.json', (1, 1))
            (root / 'runner.pid').write_text(str(os.getpid()))
            (root / 'site-state.json').write_text(json.dumps(dict(
                now=dict(step='pilot'), steps={'pilot': dict(status='running', note='obsolete note')})))
            (root / 'ops-status.json').write_text(json.dumps(dict(now='obsolete now', next='obsolete next')))
            (run / 'setups.json').write_text(json.dumps({cells[0]['model']: dict(
                setup=dict(context=dict(context_length=8192)))}))
            with patch.object(page, 'ARTIFACTS', root):
                text = page.render()
            self.assertIn("class='running'>● scored round", text)
            self.assertIn('scored round unrelated-name: Laguna-S-2.1, Coding level 16, replicate 1', text)
            self.assertRegex(text, r'elapsed; 31 of 576 done; run 1 of 3')
            self.assertIn('16/48 done · 16 passed', text)
            self.assertIn('run 1: 15/16 done · 15 passed · score 15/16 so far', text)
            self.assertIn('run 2: 0/16 done', text)
            self.assertIn('C16 replicate 1', text)
            self.assertIn('elapsed (live)', text)
            self.assertIn('context 8K', text)
            self.assertNotIn('obsolete', text)
            self.assertIn('<b>Next:</b> findings', text)

    def test_finished_scored_run_and_dead_pid(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cells = self.scored_cells()
            self.make_run(root, 'finished', cells, done=len(cells), scored=True)
            (root / 'runner.pid').write_text('0')
            with patch.object(page, 'ARTIFACTS', root):
                text = page.render()
            self.assertIn("class='done'>✓ scored round", text)
            self.assertIn('<b>Running now:</b> operations status unavailable', text)
            self.assertIn('<b>Last finished:</b> scored round', text)
            self.assertIn('run 3: 16/16 done · 16 passed · score 16/16', text)
            self.assertNotIn('elapsed (live)', text)

    def test_dead_runner_does_not_claim_live_cell_or_complete_partial_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.make_run(root, 'partial', self.scored_cells(), done=1, active=True, scored=True)
            (root / 'runner.pid').write_text('0')
            with patch.object(page, 'ARTIFACTS', root):
                text = page.render()
            self.assertIn('<b>Running now:</b> operations status unavailable', text)
            self.assertNotIn("class='running'>● scored round", text)
            self.assertNotIn('elapsed (live)', text)
            self.assertNotIn("class='fam runcell'", text)

    def test_live_tuning_and_gate_from_incremental_journals(self):
        import os
        for kind in ('tuning', 'gate'):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                model = 'qwen4:35b-a3b-nvfp4'
                cells = [dict(cell_id=f'search-{i}-planning-small', attempt_id=f'a{i}',
                              model=model, family='planning-small' if kind == 'tuning' else 'gate',
                              level=0, replicate=1, round='tuning' if kind == 'tuning' else 'initial-gate')
                         for i in range(2)]
                run = self.make_run(root, 'arbitrary-stage', cells, done=1, active=True)
                if kind == 'tuning':
                    (run / 'manifest.json').write_text(json.dumps(dict(routes={model: dict(setup_count=6)})))
                    (run / 'progress.json').write_text(json.dumps(dict(subjects={model: dict(
                        done=0, total=28, running=True, setup={'context': {'context_length': 65536}})})))
                else:
                    (run / 'manifest.json').unlink()
                (root / 'runner.pid').write_text(str(os.getpid()))
                (run / 'gate-summary.json').write_text(json.dumps({model: dict(
                    gate='eligible', tokens_per_second=75.1267)}))
                # A newer completed ladder must not steal the PID's live banner.
                self.make_run(root, 'newer-decoy', self.scored_cells(), done=576, scored=True)
                self.command = f'python {root}/run-{run.name}.py --run'
                read_cells = page.run_cells
                with patch.object(page, 'ARTIFACTS', root), \
                        patch.object(page, 'run_cells', side_effect=lambda name: read_cells(name, now=370)):
                    text = page.render()
                banner = text.split('<b>Running now:</b> ')[1].split('</div>')[0]
                self.assertIn('arbitrary-stage: Qwen4, search-1-planning-small', banner)
                self.assertIn('4.0 min elapsed', banner)
                self.assertIn(f'1 of {28 if kind == "tuning" else 2} done', banner)
                self.assertIn('tuning' if kind == 'tuning' else 'initial gate', banner)
                row = text.split('<b>Qwen4</b>')[1].split('</tr>')[0]
                self.assertIn('75.1 tok/s', row)
                self.assertIn('75.1 tok/s · in', row)
                self.assertIn('<b>passed</b>', row)
                if kind == 'tuning':
                    self.assertIn('<td class=run><b>1/28 runs</b>', row)
                    self.assertNotIn('setup chosen', row)
                self.command = 'python unrelated.py'
                with patch.object(page, 'ARTIFACTS', root):
                    self.assertIn('<b>Running now:</b> operations status unavailable', page.render())

    def test_legacy_pilot_and_subset_check_discovered_without_run_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cells = self.scored_cells()[:32]
            pilot = self.make_run(root, 'first', cells, done=len(cells), smoke=False)
            self.make_run(root, 'second', cells[:2], done=1, active=True, smoke=False)
            import os
            os.utime(pilot / 'manifest.json', (1, 1))
            (root / 'runner.pid').write_text(str(os.getpid()))
            with patch.object(page, 'ARTIFACTS', root):
                text = page.render()
            self.assertIn("class='done'>✓ pilot", text)
            self.assertIn("class='running'>● cell-end check", text)
            self.assertIn('cell-end check second: Laguna-S-2.1, Planning level 2, replicate 1', text)
            self.assertIn('<b>Next:</b> scored round', text)
            self.assertIn('<b>Last finished:</b> pilot', text)
            self.assertIn('16/16 done', text)
