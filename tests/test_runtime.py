import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from comparison.isolation import Workspace
from comparison.runtime import Broker, MeasuredStream, Recorder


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


if __name__ == '__main__':
    unittest.main()
