"""Persist runner progress; comparison.page is the sole renderer."""
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys

ARTIFACTS = Path.home() / '.hermes/artifacts/test-comparison'
FLASH = 'qwen3.8-flash-next:125b-mlx'


def update_site(step, status, job, model='unavailable', journal=None, gates=None,
                candidates=None, tuning=None, root=ARTIFACTS, pilot=None, next_job=None):
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    path = root / 'site-state.json'
    state = json.loads(path.read_text()) if path.exists() else {}
    when = datetime.now(timezone.utc).isoformat()
    state.setdefault('steps', {})[step] = {'status': status, 'when': when, 'note': job}
    state['now'] = {'step': step, 'model': model, 'job': job, 'since': when}
    for key, value in (('gates', gates), ('candidates', candidates), ('tuning', tuning),
                       ('pilot', pilot)):
        if value is not None:
            state.setdefault(key, {}).update(value)
    if journal is not None:
        state['journal'] = str(journal)
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(state, indent=2) + '\n')
    temporary.replace(path)
    ops = root / 'ops-status.json'
    temporary = ops.with_suffix('.tmp')
    temporary.write_text(json.dumps({'now': f'{model}: {job}',
                                    'next': next_job or 'sponsor review before pilot', 'updated': when}) + '\n')
    temporary.replace(ops)
    # Run the sponsor's module after every durable state change, using the same root.
    subprocess.run([sys.executable, '-m', 'comparison.page'], check=True)
    return root / 'site/index.html'
