"""Qwen4 pilot/scored lifecycle using the existing entrypoint and local shim."""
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


def preflight(root=None, scored=False, round_id=None):
    root = ROOT if root is None else root
    manifest = json.loads((root / 'run/manifest.json').read_text())
    setups = json.loads(pilot.SETUPS.read_text())
    frozen = json.loads(subprocess.check_output(
        ['git', 'show', 'e365369:results/setups.json'], cwd=REPO))[MODEL]
    assert setups[MODEL] == frozen and frozen['candidate'] == 3
    assert frozen['status'] == 'frozen'
    assert GENERATION_CEILING == 300000
    assert not manifest['smoke'] and manifest['scored'] == scored
    assert manifest['setups_sha256'] == fingerprint(setups)
    cells = manifest['cells']
    assert len(cells) == (96 if scored else 32) and {c['model'] for c in cells} == {MODEL}
    identity = lambda c: (c['family'], c['level'], c['replicate'], c['seed'])
    actual = [identity(c) for c in cells]
    prior = (ARTIFACTS / 'scored-qwen4-20261207T130652/manifest.json') if scored else PRIOR
    historical = json.loads(prior.read_text())['cells']
    models = [MODEL] if scored else sorted({c['model'] for c in historical})
    assert models and all(actual == [identity(c) for c in historical if c['model'] == model]
                          for model in models)
    if scored:
        assert round_id == 'scored-20261202T1858' and manifest['round'] == round_id
        assert all(c['round'] == round_id for c in cells)
        assert frozen['route']['base_url'] == 'http://127.0.0.1:18084/v1'
        assert frozen['route']['shim'] == 'comparison.qwen4_shim'
    for index, cell in enumerate(cells):
        assert cell['setup_hash'] == fingerprint(frozen['setup'])
        trial = root / f'run/trial-{index:04}'
        config = json.loads((trial / 'config.json').read_text())
        assert config['model'] == MODEL and config['tuning_setup'] == frozen['setup']
        assert config['generation_ceiling'] == 300000
        assert json.loads((trial / 'exposure.json').read_text()) == cell
    dump(root / 'preflight.json', dict(passed=True, cells=len(cells), scored=scored,
         round=manifest['round'], historical_manifest=str(prior),
         historical_models=models, historical_qwen4_cells=sum(c['model'] == MODEL for c in historical),
         comparison='same family/level/replicate/seed allocation as historical selection',
         candidate=3, setup_sha256=fingerprint(frozen['setup']), generation_ceiling=300000))
    return frozen['setup']


def finish(root=None, scored=False):
    root = ROOT if root is None else root
    manifest = json.loads((root / 'run/manifest.json').read_text())
    outcomes = json.loads((root / 'run/summary.json').read_text())['outcomes']
    records = []
    for index, cell in enumerate(manifest['cells']):
        trial = root / f'run/trial-{index:04}'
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
    dump(root / 'finished.json', dict(passed=passed, outcomes=outcomes, attempts=records,
         zero_thinking_cells=sorted({r['cell_id'] for r in records if r['zero_thinking']}),
         scored_started=scored))
    if not passed:
        raise RuntimeError('pilot gate failed; inspect classifications and thinking evidence')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--prepare-only', action='store_true')
    modes.add_argument('--prepared', action='store_true')
    parser.add_argument('--scored', action='store_true')
    parser.add_argument('--subjects', nargs='+', default=[MODEL])
    parser.add_argument('--round', dest='round_id')
    parser.add_argument('--artifacts', type=Path)
    args = parser.parse_args()
    if args.subjects != [MODEL]:
        parser.error('only Qwen4 is authorized')
    if args.scored and (args.round_id != 'scored-20261202T1858' or args.artifacts is None):
        parser.error('scored requires --round scored-20261202T1858 and a new --artifacts directory')
    if not args.scored and (args.round_id is not None or args.artifacts is not None):
        parser.error('--round and --artifacts require --scored')
    root = pilot.external(args.artifacts) if args.scored else ROOT
    phase = 'scored' if args.scored else 'pilot'
    original, argv = pilot.Pilot, sys.argv
    command = ['comparison.pilot', '--subjects', MODEL, '--artifacts', str(root / 'run')]
    if args.scored:
        command += ['--scored', '--round', args.round_id]
    check = lambda: preflight(root, True, args.round_id) if args.scored else preflight()
    if args.prepare_only:
        root.mkdir()  # Never overwrite or restart evidence.
        sys.argv = command + ['--prepare-only']
        try:
            pilot.main()
            check()
        finally:
            sys.argv = argv
        return
    if args.scored and not args.prepared:
        parser.error('scored execution requires --prepared after --prepare-only')
    setup = check()
    dump(root / 'started.json', dict(pid=os.getpid(), scored_started=args.scored))
    signal.signal(signal.SIGTERM, lambda *_: sys.exit('Qwen4 runner terminated'))
    shim = SmokeShim(root / 'shim')
    thinking = []
    try:
        shim.ensure_shim(3, setup, phase)
        pilot.Pilot = thinking_pilot(original, shim.root / f'shim-3-{phase}.jsonl', root, thinking)
        sys.argv = command + ['--prepared']
        pilot.main()
        finish(root, args.scored)
    except BaseException as exc:
        dump(root / 'error.json', dict(error=f'{type(exc).__name__}: {exc}'))
        raise
    finally:
        pilot.Pilot, sys.argv = original, argv
        shim.stop_shim()
        dump(root / 'shim-stopped.json', dict(stopped=shim.process is None))


if __name__ == '__main__':
    main()
