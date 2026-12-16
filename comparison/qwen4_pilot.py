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
SCORED_PRIORS = {
    MODEL: 'scored-qwen4-20261207T130652/manifest.json',
    'inkling-2-mini': 'scored-20261202T1858/manifest.json',
}


def preflight(root=None, scored=False, round_id=None, model=MODEL):
    root = ROOT if root is None else root
    manifest = json.loads((root / 'run/manifest.json').read_text())
    setups = json.loads(pilot.SETUPS.read_text())
    commit, candidate = {
        MODEL: ('e365369', 3),
        'inkling-2-mini': ('cb66810', 6),
        'qwen3.8-flash-next:125b-mlx': ('7739fff', 5),
    }[model]
    frozen = json.loads(subprocess.check_output(
        ['git', 'show', f'{commit}:results/setups.json'], cwd=REPO))[model]
    assert setups[model] == frozen and frozen['candidate'] == candidate
    assert frozen['route']['base_url'] == 'http://127.0.0.1:18084/v1'
    assert frozen['route']['shim'] == 'comparison.qwen4_shim'
    if model == 'inkling-2-mini':
        assert frozen['setup']['thinking']['request_overrides']['extra_body']['think'] == 'max'
        assert frozen['setup']['context']['context_length'] == 65536
    if model == 'qwen3.8-flash-next:125b-mlx':
        assert frozen['setup']['thinking']['request_overrides']['extra_body']['think'] == 'xhigh'
        assert frozen['setup']['context']['context_length'] == 87772
    if not scored:
        expected = [(family, level, 1, base + level) for family, base in
                    [('P', 1911000), ('C', 1911100)] for level in range(1, 17)]
        assert [(c['family'], c['level'], c['replicate'], c['seed'])
                for c in manifest['cells']] == expected
    assert frozen['status'] == 'frozen'
    assert GENERATION_CEILING == 300000
    assert not manifest['smoke'] and manifest['scored'] == scored
    assert manifest['setups_sha256'] == fingerprint(setups)
    cells = manifest['cells']
    assert len(cells) == (96 if scored else 32) and {c['model'] for c in cells} == {model}
    identity = lambda c: (c['family'], c['level'], c['replicate'], c['seed'])
    actual = [identity(c) for c in cells]
    prior = (ARTIFACTS / SCORED_PRIORS[model]) if scored else PRIOR
    historical = json.loads(prior.read_text())['cells']
    models = sorted({c['model'] for c in historical})
    assert model in models or not scored
    assert models and all(actual == [identity(c) for c in historical if c['model'] == subject]
                          for subject in models)
    if scored:
        assert {c['round'] for c in historical} == {round_id}
        assert manifest['round'] == round_id
        assert all(c['round'] == round_id for c in cells)
        assert frozen['route']['base_url'] == 'http://127.0.0.1:18084/v1'
        assert frozen['route']['shim'] == 'comparison.qwen4_shim'
    for index, cell in enumerate(cells):
        assert cell['setup_hash'] == fingerprint(frozen['setup'])
        trial = root / f'run/trial-{index:04}'
        config = json.loads((trial / 'config.json').read_text())
        assert config['model'] == model and config['tuning_setup'] == frozen['setup']
        assert config['generation_ceiling'] == 300000
        assert json.loads((trial / 'exposure.json').read_text()) == cell
    dump(root / 'preflight.json', dict(passed=True, cells=len(cells), scored=scored,
         round=manifest['round'], historical_manifest=str(prior),
         historical_models=models, historical_subject_cells=sum(c['model'] == model for c in historical),
         comparison='same family/level/replicate/seed allocation as historical selection',
         model=model, candidate=candidate, setup_sha256=fingerprint(frozen['setup']), generation_ceiling=300000))
    return frozen['setup']


