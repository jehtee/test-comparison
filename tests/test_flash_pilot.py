import json
from unittest.mock import patch

import pytest

from comparison import qwen4_pilot as subject
from comparison.tuning import dump


@pytest.mark.parametrize('scored', [False, True])
@pytest.mark.parametrize('failure', [None, 'wrong_context', 'missing_context', 'retry_fault'])
def test_flash_exit_gate_includes_retry_evidence(tmp_path, failure, scored):
    model = 'qwen3.8-flash-next:125b-mlx'
    run = tmp_path / 'run'
    run.mkdir()
    count = 96 if scored else 32
    cells = [dict(cell_id=f'cell-{i}', model=model) for i in range(count)]
    dump(run / 'manifest.json', dict(cells=cells))
    dump(run / 'summary.json', dict(outcomes=['pass'] * count))
    for index in range(count):
        paths = [run / f'trial-{index:04}']
        if index == 0:
            paths.append(run / 'trial-0000-retry')
        for trial in paths:
            trial.mkdir()
            retry = trial.name.endswith('-retry')
            dump(trial / 'classification.json', dict(
                status='test_fault' if retry and failure == 'retry_fault' else 'pass'))
            dump(trial / 'shim-thinking.json', dict(thinking_chars=0 if retry else 42,
                                                   requests=1, valid=True))
            if not (retry and failure == 'missing_context'):
                dump(trial / 'ps-loaded.json', dict(models=[dict(
                    model=model, context_length=262144 if retry and failure == 'wrong_context' else 87772)]))
    if failure:
        with pytest.raises(RuntimeError, match='pilot gate failed'):
            subject.finish(tmp_path, scored=scored, setups_before=subject.pilot.SETUPS.read_bytes())
    else:
        subject.finish(tmp_path, scored=scored, setups_before=subject.pilot.SETUPS.read_bytes())
    result = json.loads((tmp_path / 'finished.json').read_text())
    assert result['passed'] == (failure is None)
    assert len(result['attempts']) == count + 1
    assert result['zero_thinking_cells'] == ['cell-0']
    assert result['setups_unchanged'] and result['scored_started'] == scored
    assert result['context_verified'] == (failure not in ('wrong_context', 'missing_context'))


def test_flash_scored_requires_preparation(tmp_path):
    argv = ['pilot', '--model', 'qwen3.8-flash-next:125b-mlx', '--scored',
            '--round', 'scored-20261202T1858', '--artifacts', str(tmp_path)]
    with patch.object(subject.sys, 'argv', argv), patch.object(subject.pilot, 'main') as main, \
         patch.object(subject.pilot, 'external', side_effect=lambda path: path):
        with pytest.raises(SystemExit):
            subject.main()
    main.assert_not_called()
