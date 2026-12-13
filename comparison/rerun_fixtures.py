"""Run only the ten sponsor-authorized fixture-fault cells on the frozen route."""
import argparse
from collections import Counter
import fcntl
import hashlib
import json
from pathlib import Path
import subprocess

from comparison.isolation import TestFault
from comparison.pilot import Pilot, prepare
from comparison.runner import Journal, Runner, grading_reason
from comparison.tuning import ARTIFACTS, REPO, dump, fingerprint

RUN = 'scored-20261202T1858'
QWEN = 'mlx-community/Qwen3.8-27B-4bit'
GEMMA = 'mlx-community/gemma-4-31b-it-4bit'
TARGETS = {(QWEN, 10, 1)} | {
    (GEMMA, level, rep) for level, rep in
    ((6, 1), (6, 2), (6, 3), (8, 1), (8, 2), (9, 3), (10, 1), (10, 2), (10, 3))}
REPORT = REPO / 'results/rerun-fixtures-20261207.md'


def load(path):
    return json.loads(path.read_text())


def select(source, setups):
    manifest = load(source / 'manifest.json')
    if manifest['setups_sha256'] != fingerprint(setups):
        raise TestFault('frozen scored setups changed')
    selected = []
    faults = set()
    for index, cell in enumerate(manifest['cells']):
        old = load(source / f'trial-{index:04}/classification.json')
        key = (cell['model'], cell['level'], cell['replicate'])
        if old['status'] == 'test_fault_rerun':
            faults.add(key)
        if cell['family'] == 'C' and key in TARGETS:
            if (old['status'] != 'test_fault_rerun' or cell['route'] != 'adlerbot'
                    or cell['setup_hash'] != fingerprint(setups[cell['model']]['setup'])):
                raise TestFault('unauthorized outcome, route or setup: ' + cell['cell_id'])
            selected.append((index, cell, old))
    if faults != TARGETS or len(selected) != 10:
        raise TestFault('rerun selection differs from sponsor ruling')
    return selected


class NoFaultRetries(Runner):
    def retry_faults(self, execute):
        # New faults are evidence for review, not authorization to fix or rerun.
        return None


class FixtureRerun(Pilot):
    def __init__(self, root, source):
        self.source = source
        setups = load(source / 'setups.json')
        self.selected = select(source, setups)
        super().__init__(root, setups, scored=True)
        self.label = 'Fixture rerun'
        self.runner = NoFaultRetries(self.journal)

    def initialize(self):
        if any(self.root.iterdir()):
            raise TestFault('rerun directory must be empty; no automatic restart')
        dump(self.root / 'setups.json', self.setups)
        cells = [cell for _, cell, _ in self.selected]
        self.runner.enqueue(cells)
        for index, (_, cell, old) in enumerate(self.selected):
            root = self.root / f'trial-{index:04}'
            prepare(root, cell, self.setups[cell['model']]['setup'])
            dump(root / 'previous-classification.json', old)
        dump(self.root / 'manifest.json', dict(smoke=False, scored=True, cells=cells,
             setups_sha256=fingerprint(self.setups), source=str(self.source)))

    def publish(self, status='running'):
        # Do not replace the scored page with a partial ten-cell run.
        self.journal.append('fixture_rerun_status', status=status, source=str(self.source))
        from comparison.page import main as render
        render()


def tree_hashes(source, excluded):
    result = {}
    for path in source.rglob('*'):
        relative = path.relative_to(source)
        if relative.parts[0] in excluded or relative.name in ('summary.json', 'journal.jsonl'):
            continue
        if path.is_file() and not path.is_symlink():
            result[str(relative)] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result


def merge(source, root, selected):
    summary = load(source / 'summary.json')
    before = {row['cell_id']: row for row in summary['cells']}
    rows = dict(before)
    journal = Journal(source / 'journal.jsonl')
    lines = ['Fixture reruns on the real route; frozen scored setups and seeds.', '',
             'cell | old outcome | new outcome | reason | evidence']
    for index, (original_index, cell, old) in enumerate(selected):
        evidence = root / f'trial-{index:04}'
        graded = load(evidence / 'classification.json')
        if graded['status'] not in ('pass', 'model_failure', 'test_fault'):
            raise TestFault('invalid rerun classification')
        target = source / f'trial-{original_index:04}/classification.json'
        if load(target) != old:
            raise TestFault('scored classification changed during rerun')
        new = dict(graded, fixture_previous_classification=old,
                   fixture_rerun_evidence=str(evidence))
        dump(target, new)
        assert load(target) == new
        rows[cell['cell_id']] = dict(cell, **new)
        attempt = cell['cell_id'] + ':fixture-rerun-20261207'
        journal.append('retry', cell_id=cell['cell_id'], attempt_id=attempt,
                       authorization='results/sponsor-ruling-fixture-regrade-20261207.md')
        journal.append('provisional', attempt_id=attempt, outcome=graded['status'],
                       evidence=str(evidence), grading=graded)
        lines.append(' | '.join((cell['cell_id'], old['status'], graded['status'],
                                grading_reason(graded).replace('\n', ' '),
                                str(evidence))))
    changed = {cell['cell_id'] for _, cell, _ in selected}
    assert all(rows[key] == value for key, value in before.items() if key not in changed)
    summary.update(cells=[rows[row['cell_id']] for row in summary['cells']],
                   outcomes=dict(Counter(row['status'] for row in rows.values())))
    dump(source / 'summary.json', summary)
    assert load(source / 'summary.json') == summary
    from comparison.page import main as render
    render()
    return lines, summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--artifacts', type=Path, required=True)
    args = parser.parse_args()
    root = args.artifacts.resolve()
    source = ARTIFACTS / RUN
    root.mkdir(parents=True, exist_ok=True)
    with (ARTIFACTS / 'runner.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        rerun = FixtureRerun(root, source)
        excluded = {f'trial-{index:04}' for index, _, _ in rerun.selected}
        untouched = tree_hashes(source, excluded)
        rerun.initialize()
        rerun.execute()
        lines, summary = merge(source, root, rerun.selected)
        assert tree_hashes(source, excluded) == untouched, 'unselected evidence changed'
        dump(root / 'scored-summary.json', summary)
        lines += ['', 'Unselected classifications and evidence: unchanged (SHA-256 verified).',
                  'Pass condition: ' + ('met' if all(
                      load(root / f'trial-{i:04}/classification.json')['status'] in ('pass', 'model_failure')
                      for i in range(len(rerun.selected))) else 'NOT MET; test faults retained above.')]
        REPORT.write_text('\n'.join(lines) + '\n')
        assert REPORT.read_text() == '\n'.join(lines) + '\n'
        subprocess.run(['git', 'add', str(REPORT.relative_to(REPO))], cwd=REPO, check=True)
        subprocess.run(['git', 'commit', '--only', '-m', 'Record ten fixture-fault real-route reruns',
                        '--', str(REPORT.relative_to(REPO))], cwd=REPO, check=True)


if __name__ == '__main__':
    main()
