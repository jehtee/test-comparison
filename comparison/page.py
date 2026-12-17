"""The live results page: one table, one row per model, every step's status.

Usage: python3 -m comparison.page        (writes ARTIFACTS/site/index.html)

Inputs, all optional except the gate record:
  results/initial-gate-20261128.json     gate speeds (three-sample medians)
  results/gate-verdicts.json             sponsor's gate verdicts
  ARTIFACTS/site-state.json              steps, sizes, extra gates, and per-step records:
      "tuning": {model: {"done": n, "total": n, "running": bool,
                         "setup": str|null, "note": str}}
      "pilot" | "scored": {model: {"planning"|"coding": [cell, ...]}}
          cell = {"status": "queued"|"running"|"pass"|"model_failure"|"test_fault",
                  "note": "P<level> replicate <run>; ..."}   one per level and run (a 3 x 16 grid)
          (a list of three {"status", "score", "note"} per-run records is also shown)
  ARTIFACTS/ops-status.json              {"now": str, "next": str, "updated": iso}
"""
import datetime as dt
import html
import json
import os
import re
import shlex
import subprocess
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parent.parent
ARTIFACTS = Path.home() / ".hermes/artifacts/test-comparison"
SUPERVISOR_EVENTS = REPO.parent / 'scaffolding' / REPO.name / 'events.jsonl'

MODELS = [  # brief order; short name, full name
    ("Laguna-S-2.1", "TensorFold/Laguna-S-2.1-MLX-4bit"),
    ("Devstral-Small-2", "mlx-community/Devstral-Small-2-24B-Instruct-2512-4bit"),
    ("KAT-Coder-V2.5", "mlx-community/KAT-Coder-V2.5-Dev-OptiQ-4bit"),
    ("Mistral-Small-4", "mlx-community/Mistral-Small-4-119B-2603-4bit"),
    ("Qwen3.8-27B", "mlx-community/Qwen3.8-27B-4bit"),
    ("gemma-4-31b", "mlx-community/gemma-4-31b-it-4bit"),
    ("inkling-2-mini", "inkling-2-mini"),
    ("Qwen3.8-Flash-Next", "qwen3.8-flash-next:125b-mlx"),
]
def subjects():
    """The brief owns membership and order; retain familiar display names."""
    names = {full: short for short, full in MODELS}
    table = (REPO / 'BRIEF.md').read_text().split('## Subjects', 1)[1].split('\n## ', 1)[0]
    return [(names.get(model, model.split(':', 1)[0].capitalize()), model)
            for line in table.splitlines() if line.startswith('|')
            and (model := line.split('|')[1].strip()) not in ('Model', '---')]


CONTROLS = [("Sonnet", "claude-sonnet-5-5"), ("Terra", "gpt-6.1-terra")]
STEPS = ["design", "build and checks", "initial gate", "tuning", "pilot",
         "cell-end check", "scored round", "findings"]
FAMILIES = [("planning", "Planning"), ("coding", "Coding")]
RUNGS = 16
LABEL = {"pass": "pass", "model_failure": "failed", "test_fault": "test fault",
         "running": "running", "not_run": "not run"}
CSS = {"pass": "ok", "model_failure": "bad", "test_fault": "warn",
       "running": "run", "not_run": "na"}


def _load(path):
    try:
        return json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return {}


def _e(text):
    return html.escape(str(text))


def _when(iso):
    try:
        t = dt.datetime.fromisoformat(iso).astimezone()
        return t.strftime("%a %d %b %H:%M")
    except (TypeError, ValueError):
        return ""


def _stamp(iso):
    try:
        return dt.datetime.fromisoformat(iso).timestamp()
    except (TypeError, ValueError):
        return 0.0


def gate_cells(state):
    record = _load(REPO / "results/initial-gate-20261128.json")
    verdicts = _load(REPO / "results/gate-verdicts.json")
    speeds = {}
    for row in record.get("subjects", []):
        if isinstance(row, dict) and row.get("median_decode_tokens_per_second"):
            speeds[row["subject"]] = row["median_decode_tokens_per_second"]
    for model, gate in state.get("gates", {}).items():
        if gate.get("tokens_per_second"):
            speeds[model] = gate["tokens_per_second"]
    for path in sorted(ARTIFACTS.glob('*/gate-summary.json'), key=lambda p: p.stat().st_mtime):
        for model, gate in _load(path).items():
            if gate.get('tokens_per_second'):
                speeds[model] = gate['tokens_per_second']
            if model not in verdicts and gate.get('gate') == 'eligible':
                verdicts[model] = dict(verdict='in')
    return speeds, verdicts


def _run_cell(run):
    status = run.get("status", "not_run")
    score = run.get("score")
    head = LABEL.get(status, status)
    if score is not None:
        head = f"{score}/{RUNGS} · {head}"
    note = str(run.get("note", ""))
    note = "" if note.lstrip().startswith(("{", "[")) else note[:90]
    body = f"<b>{_e(head)}</b>" + (f"<div class=note>{_e(note)}</div>" if note else "")
    return f"<td class={CSS.get(status, 'na')}>{body}</td>"


SQ = {"pass": "ok", "model_failure": "bad", "test_fault": "warn", "running": "run"}
CELL_RE = re.compile(r"([PC])(\d+) replicate (\d+)")


def replicate_scores(runs):
    """The grid's existing score: passed levels in each fully graded replicate."""
    grid = {}
    for run in runs if isinstance(runs, list) else []:
        match = CELL_RE.search(str(run.get('note', '')))
        if match:
            grid[(int(match.group(3)), int(match.group(2)))] = run.get('status', 'queued')
    scores = []
    for rep in sorted({rep for rep, _ in grid}):
        values = [grid.get((rep, level)) for level in range(1, RUNGS + 1)]
        if all(value in ('pass', 'model_failure') for value in values):
            scores.append(sum(value == 'pass' for value in values))
    return scores


