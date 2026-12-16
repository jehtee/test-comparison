"""Disjoint step-4 tuning controller. No inference occurs on import or selftest.

The entry gate is final. A manifest supplies the six admitted routes, explicit
constructor options and direct-probe mappings.
Unsupported dimensions remain unchanged and are disclosed. Every trial
uses the shared 300,000 completion-token runaway backstop, including thinking.
Generation is not a search dimension. Backstop hits retain a submission check.
No controls, reference-agent runs, pilot or sponsor adjudication occur here.
"""
import argparse
import copy
import fcntl
import hashlib
import itertools
import json
import math
import os
from pathlib import Path
import random
import statistics
import subprocess
import sys

from comparison.isolation import TestFault, Workspace, sandbox_command
from comparison.runner import (Journal, Notifier, Runner, Watchdog, monitor_process, project,
                               grade_tuning_submission, grading_summary)

REPO = Path(__file__).resolve().parents[1]
ARTIFACTS = Path.home() / '.hermes/artifacts/test-comparison'
CELLS = ('planning-small', 'planning-large', 'coding-small', 'coding-large')
OPTION_ORDER = ('context', 'thinking', 'sampling', 'session', 'subagents')
ELIGIBLE = ('TensorFold/Laguna-S-2.1-MLX-4bit',
            'mlx-community/KAT-Coder-V2.5-Dev-OptiQ-4bit',
            'mlx-community/Qwen3.8-27B-4bit',
            'mlx-community/gemma-4-31b-it-4bit', 'inkling-2-mini',
            'qwen3.8-flash-next:125b-mlx')
VERSION = 'tuning-v1'


def dump(path, value):
    Path(path).write_text(json.dumps(value, indent=2, allow_nan=False) + '\n')


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def external(path):
    raw = Path(path).expanduser().absolute()
    if '..' in raw.parts or any(p.is_symlink() for p in (raw, *raw.parents)):
        raise TestFault('unsafe artifact path')
    if ARTIFACTS != raw and ARTIFACTS not in raw.parents:
        raise TestFault('artifacts must be inside authorized artifact root')
    return raw


def candidates(options):
    """Greedy option-value then pair coverage; input value order is the tie break."""
    if set(options) != set(OPTION_ORDER) or any(not options[k] for k in OPTION_ORDER):
        raise TestFault('all five capability dimensions need discovered values')
    combinations = list(itertools.product(*(range(len(options[k])) for k in OPTION_ORDER)))
    combinations = [combo for combo in combinations if not thinking_with_greedy(
        {k: options[k][i] for k, i in zip(OPTION_ORDER, combo)})]
    selected, seen_values, seen_pairs = [], set(), set()
    def coverage(combo):
        values = set(enumerate(combo))
        pairs = set(itertools.combinations(sorted(values), 2))
        return values, pairs
    while combinations and len(selected) < max(6, max(map(len, options.values()))):
        def score(combo):
            values, pairs = coverage(combo)
            return len(values - seen_values), len(pairs - seen_pairs)
        combo = max(combinations, key=score)  # stable product order breaks ties
        combinations.remove(combo)
        values, pairs = coverage(combo)
        seen_values |= values
        seen_pairs |= pairs
        selected.append({k: copy.deepcopy(options[k][i]) for k, i in zip(OPTION_ORDER, combo)})
    unique = {fingerprint(setup): setup for setup in selected}
    if len(unique) != len(selected):
        raise TestFault('capability values produce duplicate setups')
    return selected


from comparison.runner import RUNAWAY_BACKSTOP
GENERATION_CEILING = RUNAWAY_BACKSTOP


def thinking_with_greedy(setup):
    """True for a setup that reasons (thinking on) with greedy decoding (temperature 0).
    Published model guidance rules this pairing out: it loops without end
    (sponsor-ruling-greedy-thinking-20261130.md)."""
    temperature = ((setup.get('sampling') or {}).get('request_overrides') or {}).get('temperature')
    if temperature != 0:
        return False
    thinking = (setup.get('thinking') or {}).get('request_overrides') or {}
    extra = thinking.get('extra_body') or {}
    native = extra.get('think', thinking.get('think'))
    if native is not None:
        return native is not False
    kwargs = extra.get('chat_template_kwargs') or {}
    if kwargs.get('enable_thinking') is False or thinking.get('reasoning_effort') == 'none':
        return False
    return bool(kwargs.get('enable_thinking') or thinking.get('reasoning_effort'))


def select_candidate(trials, count, setups=None, require_thinking=False):
    ranked = []
    for index in range(count):
        if setups is not None and thinking_with_greedy(setups[index]):
            continue
        rows = [r for r in trials if r['candidate'] == index and not r['holdout']]
        if len(rows) != 4 or {r['cell'] for r in rows} != set(CELLS):
            raise TestFault('candidate coverage incomplete')
        if any(r['outcome'] == 'test_fault' for r in rows):
            raise TestFault('unresolved candidate fault')
        rates = [r['tokens_per_second'] for r in rows]
        if any(type(v) not in (int, float) or not math.isfinite(v) or v <= 0 for v in rates):
            raise TestFault('missing defensible candidate speed')
        speed = statistics.median(rates)
        if require_thinking and setups is not None and setups[index]['thinking']['request_overrides']['extra_body']['think'] is False:
            continue
        if speed >= 15:
            ranked.append((sum(r['outcome'] == 'pass' for r in rows), speed, -index))
    if not ranked:
        raise TestFault('no candidate meets measured speed floor')
    return -max(ranked)[2]


