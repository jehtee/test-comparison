from datetime import datetime
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from comparison.isolation import Workspace
from comparison.runtime import (Broker, MeasuredStream, Recorder,
                                engine_decode_timing, has_complete_tool_arguments)


# Excerpts from the retained initial-gate inferctl diagnostic (historical tool
# message 111124); only the peer address is replaced by a documentation address.
# Tool chunks/usage below are synthetic parser-test inputs, not gate evidence.
ENGINE_BASELINE = '''2026-11-28 03:48:08,733 - INFO - Prompt Cache: 2 sequences, 0.09 GB
2026-11-28 03:48:08,733 - INFO - - assistant: 2 sequences, 0.09 GB
2026-11-28 03:48:08,733 - INFO - - user: 0 sequences, 0.00 GB
2026-11-28 03:48:08,733 - INFO - - system: 0 sequences, 0.00 GB
'''
ENGINE_RESPONSE = '''192.0.2.10 - - [28/Nov/2026 03:48:08] "POST /v1/chat/completions HTTP/1.1" 200 -
2026-11-28 03:48:11,072 - INFO - Prompt processing progress: 1012/1013
2026-11-28 03:48:11,104 - INFO - Prompt processing progress: 1013/1013
2026-11-28 03:48:34,175 - INFO - Prompt Cache: 2 sequences, 0.14 GB
2026-11-28 03:48:34,175 - INFO - - assistant: 2 sequences, 0.14 GB
2026-11-28 03:48:34,175 - INFO - - user: 0 sequences, 0.00 GB
2026-11-28 03:48:34,175 - INFO - - system: 0 sequences, 0.00 GB
'''
ENGINE_NEXT_RESPONSE = '''192.0.2.10 - - [28/Nov/2026 03:48:34] "POST /v1/chat/completions HTTP/1.1" 200 -
2026-11-28 03:48:34,457 - INFO - Prompt processing progress: 23/24
2026-11-28 03:48:34,488 - INFO - Prompt processing progress: 24/24
2026-11-28 03:48:35,089 - INFO - Prompt Cache: 2 sequences, 0.14 GB
2026-11-28 03:48:35,089 - INFO - - assistant: 2 sequences, 0.14 GB
2026-11-28 03:48:35,089 - INFO - - user: 0 sequences, 0.00 GB
2026-11-28 03:48:35,089 - INFO - - system: 0 sequences, 0.00 GB
'''
BOUNDARY = datetime(2026, 11, 28, 3, 48, 8, 733000)


def buffered_chunks(tokens=2032):
    arguments = json.dumps({'text': 'x' * 4000})
    return [Chunk({'choices': [{'delta': {'role': 'assistant'}}]}),
            Chunk({'choices': [{'delta': {'tool_calls': [
                {'index': 0, 'function': {'name': 'bench_write', 'arguments': arguments}}]}}]}),
            Chunk({'choices': [{'delta': {'tool_calls': [
                {'index': 1, 'function': {'name': 'bench_write', 'arguments': arguments}}]}}]}),
            Chunk({'choices': [{'delta': {'tool_calls': [
                {'index': 2, 'function': {'name': 'bench_read', 'arguments': '{}'}}]},
                                  'finish_reason': 'tool_calls'}]}),
            Chunk({'choices': [], 'usage': {'completion_tokens': tokens,
                                           'prompt_tokens': 8798, 'total_tokens': 8798 + tokens}})]


class Chunk:
    def __init__(self, data):
        self.data = data

    def model_dump(self):
        return self.data