def finish(root=None, scored=False, setups_before=None):
    root = ROOT if root is None else root
    manifest = json.loads((root / 'run/manifest.json').read_text())
    outcomes = json.loads((root / 'run/summary.json').read_text())['outcomes']
    records = []
    setups = json.loads(setups_before if setups_before is not None else pilot.SETUPS.read_bytes())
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
            loaded = attempt / 'ps-loaded.json'
            ps = json.loads(loaded.read_text()) if loaded.exists() else dict(models=[])
            context_verified = any(
                m.get('model', m.get('name')) in (cell['model'], cell['model'] + ':latest') and
                m.get('context_length') == setups[cell['model']]['setup']['context']['context_length']
                for m in ps['models'])
            records.append(dict(thinking, cell_id=cell['cell_id'], trial=str(attempt), status=status,
                                context_verified=context_verified,
                                zero_thinking=thinking['thinking_chars'] == 0))
    unchanged = (pilot.SETUPS.read_bytes() == setups_before if setups_before is not None else
                 fingerprint(json.loads(pilot.SETUPS.read_text())) == manifest['setups_sha256'])
    passed = (unchanged and len(manifest['cells']) == (96 if scored else 32) and
              len(outcomes) == len(manifest['cells']) and
              all(o in ('pass', 'model_failure') for o in outcomes) and
              all(r['status'] in ('pass', 'model_failure') and r['valid'] and
                  r['context_verified'] for r in records))
    dump(root / 'finished.json', dict(passed=passed, outcomes=outcomes, attempts=records,
         context_verified=all(r['context_verified'] for r in records),
         setups_unchanged=unchanged,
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
    parser.add_argument('--model', choices=(MODEL, 'inkling-2-mini',
                                           'qwen3.8-flash-next:125b-mlx'), default=MODEL)
    parser.add_argument('--subjects', nargs='+')
    parser.add_argument('--round', dest='round_id')
    parser.add_argument('--artifacts', type=Path)
    args = parser.parse_args()
    model = args.model
    if args.subjects is not None and args.subjects != [model]:
        parser.error('subjects must match the selected model')
    if args.scored and (args.round_id is None or args.artifacts is None):
        parser.error('scored requires --round and a new --artifacts directory')
    if not args.scored and (args.round_id is not None or args.artifacts is not None):
        parser.error('--round and --artifacts require --scored')
    if model == 'qwen3.8-flash-next:125b-mlx' and args.scored:
        parser.error('flash is authorized for pilot only')
    root = pilot.external(args.artifacts) if args.scored else {
        'inkling-2-mini': ARTIFACTS / 'pilot-inkling-shim-20261215',
        'qwen3.8-flash-next:125b-mlx': ARTIFACTS / 'pilot-flash-shim-20261216',
    }.get(model, ROOT)
    phase = 'scored' if args.scored else 'pilot'
    original, argv = pilot.Pilot, sys.argv
    command = ['comparison.pilot', '--subjects', model, '--artifacts', str(root / 'run')]
    if args.scored:
        command += ['--scored', '--round', args.round_id]
    check = lambda: preflight(root, args.scored, args.round_id, model)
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
    before = pilot.SETUPS.read_bytes()
    setup = check()
    candidate = json.loads(before)[model]['candidate']
    think = setup['thinking']['request_overrides']['extra_body']['think']
    num_ctx = setup['context']['context_length']
    dump(root / 'started.json', dict(pid=os.getpid(), model=model, scored_started=args.scored))
    signal.signal(signal.SIGTERM, lambda *_: sys.exit('shim runner terminated'))
    shim = SmokeShim(root / 'shim')
    shim.model = model
    thinking = []
    try:
        shim.ensure_shim(candidate, setup, phase)
        pilot.Pilot = thinking_pilot(original, shim.root / f'shim-{candidate}-{phase}.jsonl',
                                     root, thinking, think, num_ctx)
        sys.argv = command + ['--prepared']
        pilot.main()
        finish(root, args.scored, before)
    except BaseException as exc:
        dump(root / 'error.json', dict(error=f'{type(exc).__name__}: {exc}'))
        raise
    finally:
        pilot.Pilot, sys.argv = original, argv
        shim.stop_shim()
        dump(root / 'shim-stopped.json', dict(stopped=shim.process is None))


if __name__ == '__main__':
    main()
