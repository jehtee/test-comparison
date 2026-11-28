import io
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from comparison.probes import collect_sse, main, run_probes


def sse(tokens=512, usage=True, done=True, chunks=2, finish='stop'):
    events: list[dict] = [{'choices': [{'delta': {'role': 'assistant'}}]}]
    for index in range(chunks):
        key = 'reasoning_content' if index == 0 else 'content'
        events.append({'choices': [{'delta': {key: 'synthetic text'}}]})
    events.append({'choices': [{'delta': {}, 'finish_reason': finish}]})
    if usage:
        events.append({'choices': [], 'usage': {'prompt_tokens': 8,
                      'completion_tokens': tokens, 'total_tokens': 8 + tokens}})
    wire = b''.join(b'data: ' + json.dumps(e).encode() + b'\r\n\r\n' for e in events)
    return wire + (b'data: [DONE]\r\n\r\n' if done else b'')


class ProbeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=Path.home() / '.hermes/cache/scratch')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def collect(self, **kwargs):
        wire = sse(**kwargs)
        # Per-line receipt times: role=1, reasoning=3, content=5, finish=7,
        # usage=9, DONE=11. Only 3..5 is the decode interval.
        sample = collect_sse(io.BytesIO(wire), self.root, iter(range(30)).__next__)
        self.assertEqual((self.root / 'response.sse').read_bytes(), wire)
        self.assertEqual(json.loads((self.root / 'sample.json').read_text()), sample)
        return sample

    def test_exact_rate_and_raw_evidence(self):
        sample = self.collect()
        self.assertEqual(sample['faults'], [])
        self.assertEqual(sample['first'], 3)
        self.assertEqual(sample['last'], 5)
        self.assertEqual(sample['rate_numerator'], 511)
        self.assertEqual(sample['tokens_per_second'], 255.5)
        rows = [json.loads(line) for line in (self.root / 'timing.jsonl').read_text().splitlines()]
        self.assertEqual(sum(row['bytes'] for row in rows), len(sse()))
        self.assertEqual(json.loads((self.root / 'usage.json').read_text()), sample['usage'])

    def test_short_missing_usage_invalid_tokens_done_and_chunks_fail_closed(self):
        for kwargs, fault in [({'tokens': 511}, 'short_completion'),
                              ({'usage': False}, 'missing_usage'),
                              ({'tokens': -1}, 'invalid_completion_tokens'),
                              ({'tokens': 769}, 'invalid_completion_tokens'),
                              ({'tokens': 512.0}, 'invalid_completion_tokens'),
                              ({'tokens': True}, 'invalid_completion_tokens'),
                              ({'done': False}, 'missing_done'),
                              ({'chunks': 1}, 'insufficient_meaningful_chunks'),
                              ({'finish': 'tool_calls'}, 'invalid_finish_reason')]:
            with self.subTest(kwargs=kwargs):
                sample = self.collect(**kwargs)
                self.assertIsNone(sample['tokens_per_second'])
                self.assertIn(fault, sample['faults'])

    def test_malformed_sse_retained_and_faulted(self):
        wire = b'data: {invalid}\n\n'
        sample = collect_sse(io.BytesIO(wire), self.root)
        self.assertIn('stream_error:JSONDecodeError', sample['faults'])
        self.assertEqual((self.root / 'response.sse').read_bytes(), wire)
        self.assertIsNone(sample['tokens_per_second'])

    def test_three_direct_requests_no_tools_and_no_credentials_in_evidence(self):
        requests = []
        def opener(request, timeout):
            requests.append(request)
            return io.BytesIO(sse())
        samples = run_probes({'base_url': 'http://example.invalid/v1', 'api_key': 'SECRET'},
                             'synthetic', self.root, opener=opener)
        self.assertEqual(len(requests), 3)
        self.assertEqual(len(samples), 3)
        for index, request in enumerate(requests, 1):
            body = json.loads(request.data)
            self.assertNotIn('tools', body)
            self.assertEqual(body['max_tokens'], 768)
            self.assertEqual(body['stream_options'], {'include_usage': True})
            self.assertIn('at least 512 output tokens', body['messages'][0]['content'])
            self.assertEqual(request.full_url, 'http://example.invalid/v1/chat/completions')
            for path in (self.root / f'probe-{index}').iterdir():
                self.assertNotIn('SECRET', path.read_text())

    def test_request_error_does_not_leak_exception_credentials(self):
        def opener(*args, **kwargs):
            raise OSError('SECRET header and url')
        samples = run_probes({'base_url': 'http://example.invalid/v1', 'api_key': 'SECRET'},
                             'synthetic', self.root, opener=opener)
        self.assertTrue(all(s['tokens_per_second'] is None for s in samples))
        for directory in self.root.iterdir():
            for path in directory.iterdir():
                self.assertNotIn('SECRET', path.read_text())

    def test_real_urllib_against_synthetic_loopback_sse(self):
        from http.server import BaseHTTPRequestHandler, HTTPServer
        import threading
        received = []
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                received.append((self.path, json.loads(self.rfile.read(int(self.headers['Content-Length'])))))
                self.send_response(200)
                self.send_header('Content-Type', 'text/event-stream')
                self.end_headers()
                self.wfile.write(sse())
            def log_message(self, format, *args):
                pass
        server = HTTPServer(('127.0.0.1', 0), Handler)
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            samples = run_probes({'base_url': f'http://127.0.0.1:{server.server_port}/v1',
                                  'api_key': 'synthetic'}, 'synthetic', self.root,
                                 clock=iter(range(100)).__next__)
        finally:
            server.shutdown()
            thread.join()
            server.server_close()
        self.assertEqual(len(received), 3)
        self.assertTrue(all(path == '/v1/chat/completions' for path, body in received))
        self.assertTrue(all(sample['tokens_per_second'] == 255.5 for sample in samples))

    def test_cli_resolves_provider_before_isolated_home(self):
        config = self.root / 'config.json'
        config.write_text(json.dumps({'model': 'synthetic'}))
        def resolve(**kwargs):
            self.assertEqual(kwargs, {'requested': 'adlerbot', 'target_model': 'synthetic'})
            self.assertEqual(os.environ['HERMES_HOME'], 'original-home')
            return {'source': 'custom_provider:adlerbot', 'api_key': 'SECRET'}
        with patch.dict(os.environ, {'HERMES_HOME': 'original-home'}), \
                patch.dict('sys.modules', {'hermes_cli.runtime_provider': SimpleNamespace(resolve_runtime_provider=resolve)}), \
                patch('sys.argv', ['comparison.probes', str(config)]), \
                patch('comparison.probes.run_probes', return_value=[]) as run:
            main()
            self.assertEqual(os.environ['HERMES_HOME'], str(self.root / 'probe-hermes-home'))
            run.assert_called_once()


if __name__ == '__main__':
    unittest.main()
