import json
from unittest.mock import patch

import pytest

from comparison import qwen4_pilot as subject
from comparison.pilot import Pilot, selection
from comparison.tuning import dump


def test_pilot_selection_matches_historical_allocation():
    setups = json.loads(subject.pilot.SETUPS.read_text())
    cells = selection('new', setups, subjects=[subject.MODEL])
    original = selection('old', setups)
    identity = lambda c: (c['family'], c['level'], c['replicate'], c['seed'])
    assert len(cells) == 32
    assert {c['model'] for c in cells} == {subject.MODEL}
    for model in {c['model'] for c in original}:
        assert list(map(identity, cells)) == [identity(c) for c in original if c['model'] == model]


@pytest.mark.parametrize('model,scored', [(subject.MODEL, False), (subject.MODEL, True),
                                        ('inkling-2-mini', False), ('inkling-2-mini', True),
                                        ('qwen3.8-flash-next:125b-mlx', False),
                                        ('qwen3.8-flash-next:125b-mlx', True)])
@pytest.mark.parametrize('fault,zero', [(False, False), (False, True), (True, False)])
def test_lifecycle_and_final_gate(tmp_path, fault, zero, scored, model):
    root = tmp_path / {
        'inkling-2-mini': 'pilot-inkling-shim-20261215',
        'qwen3.8-flash-next:125b-mlx': 'pilot-flash-shim-20261216',
    }.get(model, 'pilot')
    root.mkdir()
    run = root / 'run'
    run.mkdir()
    count = 96 if scored else 32
    phase = 'scored' if scored else 'pilot'
    argv = ['pilot', '--model', model]
    frozen = json.loads(subject.pilot.SETUPS.read_text())[model]
    candidate = frozen['candidate']
    think = frozen['setup']['thinking']['request_overrides']['extra_body']['think']
    if scored:
        argv += ['--scored', '--subjects', model, '--round', 'scored-20261202T1858',
                 '--artifacts', str(root), '--prepared']
    num_ctx = frozen['setup']['context']['context_length']
    cells = [dict(cell_id=f'cell-{i}', model=model) for i in range(count)]
    dump(run / 'manifest.json', dict(cells=cells))
    stopped = []

    def start(shim, index, setup, actual_phase):
        assert index == candidate and actual_phase == phase
        assert shim.model == model

    def launch(self, command, trial, *_args, **_kwargs):
        with (root / f'shim/shim-{candidate}-{phase}.jsonl').open('a') as log:
            log.write(json.dumps(dict(id=str(trial), thinking_chars=0 if zero else 42,
                                     complete=True, think=think, num_ctx=num_ctx)) + '\n')

    def cli():
        assert subject.sys.argv[1:3] == ['--subjects', model]
        assert subject.sys.argv[-1] == '--prepared'
        assert ('--scored' in subject.sys.argv) == scored
        if scored:
            assert subject.sys.argv[-3:-1] == ['--round', 'scored-20261202T1858']
        worker = subject.pilot.Pilot.__new__(subject.pilot.Pilot)
        outcomes = []
        for index in range(count):
            trial = run / f'trial-{index:04}'
            trial.mkdir()
            dump(trial / 'ps-loaded.json', dict(models=[dict(model=model, context_length=num_ctx)]))
            worker.launch([], trial)
            status = 'test_fault' if fault and index == 0 else 'pass'
            outcomes.append(status)
            dump(trial / 'classification.json', dict(status=status))
        dump(run / 'summary.json', dict(outcomes=outcomes))

    with patch.object(subject, 'ROOT', root), patch.object(subject, 'ARTIFACTS', tmp_path), \
         patch.object(subject, 'preflight', return_value=frozen['setup']), \
         patch.object(subject.SmokeShim, 'ensure_shim', start), \
         patch.object(subject.SmokeShim, 'stop_shim', lambda self: stopped.append(True)), \
         patch.object(subject.pilot, 'main', cli), patch.object(Pilot, 'launch', launch), \
         patch.object(subject.signal, 'signal'), patch.object(subject.sys, 'argv', argv), \
         patch.object(subject.pilot, 'external', side_effect=lambda path: path):
        if fault:
            with pytest.raises(RuntimeError, match='pilot gate failed'):
                subject.main()
        else:
            subject.main()
    result = json.loads((root / 'finished.json').read_text())
    assert result['passed'] is not fault
    assert len(result['attempts']) == count
    assert result['scored_started'] == scored
    assert len(result['zero_thinking_cells']) == (count if zero else 0)
    assert stopped == [True]
    assert subject.pilot.Pilot is Pilot


def test_start_failure_stops_owned_shim(tmp_path):
    setup = json.loads(subject.pilot.SETUPS.read_text())[subject.MODEL]['setup']
    with patch.object(subject, 'ROOT', tmp_path), patch.object(subject, 'preflight', return_value=setup), \
         patch.object(subject.SmokeShim, 'ensure_shim', side_effect=RuntimeError('startup')), \
         patch.object(subject.SmokeShim, 'stop_shim') as stop, \
         patch.object(subject.signal, 'signal'), patch.object(subject.sys, 'argv', ['pilot']):
        with pytest.raises(RuntimeError, match='startup'):
            subject.main()
    stop.assert_called_once()
    assert subject.pilot.Pilot is Pilot
