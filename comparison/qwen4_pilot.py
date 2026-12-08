"""Owner-step-3 Qwen4 pilot only; reuse the smoke's local shim and evidence."""
import argparse
import json
import os
from pathlib import Path
import signal
import subprocess
import sys

from comparison import pilot
from comparison.qwen4_smoke import MODEL, SmokeShim, thinking_pilot
from comparison.tuning import ARTIFACTS, GENERATION_CEILING, REPO, dump, fingerprint

ROOT = ARTIFACTS / 'pilot-qwen4-shim-20261208'
PRIOR = ARTIFACTS / 'resize1-repeat-pilot-20261130/manifest.json'


def preflight():
    manifest = json.loads((ROOT / 'run/manifest.json').read_text())
    setups = json.loads(pilot.SETUPS.read_text())
    frozen = json.loads(subprocess.check_output(
        ['git', 'show', 'e365369:results/setups.json'], cwd=REPO))[MODEL]
    assert setups[MODEL] == frozen and frozen['candidate'] == 3
    assert frozen['status'] == 'frozen'
    assert GENERATION_CEILING == 300000
    assert not manifest['smoke'] and not manifest['scored']
    assert manifest['setups_sha256'] == fingerprint(setups)
    cells = manifest['cells']
    assert len(cells) == 32 and {c['model'] for c in cells} == {MODEL}
    identity = lambda c: (c['family'], c['level'], c['replicate'], c['seed'])
    actual = [identity(c) for c in cells]
    historical = json.loads(PRIOR.read_text())['cells']
    models = sorted({c['model'] for c in historical})
    # Qwen4 joined later: the historical manifest contains no Qwen4 cells.
    # Compare its full ladder and seed allocation with EVERY historical subject.
    assert models and all(actual == [identity(c) for c in historical if c['model'] == model]
                          for model in models)
    for index, cell in enumerate(cells):
        assert cell['setup_hash'] == fingerprint(frozen['setup'])
        trial = ROOT / f'run/trial-{index:04}'
        config = json.loads((trial / 'config.json').read_text())
        assert config['model'] == MODEL and config['tuning_setup'] == frozen['setup']
        assert config['generation_ceiling'] == 300000
        assert json.loads((trial / 'exposure.json').read_text()) == cell
    dump(ROOT / 'preflight.json', dict(passed=True, cells=len(cells),
         historical_models=models, historical_qwen4_cells=sum(c['model'] == MODEL for c in historical),
         comparison='same family/level/replicate/seed allocation as every historical subject',
         candidate=3, setup_sha256=fingerprint(frozen['setup']), generation_ceiling=300000))
    return frozen['setup']


def finish():
    manifest = json.loads((ROOT / 'run/manifest.json').read_text())
    outcomes = json.loads((ROOT / 'run/summary.json').read_text())['outcomes']
    records = []
    for index, cell in enumerate(manifest['cells']):
        trial = ROOT / f'run/trial-{index:04}'
        attempts = [trial]
        retry = trial.with_name(trial.name + '-retry')
        if retry.exists():
            attempts.append(retry)
        for attempt in attempts:
            classification = attempt / 'classification.json'
            status = json.loads(classification.read_text())['status'] if classification.exists() else 'missing'
            evidence = attempt / 'shim-thinking.json'
            thinking = json.loads(evidence.read_text()) if evidence.exists() else dict(
                thinking_chars=0, requests=0, valid=False)
            records.append(dict(thinking, cell_id=cell['cell_id'], trial=str(attempt), status=status,
                                zero_thinking=thinking['thinking_chars'] == 0))
    passed = (len(outcomes) == len(manifest['cells']) and
              all(o in ('pass', 'model_failure') for o in outcomes) and
              all(r['status'] in ('pass', 'model_failure') and r['valid'] for r in records))
    dump(ROOT / 'finished.json', dict(passed=passed, outcomes=outcomes, attempts=records,
         zero_thinking_cells=[r['cell_id'] for r in records if r['zero_thinking']], scored_started=False))
    if not passed:
        raise RuntimeError('pilot gate failed; inspect classifications and thinking evidence')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prepare-only', action='store_true')
    args = parser.parse_args()
    original, argv = pilot.Pilot, sys.argv
    command = ['comparison.pilot', '--subjects', MODEL, '--artifacts', str(ROOT / 'run')]
    if args.prepare_only:
        ROOT.mkdir()  # Never overwrite or restart evidence.
        sys.argv = command + ['--prepare-only']
        try:
            pilot.main()
            preflight()
        finally:
            sys.argv = argv
        return
    setup = preflight()
    dump(ROOT / 'started.json', dict(pid=os.getpid(), scored_started=False))
    signal.signal(signal.SIGTERM, lambda *_: sys.exit('pilot terminated'))
    shim = SmokeShim(ROOT / 'shim')
    thinking = []
    try:
        shim.ensure_shim(3, setup, 'pilot')
        pilot.Pilot = thinking_pilot(original, shim.root / 'shim-3-pilot.jsonl', ROOT, thinking)
        sys.argv = command + ['--prepared']
        pilot.main()
        finish()
    except BaseException as exc:
        dump(ROOT / 'error.json', dict(error=f'{type(exc).__name__}: {exc}'))
        raise
    finally:
        pilot.Pilot, sys.argv = original, argv
        shim.stop_shim()
        dump(ROOT / 'shim-stopped.json', dict(stopped=shim.process is None))


if __name__ == '__main__':
    main()
