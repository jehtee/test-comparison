"""Publish retained evidence only; never invoke a subject or an inference host.

Capture: python -m comparison.publish_round --capture
Reproduce summary: python -m comparison.publish_round
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import statistics

from . import page
from .results import _pairs

ROUND = 'scored-20261202T1858'
QWEN = 'qwen4:35b-a3b-nvfp4'
RESULTS = page.REPO / 'results'
DATA = RESULTS / f'round-data-{ROUND}.json'
SUMMARY = RESULTS / f'round-summary-{ROUND}.md'
SHIM_DATA = RESULTS / 'round-data-shim-reruns-20261216.json'
SHIM_SUMMARY = RESULTS / 'round-summary-shim-reruns-20261216.md'
SHIM_RUNS = ('scored-qwen4-shim-20261208', 'scored-inkling-shim-20261215',
             'scored-flash-shim-20261216')


def capture_shims(names):
    """Read verdicts from classifications, not journals or sponsor totals."""
    retained, setups, sources = [], {}, {}
    for name in names:
        root = page.ARTIFACTS / name / 'run'
        manifest = page._load(root / 'manifest.json')
        assert manifest['round'] == ROUND and manifest['scored']
        clocks = {c['cell_id']: c for c in page.run_cells(str(root))}
        frozen = page._load(root / 'setups.json')
        for index, cell in enumerate(manifest['cells']):
            trial = root / f'trial-{index:04}'
            path = trial / 'classification.json'
            check = page._load(path)
            assert check['status'] in ('pass', 'model_failure'), str(path)
            retained.append(dict(run=name, trial=trial.name, cell=cell,
                                 status=check['status'], seconds=clocks[cell['cell_id']]['seconds'],
                                 classification_sha256=digest(path)))
            setups[cell['model']] = frozen[cell['model']]
            sources[str(path)] = digest(path)
        for path in (root / 'manifest.json', root / 'setups.json', root / 'journal.jsonl'):
            sources[str(path)] = digest(path)
    for model in setups:
        cells = [r['cell'] for r in retained if r['cell']['model'] == model]
        assert len(cells) == 96
        assert {(c['family'], c['level'], c['replicate']) for c in cells} == {
            (f, level, rep) for f in ('P', 'C') for level in range(1, 17) for rep in range(1, 4)}
    payload = dict(cells=retained, setups=setups, source_sha256=sources)
    SHIM_DATA.write_text(json.dumps(payload, indent=2, sort_keys=True) + '\n')
    return shim_data(payload)


def shim_data(payload=None):
    data = json.loads(DATA.read_text())
    payload = json.loads(SHIM_DATA.read_text()) if payload is None else payload
    replaced = set(payload['setups'])
    data['archived'] = [r for r in data['cells'] if r['cell']['model'] in replaced]
    data['old_setups'] = {m: data['setups'][m] for m in replaced}
    data['old_speeds'] = {m: data['speeds'][m] for m in replaced}
    data['cells'] = [r for r in data['cells'] if r['cell']['model'] not in replaced] + payload['cells']
    data['shim_runs'] = {r['cell']['model']: r['run'] for r in payload['cells']}
    data['setups'].update(payload['setups'])
    data['speeds'].update({m: s['tokens_per_second'] for m, s in payload['setups'].items()})
    return data


def shim_groups(stats, eligible):
    """Split only where every cross-boundary gap clears both spreads.

    Overlapping score bands stay together; pairwise speed tie-breaks must not
    create cycles or promote a model across a statistically supported boundary.
    """
    ordered = sorted(eligible, key=lambda m: stats[m]['median'], reverse=True)
    groups, start = [], 0
    for end in range(1, len(ordered)):
        if all(abs(stats[a]['median'] - stats[b]['median']) >
               max(stats[a]['spread'], stats[b]['spread'])
               for a in ordered[:end] for b in ordered[end:]):
            groups.append(ordered[start:end])
            start = end
    if ordered:
        groups.append(ordered[start:])
    return [sorted(group, key=lambda m: -(stats[m]['decode_tps'] or 0)) for group in groups]


def shim_rows(data, kind):
    stats = statistics_for(data)[kind]
    old = dict(data, cells=data['archived'])
    old_stats = statistics_for(old)[kind]
    eligible = [m for _, m in data['subjects'] if m in stats]
    groups = shim_groups(stats, eligible)
    tiers = []
    for group in groups:
        for model in group:
            if tiers and model != group[0] and stats[model]['decode_tps'] == stats[tiers[-1][0]]['decode_tps']:
                tiers[-1].append(model)
            else:
                tiers.append([model])
    cycles = []
    ranks = {m: 1 + sum(len(t) for t in tiers[:i])
             for i, tier in enumerate(tiers) for m in tier}
    rows = []
    for short, model in data['subjects'] + data['controls']:
        variants = [(stats.get(model), False)]
        if model in old_stats:
            variants.append((old_stats[model], True))
        for s, archived in variants:
            label = short + (' (thinking not engaged)' if archived else
                             ' (shim)' if model in data['shim_runs'] else '')
            rank = ('not ranked' if archived else str(ranks.get(model, 'unresolved cycle' if
                    model in eligible else 'unranked control' if (short, model) in data['controls'] else 'out at gate')))
            if not s:
                rows.append([label, rank] + ['—'] * 5)
                continue
            records = data['archived'] if archived else data['cells']
            letter = 'P' if kind == 'planning' else 'C'
            times = [r['seconds'] for r in records if r['cell']['model'] == model
                     and r['cell']['family'] == letter and r['seconds'] is not None]
            setup = (data['old_setups'] if archived else data['setups']).get(model, {})
            route = setup.get('route', {})
            frozen = setup.get('setup', setup)
            think = frozen.get('thinking', {}).get('request_overrides', {})
            config = (f'shim={route["shim"]}; think={json.dumps(think.get("extra_body", {}).get("think"))}; '
                      f'num_ctx={route["num_ctx"]}' if route.get('shim') else json.dumps(setup, sort_keys=True)
                      if setup else 'default, untuned (control)')
            speed = (data['old_speeds'] if archived else data['speeds']).get(model)
            rows.append([label, rank, ', '.join(map(str, s['totals'])), str(s['spread']),
                         f'{speed:.3f}' if speed else 'not measured',
                         f'{statistics.median(times):.3f} s' if times else '—', config])
    return rows, cycles, tiers


def shim_summary_text(data):
    names = {m: s for s, m in data['subjects']}
    out = ['# Shim reruns alongside ' + ROUND, '',
           'Generated by `comparison/publish_round.py` from `classification.json` verdicts retained in',
           f'`{SHIM_DATA.name}`, alongside unchanged `{DATA.name}`. No inference or regrading.', '',
           'Scores are passed levels out of 16, in replicate order 1, 2, 3. Spread = max minus min.',
           'Criterion 7: an absolute median gap counts only when strictly larger than both spreads;',
           'otherwise independently measured decode tokens/s alone decides order (equal speeds tie).',
           'A group boundary is accepted only if every cross-boundary median gap clears both spreads.',
           'Overlapping bands stay in one group; inside each group order is by tokens/s only. Controls are never ranked.',
           'Median time per level covers all completed cells, including model failures.',
           'Shim rows replace the thinking-not-engaged rows, which are retained but not ranked.', '',
           '## Classification totals', '', '| Model / run | Pass | Model failure | Test fault |',
           '| --- | --- | --- | --- |']
    for model, run in data['shim_runs'].items():
        counts = Counter(r['status'] for r in data['cells'] if r['cell']['model'] == model)
        out.append(f'| {names[model]} / {run} | {counts["pass"]} | {counts["model_failure"]} | {counts["test_fault"]} |')
    for kind, label in page.FAMILIES:
        rows, cycles, tiers = shim_rows(data, kind)
        out += ['', '## ' + label, '',
                '| Model | Rank | Levels passed per run (/16) | Spread | tok/s | Median time per level | Setup |',
                '| --- | --- | --- | --- | --- | --- | --- |']
        out += ['| ' + ' | '.join(row) + ' |' for row in rows]
        stats = statistics_for(data)[kind]
        groups = shim_groups(stats, [m for _, m in data['subjects'] if m in stats])
        out += ['', 'Groups (best first; speed order within each): ' + ' > '.join(
            '[' + ', '.join(names[m] for m in group) + ']' for group in groups) + '.']
        out += ['', 'Spread/speed order: ' + ('unresolved cycle' if cycles else ' > '.join(
            ' = '.join(names[m] for m in tier) for tier in tiers)) + '.']
    return '\n'.join(out) + '\n'


def shim_html(data):
    out = ['<section id=shim-reruns><h2>Shim reruns alongside ' + ROUND + '</h2>',
           '<p>Shim scores replace the old scores. Old rows: thinking not engaged, not ranked. '
           'Levels passed out of 16; criterion 7 uses median gaps strictly larger than both spreads, '
           'otherwise order is by independently measured tokens/s only. Controls are unranked.</p>']
    names = {m: s for s, m in data['subjects']}
    for kind, label in page.FAMILIES:
        rows, cycles, tiers = shim_rows(data, kind)
        out += [f'<h3>{label}</h3><table><tr>' + ''.join(f'<th>{h}</th>' for h in
                ('Model', 'Rank', 'Levels passed per run (/16)', 'Spread', 'Tokens/s', 'Median time per level', 'Setup')) + '</tr>']
        out += ['<tr>' + ''.join(f'<td>{page._e(v)}</td>' for v in row) + '</tr>' for row in rows]
        order = 'unresolved cycle' if cycles else ' > '.join(' = '.join(names[m] for m in t) for t in tiers)
        stats = statistics_for(data)[kind]
        groups = shim_groups(stats, [m for _, m in data['subjects'] if m in stats])
        grouped = ' > '.join('[' + ', '.join(names[m] for m in g) + ']' for g in groups)
        out += ['</table><p>Groups (speed order within each): ' + page._e(grouped) +
                '.</p><p>Spread/speed order: ' + page._e(order) + '.</p>']
    return '\n'.join(out + ['</section>'])


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def capture():
    rounds = page.round_runs(page.discover_runs())
    local = next(r for r in rounds if r['kind'] == 'scored'
                 and {c.get('round') for c in r['cells']} == {ROUND})
    controls = [r for r in rounds if r['kind'] == 'controls'][-1]
    cells = local['cells'] + controls['cells']
    assert all(c['status'] in ('pass', 'model_failure') for c in cells)
    setups, retained, sources, manifests = {}, [], {}, {}
    for c in cells:
        source = c['source']
        if source not in manifests:
            setups.update(page._load(source / 'setups.json'))
            manifests[source] = {m['cell_id']: i for i, m in enumerate(
                page._load(source / 'manifest.json')['cells'])}
        index = manifests[source][c['cell_id']]
        trial = source / f'trial-{index:04}'
        classification = page._load(trial / 'classification.json')
        check = {k: classification[k] for k in (
            'status', 'reason', 'failed_tests', 'violations', 'passed_clauses',
            'clause_results', 'submission_exists', 'expected_sha256') if k in classification}
        record = dict(run=source.name, trial=trial.name,
                      cell={k: v for k, v in c.items() if k not in
                            ('source', 'status', 'reason', 'seconds', 'started', 'finished')},
                      old=check, new=check, status=c['status'], reason=c['reason'],
                      seconds=c['seconds'], started=c.get('started'), finished=c.get('finished'),
                      classification_sha256=digest(trial / 'classification.json'))
        retained.append(record)
        for path in (source / 'manifest.json', source / 'journal.jsonl',
                     source / 'setups.json', trial / 'classification.json'):
            if str(path) not in sources and path.exists():
                sources[str(path)] = digest(path)
    qwen = [c for c in retained if c['cell']['model'] == QWEN]
    assert len(qwen) == 96 and Counter(c['status'] for c in qwen) == {
        'pass': 70, 'model_failure': 26}
    speeds, verdicts = page.gate_cells(page._load(page.ARTIFACTS / 'site-state.json'))
    data = dict(round=ROUND, scorer='comparison.page.replicate_scores (existing grid scorer)',
                subjects=page.subjects(), controls=page.CONTROLS, cells=retained,
                setups=setups, speeds=speeds, verdicts=verdicts, source_sha256=sources)
    DATA.write_text(json.dumps(data, indent=2, sort_keys=True) + '\n')
    # Same cells / cell / old / new graded-record form as the fixture-regrade results.
    (RESULTS / 'scored-qwen4-20261207.json').write_text(json.dumps(
        dict(no_model_calls=True, round=ROUND, cells=qwen), indent=2, sort_keys=True) + '\n')
    html = page.render()
    (RESULTS / f'round-results-{ROUND}.html').write_text(html)
    page.main()
    return data


def statistics_for(data):
    cells = [dict(r['cell'], status=r['status'], seconds=r['seconds']) for r in data['cells']]
    records = page.pilot_records(cells, regrade=False)
    stats = {}
    for kind, _ in page.FAMILIES:
        stats[kind] = {}
        for _, model in data['subjects'] + data['controls']:
            scores = page.replicate_scores(records.get(model, {}).get(kind, []))
            if not scores:
                continue
            assert len(scores) == 3
            stats[kind][model] = dict(totals=scores, mean=statistics.mean(scores),
                median=statistics.median(scores), range=[min(scores), max(scores)],
                spread=max(scores) - min(scores), decode_tps=data['speeds'].get(model))
    return stats


def summary_text(data):
    stats = statistics_for(data)
    names = dict((model, short) for short, model in data['subjects'] + data['controls'])
    orders = {}
    out = [f'# Final round summary: {data["round"]}', '',
           'Generated by `comparison/publish_round.py` (`python -m comparison.publish_round`)',
           f'from `results/{DATA.name}`. No inference or regrading.', '',
           f'Scorer: `{data["scorer"]}`. Score is passed levels, not a contiguous prefix.',
           'Order and ranks use the existing comparison.results._pairs spread/speed tiers.',
           'A score gap counts only when it clears both spreads; otherwise measured speed decides.',
           'Equal-speed ties share a rank. A comparison cycle means no total ranking.',
           'Criterion 7 uses the existing comparison.results._pairs rule: absolute median gap',
           'must be strictly larger than each spread (max minus min). Means are descriptive, not a new scorer.', '']
    for kind, label in page.FAMILIES:
        eligible = [model for _, model in data['subjects'] if model in stats[kind]]
        pairs, cycles, tiers = _pairs(stats[kind], eligible)
        order = [model for tier in tiers for model in tier]
        orders[kind] = tiers if not cycles else None
        ranks, position = {}, 1
        for tier in tiers:
            for model in tier:
                ranks[model] = position
            position += len(tier)
        out += [f'## {label}', '',
                '| Model | Rank | Replicate scores | Mean | Min | Max | Spread |',
                '| --- | --- | --- | --- | --- | --- | --- |']
        for _, model in data['subjects'] + data['controls']:
            s = stats[kind].get(model)
            rank = ranks.get(model, 'unresolved cycle' if model in eligible else
                             'unranked control' if model in {m for _, m in data['controls']}
                             else 'out at gate')
            if s:
                out.append(f'| {names[model]} | {rank} | {", ".join(map(str, s["totals"]))} | '
                           f'{s["mean"]:.3f} | {s["range"][0]} | {s["range"][1]} | {s["spread"]} |')
            else:
                out.append(f'| {names[model]} | {rank} | — | — | — | — | — |')
        out += ['', '| Adjacent pair in ranking | Median gap | Left spread | Right spread | Gap larger than both (criterion 7)? |',
                '| --- | --- | --- | --- | --- |']
        for left, right in zip(order, order[1:]):
            pair = next(p for p in pairs if {p['left'], p['right']} == {left, right})
            out.append(f'| {names[left]} → {names[right]} | {abs(pair["gap"]):g} | '
                       f'{stats[kind][left]["spread"]} | {stats[kind][right]["spread"]} | '
                       f'{"yes" if pair["counted"] else "no"} |')
        if cycles:
            out += ['', 'The existing spread/speed pairwise comparison is cyclic; it does not establish a total ranking.']
        elif tiers:
            out += ['', 'Existing spread/speed comparison tiers (best first): ' + ' > '.join(
                ' = '.join(names[m] for m in tier) for tier in tiers) + '.']
        out += ['']
    agree = orders['planning'] == orders['coding'] if all(orders.values()) else None
    out += ['## Agreement', '', f'Planning and coding orders agree: {"unresolved" if agree is None else "yes" if agree else "no"}.']
    for kind, label in page.FAMILIES:
        tiers = orders[kind]
        out.append(f'{label}: ' + (' > '.join(' = '.join(names[m] for m in tier)
                   for tier in tiers) if tiers else 'unresolved cycle') + '.')
    out += ['', 'Gate-excluded subjects have no scored cells; no scores are imputed. Controls are never ranked.']
    return '\n'.join(out) + '\n'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--capture', action='store_true')
    parser.add_argument('--shim-runs', nargs='+', metavar='RUN',
                        help='Capture classified shim reruns alongside the original round')
    parser.add_argument('--shim-reruns', action='store_true', help='Reproduce retained shim publication')
    args = parser.parse_args()
    if args.shim_runs or args.shim_reruns:
        data = capture_shims(args.shim_runs) if args.shim_runs else shim_data()
        SHIM_SUMMARY.write_text(shim_summary_text(data))
        html = page.render()
        (RESULTS / f'round-results-{ROUND}.html').write_text(html)
        page.main()
        print(f'Published shim summary: {SHIM_SUMMARY}')
        return
    data = capture() if args.capture else json.loads(DATA.read_text())
    SUMMARY.write_text(summary_text(data))
    print(f'Published {len(data["cells"])} retained cells; summary: {SUMMARY}')


if __name__ == '__main__':
    main()
