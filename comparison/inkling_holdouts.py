"""Owner-directed candidate-6 holdouts only; freeze inkling only after verification."""
import copy
import fcntl
import json
import os
import re
import signal
import subprocess
import sys
from urllib.request import urlopen

from comparison import qwen4_retune as retune, tuning
from comparison.qwen4_shim import BASE_URL, UPSTREAM
from comparison.runner import LocalSink, Notifier

MODEL = 'inkling-2-mini'
RUN_ID = 'tuning-inkling-shim-20261215'
SOURCE = tuning.ARTIFACTS / RUN_ID
ROOT = SOURCE / 'candidate-6-holdouts-65536'
RULING = 'results/sponsor-ruling-inkling-retune-20261215.md'
REPORT = 'results/inkling-candidate-6-holdouts-20261215.md'


def replace_entry(before, entry):
    """Replace one JSON value, preserving every other byte, including whitespace."""
    text = before.decode()
    match = re.search(r'^  "inkling-2-mini": ', text, re.MULTILINE)
    if match is None:
        raise ValueError('inkling entry not found')
    start = match.end()
    _, length = json.JSONDecoder().raw_decode(text[start:])
    value = json.dumps(entry, indent=2).replace('\n', '\n  ')
    after = (text[:start] + value + text[start + length:]).encode()
    old, new = json.loads(before), json.loads(after)
    assert old.keys() == new.keys()
    assert all(old[k] == new[k] for k in old if k != MODEL)
    return after


def verified(rows, thinking, ps):
    return (len(rows) == len(tuning.CELLS) == len(thinking)
            and {r['cell'] for r in rows} == set(tuning.CELLS)
            and all(r['candidate'] == 6 and r['holdout'] and
                    r['model'] == MODEL and r['outcome'] == 'pass' for r in rows)
            and all(r['thinking_chars'] > 0 and r['valid'] for r in thinking)
            and any(m.get('model') in (MODEL, MODEL + ':latest') and
                    m.get('context_length') == 65536 for m in ps['models']))


