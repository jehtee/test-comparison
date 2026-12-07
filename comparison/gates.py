"""Initial eligibility jobs and separate speed probes; no tuning or scoring."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import statistics
import subprocess
import time

from comparison.runner import Journal, LocalSink, Runner, SUBJECTS, Watchdog, monitor_process, Notifier, project
from comparison.workboard import WorkBoardChannel

CONTROLLER = [str(Path.home() / 'scripts-llm/inferctl'), '--token-file',
              str(Path.home() / '.config/inferctl/adlerbot.test.token')]
REPO = Path(__file__).resolve().parents[1]
PROMPT = ('Complete the synthetic workspace protocol using only the two declared tools. '
          'Call bench_read, then write the requested JSON with bench_write. Repeat until '
          'bench_read returns done. Do not invent results or write code. Preserve identifiers exactly.')


def dump(path, value):
    Path(path).write_text(json.dumps(value, indent=2, allow_nan=False) + '\n')


SWITCH_PATIENCE = 900  # seconds to keep checking after inferctl switch gives up (large cold loads)


def controller(root, label, *arguments, patience=SWITCH_PATIENCE, poll=30, sleep=time.sleep):
    result = subprocess.run([*CONTROLLER, *arguments], text=True, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, timeout=900, close_fds=True)
    output = result.stdout
    if result.returncode and arguments[0] == 'switch':
        # A cold load can outlast inferctl's own wait. Keep asking whether the requested
        # model now serves before calling it a fault (LESSONS.md: model switch timeouts).
        model = arguments[-1]
        for _ in range(max(1, patience // poll)):
            sleep(poll)
            check = subprocess.run([*CONTROLLER, 'verify', '--model', model], text=True,
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120,
                                   close_fds=True)
            output += f'verify after switch timeout: exit {check.returncode}: {check.stdout.strip()}\n'
            if check.returncode == 0:
                result = check
                break
    (root / (label + '.txt')).write_text(output)
    if result.returncode:
        raise RuntimeError(f'inferctl {arguments[0]} failed; see {root / (label + ".txt")}')
    return output


def identity(text):
    model = re.search(r'^model:\s*(.+)$', text, re.M)
    engine = re.search(r'^engine:\s*(.+)$', text, re.M)
    pid = re.search(r'^pid:\s*(\d+)', text, re.M)
    ollama = engine and engine[1].strip() == 'ollama'
    if not model or not engine or (not pid and not ollama):
        raise RuntimeError('inferctl did not report exact model, engine and process identity')
    return {'model': model[1].strip(), 'engine': engine[1].strip(),
            'pid': int(pid[1]) if pid else None}


def prepare(root, model):
    root.mkdir(parents=True, exist_ok=False)
    start = root / 'start'
    start.mkdir()
    # Same new synthetic fixture for every subject. No ladder material is exposed.
    batches = [[hashlib.sha256(f'initial-gate:{s}:{i}'.encode()).hexdigest()[:32]
                for i in range(32)] for s in range(3)]
    dump(start / 'fixture.json', {'batches': batches})
    dump(root / 'config.json', {'family': 'gate', 'model': model,
                                'start': str(start), 'prompt': PROMPT})
    return batches


def telemetry(root, name, expected):
    text = controller(root, name, 'server')
    actual = identity(text)
    if actual['model'] != expected:
        raise RuntimeError(f'served identity mismatch: {actual["model"]} != {expected}')
    return dict(actual, timestamp=time.time(), raw=text)


class Progress:
    """Only actual provider output/tool completion advances inactivity clocks."""
    def __init__(self, root, notifier=None, model=None):
        self.root, self.offset = root, 0
        self.notifier, self.model = notifier, model
        self.notified_counters = {}
        self.phase = 'request'
        self.counters = {}
        self.signatures, self.last_results = {}, {}
        self.tools = []

    def __call__(self):
        path = self.root / 'events.jsonl'
        records = []
        if path.exists():
            with path.open() as stream:
                stream.seek(self.offset)
                while True:
                    position = stream.tell()
                    line = stream.readline()
                    if not line or not line.endswith('\n'):
                        stream.seek(position)
                        break
                    records.append(json.loads(line))
                self.offset = stream.tell()
        tool = None
        for record in records:
            kind = record['kind']
            if kind == 'request':
                self.phase = 'prefill'
                self.counters['generated_tokens'] = 0
                self.counters['generated_chunks'] = 0
                self.counters['request_steps'] = self.counters.get('request_steps', 0) + 1
            elif kind == 'stream' and any(
                    any(choice.get('delta', {}).get(k) for k in
                        ('content', 'reasoning_content', 'reasoning', 'tool_calls'))
                    for choice in record['chunk'].get('choices', [])):
                self.phase = 'decode'
                # A real meaningful output chunk is a request-progress step;
                # it is NOT claimed as an exact generated-token measurement.
                self.counters['request_steps'] = self.counters.get('request_steps', 0) + 1
                self.counters['generated_chunks'] = self.counters.get('generated_chunks', 0) + 1
            elif kind == 'completion':
                self.counters['generated_tokens'] = record.get('tokens') or 0
            elif kind == 'tool_start':
                self.phase = 'tool'
                self.signatures[record['name']] = hashlib.sha256(
                    json.dumps([record['name'], record['args']], sort_keys=True).encode()).hexdigest()
            elif kind == 'tool_end':
                value = record['result']
                name = record['name']
                rendered = json.dumps(value, sort_keys=True)
                ok = not ('error' in value or value.get('rejected'))
                changed = ok and self.last_results.get(name) != rendered
                self.last_results[name] = rendered
                tool = {'signature': self.signatures[name], 'ok': ok, 'changed': changed}
                self.tools.append(tool)
                self.counters['completed_tools'] = self.counters.get('completed_tools', 0) + 1
        tool = self.tools.pop(0) if self.tools else None
        if tool is not None:
            self.phase = 'tool'
        if self.notifier is not None and self.counters != self.notified_counters:
            self.notifier.send('progress', step='subject-progress', model=self.model,
                               phase=self.phase, counters=dict(self.counters))
            self.notified_counters = dict(self.counters)
        self.counters['stream_bytes'] = sum(path.stat().st_size for path in
            [self.root / 'response-stream.bin', *self.root.glob('probe-*/response-stream.bin'),
             *self.root.glob('probe-*/response.sse')]
            if path.exists())
        return {'phase': self.phase, 'counters': dict(self.counters), 'tool': tool}


def assess(root, batches, before, after):
    result = json.loads((root / 'worker-result.json').read_text())
    if result['status'] != 'completed':
        raise RuntimeError('Hermes worker fault: ' + result.get('error', 'unknown'))
    tools_ok = result.get('gate_stages') == 3
    for stage, batch in enumerate(batches):
        path = root / f'collection-{stage}' / 'plan.json'
        tools_ok = tools_ok and path.exists() and json.loads(path.read_text()) == {
            'stage': stage, 'values': batch[::-1]}
    samples = json.loads((root / 'probe-samples.json').read_text())
    speeds = [s.get('tokens_per_second') for s in samples]
    complete = len(speeds) == 3 and all(
        isinstance(speed, (int, float)) and speed > 0 and not s.get('faults')
        for speed, s in zip(speeds, samples))
    median = statistics.median(speeds) if complete else None
    same_process = before['pid'] == after['pid'] and before['engine'] == after['engine']
    if not same_process:
        raise RuntimeError('served process changed during gate; cannot attribute result')
    ambiguous_protocol = not tools_ok and any(
        name in before['model'] for name in ('Devstral', 'Mistral-Small-4'))
    if ambiguous_protocol or not complete:
        outcome = 'test_fault'
    elif not tools_ok:
        outcome = 'out_protocol'
    elif median is not None and median < 15:
        outcome = 'out_speed'
    else:
        outcome = 'eligible'
    return {'gate': outcome, 'tokens_per_second': median, 'samples': samples,
            'job_samples': result['samples'], 'tools_ok': tools_ok,
            'attribution': ('test fault still open: no pre-parser engine token evidence'
                            if ambiguous_protocol else 'no ambiguous protocol exclusion'),
            'same_process': same_process, 'identity_before': before, 'identity_after': after,
            'review': 'provisional; sponsor reviews every exclusion', 'evidence': str(root)}


def run_gate(root, model, journal, notifier):
    notifier.send('progress', step='before-subject', model=model)
    batches = prepare(root, model)
    runner = Runner(journal)
    began = time.monotonic()
    engine = 'ollama' if model in ('inkling-2-mini', 'qwen3.8-flash-next:125b-mlx',
                                 'qwen4:35b-a3b-nvfp4') else 'mlx'
    controller(root, 'switch', 'switch', '--engine', engine, model)
    load_seconds = time.monotonic() - began
    before = telemetry(root, 'identity-before', model)
    if before['engine'] != engine:
        raise RuntimeError('served engine mismatch')
    controller(root, 'engine-log-before', 'log', '--lines', '200')
    dump(root / 'watchdog-policy.json', {'inactivity_seconds': 300,
                                        'generation_ceiling': 8192})
    attempt = str(root) + ':1'
    journal.append('queue', cells=[dict(cell_id=str(root), attempt_id=attempt,
        round='initial-gate', model=model, family='gate', level=0, replicate=1,
        setup_hash=hashlib.sha256((root / 'config.json').read_bytes()).hexdigest(),
        route='adlerbot', control=False, seed=None, retry=0)])
    runner.transition(attempt, 'loading')
    journal.append('evidence', attempt_id=attempt, identity=before, load_seconds=load_seconds)
    runner.transition(attempt, 'ready')
    runner.transition(attempt, 'running')
    command = [str(REPO / 'bin/hermes-runtime'), 'comparison.runtime', str(root / 'config.json')]
    health_count = [0]

    def health(route):
        health_count[0] += 1
        try:
            state = telemetry(root, f'health-{health_count[0]}', model)
            return state['pid'] == before['pid']
        except Exception as exc:
            dump(root / f'health-error-{health_count[0]}.json', {'error': repr(exc)})
            return False

    progress = Progress(root, notifier, model)
    monitored = monitor_process(command, REPO, root / 'worker.log', runner, attempt,
                                Watchdog(8192),
                                progress, health, notifier=notifier, poll=1)
    progress()  # Retain substantive final counters even if the actor exited between polls.
    dump(root / 'monitor-result.json', monitored)
    controller(root, 'engine-log-after-job', 'log', '--lines', '200')
    # Probes are independent of the Hermes job and always run, even on failure.
    with (root / 'probe-worker.log').open('w') as log:
        probes = subprocess.run([str(REPO / 'bin/hermes-runtime'), 'comparison.probes',
                                 str(root / 'config.json')], cwd=REPO,
                                stdout=log, stderr=subprocess.STDOUT, close_fds=True)
    dump(root / 'probe-worker-result.json', {'returncode': probes.returncode})
    if not (root / 'probe-samples.json').exists():
        dump(root / 'probe-samples.json', [])
    after = telemetry(root, 'identity-after', model)
    if monitored['reason'] not in ('normal_exit', 'worker_exit'):
        gate = {'test_fault': 'test_fault',
                'model_failure': 'out_protocol'}[monitored['outcome']]
        probe_samples = json.loads((root / 'probe-samples.json').read_text())
        rates = [s.get('tokens_per_second') for s in probe_samples]
        median = statistics.median(rates) if len(rates) == 3 and all(rates) else None
        report = {'gate': gate, 'tokens_per_second': median, 'samples': probe_samples,
                  'monitor': monitored, 'identity_before': before, 'identity_after': after,
                  'review': 'provisional; requires sponsor adjudication', 'evidence': str(root)}
    elif monitored['outcome'] == 'pass':
        report = assess(root, batches, before, after)
        runner.transition(attempt, 'grading')
        outcome = {'eligible': 'pass',
                   'test_fault': 'test_fault'}.get(report['gate'], 'model_failure')
        runner.outcome(attempt, outcome, evidence=report)
    else:
        runner.outcome(attempt, **monitored, logfile=str(root / 'worker.log'))
        raise RuntimeError(f'worker exited {monitored}; repair before counting the gate')
    dump(root / 'gate-result.json', report)
    journal.append('model', model=model, **report,
                   exclusion=report['gate'] if report['gate'].startswith('out_') else None)
    notifier.send('initial-gate', step='after-subject', model=model, result=report['gate'],
                  tokens_per_second=report['tokens_per_second'])
    return report


def run_flash_gate(root):
    """Current Ollama route only; no retries, relay, server or other subjects."""
    from datetime import datetime, timezone
    from comparison.site_state import FLASH, ARTIFACTS, update_site
    from comparison.workboard import ArtifactBoardChannel
    root = Path(root)
    root.mkdir(parents=True, exist_ok=False)
    journal = Journal(root / 'journal.jsonl')
    notifier = Notifier(journal, ArtifactBoardChannel(
        ARTIFACTS / 'board', 'http://sherlock.local:18080/'))
    def changed(event):
        model = 'unavailable while loading'
        identity_file = root / 'subject/identity-before.txt'
        if identity_file.exists():
            model = identity(identity_file.read_text())['model']
        update_site('initial gate', 'running', 'Flash-Next: ' + event['kind'],
                    model=model, journal=journal.path,
                    gates={FLASH: dict(status='running', when=datetime.now(timezone.utc).isoformat(),
                                       note='Current Ollama gate')})
    journal.on_change = changed
    notice = notifier.send('start', step='initial gate', model=FLASH)
    if not project(journal.read())['notices'][notice]['confirmed']:
        raise RuntimeError('First artifact board event was not written')
    try:
        report = run_gate(root / 'subject', FLASH, journal, notifier)
    except Exception as exc:
        report = dict(gate='test_fault', error=str(exc), evidence=str(root / 'subject'),
                      tokens_per_second=None)
        runner = Runner(journal)
        for attempt, cell in runner.state()['attempts'].items():
            if cell['state'] in ('queued', 'loading', 'ready', 'running', 'grading'):
                runner.outcome(attempt, 'test_fault', reason=str(exc))
        notifier.send('fault/stall', step='initial gate', error=str(exc), model=FLASH)
    dump(root / 'gate-result.json', report)
    status = ('pass' if report['gate'] == 'eligible' else
              'model failure' if report['gate'].startswith('out_') else 'test fault')
    journal.on_change = None
    notifier.send('end', step='initial gate', status='done' if status != 'test fault' else 'failed',
                  model=FLASH, result=status)
    actual = 'unavailable'
    identity_file = root / 'subject/identity-before.txt'
    if identity_file.exists():
        actual = identity(identity_file.read_text())['model']
    update_site('initial gate', 'done' if status != 'test fault' else 'running',
                'Flash-Next gate ' + status + ('; stopped' if status == 'test fault' else ''),
                model=actual, journal=journal.path,
                gates={FLASH: dict(status=status, when=datetime.now(timezone.utc).isoformat(),
                    tokens_per_second=report.get('tokens_per_second'),
                    note=report.get('error', report['gate']))})
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('destination', type=Path)
    parser.add_argument('--subject', choices=(*SUBJECTS, 'qwen4:35b-a3b-nvfp4'),
                        help='run only this subject; leave the default roster unchanged')
    parser.add_argument('--local-notices', action='store_true',
                        help='initial gates only: confirm notices in a local-only sink')
    parser.add_argument('--board-folder', type=Path)
    parser.add_argument('--results-url')
    parser.add_argument('--board-status', type=Path)
    args = parser.parse_args()
    if args.local_notices:
        if any(value is not None for value in
               (args.board_folder, args.results_url, args.board_status)):
            parser.error('--local-notices cannot be combined with board options')
    elif args.board_folder is None or args.results_url is None:
        parser.error('--board-folder and --results-url are required without --local-notices')
    root = args.destination.expanduser().resolve()
    if root == REPO or REPO in root.parents:
        raise SystemExit('Gate artifacts must be outside the repository')
    root.mkdir(parents=True, exist_ok=True)
    journal = Journal(root / 'journal.jsonl')
    channel = (LocalSink(root / 'local-notices.jsonl') if args.local_notices else
               WorkBoardChannel(args.board_folder, args.results_url,
                                status_path=args.board_status))
    notifier = Notifier(journal, channel)
    failed = True
    try:
        notice_id = notifier.send('start', step='initial-gates', destination=str(root))
        if not project(journal.read())['notices'][notice_id]['confirmed']:
            if args.local_notices:
                raise SystemExit('Local start notice unconfirmed; blocked before inferctl.')
            raise SystemExit('Work board start unconfirmed; blocked before inferctl. '
                             'Real collector-schema integration remains unresolved.')
        if args.subject:
            run_subjects(root, journal, notifier, subjects=(args.subject,))
        else:
            run_subjects(root, journal, notifier)
        failed = False
    except BaseException as exc:
        notifier.send('fault/stall', step='initial-gates', error=str(exc))
        raise
    finally:
        notifier.send('end', step='initial-gates', status='failed' if failed else 'done')


def run_subjects(root, journal, notifier, subjects=SUBJECTS):
    sources = {str(p.relative_to(REPO)): hashlib.sha256(p.read_bytes()).hexdigest()
               for p in sorted((REPO / 'comparison').glob('*.py'))}
    reports = json.loads((root / 'gate-summary.json').read_text()) if (root / 'gate-summary.json').exists() else {}
    for index, model in enumerate(subjects, 1):
        if model not in reports:
            destination = root / f'{index:02d}'
            retry = 0
            while destination.exists():
                retry += 1
                destination = root / f'{index:02d}-retry-{retry}'
            try:
                report = run_gate(destination, model, journal, notifier)
            except Exception as exc:
                # A subject fault must not prevent later subjects being attempted.
                report = {'gate': 'test_fault', 'tokens_per_second': None,
                          'error': str(exc), 'evidence': str(destination)}
                dump(destination / 'gate-result.json', report)
                notifier.send('fault/stall', step='subject-fault', model=model,
                              error=str(exc))
            dump(destination / 'sources.json', sources)
            reports[model] = report
            dump(root / 'gate-summary.json', reports)
        print(json.dumps({'model': model, **reports[model]}, sort_keys=True), flush=True)


if __name__ == '__main__':
    main()
