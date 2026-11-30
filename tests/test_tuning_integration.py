"""Tuning roster, bootstrap budgets and the sponsor page contract."""
from contextlib import ExitStack
import json
import sys
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from comparison.isolation import TestFault
from comparison.runner import SUBJECTS, Watchdog, monitor_process
from comparison.site_state import update_site
from comparison.tuning import ELIGIBLE, Tuning, GENERATION_CEILING, plan_reference, planning_fixture


class TuningIntegrationTests(unittest.TestCase):
    def test_fake_worker_without_usage_is_graded_normally(self):
        from comparison.runtime import MeasuredStream, Recorder
        from comparison.tuning import classify_worker, dump
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            recorder = Recorder(root, generation_ceiling=100)
            class Chunk:
                def model_dump(self):
                    return {'choices': [{'delta': {'content': 'x'}}]}
            list(MeasuredStream(iter([Chunk()] * 5), recorder, 1, time.monotonic()))
            self.assertEqual(recorder.request_budget({})['max_tokens'], 95)
            fixture = planning_fixture('planning-small')
            (root / 'collected').mkdir()
            dump(root / 'collected/plan.json', plan_reference(fixture))
            dump(root / 'worker-result.json', {'status': 'completed', 'samples': recorder.samples})
            self.assertEqual(classify_worker(root, fixture, 100), ('pass', 5, False))
            summary = json.loads((root / 'grading-summary.json').read_text())
            self.assertEqual(summary['usage_source'], 'streamed')

    def test_raised_trial_fault_continues_and_retries_once_at_end(self):
        from comparison.tuning import CELLS
        for repeat_fault in (False, True):
            with self.subTest(repeat_fault=repeat_fault), tempfile.TemporaryDirectory() as folder, ExitStack() as stack:
                root = Path(folder)
                tuning = Tuning(root, {'routes': {m: {'options': {}} for m in ELIGIBLE}})
                stack.enter_context(patch('comparison.tuning.validate_corpus'))
                stack.enter_context(patch('comparison.tuning.candidates', return_value=[{}]))
                stack.enter_context(patch('comparison.gates.controller'))
                stack.enter_context(patch('comparison.gates.telemetry', side_effect=lambda p, n, m:
                    {'engine': 'ollama' if m in ('inkling-2-mini', 'qwen3.8-flash-next:125b-mlx') else 'mlx'}))
                stack.enter_context(patch.object(tuning, 'notice'))
                stack.enter_context(patch.object(tuning, 'speed', return_value=20))
                seen = []
                def trial(model, index, cell, setup, route, completed, holdout=False):
                    seen.append((model, cell, holdout))
                    if model == ELIGIBLE[0] and cell == CELLS[0] and not holdout:
                        if repeat_fault or seen.count((model, cell, holdout)) == 1:
                            raise TestFault('injected trial fault')
                    row = dict(model=model, candidate=index, cell=cell, holdout=holdout,
                               outcome='pass', evidence=str(root), aggregate_tokens=5)
                    tuning.trials.append(row)
                    return row
                stack.enter_context(patch.object(tuning, 'trial', side_effect=trial))
                tuning.run()
                self.assertEqual(seen[1], (ELIGIBLE[0], CELLS[1], False))
                self.assertEqual(seen[-1], (ELIGIBLE[0], CELLS[0], False))
                self.assertEqual(seen.count(seen[0]), 2)
                row = next(r for r in tuning.trials if r['model'] == ELIGIBLE[0] and r['cell'] == CELLS[0])
                self.assertEqual(row['outcome'], 'test_fault' if repeat_fault else 'pass')
                self.assertFalse(tuning.runner.state()['paused'])
                self.assertIn(ELIGIBLE[-1], tuning.frozen)

    def test_trial_monitor_terminal_contract(self):
        cases = (
            ('normal_exit', None, True, 0, 'pass'),
            ('inactivity', 'inactivity', True, 0, 'test_fault'),
            ('repeated_noop', 'repeated_noop', True, 0, 'model_failure'),
            ('generation_ceiling', 'generation_ceiling', True, 0, 'model_failure'),
            ('unhealthy_route', 'inactivity', False, 0, 'test_fault'),
            ('worker_exit', None, True, 7, 'test_fault'),
        )
        for name, trigger, healthy, exitcode, outcome in cases:
            with self.subTest(path=name), tempfile.TemporaryDirectory() as folder, ExitStack() as stack:
                root = Path(folder)
                model, cell = ELIGIBLE[0], 'planning-small'
                tuning = Tuning(root, {})  # Fresh journal/runner for every terminal path.
                route = {'hard_limit': None}
                completed, observed, started = {cell: []}, [], []
                def watchdog(cap):
                    watch = Watchdog(cap)
                    stack.enter_context(patch.object(watch, 'observe', return_value=trigger))
                    return watch
                def worker(command, cwd, logfile, runner, attempt, watch, progress, health, **kwargs):
                    trial_root = logfile.parent
                    started.append(attempt)
                    # A tiny fake worker produces real classifier inputs; no inference.
                    answer = plan_reference(planning_fixture(cell))
                    script = (
                        'import json,pathlib,time; '
                        f'p=pathlib.Path({str(trial_root)!r}); '
                        '(p/"collected").mkdir(); '
                        f'(p/"collected/plan.json").write_text({json.dumps(answer)!r}); '
                        '(p/"worker-result.json").write_text(json.dumps({"status":"completed",'
                        '"samples":[{"complete":True,"usage":{"completion_tokens":5}}]})); '
                        f'time.sleep({2 if trigger else 0.1}); raise SystemExit({exitcode})'
                    )
                    result = monitor_process([sys.executable, '-c', script], cwd, logfile,
                                             runner, attempt, watch, progress, health, poll=0.01)
                    observed.append(result)
                    return result
                identity = {'pid': 123, 'engine': 'mlx'}
                stack.enter_context(patch('comparison.tuning.Watchdog', side_effect=watchdog))
                stack.enter_context(patch('comparison.tuning.monitor_process', side_effect=worker))
                stack.enter_context(patch('comparison.gates.telemetry',
                                         side_effect=lambda *args: identity if healthy or args[1] != 'stall-health'
                                         else {'pid': 456, 'engine': 'mlx'}))
                stack.enter_context(patch.object(tuning, 'notice'))
                for index in range(2):
                    tuning.trial(model, index, cell, {}, route, completed)
                self.assertEqual(len(started), 2)
                self.assertEqual(len(tuning.trials), len(started))
                for row, result in zip(tuning.trials, observed):
                    self.assertEqual(set(result), {'outcome', 'reason', 'returncode'})
                    self.assertEqual(result['outcome'], outcome)
                    self.assertEqual(result['reason'], trigger or name)
                    self.assertEqual(row['outcome'], outcome)
                    recorded = tuning.runner.state()['attempts'][row['attempt']]
                    self.assertEqual(recorded['outcome'], outcome)
                    self.assertEqual(recorded['provisional']['reason'], result['reason'])
                    self.assertEqual(json.loads((Path(row['evidence']) / 'classification.json').read_text()), row)
                self.assertEqual(json.loads((root / 'trials.json').read_text()), tuning.trials)
                self.assertEqual(completed[cell], [5, 5] if outcome == 'pass' else [])

    def test_failed_holdout_keeps_setup_and_continues_other_models(self):
        from comparison.tuning import CELLS
        with tempfile.TemporaryDirectory() as folder, ExitStack() as stack:
            root = Path(folder)
            tuning = Tuning(root, {'routes': {m: {'options': {}} for m in ELIGIBLE}})
            stack.enter_context(patch('comparison.tuning.validate_corpus'))
            stack.enter_context(patch('comparison.tuning.candidates', return_value=[{}]))
            stack.enter_context(patch('comparison.gates.controller'))
            stack.enter_context(patch('comparison.gates.telemetry', side_effect=lambda p, n, m:
                {'engine': 'ollama' if m in ('inkling-2-mini', 'qwen3.8-flash-next:125b-mlx') else 'mlx'}))
            stack.enter_context(patch.object(tuning, 'notice'))
            stack.enter_context(patch.object(tuning, 'speed', return_value=20))
            seen = []
            def trial(model, index, cell, setup, route, completed, holdout=False):
                seen.append((model, cell, holdout))
                return dict(candidate=index, cell=cell, holdout=holdout,
                            outcome='model_failure' if holdout and model == ELIGIBLE[0] else 'pass',
                            evidence=str(root))
            stack.enter_context(patch.object(tuning, 'trial', side_effect=trial))
            stale = dict(model=ELIGIBLE[0], candidate=1, cell='planning-small', holdout=True)
            tuning.trials.append(stale)
            tuning.carried[tuning.trial_key(stale)] = stale
            tuning.progress[ELIGIBLE[0]].update(done=1, carried=1)
            tuning.run()
            self.assertNotIn(stale, tuning.trials)
            self.assertEqual(tuning.progress[ELIGIBLE[0]]['rerun'], 4)
            self.assertEqual(tuning.progress[ELIGIBLE[0]]['carried'], 0)
            self.assertEqual(len(seen), len(ELIGIBLE) * len(CELLS) * 2)
            self.assertEqual(tuning.frozen[ELIGIBLE[0]]['status'], 'inconclusive')
            self.assertEqual(tuning.frozen[ELIGIBLE[0]]['setup'], {})
            self.assertIn('inconclusive', tuning.progress[ELIGIBLE[0]]['note'])
            self.assertEqual(tuning.frozen[ELIGIBLE[-1]]['status'], 'frozen')
            with patch('comparison.site_state.update_site') as update:
                tuning.site()
            self.assertIn('inconclusive', update.call_args.kwargs['tuning'][ELIGIBLE[0]]['note'])

    def test_carry_reuses_every_finished_non_fault_result(self):
        from comparison.tuning import dump
        with tempfile.TemporaryDirectory() as folder, ExitStack() as stack:
            root = Path(folder)
            source, dest = root / 'old', root / 'new'
            source.mkdir()
            dest.mkdir()
            manifest = {'routes': {m: {'options': {}} for m in ELIGIBLE}}
            dump(source / 'manifest.json', manifest)
            model = ELIGIBLE[0]
            rows = []
            for i, (outcome, reason) in enumerate((('pass', 'normal_exit'),
                    ('model_failure', 'normal_exit'), ('model_failure', 'length'),
                    ('model_failure', 'inactivity'))):
                evidence = source / str(i)
                evidence.mkdir()
                dump(evidence / 'config.json', {'model': model, 'tuning_setup': {}})
                rows.append(dict(model=model, candidate=i, cell='planning-small', holdout=False,
                                 outcome=outcome, reason=reason, evidence=str(evidence),
                                 attempt=str(evidence) + ':1', aggregate_tokens=5))
            dump(source / 'trials.json', rows)
            # The latest classification looks finished, but its ancestor was cut.
            history = root / 'tuning-older'
            history.mkdir()
            dump(history / 'manifest.json', manifest)
            ancestor = history / 'trial'
            ancestor.mkdir()
            (ancestor / 'worker.log').write_text('aggregate tuning generation ceiling\n')
            dump(history / 'trials.json', [dict(rows[-1], evidence=str(ancestor))])
            stack.enter_context(patch('comparison.tuning.external', side_effect=lambda p: p))
            stack.enter_context(patch('comparison.tuning.candidates', return_value=[{}] * 4))
            tuning = Tuning(dest, manifest)
            tuning.carry(source)
            self.assertEqual(len(tuning.carried), 4)
            self.assertEqual(tuning.reruns, set())
            self.assertEqual(tuning.progress[model]['carried'], 4)
            self.assertEqual(tuning.progress[model]['rerun'], 0)
            completed = {'planning-small': []}
            self.assertEqual(tuning.trial(model, 0, 'planning-small', {}, {}, completed)['outcome'], 'pass')
            self.assertEqual(completed['planning-small'], [5])

    def test_fixed_ceiling_stops_worker_and_continues(self):
        with tempfile.TemporaryDirectory() as folder, ExitStack() as stack:
            root = Path(folder)
            tuning = Tuning(root, {})
            model, cell = ELIGIBLE[0], 'planning-small'
            identity = {'pid': 123, 'engine': 'mlx'}
            stack.enter_context(patch('comparison.gates.telemetry', return_value=identity))
            stack.enter_context(patch.object(tuning, 'notice'))
            results = []
            def worker(command, cwd, logfile, runner, attempt, watch, progress, health, **kwargs):
                self.assertEqual(watch.ceiling, GENERATION_CEILING)
                result = monitor_process(
                    [sys.executable, '-c', 'import time; time.sleep(60)'], cwd, logfile,
                    runner, attempt, watch,
                    lambda: {'phase': 'running', 'counters': {'generated_tokens': 100001}},
                    health, poll=0.01)
                results.append(result)
                return result
            stack.enter_context(patch('comparison.tuning.monitor_process', side_effect=worker))
            for index in range(2):
                row = tuning.trial(model, index, cell, {}, {'hard_limit': 12}, {cell: []})
                self.assertEqual((row['outcome'], row['reason']),
                                 ('model_failure', 'generation_ceiling'))
                state = tuning.runner.state()['attempts'][row['attempt']]
                self.assertEqual(state['outcome'], 'model_failure')
                self.assertEqual(state['provisional']['reason'], 'generation_ceiling')
                self.assertEqual(json.loads((Path(row['evidence']) / 'classification.json').read_text()), row)
            self.assertEqual(len(results), 2)
            self.assertTrue(all(result['returncode'] != 0 for result in results))
            self.assertEqual(json.loads((root / 'trials.json').read_text()), tuning.trials)

    def test_six_subjects_and_page_records(self):
        self.assertEqual(set(ELIGIBLE), set(SUBJECTS))
        self.assertEqual(len(ELIGIBLE), 6)
        self.assertIn('qwen3.8-flash-next:125b-mlx', ELIGIBLE)
        with tempfile.TemporaryDirectory() as folder:
            controller = Tuning(Path(folder), {'routes': {m: {} for m in ELIGIBLE}})
            controller.current = {'model': ELIGIBLE[0], 'attempt': 'first trial'}
            controller.progress[ELIGIBLE[0]]['running'] = True
            with patch('comparison.site_state.update_site') as update:
                controller.site()
        state = update.call_args.kwargs['tuning']
        self.assertEqual(len(state), 6)
        self.assertEqual(sum(r['running'] for r in state.values()), 1)
        self.assertTrue(all(r['total'] == 28 and r['done'] == 0 for r in state.values()))
        self.assertEqual(update.call_args.args[:2], ('tuning', 'running'))

    def test_atomic_state_renders_each_change(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            with patch('comparison.site_state.subprocess.run') as render:
                update_site('initial gate', 'complete', 'gate done', root=root)
                update_site('tuning', 'running', 'first trial', root=root,
                            tuning={'model': {'done': 0, 'total': 28, 'running': True,
                                              'setup': None, 'note': 'trial'}})
            state = json.loads((root / 'site-state.json').read_text())
            self.assertEqual(state['steps']['initial gate']['status'], 'complete')
            self.assertEqual(state['steps']['tuning']['status'], 'running')
            self.assertEqual(state['tuning']['model']['total'], 28)
            self.assertEqual(render.call_count, 2)
            self.assertTrue(all(c.args[0][-2:] == ['-m', 'comparison.page']
                                for c in render.call_args_list))