def main():
    lock = (tuning.ARTIFACTS / 'step4.lock').open('a')
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    if tuning.git('status', '--porcelain'):
        raise RuntimeError('clean worktree required')
    ROOT.mkdir()  # Never overwrite historical evidence.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit('runner terminated'))
    retune.MODEL = MODEL
    manifest = json.loads((SOURCE / 'manifest.json').read_text())
    setup = copy.deepcopy(json.loads((SOURCE / 'subject-0/candidates.json').read_text())[6])
    assert setup['thinking'] == {'request_overrides': {'extra_body': {'think': 'max'}}}
    assert all(setup[axis] == {} for axis in ('sampling', 'session', 'subagents'))
    setup['context'] = {'context_length': 65536}
    route = manifest['routes'][MODEL]
    controller = retune.ShimTuning(ROOT, manifest, subjects=(MODEL,))
    controller.progress[MODEL].update(total=4, setup_count=1)
    controller.notifier = Notifier(controller.journal, LocalSink(ROOT / 'local-notices.jsonl'))
    target = tuning.REPO / 'results/setups.json'
    before = target.read_bytes()
    tuning.dump(ROOT / 'started.json', dict(pid=os.getpid(), model=MODEL, candidate=6,
        tuning_run_id=RUN_ID, setup=setup, ruling=RULING, pilot_started=False))
    rows, thinking, ps, reason = [], [], {}, None
    passed = False
    try:
        from comparison.gates import controller as inferctl, telemetry
        subject = ROOT / 'subject-0'
        subject.mkdir()
        controller.notice('progress', 'Owner-directed candidate 6 holdouts only; no pilot', model=MODEL)
        inferctl(subject, 'switch', 'switch', '--engine', 'ollama', MODEL)
        assert telemetry(subject, 'loaded-identity', MODEL)['engine'] == 'ollama'
        completed = {cell: [] for cell in tuning.CELLS}
        log = ROOT / 'shim-6-holdout.jsonl'
        for cell in tuning.CELLS:
            offset = log.stat().st_size if log.exists() else 0
            row = controller.safe_trial(MODEL, 6, cell, setup, route, completed, True)
            rows.append(row)
            with log.open() as stream:
                stream.seek(offset)
                requests = [json.loads(line) for line in stream if line.strip()]
            thinking.append(dict(cell=cell, requests=len(requests),
                thinking_chars=sum(r['thinking_chars'] for r in requests),
                valid=bool(requests) and all(r.get('model') == MODEL and
                    r.get('think') == 'max' and r.get('num_ctx') == 65536 for r in requests)))
            tuning.dump(ROOT / 'holdout-thinking.json', thinking)
        with urlopen(UPSTREAM + '/api/ps', timeout=30) as response:
            ps = json.load(response)
        tuning.dump(ROOT / 'ps-after.json', ps)
        passed = verified(rows, thinking, ps)
        if not passed:
            reason = 'Holdout, thinking engagement, or api/ps context verification failed; not frozen'
    except BaseException as exc:
        reason = type(exc).__name__ + ': ' + str(exc)
        controller.interrupted(reason)
    finally:
        controller.stop_shim()
    assert target.read_bytes() == before, 'setups changed while holdouts ran'
    paths = [REPORT]
    if passed:
        trials = json.loads((SOURCE / 'trials.json').read_text())
        speeds = [r['tokens_per_second'] for r in trials
                  if r['candidate'] == 6 and not r['holdout']]
        assert len(speeds) == 4 and len(set(speeds)) == 1
        entry = dict(route=dict(base_url=BASE_URL, upstream=UPSTREAM + '/api/chat',
            shim='comparison.qwen4_shim', num_ctx=65536, default_think='max', verification=RULING),
            setup=setup, status='frozen', tokens_per_second=speeds[0],
            tuning_run_id=RUN_ID, candidate=6, holdouts=[r['evidence'] for r in rows])
        after = replace_entry(before, entry)
        target.write_bytes(after)
        assert target.read_bytes() == after
        diff = subprocess.check_output(['git', 'diff', '--', 'results/setups.json'], cwd=tuning.REPO)
        (ROOT / 'setups.diff').write_bytes(diff)
        paths.append('results/setups.json')
        controller.frozen[MODEL] = entry
    controller.progress[MODEL].update(running=False, note='frozen' if passed else reason)
    controller.finalize(reason)
    summary = dict(passed=passed, frozen=passed, reason=reason, candidate=6,
        tuning_run_id=RUN_ID, evidence=str(ROOT), thinking=thinking,
        context_verified=any(m.get('model') in (MODEL, MODEL + ':latest') and
            m.get('context_length') == 65536 for m in ps.get('models', [])), pilot_started=False)
    tuning.dump(ROOT / 'finished.json', summary)
    lines = ['# Inkling candidate 6 holdouts', '',
        'Outcome: ' + ('four holdouts passed; inkling frozen.' if passed else 'not frozen: ' + str(reason)),
        'Ruling: ' + RULING, 'Evidence: ' + str(ROOT),
        'Setup: shim; think=max; num_ctx/context_length=65536; default sampling/session; no subagents.',
        'Tuning cells were not rerun; selection code unchanged; no pilot.', '',
        '| Cell | Outcome | Shim thinking characters |', '|---|---|---|']
    for row, chars in zip(rows, thinking):
        lines.append(f"| {row['cell']} | {row['outcome']} | {chars['thinking_chars']} |")
    lines += ['', 'Post-run /api/ps context verified: ' + str(summary['context_verified']),
              'Raw /api/ps: ' + str(ROOT / 'ps-after.json'),
              'Inkling-only byte-preserving setups diff: ' + str(ROOT / 'setups.diff') if passed
              else 'results/setups.json unchanged.', '']
    (tuning.REPO / REPORT).write_text('\n'.join(lines))
    controller.notice('complete', 'Inkling candidate 6 holdouts finished', **summary)
    tuning.git('add', '--', *paths)
    assert set(tuning.git('diff', '--cached', '--name-only').splitlines()) == set(paths)
    tuning.git('commit', '-m', 'Record inkling candidate 6 holdouts' + (' and freeze shim setup' if passed else ''),
               '--only', '--', *paths)
    for path in paths:
        committed = subprocess.check_output(['git', 'show', 'HEAD:' + path], cwd=tuning.REPO)
        assert committed == (tuning.REPO / path).read_bytes()
    tuning.dump(ROOT / 'commit.json', dict(commit=tuning.git('rev-parse', 'HEAD')))
    print(json.dumps(summary), flush=True)
    if not passed:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
