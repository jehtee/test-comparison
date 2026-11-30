import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from comparison.isolation import Workspace
from comparison.runtime import Broker, MeasuredStream, Recorder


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
    def test_stream_retains_raw_chunks_usage_completion_without_speed(self):
        with tempfile.TemporaryDirectory(dir=Path.home() / '.hermes/cache/scratch') as root:
            recorder = Recorder(Path(root))
            chunks = buffered_chunks()
            with patch('comparison.runtime.subprocess.run') as run:
                self.assertEqual(list(MeasuredStream(chunks, recorder, 1, 0)), chunks)
            run.assert_not_called()
            sample = recorder.samples[0]
            self.assertEqual(sample['tokens'], 2032)
            self.assertTrue(sample['complete'])
            self.assertEqual(sample['chunks'], len(chunks))
            self.assertEqual(sample['finishes'], ['tool_calls'])
            self.assertFalse({'tokens_per_second', 'engine_timing', 'decode_seconds'} & sample.keys())
            events = [json.loads(line) for line in (Path(root) / 'events.jsonl').read_text().splitlines()]
            self.assertEqual([e['chunk'] for e in events if e['kind'] == 'stream'],
                             [c.data for c in chunks])
            self.assertEqual(events[-2]['kind'], 'usage')
            self.assertEqual(events[-1]['kind'], 'completion')
            self.assertEqual(json.loads((Path(root) / 'samples.json').read_text()), [sample])

    def test_no_usage_uses_labeled_streamed_count(self):
        with tempfile.TemporaryDirectory(dir=Path.home() / '.hermes/cache/scratch') as root:
            recorder = Recorder(Path(root))
            list(MeasuredStream([Chunk({'choices': [{'delta': {'content': 'abc'}}]})], recorder, 1, 0))
            self.assertIsNone(recorder.samples[0]['usage'])
            self.assertEqual(recorder.samples[0]['tokens'], 1)
            self.assertEqual(recorder.samples[0]['usage_source'], 'streamed')

    def test_interrupted_stream_records_incomplete_and_releases(self):
        with tempfile.TemporaryDirectory(dir=Path.home() / '.hermes/cache/scratch') as root:
            recorder = Recorder(Path(root))
            release = Mock()
            def broken():
                yield buffered_chunks()[0]
                raise RuntimeError('interrupted')
            with self.assertRaisesRegex(RuntimeError, 'interrupted'):
                list(MeasuredStream(broken(), recorder, 1, 0, release=release))
            release.assert_called_once()
            self.assertFalse(recorder.samples[0]['complete'])

    def test_instrument_records_request_and_rejects_overlap_without_host_access(self):
        with tempfile.TemporaryDirectory(dir=Path.home() / '.hermes/cache/scratch') as root:
            class Completions:
                def create(self, **kwargs):
                    return buffered_chunks() if kwargs.get('stream') else Chunk({'usage': {'completion_tokens': 3}})
            with patch.dict('sys.modules', {'openai.resources.chat.completions': SimpleNamespace(Completions=Completions)}), \
                    patch('comparison.runtime.subprocess.run') as run:
                recorder = Recorder(Path(root))
                recorder.instrument()
                client = Completions()
                first = client.create(stream=True, model='synthetic')
                with self.assertRaisesRegex(RuntimeError, 'one sequential inference request'):
                    client.create(stream=True)
                list(first)
                client.create(stream=False)
            run.assert_not_called()
            self.assertEqual([s['index'] for s in recorder.samples], [1, 2])
            self.assertFalse(recorder.request_lock.locked())
            events = [json.loads(line) for line in (Path(root) / 'events.jsonl').read_text().splitlines()]
            self.assertEqual(events[0]['request'], {'stream': True, 'model': 'synthetic'})

    def test_raw_stream_bytes_include_partial_frames_and_keepalives(self):
        with tempfile.TemporaryDirectory(dir=Path.home() / '.hermes/cache/scratch') as folder:
            root = Path(folder)
            raw = [b': keepalive\n\n', b'da', b'ta: partial']
            wire = SimpleNamespace(iter_raw=lambda chunk_size=None: iter(raw))
            class Response:
                response = wire
                def __iter__(self):
                    for _ in self.response.iter_raw():
                        pass
                    return iter(buffered_chunks())
            class Completions:
                def create(self, **kwargs):
                    return Response()
            with patch.dict('sys.modules', {'openai.resources.chat.completions': SimpleNamespace(Completions=Completions)}):
                recorder = Recorder(root)
                recorder.instrument()
                list(Completions().create(stream=True))
            self.assertEqual((root / 'response-stream.bin').read_bytes(), b''.join(raw))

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
