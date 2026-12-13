"""Subscription controls: frozen scored inputs/checks, separate smoke journal.

Terra uses the subject Hermes worker. Sonnet uses Claude CLI plus the same
workspace broker over stdio MCP when Hermes has no subscription credentials.
No credential values are retained in evidence or passed on command lines.
"""
import argparse
import json
import os
from pathlib import Path
import selectors
import subprocess
import sys
import time
from typing import Any

from comparison.runner import (CONTROLS, CONTROL_ROUTES, RUNAWAY_BACKSTOP, Journal, Runner, Watchdog,
                               cancel_tree, cell_evidence,
                               monitor_process, queue_cells)
from comparison.runtime import Broker, GenerationCeiling, Recorder, dump

REPO = Path(__file__).resolve().parents[1]
ARTIFACTS = Path.home() / '.hermes/artifacts/test-comparison'
GENERATION_CEILING = RUNAWAY_BACKSTOP


def validate_subscription(runtime, config):
    if (runtime.get('provider') != 'openai-codex' or
            runtime.get('api_mode') != 'codex_responses' or
            runtime.get('base_url', '').rstrip('/') != 'https://chatgpt.com/backend-api/codex' or
            not runtime.get('source', '').startswith(('manual:', 'oauth'))):
        raise RuntimeError('control requires the owner subscription, not an API key or fallback')
    return {k: runtime.get(k) for k in ('provider', 'source', 'base_url', 'api_mode')}


def subscription_health(config):
    if config['provider'] == 'claude-subscription':
        result = subprocess.run(['claude', 'auth', 'status'], capture_output=True, text=True, timeout=20)
        auth = json.loads(result.stdout)
        return result.returncode == 0 and auth.get('loggedIn') and auth.get('authMethod') == 'claude.ai'
    result = subprocess.run(['codex', 'login', 'status'], capture_output=True, text=True, timeout=20)
    return result.returncode == 0 and 'Logged in using ChatGPT' in result.stdout + result.stderr


def record_identity(root, config, actual, **details):
    if actual != config['model']:
        raise RuntimeError(f'control identity mismatch: requested {config["model"]}, received {actual}')
    dump(root / 'identity.json', dict(model=actual, requested_model=config['model'],
         route=config['provider'], subscription=True, default_setup=True,
         harness='claude CLI + scored workspace MCP broker' if config['provider'] == 'claude-subscription'
         else 'same Hermes agent and workspace broker as subjects',
         harness_differs=config['provider'] == 'claude-subscription', **details))


def instrument_responses(recorder, config):
    """Record the real Responses transport, including hidden-output usage."""
    from openai.resources.responses.responses import Responses
    original = Responses.create

    def create(client, *args, **kwargs):
        # Consumer Codex strips output limits; enforce the aggregate backstop
        # both before requests and during deltas, just as the subject recorder.
        recorder.request_budget({})
        recorder.counter += 1
        index, start = recorder.counter, time.monotonic()
        recorder.event('request', index=index, request=kwargs)
        stream: Any = original(client, *args, **kwargs)

        class Stream:
            def __getattr__(self, name):
                return getattr(stream, name)

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                stream.close()

            def __iter__(self):
                tokens, usage, complete = 0, None, False
                try:
                    for event in stream:
                        raw = event.model_dump()
                        with (recorder.root / 'response-stream.bin').open('ab') as handle:
                            handle.write((json.dumps(raw) + '\n').encode())
                        recorder.event('responses_stream', index=index, event=raw)
                        if raw.get('delta'):
                            tokens += 1
                        response = raw.get('response') or {}
                        if response.get('model'):
                            record_identity(recorder.root, config, response['model'], transport='Responses API')
                        if response.get('usage'):
                            u = response['usage']
                            usage = dict(completion_tokens=u['output_tokens'], prompt_tokens=u.get('input_tokens'))
                        if (sum(s.get('tokens', 0) for s in recorder.samples) +
                                ((usage or {}).get('completion_tokens', tokens)) >= recorder.generation_ceiling):
                            raise GenerationCeiling('aggregate control generation ceiling')
                        yield event
                    complete = True
                finally:
                    stream.close()
                    sample = dict(index=index, tokens=(usage or {}).get('completion_tokens', tokens),
                                  usage=usage, usage_source='aggregate' if usage else 'streamed',
                                  complete=complete, request_start=start)
                    recorder.samples.append(sample)
                    recorder.event('completion', **sample)
                    dump(recorder.root / 'samples.json', recorder.samples)
        return Stream()
    setattr(Responses, 'create', create)