def _grid(runs, live=True):
    """A 3 x 16 grid (replicate x rung) of squares coloured by outcome, plus a one-line summary."""
    grid, running, notes = {}, None, {}
    for run in runs if isinstance(runs, list) else []:
        m = CELL_RE.search(str(run.get("note", "")))
        if not m:
            continue
        rung, rep = int(m.group(2)), int(m.group(3))
        status = run.get("status", "queued")
        if status == "running" and not live:
            status = "queued"  # a stopped run's last cell is not running
        grid[(rep, rung)] = status
        notes[(rep, rung)] = '; ' + run['note'].split('; ', 1)[1] if '; ' in run.get('note', '') else ''
        if status == "running":
            running = (m.group(1), rung, rep)
    if not grid:
        return None, None, None
    reps_present = sorted({rep for rep, _ in grid})
    rows = []
    for rep in reps_present:
        sq = "".join(f"<i class='sq {SQ.get(grid.get((rep, r)), '')}' title='level {r}, run {rep}: "
                     f"{LABEL.get(grid.get((rep, r), 'not_run'), grid.get((rep, r), 'not run'))}{_e(notes.get((rep, r), ''))}'></i>"
                     for r in range(1, RUNGS + 1))
        rows.append(f"<div class=gr>{sq}</div>")
    finished = [v for v in grid.values() if v in ("pass", "model_failure", "test_fault")]
    passed = sum(v == "pass" for v in grid.values())
    summary = f"{len(finished)}/{len(grid)} done · {passed} passed"
    reps = replicate_scores(runs)
    if len(reps) == 1 and len(reps_present) == 1:
        summary += f" · score {reps[0]}/{RUNGS}"
    if len(reps) == 3:
        r = sorted(reps)
        summary += f" · median {r[1]}/{RUNGS}, spread {r[2] - r[0]}"
    return "".join(rows), summary, running


def _family_cells(record, out, n_families=len(FAMILIES), live=True, times=None):
    cells, running = [], None
    for key, _ in FAMILIES:
        if out:
            cells.append("<td class=skip></td>")
            continue
        html_grid, summary, run = _grid((record or {}).get(key), live)
        if run:
            running = (key,) + run
        runs = (record or {}).get(key) or []
        timing = (times or {}).get(key, {})
        seconds = timing.get('total')
        if seconds is None and runs and all(r.get('seconds') is not None for r in runs):
            seconds = sum(r['seconds'] for r in runs)
        elapsed = _duration(seconds) + (' (live)' if live and (run or timing.get('running')) else '')
        if html_grid is None and runs:  # per-replicate records: one score per run
            lines = "".join(f"<div class=note>run {i}: {_e(r.get('score', '–'))}/{RUNGS} · "
                            f"{_e(LABEL.get(r.get('status'), r.get('status')))}"
                            + (f" · {_e(str(r['note'])[:90])}" if r.get("note") else "") + "</div>"
                            for i, r in enumerate(runs[:3], 1))
            cells.append(f"<td>{lines}<div class=note>{_e(elapsed)}</div></td>")
        elif html_grid is None:
            cells.append("<td class=na><b>not run</b></td>")
        else:
            summary = f"{summary} · {elapsed}"
            details = []
            if any(r.get('seconds') is not None for r in runs):
                for rep in sorted({int(m.group(3)) for r in runs
                                   if (m := CELL_RE.search(str(r.get('note', ''))))}):
                    group = [r for r in runs if (m := CELL_RE.search(str(r.get('note', ''))))
                             and int(m.group(3)) == rep]
                    finished = [r for r in group if r['status'] in ('pass', 'model_failure', 'test_fault')]
                    passed = sum(r['status'] == 'pass' for r in finished)
                    seconds = sum(r.get('seconds') or 0 for r in group
                                  if live or r['status'] != 'running')
                    text = f"run {rep}: {len(finished)}/{len(group)} done · {passed} passed · score {passed}/{RUNGS}"
                    if len(finished) != len(group):
                        text += ' so far'
                    text += f' · {_duration(seconds)}'
                    current = next((r for r in group if r['status'] == 'running'), None) if live else None
                    if current:
                        text += f" · {current['note']} · {_duration(current['seconds'])} elapsed (live)"
                    details.append(f'<div class=note>{_e(text)}</div>')
            cells.append(f"<td class='fam{' runcell' if run else ''}'>{html_grid}<div class=note>{_e(summary)}</div>"
                         + ''.join(details) + '</td>')
    return cells, running


def _tuning_cell(t, out):
    if out:
        return "<td class=skip></td>"
    if not t:
        return "<td class=na><b>not run</b></td>"
    done, total = t.get("done", 0), t.get("total", 28)
    count = t.get("setup_count", 6)
    if count != 6:  # fewer legal setups: DESIGN.md section 4 publishes the reduced count
        total = f"{total} · {count} setups"
    if t.get('running'):
        return f"<td class=run><b>{done}/{total} runs</b><div class=note>tuning running</div></td>"
    if t.get("setup"):
        word, css = ("inconclusive", "warn") if t.get("inconclusive") else ("setup chosen", "ok")
        return f"<td class={css}><b>{word}</b><div class=note>{done}/{total} runs</div></td>"
    return f"<td class={'run' if t.get('running') else 'na'}><b>{done}/{total} runs</b></td>"


def setup_text(setup):
    """One short line for the model's chosen setup: context, thinking, sampling."""
    if not isinstance(setup, dict):
        return ""
    parts = []
    ctx = (setup.get("context") or {}).get("context_length")
    if ctx:
        parts.append(f"context {round(ctx / 1024)}K")
    think = json.dumps(setup.get("thinking") or {})
    if '"enable_thinking": false' in think or '"reasoning_effort": "none"' in think:
        parts.append("thinking off")
    elif "enable_thinking" in think or "reasoning_effort" in think or '"think":' in think:
        parts.append("thinking on" if '"think": false' not in think else "thinking off")
    temp = ((setup.get("sampling") or {}).get("request_overrides") or {}).get("temperature")
    if temp is not None:
        parts.append(f"temperature {temp}")
    if setup.get("subagents"):
        parts.append("subagents on")
    return " · ".join(parts)


