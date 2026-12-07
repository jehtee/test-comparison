"""Single-subject entry gates must not touch the default roster."""
import json
from unittest.mock import Mock, patch

import pytest

from comparison import gates


MODEL = 'qwen4:35b-a3b-nvfp4'


def test_subject_cli_forwards_only_qwen4(tmp_path):
    with patch('sys.argv', ['gates', str(tmp_path), '--local-notices', '--subject', MODEL]), \
            patch.object(gates, 'run_subjects') as run:
        gates.main()
    assert run.call_args.kwargs == {'subjects': (MODEL,)}


def test_selected_subject_leaves_existing_summary_untouched(tmp_path):
    existing = {'other-subject': {'gate': 'eligible', 'evidence': 'unchanged'}}
    gates.dump(tmp_path / 'gate-summary.json', existing)
    report = {'gate': 'eligible', 'tokens_per_second': 20}
    def fake_gate(destination, *args):
        destination.mkdir()
        return report

    with patch.object(gates, 'run_gate', side_effect=fake_gate) as run:
        gates.run_subjects(tmp_path, Mock(), Mock(), subjects=(MODEL,))
    assert run.call_count == 1
    assert run.call_args.args[1] == MODEL
    assert json.loads((tmp_path / 'gate-summary.json').read_text()) == {
        **existing, MODEL: report}


def test_qwen4_uses_ollama(tmp_path):
    with patch.object(gates, 'controller', side_effect=RuntimeError('stop before loading')) as control:
        with pytest.raises(RuntimeError, match='stop before loading'):
            gates.run_gate(tmp_path / 'subject', MODEL, Mock(), Mock())
    assert control.call_args.args[2:] == ('switch', '--engine', 'ollama', MODEL)
