"""Shared environment safeguards for comparison entrypoints."""
import os
from pathlib import Path

_tmpdir = os.environ.get('TMPDIR')
if not _tmpdir or Path(_tmpdir).resolve() != Path(_tmpdir):
    _scratch = Path('/Users/sherlock/.hermes/cache/scratch')
    _scratch.mkdir(parents=True, exist_ok=True)
    os.environ['TMPDIR'] = str(_scratch)