def mcp_tools(family):
    tools: list[dict[str, Any]] = [dict(name='bench_read', description='Read a public task input.',
                  inputSchema=dict(type='object', properties={'path': {'type': 'string'}}, required=['path'])),
             dict(name='bench_write', description='Write plan.json or ledger.py. Each write is graded immediately.',
                  inputSchema=dict(type='object', properties={'path': {'type': 'string'}, 'text': {'type': 'string'}},
                                   required=['path', 'text']))]
    if family == 'C':
        tools.append(dict(name='bench_run', description='Run the public tests in the task sandbox.',
                          inputSchema=dict(type='object', properties={})))
    return tools


def mcp_server(config_path):
    from comparison.isolation import Workspace
    from comparison.runner import CellFinished
    config = json.loads(config_path.read_text())
    root = config_path.parent
    recorder = Recorder(root, GENERATION_CEILING)
    workspace = Workspace(root / 'workspaces', config['start'],
                          ['ledger.py'] if config['family'] == 'C' else ['plan.json'])
    broker = Broker(workspace, config, recorder)
    for line in sys.stdin:
        request = json.loads(line)
        if 'id' not in request:
            continue
        method, params = request['method'], request.get('params', {})
        if method == 'initialize':
            result = dict(protocolVersion=params['protocolVersion'], capabilities={'tools': {}},
                          serverInfo={'name': 'scored-workspace', 'version': '1'})
        elif method == 'ping':
            result = {}
        elif method == 'tools/list':
            result = {'tools': mcp_tools(config['family'])}
        elif method == 'tools/call':
            name, arguments = params['name'], params.get('arguments', {})
            if name not in {t['name'] for t in mcp_tools(config['family'])}:
                raise RuntimeError('unexpected broker tool')
            recorder.event('tool_start', name=name, args=arguments)
            try:
                value = broker.call(name, arguments)
            except CellFinished as finished:
                workspace.collect(root / 'collected')
                evidence = cell_evidence(root, {'phase': 'tool'}, finished.reason, finished.grading)
                dump(root / 'cell-end.json', dict(outcome=finished.grading['status'], **evidence))
                dump(root / 'broker-result.json', dict(status='completed', reason=finished.reason,
                     grading=finished.grading, evidence=evidence))
                value = {'cell_finished': True, 'outcome': finished.grading['status']}
            result = {'content': [{'type': 'text', 'text': json.dumps(value)}]}
        else:
            print(json.dumps(dict(jsonrpc='2.0', id=request['id'], error={'code': -32601, 'message': 'Unknown method'})), flush=True)
            continue
        print(json.dumps(dict(jsonrpc='2.0', id=request['id'], result=result)), flush=True)
    workspace.collect(root / 'collected')


class BrokerInitFault(RuntimeError):
    pass


def validate_claude_init(event, family):
    if event.get('mcp_server_errors'):
        raise BrokerInitFault(f"Claude MCP init errors: {event['mcp_server_errors']}")
    expected = {f'mcp__bench__{tool["name"]}' for tool in mcp_tools(family)}
    missing = expected - set(event.get('tools', []))
    if missing:
        raise BrokerInitFault(f'Claude MCP init missing broker tools: {sorted(missing)}')


