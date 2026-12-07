import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from comparison import controls, page
from comparison.pilot import SETUPS, selection
from comparison.runner import CONTROLS, CONTROL_ROUTES, Journal, Runner, queue_cells
from comparison.runtime import Recorder


class ControlTests(unittest.TestCase):
    def test_exact_models_and_routes_without_subject_setups(self):
        cells = queue_cells('controls', {}, {}, subjects=(), levels=range(1, 2), replicates=range(1, 2))
        self.assertEqual(len(cells), 4)
        self.assertEqual(set(c['model'] for c in cells), {'claude-sonnet-5-5', 'gpt-6.1-terra'})
        self.assertTrue(all(c['control'] and c['route'] == CONTROL_ROUTES[c['model']] for c in cells))
        self.assertTrue(all(c['setup_hash'] == 'default-untuned' for c in cells))

    def test_prepare_preserves_scored_inputs_and_uses_no_tuning(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'controls'
            cells = controls.prepare_run(root)
            setups = json.loads(SETUPS.read_text())
            scored = selection('scored', setups, scored=True)
            for i, cell in enumerate(cells):
                config = json.loads((root / f'trial-{i:04}' / 'config.json').read_text())
                equivalent = next(c for c in scored if c['family'] == cell['family'] and c['level'] == 1 and c['replicate'] == 1)
                self.assertEqual(cell['seed'], equivalent['seed'])
                self.assertEqual(config['generation_ceiling'], 300_000)
                self.assertEqual(config['generation_ceiling'], controls.RUNAWAY_BACKSTOP)
                self.assertTrue(config['control'])
                self.assertNotIn('tuning_setup', config)
                self.assertEqual(config['provider'], cell['route'])
            self.assertEqual(len(Runner(Journal(root / 'journal.jsonl')).state()['cells']), 4)

    def test_resume_skips_classifications_and_preserves_summary(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'controls'
            cells = controls.prepare_run(root, controls=('claude-sonnet-5-5',))
            first = root / 'trial-0000/classification.json'
            controls.dump(first, dict(status='pass', aggregate_tokens=17, wall_seconds=2))
            before = first.read_bytes()

            def worker(command, cwd, log, *args, **kwargs):
                self.assertEqual(log.parent.name, 'trial-0001')
                config = json.loads((log.parent / 'config.json').read_text())
                controls.record_identity(log.parent, config, config['model'])
                controls.dump(log.parent / 'samples.json', [dict(tokens=42, usage_source='aggregate')])
                return dict(outcome='pass', reason='normal_exit')

            with patch.object(controls, 'monitor_process', side_effect=worker) as monitor, \
                    patch('comparison.pilot.grade', return_value=dict(status='pass')), patch.object(page, 'main'):
                controls.execute(root)
                monitor.assert_called_once()
                monitor.reset_mock()
                controls.execute(root)
                monitor.assert_not_called()
            self.assertEqual(first.read_bytes(), before)
            summary = json.loads((root / 'summary.json').read_text())
            self.assertEqual(summary['outcomes'], {'pass': 2, 'model_failure': 0, 'test_fault': 0})
            self.assertEqual([c['aggregate_tokens'] for c in summary['cells']], [17, 42])
            self.assertTrue(summary['acceptance_met'])
            state = Runner(Journal(root / 'journal.jsonl')).state()
            self.assertTrue(all(state['attempts'][c['attempt_id']]['outcome'] == 'pass' for c in cells))

    def test_parent_grades_submission_when_broker_dies_before_eof(self):
        from comparison.pilot import grade
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'controls'
            cells = controls.prepare_run(root, controls=('claude-sonnet-5-5',))
            cell = cells[1]
            trial = root / 'trial-0001'
            config_path = trial / 'config.json'
            config = json.loads(config_path.read_text())
            reference = (trial / 'bundle/reference/ledger.py').read_text()
            request = dict(jsonrpc='2.0', id=1, method='tools/call',
                           params=dict(name='bench_write', arguments=dict(path='ledger.py', text=reference)))
            # The real MCP broker writes a passing submission, then dies inside
            # its collection hook while stdin is still open (no EOF cleanup).
            script = ('import os,sys; from pathlib import Path; '
                      'from comparison.isolation import Workspace; '
                      'from comparison.controls import mcp_server; '
                      'Workspace.collect=lambda *args: os._exit(9); '
                      'mcp_server(Path(sys.argv[1]))')
            process = subprocess.Popen([sys.executable, '-c', script, str(config_path)],
                                       stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            assert process.stdin is not None and process.stdout is not None and process.stderr is not None
            try:
                process.stdin.write((json.dumps(request) + '\n').encode())
                process.stdin.flush()
                self.assertEqual(process.wait(timeout=30), 9)
            finally:
                process.stdin.close()
                process.stdout.close()
                process.stderr.close()
            self.assertFalse((trial / 'collected').exists())
            controls.collect_submission(trial, config)
            controls.dump(trial / 'worker-result.json', dict(status='completed', samples=[dict(tokens=1)]))
            graded = grade(trial, cell)
            self.assertEqual(graded['status'], 'pass', graded)
            self.assertEqual((trial / 'collected/ledger.py').read_text(), reference)

    def test_launch_accepts_positional_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            with patch.object(sys, 'argv', ['comparison.controls', str(root)]), \
                    patch.object(controls, 'execute') as execute:
                controls.main()
            execute.assert_called_once_with(root)

    def test_subscription_rejects_key_fallback_and_other_host(self):
        runtime = dict(provider='openai-codex', api_mode='codex_responses',
                       base_url='https://chatgpt.com/backend-api/codex', source='manual:device_code')
        self.assertEqual(controls.validate_subscription(runtime, {}), runtime)
        for field, value in [('provider', 'openai'), ('source', 'env:OPENAI_API_KEY'),
                             ('base_url', 'https://api.openai.com/v1'), ('api_mode', 'chat_completions')]:
            with self.subTest(field=field), self.assertRaises(RuntimeError):
                controls.validate_subscription(dict(runtime, **{field: value}), {})

    def test_identity_never_substitutes_an_alias(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = dict(model=CONTROLS[0], provider=CONTROL_ROUTES[CONTROLS[0]])
            with self.assertRaises(RuntimeError):
                controls.record_identity(root, config, 'sonnet')
            controls.record_identity(root, config, config['model'])
            evidence = json.loads((root / 'identity.json').read_text())
            self.assertTrue(evidence['harness_differs'])
            self.assertTrue(evidence['subscription'])

    def test_mcp_exposes_only_existing_broker_tools(self):
        self.assertEqual([t['name'] for t in controls.mcp_tools('P')], ['bench_read', 'bench_write'])
        self.assertEqual([t['name'] for t in controls.mcp_tools('C')], ['bench_read', 'bench_write', 'bench_run'])

    def test_claude_init_fault_stops_worker_before_generation(self):
        events = [
            dict(tools=[], mcp_servers=[], mcp_server_errors=[dict(name='workspace', type='reserved_name')]),
            dict(tools=[]),
            dict(tools=['mcp__bench__bench_read']),
        ]
        for fields in events:
            with self.subTest(fields=fields), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                config = dict(model='claude-sonnet-5-5', provider='claude-subscription', family='P', prompt='unused')
                controls.dump(root / 'config.json', config)
                event = dict(type='system', subtype='init', model=config['model'], **fields)
                command = [sys.executable, '-c',
                           f'import time; print({json.dumps(event)!r}, flush=True); time.sleep(60)']
                with patch.object(controls, 'subscription_health', return_value=True), \
                        patch.object(controls, 'claude_command', return_value=(command, dict(os.environ))):
                    controls.claude_worker(root / 'config.json')
                result = json.loads((root / 'worker-result.json').read_text())
                self.assertEqual(result['status'], 'test_fault')
                self.assertIn('Claude MCP init', result['error'])
                self.assertEqual(result['samples'], [])
                self.assertIn('init', (root / 'events.jsonl').read_text())

    def test_claude_command_and_valid_init_use_bench_prefix(self):
        config = dict(model='claude-sonnet-5-5', family='C', prompt='task')
        command, _ = controls.claude_command(Path('/probe/config.json'), config)
        mcp = json.loads(command[command.index('--mcp-config') + 1])
        self.assertEqual(set(mcp['mcpServers']), {'bench'})
        controls.validate_claude_init(dict(tools=[f'mcp__bench__{t["name"]}'
                                                for t in controls.mcp_tools('C')]), 'C')

    def test_sonnet_only_round_accepts_two_measured_cells(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'controls'
            cells = controls.prepare_run(root, controls=('claude-sonnet-5-5',))
            self.assertEqual([(c['family'], c['level'], c['replicate']) for c in cells],
                             [('P', 1, 1), ('C', 1, 1)])

            def worker(command, cwd, log, *args, **kwargs):
                trial = log.parent
                config = json.loads((trial / 'config.json').read_text())
                controls.record_identity(trial, config, config['model'])
                controls.dump(trial / 'samples.json', [dict(tokens=42, usage_source='aggregate')])
                return dict(outcome='pass', reason='normal_exit')

            with patch.object(controls, 'monitor_process', side_effect=worker), \
                    patch('comparison.pilot.grade', return_value=dict(status='pass')), patch.object(page, 'main'):
                controls.execute(root)
            summary = json.loads((root / 'summary.json').read_text())
            self.assertEqual(summary['outcomes'], {'pass': 2, 'model_failure': 0, 'test_fault': 0})
            self.assertTrue(summary['acceptance_met'])

    def test_real_mcp_stdio_initialize_list_and_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'controls'
            controls.prepare_run(root)
            config_path = root / 'trial-0000/config.json'
            requests = [dict(jsonrpc='2.0', id=1, method='initialize', params={'protocolVersion': '2024-11-05'}),
                        dict(jsonrpc='2.0', method='notifications/initialized'),
                        dict(jsonrpc='2.0', id=2, method='tools/list'),
                        dict(jsonrpc='2.0', id=3, method='tools/call', params={'name': 'bench_read', 'arguments': {'path': 'README.txt'}})]
            result = subprocess.run([sys.executable, '-m', 'comparison.controls', '--mcp', str(config_path)],
                                    input='\n'.join(map(json.dumps, requests)) + '\n',
                                    capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr)
            replies = [json.loads(line) for line in result.stdout.splitlines()]
            self.assertEqual([r['id'] for r in replies], [1, 2, 3])
            self.assertEqual(len(replies[1]['result']['tools']), 2)
            self.assertIn('content', replies[2]['result'])

    def test_page_controls_are_separate_and_do_not_change_subject_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            artifacts = Path(tmp)
            root = artifacts / 'controls'
            cells = controls.prepare_run(root)
            runner = Runner(Journal(root / 'journal.jsonl'))
            for i, cell in enumerate(cells):
                trial = root / f'trial-{i:04}'
                classified = dict(status='pass', aggregate_tokens=71, wall_seconds=3.5)
                controls.dump(trial / 'classification.json', classified)
                controls.record_identity(trial, dict(model=cell['model'], provider=cell['route']), cell['model'])
                runner.outcome(cell['attempt_id'], 'pass', evidence=str(trial), grading=classified)
            state_path = artifacts / 'site-state.json'
            state_path.write_text('{"scored":{},"pilot":{}}')
            before = state_path.read_bytes()
            with patch.object(page, 'ARTIFACTS', artifacts), patch.object(page, 'runner_alive', return_value=False):
                rendered = page.render()
            self.assertIn('Controls smoke', rendered)
            self.assertIn('claude-sonnet-5-5', rendered)
            self.assertIn('gpt-6.1-terra', rendered)
            self.assertEqual(rendered.count('<td>71</td>'), 4)
            self.assertEqual(before, state_path.read_bytes())

    def test_subscription_cli_health_does_not_accept_api_key_login(self):
        result = subprocess.CompletedProcess([], 0, '{"loggedIn":true,"authMethod":"api_key"}', '')
        with patch.object(controls.subprocess, 'run', return_value=result):
            self.assertFalse(controls.subscription_health({'provider': 'claude-subscription'}))

    def test_execute_records_measurements_and_all_four_outcomes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'controls'
            controls.prepare_run(root)

            def worker(command, cwd, log, runner, attempt, *args, **kwargs):
                trial = log.parent
                config = json.loads((trial / 'config.json').read_text())
                controls.record_identity(trial, config, config['model'])
                controls.dump(trial / 'samples.json', [dict(tokens=42, usage_source='aggregate')])
                controls.dump(trial / 'worker-result.json', dict(status='completed'))
                return {'outcome': 'pass', 'reason': 'normal_exit'}

            with patch.object(controls, 'monitor_process', side_effect=worker), \
                    patch('comparison.pilot.grade', return_value={'status': 'model_failure'}), \
                    patch.object(page, 'main'):
                controls.execute(root)
            summary = json.loads((root / 'summary.json').read_text())
            self.assertEqual(summary['outcomes'], {'pass': 0, 'model_failure': 4, 'test_fault': 0})
            self.assertTrue(summary['acceptance_met'])
            for cell in summary['cells']:
                self.assertEqual(cell['aggregate_tokens'], 42)
                self.assertGreater(cell['wall_seconds'], 0)
                self.assertEqual(cell['identity']['model'], cell['model'])

    def test_execute_missing_real_identity_is_test_fault_not_model_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'controls'
            controls.prepare_run(root)
            with patch.object(controls, 'monitor_process', return_value={'outcome': 'pass', 'reason': 'normal_exit'}), \
                    patch('comparison.pilot.grade', return_value={'status': 'pass'}), patch.object(page, 'main'):
                controls.execute(root)
            summary = json.loads((root / 'summary.json').read_text())
            self.assertEqual(summary['outcomes']['test_fault'], 4)
            self.assertFalse(summary['acceptance_met'])
