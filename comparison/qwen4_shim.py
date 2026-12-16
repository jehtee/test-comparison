"""Local, model-parameterised OpenAI chat-completions to native Ollama adapter.

Run: python3 -m comparison.qwen4_shim --log /absolute/path/requests.jsonl
No credentials, prompts, thinking text or tool arguments are logged.
"""
import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import time
from typing import Any
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import uuid

MODEL = 'qwen4:35b-a3b-nvfp4'
BASE_URL = 'http://127.0.0.1:18084/v1'
UPSTREAM = 'http://192.168.40.110:8080'
NUM_CTX = 65536


def route(runtime, model):
    """Route approved thinking models; retain the resolved provider identity."""
    return dict(runtime, base_url=BASE_URL) if model in (MODEL, 'inkling-2-mini', 'qwen3.8-flash-next:125b-mlx') else runtime


def thinking(value):
    if value in ('none', 'off', 'false'):
        return False
    if value == 'true':
        return True
    if isinstance(value, bool) or value in ('low', 'medium', 'high', 'xhigh', 'max'):
        return value
    raise ValueError('think must be true, false or an Ollama thinking level')


def native_request(body, default_think, num_ctx, model=MODEL) -> dict[str, Any]:
    if body.get('model') != model:
        raise ValueError('this shim serves only ' + model)
    names = {}
    messages = []
    for source in body['messages']:
        message = {'role': source['role'], 'content': source.get('content') or ''}
        if source.get('reasoning_content'):
            message['thinking'] = source['reasoning_content']
        if source.get('tool_calls'):
            calls = []
            for call in source['tool_calls']:
                function = dict(call['function'])
                names[call['id']] = function['name']
                if isinstance(function['arguments'], str):
                    function['arguments'] = json.loads(function['arguments'])
                calls.append({'function': function})
            message['tool_calls'] = calls
        if source['role'] == 'tool':
            message['tool_name'] = names[source['tool_call_id']]
        messages.append(message)
    options = dict(body.get('options') or {})
    for key in ('temperature', 'top_p', 'top_k', 'min_p', 'seed', 'presence_penalty',
                'frequency_penalty', 'repeat_penalty', 'stop'):
        if body.get(key) is not None:
            options[key] = body[key]
    limit = body.get('max_completion_tokens', body.get('max_tokens'))
    if limit is not None:
        options['num_predict'] = limit
    options['num_ctx'] = num_ctx
    value = body.get('think', body.get('reasoning_effort', default_think))
    result = dict(model=model, messages=messages, options=options,
                  think=thinking(default_think if value is None else value),
                  stream=bool(body.get('stream', False)))
    if body.get('tools'):
        result['tools'] = body['tools']
    return result


def openai_message(native, offset=0) -> dict[str, Any]:
    message = {'role': 'assistant', 'content': native.get('content') or ''}
    if native.get('thinking'):
        message['reasoning_content'] = native['thinking']
    if native.get('tool_calls'):
        message['tool_calls'] = [dict(
            index=offset + index, id='call_' + uuid.uuid4().hex, type='function',
            function=dict(name=call['function']['name'],
                          arguments=json.dumps(call['function'].get('arguments', {}))))
            for index, call in enumerate(native['tool_calls'])]
    return message


def usage(native):
    prompt, completion = native.get('prompt_eval_count', 0), native.get('eval_count', 0)
    return dict(prompt_tokens=prompt, completion_tokens=completion, total_tokens=prompt + completion)


def finish(native, calls):
    if native.get('done_reason') == 'length':
        return 'length'
    return 'tool_calls' if calls else 'stop'


