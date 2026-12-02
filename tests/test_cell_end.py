"""Injected cell-ending paths; no inference calls or subject-visible hidden grades."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from comparison.isolation import Workspace
from comparison.pilot import SETUPS, prepare, selection
from comparison.runner import (RUNAWAY_BACKSTOP, CellEnd, CellFinished, Journal, Runner,
                               Watchdog, monitor_process)
from comparison.runtime import Broker, Recorder
from comparison.page import journal_times


class CellEndTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=os.environ['TMPDIR'])
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def policy(self, diagnosis=None):
        self.events = []
        self.check = Mock(return_value=dict(status='model_failure', submission_exists=True))
        self.diagnose = Mock(return_value=diagnosis or dict(fault=False))
        return CellEnd(self.check, self.diagnose,
                       lambda kind, **data: self.events.append(dict(kind=kind, **data)))

    def repeat(self, policy):
        result = None
        for _ in range(4):
            result = policy.tool('bench_read', {'path': 'prompt.txt'}, {'text': 'same'}, False)
        return result

    def test_pass_on_change_planning_and_coding_real_checks(self):
        setups = json.loads(SETUPS.read_text())
        for cell in selection('test', setups, True):
            with self.subTest(family=cell['family']):
                root = self.root / cell['family']
                prepare(root, cell, setups[cell['model']]['setup'])
                config = json.loads((root / 'config.json').read_text())
                workspace = Workspace(root / 'workspaces', config['start'],
                                      ['ledger.py'] if cell['family'] == 'C' else ['plan.json'])
                broker = Broker(workspace, config, Recorder(root))
                text = (json.dumps(json.loads((root / 'validation.json').read_text())['witness'])
                        if cell['family'] == 'P' else (root / 'bundle/reference/ledger.py').read_text())
                with self.assertRaises(CellFinished) as ended:
                    broker.call('bench_write', {'path': broker.submitted.name, 'text': text})
                self.assertEqual(ended.exception.reason, 'pass_on_change')
                self.assertEqual(ended.exception.grading['status'], 'pass')
                self.assertEqual(broker.submitted.read_text(), text)

    def test_unchanged_submission_not_rechecked_and_grade_not_returned(self):
        policy = self.policy()
        policy.submission('hash1')
        policy.submission('hash1')
        self.check.assert_called_once()
        result = policy.tool('bench_write', {}, {'written': True}, True)
        self.assertEqual(result, {'written': True})
        policy.submission('hash2')
        self.assertEqual(self.check.call_count, 2)

    def test_test_fault_found_repaired_and_resumed(self):
        policy = self.policy(dict(fault=True, repaired=True, faults=['engine stalled']))
        result = self.repeat(policy)
        self.assertIn('repaired', result['runner_message'])
        self.assertEqual(policy.recoveries, 0)
        self.assertTrue(any(e['kind'] == 'test_fault_recovery' for e in self.events))
        self.check.return_value['status'] = 'pass'
        with self.assertRaises(CellFinished) as ended:
            policy.submission('fixed-answer')
        self.assertEqual(ended.exception.reason, 'pass_on_change')

    def test_real_environment_check_repairs_protected_not_submission(self):
        start = self.root / 'start'
        start.mkdir()
        (start / 'prompt.txt').write_text('protected')
        workspace = Workspace(self.root / 'workspaces', start, ['plan.json'])
        workspace.write('plan.json', '{"my": "work"}')
        protected = workspace.path / 'prompt.txt'
        protected.chmod(0o600)
        protected.write_text('damaged')
        broker = Broker(workspace, dict(family='P', model='injected'), Recorder(self.root))
        with patch('comparison.gates.telemetry', return_value=dict(pid=123, engine='mlx')):
            result = broker.diagnose(dict(result={'error': 'input unavailable'}))
        self.assertTrue(result['fault'])
        self.assertTrue(result['repaired'])
        self.assertEqual(protected.read_text(), 'protected')
        self.assertEqual(workspace.read('plan.json'), '{"my": "work"}')
        self.assertEqual(set(result['checks']), {'engine', 'tool_result', 'workspace', 'protected_materials'})

    def test_recovery_works_then_pass(self):
        policy = self.policy()
        result = self.repeat(policy)
        self.assertIn('bench_read', result['runner_message'])
        self.assertIn('same', result['runner_message'])
        self.assertEqual(policy.recoveries, 1)
        self.check.return_value['status'] = 'pass'
        with self.assertRaises(CellFinished) as ended:
            policy.submission('new-good-answer')
        self.assertEqual(ended.exception.grading['status'], 'pass')

    def test_three_failed_recoveries_keep_evidence(self):
        policy = self.policy()
        for recovery in range(1, 4):
            self.assertIn('runner_message', self.repeat(policy))
            self.assertEqual(policy.recoveries, recovery)
        with self.assertRaises(CellFinished) as ended:
            self.repeat(policy)
        self.assertEqual(ended.exception.reason, 'failed_recoveries')
        self.assertEqual(ended.exception.grading['status'], 'model_failure')
        self.assertEqual(ended.exception.grading['recoveries'], 3)
        self.assertTrue(ended.exception.grading['last_actions'])
        self.assertEqual(self.diagnose.call_count, 4)
        self.assertEqual(sum(e['kind'] == 'recovery_message' for e in self.events), 3)

    def test_unrepaired_fault_never_blames_model(self):
        policy = self.policy(dict(fault=True, repaired=False))
        with self.assertRaises(CellFinished) as ended:
            self.repeat(policy)
        self.assertEqual(ended.exception.grading['status'], 'test_fault')
        self.assertEqual(policy.recoveries, 0)

    def test_backstop_grades_snapshot_and_records_reason(self):
        self.assertEqual(RUNAWAY_BACKSTOP, 300000)
        setups = json.loads(SETUPS.read_text())
        for family in ('P', 'C'):
            for passing in (False, True):
                with self.subTest(family=family, passing=passing):
                    cell = next(c for c in selection('test', setups, True) if c['family'] == family)
                    root = self.root / (family + str(passing))
                    prepare(root, cell, setups[cell['model']]['setup'])
                    config = json.loads((root / 'config.json').read_text())
                    editable = 'ledger.py' if family == 'C' else 'plan.json'
                    workspace = Workspace(root / 'workspaces', config['start'], [editable])
                    if passing:
                        answer = (json.dumps(json.loads((root / 'validation.json').read_text())['witness'])
                                  if family == 'P' else (root / 'bundle/reference/ledger.py').read_text())
                        workspace.write(editable, answer)
                    recorder = Recorder(root)
                    recorder.event('tool_end', name='bench_read', result={'text': 'last action'})
                    recorder.event('completion', index=1, tokens=50, usage={'completion_tokens': 300000})
                    recorder.event('recovery_message', recovery=1, message='try differently')
                    runner = Runner(Journal(root / 'journal.jsonl'))
                    runner.enqueue([cell])
                    for phase in ('loading', 'ready', 'running'):
                        runner.transition(cell['attempt_id'], phase)
                    # Inject the completion-token hit; exercise cancellation and real graders.
                    result = monitor_process([sys.executable, '-c', 'import time; time.sleep(60)'],
                        root, root / 'runtime.log', runner, cell['attempt_id'], Watchdog(None),
                        lambda: dict(phase='decode', counters={'generated_tokens': 300000}), lambda _: True,
                        poll=0.01)
                    self.assertEqual(result['reason'], 'runaway_backstop')
                    self.assertEqual(result['outcome'], 'model_failure')
                    self.assertEqual(result['check']['status'], 'pass' if passing else 'model_failure')
                    self.assertEqual(result['phase'], 'decode')
                    self.assertEqual(result['tokens_used'], 300000)
                    self.assertTrue(result['last_actions'])
                    self.assertTrue(result['repetitions'])
                    self.assertEqual(result['submission_exists'], family == 'C' or passing)
                    self.assertEqual(json.loads((root / 'cell-end.json').read_text()), result)
                    state = runner.state()['attempts'][cell['attempt_id']]
                    self.assertEqual(state['provisional']['reason'], 'runaway_backstop')
                    self.assertEqual(state['outcome'], result['outcome'])

    def test_subset_keeps_seeds_and_frozen_setup_hashes(self):
        setups = json.loads(SETUPS.read_text())
        original = selection('old', setups)
        chosen = original[3:6]
        selectors = [f"{c['model']}:{c['family']}{c['level']}" for c in chosen]
        actual = selection('new', setups, subset=selectors)
        self.assertEqual(len(actual), len(chosen))
        for before, after in zip(chosen, actual):
            for key in ('model', 'family', 'level', 'seed', 'setup_hash'):
                self.assertEqual(before[key], after[key])
        with self.assertRaises(Exception):
            selection('new', setups, subset=['unknown:C1'])

    def test_journal_times_use_actual_completed_and_live_elapsed(self):
        cell = dict(cell_id='c', attempt_id='c:1', model='m', family='P', replicate=1,
                    level=1, seed=1, setup='s', route='r', control=False, retry=0)
        records = [dict(kind='queue', timestamp=0, data=dict(cells=[cell])),
                   dict(kind='transition', timestamp=10, data=dict(attempt_id='c:1', state='running')),
                   dict(kind='provisional', timestamp=70, data=dict(attempt_id='c:1'))]
        path = self.root / 'timing.jsonl'
        path.write_text(''.join(json.dumps(e) + '\n' for e in records))
        self.assertEqual(journal_times(path), {('m', 'P'): dict(total=60, median=60, levels=1)})
        path.write_text(''.join(json.dumps(e) + '\n' for e in records[:-1]))
        self.assertEqual(journal_times(path, now=90)[('m', 'P')]['total'], 80)