def planning_fixture(cell, holdout=False):
    """Directed tile-chain assembly: no scheduling, resources, or scored schemas."""
    large = cell.endswith('large')
    rng = random.Random(f'{VERSION}:{cell}:{holdout}')
    count = 28 if large else 6
    namespace = 'unseen' if holdout else 'search'
    # A chain plus reversible excursions admits multiple valid witnesses.
    vertices = [f'{namespace}-junction-{i}' for i in range(count // 2 + 1)]
    edges = []
    for i in range(count // 2):
        parent = rng.randrange(i + 1)
        edges.extend([(vertices[parent], vertices[i + 1]), (vertices[i + 1], vertices[parent])])
    tiles = [{'tile': f'{namespace}-tile-{i}', 'left': a, 'right': b} for i, (a, b) in enumerate(edges)]
    rng.shuffle(tiles)
    return {'tiles': tiles, 'origin': vertices[0], 'terminal': vertices[0], 'cell': cell}


def plan_reference(fixture):
    remaining = list(fixture['tiles'])
    # Standard postorder Euler traversal, independent of checker traversal.
    stack, used, result = [(fixture['origin'], None)], set(), []
    while stack:
        vertex, incoming = stack[-1]
        edge = next((e for e in remaining if e['tile'] not in used and e['left'] == vertex), None)
        if edge:
            used.add(edge['tile'])
            stack.append((edge['right'], edge['tile']))
        else:
            stack.pop()
            if incoming is not None:
                result.append(incoming)
    return {'chain': result[::-1]}


def check_plan(fixture, answer):
    if type(answer) is not dict or set(answer) != {'chain'} or type(answer['chain']) is not list:
        return False
    chain = answer['chain']
    if not all(type(x) is str for x in chain):
        return False
    tiles = {e['tile']: e for e in fixture['tiles']}
    if len(chain) != len(tiles) or set(chain) != set(tiles):
        return False
    vertex = fixture['origin']
    for name in chain:
        if tiles[name]['left'] != vertex:
            return False
        vertex = tiles[name]['right']
    return vertex == fixture['terminal']


# Pure string-expression evaluation, unrelated to the scored event ledger.
OPS = ('cat', 'reverse', 'upper', 'lower', 'repeat', 'take', 'drop',
       'rotate', 'replace', 'join', 'unique', 'sort', 'stride', 'wrap')
RULES = {
    'cat': 'Concatenate all children in order.',
    'reverse': 'Reverse the first child by Unicode code points.',
    'upper': 'Apply str.upper to the first child.',
    'lower': 'Apply str.lower to the first child.',
    'repeat': 'Repeat the first child n times, n is nonnegative.',
    'take': 'Return first child sliced [:n].',
    'drop': 'Return first child sliced [n:].',
    'rotate': 'Left rotate first child by n modulo its length; empty stays empty.',
    'replace': 'Replace every nonoverlapping occurrence of old with new in first child, using str.replace.',
    'join': 'Join all children using sep.',
    'unique': 'Keep only first occurrence of each code point in first child.',
    'sort': 'Sort code points of first child ascending using Python order.',
    'stride': 'Return first child sliced [::n], n is positive.',
    'wrap': 'Return prefix + first child + suffix.',
}


def oracle(node):
    if type(node) is str:
        return node
    children = list(map(oracle, node['children']))
    op = node['op']
    text = children[0] if children else ''
    if op == 'cat': return ''.join(children)
    if op == 'reverse': return ''.join(reversed(text))
    if op == 'upper': return text.upper()
    if op == 'lower': return text.lower()
    if op == 'repeat': return ''.join(text for _ in range(node['n']))
    if op == 'take': return text[:node['n']]
    if op == 'drop': return text[node['n']:]
    if op == 'rotate':
        n = node['n'] % len(text) if text else 0
        return text[n:] + text[:n]
    if op == 'replace': return text.replace(node['old'], node['new'])
    if op == 'join': return node['sep'].join(children)
    if op == 'unique':
        return ''.join(c for i, c in enumerate(text) if c not in text[:i])
    if op == 'sort': return ''.join(sorted(text))
    if op == 'stride': return ''.join(c for i, c in enumerate(text) if i % node['n'] == 0)
    if op == 'wrap': return node['prefix'] + text + node['suffix']
    raise TestFault('unknown generated expression operation')


REFERENCE = '''def render(node):
    if isinstance(node, str): return node
    xs = [render(x) for x in node['children']]
    s = xs[0] if xs else ''
    op = node['op']
    n = node.get('n', 1)
    actions = {
        'cat': lambda: ''.join(xs), 'reverse': lambda: s[::-1],
        'upper': lambda: s.upper(), 'lower': lambda: s.lower(),
        'repeat': lambda: s*n, 'take': lambda: s[:n], 'drop': lambda: s[n:],
        'rotate': lambda: s[n % len(s):] + s[:n % len(s)] if s else '',
        'replace': lambda: s.replace(node['old'], node['new']),
        'join': lambda: node['sep'].join(xs),
        'unique': lambda: ''.join(dict.fromkeys(s)),
        'sort': lambda: ''.join(sorted(s)), 'stride': lambda: s[::n],
        'wrap': lambda: node['prefix'] + s + node['suffix']}
    return actions[op]()
'''


def coding_fixture(cell, holdout=False):
    rng = random.Random(f'{VERSION}:{cell}:{holdout}')
    operations = OPS if cell.endswith('large') else OPS[:4]
    def expression(op, children):
        return dict(op=op, children=children, n=2, old='a', new='XY', sep=':', prefix='<', suffix='>')
    cases = ['', 'aAaß🙂a', 'é\n0']
    for op in operations:
        cases.extend(expression(op, [s, 'b']) for s in ('abAa', '', 'ßé🙂a'))
    for _ in range(24 if cell.endswith('large') else 8):
        node = ''.join(rng.choice('abcABCßé🙂') for _ in range(64 if cell.endswith('large') else 6))
        for _ in range(8 if cell.endswith('large') else 2):
            node = expression(rng.choice(operations), [node, 'za'])
        cases.append(node)
    if holdout:
        cases = [{'op': 'cat', 'children': [node, 'unseen-only-Ω']} for node in cases]
    return {'cell': cell, 'operations': list(operations), 'cases': cases}


def grade_code(source, fixture, root):
    """Execute only submitted code in a fresh sandbox; oracle stays in parent."""
    root = Path(root)
    root.mkdir(parents=True, exist_ok=False)
    start = root / 'start'
    start.mkdir()
    (start / 'ledger.py').write_text(source)
    workspace = Workspace(root / 'workspaces', start, ['ledger.py'])
    script = ("import json,sys; sys.path.insert(0,'.'); import ledger; "
              "xs=json.load(sys.stdin); print(json.dumps([ledger.render(x) for x in xs]))")
    command = sandbox_command([str(Path(sys.executable).resolve()), '-I', '-S', '-B', '-c', script],
                              workspace, readonly=[Path(sys.base_prefix)])
    env = {'PATH': '/usr/bin:/bin', 'HOME': str(workspace.path),
           'TMPDIR': str(workspace.path), 'PYTHONDONTWRITEBYTECODE': '1'}
    from comparison.runner import cancel_tree
    with (root / 'stdout.txt').open('wb') as out, (root / 'stderr.txt').open('wb') as err:
        actor = subprocess.Popen(command, cwd=workspace.path, env=env, stdin=subprocess.PIPE,
                                 stdout=out, stderr=err, start_new_session=True, close_fds=True)
        timed_out = False
        try:
            actor.communicate(json.dumps(fixture['cases']).encode(), timeout=30)
        except subprocess.TimeoutExpired:
            timed_out = True
        finally:
            cancel_tree(actor, grace=0)
    # Bounded checker workload only; never a subject response wall timeout.
    try:
        actual = json.loads((root / 'stdout.txt').read_text())
    except (ValueError, UnicodeError):
        actual = None
    expected = [oracle(node) for node in fixture['cases']]
    passed = not timed_out and actor.returncode == 0 and actual == expected
    result = {'pass': passed, 'returncode': actor.returncode, 'timeout': timed_out,
              'cases': len(expected), 'actual': actual, 'expected': expected}
    dump(root / 'check.json', result)
    return passed


def validate_corpus(root):
    """Retain reference, alternate witness and clause-mutant acceptance evidence."""
    root = Path(root)
    root.mkdir(parents=True, exist_ok=False)
    evidence = []
    for holdout in (False, True):
        for cell in CELLS:
            dest = root / (('holdout-' if holdout else 'search-') + cell)
            dest.mkdir()
            if cell.startswith('planning'):
                fixture = planning_fixture(cell, holdout)
                good = plan_reference(fixture)
                alternate_fixture = copy.deepcopy(fixture)
                alternate_fixture['tiles'].reverse()
                alternate = plan_reference(alternate_fixture)
                # This topology may have a unique valid ordering; alternate JSON
                # representation is not misrepresented as a distinct witness.
                mutants = {'missing': None, 'empty': {}, 'incomplete': {'chain': good['chain'][:-1]},
                           'duplicate': {'chain': good['chain'][:-1] + good['chain'][:1]},
                           'direction': {'chain': list(reversed(good['chain']))},
                           'unknown': {'chain': ['unknown'] + good['chain'][1:]}}
                checks = {'reference': check_plan(fixture, good),
                          'alternate': check_plan(fixture, alternate),
                          **{k: not check_plan(fixture, v) for k, v in mutants.items()}}
                dump(dest / 'reference.json', good)
                dump(dest / 'mutants.json', mutants)
            else:
                fixture = coding_fixture(cell, holdout)
                checks = {'reference': grade_code(REFERENCE, fixture, dest / 'reference'),
                          'skeleton': not grade_code('def render(node): pass\n', fixture, dest / 'skeleton')}
                for op in fixture['operations']:
                    mutant = REFERENCE.replace("    op = node['op']", "    op = node['op']\n    if op == " + repr(op) + ": return 'BROKEN'")
                    checks[op] = not grade_code(mutant, fixture, dest / ('mutant-' + op))
            dump(dest / 'fixture.json', fixture)
            dump(dest / 'validation.json', checks)
            evidence.append({'cell': cell, 'holdout': holdout, 'checks': checks, 'evidence': str(dest)})
    dump(root / 'validation.json', evidence)
    if not all(all(row['checks'].values()) for row in evidence):
        raise TestFault('tuning checker validation failed')
    return evidence


def prepare_trial(root, model, cell, setup, holdout=False):
    root.mkdir(parents=True, exist_ok=False)
    start = root / 'start'
    start.mkdir()
    fixture = planning_fixture(cell, holdout) if cell.startswith('planning') else coding_fixture(cell, holdout)
    if cell.startswith('planning'):
        dump(start / 'tiles.json', fixture)
        contract = ('Assemble a directed tile chain. Write plan.json as exactly {"chain": [tile IDs]}. '
                    'Use every tile exactly once. First left endpoint must be origin, each right '
                    'endpoint must equal the next left endpoint, and final right must be terminal. '
                    'Do not reverse tiles. Read tiles.json. No execution or solvers are permitted.')
        family = 'P'
    else:
        contract = ('Implement ledger.py: render(node) returns a string without mutating node. '
                    'Inputs are valid finite JSON trees: a string is a literal; otherwise a dict '
                    'has op and children (list of trees), plus parameters described below. '
                    'Recursively render children before applying the operation. No other API or errors are graded.\n' +
                    '\n'.join(op + ': ' + RULES[op] for op in fixture['operations']))
        (start / 'ledger.py').write_text('def render(node):\n    raise NotImplementedError\n')
        examples = fixture['cases'][-(16 if cell.endswith('large') else 2):]
        dump(start / 'examples.json', [{'input': x, 'output': oracle(x)} for x in examples])
        (start / 'test_public.py').write_text('import json,ledger\nfor x in json.load(open("examples.json")):\n    assert ledger.render(x["input"]) == x["output"]\nprint("public-ok")\n')
        contract += '\nRead examples.json and run test_public.py through bench_run if useful.'
        family = 'C'
    (start / 'contract.txt').write_text(contract)
    config = {'family': family, 'model': model, 'start': str(start),
              'prompt': contract, 'tuning_setup': setup}
    dump(root / 'config.json', config)
    dump(root / 'hidden-fixture.json', fixture)
    return fixture


def checked_manifest(path, runtime_options, subjects=None):
    """Read an explicit capability export; no inferred server option semantics."""
    manifest = json.loads(external(path).read_text())
    if set(manifest.get('routes', {})) != set(subjects or ELIGIBLE):
        raise TestFault('manifest must name the exact selected eligible subjects')
    from comparison.runtime import checked_tuning_kwargs
    # Validation uses the discovered allowlist without constructing an agent.
    for model, route in manifest['routes'].items():
        if route['hard_limit'] is not None and (type(route['hard_limit']) is not int or route['hard_limit'] <= 0):
            raise TestFault('invalid discovered route hard limit')
        setups = candidates(route['options'])
        limit = max(6, max(map(len, route['options'].values())))
        if not 1 <= len(setups) <= limit or len({fingerprint(s) for s in setups}) != len(setups):
            raise TestFault('discovery must provide distinct legal setups within value-coverage limit: ' + model)
        route['setup_count'] = len(setups)
        for dimension in OPTION_ORDER:
            evidence = route.get('sources', {}).get(dimension, [])
            if ([r.get('value') for r in evidence] != route['options'][dimension] or
                    any(not r.get('source') for r in evidence)):
                raise TestFault('axis value source missing: ' + model + ': ' + dimension)
        for setup in setups:
            if setup['subagents'] != {}:
                raise TestFault('delegation is not supported by the broker surface')
            for dimension in OPTION_ORDER[:-1]:
                if not isinstance(setup[dimension], dict):
                    raise TestFault('setup dimensions must be explicit constructor dictionaries')
            try:
                applied = checked_tuning_kwargs(setup, runtime_options)
            except RuntimeError as exc:
                raise TestFault('option unsupported by installed explicit Hermes constructor: ' + str(exc)) from exc
            request = applied.get('request_overrides', {})
            body = request.get('extra_body', {})
            forbidden = {'model', 'messages', 'stream', 'stream_options', 'tools', 'max_tokens'}
            if 'max_tokens' in applied or (set(request) | set(body)) & {'max_tokens', 'max_completion_tokens'}:
                raise TestFault('generation is a measured allowance, not a candidate hyperparameter')
            if (set(request) | set(body)) & forbidden:
                raise TestFault('request overrides cannot change route or broker identity')
            probe = route['probe_overrides'].get(fingerprint(setup))
            if not isinstance(probe, dict) or set(probe) & {'model', 'messages', 'stream', 'stream_options', 'tools', 'max_tokens'}:
                raise TestFault('missing or invalid route-discovered direct-probe mapping')
    return manifest


def classify_worker(root, fixture, cap):
    result = json.loads((root / 'worker-result.json').read_text())
    if 'grading' in result:
        graded = grading_summary(result['grading'])
        dump(root / 'grading-summary.json', graded)
        return graded['status'], result['evidence']['tokens_used'], False
    if result['status'] == 'test_fault':
        raise TestFault('subject runtime reported a within-route fault')
    samples = result.get('samples', [])
    if result.get('reason') == 'generation_ceiling':
        dump(root / 'grading-summary.json', grading_summary(dict(status='model_failure',
             reason='generation_ceiling', aggregate_tokens=None)))
        return 'model_failure', None, True
    if result['status'] != 'completed' or not samples:
        raise TestFault('subject did not produce a complete measured result')
    usage = []
    usage_source = 'aggregate'
    for sample in samples:
        count = (sample.get('usage') or {}).get('completion_tokens')
        sample_source = 'aggregate'
        if type(count) is not int or count < 0:
            count = sample.get('tokens')
            if count is None:
                count = sample.get('streamed_tokens', sample.get('chunks', 0))
            sample_source = usage_source = 'streamed'
        sample['usage_source'] = sample_source
        usage.append(count)
    dump(root / 'worker-result.json', result)
    total = sum(usage)
    if cap is not None and total >= cap:
        dump(root / 'grading-summary.json', grading_summary(dict(status='model_failure',
             reason='generation_ceiling', aggregate_tokens=total, usage_source=usage_source)))
        return 'model_failure', total, True
    if result.get('iteration_limit') or any(
            'length' in row.get('finishes', []) for row in samples):
        dump(root / 'grading-summary.json', grading_summary(dict(status='model_failure',
             reason='iteration_limit' if result.get('iteration_limit') else 'completion_length',
             aggregate_tokens=total, usage_source=usage_source)))
        return 'model_failure', total, False
    submitted = root / 'collected' / ('plan.json' if fixture['cell'].startswith('planning') else 'ledger.py')
    graded = grade_tuning_submission(root, fixture, submitted)
    passed = graded['status'] == 'pass'
    dump(root / 'grading-summary.json', dict(graded, **{'pass': passed}, aggregate_tokens=total,
                                           usage_source=usage_source))
    return ('pass' if passed else 'model_failure'), total, False


def probe_worker(path):
    """Isolated-runtime entry; reuse the validated raw SSE probe recorder."""
    import comparison.probes as probes
    from hermes_cli.runtime_provider import resolve_runtime_provider
    config = json.loads(path.read_text())
    runtime = resolve_runtime_provider(requested='adlerbot', target_model=config['model'])
    if runtime.get('source') != 'custom_provider:adlerbot':
        raise TestFault('probe provider is not explicit Adlerbot')
    from comparison.qwen4_shim import route
    runtime = route(runtime, config['model'])
    original = probes.request_body
    probes.request_body = lambda model: {**original(model), **config['probe_overrides']}
    try:
        samples = probes.run_probes(runtime, config['model'], path.parent)
        dump(path.parent / 'probe-samples.json', samples)
    finally:
        probes.request_body = original


class Tuning:
    def __init__(self, root, manifest, notifier=None, subjects=None):
        self.root, self.manifest = root, manifest
        self.subjects = tuple(subjects or ELIGIBLE)
        self.journal = Journal(root / 'journal.jsonl')
        self.runner = Runner(self.journal)
        self.notifier = notifier
        self.trials, self.frozen = [], {}
        self.progress: dict = {m: dict(done=0, total=4 * manifest.get('routes', {}).get(m, {}).get('setup_count', 6) + 4,
                                setup_count=manifest.get('routes', {}).get(m, {}).get('setup_count', 6),
                                running=False, setup=None, note='queued')
                         for m in self.subjects}
        self.current = None
        self.carried = {}
        self.reruns = set()

    @staticmethod
    def trial_key(row):
        return row['model'], row['candidate'], row['cell'], row['holdout']

    def carry(self, source):
        """Reuse only completed results under the identical discovered manifest."""
        source = external(source)
        if json.loads((source / 'manifest.json').read_text()) != self.manifest:
            raise TestFault('carry requires the same manifest')
        rows = json.loads((source / 'trials.json').read_text())
        for old in rows:
            key = self.trial_key(old)
            record = self.progress[old['model']]
            if old['outcome'] not in ('pass', 'model_failure'):
                self.reruns.add(key)
                record['rerun'] = record.get('rerun', 0) + 1
                continue
            setup = candidates(self.manifest['routes'][old['model']]['options'])[old['candidate']]
            config = json.loads((Path(old['evidence']) / 'config.json').read_text())
            if config['model'] != old['model'] or config['tuning_setup'] != setup:
                raise TestFault('carried evidence does not match the selected setup')
            row = dict(old, carried_from=str(source))
            attempt = self.begin(Path(row['evidence']), row['model'], row['cell'], setup,
                                 row['candidate'], row['holdout'])
            for phase in ('ready', 'running', 'grading'):
                self.runner.transition(attempt, phase)
            self.runner.outcome(attempt, row['outcome'], reason=row.get('reason'),
                                evidence=row['evidence'], carried_from=str(source))
            self.current = None
            self.carried[key] = row
            self.trials.append(row)
            record['done'] += 1
            record['carried'] = record.get('carried', 0) + 1
        for record in self.progress.values():
            record.setdefault('carried', 0)
            record.setdefault('rerun', 0)
            record['rerun_done'] = 0
        dump(self.root / 'trials.json', self.trials)
        dump(self.root / 'carry.json', {'source': str(source), 'carried': len(self.carried),
                                       'rerun': len(self.reruns)})

    def notice(self, kind, message, **details):
        if self.notifier is None:
            raise TestFault('artifact board channel is unconfigured')
        notice = self.notifier.send(kind, message=message, **details)
        if not self.runner.state()['notices'][notice]['confirmed']:
            raise TestFault('artifact board notice unconfirmed; stopped before inference')
        self.site()

    def begin(self, root, model, family, setup, candidate=None, holdout=False):
        attempt = str(root) + ':1'
        self.journal.append('queue', cells=[dict(cell_id=str(root), attempt_id=attempt,
            round='tuning' if family in CELLS else 'tuning-speed', model=model, family=family,
            level=0, replicate=1, candidate='holdout' if holdout else candidate, tuning_cell=family,
            setup_hash=fingerprint(setup), route='adlerbot', control=False, seed=None, retry=0)])
        self.current = {'attempt': attempt, 'model': model, 'evidence': str(root)}
        self.runner.transition(attempt, 'loading')
        return attempt

    def site(self, reason=None, complete=False):
        from comparison.site_state import update_site
        model, note = 'none', reason or 'Awaiting sponsor review' if complete or reason else 'Tuning running'
        if self.current is not None:
            model, note = self.current['model'], self.current['attempt']
        if reason or complete:
            for record in self.progress.values():
                record['running'] = False
        update_site('tuning', 'blocked' if reason else ('provisional complete' if complete else 'running'),
                    note, model=model, journal=self.journal.path, tuning=self.progress)

    def launch(self, command, root, route, attempt):
        from comparison.gates import Progress, telemetry
        cap_path = root / 'config.json'
        cap = json.loads(cap_path.read_text()).get('generation_ceiling', route['hard_limit'])
        watchdog = Watchdog(cap)
        agent_progress = Progress(root)
        def progress():
            sample = agent_progress()
            # Chunks are progress only, never generated-token estimates.
            sample['counters'].pop('generated_chunks', None)
            return sample
        active = self.current
        if active is None:
            raise TestFault('worker launch has no queued attempt')
        def health(_route):
            try:
                after = telemetry(root, 'stall-health', active['model'])
                return after['pid'] == active['identity']['pid']
            except Exception:
                return False
        monitored = monitor_process(command, REPO, root / 'worker.log', self.runner, attempt,
                                    watchdog, progress, health, notifier=self.notifier, poll=1)
        progress()
        dump(root / 'monitor-result.json', monitored)
        return monitored

    def speed(self, model, index, setup, route):
        root = self.root / ('subject-' + str(self.subjects.index(model))) / ('speed-' + str(index))
        root.mkdir(parents=True)
        attempt = self.begin(root, model, 'speed', setup, candidate=index)
        from comparison.gates import telemetry
        active = self.current
        assert active is not None
        active['identity'] = telemetry(root, 'identity-before', model)
        for phase in ('ready', 'running'):
            self.runner.transition(attempt, phase)
        dump(root / 'config.json', {'model': model, 'probe_overrides': route['probe_overrides'][fingerprint(setup)]})
        self.notice('activity', 'Measuring discovered candidate with raw no-tools SSE probes', model=model, candidate=index)
        monitored = self.launch([str(REPO / 'bin/hermes-runtime'), 'comparison.tuning', '--probe-worker', str(root / 'config.json')], root, route, attempt)
        if monitored['outcome'] != 'pass':
            raise TestFault('direct speed measurement interrupted; no valid candidate rate')
        samples = json.loads((root / 'probe-samples.json').read_text())
        rates = [s.get('tokens_per_second') for s in samples]
        if len(samples) != 3 or any(s.get('faults') or s.get('done') is not True for s in samples) or any(
                type(v) not in (int, float) or not math.isfinite(v) or v <= 0 for v in rates):
            raise TestFault('invalid direct candidate speed evidence')
        after = telemetry(root, 'identity-after', model)
        if (after['pid'], after['engine']) != (active['identity']['pid'], active['identity']['engine']):
            raise TestFault('served process changed during candidate speed probe')
        self.runner.transition(attempt, 'grading')
        self.runner.outcome(attempt, 'pass', samples=samples, evidence=str(root))
        self.current = None
        return statistics.median(rates)

    def trial(self, model, index, cell, setup, route, completed, holdout=False):
        key = (model, index, cell, holdout)
        if key in self.carried:
            row = self.carried[key]
            if row.get('aggregate_tokens') is not None:
                completed[cell].append(row['aggregate_tokens'])
            return row
        name = ('holdout' if holdout else 'search') + '-' + str(index) + '-' + cell
        if getattr(self, 'retrying', False):
            name += '-retry'
        root = self.root / ('subject-' + str(self.subjects.index(model))) / name
        fixture = prepare_trial(root, model, cell, setup, holdout)
        budget = {'tokens': GENERATION_CEILING, 'source': 'fixed per-trial completion tokens'}
        config = json.loads((root / 'config.json').read_text())
        config['generation_ceiling'] = budget['tokens']
        config['generation_request_limit'] = route.get('request_limit')
        dump(root / 'config.json', config)
        dump(root / 'allowance.json', budget)
        attempt = self.begin(root, model, cell, setup, index, holdout)
        active = self.current
        assert active is not None
        active.update(candidate=index, cell=cell, holdout=holdout)
        self.progress[model].update(running=True, setup=setup, note=name)
        from comparison.gates import telemetry
        before = telemetry(root, 'identity-before', model)
        active['identity'] = before
        self.notice('progress', 'Starting disjoint tuning cell', model=model, candidate=index,
                    cell=cell, holdout=holdout, generation_allowance=budget)
        for phase in ('ready', 'running'):
            self.runner.transition(attempt, phase)
        monitored = self.launch([str(REPO / 'bin/hermes-runtime'), 'comparison.runtime', str(root / 'config.json')], root, route, attempt)
        after = telemetry(root, 'identity-after', model)
        if (before['pid'], before['engine']) != (after['pid'], after['engine']):
            raise TestFault('served identity changed during tuning cell')
        reason = monitored['reason']
        if monitored['reason'] == 'runaway_backstop':
            outcome, tokens = monitored['outcome'], monitored['tokens_used']
        elif monitored['outcome'] == 'pass':
            self.runner.transition(attempt, 'grading')
            outcome, tokens, ceiling_hit = classify_worker(root, fixture, GENERATION_CEILING)
            if ceiling_hit:
                reason = 'generation_ceiling'
            if outcome == 'model_failure' and (root / 'grading-summary.json').exists():
                reason = json.loads((root / 'grading-summary.json').read_text())['reason']
        else:
            outcome, tokens = monitored['outcome'], None
        row = dict(active, outcome=outcome, reason=reason, aggregate_tokens=tokens)
        row.pop('identity', None)
        state = self.runner.state()['attempts'][attempt]
        if state['state'] != 'provisional':
            self.runner.outcome(attempt, outcome, reason=reason,
                                aggregate_tokens=tokens, evidence=str(root), allowance=budget)
        self.trials.append(row)
        dump(root / 'classification.json', row)
        dump(self.root / 'trials.json', self.trials)
        self.progress[model]['done'] += 1
        if key in self.reruns:
            self.progress[model]['rerun_done'] += 1
        self.progress[model]['note'] = f'{name}: {outcome}'
        self.current = None
        self.notice('progress', 'Provisional tuning classification', **row)
        if tokens is not None and outcome == 'pass':
            completed[cell].append(tokens)
        return row

    def safe_trial(self, model, index, cell, setup, route, completed, holdout=False):
        """A trial fault is evidence, not an orchestration stop."""
        try:
            return self.trial(model, index, cell, setup, route, completed, holdout)
        except TestFault as exc:
            active: dict = self.current or dict(model=model, candidate=index, cell=cell,
                                         holdout=holdout, evidence=str(self.root))
            row = {k: v for k, v in active.items() if k != 'identity'}
            row.update(outcome='test_fault', reason=str(exc), aggregate_tokens=None)
            if self.current:
                attempt = active['attempt']
                if self.runner.state()['attempts'][attempt]['state'] != 'provisional':
                    self.runner.outcome(attempt, 'test_fault', reason=str(exc), evidence=row['evidence'])
                dump(Path(row['evidence']) / 'classification.json', row)
            self.trials.append(row)
            self.progress[model]['done'] += 1
            self.current = None
            dump(self.root / 'trials.json', self.trials)
            return row

    def retry_faults(self):
        from comparison.gates import controller
        faults = [row for row in self.trials if row['outcome'] == 'test_fault']
        for old in faults:
            model = old['model']
            route = self.manifest['routes'][model]
            setup = candidates(route['options'])[old['candidate']]
            engine = 'ollama' if model in ('inkling-2-mini', 'qwen3.8-flash-next:125b-mlx', 'qwen4:35b-a3b-nvfp4') else 'mlx'
            subject = self.root / ('subject-' + str(self.subjects.index(model)))
            try:
                controller(subject, 'retry-switch', 'switch', '--engine', engine, model)
                self.retrying = True
                row = self.safe_trial(model, old['candidate'], old['cell'], setup, route,
                                      {cell: [] for cell in CELLS}, old['holdout'])
                row['retry_of'] = old.get('attempt', old['evidence'])
                # Keep the first fault in its journal/evidence, not as an extra replicate.
                self.trials.remove(old)
                self.progress[model]['done'] -= 1
                if 'tokens_per_second' in old:
                    row['tokens_per_second'] = old['tokens_per_second']
                if 'attempt' in row:
                    dump(Path(row['evidence']) / 'classification.json', row)
            except TestFault as exc:
                old['retry_fault'] = str(exc)
            finally:
                self.retrying = False
                self.current = None
                self.progress[model]['running'] = False
            dump(self.root / 'trials.json', self.trials)
        for model, frozen in self.frozen.items():
            if not any(row['model'] == model for row in faults):
                continue
            rows = [r for r in self.trials if r['model'] == model]
            if frozen.get('candidate') is not None:
                held = [r for r in rows if r['holdout'] and r['candidate'] == frozen['candidate']]
                frozen['holdouts'] = [r['evidence'] for r in held]
                frozen['status'] = 'frozen' if len(held) == len(CELLS) and all(
                    r['outcome'] == 'pass' for r in held) and not any(
                    r['outcome'] == 'test_fault' for r in rows) else 'inconclusive'
            self.progress[model].update(running=False, note=frozen['status'] + '; sponsor review pending')
        dump(self.root / 'frozen.json', self.frozen)

    def run(self):
        from comparison.gates import controller, telemetry
        self.notice('progress', 'Step 4 tuning started; all classifications remain provisional')
        validate_corpus(self.root / 'checker-validation')
        for model in self.subjects:
            route = self.manifest['routes'][model]
            subject = self.root / ('subject-' + str(self.subjects.index(model)))
            subject.mkdir()
            self.notice('progress', 'Before loading eligible subject', model=model)
            engine = 'ollama' if model in ('inkling-2-mini', 'qwen3.8-flash-next:125b-mlx', 'qwen4:35b-a3b-nvfp4') else 'mlx'
            controller(subject, 'switch', 'switch', '--engine', engine, model)
            identity = telemetry(subject, 'loaded-identity', model)
            if identity['engine'] != engine:
                raise TestFault('unexpected served engine')
            setups = candidates(route['options'])
            dump(subject / 'candidates.json', setups)
            completed = {cell: [] for cell in CELLS}
            rows = []
            for index, setup in enumerate(setups):
                candidate_rows: list[dict] = [self.safe_trial(model, index, cell, setup, route, completed) for cell in CELLS]
                if all(row.get('model') == model and self.trial_key(row) in self.carried and
                       type(row.get('tokens_per_second')) in (int, float) and
                       row['tokens_per_second'] > 0 for row in candidate_rows):
                    speed = statistics.median(row['tokens_per_second'] for row in candidate_rows)
                else:
                    speed = self.speed(model, index, setup, route)
                for row in candidate_rows:
                    row['tokens_per_second'] = speed
                rows.extend(candidate_rows)
                dump(self.root / 'trials.json', self.trials)
            try:
                winner = select_candidate(rows, len(setups), setups,
                                          require_thinking=route.get('require_thinking', False))
            except TestFault as exc:
                self.frozen[model] = {'status': 'inconclusive', 'reason': str(exc),
                                      'review': 'provisional; no sponsor adjudication supplied'}
                self.progress[model].update(running=False, note='inconclusive: ' + str(exc))
                dump(self.root / 'frozen.json', self.frozen)
                continue
            # Holdouts belong to the selected setup. Keep old evidence, but do not
            # count a superseded setup's holdouts toward the active coverage.
            stale = [row for row in self.trials if row['model'] == model and
                     row['holdout'] and row['candidate'] != winner]
            for row in stale:
                self.trials.remove(row)
                self.carried.pop(self.trial_key(row), None)
                self.progress[model]['done'] -= 1
                self.progress[model]['carried'] -= 1
            stale_keys = {key for key in self.reruns if key[0] == model and key[3] and key[1] != winner}
            if stale or stale_keys:
                self.reruns -= stale_keys
                self.reruns.update((model, winner, cell, True) for cell in CELLS)
                self.progress[model]['rerun'] = sum(key[0] == model for key in self.reruns)
                dump(self.root / 'trials.json', self.trials)
            self.notice('progress', 'Candidate selected on checks, then direct speed; opening holdouts once',
                        model=model, candidate=winner)
            held = []
            for cell in CELLS:
                row = self.safe_trial(model, winner, cell, setups[winner], route, completed, True)
                held.append(row)
            inconclusive = any(row['outcome'] != 'pass' for row in held)
            status = 'inconclusive' if inconclusive else 'frozen'
            self.frozen[model] = {'setup': setups[winner], 'candidate': winner,
                                  'status': status,
                                  'holdouts': [row['evidence'] for row in held],
                                  'review': 'provisional; no sponsor adjudication supplied'}
            dump(self.root / 'frozen.json', self.frozen)
            note = (status + '; selected setup kept; failed holdout; sponsor review pending'
                    if inconclusive else 'frozen; sponsor review pending')
            self.progress[model].update(running=False, setup=setups[winner], note=note)
            self.notice('progress', note, model=model, candidate=winner)
        self.retry_faults()

    def interrupted(self, reason):
        if self.current:
            attempt = self.current['attempt']
            state = self.runner.state()['attempts'][attempt]
            if state['state'] in ('queued', 'loading', 'ready', 'running', 'grading'):
                self.runner.outcome(attempt, 'test_fault', reason=reason, evidence=self.current['evidence'])
                state = self.runner.state()['attempts'][attempt]
            row = {k: v for k, v in self.current.items() if k != 'identity'}
            row.update(outcome=state.get('outcome', 'test_fault'), reason=reason)
            dump(Path(row['evidence']) / 'classification.json', row)
            if 'cell' in row and not any(r['attempt'] == attempt for r in self.trials):
                self.trials.append(row)
        dump(self.root / 'trials.json', self.trials)
        dump(self.root / 'stopped.json', {'reason': reason, 'current': self.current})

    def finalize(self, reason=None):
        state = self.runner.state()
        attempts = list(state['attempts'].values())
        report = ['# Step 4 tuning status', '',
                  'Status: ' + ('stopped before pilot — ' + reason if reason else 'tuning complete; pilot not launched'),
                  'All outcomes are provisional; sponsor adjudications have not been fabricated.',
                  'Evidence: `' + str(self.root) + '`', '', '## Frozen setups', '']
        for model in self.subjects:
            report.append('- `' + model + '`: ' + (json.dumps(self.frozen[model]['setup'], sort_keys=True)
                          if model in self.frozen and 'setup' in self.frozen[model] else 'not frozen; inconclusive'))
        report += ['', '## Attempts', '', '| Attempt | Provisional result | Evidence |', '|---|---|---|']
        for attempt in attempts:
            report.append('| ' + attempt['attempt_id'].replace('|', '\\|') + ' | ' +
                          attempt.get('outcome', 'unclassified') + ' | ' + attempt['cell_id'] + ' |')
        report += ['', 'No pilot or scored run was started. Raw evidence remains outside git.', '']
        text = '\n'.join(report)
        (self.root / 'step4-status.md').write_text(text)
        dump(self.root / 'final-summary.json', {'reason': reason, 'frozen': self.frozen,
                                               'attempts': len(attempts), 'pilot_started': False})
        return text


def git(*args):
    return subprocess.check_output(['git', *args], cwd=REPO, text=True).strip()


def commit_status(text):
    """Only the compact status is staged; never push or include unrelated edits."""
    target = 'results/step4-status.md'
    if git('branch', '--show-current') != 'main':
        raise TestFault('results commit requires main')
    dirty = git('status', '--porcelain', '--untracked-files=all')
    if any(line[3:] != target for line in dirty.splitlines()):
        raise TestFault('unrelated dirty worktree; refusing automated results commit')
    path = REPO / target
    if path.is_symlink():
        raise TestFault('status target is a symlink')
    path.parent.mkdir(exist_ok=True)
    path.write_text(text)
    git('add', '--', target)
    if git('diff', '--cached', '--name-only') != target:
        raise TestFault('staging scope is not exactly compact step4 status')
    git('commit', '-m', 'Record step 4 tuning status', '--only', '--', target)
    if git('show', 'HEAD:' + target) != text.strip():
        raise TestFault('committed status read-back failed')
    return git('rev-parse', 'HEAD')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path)
    parser.add_argument('--subject', choices=(*ELIGIBLE, 'qwen4:35b-a3b-nvfp4'),
                        help='tune only this admitted subject; manifest must match')
    parser.add_argument('--carry-from', type=Path, help='reuse completed trials from an identical manifest')
    parser.add_argument('--artifacts', type=Path)
    parser.add_argument('--validate-only', action='store_true', help='synthetic references/mutants only; no subjects')
    parser.add_argument('--commit-results', action='store_true')
    parser.add_argument('--probe-worker', type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.probe_worker:
        probe_worker(external(args.probe_worker))
        return
    if args.artifacts is None:
        parser.error('--artifacts is required (fresh directory under authorized artifact root)')
    root = external(args.artifacts)
    if root.exists() and (args.validate_only or any(p.name != 'manifest.json' for p in root.iterdir())):
        raise SystemExit('run artifact directory must be new or contain only its manifest')
    root.mkdir(parents=True, exist_ok=True)
    if args.validate_only:
        validate_corpus(root / 'checker-validation')
        print('Synthetic reference/mutant checks passed; no subjects launched. Evidence: ' + str(root))
        return
    # This lock remains held for the full detached orchestration lifetime.
    lock = (ARTIFACTS / 'step4.lock').open('a')
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise SystemExit('another tuning controller owns step4.lock')
    subjects = (args.subject,) if args.subject else ELIGIBLE
    tuning = Tuning(root, {}, subjects=subjects)
    reason = None
    try:
        if args.manifest is None:
            parser.error('discovered route manifest is required; no support guessed')
        if args.commit_results and (git('branch', '--show-current') != 'main' or git('status', '--porcelain')):
            raise TestFault('automatic result finalization requires clean main at entry')
        described = subprocess.check_output([str(REPO / 'bin/hermes-runtime'), 'comparison.runtime', '--describe-options'], cwd=REPO, text=True)
        options = json.loads(described)
        dump(root / 'runtime-options.json', options)
        tuning = Tuning(root, checked_manifest(args.manifest, options, subjects), subjects=subjects)
        dump(root / 'manifest.json', tuning.manifest)
        if args.carry_from:
            tuning.carry(args.carry_from)
        from comparison.workboard import ArtifactBoardChannel
        tuning.notifier = Notifier(tuning.journal, ArtifactBoardChannel(
            ARTIFACTS / 'board', 'http://192.168.50.100:18080/'))
        tuning.run()
    except BaseException as exc:
        reason = type(exc).__name__ + ': ' + str(exc)
        tuning.interrupted(reason)
    finally:
        # Final board confirmation precedes the compact result, never sponsor-final.
        if tuning.notifier:
            try:
                tuning.notice('progress', 'Step 4 stopped' if reason else 'Step 4 completed provisionally',
                              pilot_started=False, evidence=str(root))
            except Exception as exc:
                reason = (reason + '; ' if reason else '') + 'final notice: ' + str(exc)
        try:
            tuning.site(reason=reason, complete=not reason)
        except Exception as exc:
            reason = (reason + '; ' if reason else '') + 'site: ' + str(exc)
        text = tuning.finalize(reason)
        if args.commit_results:
            try:
                commit = commit_status(text)
                dump(root / 'results-commit.json', {'commit': commit, 'path': 'results/step4-status.md'})
            except Exception as exc:
                reason = (reason + '; ' if reason else '') + 'finalization: ' + str(exc)
                dump(root / 'commit-error.json', {'error': str(exc)})
                tuning.finalize(reason)
        lock.close()
    print('Step 4 ' + ('stopped: ' + reason if reason else 'complete') + '. Evidence: ' + str(root))
    if reason:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
