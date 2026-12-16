"""Frozen-setup entry point for pilot, smoke and scored rounds on the same path.

No tuning, setup selection, ladder resizing or automatic restart.
The worker launcher is inherited from tuning and uses runner.py's monitor,
watchdog, process cleanup and journal, unchanged.
"""
import argparse
import fcntl
import json
from pathlib import Path
from urllib.request import Request, urlopen

from comparison.qwen4_shim import UPSTREAM, unload_model

from comparison import coding, planning
from comparison.gates import controller, telemetry
from comparison.isolation import TestFault
from comparison.runner import Journal, Notifier, Runner, grading_summary
from comparison.site_state import update_site
from comparison.tuning import ARTIFACTS, ELIGIBLE, GENERATION_CEILING, REPO, Tuning, dump, external, fingerprint
from comparison.workboard import ArtifactBoardChannel

SETUPS = REPO / 'results/setups.json'


def selection(round_id, setups, smoke=False, smoke_models=('TensorFold/Laguna-S-2.1-MLX-4bit',), subset=None, scored=False, subjects=None):
    if scored and (smoke or subset is not None):
        raise TestFault('scored mode requires the full six-subject selection')
    if subjects is not None and (smoke or not subjects or
            not set(subjects) <= set(setups) or len(set(subjects)) != len(subjects)):
        raise TestFault('subjects must be distinct reviewed models in pilot or scored mode')
    cells = []
    seed_base = 2010000 if scored else (1810000 if smoke else 1910000)
    for replicate in range(1, 4 if scored else 2):
        for model in (tuple(subjects) if subjects is not None else tuple(smoke_models) if smoke else ELIGIBLE):
            for family in ('P', 'C'):
                for level in range(1, 2 if smoke else 17):
                    cell_id = f'{round_id}:{model}:{family}{level}:{replicate}'
                    cells.append(dict(cell_id=cell_id, attempt_id=cell_id + ':1',
                        round=round_id, model=model, family=family, level=level,
                        replicate=replicate, seed=seed_base + replicate * 1000 +
                        (100 if family == 'C' else 0) + level,
                        setup_hash=fingerprint(setups[model]['setup']), route='adlerbot',
                        control=False, retry=0))
    if subset is not None:
        requested = set(subset)
        available = {f"{c['model']}:{c['family']}{c['level']}" for c in cells}
        if not requested or requested - available:
            raise TestFault('empty or unknown pilot cell selection: ' + repr(sorted(requested - available)))
        cells = [c for c in cells if f"{c['model']}:{c['family']}{c['level']}" in requested]
    return cells


def load(root, engine, model, setup):
    controller(root, 'load', 'switch', '--engine', engine, model)
    expected = setup.get('context', {}).get('context_length')
    if engine != 'ollama' or expected is None:
        return

    def resident():
        with urlopen(UPSTREAM + '/api/ps', timeout=30) as response:
            return json.load(response)

    def matches(ps):
        return any(m.get('model', m.get('name')) in (model, model + ':latest') and
                   m.get('context_length') == expected for m in ps['models'])

    ps = resident()
    if not matches(ps):
        unload_model(UPSTREAM, model)
        request = Request(UPSTREAM + '/api/generate',
                          data=json.dumps(dict(model=model, stream=False, keep_alive=-1,
                                               options=dict(num_ctx=expected))).encode(),
                          headers={'Content-Type': 'application/json'})
        with urlopen(request, timeout=900) as response:
            json.load(response)
    ps = resident()
    dump(root / 'ps-loaded.json', ps)
    if not matches(ps):
        raise TestFault('resident num_ctx differs from frozen setup')


def prepare(root, cell, setup):
    root.mkdir(parents=True)
    family, level, seed = cell['family'], cell['level'], cell['seed']
    if family == 'P':
        fixture, witness, alternate = planning.generate(level, seed)
        planning.audit_fixture(fixture)
        if planning.independent_validate(fixture, witness) or planning.check(fixture, alternate):
            raise TestFault('pilot planning witness validation failed')
        dump(root / 'fixture.json', fixture)
        start = root / 'start'
        start.mkdir()
        dump(start / 'facts.json', fixture)
        contract = (REPO / 'PLANNING.md').read_text().split('## Facts and schemas\n', 1)[1].split(
            '## Trusted API and retained validation\n', 1)[0]
        (start / 'CONTRACT.md').write_text('# Synthetic workflow contract\n\n' + contract)
        prompt = planning.prompt(fixture)
        (start / 'PROMPT.md').write_text(prompt)
        dump(root / 'validation.json', {'witness': witness, 'alternate': alternate,
                                       'checker_sha256': planning.digest(Path(planning.__file__).read_bytes())})
    else:
        coding.generate(level, root / 'bundle', seed)
        start = root / 'bundle/start'
        prompt = (start / 'PROMPT.md').read_text()
    dump(root / 'config.json', dict(family=family, model=cell['model'], start=str(start),
        prompt=prompt, tuning_setup=setup, generation_ceiling=GENERATION_CEILING))
    dump(root / 'exposure.json', cell)