def claude_command(config_path, config):
    """Shared by scored workers and real CLI broker preflights."""
    # --bare disables subscription auth, so use normal CLI auth with project
    # settings, hooks and other MCP servers disabled. Only broker tools exist.
    mcp = {'mcpServers': {'bench': {'command': sys.executable,
           'args': ['-m', 'comparison.controls', '--mcp', str(config_path)],
           'env': {'PYTHONPATH': str(REPO), 'TMPDIR': os.environ['TMPDIR']}}}}
    env = dict(os.environ, PYTHONPATH=str(REPO))
    for key in ('ANTHROPIC_API_KEY', 'ANTHROPIC_AUTH_TOKEN', 'ANTHROPIC_BASE_URL',
                'CLAUDE_CODE_USE_BEDROCK', 'CLAUDE_CODE_USE_VERTEX', 'CLAUDECODE'):
        env.pop(key, None)
    for key in ('CLAUDE_CODE_SIMPLE', 'CLAUDE_CODE_SAFE_MODE', 'ANTHROPIC_FOUNDRY_API_KEY',
                'CLAUDE_CODE_USE_FOUNDRY'):
        env.pop(key, None)
    command = ['claude', '-p', '--model', config['model'], '--output-format', 'stream-json',
               '--verbose', '--include-partial-messages', '--tools', '', '--strict-mcp-config',
               '--mcp-config', json.dumps(mcp), '--permission-mode', 'bypassPermissions',
               '--no-session-persistence', '--setting-sources', '',
               '--settings', json.dumps({'disableAllHooks': True, 'autoMemoryEnabled': False}),
               '--system-prompt', 'Use only the declared workspace tools. Complete the task, preserving all public inputs.',
               config['prompt']]
    return command, env


def claude_worker(config_path):
    root = config_path.parent
    config = json.loads(config_path.read_text())
    recorder = Recorder(root, GENERATION_CEILING)
    if not subscription_health(config):
        raise RuntimeError('Claude owner subscription is not authenticated')
    command, env = claude_command(config_path, config)
    cli_home = root / 'cli-cwd'
    cli_home.mkdir()
    samples = {}
    process = subprocess.Popen(command, cwd=cli_home, env=env, stdout=subprocess.PIPE,
                               stderr=(root / 'cli-stderr.log').open('wb'), start_new_session=True)
    selector = selectors.DefaultSelector()
    assert process.stdout is not None
    selector.register(process.stdout, selectors.EVENT_READ)
    pending, result = b'', None
    current = None
    try:
        while True:
            ready = selector.select(.1)
            for key, _ in ready:
                data = os.read(key.fd, 65536)
                if not data:
                    selector.unregister(key.fileobj)
                    break
                with (root / 'response-stream.bin').open('ab') as handle:
                    handle.write(data)
                pending += data
                while b'\n' in pending:
                    line, pending = pending.split(b'\n', 1)
                    event = json.loads(line)
                    recorder.event('claude_stream', event=event)
                    if event.get('type') == 'system' and event.get('subtype') == 'init':
                        record_identity(root, config, event['model'], transport='claude -p',
                                        hermes_unavailable='No Anthropic subscription credentials in Hermes')
                        validate_claude_init(event, config['family'])
                    message = event.get('message', {})
                    inner = event.get('event', {})
                    if inner.get('type') == 'message_start':
                        message = inner['message']
                    if message.get('id'):
                        current = message['id']
                        sample = samples.setdefault(current, dict(index=len(samples) + 1, tokens=0, usage={}))
                        if message.get('model'):
                            record_identity(root, config, message['model'], transport='claude -p')
                        sample['usage'].update(message.get('usage', {}))
                    if inner.get('usage') and current:
                        samples[current]['usage'].update(inner['usage'])
                    for sample in samples.values():
                        sample['tokens'] = sample['usage'].get('output_tokens', 0)
                        sample['usage']['completion_tokens'] = sample['tokens']
                        sample['usage_source'] = 'aggregate'
                    recorder.samples = list(samples.values())
                    dump(root / 'samples.json', recorder.samples)
                    for sample in recorder.samples:
                        recorder.event('completion', **sample)
                    recorder.request_budget({})
                    if event.get('type') == 'result':
                        result = dict(status='test_fault' if event.get('is_error') else 'completed',
                                      error=event.get('result'), cli_result=event)
            if (root / 'broker-result.json').exists():
                result = json.loads((root / 'broker-result.json').read_text())
                break
            if not selector.get_map():
                break
        if result is None:
            result = (json.loads((root / 'broker-result.json').read_text())
                      if (root / 'broker-result.json').exists() else
                      dict(status='test_fault', error=f'Claude CLI exited {process.returncode} without result'))
    except BrokerInitFault as exc:
        result = dict(status='test_fault', error=str(exc))
        dump(root / 'samples.json', recorder.samples)
    except GenerationCeiling:
        result = dict(status='completed', reason='runaway_backstop',
                      grading=dict(status='model_failure'), evidence={'generation_ceiling': GENERATION_CEILING})
    finally:
        cancel_tree(process)
        selector.close()
    dump(root / 'worker-result.json', dict(result, samples=recorder.samples))


