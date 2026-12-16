import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

from comparison import coding, planning
from comparison.pilot import Pilot, SETUPS, grade, prepare, selection
from comparison.tuning import ELIGIBLE, Tuning, dump, fingerprint


class PilotTests(unittest.TestCase):
    def setUp(self):
        self.setups = json.loads(SETUPS.read_text())

    def test_load_pins_and_verifies_frozen_ollama_context(self):
        import io
        from comparison import pilot
        from comparison.isolation import TestFault

        model = 'qwen3.8-flash-next:125b-mlx'
        setup = self.setups[model]['setup']
        def ps(context):
            return {'models': [{'model': model, 'context_length': context}]}

        for initial, final in ((262144, 87772), (87772, 87772), (262144, 262144)):
            with self.subTest(initial=initial, final=final), tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                events = []
                responses = [ps(initial)] + ([{}] if initial != 87772 else []) + [ps(final)]
                def open_request(request, **kwargs):
                    events.append(request)
                    return io.StringIO(json.dumps(responses.pop(0)))
                with patch.object(pilot, 'controller', side_effect=lambda *a: events.append('switch')), \
                        patch.object(pilot, 'unload_model', side_effect=lambda *a: events.append('unload')), \
                        patch.object(pilot, 'urlopen', side_effect=open_request):
                    if final != 87772:
                        with self.assertRaisesRegex(TestFault, 'frozen setup'):
                            pilot.load(root, 'ollama', model, setup)
                    else:
                        pilot.load(root, 'ollama', model, setup)
                self.assertEqual(events[0], 'switch')
                self.assertEqual(events[1], pilot.UPSTREAM + '/api/ps')
                self.assertEqual(json.loads((root / 'ps-loaded.json').read_text()), ps(final))
                if initial != 87772:
                    self.assertEqual(events[2], 'unload')
                    self.assertEqual(events[3].full_url, pilot.UPSTREAM + '/api/generate')
                    self.assertEqual(json.loads(events[3].data), dict(model=model, stream=False,
                        keep_alive=-1, options={'num_ctx': 87772}))
                else:
                    self.assertNotIn('unload', events)
                self.assertFalse(responses)

    def test_reviewed_setups(self):
        self.assertEqual(set(self.setups), set(ELIGIBLE) | {'qwen4:35b-a3b-nvfp4'})
        self.assertEqual(sum(v['status'] == 'inconclusive' for v in self.setups.values()), 2)
        retuned = {'TensorFold/Laguna-S-2.1-MLX-4bit',
                   'mlx-community/Qwen3.8-27B-4bit', 'mlx-community/gemma-4-31b-it-4bit'}
        for model, row in self.setups.items():
            self.assertGreaterEqual(row['tokens_per_second'], 15)
            self.assertEqual(set(row['setup']), {'context', 'thinking', 'sampling', 'session', 'subagents'})
            self.assertEqual(row['tuning_run_id'],
                             'tuning-qwen4-shim-20261208' if model == 'qwen4:35b-a3b-nvfp4' else
                             'tuning-inkling-shim-20261215' if model == 'inkling-2-mini' else
                             'tuning-flash-shim-20261216' if model == 'qwen3.8-flash-next:125b-mlx' else
                             'retune-no-greedy-thinking-20261130T1714' if model in retuned
                             else 'tuning-20261130T033740-streamed-usage')

    def test_smoke_uses_same_path_with_disjoint_pilot_seeds(self):
        full = selection('pilot', self.setups)
        smoke = selection('pilot', self.setups, True)
        self.assertEqual(len(full), 6 * 2 * 16)
        self.assertEqual(len(smoke), 2)
        self.assertTrue({c['seed'] for c in full}.isdisjoint(c['seed'] for c in smoke))
        self.assertEqual([(c['model'], c['family'], c['level']) for c in smoke],
                         [('TensorFold/Laguna-S-2.1-MLX-4bit', 'P', 1),
                          ('TensorFold/Laguna-S-2.1-MLX-4bit', 'C', 1)])
        self.assertTrue(all(c['seed'] > 1800000 for c in smoke + full))
        self.assertNotIn(1701, [c['seed'] for c in full])
        self.assertNotIn(23017, [c['seed'] for c in full])
        self.assertIs(Pilot.launch, Tuning.launch)

    def test_pilot_seeds_do_not_overlap_smoke(self):
        pilot = {c['seed'] for c in selection('pilot', self.setups)}
        smoke = {c['seed'] for c in selection('smoke', self.setups, True)}
        self.assertFalse(pilot & smoke)

    def test_scored_selection_count_and_run_major_order(self):
        cells = selection('scored-test', self.setups, scored=True)
        expected = [(replicate, model, family, level)
                    for replicate in range(1, 4) for model in ELIGIBLE
                    for family in ('P', 'C') for level in range(1, 17)]
        self.assertEqual(len(cells), 576)
        self.assertEqual([(c['replicate'], c['model'], c['family'], c['level'])
                          for c in cells], expected)
        self.assertEqual(len({c['cell_id'] for c in cells}), 576)
        for cell in cells:
            self.assertEqual(cell['round'], 'scored-test')
            self.assertFalse(cell['control'])
            self.assertEqual(cell['setup_hash'], fingerprint(self.setups[cell['model']]['setup']))

    def test_scored_seeds_disjoint_from_other_stages(self):
        scored = {c['seed'] for c in selection('scored-test', self.setups, scored=True)}
        self.assertEqual(len(scored), 96)
        other = {1701, 23017}  # Planning and coding defaults used by tuning.
        for smoke in (False, True):
            other.update(c['seed'] for c in selection('other', self.setups, smoke=smoke))
        self.assertTrue(scored.isdisjoint(other))
        self.assertEqual(min(scored), 2011001)
        self.assertEqual(max(scored), 2013116)

    def test_scored_rejects_partial_selection(self):
        with self.assertRaisesRegex(Exception, 'full six-subject'):
            selection('scored-test', self.setups, scored=True, smoke=True)
        with self.assertRaisesRegex(Exception, 'full six-subject'):
            selection('scored-test', self.setups, scored=True, subset=['inkling-2-mini:P1'])

    def test_scored_subject_filter_preserves_full_ladder_and_seeds(self):
        model = 'qwen4:35b-a3b-nvfp4'
        cells = selection('scored-20261202T1858', self.setups, scored=True, subjects=[model])
        original = selection('scored-20261202T1858', self.setups, scored=True)
        self.assertEqual(len(cells), 96)
        self.assertEqual({c['model'] for c in cells}, {model})
        self.assertEqual([(c['family'], c['level'], c['replicate'], c['seed']) for c in cells],
                         [(c['family'], c['level'], c['replicate'], c['seed'])
                          for c in original if c['model'] == ELIGIBLE[0]])
        self.assertTrue(all(c['round'] == 'scored-20261202T1858' and
                            c['setup_hash'] == fingerprint(self.setups[model]['setup']) for c in cells))
        for subjects in ([], ['unknown'], [model, model]):
            with self.assertRaisesRegex(Exception, 'distinct reviewed'):
                selection('scored', self.setups, scored=True, subjects=subjects)

    def test_scored_resume_retains_classifications_and_reconciles_journal(self):
        from comparison.runner import Journal, Runner

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / 'run'
            root.mkdir()
            cells = selection('original-round', self.setups, scored=True)[:2]
            dump(root / 'manifest.json', dict(smoke=False, scored=True, cells=cells,
                                            setups_sha256=fingerprint(self.setups)))
            runner = Runner(Journal(root / 'journal.jsonl'))
            runner.enqueue(cells)
            classifications = []
            for index, cell in enumerate(cells):
                path = root / f'trial-{index:04}/classification.json'
                path.parent.mkdir()
                dump(path, dict(status='pass' if index == 0 else 'model_failure', reason='named check'))
                classifications.append((path, path.read_bytes()))
            runner.outcome(cells[0]['attempt_id'], 'pass', evidence='retained')
            pilot = Pilot(root, self.setups, scored=True, site_root=Path(folder) / 'site')
            with patch.object(pilot, 'publish'), patch.object(pilot, 'notify'), \
                    patch.object(pilot, 'launch') as launch, patch('comparison.pilot.controller') as control:
                pilot.execute()
                pilot.execute()
            launch.assert_not_called()
            control.assert_not_called()
            self.assertEqual(json.loads((root / 'summary.json').read_text())['outcomes'],
                             ['pass', 'model_failure'])
            self.assertEqual([c['outcome'] for c in runner.state()['cells'].values()],
                             ['pass', 'model_failure'])
            for path, retained in classifications:
                self.assertEqual(path.read_bytes(), retained)

    def test_shared_retry_records_fault_then_pass_once(self):
        from comparison.runner import Journal, Runner

        with tempfile.TemporaryDirectory() as folder:
            runner = Runner(Journal(Path(folder) / 'journal.jsonl'))
            cell = selection('fake', self.setups, True)[0]
            runner.enqueue([cell])
            runner.outcome(cell['attempt_id'], 'test_fault', reason='fake fault')
            calls = []

            def execute(retry):
                calls.append(retry)
                self.assertEqual(retry['retry'], 1)
                self.assertNotEqual(retry['attempt_id'], cell['attempt_id'])
                self.assertEqual(retry['seed'], cell['seed'])
                return dict(status='pass', evidence='fake recovered cell')

            runner.retry_faults(execute)
            runner.retry_faults(execute)
            state = runner.state()
            self.assertEqual(len(calls), 1)
            self.assertEqual(state['cells'][cell['cell_id']]['outcome'], 'pass')
            self.assertEqual(state['attempts'][cell['attempt_id']]['outcome'], 'test_fault')
            self.assertEqual(len(state['attempts']), 2)

    def measured(self, root):
        dump(root / 'worker-result.json', {'status': 'completed', 'samples': [{'streamed_tokens': 3}]})

    def test_real_checks_accept_reference_reject_bad_output(self):
        with tempfile.TemporaryDirectory() as folder:
            for index, cell in enumerate(selection('test', self.setups, True)):
                root = Path(folder) / str(index)
                prepare(root, cell, self.setups[cell['model']]['setup'])
                (root / 'collected').mkdir()
                self.measured(root)
                if cell['family'] == 'P':
                    witness = json.loads((root / 'validation.json').read_text())['witness']
                    dump(root / 'collected/plan.json', witness)
                else:
                    shutil.copyfile(root / 'bundle/reference/ledger.py', root / 'collected/ledger.py')
                result = grade(root, cell)
                self.assertEqual(result['status'], 'pass', result)
                self.assertEqual(result['aggregate_tokens'], 3)
                self.assertEqual(result['usage_source'], 'streamed')
                if cell['family'] == 'P':
                    dump(root / 'collected/plan.json', {})
                else:
                    shutil.copyfile(root / 'bundle/start/ledger.py', root / 'collected/ledger.py')
                self.assertEqual(grade(root, cell)['status'], 'model_failure')

    def test_smoke_runs_shared_watchdog_and_journal(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / 'run'
            pilot = Pilot(root, self.setups, True, Path(folder) / 'site')
            pilot.initialize()
            self.assertEqual([c['state'] for c in pilot.runner.state()['cells'].values()], ['queued', 'queued'])
            script = (
                "import json,pathlib,shutil,sys; p=pathlib.Path(sys.argv[1]); "
                "c=json.loads((p/'config.json').read_text()); (p/'collected').mkdir(); "
                "shutil.copyfile(p/'bundle/reference/ledger.py',p/'collected/ledger.py') if c['family']=='C' else "
                "(p/'collected/plan.json').write_text(json.dumps(json.loads((p/'validation.json').read_text())['witness'])); "
                "(p/'worker-result.json').write_text(json.dumps({'status':'completed','samples':[{'tokens':3}]}))"
            )
            def launch(command, trial, route, attempt):
                self.assertEqual(command[1], 'comparison.runtime')
                return Tuning.launch(pilot, [sys.executable, '-c', script, str(trial)], trial, route, attempt)
            with patch('comparison.pilot.controller') as control, patch('comparison.pilot.telemetry',
                    return_value={'pid': '42', 'engine': 'mlx'}), patch.object(pilot, 'launch', side_effect=launch):
                pilot.execute()
            self.assertTrue(all(c['outcome'] == 'pass' for c in pilot.runner.state()['cells'].values()))
            self.assertEqual(control.call_args_list[0].args[2:],
                             ('switch', '--engine', 'mlx', 'TensorFold/Laguna-S-2.1-MLX-4bit'))
            kinds = [e['kind'] for e in pilot.journal.read()]
            self.assertEqual(kinds.count('watchdog_policy'), 2)
            self.assertEqual(kinds.count('actor'), 2)
            self.assertEqual(kinds.count('provisional'), 2)
            state = json.loads((Path(folder) / 'site/site-state.json').read_text())
            self.assertEqual(state['steps']['pilot']['status'], 'provisional complete')
            with self.assertRaisesRegex(Exception, 'already started'):
                pilot.execute()

    def test_one_fault_does_not_skip_other_family(self):
        with tempfile.TemporaryDirectory() as folder:
            pilot = Pilot(Path(folder) / 'run', self.setups, True, Path(folder) / 'site')
            pilot.initialize()
            with patch('comparison.pilot.controller', side_effect=RuntimeError('route unavailable')) as load:
                pilot.execute()
            self.assertEqual(load.call_count, 4)
            self.assertTrue(all(c['outcome'] == 'test_fault' for c in pilot.runner.state()['cells'].values()))
            state = json.loads((Path(folder) / 'site/site-state.json').read_text())
            self.assertEqual(state['steps']['pilot']['status'], 'blocked')


if __name__ == '__main__':
    unittest.main()
