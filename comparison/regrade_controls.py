"""Offline collection repair; never launches a model or changes the checker."""
import argparse
import hashlib
import json
from pathlib import Path

from comparison.controls import collect_submission, failure_reason
from comparison.runner import grade_submission
from comparison.runtime import dump


def regrade(root, output):
    cells = json.loads((root / 'manifest.json').read_text())['cells']
    records, repaired = [], []
    for index, cell in enumerate(cells):
        trial = root / f'trial-{index:04}'
        path = trial / 'classification.json'
        old = json.loads(path.read_text())
        graded = dict(old)
        if (cell['model'] == 'claude-sonnet-5-5' and cell['family'] == 'C'
                and old.get('reason') == 'missing_or_unsafe_submission'):
            config = json.loads((trial / 'config.json').read_text())
            collect_submission(trial, config)
            submission = trial / 'collected/ledger.py'
            new = failure_reason(grade_submission(trial, config, submission))
            graded.update(new, previous_classification=old,
                          regrade_source=str(submission),
                          submission_sha256=hashlib.sha256(submission.read_bytes()).hexdigest())
            # Clear the old missing-submission reason when the new grade passes.
            if new['status'] == 'pass':
                graded.pop('reason', None)
            repaired.append(dict(trial=trial.name, cell=cell, old=old, new=new,
                                 submission_sha256=graded['submission_sha256']))
        elif 'previous_classification' in old:
            repaired.append(dict(trial=trial.name, cell=cell,
                                 old=old['previous_classification'], new=old,
                                 submission_sha256=old['submission_sha256']))
        failure_reason(graded)
        if graded != old:
            dump(path, graded)
        grading = trial / 'grading-summary.json'
        if grading.exists():
            failure_reason_record = json.loads(grading.read_text())
            if any(r['trial'] == trial.name for r in repaired):
                failure_reason_record = graded
            failure_reason(failure_reason_record)
            dump(grading, failure_reason_record)
        records.append(dict(cell, **graded))
    counts = {s: sum(r['status'] == s for r in records)
              for s in ('pass', 'model_failure', 'test_fault')}
    summary_path = root / 'summary.json'
    summary = json.loads(summary_path.read_text())
    summary.update(cells=records, outcomes=counts, acceptance_met=False,
                   next='sponsor review: C4–C10 grades remain disputed; no model reruns')
    dump(summary_path, summary)
    # Full stdout and original classifications stay in each trial; keep the
    # committed comparison focused on checks and immutable source identities.
    fields = ('status', 'reason', 'failed_tests', 'clause_results', 'passed_clauses',
              'expected_sha256', 'submission_exists')
    for record in repaired:
        for version in ('old', 'new'):
            record[version] = {k: v for k, v in record[version].items() if k in fields}
    dump(output, dict(run=str(root), no_model_calls=True, regraded=repaired,
                      failures=[dict(trial=f'trial-{i:04}', cell_id=r['cell_id'],
                                     status=r['status'], reason=r['reason'],
                                     failed_tests=r.get('failed_tests', []))
                                for i, r in enumerate(records) if r['status'] != 'pass'],
                      outcomes=counts))
    print(json.dumps(dict(regraded=len(repaired),
                         new_grades={s: sum(r['new']['status'] == s for r in repaired)
                                     for s in counts}, outcomes=counts)))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    regrade(args.root.resolve(), args.output.resolve())