def prepare_run(root, controls=CONTROLS, scored_source=None):
    from comparison.pilot import prepare
    seeds = None
    if scored_source is not None:
        source = json.loads((scored_source / 'manifest.json').read_text())
        seeds = {(c['family'], c['level'], c['replicate']): c['seed'] for c in source['cells']}
        if not source.get('scored') or not seeds:
            raise ValueError('controls require a nonempty scored source')
    root.mkdir(parents=True, exist_ok=False)
    cells = queue_cells(root.name, {}, CONTROL_ROUTES, controls=controls, subjects=(),
                        levels=range(1, max(k[1] for k in seeds) + 1) if seeds else range(1, 2),
                        replicates=range(1, max(k[2] for k in seeds) + 1) if seeds else range(1, 2))
    if seeds is not None:
        cells = [c for c in cells if (c['family'], c['level'], c['replicate']) in seeds]
    for index, cell in enumerate(cells):
        # Exactly the scored round's fixture seeds, not a new smoke fixture.
        cell['seed'] = (seeds[(cell['family'], cell['level'], cell['replicate'])] if seeds else
                        2010000 + cell['replicate'] * 1000 + (100 if cell['family'] == 'C' else 0) + cell['level'])
        trial = root / f'trial-{index:04}'
        prepare(trial, cell, {})
        config = json.loads((trial / 'config.json').read_text())
        config.pop('tuning_setup')
        config.update(control=True, provider=cell['route'], generation_ceiling=GENERATION_CEILING)
        dump(trial / 'config.json', config)
    dump(root / 'manifest.json', dict(kind='controls', smoke=scored_source is None, scored=False, cells=cells,
                                    scored_source=str(scored_source) if scored_source else None,
                                    setup='default, untuned', generation_ceiling=GENERATION_CEILING))
    Runner(Journal(root / 'journal.jsonl')).enqueue(cells)
    return cells


def collect_submission(trial, config):
    """Parent-owned collection after worker exit, independent of broker teardown."""
    import tempfile
    from comparison.isolation import TestFault, Workspace
    paths = list((trial / 'workspaces').glob('workspace-*'))
    if not paths:
        return
    if len(paths) != 1:
        raise TestFault('ambiguous control workspace')
    # Rebuild the protected-input baseline from the trusted start, never from
    # the actor's files. Reuse Workspace's no-follow and inode validation.
    with tempfile.TemporaryDirectory(dir=os.environ['TMPDIR']) as temp:
        workspace = Workspace(Path(temp), config['start'],
                              ['ledger.py'] if config['family'] == 'C' else ['plan.json'])
        workspace.path = paths[0]
        collected = workspace.collect(trial / 'parent-collected')
    if (trial / 'collected').exists():
        (trial / 'collected').rename(trial / 'broker-collected')
    collected.rename(trial / 'collected')


def failure_reason(graded):
    if graded['status'] != 'pass' and not graded.get('reason'):
        graded['reason'] = ', '.join(graded.get('failed_tests', [])) or 'grading failed without check evidence'
    return graded


