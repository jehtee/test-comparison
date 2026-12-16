import io
import json
from pathlib import Path
import tempfile
import threading
from typing import Any
import unittest
from unittest.mock import patch
from urllib.request import Request, urlopen
from http.server import ThreadingHTTPServer

from comparison.qwen4_shim import (
    BASE_URL, MODEL, Handler, finish, native_request, openai_message, route, usage,
)


class ShimTests(unittest.TestCase):
    def test_startup_unloads_and_confirms_absence_before_serving(self):
        from comparison import qwen4_shim as shim
        from unittest.mock import MagicMock
        events = []
        resident = {'models': [{'model': MODEL, 'context_length': 262144}]}
        responses = [dict(done=True), resident, {'models': []}]

        def opened(request, **kwargs):
            if isinstance(request, Request):
                self.assertEqual(request.full_url, shim.UPSTREAM + '/api/generate')
                assert isinstance(request.data, bytes)
                self.assertEqual(json.loads(request.data), dict(model=MODEL, keep_alive=0))
                events.append('unload')
            else:
                self.assertEqual(request, shim.UPSTREAM + '/api/ps')
                events.append('ps')
            response = MagicMock()
            response.__enter__.return_value = io.StringIO(json.dumps(responses.pop(0)))
            return response

        def server(*args):
            self.assertEqual(events, ['unload', 'ps', 'ps'])
            return MagicMock()

        with tempfile.TemporaryDirectory() as folder, patch('sys.argv', [
                'shim', '--log', str(Path(folder) / 'requests.jsonl')]), patch.object(
                shim, 'urlopen', side_effect=opened), patch.object(
                shim.time, 'sleep'), patch.object(shim, 'ThreadingHTTPServer', side_effect=server):
            shim.main()
        self.assertEqual(responses, [])

    def test_request_and_tool_round_trip(self):
        call = {'id': 'call_abc', 'type': 'function',
                'function': {'name': 'read', 'arguments': '{"path":"a"}'}}
        body = dict(model=MODEL, reasoning_effort='none', think='high', tools=[{'type': 'function'}],
                    messages=[{'role': 'assistant', 'tool_calls': [call], 'reasoning_content': 'reason'},
                              {'role': 'tool', 'tool_call_id': 'call_abc', 'content': 'ok'}],
                    temperature=1, max_tokens=99, options={'num_ctx': 1})
        native = native_request(body, False, 65536)
        self.assertEqual(native['think'], 'high')
        self.assertEqual(native['options'], {'num_ctx': 65536, 'temperature': 1, 'num_predict': 99})
        self.assertEqual(native['tools'], body['tools'])
        self.assertEqual(native['messages'][1]['tool_name'], 'read')
        self.assertEqual(native['messages'][0]['tool_calls'][0]['function']['arguments'], {'path': 'a'})
        mapped = openai_message(dict(content='ok', thinking='reason',
                                    tool_calls=native['messages'][0]['tool_calls']))
        self.assertTrue(mapped['tool_calls'][0]['id'].startswith('call_'))
        self.assertEqual(mapped['reasoning_content'], 'reason')
        self.assertEqual(json.loads(mapped['tool_calls'][0]['function']['arguments']), {'path': 'a'})
        body['think'] = False
        self.assertIs(native_request(body, 'high', 65536)['think'], False)
        body.pop('think')
        self.assertIs(native_request(body, 'high', 65536)['think'], False)
        body['model'] = 'other'
        with self.assertRaises(ValueError):
            native_request(body, 'high', 65536)

    def test_route_finish_usage(self):
        runtime = {'base_url': 'original', 'provider': 'unchanged'}
        self.assertEqual(route(runtime, 'inkling-2-mini'), dict(runtime, base_url=BASE_URL))
        self.assertEqual(route(runtime, 'qwen3.8-flash-next:125b-mlx'), dict(runtime, base_url=BASE_URL))
        self.assertIs(route(runtime, 'other'), runtime)
        self.assertEqual(route(runtime, MODEL), dict(runtime, base_url=BASE_URL))
        self.assertEqual(usage({'prompt_eval_count': 3, 'eval_count': 4}),
                         dict(prompt_tokens=3, completion_tokens=4, total_tokens=7))
        self.assertEqual(finish({}, 1), 'tool_calls')
        self.assertEqual(finish({'done_reason': 'length'}, 1), 'length')
        self.assertEqual(finish({}, 0), 'stop')

    def test_parameterised_model(self):
        body = dict(model='inkling-2-mini', messages=[], think=True)
        native = native_request(body, 'high', 65536, 'inkling-2-mini')
        self.assertEqual(native['model'], 'inkling-2-mini')
        self.assertIs(native['think'], True)
        with self.assertRaises(ValueError):
            native_request(body, 'high', 65536)

    def test_http_stream_and_nonstream(self):
        with tempfile.TemporaryDirectory() as root:
            server: Any = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
            server.model = MODEL
            server.think, server.num_ctx = 'high', 65536
            server.upstream, server.log_path = 'http://upstream', Path(root) / 'log.jsonl'
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            raw = dict(message=dict(content='done', thinking='reason', tool_calls=[
                {'function': {'name': 'read', 'arguments': {}}}]), done=True,
                prompt_eval_count=3, eval_count=4)
            try:
                for model, stream in ((MODEL, False), (MODEL, True),
                                      ('inkling-2-mini', False), ('inkling-2-mini', True),
                                      ('qwen3.8-flash-next:125b-mlx', False),
                                      ('qwen3.8-flash-next:125b-mlx', True)):
                    server.model = model
                    wire = json.dumps(raw).encode() + (b'\n' if stream else b'')
                    with patch('comparison.qwen4_shim.urlopen', return_value=io.BytesIO(wire)) as upstream:
                        request = Request(f'http://127.0.0.1:{server.server_port}/v1/chat/completions',
                            data=json.dumps(dict(model=model, messages=[], stream=stream,
                                                 stream_options={'include_usage': True})).encode())
                        with urlopen(request) as response:
                            result = response.read().decode()
                        self.assertEqual(json.loads(upstream.call_args.args[0].data)['model'], model)
                        self.assertEqual(json.loads(upstream.call_args.args[0].data)['options']['num_ctx'], 65536)
                        if stream:
                            self.assertIn('data: [DONE]', result)
                            chunks = [json.loads(line[6:]) for line in result.splitlines()
                                      if line.startswith('data: {')]
                            self.assertEqual(chunks[0]['choices'][0]['delta']['reasoning_content'], 'reason')
                            self.assertEqual(chunks[-2]['choices'][0]['finish_reason'], 'tool_calls')
                            self.assertEqual(chunks[-1]['usage']['completion_tokens'], 4)
                        else:
                            result = json.loads(result)
                            self.assertEqual(result['choices'][0]['finish_reason'], 'tool_calls')
                            self.assertNotIn('index', result['choices'][0]['message']['tool_calls'][0])
            finally:
                server.shutdown()
                server.server_close()
                worker.join()
            records = [json.loads(line) for line in server.log_path.read_text().splitlines()]
            self.assertEqual([r['thinking_chars'] for r in records], [6] * 6)
            self.assertTrue(all(r['complete'] for r in records))