class Handler(BaseHTTPRequestHandler):
    server: Any

    def log_message(self, format, *args):
        pass

    def emit(self, data):
        self.wfile.write(b'data: ' + json.dumps(data).encode() + b'\n\n')
        self.wfile.flush()

    def send_json(self, status, data):
        raw = json.dumps(data).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_POST(self):
        if self.path != '/v1/chat/completions':
            self.send_json(404, {'error': {'message': 'unknown route'}})
            return
        started = False
        record: dict[str, Any] = dict(id='chatcmpl-' + uuid.uuid4().hex, thinking_chars=0, tool_calls=0)
        try:
            body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            native = native_request(body, self.server.think, self.server.num_ctx, self.server.model)
            record.update(model=native['model'], think=native['think'], num_ctx=self.server.num_ctx, stream=native['stream'])
            request = Request(self.server.upstream + '/api/chat',
                              data=json.dumps(native).encode(),
                              headers={'Content-Type': 'application/json'})
            with urlopen(request, timeout=600) as response:
                envelope = dict(id=record['id'], created=int(time.time()), model=native['model'])
                if not native['stream']:
                    raw = json.load(response)
                    if raw.get('error'):
                        raise ValueError(raw['error'])
                    message = openai_message(raw['message'])
                    for call in message.get('tool_calls', []):
                        call.pop('index')
                    record['thinking_chars'] = len(raw['message'].get('thinking') or '')
                    record['tool_calls'] = len(message.get('tool_calls', []))
                    record['usage'] = usage(raw)
                    self.send_json(200, dict(envelope, object='chat.completion',
                        choices=[dict(index=0, message=message,
                                      finish_reason=finish(raw, record['tool_calls']))], usage=usage(raw)))
                    record['complete'] = True
                    return
                self.send_response(200)
                self.send_header('Content-Type', 'text/event-stream')
                self.send_header('Cache-Control', 'no-cache')
                self.send_header('Connection', 'close')
                self.end_headers()
                started = True
                self.close_connection = True

                for line in response:
                    if not line.strip():
                        continue
                    raw = json.loads(line)
                    if raw.get('error'):
                        raise ValueError(raw['error'])
                    message = openai_message(raw.get('message', {}), record['tool_calls'])
                    record['thinking_chars'] += len(message.get('reasoning_content', ''))
                    record['tool_calls'] += len(message.get('tool_calls', []))
                    self.emit(dict(envelope, object='chat.completion.chunk', choices=[dict(
                        index=0, delta=message, finish_reason=None)]))
                    if raw.get('done'):
                        record['usage'] = usage(raw)
                        self.emit(dict(envelope, object='chat.completion.chunk', choices=[dict(
                            index=0, delta={}, finish_reason=finish(raw, record['tool_calls']))]))
                        if body.get('stream_options', {}).get('include_usage'):
                            self.emit(dict(envelope, object='chat.completion.chunk', choices=[], usage=usage(raw)))
                        self.wfile.write(b'data: [DONE]\n\n')
                        self.wfile.flush()
                        record['complete'] = True
                        break
                if not record.get('complete'):
                    raise ValueError('upstream stream ended without done')
        except (ValueError, KeyError, TypeError) as exc:
            record['error'] = str(exc)
            if started:
                self.emit({'error': {'message': str(exc)}})
            else:
                self.send_json(400, {'error': {'message': str(exc)}})
        except (OSError, HTTPError) as exc:
            record['error'] = type(exc).__name__
            if not started:
                self.send_json(502, {'error': {'message': 'Ollama upstream failed'}})
        finally:
            with self.server.log_path.open('a') as log:
                log.write(json.dumps(record) + '\n')


def unload_model(upstream, model):
    """Drop resident context before accepting any context-pinned requests."""
    request = Request(upstream.rstrip('/') + '/api/generate',
                      data=json.dumps(dict(model=model, keep_alive=0)).encode(),
                      headers={'Content-Type': 'application/json'})
    with urlopen(request, timeout=120) as response:
        json.load(response)
    for _ in range(100):
        with urlopen(upstream.rstrip('/') + '/api/ps', timeout=30) as response:
            models = json.load(response)['models']
        if not any(m.get('model', m.get('name')) in (model, model + ':latest')
                   for m in models):
            return
        time.sleep(0.1)
    raise RuntimeError('model still resident after unload: ' + model)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model', default=MODEL)
    parser.add_argument('--port', type=int, default=18084)
    parser.add_argument('--upstream', default=UPSTREAM)
    parser.add_argument('--think', type=thinking, default='high')
    parser.add_argument('--num-ctx', type=int, default=NUM_CTX)
    parser.add_argument('--log', type=Path, required=True)
    args = parser.parse_args()
    if args.num_ctx <= 0:
        parser.error('--num-ctx must be positive')
    args.log.parent.mkdir(parents=True, exist_ok=True)
    unload_model(args.upstream, args.model)
    server: Any = ThreadingHTTPServer(('127.0.0.1', args.port), Handler)
    server.model = args.model
    server.think, server.num_ctx = args.think, args.num_ctx
    server.upstream, server.log_path = args.upstream.rstrip('/'), args.log
    server.serve_forever()


if __name__ == '__main__':
    main()
