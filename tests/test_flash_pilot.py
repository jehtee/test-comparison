import json
from unittest.mock import patch

import pytest

from comparison import qwen4_pilot as subject
from comparison.tuning import dump


@pytest.mark.parametrize('failure', [None, 'wrong_context', 'missing_context', 'retry_fault'])
def test_flash_exit_gate_includes_retry_evidence(tmp_path, failure):
    model = 'qwen3.8-flash-next:125b-mlx'
    run = tmp_path / 'run'
    run.mkdir()
    cells = [dict(cell_id=f'cell-{i}', model=model) for i in range(32)]
    dump(run / 'manifest.json', dict(cells=cells))
    dump(run / 'summary.json', dict(outcomes=['pass'] * 32))
    for index in range(32):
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
            subject.finish(tmp_path, setups_before=subject.pilot.SETUPS.read_bytes())
    else:
        subject.finish(tmp_path, setups_before=subject.pilot.SETUPS.read_bytes())
    result = json.loads((tmp_path / 'finished.json').read_text())
    assert result['passed'] == (failure is None)
    assert len(result['attempts']) == 33
    assert result['zero_thinking_cells'] == ['cell-0']
    assert result['setups_unchanged'] and not result['scored_started']
    assert result['context_verified'] == (failure not in ('wrong_context', 'missing_context'))


def test_flash_scored_is_not_authorized(tmp_path):
    argv = ['pilot', '--model', 'qwen3.8-flash-next:125b-mlx', '--scored',
            '--round', 'unauthorized', '--artifacts', str(tmp_path), '--prepared']
    with patch.object(subject.sys, 'argv', argv), patch.object(subject.pilot, 'main') as main:
        with pytest.raises(SystemExit):
            subject.main()
    main.assert_not_called()
