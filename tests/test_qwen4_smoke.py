import json
from pathlib import Path
import tempfile
from unittest.mock import patch

from comparison import qwen4_smoke as smoke
from comparison.pilot import Pilot, selection
from comparison.tuning import dump


def test_smoke_lifecycle_and_per_cell_gate():
    with tempfile.TemporaryDirectory() as directory:
        base = Path(directory)
        root = base / 'smoke'
        setups = json.loads(smoke.pilot.SETUPS.read_text())
        cells = selection('smoke', setups, True, [smoke.MODEL])
        (base / 'smoke-qwen4-20261207').mkdir()
        dump(base / 'smoke-qwen4-20261207/manifest.json', dict(cells=cells))
        stopped = []

        def start(shim, index, setup, phase):
            assert index == 3 and phase == 'smoke'
            assert setup['thinking']['request_overrides']['extra_body']['think'] == 'xhigh'
            dump(shim.root / 'shim-live.json', dict(live=True))

        def launch(_self, command, trial, *_args, **_kwargs):
            with (root / 'shim/shim-3-smoke.jsonl').open('a') as log:
                log.write(json.dumps(dict(id=str(trial), thinking_chars=42,
                    complete=True, think='xhigh', num_ctx=65536)) + '\n')
            return dict(outcome='pass')

        def existing_cli():
            assert smoke.sys.argv[1:4] == ['--smoke', '--smoke-models', smoke.MODEL]
            worker = smoke.pilot.Pilot.__new__(smoke.pilot.Pilot)
            for i in range(2):
                trial = root / f'run/trial-{i:04}'
                trial.mkdir(parents=True)
                worker.launch([], trial, {}, 'attempt')
                dump(trial / 'classification.json', dict(status='pass'))
            dump(root / 'run/manifest.json', dict(cells=cells))
            dump(root / 'run/summary.json', dict(outcomes=['pass', 'pass']))

        with patch.object(smoke, 'ROOT', root), patch.object(smoke, 'ARTIFACTS', base), \
             patch.object(smoke.SmokeShim, 'ensure_shim', start), \
             patch.object(smoke.SmokeShim, 'stop_shim', lambda self: stopped.append(True)), \
             patch.object(Pilot, 'launch', launch), patch.object(smoke.pilot, 'main', existing_cli), \
             patch.object(smoke.signal, 'signal'), patch.object(smoke.sys, 'argv', []):
            smoke.main()
        result = json.loads((root / 'finished.json').read_text())
        assert result['passed'] and result['pilot_started'] is False
        assert [r['thinking_chars'] for r in result['thinking']] == [42, 42]
        assert stopped == [True]
        assert smoke.pilot.Pilot is Pilot
