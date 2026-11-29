"""Adapter/assessment contracts; no subject requests or invented gate evidence."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from comparison.gates import Progress, assess, main, run_gate
from comparison.runner import Journal, Notifier, Watchdog
from comparison.workboard import WorkBoardChannel


class GateContracts(unittest.TestCase):
    def setUp(self):
        parent = Path.home() / '.hermes/cache/scratch'
        self.temp = tempfile.TemporaryDirectory(dir=parent)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.identity = {'pid': 123, 'engine': 'synthetic-engine', 'model': 'synthetic'}

    def fixture(self, speeds=(20, 21, 22)):
        (self.root / 'worker-result.json').write_text(json.dumps(
            {'status': 'completed', 'gate_stages': 3,
             'samples': [{'tokens': 700}]}))
        (self.root / 'probe-samples.json').write_text(json.dumps(
            [{'tokens': 700, 'tokens_per_second': speed, 'faults': [],
              'meaningful_chunks': 700} for speed in speeds]))
        batches = [['a', 'b']] * 3
        for stage in range(3):
            directory = self.root / f'collection-{stage}'
            directory.mkdir()
            (directory / 'plan.json').write_text(json.dumps(
                {'stage': stage, 'values': ['b', 'a']}))
        return batches

    def test_assessment_speed_floor_is_fifteen(self):
        batches = self.fixture((12, 13, 14))
        report = assess(self.root, batches, self.identity, self.identity)
        self.assertEqual(report['gate'], 'out_speed')
        self.assertEqual(report['tokens_per_second'], 13)

    def test_exact_three_probe_median_decides_floor(self):
        batches = self.fixture((14, 15, 16))
        self.assertEqual(assess(self.root, batches, self.identity,
                                self.identity)['gate'], 'eligible')

    def test_missing_telemetry_is_not_protocol_failure(self):
        batches = self.fixture(())
        report = assess(self.root, batches, self.identity, self.identity)
        self.assertEqual(report['gate'], 'test_fault')
        self.assertIsNone(report['tokens_per_second'])

    def test_identity_change_is_a_test_fault(self):
        batches = self.fixture()
        with self.assertRaises(RuntimeError):
            assess(self.root, batches, self.identity, dict(self.identity, pid=456))

    def test_four_samples_cannot_be_selected_down_to_three(self):
        batches = self.fixture((20, 21, 22, 23))
        report = assess(self.root, batches, self.identity, self.identity)
        self.assertEqual(report['gate'], 'test_fault')
        self.assertIsNone(report['tokens_per_second'])

    def test_job_speeds_cannot_substitute_for_probes(self):
        batches = self.fixture(())
        result = json.loads((self.root / 'worker-result.json').read_text())
        result['samples'] = [{'tokens_per_second': 100, 'tokens': 700}] * 3
        (self.root / 'worker-result.json').write_text(json.dumps(result))
        self.assertIsNone(assess(self.root, batches, self.identity,
                               self.identity)['tokens_per_second'])

    def test_mistral_protocol_attribution_remains_open_without_raw_tokens(self):
        batches = self.fixture()
        result = json.loads((self.root / 'worker-result.json').read_text())
        result['gate_stages'] = 0
        (self.root / 'worker-result.json').write_text(json.dumps(result))
        for name in ('Devstral', 'Mistral-Small-4'):
            served = dict(self.identity, model=name)
            report = assess(self.root, batches, served, served)
            self.assertEqual(report['gate'], 'test_fault')
            self.assertEqual(report['tokens_per_second'], 21)
            self.assertIn('no pre-parser', report['attribution'])

    def test_chunk_ceiling_and_cross_phase_tool_loops(self):
        watchdog = Watchdog({'decode': [1], 'tool': [1]}, 2, 8, loop_limit=3)
        self.assertEqual(watchdog.observe('decode', {'generated_chunks': 8}),
                         'generation_ceiling')
        watchdog = Watchdog({'decode': [1], 'tool': [1]}, 2, 8192, loop_limit=3)
        reason = None
        for _ in range(3):
            watchdog.observe('decode', {'request_steps': 1})
            reason = watchdog.observe('tool', tool={'signature': 'x', 'changed': False, 'ok': False})
        self.assertEqual(reason, 'repeated_noop')

    def test_progress_ignores_empty_stream_and_preserves_each_tool(self):
        records = [
            {'kind': 'request'},
            {'kind': 'stream', 'chunk': {'choices': [{'delta': {}}]}},
            {'kind': 'stream', 'chunk': {'choices': [{'delta': {'content': 'x'}}]}},
            {'kind': 'completion', 'tokens': 700},
        ]
        for name in ['read', 'write']:
            records.extend([
                {'kind': 'tool_start', 'name': name, 'args': {'path': 'x'}},
                {'kind': 'tool_end', 'name': name, 'result': {'ok': True}},
            ])
        (self.root / 'events.jsonl').write_text(''.join(
            json.dumps(row) + '\n' for row in records))
        progress = Progress(self.root)
        first, second, third = progress(), progress(), progress()
        self.assertEqual(first['counters']['generated_chunks'], 1)
        self.assertEqual(first['counters']['generated_tokens'], 700)
        self.assertEqual(first['counters']['completed_tools'], 2)
        self.assertIsNotNone(first['tool'])
        self.assertIsNotNone(second['tool'])
        self.assertIsNone(third['tool'])
        self.assertNotEqual(first['tool']['signature'], second['tool']['signature'])


class GateNotificationContracts(unittest.TestCase):
    """Synthetic notification fixtures, not evidence of real collector delivery."""
    def setUp(self):
        scratch = Path.home() / '.hermes/cache/scratch'
        if scratch.resolve().is_relative_to(Path.home() / 'workspaces'):
            raise RuntimeError('synthetic fixtures must be outside ~/workspaces')
        self.temp = tempfile.TemporaryDirectory(prefix='synthetic-gate-notice-', dir=scratch)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.board = self.root / 'board'
        self.destination = self.root / 'artifacts'
        self.url = 'https://results.invalid/synthetic-gates'

    def argv(self):
        return ['comparison.gates', str(self.destination), '--board-folder',
                str(self.board), '--results-url', self.url]

    def events(self):
        return [json.loads(line) for line in (self.board / 'events.jsonl').read_text().splitlines()]

    def test_cli_unconfirmed_blocks_before_any_inferctl_or_worker(self):
        for status in (None, {'status': 'delivered', 'owner': True}):
            with self.subTest(status=status):
                configured = self.root / 'synthetic-status.json'
                if status is not None:
                    configured.write_text(json.dumps(status))
                argv = self.argv() + ['--board-status', str(configured)]
                with patch('sys.argv', argv), patch('comparison.gates.controller') as controller, \
                        patch('comparison.gates.monitor_process') as monitor, \
                        patch('comparison.gates.run_subjects') as subjects:
                    with self.assertRaisesRegex(SystemExit, 'blocked before inferctl'):
                        main()
                controller.assert_not_called()
                monitor.assert_not_called()
                subjects.assert_not_called()
        events = self.events()
        self.assertEqual([e['event'] for e in events], ['start', 'step', 'end'] * 2)
        self.assertEqual([e['status'] for e in events], ['running', 'failed', 'failed'] * 2)
        self.assertEqual((self.board / 'log.txt').read_text().splitlines(),
                         (self.board / 'events.jsonl').read_text().splitlines())
        self.assertFalse((self.board / '.workboard').exists())

    def test_cli_requires_both_explicit_board_folder_and_results_url(self):
        for options in ([], ['--board-folder', str(self.board)], ['--results-url', self.url]):
            with patch('sys.argv', ['comparison.gates', str(self.destination)] + options), \
                    patch('comparison.gates.controller') as controller:
                with self.assertRaises(SystemExit) as error:
                    main()
                self.assertEqual(error.exception.code, 2)
                controller.assert_not_called()

    def test_cli_local_notices_runs_subjects_with_local_only_receipts(self):
        argv = ['comparison.gates', str(self.destination), '--local-notices']
        with patch('sys.argv', argv), \
                patch('comparison.gates.WorkBoardChannel') as board, \
                patch('comparison.gates.controller') as controller, \
                patch('comparison.gates.monitor_process') as monitor, \
                patch('comparison.gates.run_subjects') as subjects:
            main()
        subjects.assert_called_once()
        root, journal, notifier = subjects.call_args.args
        self.assertEqual(root, self.destination)
        self.assertIs(notifier.journal, journal)
        board.assert_not_called()
        controller.assert_not_called()
        monitor.assert_not_called()
        records = journal.read()
        notices = [e['data'] for e in records if e['kind'] == 'notice']
        deliveries = [e['data'] for e in records if e['kind'] == 'delivery']
        received = Journal(self.destination / 'local-notices.jsonl').read()
        self.assertEqual([n['notice_kind'] for n in notices], ['start', 'end'])
        self.assertEqual(notices[-1]['payload']['status'], 'done')
        self.assertEqual(len(deliveries), len(notices))
        self.assertEqual(len(received), len(notices))
        for notice, delivery, receipt in zip(notices, deliveries, received):
            self.assertEqual(receipt['kind'], 'received')
            self.assertEqual(receipt['data'], notice)
            self.assertEqual(delivery['id'], notice['id'])
            self.assertIs(delivery['confirmed'], True)
            self.assertEqual(delivery['channel'], 'local-only')
            self.assertEqual(delivery['receipt'], receipt['hash'])
        self.assertFalse(self.board.exists())

    def test_cli_local_notices_rejects_every_board_option_before_side_effects(self):
        for options in (['--board-folder', str(self.board)],
                        ['--results-url', self.url],
                        ['--board-status', str(self.root / 'status.json')],
                        self.argv()[2:]):
            with self.subTest(options=options), \
                    patch('sys.argv', ['comparison.gates', str(self.destination),
                                       '--local-notices'] + options), \
                    patch('comparison.gates.WorkBoardChannel') as board, \
                    patch('comparison.gates.LocalSink') as local, \
                    patch('comparison.gates.controller') as controller, \
                    patch('comparison.gates.run_subjects') as subjects:
                with self.assertRaises(SystemExit) as error:
                    main()
                self.assertEqual(error.exception.code, 2)
                board.assert_not_called()
                local.assert_not_called()
                controller.assert_not_called()
                subjects.assert_not_called()
                self.assertFalse(self.destination.exists())

    def test_cli_local_notices_unconfirmed_still_blocks_subjects(self):
        with patch('sys.argv', ['comparison.gates', str(self.destination), '--local-notices']), \
                patch('comparison.gates.LocalSink.deliver', side_effect=OSError('synthetic failure')), \
                patch('comparison.gates.run_subjects') as subjects, \
                patch('comparison.gates.controller') as controller:
            with self.assertRaisesRegex(SystemExit, 'Local start notice unconfirmed'):
                main()
        subjects.assert_not_called()
        controller.assert_not_called()
        deliveries = [e['data'] for e in Journal(self.destination / 'journal.jsonl').read()
                      if e['kind'] == 'delivery']
        self.assertTrue(deliveries)
        self.assertTrue(all(d['confirmed'] is False for d in deliveries))

    def test_progress_appends_only_on_substantive_counter_changes(self):
        notifier = Notifier(Journal(self.root / 'journal.jsonl'),
                            WorkBoardChannel(self.board, self.url))
        progress = Progress(self.root, notifier, 'synthetic-subject')
        progress()
        self.assertFalse(self.board.exists())
        path = self.root / 'events.jsonl'
        path.write_text(json.dumps({'kind': 'request'}) + '\n')
        progress()
        first_log = (self.board / 'log.txt').read_bytes()
        progress()
        self.assertEqual((self.board / 'log.txt').read_bytes(), first_log)
        with path.open('a') as stream:
            stream.write(json.dumps({'kind': 'stream', 'chunk': {'choices': [{'delta': {}}]}}) + '\n')
        progress()
        self.assertEqual((self.board / 'log.txt').read_bytes(), first_log)
        with path.open('a') as stream:
            stream.write(json.dumps({'kind': 'stream', 'chunk': {
                'choices': [{'delta': {'content': 'synthetic'}}]}}) + '\n')
        progress()
        progress()
        self.assertEqual(len(self.events()), 2)

    def test_subject_notifications_bracket_mocked_work(self):
        notifier = Mock()
        report = {'gate': 'eligible', 'tokens_per_second': 20}
        identity = {'pid': 123, 'engine': 'mlx', 'model': 'synthetic-subject'}
        def switch(*args):
            self.assertEqual(notifier.send.call_args.kwargs['step'], 'before-subject')
        with patch('comparison.gates.controller', side_effect=switch), \
                patch('comparison.gates.subprocess.run', return_value=Mock(returncode=0)), \
                patch('comparison.gates.telemetry', return_value=identity), \
                patch('comparison.gates.Runner'), \
                patch('comparison.gates.monitor_process', return_value={
                    'outcome': 'pass', 'reason': 'normal_exit', 'returncode': 0}), \
                patch('comparison.gates.assess', return_value=report):
            self.assertEqual(run_gate(self.root / 'subject', 'synthetic-subject',
                                      Mock(), notifier), report)
        self.assertEqual(notifier.send.call_args.kwargs['step'], 'after-subject')

    def test_monitor_test_fault_is_not_subject_exclusion(self):
        notifier = Mock()
        served = {'pid': 123, 'engine': 'mlx', 'model': 'synthetic-subject'}
        journal = Mock()
        with patch('comparison.gates.controller'), \
                patch('comparison.gates.subprocess.run', return_value=Mock(returncode=0)), \
                patch('comparison.gates.telemetry', return_value=served), \
                patch('comparison.gates.Runner'), \
                patch('comparison.gates.monitor_process', return_value={
                    'outcome': 'test_fault', 'reason': 'inactivity', 'returncode': -15}), \
                patch('comparison.gates.assess') as assess:
            report = run_gate(self.root / 'subject', 'synthetic-subject', journal, notifier)
        self.assertEqual(report['gate'], 'test_fault')
        self.assertEqual(report['monitor'], {
            'outcome': 'test_fault', 'reason': 'inactivity', 'returncode': -15})
        self.assertIsNone(journal.append.call_args.kwargs['exclusion'])
        assess.assert_not_called()
