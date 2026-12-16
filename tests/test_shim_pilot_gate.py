import json

import pytest

from comparison import qwen4_pilot as subject
from comparison.tuning import dump


@pytest.mark.parametrize('retry_fault,changed', [(False, False), (True, False), (False, True)])
def test_gate_checks_retained_retry_and_setup_bytes(tmp_path, retry_fault, changed):
    setups = tmp_path / 'setups.json'
    setups.write_bytes(b'{}\n')
    before = setups.read_bytes()
    run = tmp_path / 'run'
    run.mkdir()
    cells = [dict(cell_id=str(i)) for i in range(32)]
    dump(run / 'manifest.json', dict(cells=cells))
    dump(run / 'summary.json', dict(outcomes=['pass'] * 32))
    for index in range(32):
        trial = run / f'trial-{index:04}'
        trial.mkdir()
        dump(trial / 'classification.json', dict(status='pass'))
        dump(trial / 'shim-thinking.json', dict(thinking_chars=42, requests=1, valid=True))
    retry = run / 'trial-0000-retry'
    retry.mkdir()
    dump(retry / 'classification.json', dict(status='test_fault' if retry_fault else 'pass'))
    dump(retry / 'shim-thinking.json', dict(thinking_chars=0, requests=1, valid=True))
    if changed:
        setups.write_bytes(b'{}\n\n')
    from unittest.mock import patch
    with patch.object(subject.pilot, 'SETUPS', setups):
        if retry_fault or changed:
            with pytest.raises(RuntimeError, match='pilot gate failed'):
                subject.finish(tmp_path, setups_before=before)
        else:
            subject.finish(tmp_path, setups_before=before)
    result = json.loads((tmp_path / 'finished.json').read_text())
    assert len(result['attempts']) == 33
    assert result['zero_thinking_cells'] == ['0']
    assert result['setups_unchanged'] is not changed
    assert result['scored_started'] is False