def execute(root):
    from comparison.gates import Progress
    from comparison.page import main as render
    from comparison.pilot import grade
    runner = Runner(Journal(root / 'journal.jsonl'))
    cells = json.loads((root / 'manifest.json').read_text())['cells']
    outcomes = []
    render()
    for index, cell in enumerate(cells):
        trial, attempt = root / f'trial-{index:04}', cell['attempt_id']
        classification = trial / 'classification.json'
        if classification.exists():
            graded = json.loads(classification.read_text())
            if graded['status'] != 'pass' and not graded.get('reason'):
                failure_reason(graded)
                dump(classification, graded)
            if runner.state()['attempts'][attempt]['state'] not in ('provisional', 'final'):
                runner.outcome(attempt, graded['status'], reason=graded.get('reason'), evidence=str(trial), grading=graded)
            outcomes.append(dict(cell, **graded))
            render()
            continue
        graded: dict[str, Any]
        started = time.monotonic()
        try:
            for phase in ('loading', 'ready', 'running'):
                runner.transition(attempt, phase)
            render()
            module = 'comparison.controls' if cell['route'] == 'claude-subscription' else 'comparison.runtime'
            command = [str(REPO / 'bin/hermes-runtime'), module]
            if module == 'comparison.controls':
                command.append('--claude-worker')
            command.append(str(trial / 'config.json'))
            progress = Progress(trial)
            config = json.loads((trial / 'config.json').read_text())
            monitored = monitor_process(command, REPO, trial / 'worker.log', runner, attempt,
                         Watchdog(GENERATION_CEILING), progress,
                         lambda route: subscription_health(config), poll=1)
            dump(trial / 'monitor-result.json', monitored)
            collect_submission(trial, config)
            if runner.state()['attempts'][attempt]['state'] == 'running':
                runner.transition(attempt, 'grading')
            graded = grade(trial, cell) if monitored['outcome'] == 'pass' else dict(
                status=monitored['outcome'], reason=monitored['reason'], evidence=monitored)
            if graded['status'] == 'test_fault':
                raise RuntimeError(graded.get('reason', 'control infrastructure fault'))
            if not (trial / 'identity.json').exists():
                raise RuntimeError('no real-route model identity evidence')
            samples = json.loads((trial / 'samples.json').read_text())
            if not samples:
                raise RuntimeError('no measured control token usage')
            graded.update(aggregate_tokens=sum(s.get('tokens', 0) for s in samples),
                          usage_source='aggregate' if all(s.get('usage_source') == 'aggregate' for s in samples) else 'streamed',
                          identity=json.loads((trial / 'identity.json').read_text()))
        except Exception as exc:
            graded = dict(status='test_fault', reason=f'{type(exc).__name__}: {exc}')
        graded['wall_seconds'] = time.monotonic() - started
        failure_reason(graded)
        dump(trial / 'classification.json', graded)
        if runner.state()['attempts'][attempt]['state'] != 'provisional':
            runner.outcome(attempt, graded['status'], reason=graded.get('reason'), evidence=str(trial), grading=graded)
        outcomes.append(dict(cell, **graded))
        render()
    counts = {status: sum(c['status'] == status for c in outcomes) for status in ('pass', 'model_failure', 'test_fault')}
    dump(root / 'summary.json', dict(cells=outcomes, outcomes=counts,
         acceptance_met=bool(cells) and len(outcomes) == len(cells) and counts['test_fault'] == 0,
         next='sponsor review; no automatic next round'))
    render()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('root', type=Path)
    parser.add_argument('--prepare', action='store_true')
    parser.add_argument('--scored-source', type=Path, help='prepare the exact scored task/level/replicate seeds')
    parser.add_argument('--mcp', action='store_true')
    parser.add_argument('--claude-worker', action='store_true')
    args = parser.parse_args()
    root = args.root.resolve()
    if args.mcp:
        mcp_server(root)
    elif args.claude_worker:
        claude_worker(root)
    elif args.prepare:
        prepare_run(root, scored_source=args.scored_source.resolve() if args.scored_source else None)
    else:
        execute(root)


if __name__ == '__main__':
    main()
