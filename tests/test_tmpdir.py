"""Package imports must provide isolation-safe temporary paths."""
import os
from pathlib import Path
import subprocess
import sys


def test_tmpdir_import_guard(tmp_path):
    canonical = tmp_path.resolve()
    link = canonical / 'linked'
    link.symlink_to(canonical, target_is_directory=True)
    scratch = '/Users/sherlock/.hermes/cache/scratch'
    for value, expected in ((None, scratch), (str(link), scratch),
                            (str(canonical), str(canonical))):
        env = dict(os.environ)
        env.pop('TMPDIR', None)
        if value is not None:
            env['TMPDIR'] = value
        output = subprocess.check_output(
            [sys.executable, '-c',
             'import comparison, os; print(os.environ["TMPDIR"])'],
            cwd=Path(__file__).resolve().parents[1], env=env, text=True)
        assert output.strip() == expected
        assert Path(expected).is_dir()