def step_status(state, ops):
    steps = {k: dict(v) for k, v in state.get("steps", {}).items()}
    current = (state.get("now") or {}).get("step")
    for name in STEPS:
        steps.setdefault(name, {"status": "not started"})
        if steps[name].get("status") == "running" and current and name != current:
            steps[name]["status"] = "stopped"  # superseded run; only the current step is live
    return steps


def discover_runs():
    """Classify manifests, including older manifests without an explicit kind.

    A full single-replicate ladder is a pilot; a selected subset is a check.
    Directory names are identifiers, not a source of stage semantics.
    """
    runs = []
    for path in ARTIFACTS.rglob('manifest.json'):
        manifest = _load(path)
        cells = manifest.get('cells', [])
        if not cells:
            continue
        kind = manifest.get('kind')
        if kind not in ('pilot', 'check', 'scored', 'controls', 'tuning', 'gate'):
            ladders = {}
            for cell in cells:
                ladders.setdefault((cell['model'], cell['family'], cell['replicate']), set()).add(cell['level'])
            kind = ('scored' if manifest.get('scored') else
                    'pilot' if not manifest.get('smoke') and
                    all(levels == set(range(1, RUNGS + 1)) for levels in ladders.values()) else 'check')
        name = str(path.parent.relative_to(ARTIFACTS))
        runs.append(dict(name=name, kind=kind, cells=run_cells(name),
                         created=path.stat().st_mtime, root=path.parent))
    return sorted(runs, key=lambda r: (r['created'], r['name']))


def stage_runs():
    """Tuning and gates queue cells incrementally, rather than in a ladder manifest."""
    runs = []
    for path in ARTIFACTS.glob('*/journal.jsonl'):
        if _load(path.parent / 'manifest.json').get('cells'):
            continue
        cells = run_cells(path.parent.name)
        if not cells:
            continue
        rounds = {c.get('round') for c in cells}
        kind = 'tuning' if rounds & {'tuning', 'tuning-speed'} else 'gate' if 'initial-gate' in rounds else None
        if kind:
            progress = _load(path.parent / 'progress.json').get('subjects', {})
            manifest = _load(path.parent / 'manifest.json')
            total = (sum(p['total'] for p in progress.values()) or
                     sum(4 * route.get('setup_count', 6) + 4
                         for route in manifest.get('routes', {}).values())) if kind == 'tuning' else len(cells)
            runs.append(dict(name=path.parent.name, root=path.parent, kind=kind, cells=cells,
                             total=total or len(cells), progress=progress, created=path.stat().st_mtime))
    return runs


def runner_run(runs):
    """Bind liveness to the PID's command, never to the newest artifact."""
    if not runner_alive():
        return None
    try:
        pid = (ARTIFACTS / 'runner.pid').read_text().strip()
        command = subprocess.check_output(['ps', '-p', pid, '-o', 'command='], text=True)
    except (OSError, subprocess.SubprocessError):
        return None
    args = shlex.split(command)
    artifacts = next((arg.split('=', 1)[1] for arg in args if arg.startswith('--artifacts=')), None)
    if '--artifacts' in args:
        index = args.index('--artifacts') + 1
        artifacts = args[index] if index < len(args) else None
    if artifacts:
        root = Path(artifacts).resolve()
        matches = [run for run in runs if run['root'].resolve().is_relative_to(root)]
    else:
        # Older runners take their run directory as a positional argument.
        matches = [run for run in runs if str(run['root']) in args
                   or any(Path(arg).name == f"run-{run['name']}.py" for arg in args)]
    return max(matches, key=lambda r: len(r['root'].parts)) if matches else None


def round_runs(runs):
    """Merge attempts by cell round, not by the rerun manifest's stage flag."""
    rounds: dict[str, Any] = {}
    for run in runs:
        for original in run['cells']:
            cell = dict(original, source=run['root'])
            key = cell.get('round', run['name']) if run['kind'] in ('scored', 'controls') else run['name']
            group = rounds.setdefault(key, dict(run, cells={}))
            group.update(name=run['name'], root=run['root'], created=run['created'])
            prior = group['cells'].get(cell['cell_id'])
            if prior:
                if cell['status'] in ('queued', 'running'):
                    cell['superseded'] = prior.get('superseded', prior['status'])
                elif prior['status'] not in ('queued', 'running') and (
                        cell.get('finished', 0) < prior.get('finished', 0)):
                    continue
            group['cells'][cell['cell_id']] = cell
    return sorted((dict(run, cells=list(run['cells'].values())) for run in rounds.values()),
                  key=lambda r: (r['created'], r['name']))


def runner_alive():
    try:
        pid = int((ARTIFACTS / 'runner.pid').read_text().strip())
        if pid <= 0:
            return False
        os.kill(pid, 0)
        return True
    except PermissionError:
        return True
    except (OSError, ValueError):
        return False


def operations_status(ops):
    """No trial runner does not mean the supervisor has stopped working."""
    last = {}
    try:
        with SUPERVISOR_EVENTS.open() as events:
            for line in events:
                try:
                    last = json.loads(line)
                except ValueError:
                    continue
    except OSError:
        pass
    if last.get('event') == 'end' and last.get('status') in ('done', 'failed'):
        return 'nothing is running'
    now = ops.get('now') or 'operations status unavailable'
    when = _when(ops.get('updated'))
    return f'{now} ({when})' if when else now


