"""Local, model-selected owner-step-3 smoke; never starts a pilot or scored round."""
import argparse
import json
import os
from pathlib import Path
import signal
import sys

from comparison import pilot
from comparison.qwen4_retune import ShimTuning
from comparison.qwen4_shim import MODEL
from comparison.tuning import ARTIFACTS, dump

ROOT = ARTIFACTS / 'smoke-qwen4-shim-20261208'


class SmokeShim(ShimTuning):
    model = MODEL

    def __init__(self, root):
        self.root = root
        root.mkdir()


def rows(path):
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def thinking_pilot(original, log, evidence_root, thinking, think='xhigh', num_ctx=65536):
    """Share per-attempt thinking evidence between the smoke and pilot."""
    class SmokePilot(original):
        def launch(self, command, root, *args, **kwargs):
            offset = len(rows(log))
            try:
                return super().launch(command, root, *args, **kwargs)
            finally:
                requests = rows(log)[offset:]
                record = dict(trial=str(root), thinking_chars=sum(
                    row['thinking_chars'] for row in requests), requests=len(requests),
                    request_ids=[row['id'] for row in requests],
                    valid=bool(requests) and all(
                        row.get('think') == think and row.get('num_ctx') == num_ctx
                        for row in requests))
                record['zero_thinking'] = record['thinking_chars'] == 0
                thinking.append(record)
                dump(Path(root) / 'shim-thinking.json', record)
                dump(evidence_root / 'thinking-totals.json', thinking)
    return SmokePilot


def write_report(path, root, cells, thinking, unchanged, error=None):
    lines = ['# Inkling shim smoke (2026-12-15)', '',
             'Existing comparison.pilot --smoke --smoke-models inkling-2-mini; '
             'P1/C1, seeds 1811001/1811101, shared 300,000-token backstop.',
             'Frozen local shim: port 18084, think=max, num_ctx=65536. No pilot.', '',
             '| Cell | Outcome | Classification | Thinking chars | Evidence |',
             '|---|---|---|---:|---|']
    for index, cell in enumerate(cells):
        trial = root / f'run/trial-{index:04}'
        classification = trial / 'classification.json'
        status = json.loads(classification.read_text())['status'] if classification.exists() else 'pending'
        records = [r for r in thinking if r['trial'] == str(trial)]
        chars = sum(r['thinking_chars'] for r in records) if records else 'pending'
        lines.append(f"| {cell['family'][0].upper()}{cell['level']} | {status} | {status} | {chars} | {trial} |")
    lines += ['', f'Setups unchanged: {unchanged}.',
              f'Shim evidence: {root / "shim/shim-3-smoke.jsonl"}',
              f'Gate evidence: {root / "finished.json"}']
    if error:
        lines += ['', f'Runner error: {error}']
    path.write_text('\n'.join(lines) + '\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model', choices=(MODEL, 'inkling-2-mini',
                                           'qwen3.8-flash-next:125b-mlx'), default=MODEL)
    args = parser.parse_args()
    model = args.model
    root = ARTIFACTS / 'smoke-inkling-shim-20261215' if model == 'inkling-2-mini' else ROOT
    if model == 'qwen3.8-flash-next:125b-mlx':
        root = ARTIFACTS / 'smoke-flash-shim-20261216b'
    root.mkdir()  # Never overwrite evidence or automatically retry a run.
    dump(root / 'started.json', dict(pid=os.getpid(), model=model, pilot_started=False))
    signal.signal(signal.SIGTERM, lambda *_: sys.exit('smoke terminated'))
    shim = SmokeShim(root / 'shim')
    shim.model = model
    before = pilot.SETUPS.read_bytes()
    setups = json.loads(before)
    setup = setups[model]['setup']
    think = setup['thinking']['request_overrides']['extra_body']['think']
    num_ctx = setup['context']['context_length']
    log = shim.root / 'shim-3-smoke.jsonl'
    original = pilot.Pilot
    thinking = []
    SmokePilot = thinking_pilot(original, log, root, thinking, think, num_ctx)
    cells = pilot.selection('smoke', setups, True, [model])
    report = pilot.SETUPS.parent / 'inkling-shim-smoke-20261215.md'
    error = None

    try:
        shim.ensure_shim(3, setup, 'smoke')
        pilot.Pilot = SmokePilot
        # Reuse the CLI's lock, seeds, shared backstop, classifications and cleanup.
        (root / 'run').mkdir()
        sys.argv = ['comparison.pilot', '--smoke', '--smoke-models', model,
                    '--artifacts', str(root / 'run')]
        pilot.main()
        shim.record_context(3, setup, 'smoke')
        manifest = json.loads((root / 'run/manifest.json').read_text())
        prior = json.loads((ARTIFACTS / 'smoke-qwen4-20261207/manifest.json').read_text())
        identity = lambda c: (c['family'], c['level'], c['replicate'], c['seed'])
        assert [identity(c) for c in manifest['cells']] == [identity(c) for c in prior['cells']]
        assert all(c['model'] == model for c in manifest['cells'])
        outcomes = json.loads((root / 'run/summary.json').read_text())['outcomes']
        classifications = []
        for path in sorted((root / 'run').glob('trial-*/classification.json')):
            classifications.append(json.loads(path.read_text())['status'])
        unchanged = pilot.SETUPS.read_bytes() == before
        passed = (len(outcomes) == 2 and all(o in ('pass', 'model_failure') for o in outcomes)
                  and len(classifications) == 2
                  and all(c in ('pass', 'model_failure') for c in classifications)
                  and len(thinking) == 2 and all(r['valid'] and r['thinking_chars'] > 0 for r in thinking)
                  and unchanged)
        dump(root / 'finished.json', dict(passed=passed, outcomes=outcomes,
             classifications=classifications, thinking=thinking, setups_unchanged=unchanged,
             context_verified=True, pilot_started=False))
        if not passed:
            raise RuntimeError('smoke gate failed; inspect retained classifications and thinking')
    except BaseException as exc:
        error = f'{type(exc).__name__}: {exc}'
        dump(root / 'error.json', dict(error=error))
        raise
    finally:
        pilot.Pilot = original
        shim.stop_shim()
        dump(root / 'shim-stopped.json', dict(stopped=shim.process is None))
        if model == 'inkling-2-mini':
            write_report(report, root, cells, thinking, pilot.SETUPS.read_bytes() == before, error)


if __name__ == '__main__':
    main()