def grade(root, cell):
    result = json.loads((root / 'worker-result.json').read_text())
    if 'grading' in result:
        graded = grading_summary(dict(result['grading'], evidence=result['evidence']))
        dump(root / 'grading-summary.json', graded)
        return graded
    if result['status'] == 'test_fault':
        return {'status': 'test_fault', 'reason': result.get('error', 'worker fault')}
    if result.get('reason') == 'generation_ceiling':
        return {'status': 'model_failure', 'reason': 'generation_ceiling'}
    samples = result.get('samples', [])
    if result['status'] != 'completed' or not samples:
        return {'status': 'test_fault', 'reason': 'incomplete measured worker result'}
    counts = []
    streamed = False
    for sample in samples:
        count = (sample.get('usage') or {}).get('completion_tokens')
        if type(count) is not int or count < 0:
            count = sample.get('tokens')
            if count is None:
                count = sample.get('streamed_tokens', sample.get('chunks', 0))
            streamed = True
        counts.append(count)
    total = sum(counts)
    if result.get('iteration_limit'):
        graded: dict = {'status': 'model_failure', 'reason': 'iteration_limit'}
    elif cell['family'] == 'P':
        fixture = json.loads((root / 'fixture.json').read_text())
        graded = planning.evaluate(fixture, root / 'collected/plan.json')
    else:
        graded = coding.grade(root / 'collected/ledger.py', cell['level'], root / 'bundle')
        graded['status'] = graded.pop('class')
    graded = grading_summary(graded)
    graded.update(aggregate_tokens=total, usage_source='streamed' if streamed else 'aggregate')
    dump(root / 'grading-summary.json', graded)
    return graded