def live_status(state, runs):
    steps = step_status(state, {})
    for name in STEPS:
        steps[name].pop('note', None)  # prose in cached page state is not a ruling
        if steps[name].get('status') == 'running':
            steps[name]['status'] = 'stopped'
    for name in ('pilot', 'cell-end check', 'scored round'):
        steps[name] = {'status': 'not started'}
    labels = {'pilot': 'pilot', 'check': 'cell-end check', 'scored': 'scored round',
              'tuning': 'tuning', 'gate': 'initial gate', 'controls': 'scored round'}
    latest = runner_run(runs)
    alive = latest is not None
    for run in runs:
        step = labels[run['kind']]
        cells = run['cells']
        complete = bool(cells) and all(c['status'] not in ('queued', 'running') for c in cells)
        status = 'done' if complete else 'running' if run is latest and alive else 'stopped'
        steps[step] = dict(status=status, when=dt.datetime.fromtimestamp(
            max((c.get('finished', 0) for c in cells), default=0), dt.timezone.utc).isoformat())
        # Frozen setups and a run establish that the prerequisite build/gate/tuning stages happened.
        for name in STEPS[:STEPS.index(step)]:
            steps[name]['status'] = 'done'
    if latest:
        steps[labels[latest['kind']]]['status'] = 'running'
    now = 'nothing is running'
    if latest:
        cells = latest['cells']
        done = sum(c['status'] not in ('queued', 'running') and c.get('round') != 'tuning-speed'
                   for c in cells)
        reps = max(c['replicate'] for c in cells)
        active = next((c for c in cells if c['status'] == 'running'), None) if alive else None
        total = latest.get('total', len(cells))
        progress = f"{done} of {total} done"
        if active:
            short = next((s for s, f in subjects() + CONTROLS if f == active['model']), active['model'])
            family = 'Planning' if active['family'] == 'P' else 'Coding'
            cell_label = (f"{family} level {active['level']}, replicate {active['replicate']}"
                          if active['family'] in ('P', 'C') else
                          f"{Path(active['cell_id']).name} ({active['family']})")
            now = (f"{labels[latest['kind']]} {latest['name']}: {short}, {cell_label} — "
                   f"{_duration(active['seconds'])} elapsed; "
                   f"{progress}; run {active['replicate']} of {reps}")
        else:
            now = f"{latest['name']}: {progress}; " + ('complete' if done == len(cells) else
                   'waiting for the next cell' if alive else 'stopped (runner not alive)')
    done_steps = [(n, s) for n, s in steps.items() if s.get('status') == 'done']
    last = max(done_steps, key=lambda d: _stamp(d[1].get('when'))) if done_steps else None
    current = labels[latest['kind']] if latest else None
    start = STEPS.index(current) + (steps[current]['status'] in ('running', 'done')) if current else 0
    nxt = next((n for n in STEPS[start:] if steps[n].get('status') != 'done'), '—')
    return steps, now, last, nxt


def run_cells(name, now=None):
    """Read the manifest and durable journal, never the runner's merged page grid."""
    root = ARTIFACTS / name
    cells: dict[str, Any] = {c['attempt_id']: dict(c, status='queued', seconds=None, reason='')
             for c in _load(root / 'manifest.json').get('cells', [])}
    now = dt.datetime.now().timestamp() if now is None else now
    try:
        handle = (root / 'journal.jsonl').open()
    except OSError:
        return list(cells.values())
    with handle:
        for line in handle:
            try:
                event = json.loads(line)
            except ValueError:
                continue
            data, kind = event['data'], event['kind']
            if kind == 'queue':
                for queued in data.get('cells', []):
                    cells.setdefault(queued['attempt_id'], dict(queued, status='queued', seconds=None, reason=''))
                continue
            attempt = data.get('attempt_id')
            if kind == 'retry':
                original = next((c for c in cells.values() if c['cell_id'] == data['cell_id']), None)
                if original:
                    cells[attempt] = dict(original, attempt_id=attempt, status='queued', seconds=None)
                    cells[attempt].pop('started', None)
            cell = cells.get(attempt)
            if cell is None:
                continue
            if kind == 'transition' and data['state'] == 'running':
                cell.setdefault('started', event['timestamp'])
                cell['status'] = 'running'
            elif kind == 'provisional':
                cell['finished'] = event['timestamp']
                grading = data.get('grading', {})
                classification = (_load(Path(data['evidence']) / 'classification.json')
                                  if isinstance(data.get('evidence'), str) else {})
                if classification.get('regraded'):
                    grading = classification
                    data = dict(data, outcome=classification['status'], reason=classification['regraded'])
                cell.update(status=data['outcome'],
                            reason=data.get('reason') or grading.get('reason') or cell.get('reason')
                            or 'model ended; graded ' + data['outcome'])
                recoveries = grading.get('evidence', {}).get('recoveries')
                if recoveries is not None:
                    cell['reason'] += f'; recoveries: {recoveries}'
                if grading.get('failed_tests'):
                    cell['reason'] += '; failed checks: ' + ', '.join(grading['failed_tests'][:6])
                if 'started' in cell:
                    cell['seconds'] = max(0, event['timestamp'] - cell['started'])
            elif kind in ('watchdog_stop', 'recovery', 'repetition_recovery'):
                cell['reason'] = data.get('reason', kind)
    latest = {}
    indices = {c['cell_id']: i for i, c in enumerate(
        _load(root / 'manifest.json').get('cells', []))}
    for cell in cells.values():
        classification = (_load(root / f"trial-{indices[cell['cell_id']]:04}" / 'classification.json')
                          if cell['cell_id'] in indices else {})
        if (cell['status'] not in ('queued', 'running') and
                (classification.get('fixture_regrade') or classification.get('regraded'))):
            cell.update(status=classification['status'], fixture_regrade=True,
                        reason=classification.get('reason') or classification.get('regraded')
                        or 'keyword-fixture regrade')
        if cell['status'] == 'test_fault_rerun':
            cell['status'] = 'test_fault'
        if cell['status'] == 'running':
            cell['seconds'] = max(0, now - cell['started'])
        latest[cell['cell_id']] = cell
    return list(latest.values())


