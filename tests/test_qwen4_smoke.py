import io
import json
from pathlib import Path
import tempfile
from unittest.mock import patch

import pytest

from comparison import qwen4_smoke as smoke
from comparison.pilot import Pilot, selection
from comparison.tuning import dump


@pytest.mark.parametrize('model,think', [(smoke.MODEL, 'xhigh'), ('inkling-2-mini', 'max'),
                                       ('qwen3.8-flash-next:125b-mlx', 'xhigh')])
def test_smoke_lifecycle_and_per_cell_gate(model, think):
    with tempfile.TemporaryDirectory() as directory:
        base = Path(directory)
        root = base / 'smoke-inkling-shim-20261215' if model == 'inkling-2-mini' else base / 'smoke'
        if model == 'qwen3.8-flash-next:125b-mlx':
            root = base / 'smoke-flash-shim-20261216b'
        setups = json.loads(smoke.pilot.SETUPS.read_text())
        num_ctx = setups[model]['setup']['context']['context_length']
        setup_path = base / 'setups.json'
        dump(setup_path, setups)
        before = setup_path.read_bytes()
        cells = selection('smoke', setups, True, [model])
        (base / 'smoke-qwen4-20261207').mkdir()
        dump(base / 'smoke-qwen4-20261207/manifest.json', dict(cells=cells))
        stopped = []

        def start(shim, index, setup, phase):
            assert index == 3 and phase == 'smoke'
            assert shim.model == model
            assert setup['thinking']['request_overrides']['extra_body']['think'] == think
            dump(shim.root / 'shim-live.json', dict(live=True))

        def launch(_self, command, trial, *_args, **_kwargs):
            with (root / 'shim/shim-3-smoke.jsonl').open('a') as log:
                log.write(json.dumps(dict(id=str(trial), thinking_chars=42,
                    complete=True, think=think, num_ctx=num_ctx)) + '\n')
            return dict(outcome='pass')

        def existing_cli():
            assert smoke.sys.argv[1:4] == ['--smoke', '--smoke-models', model]
            worker = smoke.pilot.Pilot.__new__(smoke.pilot.Pilot)
            for i in range(2):
                trial = root / f'run/trial-{i:04}'
                trial.mkdir(parents=True)
                worker.launch([], trial, {}, 'attempt')
                dump(trial / 'classification.json', dict(status='pass'))
            dump(root / 'run/manifest.json', dict(cells=cells))
            dump(root / 'run/summary.json', dict(outcomes=['pass', 'pass']))

        with patch('comparison.qwen4_retune.urlopen', return_value=io.StringIO(json.dumps(
                 dict(models=[dict(model=model, context_length=num_ctx)])))) as ps, \
             patch.object(smoke, 'ROOT', root), patch.object(smoke, 'ARTIFACTS', base), \
             patch.object(smoke.SmokeShim, 'ensure_shim', start), \
             patch.object(smoke.SmokeShim, 'stop_shim', lambda self: stopped.append(True)), \
             patch.object(Pilot, 'launch', launch), patch.object(smoke.pilot, 'main', existing_cli), \
             patch.object(smoke.signal, 'signal'), patch.object(smoke.pilot, 'SETUPS', setup_path), \
             patch.object(smoke.sys, 'argv', ['smoke', '--model', model]):
            smoke.main()
        result = json.loads((root / 'finished.json').read_text())
        assert result['passed'] and result['pilot_started'] is False
        assert result['context_verified']
        ps.assert_called_once()
        assert ps.call_args.args[0].endswith('/api/ps')
        assert json.loads((root / 'shim/ps-3-smoke.json').read_text())['passed']
        assert [r['thinking_chars'] for r in result['thinking']] == [42, 42]
        assert stopped == [True]
        assert smoke.pilot.Pilot is Pilot
        assert result['setups_unchanged'] and setup_path.read_bytes() == before
        if model == 'inkling-2-mini':
            report = (base / 'inkling-shim-smoke-20261215.md').read_text()
            assert '| P1 | pass | pass | 42 |' in report
            assert '| C1 | pass | pass | 42 |' in report