class Pilot(Tuning):
    """Reuse the real monitored launcher, without running any tuning logic."""
    def __init__(self, root, setups, smoke=False, site_root=ARTIFACTS, smoke_models=('TensorFold/Laguna-S-2.1-MLX-4bit',), subset=None, scored=False, subjects=None, round_id=None):
        self.root, self.setups, self.smoke, self.site_root = Path(root), setups, smoke, Path(site_root)
        self.subjects, self.round_id = subjects, round_id
        self.scored = scored
        self.label = 'Scored' if scored else ('Pilot smoke' if smoke else 'Pilot')
        self.subset = subset
        self.smoke_models = tuple(smoke_models)
        self.journal = Journal(self.root / 'journal.jsonl')
        self.runner = Runner(self.journal)
        self.notifier = Notifier(self.journal, ArtifactBoardChannel(
            self.site_root / 'board', 'http://192.168.50.100:18080/'))
        self.current = None

    def initialize(self):
        if any(self.root.iterdir()):
            raise TestFault('pilot artifact directory must be new or empty')
        dump(self.root / 'setups.json', self.setups)
        cells = selection(self.round_id or self.root.name, self.setups, self.smoke, self.smoke_models,
                          self.subset, scored=self.scored, subjects=self.subjects)
        self.runner.enqueue(cells)
        for index, cell in enumerate(cells):
            prepare(self.root / f'trial-{index:04}', cell, self.setups[cell['model']]['setup'])
        dump(self.root / 'manifest.json', {'smoke': self.smoke, 'scored': self.scored,
                                          'round': self.round_id or self.root.name, 'cells': cells,
                                          'setups_sha256': fingerprint(self.setups)})
        self.publish('queued')

    def publish(self, status='running'):
        records = {}
        for cell in self.runner.state()['cells'].values():
            family = 'planning' if cell['family'] == 'P' else 'coding'
            row = records.setdefault(cell['model'], {}).setdefault(family, [])
            row.append(dict(status=cell.get('outcome', cell['state']), score=None,
                note=f"{cell['family']}{cell['level']} replicate {cell['replicate']}; seed {cell['seed']}",
                attempt_id=cell['attempt_id']))
        label = self.label
        model = self.current['model'] if self.current else ('TensorFold/Laguna-S-2.1-MLX-4bit' if self.smoke else 'all six subjects')
        update_site('pilot', status, label + ': ' + status, model=model,
            journal=self.journal.path, pilot=records, root=self.site_root,
            next_job='sponsor review of smoke before full pilot' if self.smoke else 'sponsor calibration review')

    def notify(self, kind, message):
        notice = self.notifier.send(kind, message=message)
        if not self.runner.state()['notices'][notice]['confirmed']:
            raise TestFault('artifact board notice unconfirmed; no inference authorized')

    def execute(self):
        manifest = json.loads((self.root / 'manifest.json').read_text())
        if (manifest['smoke'] != self.smoke or manifest.get('scored', False) != self.scored
                or manifest['setups_sha256'] != fingerprint(self.setups)):
            raise TestFault('prepared pilot setup or selection changed')
        if not self.scored and any(c['state'] != 'queued' for c in self.runner.state()['cells'].values()):
            raise TestFault('pilot already started; no automatic seed retry or restart')
        self.publish()
        self.notify('start', self.label + ' starting')
        indices = {cell['cell_id']: index for index, cell in enumerate(manifest['cells'])}

        def run_cell(cell):
            root = self.root / f"trial-{indices[cell['cell_id']]:04}"
            if cell['retry']:
                root = root.with_name(root.name + '-retry')
            attempt, model = cell['attempt_id'], cell['model']
            classification = root / 'classification.json'
            if classification.exists():
                graded = json.loads(classification.read_text())
                if self.runner.state()['attempts'][attempt]['state'] not in ('provisional', 'final'):
                    self.runner.outcome(attempt, graded['status'], evidence=str(root), grading=graded)
                self.publish()
                return graded
            self.current = dict(model=model, attempt=attempt)
            try:
                if cell['retry']:
                    prepare(root, cell, self.setups[model]['setup'])
                config = json.loads((root / 'config.json').read_text())
                if config['tuning_setup'] != self.setups[model]['setup']:
                    raise TestFault('frozen setup changed')
                self.runner.transition(attempt, 'loading')
                self.publish()
                engine = 'ollama' if model in ('inkling-2-mini', 'qwen3.8-flash-next:125b-mlx', 'qwen4:35b-a3b-nvfp4') else 'mlx'
                load(root, engine, model, config['tuning_setup'])
                before = telemetry(root, 'identity-before', model)
                if before['engine'] != engine:
                    raise TestFault('unexpected served engine')
                self.current['identity'] = before
                for phase in ('ready', 'running'):
                    self.runner.transition(attempt, phase)
                self.publish()
                monitored = self.launch([str(REPO / 'bin/hermes-runtime'), 'comparison.runtime',
                    str(root / 'config.json')], root, {'hard_limit': GENERATION_CEILING}, attempt)
                after = telemetry(root, 'identity-after', model)
                if (before['pid'], before['engine']) != (after['pid'], after['engine']):
                    raise TestFault('served identity changed during pilot cell')
                if monitored['reason'] == 'runaway_backstop':
                    graded = dict(status='model_failure', reason='runaway_backstop', evidence=monitored)
                elif monitored['outcome'] == 'pass':
                    self.runner.transition(attempt, 'grading')
                    graded = grade(root, cell)
                else:
                    graded = dict(status=monitored['outcome'], reason=monitored['reason'], evidence=monitored)
            except Exception as exc:
                graded = dict(status='test_fault', reason=f'{type(exc).__name__}: {exc}')
            if self.runner.state()['attempts'][attempt]['state'] != 'provisional':
                self.runner.outcome(attempt, graded['status'], evidence=str(root), grading=graded)
            dump(root / 'classification.json', graded)
            self.current = None
            self.publish()
            self.notify('progress', f"{model} {cell['family']}{cell['level']}: {graded['status']}")
            return graded

        for cell in manifest['cells']:
            run_cell(self.runner.state()['cells'][cell['cell_id']])
        self.runner.retry_faults(run_cell)
        outcomes = [c['outcome'] for c in self.runner.state()['cells'].values()]
        dump(self.root / 'summary.json', {'outcomes': outcomes, 'smoke': self.smoke,
            'scored': self.scored, 'calibration_approved': False, 'next': 'sponsor review; no automatic next round'})
        self.publish('blocked' if 'test_fault' in outcomes else 'provisional complete')
        self.notify('end', self.label + ' complete; review required')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--artifacts', required=True, type=Path)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--smoke', action='store_true')
    modes.add_argument('--scored', action='store_true')
    parser.add_argument('--smoke-models', nargs='+', default=['TensorFold/Laguna-S-2.1-MLX-4bit'],
                        help='models for --smoke (each runs P1 and C1)')
    parser.add_argument('--cells', nargs='+', help='chosen cells as MODEL:P1 or MODEL:C1; original pilot seeds')
    parser.add_argument('--subjects', nargs='+', help='reviewed subjects for pilot or --scored; all levels and replicates')
    parser.add_argument('--round', dest='round_id', help='round this scored run belongs to')
    parser.add_argument('--prepare-only', action='store_true')
    parser.add_argument('--prepared', action='store_true')
    args = parser.parse_args()
    if args.prepare_only and args.prepared:
        parser.error('--prepare-only and --prepared are mutually exclusive')
    root = external(args.artifacts)
    setups = json.loads(SETUPS.read_text())
    if args.round_id is not None and not args.scored:
        parser.error('--round requires --scored')
    selected = set(args.subjects) if args.subjects is not None else set(args.smoke_models) if args.smoke else set(ELIGIBLE)
    allowed = set(ELIGIBLE) | {'qwen4:35b-a3b-nvfp4'}
    if (not set(ELIGIBLE) <= set(setups) <= allowed or not selected <= set(setups)
            or any(v['status'] not in ('frozen', 'inconclusive') for v in setups.values())):
        raise TestFault('sponsor-reviewed frozen setups required for every selected subject')
    with (ARTIFACTS / 'runner.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit('another runner holds the inference lock')
        pilot = Pilot(root, setups, args.smoke, smoke_models=args.smoke_models, subset=args.cells,
                      scored=args.scored, subjects=args.subjects, round_id=args.round_id)
        if not args.prepared:
            pilot.initialize()
        if not args.prepare_only:
            try:
                pilot.execute()
            except Exception:
                pilot.publish('blocked')
                raise


if __name__ == '__main__':
    main()