def pilot_records(cells, regrade=True):
    regrade = _load(REPO / 'results/repeat-pilot-regrade-20261202.json') if regrade else {}
    records = {}
    for cell in cells:
        status = cell['status']
        if cell['family'] == 'C' and not cell.get('fixture_regrade') and status not in ('queued', 'running'):
            status = regrade.get(cell['model'], {}).get(str(cell['level']), status)
        family = 'planning' if cell['family'] == 'P' else 'coding'
        records.setdefault(cell['model'], {}).setdefault(family, []).append(
            dict(status=status, seconds=cell.get('seconds'),
                 note=f"{cell['family']}{cell['level']} replicate {cell['replicate']}"
                 + (f"; superseded: {cell['superseded']}" if cell.get('superseded') else '')))
    return records


def regraded_pilot(cells, name=None):
    """Use the reviewed outcome and its evidence, not the obsolete API error."""
    outcomes = _load(REPO / 'results/repeat-pilot-regrade-20261202.json')
    roots = sorted((ARTIFACTS / name).glob('regrade-*')) if name else []
    if name and not roots:
        return cells  # a historical ruling cannot change a different pilot
    root = roots[-1] if roots else ARTIFACTS / 'no-regrade-evidence'
    evidence = {(c['model'], c['level']): c for c in _load(root / 'summary.json').get('cells', [])}
    result = []
    for original in cells:
        cell = dict(original)
        status = outcomes.get(cell['model'], {}).get(str(cell['level']))
        if cell['family'] == 'C' and status is not None:
            cell['status'] = status
            entry = evidence.get((cell['model'], cell['level']), {})
            record = _load(root / entry['trial'] / 'regrade.json') if entry else {}
            grading = record.get('grading', {})
            if record.get('preserved_stop'):
                cell['reason'] = record.get('original_classification', {}).get('reason') or cell.get('reason', '')
            elif grading.get('clause_results'):
                clauses = grading['clause_results']
                label = 'behaviour failure' if status == 'model_failure' else 'behaviour passed'
                cell['reason'] = f"{label}: {grading['passed_clauses']}/{len(clauses)} clauses"
                if grading.get('failed_tests'):
                    cell['reason'] += '; failed checks: ' + ', '.join(grading['failed_tests'])
            else:
                cell['reason'] = grading.get('reason') or 'regraded coding outcome; detailed evidence unavailable'
        result.append(cell)
    return result


def check_section(cells, old, name='', pilot_name=None):
    if not cells:
        return '', None
    old = {(c['model'], c['family'], c['level']): c for c in regraded_pilot(old, pilot_name)}
    done = sum(c['status'] not in ('queued', 'running') for c in cells)
    out = [f'<h2>Check of the new cell-end rules — {done} of {len(cells)} done</h2>',
           f'<p>{_e(name)}. Separate from the completed pilot; no test fault may remain unfixed.</p>',
           '<table id=cell-end-check><tr><th>Model</th><th>Family and level</th><th>State</th>'
           '<th>Old pilot outcome and reason</th><th>New outcome and reason</th><th>Time</th></tr>']
    active = None
    for cell in cells:
        short = next((s for s, f in MODELS if f == cell['model']), cell['model'])
        family = 'Planning' if cell['family'] == 'P' else 'Coding'
        label = f"{short}, {family} level {cell['level']}"
        status = cell['status']
        state = 'running now' if status == 'running' else 'queued' if status == 'queued' else 'done'
        if status == 'running':
            active = f"Cell-end check {_e(name)}: {label} — {_duration(cell['seconds'])} elapsed since cell started"
        prior = old.get((cell['model'], cell['family'], cell['level']), {})
        before = f"{prior.get('status', 'unknown')} — {prior.get('reason', 'no recorded reason')}"
        after = (f"{status} — {cell['reason']}" if state == 'done'
                 else cell['reason'] or ('in progress' if status == 'running' else 'not started'))
        out.append(f'<tr data-state="{state}"><td>{_e(short)}</td><td>{family} {cell["level"]}</td>'
                   f'<td>{state}</td><td>{_e(before)}</td><td>{_e(after)}</td>'
                   f'<td>{_duration(cell["seconds"])}{" (live)" if status == "running" else ""}</td></tr>')
    return '\n'.join(out + ['</table>']), active


def journal_times(path, now=None):
    """Actual cell elapsed time (running to provisional), including failed attempts."""
    import statistics
    starts, cells, durations = {}, {}, {}
    now = dt.datetime.now().timestamp() if now is None else now
    try:
        handle = Path(path).open()
    except OSError:
        return {}
    with handle:
        for line in handle:
            try:
                event = json.loads(line)
            except ValueError:
                continue  # a live writer may have an incomplete trailing line
            data, kind, stamp = event['data'], event['kind'], event['timestamp']
            if kind == 'queue':
                for cell in data['cells']:
                    cells[cell['attempt_id']] = (cell['model'], cell['family'])
                    cells[cell['cell_id']] = cells[cell['attempt_id']]
            elif kind == 'retry':
                cells[data['attempt_id']] = cells[data['cell_id']]
            elif kind == 'transition' and data['state'] == 'running':
                starts.setdefault(data['attempt_id'], stamp)
            elif kind == 'provisional' and data['attempt_id'] in starts:
                attempt = data['attempt_id']
                durations.setdefault(cells[attempt], []).append(max(0, stamp - starts.pop(attempt)))
    result = {key: dict(total=sum(values), median=statistics.median(values), levels=len(values))
              for key, values in durations.items()}
    for key in cells.values():
        result.setdefault(key, dict(total=0, median=None, levels=0))
    for attempt, stamp in starts.items():
        record = result.setdefault(cells[attempt], dict(total=0, median=None, levels=0))
        record['total'] += max(0, now - stamp)
        record['running'] = True
    return result


