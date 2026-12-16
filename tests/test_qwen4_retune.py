"""Lifecycle and evidence checks only; no subject inference."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import subprocess
import threading
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from comparison import qwen4_retune as run
from comparison import tuning


class RetuneTests(unittest.TestCase):
    def setUp(self):
        class Upstream(BaseHTTPRequestHandler):
            def do_POST(self):
                self.rfile.read(int(self.headers['Content-Length']))
                self.do_GET()

            def do_GET(self):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{"models": []}')

            def log_message(self, format, *args):
                pass

        self.upstream = ThreadingHTTPServer(('127.0.0.1', 0), Upstream)
        threading.Thread(target=self.upstream.serve_forever, daemon=True).start()
        popen = subprocess.Popen

        def launch(command, **kwargs):
            return popen(command + ['--upstream',
                f'http://127.0.0.1:{self.upstream.server_port}'], **kwargs)

        self.launcher = patch.object(run.subprocess, 'Popen', side_effect=launch)
        self.launcher.start()
        self.addCleanup(self.upstream.server_close)
        self.addCleanup(self.upstream.shutdown)
        self.addCleanup(self.launcher.stop)

    def test_flash_selection_keeps_false_as_baseline_only(self):
        setups = [dict(thinking={'request_overrides': {'extra_body': {'think': value}}},
                       sampling={}) for value in (False, True, 'high')]
        rows = [dict(candidate=i, holdout=False, cell=cell, outcome='pass',
                     tokens_per_second=speed)
                for i, speed in enumerate((60, 40, 50)) for cell in tuning.CELLS]
        self.assertEqual(tuning.select_candidate(rows, 3, setups), 0)
        self.assertEqual(tuning.select_candidate(rows, 3, setups, require_thinking=True), 2)

    def test_existing_space_and_explicit_native_controls(self):
        axes = dict(context=[{'context_length': run.NUM_CTX}],
                    thinking=[{}], sampling=[{'request_overrides': {'temperature': 1}},
                                            {'request_overrides': {'temperature': .7}}],
                    session=[{}], subagents=[{}])
        with tempfile.TemporaryDirectory() as folder:
            prior = Path(folder) / 'manifest.json'
            prior.write_text(json.dumps({'routes': {run.MODEL: {'options': axes}}}))
            with patch.object(run, 'PRIOR', prior), patch.object(
                    run, 'checked_tuning_kwargs', side_effect=lambda s, _: {
                        'request_overrides': {**s['thinking']['request_overrides'],
                                              **s['sampling']['request_overrides']}}):
                manifest = run.build_manifest({})
        route = manifest['routes'][run.MODEL]
        setups = tuning.candidates(route['options'])
        self.assertEqual(len(setups), 6)
        self.assertTrue({False, 'low', 'high', 'xhigh'} <= {
            s['thinking']['request_overrides']['extra_body']['think'] for s in setups})
        for axis in ('context', 'sampling', 'session', 'subagents'):
            self.assertEqual(route['options'][axis], axes[axis])
        for setup in setups:
            wire = route['probe_overrides'][tuning.fingerprint(setup)]
            self.assertNotIn('extra_body', wire)
            self.assertEqual(wire['think'], setup['thinking']['request_overrides']['extra_body']['think'])
            self.assertFalse(tuning.thinking_with_greedy(setup))

    def test_inkling_existing_axes_and_boolean_controls(self):
        model = 'inkling-2-mini'
        axes = dict(context=[{'context_length': 80912}, {'context_length': 1048576}],
                    thinking=[{}], sampling=[{}], session=[{}], subagents=[{}])
        with tempfile.TemporaryDirectory() as folder:
            prior = Path(folder) / 'manifest.json'
            prior.write_text(json.dumps({'routes': {model: {'options': axes}}}))
            with patch.object(run, 'MODEL', model), patch.object(run, 'PRIOR', prior), patch.object(
                    run, 'checked_tuning_kwargs', side_effect=lambda s, _: {
                        'request_overrides': s['thinking']['request_overrides']}):
                route = run.build_manifest({})['routes'][model]
        setups = tuning.candidates(route['options'])
        self.assertEqual(len(setups), 7)
        for axis in ('context', 'sampling', 'session', 'subagents'):
            self.assertEqual(route['options'][axis], axes[axis])
        self.assertEqual({s['thinking']['request_overrides']['extra_body']['think']
                          for s in setups if s['thinking'] is not None},
                         {False, True, 'low', 'medium', 'high', 'xhigh', 'max'})
        for value in (False, True, 'high'):
            setup = dict(sampling={'request_overrides': {'temperature': 0}},
                         thinking={'request_overrides': {'extra_body': {'think': value}}})
            assert setup['thinking'] is not None
            self.assertEqual(tuning.thinking_with_greedy(setup), value is not False)

    def test_inkling_local_shim_uses_candidate_context(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(run, 'MODEL', 'inkling-2-mini'):
            controller = run.ShimTuning(Path(folder), {}, subjects=(run.MODEL,))
            setup = dict(context={'context_length': 80912},
                         thinking={'request_overrides': {'extra_body': {'think': True}}})
            try:
                controller.ensure_shim(0, setup, 'tasks')
                command = controller.process.args
                self.assertIn('inkling-2-mini', command)
                self.assertIn('true', command)
                self.assertIn('80912', command)
                self.assertEqual(json.loads((Path(folder) / 'shim-live.json').read_text())['num_ctx'], 80912)
                process = controller.process
            finally:
                controller.stop_shim()
            self.assertIsNotNone(process.poll())

    def test_totals_exclude_speed_and_holdouts_and_reject_empty_thinking(self):
        setups = [{'thinking': {'request_overrides': {'extra_body': {'think': level}}}}
                  for level in (False, 'high')]
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for index, level in enumerate((False, 'high')):
                row = dict(think=level, num_ctx=run.NUM_CTX, complete=True,
                           thinking_chars=0 if level is False else 42)
                for phase in ('tasks', 'speed', 'holdout'):
                    (root / f'shim-{index}-{phase}.jsonl').write_text(json.dumps(row) + '\n')
            totals = run.engagement(root, setups)
            self.assertEqual([r['thinking_chars'] for r in totals], [0, 42])
            self.assertTrue(all(r['passed'] for r in totals))
            (root / 'shim-1-tasks.jsonl').write_text('')
            self.assertFalse(run.engagement(root, setups)[1]['passed'])

    def test_real_local_shim_liveness_and_cleanup_without_generation(self):
        with tempfile.TemporaryDirectory() as folder:
            controller = run.ShimTuning(Path(folder), {}, subjects=(run.MODEL,))
            setup = {'thinking': {'request_overrides': {'extra_body': {'think': 'high'}}}}
            try:
                controller.ensure_shim(0, setup, 'tasks')
                process = controller.process
                self.assertIsNone(process.poll())
                controller.ensure_shim(0, setup, 'tasks')
                self.assertIs(controller.process, process)
                live = json.loads((Path(folder) / 'shim-live.json').read_text())
                self.assertEqual(live['num_ctx'], run.NUM_CTX)
                controller.ensure_shim(1, setup, 'tasks')
                self.assertIsNotNone(process.poll())
                replacement = controller.process
            finally:
                controller.stop_shim()
            self.assertIsNotNone(replacement.poll())
