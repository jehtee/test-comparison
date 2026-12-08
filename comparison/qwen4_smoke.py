"""Local, Qwen4-only owner-step-3 smoke; never starts a pilot or scored round."""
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
    def __init__(self, root):
        self.root = root
        root.mkdir()


def rows(path):
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def thinking_pilot(original, log, evidence_root, thinking):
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
                    valid=bool(requests) and all(row.get('complete') and
                        row.get('think') == 'xhigh' and row.get('num_ctx') == 65536
                        for row in requests))
                record['zero_thinking'] = record['thinking_chars'] == 0
                thinking.append(record)
                dump(Path(root) / 'shim-thinking.json', record)
                dump(evidence_root / 'thinking-totals.json', thinking)
    return SmokePilot


def main():
    ROOT.mkdir()  # Never overwrite evidence or automatically retry a run.
    dump(ROOT / 'started.json', dict(pid=os.getpid(), pilot_started=False))
    signal.signal(signal.SIGTERM, lambda *_: sys.exit('smoke terminated'))
    shim = SmokeShim(ROOT / 'shim')
    setup = json.loads(pilot.SETUPS.read_text())[MODEL]['setup']
    log = shim.root / 'shim-3-smoke.jsonl'
    original = pilot.Pilot
    thinking = []
    SmokePilot = thinking_pilot(original, log, ROOT, thinking)

    try:
        shim.ensure_shim(3, setup, 'smoke')
        pilot.Pilot = SmokePilot
        # Use the existing comparison.pilot CLI and its lock, seeds, backstop,
        # classifications, watchdog and cleanup. No pilot mode is authorized.
        (ROOT / 'run').mkdir()
        sys.argv = ['comparison.pilot', '--smoke', '--smoke-models', MODEL,
                    '--artifacts', str(ROOT / 'run')]
        pilot.main()
        manifest = json.loads((ROOT / 'run/manifest.json').read_text())
        prior = json.loads((ARTIFACTS / 'smoke-qwen4-20261207/manifest.json').read_text())
        identity = lambda c: (c['model'], c['family'], c['level'], c['replicate'], c['seed'])
        assert [identity(c) for c in manifest['cells']] == [identity(c) for c in prior['cells']]
        outcomes = json.loads((ROOT / 'run/summary.json').read_text())['outcomes']
        classifications = []
        for path in sorted((ROOT / 'run').glob('trial-*/classification.json')):
            classifications.append(json.loads(path.read_text())['status'])
        passed = (len(outcomes) == 2 and all(o in ('pass', 'model_failure') for o in outcomes)
                  and len(classifications) == 2 and 'test_fault' not in classifications
                  and len(thinking) == 2 and all(r['valid'] and r['thinking_chars'] > 0 for r in thinking))
        dump(ROOT / 'finished.json', dict(passed=passed, outcomes=outcomes,
             classifications=classifications, thinking=thinking, pilot_started=False))
        if not passed:
            raise RuntimeError('smoke gate failed; inspect retained classifications and thinking')
    except BaseException as exc:
        dump(ROOT / 'error.json', dict(error=f'{type(exc).__name__}: {exc}'))
        raise
    finally:
        pilot.Pilot = original
        shim.stop_shim()
        dump(ROOT / 'shim-stopped.json', dict(stopped=shim.process is None))


if __name__ == '__main__':
    main()