def _duration(seconds):
    if seconds is None:
        return '—'
    return f'{seconds / 3600:.1f} h' if seconds >= 3600 else f'{seconds / 60:.1f} min'


def result_times(state, runs=None):
    """Read clocks from the same manifests used for the result columns."""
    latest = {run['kind']: run for run in (discover_runs() if runs is None else runs)}
    result = {}
    for kind, label in (('pilot', 'pilot'), ('scored', 'scored round')):
        if kind not in latest:
            continue
        run = latest[kind]
        if not any('source' in c for c in run.get('cells', [])):
            result[label] = journal_times(run['root'] / 'journal.jsonl')
            continue
        timing = result.setdefault(label, {})
        for cell in run['cells']:
            row = timing.setdefault((cell['model'], cell['family']), dict(total=0))
            row['total'] += cell.get('seconds') or 0
            row['running'] = row.get('running', False) or cell['status'] == 'running'
    return result


def _timing_table(state, runs=None):
    sources = [(run['name'], run['root'] / 'journal.jsonl')
               for run in (discover_runs() if runs is None else runs) if run['kind'] == 'pilot'
               and all(c['status'] not in ('queued', 'running') for c in run['cells'])]
    out = ['<h2>Pilot actual times</h2>',
           '<p class=facts>Cell time: running to classification, excluding model loading; '
           'includes failed attempts and grading. Only completed pilots are shown; '
           'median per level uses completed attempts only.</p>',
           '<table><tr><th>Pilot</th><th>Model</th><th>Family</th><th>Actual total time</th>'
           '<th>Median time per level</th><th>Completed levels / attempts</th></tr>']
    for label, path in sources:
        times = journal_times(path)
        for short, full in subjects():
            for family, name in (('P', 'Planning'), ('C', 'Coding')):
                row = times.get((full, family))
                if row is None and full not in {model for model, _ in times}:
                    continue
                row = row or dict(total=0, median=None, levels=0)
                out.append(f'<tr><td>{_e(label)}</td><td>{_e(short)}</td><td>{name}</td>'
                           f'<td>{_duration(row["total"])}{" (live)" if row.get("running") else ""}</td>'
                           f'<td>{_duration(row["median"])}</td><td>{row["levels"]}</td></tr>')
    return '\n'.join(out + ['</table>'])


def scored_details(cells, setups, speeds, verdicts):
    """Completed-round detail, using exactly the grid's replicate scorer."""
    import statistics

    records = pilot_records(cells, regrade=False)
    out = ['<h2>Scored round final results</h2>',
           '<p>Scores count passed levels, including passes above a failed level. '
           'Median time per level is the median of completed cell times across all replicates. '
           'Tokens/s is the independently measured decode speed; controls are unranked.</p>',
           '<table id=scored-final><tr><th>Model</th><th>Kind</th><th>Replicate scores</th>'
           '<th>Spread</th><th>Median time per level</th><th>Tokens/s</th><th>Frozen setup</th></tr>']
    for short, model in subjects() + CONTROLS:
        setup = setups.get(model, {})
        speed = speeds.get(model)
        for family, name in FAMILIES:
            runs = records.get(model, {}).get(family, [])
            scores = replicate_scores(runs)
            seconds = [r['seconds'] for r in runs if r.get('seconds') is not None
                       and r['status'] in ('pass', 'model_failure')]
            excluded = verdicts.get(model, {}).get('verdict') == 'out'
            label = 'out at gate' if excluded else ', '.join(map(str, scores)) or 'not run'
            frozen = json.dumps(setup, sort_keys=True) if setup else (
                'default, untuned (control)' if (short, model) in CONTROLS else 'not frozen: out at gate')
            out.append(f'<tr><td>{_e(short)}</td><td>{name}</td><td>{label}</td>'
                       f'<td>{max(scores) - min(scores) if scores else "—"}</td>'
                       f'<td>{_duration(statistics.median(seconds) if seconds else None)}</td>'
                       f'<td>{f"{speed:.3f}" if speed else "not measured"}</td>'
                       f'<td>{_e(frozen)}</td></tr>')
    return '\n'.join(out + ['</table>'])


