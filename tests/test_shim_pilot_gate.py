import json

import pytest

from comparison import qwen4_pilot as subject
from comparison.tuning import dump
from comparison.qwen4_smoke import thinking_pilot


def test_thinking_validity_checks_settings_not_request_completion(tmp_path):
    log = tmp_path / 'shim.jsonl'
    trial = tmp_path / 'trial'
    trial.mkdir()
    requests = [
        dict(id='cut', thinking_chars=42, error='BrokenPipeError'),
        dict(id='panic', thinking_chars=21, complete=False, error='MLX panic'),
    ]
    for request in requests:
        request.update(think='max', num_ctx=65536)

    class Original:
        def launch(self, *_args):
            log.write_text(''.join(json.dumps(r) + '\n' for r in requests))

    records = []
    worker = thinking_pilot(Original, log, tmp_path, records, 'max', 65536)()
    worker.launch([], trial)
    assert records[0]['valid'] is True
    assert records[0]['request_ids'] == ['cut', 'panic']
    assert records[0]['thinking_chars'] == 63
    assert json.loads((trial / 'shim-thinking.json').read_text()) == records[0]
    assert [r['error'] for r in map(json.loads, log.read_text().splitlines())] == [
        'BrokenPipeError', 'MLX panic']
    for field, value in [('think', False), ('num_ctx', 32768)]:
        log.unlink()
        original = requests[0][field]
        requests[0][field] = value
        worker.launch([], trial)
        assert records[-1]['valid'] is False
        requests[0][field] = original


@pytest.mark.parametrize('retry_fault,changed', [(False, False), (True, False), (False, True)])
def test_gate_checks_retained_retry_and_setup_bytes(tmp_path, retry_fault, changed):
    setups = tmp_path / 'setups.json'
    dump(setups, {'subject': {'setup': {'context': {'context_length': 65536}}}})
    before = setups.read_bytes()
    run = tmp_path / 'run'
    run.mkdir()
    cells = [dict(cell_id=str(i), model='subject') for i in range(32)]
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
    for trial in run.glob('trial-*'):
        dump(trial / 'ps-loaded.json', dict(models=[dict(model='subject', context_length=65536)]))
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
