"""Offline fixture repair and auditable regrade of retained coding submissions."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re

from comparison import coding
from comparison.runtime import dump


RUNS = ('scored-20261202T1858', 'controls-full-20261207T1328')
FIELDS = ('status', 'reason', 'failed_tests', 'passed_clauses', 'clause_results')


def compact(grade):
    return {key: grade[key] for key in FIELDS if key in grade}


def expiry_fault(grade, source):
    """Identify the actual old reserve arity error, not just a failing test ID."""
    evidence = []
    try:
        outcomes = json.loads(grade.get('stdout', '{}')).get('outcomes', {})
    except (ValueError, TypeError):
        return evidence
    for test, trace in outcomes.items():
        for index, entry in enumerate(trace):
            message = entry.get('message', '')
            if (entry.get('error') == 'TypeError' and 'reserve' in message
                    and re.search(r'positional argument|multiple values.*expected', message)):
                evidence.append(dict(source=str(source), test=test, index=index, message=message))
    return evidence


def repair_bundle(bundle):
    manifest = json.loads((bundle / 'manifest.json').read_text())
    original = (bundle / 'oracle.json').read_bytes()
    fixtures = coding.scenarios(manifest['level'], manifest['seed'])
    # The immutable oracle must remain byte-identical, including error messages.
    assert coding.encoded(coding.expected_outcomes(manifest['level'], fixtures)) == original, bundle
    (bundle / 'fixtures.json').write_bytes(coding.encoded(fixtures))
    (bundle / 'worker.py').write_text(coding.WORKER)
    manifest['checker_sha256'] = coding.digest(Path(coding.__file__).read_bytes())
    for name in ('fixtures.json', 'worker.py'):
        manifest['trusted_hashes'][name] = coding.digest((bundle / name).read_bytes())
    dump(bundle / 'manifest.json', manifest)
    return coding.digest(original)


def regrade(base, output, report):
    records, rows, reruns = [], [], []
    for run in RUNS:
        root = base / run
        cells = json.loads((root / 'manifest.json').read_text())['cells']
        updated = []
        for index, cell in enumerate(cells):
            trial = root / f'trial-{index:04}'
            target = trial / 'classification.json'
            current = json.loads(target.read_text())
            old = current.get('fixture_previous_classification', current)
            if cell['family'] != 'C':
                updated.append(dict(cell, **current))
                rows.append((run, cell, old['status'], old['status']))
                continue
            oracle_hash = repair_bundle(trial / 'bundle')
            candidates = sorted(
                [p for parent in ('workspaces', 'collected')
                 for p in (trial / parent).rglob('ledger.py')
                 if p.is_file() and not p.is_symlink()],
                key=lambda p: (p.stat().st_mtime_ns, str(p)))
            checks, seen = [], set()
            for path in candidates:
                sha = coding.digest(path.read_bytes())
                if sha in seen:
                    continue
                seen.add(sha)
                grade = coding.grade(path, cell['level'], trial / 'bundle')
                status = grade.pop('class')
                grade['status'] = status
                assert status != 'test_fault', (trial, grade)
                checks.append(dict(source=str(path), mtime_ns=path.stat().st_mtime_ns,
                                   sha256=sha, grade=compact(grade)))
            assert checks, f'No retained submission: {trial}'
            passing = next((check for check in checks if check['grade']['status'] == 'pass'), None)
            evidence = []
            if old['status'] != 'pass' and not passing:
                for name in ('classification.json', 'classification.orig.json', 'grading-summary.json'):
                    path = trial / name
                    if path.exists():
                        evidence.extend(expiry_fault(json.loads(path.read_text()), path))
                path = trial / 'events.jsonl'
                if path.exists():
                    with path.open() as stream:
                        for number, line in enumerate(stream, 1):
                            if 'TypeError' not in line or 'reserve' not in line:
                                continue
                            event = json.loads(line)
                            if event.get('kind') == 'submission_check':
                                evidence.extend(expiry_fault(event.get('grading', {}), f'{path}:{number}'))
            new = dict(old)
            if old['status'] != 'pass' and passing:
                new.update(passing['grade'])
                new.pop('reason', None)
            elif old['status'] != 'pass' and evidence:
                new.update(status='test_fault_rerun', reason='expiry_slot_TypeError_in_old_feedback')
            record = dict(run=run, trial=trial.name, cell=cell,
                          old=compact(old), new=compact(new), checks=checks,
                          earliest_passing_submission=passing,
                          expiry_slot_evidence=evidence, oracle_sha256=oracle_hash)
            records.append(record)
            rows.append((run, cell, old['status'], new['status']))
            if new['status'] == 'test_fault_rerun':
                reruns.append(dict(run=run, model=cell['model'], cell=cell['cell_id']))
            new['fixture_previous_classification'] = old
            new['fixture_regrade'] = dict(output=str(output), checks=checks, oracle_sha256=oracle_hash)
            dump(target, new)
            # Read back the exact external target after the write.
            assert json.loads(target.read_text()) == new
            updated.append(dict(cell, **new))
        path = root / 'summary.json'
        summary = json.loads(path.read_text())
        summary.update(cells=updated, outcomes=dict(Counter(c['status'] for c in updated)))
        dump(path, summary)
        assert json.loads(path.read_text()) == summary
    table = []
    for run, model, family in sorted({(r, c['model'], c['family']) for r, c, _, _ in rows}):
        for low, high in ((1, 3), (4, 10), (11, 16)):
            selected = [(old, new) for r, c, old, new in rows
                        if (r, c['model'], c['family']) == (run, model, family)
                        and low <= c['level'] <= high]
            table.append(dict(run=run, model=model, family=family, band=f'{family}{low}–{high}',
                              cells=len(selected), old_pass=sum(o == 'pass' for o, _ in selected),
                              new_pass=sum(n == 'pass' for _, n in selected),
                              rerun=sum(n == 'test_fault_rerun' for _, n in selected)))
    expected = sum(c['family'] == 'C' for run in RUNS
                   for c in json.loads((base / run / 'manifest.json').read_text())['cells'])
    assert len(records) == expected
    payload = dict(no_model_calls=True, coding_cells=len(records), cells=records,
                   table=table, reruns=reruns)
    dump(output, payload)
    assert json.loads(output.read_text()) == payload
    lines = ['Offline fixture regrade (no model calls).',
             'Optional API arguments are keywords; portable event args retain their contract format.',
             'C4–C5 invalid expected boundary uses an equivalent invalid-resource event; oracle bytes unchanged.',
             f'Every coding cell graded: {len(records)}; retained submissions ordered by filesystem mtime, deduplicated by SHA-256.',
             'Old passes and all planning classifications stand; old/new classifications are retained in JSON and on disk.',
             '', 'run | model | band | cells | old pass | new pass | rerun']
    lines += [' | '.join(str(row[key]) for key in ('run', 'model', 'band', 'cells', 'old_pass', 'new_pass', 'rerun'))
              for row in table]
    lines += ['', 'Rerun list (run | model | cell):']
    lines += [' | '.join(item[key] for key in ('run', 'model', 'cell')) for item in reruns]
    report.write_text('\n'.join(lines) + '\n')
    print(json.dumps(dict(coding_cells=len(records), old_pass=sum(r['old']['status'] == 'pass' for r in records),
                          new_pass=sum(r['new']['status'] == 'pass' for r in records), reruns=len(reruns))))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('base', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('report', type=Path)
    args = parser.parse_args()
    regrade(args.base.resolve(), args.output.resolve(), args.report.resolve())