def render():
    state = _load(ARTIFACTS / "site-state.json")
    ops = _load(ARTIFACTS / "ops-status.json")
    sizes = state.get("model_sizes", {})
    speeds, verdicts = gate_cells(state)
    tuning, pilot, scored = (state.get(k, {}) for k in ("tuning", "pilot", "scored"))
    discovered = discover_runs()
    stages = stage_runs()
    all_runs = sorted(round_runs(discovered) + stages, key=lambda r: (r['created'], r['name']))
    live = runner_run(all_runs)
    control_runs = [run for run in all_runs if run['kind'] == 'controls']
    runs = [run for run in all_runs if run['kind'] not in ('controls', 'tuning', 'gate')]
    control_records = pilot_records(control_runs[-1]['cells'], regrade=False) if control_runs else {}
    latest = {run['kind']: run for run in runs}
    steps, now, last, nxt = live_status(state, all_runs)
    active_run = runner_run(discovered + stages)
    if active_run:
        # The grid merges the round; the live counter describes this runner's work.
        _, now, _, _ = live_status(state, [active_run])
    else:
        now = operations_status(ops)
    for run in all_runs:
        if run['kind'] != 'tuning':
            continue
        for model in {c['model'] for c in run['cells']}:
            cells = [c for c in run['cells'] if c['model'] == model and c.get('round') != 'tuning-speed']
            record = run.get('progress', {}).get(model, {})
            tuning[model] = dict(record, done=sum(c['status'] not in ('queued', 'running') for c in cells),
                                 total=record.get('total', run.get('total', len(cells))), running=run is live)
    times = result_times(state, runs)
    for run in latest.values():
        for model, setup in _load(run['root'] / 'setups.json').items():
            tuning[model] = dict(tuning.get(model, {}), **setup)
    full_pilot = latest.get('pilot', {}).get('cells', [])
    check = latest.get('check', {}).get('cells', [])
    if full_pilot:
        pilot = {}
        for run in runs:
            if run['kind'] == 'pilot':
                pilot.update(pilot_records(run['cells'], regrade=any(run['root'].glob('regrade-*'))))
    if 'scored' in latest:
        scored = pilot_records(latest['scored']['cells'], regrade=False)
    # An abandoned journal cell must not retain a live clock/highlight.
    for kind, run in latest.items():
        step = {'pilot': 'pilot', 'check': 'cell-end check', 'scored': 'scored round'}[kind]
        if steps[step]['status'] != 'running':
            for cell in run['cells']:
                if cell['status'] == 'running':
                    cell.update(status='queued', seconds=None)
    check_html, _ = check_section(check, full_pilot, latest.get('check', {}).get('name', ''),
                                  latest.get('pilot', {}).get('name'))
    updated = dt.datetime.now().astimezone().strftime('%a %d %b %H:%M:%S %Z')

    out = ["<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>",
           "<title>Model comparison</title><style>",
           ":root{--bg:#fff;--fg:#1d1d1f;--mut:#6e6e73;--line:#d2d2d7;--ok:#dff3e4;--bad:#fbe2e2;"
           "--warn:#fdf0d5;--run:#dde9fb;--na:#f2f2f4}",
           "@media(prefers-color-scheme:dark){:root{--bg:#161618;--fg:#f2f2f4;--mut:#a1a1a6;--line:#3a3a3c;"
           "--ok:#1f3a27;--bad:#4a2323;--warn:#4a3b1c;--run:#1d3050;--na:#242426}}",
           "body{background:var(--bg);color:var(--fg);font:14px/1.4 system-ui,sans-serif;margin:16px}",
           "h1{font-size:22px;margin:0 0 4px}.facts{color:var(--mut);margin:0 0 12px}",
           ".status{border:1px solid var(--line);border-radius:8px;padding:10px 14px;margin:0 0 14px;max-width:60em}",
           ".status div{margin:2px 0}.steps{display:flex;flex-wrap:wrap;gap:6px;margin:0 0 16px}",
           ".steps span{border:1px solid var(--line);border-radius:12px;padding:2px 10px}",
           ".steps .done{background:var(--ok)}.steps .running{background:var(--run)}",
           ".wrap{overflow-x:auto}table{border-collapse:collapse;min-width:900px}",
           "th,td{border:1px solid var(--line);padding:5px 7px;vertical-align:top;text-align:left}",
           "th{background:var(--na);font-weight:600}td{min-width:70px;max-width:220px}",
           ".name b{display:block}.name .note{max-width:200px;word-break:break-all}",
           ".note{color:var(--mut);font-size:12px}.ok{background:var(--ok)}.bad{background:var(--bad)}",
           ".warn{background:var(--warn)}.run{background:var(--run)}.na{background:var(--na);color:var(--mut)}",
           ".skip{background:repeating-linear-gradient(45deg,var(--na),var(--na) 4px,var(--bg) 4px,var(--bg) 8px)}",
           ".sq{display:inline-block;width:9px;height:9px;margin:1px;border-radius:2px;background:var(--line);vertical-align:middle}"
           ".sq.ok{background:#34a853}.sq.bad{background:#d93025}.sq.warn{background:#f29900}"
           ".sq.run{background:#1a73e8;outline:2px solid #1a73e8;outline-offset:1px}.gr{white-space:nowrap;line-height:0}"
           "td.fam{min-width:186px}td.runcell{background:var(--run)}tr.active td.name{box-shadow:inset 4px 0 #1a73e8}"
           ".out td.name{color:var(--mut)}.score{text-align:center}.sep td{border:0;padding:10px 0 4px;font-weight:600}",
           "</style><body>",
           "<h1>Model comparison</h1>",
           f"<p class=facts>Updated {_e(updated)}. Reload to refresh. Local models on Adlerbot through Hermes; "
           "Sonnet and Terra are reference only, not ranked.</p>",
           "<div class=status>",
           "<div><b>Running now:</b> @@NOW@@</div>",
           f"<div><b>Last finished:</b> {_e(last[0]) + ' (' + _e(_when(last[1].get('when'))) + ')' if last else '—'}"
           + (f" — {_e(last[1]['note'])}" if last and last[1].get('note') and last[0] != 'design' else "") + "</div>",
           f"<div><b>Next:</b> {_e(nxt)}</div></div>",
           "<div class=steps>"]
    for name in STEPS:
        st = steps[name].get("status", "not started")
        css = "done" if st == "done" else "running" if st == "running" else ""
        mark = "✓ " if st == "done" else "● " if st == "running" else ""
        out.append(f"<span class='{css}'>{mark}{_e(name)}</span>")
    out.append("</div>")

    head1 = ["<th rowspan=2>Model</th><th rowspan=2>Gate</th><th rowspan=2>Tuning</th>",
             "<th colspan=2>Pilot</th><th colspan=2>Scored round</th>"]
    head2 = [f"<th>{t}</th>" for _, t in FAMILIES] * 2
    out += ["<div class=wrap><table>", "<tr>" + "".join(head1) + "</tr>", "<tr>" + "".join(head2) + "</tr>"]
    active = None

    rows_in, rows_out = [], []
    for short, full in subjects():
        v = verdicts.get(full, {})
        out_model = v.get("verdict") == "out"
        tps = speeds.get(full)
        word = {"in": "passed", "out": "out"}.get(v.get("verdict"), "pending")
        gate_body = (f"<b>{word}</b>"
                     f"<div class=note>{f'{tps:.1f} tok/s' if tps else 'no speed'} · {_e(v.get('verdict', 'pending'))} · {_e(sizes.get(full, '?'))}</div>")
        if v.get("reason"):
            gate_body += f"<div class=note>{_e(v['reason'])}</div>"
        gate_css = "bad" if out_model else "ok" if v.get("verdict") == "in" else "na"
        chosen = tuning.get(full) or {}
        st = setup_text(chosen.get("setup"))
        if chosen.get('route', {}).get('shim'):
            st += ' through the shim'
            if any('thinking off' in setup_text(
                    _load(run['root'] / 'setups.json').get(full, {}).get('setup'))
                   for run in discovered if run['kind'] == 'scored'
                   and any(c['model'] == full for c in run['cells'])):
                st += '; earlier thinking-off scores are superseded'
        queued = not out_model and full not in tuning and full not in pilot and full not in scored
        row = [f"<td class=name><b>{_e(short)}</b>"
               + ('<div class=note>queued</div>' if queued else '')
               + (f"<div class=note>{_e(st)}</div>" if st else "") + "</td>",
               f"<td class={gate_css}>{gate_body}</td>",
               _tuning_cell(tuning.get(full), out_model)]
        busy = False
        for step_name, records in (("Pilot", pilot), ("Scored round", scored)):
            key = "pilot" if step_name == "Pilot" else "scored round"
            family_times = {family: times.get(key, {}).get((full, letter), {})
                            for family, letter in (('planning', 'P'), ('coding', 'C'))}
            cells, run = _family_cells(records.get(full), out_model,
                                      live=steps[key].get("status") == "running", times=family_times)
            row += cells
            if run:
                busy, active = True, (step_name, short) + run
        css = "out" if out_model else "in active" if busy else "in"
        (rows_out if out_model else rows_in).append(f"<tr class='{css}'>" + "".join(row) + "</tr>")
    out += rows_in
    if rows_out:
        out.append("<tr class=sep><td colspan=7>Out at the gate</td></tr>")
        out += rows_out
    out.append("<tr class=sep><td colspan=7>Controls — reference models (not ranked)</td></tr>")
    for short, full in CONTROLS:
        row = [f"<td class=name><b>{_e(short)}</b></td>",
               "<td class=na><b>n/a</b><div class=note>not gated</div></td>",
               "<td class=na><b>n/a</b><div class=note>default setup</div></td>",
               "<td class=na><b>n/a</b></td>", "<td class=na><b>n/a</b></td>"]
        family_times = {family: times.get('scored round', {}).get((full, letter), {})
                        for family, letter in (('planning', 'P'), ('coding', 'C'))}
        cells, run = _family_cells(control_records.get(full, scored.get(full)), False,
                                  live=runner_alive() if control_runs else steps['scored round'].get('status') == 'running',
                                  times=family_times)
        row += cells
        if run:
            active = ("Scored round", short) + run
        out.append("<tr>" + "".join(row) + "</tr>")
    out += ["</table></div>",
            "<p class=facts>Each grid: one square per difficulty level (1 to 16, left to right), one row per run (the pilot has one run, the scored round three). "
            "<i class='sq ok'></i> passed <i class='sq bad'></i> failed <i class='sq warn'></i> test fault "
            "<i class='sq run'></i> running now <i class='sq'></i> not run yet. "
            "Median is of three runs; a gap between two models counts only if it is larger than both spreads. "
            "A test fault never counts against a model; it is fixed and rerun.</p>"]
    out.append(check_html)
    if control_runs:
        control_run = control_runs[-1]
        heading = 'Controls smoke' if _load(control_run['root'] / 'manifest.json').get('smoke') else 'Controls round'
        out += [f'<h2>{heading}</h2>',
                '<p>Default, untuned; owner subscriptions. Separate from the local scored round.</p>',
                '<table id=controls-smoke><tr><th>Control / cell</th><th>State</th><th>Route and model identity</th>'
                '<th>Harness</th><th>Output tokens</th><th>Wall time</th></tr>']
        for cell in control_run['cells']:
            source = cell.get('source', control_run['root'])
            source_cells = _load(source / 'manifest.json').get('cells', [])
            index = next(i for i, c in enumerate(source_cells) if c['cell_id'] == cell['cell_id'])
            trial = source / f"trial-{index:04}"
            classified = _load(trial / 'classification.json')
            identity = _load(trial / 'identity.json')
            label = next((s for s, f in CONTROLS if f == cell['model']), cell['model'])
            out.append(f'<tr><td>{_e(label)} {cell["family"]}{cell["level"]}:{cell["replicate"]}</td>'
                       f'<td>{_e(cell["status"])} {_e(classified.get("reason", ""))}</td>'
                       f'<td>{_e(identity.get("route", cell["route"]))}: {_e(identity.get("model", "not yet verified"))}</td>'
                       f'<td>{_e(identity.get("harness", "pending"))}</td>'
                       f'<td>{_e(classified.get("aggregate_tokens", "pending"))}</td>'
                       f'<td>{_duration(classified.get("wall_seconds", cell.get("seconds")))}</td></tr>')
        out.append('</table>')
    out.append(_timing_table(state, runs))
    final_cells = latest.get('scored', {}).get('cells', [])
    from . import publish_round
    if publish_round.SHIM_DATA.exists():
        out.append(publish_round.shim_html(publish_round.shim_data()))
    elif final_cells and all(c['status'] in ('pass', 'model_failure') for c in final_cells):
        final_setups = {}
        for cell in final_cells:
            final_setups.update(_load(cell['source'] / 'setups.json'))
        out.append(scored_details(final_cells + (control_runs[-1]['cells'] if control_runs else []),
                                  final_setups, speeds, verdicts))
    return "\n".join(out).replace("@@NOW@@", _e(now))


def main():
    import fcntl
    site = ARTIFACTS / "site"
    site.mkdir(parents=True, exist_ok=True)
    # Serialize runner-triggered one-shot renders and publish atomically.
    with (site / 'render.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        tmp = site / 'index.html.tmp'
        tmp.write_text(render())
        tmp.replace(site / 'index.html')


if __name__ == "__main__":
    main()