class RuntimeTests(unittest.TestCase):
    def test_stream_usage_excludes_prefill(self):
        with tempfile.TemporaryDirectory(dir=Path.home() / '.hermes/cache/scratch') as root:
            recorder = Recorder(Path(root))
            chunks = [Chunk({'choices': [{'delta': {'content': 'a'}}]}),
                      Chunk({'choices': [{'delta': {'tool_calls': [{'function': {'arguments': 'b'}}]}}]}),
                      Chunk({'choices': [], 'usage': {'completion_tokens': 101}})]
            # Both the iterator and recorder timestamp each chunk.
            with patch('comparison.runtime.time.monotonic', side_effect=[10, 10, 20, 20, 21, 22, 23]):
                self.assertEqual(len(list(MeasuredStream(chunks, recorder, 1, 0))), 3)
            sample = recorder.samples[0]
            self.assertEqual(sample['decode_seconds'], 10)
            self.assertEqual(sample['tokens_per_second'], 10)
            self.assertEqual(sample['meaningful_chunks'], 2)
            self.assertEqual(sample['request_start'], 0)

    def test_no_usage_is_not_invented(self):
        with tempfile.TemporaryDirectory(dir=Path.home() / '.hermes/cache/scratch') as root:
            recorder = Recorder(Path(root))
            list(MeasuredStream([Chunk({'choices': [{'delta': {'content': 'abc'}}]})], recorder, 1, 0))
            self.assertIsNone(recorder.samples[0]['tokens_per_second'])

    def test_public_tests_import_workspace_module_under_isolation(self):
        with tempfile.TemporaryDirectory(dir=Path.home() / '.hermes/cache/scratch') as root:
            root = Path(root)
            start = root / 'start'
            start.mkdir()
            (start / 'ledger.py').write_text('def total(values): return sum(values)\n')
            (start / 'test_public.py').write_text(
                'import ledger\nassert ledger.total([2, 3]) == 5\nprint("public-ok")\n')
            workspace = Workspace(root / 'spaces', start, ['ledger.py'])
            broker = Broker(workspace, {'family': 'C'}, Recorder(root))
            result = broker.run_public()
            self.assertEqual(result['returncode'], 0, result)
            self.assertIn('public-ok', result['output'])
            self.assertEqual(workspace.hashes(), workspace.initial_hashes)

    def test_gate_read_write_and_no_escape(self):
        with tempfile.TemporaryDirectory(dir=Path.home() / '.hermes/cache/scratch') as root:
            root = Path(root)
            start = root / 'start'
            start.mkdir()
            batches = [['a', 'b'], ['c', 'd'], ['e', 'f']]
            (start / 'fixture.json').write_text(json.dumps({'batches': batches}))
            workspace = Workspace(root / 'spaces', start, ['plan.json'])
            recorder = Recorder(root)
            broker = Broker(workspace, {'family': 'gate'}, recorder)
            self.assertTrue(broker.call('bench_write', {'text': '{}'})['rejected'])
            for stage, batch in enumerate(batches):
                self.assertEqual(broker.call('bench_read', {})['values'], batch)
                value = {'stage': stage, 'values': batch[::-1]}
                self.assertTrue(broker.call('bench_write', {'text': json.dumps(value)})['written'])
                self.assertEqual(json.loads((root / f'gate-output-{stage}.json').read_text()), value)
            self.assertEqual(broker.stage, 3)
            self.assertEqual(broker.call('bench_read', {}), {'done': True})
            self.assertTrue(broker.call('terminal', {})['rejected'])
            self.assertEqual(workspace.hashes()['fixture.json'], workspace.initial_hashes['fixture.json'])


class EngineTimingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=Path.home() / '.hermes/cache/scratch')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def recorder(self):
        recorder = Recorder(self.root)
        recorder.capture_engine = True
        recorder.engine_boundary = BOUNDARY
        recorder.engine_boundary_index = 0
        return recorder

    def test_real_log_format_uses_completed_prefill_not_http_or_partial_prefill(self):
        timing = engine_decode_timing(ENGINE_BASELINE + ENGINE_RESPONSE, BOUNDARY)
        self.assertEqual(timing['decode_seconds'], 23.071)
        self.assertEqual(timing['prefill_finished'], '2026-11-28 03:48:11,104')
        self.assertEqual(timing['generation_finished'], '2026-11-28 03:48:34,175')
        self.assertEqual(timing['prefill_tokens'], 1013)
        self.assertEqual(timing['prefill_line'], 7)
        self.assertEqual(timing['cache_line'], 8)

    def test_latest_pair_requires_sequential_watermark(self):
        text = ENGINE_BASELINE + ENGINE_RESPONSE + ENGINE_NEXT_RESPONSE
        timing = engine_decode_timing(text, datetime(2026, 11, 28, 3, 48, 34, 175000))
        self.assertEqual(timing['decode_seconds'], 0.601)
        self.assertEqual(timing['prefill_tokens'], 24)
        with self.assertRaises(ValueError):
            engine_decode_timing(text, BOUNDARY)

    def test_stale_missing_truncated_overlapping_and_incomplete_logs_reject(self):
        text = ENGINE_BASELINE + ENGINE_RESPONSE
        invalid = [
            (text, None),
            (text, datetime(2026, 11, 28, 3, 48, 34, 175000)),
            (ENGINE_BASELINE, BOUNDARY),
            (text.replace('1013/1013', '1012/1013'), BOUNDARY),
            (text.replace('Prompt Cache:', 'Missing Cache:'), BOUNDARY),
            (text + ENGINE_NEXT_RESPONSE.splitlines(keepends=True)[0], BOUNDARY),
            (text + ''.join(ENGINE_NEXT_RESPONSE.splitlines(keepends=True)[:3]), BOUNDARY),
            (text + ENGINE_NEXT_RESPONSE, BOUNDARY),
            (text.replace('03:48:34,175', '03:48:11,104'), BOUNDARY),
            (text.replace('03:48:34,175', '03:48:10,000'), BOUNDARY),
            (text.replace('"POST /v1/chat/completions HTTP/1.1"', '"GET /health HTTP/1.1"'), BOUNDARY),
            ('\n'.join(text.splitlines()[7:]), BOUNDARY),
        ]
        for log, boundary in invalid:
            with self.subTest(log=log, boundary=boundary), self.assertRaises(ValueError):
                engine_decode_timing(log, boundary)

    def test_buffered_first_meaningful_chunk_has_no_stream_rate(self):
        recorder = Recorder(self.root)
        with patch('comparison.runtime.subprocess.run') as run:
            list(MeasuredStream(buffered_chunks(), recorder, 1, 0))
        run.assert_not_called()
        sample = recorder.samples[0]
        self.assertTrue(sample['buffered_tool_arguments'])
        self.assertEqual(sample['meaningful_chunks'], 3)
        self.assertEqual(sample['tokens'], 2032)
        self.assertGreater(sample['stream_seconds'], 0)
        self.assertIsNone(sample['decode_seconds'])
        self.assertIsNone(sample['tokens_per_second'])
        self.assertIsNone(sample['speed_source'])

    def test_complete_tool_arguments_detection_including_legacy(self):
        for function in ({'arguments': '{}'}, {'arguments': '{"text":"payload"}'},
                         {'arguments': {'text': 'already decoded'}}):
            with self.subTest(function=function):
                self.assertTrue(has_complete_tool_arguments({'tool_calls': [{'function': function}]}))
                self.assertTrue(has_complete_tool_arguments({'function_call': function}))
        for delta in ({'content': 'abc'}, {'tool_calls': [{'function': {'arguments': '{"text":'}}]},
                      {'tool_calls': [{'function': {'name': 'bench_write', 'arguments': ''}}]}):
            self.assertFalse(has_complete_tool_arguments(delta))

    def test_buffered_stream_uses_exact_usage_and_persists_engine_provenance(self):
        recorder = self.recorder()
        text = ENGINE_BASELINE + ENGINE_RESPONSE
        with patch('comparison.runtime.subprocess.run',
                   return_value=SimpleNamespace(stdout=text, returncode=0)) as run:
            list(MeasuredStream(buffered_chunks(), recorder, 1, 0))
        from comparison.gates import CONTROLLER
        self.assertEqual(run.call_args.args[0], [*CONTROLLER, 'log', '--lines', '200'])
        sample = recorder.samples[0]
        self.assertEqual(sample['decode_seconds'], 23.071)
        self.assertEqual(sample['rate_numerator'], 2032)
        self.assertAlmostEqual(sample['tokens_per_second'], 2032 / 23.071)
        self.assertEqual(sample['speed_source'], 'mlx_engine_log')
        timing = sample['engine_timing']
        self.assertEqual(timing['completion_tokens'], sample['usage']['completion_tokens'])
        self.assertEqual(timing['path'], 'engine-log-1.txt')
        self.assertEqual(timing['sha256'], hashlib.sha256(text.encode()).hexdigest())
        self.assertEqual((self.root / timing['path']).read_text(), text)
        self.assertEqual(json.loads((self.root / 'samples.json').read_text())[0], sample)
        events = [json.loads(line) for line in (self.root / 'events.jsonl').read_text().splitlines()]
        self.assertEqual(events[-1]['engine_timing'], timing)

    def test_capture_failures_stale_and_wrong_index_never_fall_back_to_buffered_rate(self):
        cases = [SimpleNamespace(stdout=ENGINE_BASELINE, returncode=0),
                 SimpleNamespace(stdout='permission denied', returncode=1),
                 subprocess.TimeoutExpired(['inferctl', 'log'], 30),
                 SimpleNamespace(stdout=ENGINE_BASELINE + ENGINE_RESPONSE, returncode=0)]
        for position, outcome in enumerate(cases):
            with self.subTest(outcome=outcome):
                recorder = self.recorder()
                if position == 3:
                    recorder.engine_boundary_index = 7
                fake_run = Mock(side_effect=outcome) if isinstance(outcome, Exception) else Mock(return_value=outcome)
                with patch('comparison.runtime.subprocess.run', new=fake_run):
                    list(MeasuredStream(buffered_chunks(), recorder, 1, 0))
                sample = recorder.samples[0]
                self.assertIsNone(sample['tokens_per_second'])
                self.assertIsNone(sample['decode_seconds'])
                self.assertIn('error', sample['engine_log'])

    def test_single_buffered_chunk_can_use_engine_time_but_never_arrival_time(self):
        recorder = self.recorder()
        chunks = buffered_chunks()
        with patch('comparison.runtime.subprocess.run', return_value=SimpleNamespace(
                stdout=ENGINE_BASELINE + ENGINE_RESPONSE, returncode=0)):
            list(MeasuredStream([chunks[1], chunks[-1]], recorder, 1, 0))
        sample = recorder.samples[0]
        self.assertEqual(sample['meaningful_chunks'], 1)
        self.assertEqual(sample['stream_seconds'], 0)
        self.assertEqual(sample['decode_seconds'], 23.071)
        self.assertAlmostEqual(sample['tokens_per_second'], 2032 / 23.071)
        self.assertEqual(sample['speed_source'], 'mlx_engine_log')

    def test_unbuffered_content_retains_original_stream_measurement(self):
        recorder = self.recorder()
        chunks = [Chunk({'choices': [{'delta': {'content': 'a'}}]}),
                  Chunk({'choices': [{'delta': {'content': 'b'}}]}),
                  Chunk({'choices': [], 'usage': {'completion_tokens': 101}})]
        with patch('comparison.runtime.time.monotonic', side_effect=[10, 10, 20, 20, 21, 22, 23]), \
                patch('comparison.runtime.subprocess.run', return_value=SimpleNamespace(
                    stdout='engine unavailable', returncode=1)):
            list(MeasuredStream(chunks, recorder, 1, 0))
        sample = recorder.samples[0]
        self.assertFalse(sample['buffered_tool_arguments'])
        self.assertEqual(sample['decode_seconds'], 10)
        self.assertEqual(sample['rate_numerator'], 100)
        self.assertEqual(sample['tokens_per_second'], 10)
        self.assertEqual(sample['speed_source'], 'stream_first_to_last')

    def test_malformed_engine_timestamp_is_missing_telemetry_not_worker_fault(self):
        recorder = self.recorder()
        with patch('comparison.runtime.subprocess.run', return_value=SimpleNamespace(
                stdout=ENGINE_RESPONSE.replace('2026-11-28', '2026-99-28'), returncode=0)):
            list(MeasuredStream(buffered_chunks(), recorder, 1, 0))
        self.assertIsNone(recorder.samples[0]['tokens_per_second'])
        self.assertIn('error', recorder.samples[0]['engine_log'])
        self.assertIsNone(recorder.engine_boundary)

    def test_engine_timing_does_not_invent_usage(self):
        recorder = self.recorder()
        chunks = buffered_chunks()
        chunks[-1] = Chunk({'choices': []})
        with patch('comparison.runtime.subprocess.run', return_value=SimpleNamespace(
                stdout=ENGINE_BASELINE + ENGINE_RESPONSE, returncode=0)):
            list(MeasuredStream(chunks, recorder, 1, 0))
        self.assertIsNone(recorder.samples[0]['tokens'])
        self.assertIsNone(recorder.samples[0]['tokens_per_second'])

    def test_interrupted_stream_has_no_rate_or_engine_association(self):
        recorder = self.recorder()
        released = Mock()
        def broken():
            yield from buffered_chunks()[:2]
            raise RuntimeError('synthetic interrupted stream')
        with patch('comparison.runtime.subprocess.run') as run:
            with self.assertRaisesRegex(RuntimeError, 'interrupted stream'):
                list(MeasuredStream(broken(), recorder, 1, 0, release=released))
        run.assert_not_called()
        released.assert_called_once()
        self.assertFalse(recorder.samples[0]['complete'])
        self.assertIsNone(recorder.samples[0]['tokens_per_second'])
        self.assertIsNone(recorder.engine_boundary)

    def test_instrumentation_captures_before_next_request_and_rejects_overlap(self):
        root = self.root
        class Completions:
            def create(self, **kwargs):
                if kwargs['request_number'] == 2:
                    self_test.assertTrue((root / 'engine-log-1.txt').exists())
                return buffered_chunks()
        self_test = self
        module = SimpleNamespace(Completions=Completions)
        logs = [ENGINE_BASELINE, ENGINE_BASELINE + ENGINE_RESPONSE,
                ENGINE_BASELINE + ENGINE_RESPONSE + ENGINE_NEXT_RESPONSE]
        with patch.dict('sys.modules', {'openai.resources.chat.completions': module}), \
                patch('comparison.runtime.subprocess.run', side_effect=[
                    SimpleNamespace(stdout=text, returncode=0) for text in logs]) as run:
            recorder = Recorder(root)
            recorder.instrument()
            client = Completions()
            first = client.create(stream=True, request_number=1)
            with self.assertRaisesRegex(RuntimeError, 'one sequential inference request'):
                client.create(stream=True, request_number=2)
            list(first)
            list(client.create(stream=True, request_number=2))
        self.assertEqual(run.call_count, 3)
        self.assertEqual((root / 'engine-log-before.txt').read_text(), ENGINE_BASELINE)
        self.assertEqual(recorder.samples[0]['decode_seconds'], 23.071)
        self.assertEqual(recorder.samples[1]['decode_seconds'], 0.601)
        self.assertEqual([sample['index'] for sample in recorder.samples], [1, 2])
        self.assertFalse(recorder.request_lock.locked())


if __name__ == '__main__':
    unittest.main()
