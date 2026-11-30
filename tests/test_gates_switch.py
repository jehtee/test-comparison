import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from comparison import gates


def run(rc, out):
    return subprocess.CompletedProcess([], rc, stdout=out)


class SwitchPatienceTests(unittest.TestCase):
    def test_switch_timeout_then_model_serves_is_not_a_fault(self):
        calls = [run(1, 'inferctl: not serving: model server unreachable: timed out\n'),
                 run(1, 'not serving'), run(0, 'm')]
        with tempfile.TemporaryDirectory() as d, patch('subprocess.run', side_effect=calls):
            out = gates.controller(Path(d), 'load', 'switch', '--engine', 'mlx', 'm', poll=1, sleep=lambda s: None)
            self.assertIn('exit 0', out)

    def test_switch_that_never_serves_is_still_a_fault(self):
        calls = [run(1, 'timed out')] + [run(1, 'not serving')] * 3
        with tempfile.TemporaryDirectory() as d, patch('subprocess.run', side_effect=calls):
            with self.assertRaises(RuntimeError):
                gates.controller(Path(d), 'load', 'switch', '--engine', 'mlx', 'm',
                                 patience=3, poll=1, sleep=lambda s: None)

    def test_other_commands_fail_at_once(self):
        with tempfile.TemporaryDirectory() as d, patch('subprocess.run', side_effect=[run(1, 'x')]):
            with self.assertRaises(RuntimeError):
                gates.controller(Path(d), 'x', 'server')


if __name__ == '__main__':
    unittest.main()
